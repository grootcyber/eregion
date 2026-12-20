"""MTO1 (#1790): a mutant that hangs no longer cuts a whole shard of the gate (scripts/mutation_check.py).

The 0.8.0's gate (06/12): its shard 6 was cancelled at its job's bound after 877 of 879 mutants caught
and no survivor — M3550 hung, and nothing said so. Each test run of a copy now has a bound
(`--mutant-timeout`); past it, the run and every process it started are killed, and the mutant is
HUNG — never caught, never a survivor: the run is red and names it, with its seed and the bound. And
no line the harness prints holds `##[`, which the GitHub runner reads anywhere in a line (M3510's line
was swallowed so). Real processes in the tests of the kill, nothing else; no test suite of the tree runs.
"""
from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("mutation_check_mto1", ROOT / "scripts" / "mutation_check.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mutation_check_mto1"] = mod
    spec.loader.exec_module(mod)
    return mod


mc = _load()


@pytest.fixture(autouse=True)
def _no_model(monkeypatch):
    """main() never prepares ChromaDB's real model here (CI6b)."""
    monkeypatch.setattr(mc, "prepare_embedding_model", lambda say=print: None)


@pytest.fixture(autouse=True)
def _not_stopping():
    """_STOPPING is the harness's, global: no test leaves it set for the next (a stop in one test
    would make every later run raise)."""
    mc._STOPPING.clear()
    yield
    mc._STOPPING.clear()


@pytest.fixture(autouse=True)
def _empty_floor(monkeypatch, tmp_path_factory):
    """The control floor (CTL1) empty: these tests' mutants are their own."""
    path = tmp_path_factory.mktemp("floor") / "control.json"
    path.write_text(json.dumps({"floor": {"examples": 1, "rounds": 1, "caught": 0, "mutants": []},
                                "survivors": {}}), encoding="utf-8")
    monkeypatch.setattr(mc, "FLOOR", path)


def _gone(pid: int) -> bool:
    """No such process, or a zombie its parent has not reaped yet (it runs nothing)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except (OSError, IndexError):
        return False


def _group_gone(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return all(_gone(int(p.name)) for p in Path("/proc").iterdir()
               if p.name.isdigit() and _pgid_of(int(p.name)) == pgid)


def _pgid_of(pid: int) -> int | None:
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[2])
    except (OSError, IndexError, ValueError):
        return None


def _wait(cond, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


# A test that starts a child ignoring SIGTERM, says where it is, then sleeps past any bound here.
_SLEEPER = '''
import os, subprocess, sys, time
from pathlib import Path

def test_sleeps():
    child = subprocess.Popen([sys.executable, "-c",
                              "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(20)"])
    time.sleep(0.5)
    Path(os.environ["MTO1_PIDS"]).write_text(f"{os.getpgid(0)} {os.getpid()} {child.pid}")
    time.sleep(20)
'''


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="reads /proc")
def test_a_run_past_its_bound_is_killed_whole_and_leaves_no_process(tmp_path, monkeypatch):
    """pytest and the child it started, in a group of their own: past the bound, SIGTERM then
    SIGKILL to the group — the child that ignores SIGTERM goes too; Hung raised within seconds."""
    copy = tmp_path / "copy"
    (copy / "tests" / "unit").mkdir(parents=True)
    (copy / "tests" / "unit" / "test_sleep.py").write_text(_SLEEPER, encoding="utf-8")
    pids = tmp_path / "pids"
    monkeypatch.setenv("MTO1_PIDS", str(pids))
    monkeypatch.setattr(mc, "KILL_GRACE", 1.0)
    started = time.monotonic()
    pgid = child = None
    try:
        with pytest.raises(mc.Hung) as hung:
            mc._run(copy, 1, target="tests/unit/test_sleep.py", timeout=6)
        took = time.monotonic() - started
        assert hung.value.seconds == 6 and "no verdict within 6s" in str(hung.value)
        assert took < 6 + 2 * 1.0 + 5, took
        assert pids.exists(), "the test never started: the bound is too short for this machine"
        pgid, leader, child = map(int, pids.read_text().split())
        assert pgid == leader                       # pytest leads a group of its own
        assert pgid != os.getpgid(0)                # never the harness's group
        assert _wait(lambda: _gone(child)), "the child that ignored SIGTERM is still there"
        assert _wait(lambda: _group_gone(pgid)), "a process of the run's group is still there"
    finally:
        for kill in (lambda: os.killpg(pgid, signal.SIGKILL), lambda: os.kill(child, signal.SIGKILL)):
            with contextlib.suppress(TypeError, OSError):
                kill()


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="reads /proc")
def test_an_interrupted_pool_kills_every_live_run(tmp_path):
    """A run that raises (or Ctrl-C, SIGTERM): every live run's group killed, nothing more started —
    the runs are out of reach of the terminal's Ctrl-C, in groups of their own."""
    pid_file = tmp_path / "pid"
    sleeper = [sys.executable, "-c",
               f"import os, time; open({str(pid_file)!r}, 'w').write(str(os.getpid())); time.sleep(30)"]

    def work(i):
        if i == 0:
            return mc._spawn(sleeper, cwd=tmp_path, env=dict(os.environ))
        if i == 1:
            assert _wait(lambda: pid_file.exists() and pid_file.read_text(), 10)
            raise RuntimeError("a run that raised")
        return mc._spawn([sys.executable, "-c", "pass"], cwd=tmp_path, env=dict(os.environ))
    started = time.monotonic()
    pid = None
    try:
        with pytest.raises(RuntimeError, match="a run that raised"):
            list(mc._mapped(work, [0, 1, 2, 3], 2))
        pid = int(pid_file.read_text())
        assert time.monotonic() - started < 15
        assert _wait(lambda: _gone(pid))
        # Its runs all ended, the stop is over: a later run outside a pool (mutation_night.py's) starts.
        assert not mc._STOPPING.is_set()
        assert mc._spawn([sys.executable, "-c", "pass"], cwd=tmp_path, env=dict(os.environ)).returncode == 0
    finally:
        with contextlib.suppress(TypeError, OSError):
            os.kill(pid, signal.SIGKILL)


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="reads /proc")
def test_a_run_killed_by_the_stop_is_no_verdict(tmp_path):
    """A run the stop killed ends with -15: never returned, where `_run` would read it caught — the
    harness's lines on its way out say no CAUGHT it never measured."""
    pid_file = tmp_path / "pid"
    sleeper = [sys.executable, "-c",
               f"import os, time; open({str(pid_file)!r}, 'w').write(str(os.getpid())); time.sleep(30)"]
    said: list = []

    def run():
        try:
            said.append(mc._spawn(sleeper, cwd=tmp_path, env=dict(os.environ)))
        except BaseException as exc:            # what it raised, read below
            said.append(exc)
    thread = threading.Thread(target=run)
    thread.start()
    pid = None
    try:
        assert _wait(lambda: pid_file.exists() and pid_file.read_text(), 10)
        pid = int(pid_file.read_text())
        mc._stop_all()
        thread.join(10)
        assert not thread.is_alive() and len(said) == 1
        assert isinstance(said[0], KeyboardInterrupt), said[0]
        assert _wait(lambda: _gone(pid))
    finally:
        with contextlib.suppress(TypeError, OSError):
            os.kill(pid, signal.SIGKILL)


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="reads /proc")
def test_a_stop_between_its_test_and_the_run_s_entry_kills_the_run(tmp_path, monkeypatch):
    """The race: the stop lands after `_spawn` tested it and before the run is in _LIVE — `_stop_all`
    never sees it; `_spawn` tests again under the lock and kills it, never waiting for its end."""
    real = mc.subprocess.Popen
    started: list = []

    def popen_then_stop(*a, **kw):
        proc = real(*a, **kw)
        started.append(proc.pid)
        mc._stop_all(grace=0.1)                 # sees no run: this one is not in _LIVE yet
        return proc
    monkeypatch.setattr(mc.subprocess, "Popen", popen_then_stop)
    began = time.monotonic()
    try:
        with pytest.raises(KeyboardInterrupt):
            mc._spawn([sys.executable, "-c", "import time; time.sleep(30)"], cwd=tmp_path, env=dict(os.environ))
        assert time.monotonic() - began < 10
        assert _wait(lambda: _group_gone(started[0]))
        assert not mc._LIVE
    finally:
        for pid in started:
            with contextlib.suppress(OSError):
                os.killpg(pid, signal.SIGKILL)


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="reads /proc")
def test_a_run_that_ends_leaves_no_process_of_its_group(tmp_path):
    """A test that started a process and did not wait for it: the run ends, its group is killed —
    nothing it left keeps on beside the harness."""
    # Its output elsewhere: one holding the run's pipes keeps it from ending, and is HUNG past the bound.
    script = ("import subprocess, sys; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], "
              "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); print(p.pid)")
    child = None
    try:
        done = mc._spawn([sys.executable, "-c", script], cwd=tmp_path, env=dict(os.environ), timeout=20)
        assert done.returncode == 0
        child = int(done.stdout.strip())
        assert _wait(lambda: _gone(child)), "a process the run left is still there"
    finally:
        with contextlib.suppress(TypeError, OSError):
            os.kill(child, signal.SIGKILL)


# ── HUNG through the harness: never caught, never a survivor, red and named ─────────────────

def _world(monkeypatch, n=3, hangs=("M1",), base_hangs=False):
    mutants = [(f"M{i}", f"bug {i}", "code.py", f"line {i}\n", f"LINE {i}\n") for i in range(n)]
    monkeypatch.setattr(mc, "MUTANTS", mutants)
    monkeypatch.setattr(mc, "CONTROL", [])
    monkeypatch.setattr(mc, "TESTS", {m[0]: f"tests/unit/test_{m[0]}.py" for m in mutants})
    monkeypatch.setattr(mc, "_copy_repo", lambda dest: (dest.mkdir(parents=True), (dest / "code.py").write_text(
        "".join(m[3] for m in mutants))))
    calls: list = []
    lock = threading.Lock()

    def run(copy, examples, show=False, target=mc.INVARIANTS, seed=None, timeout=None):
        with lock:
            calls.append((copy.name, seed, timeout))
        if copy.name == "base":
            if base_hangs:
                raise mc.Hung(timeout)
            return False
        if copy.name in hangs:
            raise mc.Hung(timeout)
        return True                          # every other mutant caught
    monkeypatch.setattr(mc, "_run", run)
    return mutants, calls


def test_a_mutant_that_hangs_is_hung_never_caught_and_the_run_is_red(monkeypatch, capsys):
    _, calls = _world(monkeypatch)
    assert mc.main(["--examples", "500", "--rounds", "2", "--jobs", "2", "--seed", "77"]) == 1
    out = capsys.readouterr().out
    assert "each test run bounded at 2400s (the default, --mutant-timeout)" in out
    assert "M1  HUNG      round 1 of 2, seed 77, past 2400s" in out            # the table
    assert "✗ M1  HUNG (round 1 of 2, seed 77, past 2400s): bug 1" in out       # red, named
    assert "replay M1: python scripts/mutation_check.py --only M1 --seed 77 --examples 500 --rounds 2" in out
    assert "M0  CAUGHT" in out and "M2  CAUGHT" in out                          # the others measured
    assert "2/2 caught in every round" in out                                   # HUNG not counted
    assert [c for c in calls if c[0] == "M1"] == [("M1", 77, 2400.0)]           # no second round
    assert {c[2] for c in calls} == {2400.0}                                    # each run bounded


def test_a_shard_writes_hung_and_its_total_is_red(tmp_path, monkeypatch, capsys):
    """A shard (--json): HUNG written, its time no measure; the total reads it, red, with its seed."""
    _world(monkeypatch)
    out = tmp_path / "results"
    out.mkdir()
    assert mc.main(["--examples", "500", "--rounds", "2", "--jobs", "1", "--seed", "5",
                    "--json", str(out / "m.json")]) == 0
    doc = json.loads((out / "m.json").read_text())
    assert [r[2] for r in doc["rows"]] == ["CAUGHT", "HUNG", "CAUGHT"]
    assert "M1" not in doc["seconds"] and sorted(doc["seconds"]) == ["M0", "M2"]
    assert "1 HUNG — neither caught nor a survivor: the total (--total) holds it" in capsys.readouterr().out
    total = ["--total", str(out), "--shards", "1", "--control-shards", "0", "--examples", "500", "--rounds", "2"]
    assert mc.main(total) == 1
    said = capsys.readouterr().out
    assert "mutants: 2/2 caught in every round" in said and "0 survived a round outside" in said
    assert "✗ M1  HUNG (round 1 of 2, seed 5, past 2400s): bug 1" in said
    assert "✗ M1: HUNG (round 1 of 2, seed 5, past 2400s)" in said
    assert "replay M1: python scripts/mutation_check.py --only M1 --seed 5" in said


def test_a_hung_known_survivor_stays_hung(monkeypatch, capsys):
    """A known survivor's mark (CI6e) never covers a hang: HUNG is no verdict on its tests."""
    mutants, _ = _world(monkeypatch)
    mutants[1] = (*mutants[1], "TIMING: a race its tests see at times")
    assert mc.main(["--rounds", "2", "--jobs", "1", "--seed", "3"]) == 1
    assert "✗ M1  HUNG" in capsys.readouterr().out


def test_an_unmutated_run_that_hangs_stops_the_shard_and_says_why(tmp_path, monkeypatch, capsys):
    _world(monkeypatch, hangs=(), base_hangs=True)
    assert mc.main(["--examples", "60", "--rounds", "1", "--seed", "9", "--mutant-timeout", "42",
                    "--json", str(tmp_path / "m.json")]) == 2
    out = capsys.readouterr().out
    assert "HUNG on the UNMUTATED code: no verdict within 42s (--mutant-timeout, seed 9)" in out
    assert "this shard measured nothing" in out and not (tmp_path / "m.json").exists()


def test_the_bound_given_reaches_every_run(monkeypatch, capsys):
    _, calls = _world(monkeypatch, hangs=())
    assert mc.main(["--rounds", "2", "--jobs", "1", "--mutant-timeout", "12.5"]) == 0
    assert {c[2] for c in calls} == {12.5}
    assert "each test run bounded at 12.5s (given, --mutant-timeout)" in capsys.readouterr().out


@pytest.mark.parametrize("text", ["0", "-3", "x", "nan", "inf", ""])
def test_a_bound_that_is_no_duration_is_refused(text, capsys):
    with pytest.raises(SystemExit):
        mc.main(["--mutant-timeout", text, "--plan", "1"])
    assert "--mutant-timeout" in capsys.readouterr().err


def test_from_the_command_line_a_sigterm_stops_it_as_ctrl_c_does(monkeypatch):
    """A job cancelled sends SIGTERM: the harness exits through its pool's stop (143), never leaving
    its runs' groups — out of reach of the runner's signal, in groups of their own — behind it. Only
    from the command line: a test calling main() keeps its own handlers."""
    installed: dict = {}
    monkeypatch.setattr(mc.signal, "signal", lambda sig, handler: installed.update({sig: handler}))
    monkeypatch.setattr(mc, "_main", lambda argv: 0)
    assert mc.main([]) == 0 and installed == {}
    assert mc.main() == 0 and set(installed) == {signal.SIGTERM}
    with pytest.raises(SystemExit) as stopped:
        installed[signal.SIGTERM](signal.SIGTERM, None)
    assert stopped.value.code == 143


def test_a_hang_in_the_fixed_sequences_is_said_so_never_a_round(monkeypatch, capsys):
    """A mutant of the machines caught in no round, its fixed sequences' run hangs: said as that run,
    never as the last round."""
    mutants, _ = _world(monkeypatch, n=1, hangs=())
    monkeypatch.setattr(mc, "TESTS", {})                     # its target: the machines
    real = mc._run

    def run(copy, examples, show=False, target=mc.INVARIANTS, seed=None, timeout=None):
        if copy.name == "M0":
            if target == "tests/unit/test_invariant_regressions.py":
                raise mc.Hung(timeout)
            return False                                     # no round caught it
        return real(copy, examples, show, target, seed, timeout)
    monkeypatch.setattr(mc, "_run", run)
    assert mc.main(["--rounds", "2", "--jobs", "1", "--seed", "6", "--skip-machine-baseline"]) == 1
    out = capsys.readouterr().out
    assert "✗ M0  HUNG (the fixed sequences after 2 rounds, seed 6, past 2400s): bug 0" in out
    assert "round 2 of 2" not in out


def test_hung_is_neither_caught_nor_a_survivor():
    rows = [("M0", "a", "CAUGHT", "2/2 (3s)"), ("M1", "b", "HUNG", mc.hung_detail(1, 2, 4, 60)),
            ("M2", "c", "SURVIVES", "0/2 (3s)")]
    assert mc.caught_of(rows) == (1, 2)
    unknown, _ = mc.judge(rows, [])
    assert [r[0] for r in unknown] == ["M2"]
    said: list = []
    assert mc.hung(rows, 500, 2, {"M1": 4}, say=said.append) == ["M1: HUNG (round 1 of 2, seed 4, past 60s)"]
    assert any("replay M1" in s for s in said)


def test_a_hung_floor_mutant_is_no_fall_back():
    """CTL1: a floor mutant HUNG is no verdict — neither a fall back nor a draw; the harness's HUNG
    makes it red on its own."""
    doc = {"floor": {"examples": 1, "rounds": 1, "caught": 1, "mutants": ["C1"]}, "survivors": {}}
    lost, edge = mc.CTL.judge(doc, [("C1", "c", "HUNG", mc.hung_detail(2, 2, 8, 30))])
    assert lost == [] and edge == []


# ── the default bound: where it comes from ──────────────────────────────────────────────────

def test_the_default_bound_grows_with_the_sequences_above_its_floor():
    assert mc.mutant_timeout(60) == mc.mutant_timeout(500) == mc.mutant_timeout(600) == 2400.0
    assert mc.mutant_timeout(1000) == 4000.0
    assert mc.mutant_timeout(2000) == 8000.0


def _slowest_runs() -> tuple[float, float]:
    """(the slowest measured run on an invariant machine, the slowest elsewhere), in seconds at the
    durations' budget: a mutant's measure (its copy included) over its rounds."""
    doc = json.loads((ROOT / "scripts" / "mutants" / "durations.json").read_text())
    by_id = {m[0]: m for m in mc.MUTANTS + mc.CONTROL}
    machine = other = 0.0
    for mid, seconds in doc["mutants"].items():
        if mid not in by_id:
            continue
        target = mc.TESTS.get(mid, mc.INVARIANTS)
        per_run = seconds / mc.rounds_of(by_id[mid], target, doc["rounds"], by_id[mid] in mc.CONTROL)
        if mc.machine(target):
            machine = max(machine, per_run)
        else:
            other = max(other, per_run)
    return machine, other


def _job(workflow: str, job: str) -> dict:
    return yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text())["jobs"][job]


def test_the_default_bound_holds_the_slowest_run_measured_and_stays_under_a_shard():
    """The bound holds the slowest run measured with a margin — at the gate's budget, and the
    machines' at the night's, scaled to its sequences — and is at most half a shard's own bound:
    a hang costs a shard one bound, never the shard."""
    doc = json.loads((ROOT / "scripts" / "mutants" / "durations.json").read_text())
    gate_examples = doc["examples"]
    night_examples = int(yaml.safe_load((ROOT / ".github" / "workflows" / "mutants.yml").read_text())
                         [True]["workflow_dispatch"]["inputs"]["examples"]["default"])
    machine, other = _slowest_runs()
    assert machine > 0 and other > 0
    assert mc.mutant_timeout(gate_examples) >= 1.5 * max(machine, other)
    assert mc.mutant_timeout(night_examples) >= 1.5 * machine * night_examples / gate_examples
    assert mc.mutant_timeout(night_examples) >= 1.5 * other
    for job in ("mutants", "control"):          # each shard's job, the control set's too
        assert mc.mutant_timeout(gate_examples) <= _job("release-gate.yml", job)["timeout-minutes"] * 60 / 2
        assert mc.mutant_timeout(night_examples) <= _job("mutants.yml", job)["timeout-minutes"] * 60 / 2


# ── `##[`: the runner reads it anywhere in a line ───────────────────────────────────────────

def test_no_line_printed_holds_a_runner_command(monkeypatch, capsys):
    """A mutant's title with `##[add-mask]` (M3510's): its line comes out whole, `##[` broken."""
    mutants = [("M0", "a line's ##[add-mask] left whole", "code.py", "line 0\n", "LINE 0\n"),
               ("M1", "stale ##[group] one", "code.py", "gone\n", "x\n")]
    monkeypatch.setattr(mc, "MUTANTS", mutants)
    monkeypatch.setattr(mc, "CONTROL", [])
    monkeypatch.setattr(mc, "TESTS", {m[0]: "tests/unit/test_x.py" for m in mutants})
    monkeypatch.setattr(mc, "_copy_repo", lambda dest: (dest.mkdir(parents=True), (dest / "code.py").write_text(
        "line 0\n")))
    monkeypatch.setattr(mc, "_run", lambda copy, examples, show=False, target=mc.INVARIANTS, seed=None, timeout=None:
                        copy.name != "base" or print("E   ##[error] shown"))
    assert mc.main(["--rounds", "1", "--jobs", "1"]) == 0
    out = capsys.readouterr().out
    assert "##[" not in out
    assert "M0 CAUGHT" in out and "a line's ## [add-mask] left whole" in out
    assert "STALE" in out and "stale ## [group] one" in out and "E   ## [error] shown" in out


def test_stderr_holds_no_runner_command_either(capsys):
    """The runner reads stderr as well: argparse's error, which quotes what it was given, too."""
    with pytest.raises(SystemExit):
        mc.main(["--mutant-timeout", "##[add-mask]x", "--plan", "1"])
    err = capsys.readouterr().err
    assert "##[" not in err and "## [add-mask]x" in err


def test_an_unmeasurable_copy_s_output_is_carried_without_a_runner_command(tmp_path, monkeypatch):
    """pytest's output in the error a copy that cannot import raises: a traceback goes out past
    main()'s streams, so `##[` is broken in the message itself."""
    out = "E   ModuleNotFoundError: No module named 'nowhere'\n##[error] a test's line\n"
    monkeypatch.setattr(mc, "_pytest", lambda *a, **kw: mc.subprocess.CompletedProcess([], 1, out, ""))
    with pytest.raises(RuntimeError) as raised:
        mc._run(tmp_path, 1)
    assert "##[" not in str(raised.value) and "## [error] a test's line" in str(raised.value)


@pytest.mark.parametrize("text, said", [("##[add-mask]x", "## [add-mask]x"), ("a ###[b ##[c", "a ### [b ## [c"),
                                        ("no command", "no command")])
def test_neutral_breaks_each_runner_command(text, said):
    assert mc.neutral(text) == said and "##[" not in mc.neutral(text)


# ── MTN2 (#2091): pytest's exit 4 or 5 measured nothing — never a catch ─────────────────────

def _exits(monkeypatch, code: int, stdout: str = "", stderr: str = "", seen: list | None = None):
    """_pytest faked: every run of a copy exits `code`, saying `stdout` and `stderr`."""
    def pytest_(copy, examples, target, *more, seed=None, timeout=None):
        if seen is not None:
            seen.append((copy.name, target))
        return mc.subprocess.CompletedProcess([], code(copy) if callable(code) else code, stdout, stderr)
    monkeypatch.setattr(mc, "_pytest", pytest_)


def test_a_run_that_selected_no_test_is_refused_never_a_catch(tmp_path, monkeypatch):
    """Exit 5: a `-k` that matches no test (one renamed) — no measure, said with its target and exit."""
    _exits(monkeypatch, 5, "1 deselected in 0.01s\n##[error] x\n")
    with pytest.raises(mc.NoMeasure) as raised:
        mc._run(tmp_path, 1, target="tests/unit/test_x.py -k gone")
    said = str(raised.value)
    assert isinstance(raised.value, RuntimeError)          # as a copy that cannot import (unmeasurable)
    assert said.startswith("tests/unit/test_x.py -k gone: no test selected") and "pytest exit 5" in said
    assert said.splitlines()[0].endswith("(pytest exit 5) — no measure, never a catch")   # a mutant's run
    assert raised.value.why == "tests/unit/test_x.py -k gone: " + mc.NO_MEASURE[5]          # its motif alone
    assert "1 deselected" in said and "##[" not in said


def test_a_run_that_found_no_target_is_refused_never_a_catch(tmp_path, monkeypatch):
    """Exit 4: a path or a node not found — pytest says it on stderr, carried."""
    _exits(monkeypatch, 4, "", "ERROR: file or directory not found: tests/unit/test_gone.py\n")
    with pytest.raises(mc.NoMeasure) as raised:
        mc._run(tmp_path, 1, target="tests/unit/test_gone.py")
    said = str(raised.value)
    assert said.startswith("tests/unit/test_gone.py: a test path or node not found") and "pytest exit 4" in said
    assert "file or directory not found: tests/unit/test_gone.py" in said


def test_a_no_measure_copied_or_pickled_keeps_its_why_and_its_text():
    """DOC25 (#2114): copied, or pickled across a process pool, an exception is rebuilt as `cls(*args)` —
    with `said` alone in its args, NoMeasure would raise a TypeError there, its `why` lost (latent: the
    harness's pool is threads, nothing copies it today). M4519: `said` alone."""
    import copy
    import pickle
    first = mc.NoMeasure("tests/unit/test_x.py: no test selected — no measure, never a catch", "tests/unit/test_x.py")
    for again in (copy.copy(first), pickle.loads(pickle.dumps(first))):
        assert isinstance(again, mc.NoMeasure)
        assert again.why == "tests/unit/test_x.py"
        assert str(again) == str(first) == "tests/unit/test_x.py: no test selected — no measure, never a catch"


@pytest.mark.parametrize("code, caught", [(0, False), (1, True), (2, True)])
def test_a_test_that_fails_is_still_a_catch_and_a_pass_still_a_survival(tmp_path, monkeypatch, code, caught):
    """1, a test failed; 2, the mutant broke the collection: caught. 0: it survives the run."""
    _exits(monkeypatch, code, "1 failed\n" if code else "1 passed\n")
    assert mc._run(tmp_path, 1, target="tests/unit/test_x.py") is caught


# ── MTN3 (#2096): an exit 4 or 5 on a collection error the mutant caused is a catch ──────────────
# What pytest 9 says for a node of a module the mutant broke (measured on M3805, the 0.8.10's gate).
_COLLECTING = ("\n==================================== ERRORS ====================================\n"
               "_________________ ERROR collecting tests/unit/test_mutation_shards.py _________________\n"
               "E   SyntaxError: expected 'except' or 'finally' block\n"
               "=========================== short test summary info ============================\n"
               "ERROR tests/unit/test_mutation_shards.py\n1 error in 1.36s\n")
_NO_COLLECTORS = "ERROR: found no collectors for /tmp/M3805/tests/unit/test_mutation_shards.py::test_a\n"


@pytest.mark.parametrize("code, stdout, stderr", [(4, _COLLECTING, _NO_COLLECTORS), (5, _COLLECTING, "")])
def test_an_exit_4_or_5_on_a_collection_error_is_a_catch(tmp_path, monkeypatch, code, stdout, stderr):
    """The mutant broke the module the test reads (a SyntaxError, an error raised on import): caught."""
    _exits(monkeypatch, code, stdout, stderr)
    assert mc._run(tmp_path, 1, target="tests/unit/test_mutation_shards.py::test_a") is True
    assert mc.collect_error(stdout + stderr) == "tests/unit/test_mutation_shards.py"


@pytest.mark.parametrize("code, stdout, stderr", [
    (4, "no tests ran in 0.05s\n", "ERROR: not found: /tmp/M0/tests/unit/test_x.py::test_gone\n"),
    (4, "no tests ran in 0.05s\n", "ERROR: file or directory not found: tests/unit/test_gone.py\n"),
    (5, "1 deselected in 0.01s\n", ""),
    (4, "1 error in 0.1s\nERROR tests/unit/test_x.py\n", _NO_COLLECTORS),   # a summary is no header
])
def test_an_exit_4_or_5_without_a_collection_error_is_still_no_measure(tmp_path, monkeypatch, code, stdout,
                                                                         stderr):
    _exits(monkeypatch, code, stdout, stderr)
    with pytest.raises(mc.NoMeasure, match=f"pytest exit {code}"):
        mc._run(tmp_path, 1, target="tests/unit/test_x.py::test_gone")


def test_a_node_not_found_beside_a_broken_module_is_still_no_measure(tmp_path, monkeypatch):
    """Something the target names is simply not there (a test renamed), and pytest says so: no
    measure, even though another of its modules broke — fix the target first. pytest says it only
    when it reaches the node: under -x, a module that broke before it in the target stops pytest
    first, nothing is said not found, and the exit 4 is a catch — the mutant did break a module of
    its target (MTN4)."""
    _exits(monkeypatch, 4, _COLLECTING, "ERROR: not found: /tmp/M0/tests/unit/test_x.py::test_gone\n"
                                        "(no match in any of [<Module test_x.py>])\n" + _NO_COLLECTORS)
    with pytest.raises(mc.NoMeasure, match="pytest exit 4"):
        mc._run(tmp_path, 1, target="tests/unit/test_mutation_shards.py::test_a tests/unit/test_x.py::test_gone")


def test_the_session_s_own_collection_header_is_no_module_broken(tmp_path, monkeypatch):
    """pytest writes « ERROR collecting test session » beside a module's when -x stops the collection:
    alone, it says no module the mutant broke."""
    _exits(monkeypatch, 4, "____________ ERROR collecting test session ____________\n2 errors in 0.1s\n")
    with pytest.raises(mc.NoMeasure):
        mc._run(tmp_path, 1, target="tests/unit/test_x.py::test_a")


def test_an_unmutated_run_that_cannot_collect_still_stops_the_shard(monkeypatch, capsys):
    """The baseline is unchanged: a collection error on the unmutated code stops the pass (2)."""
    _one_mutant(monkeypatch, "tests/unit/test_mutation_shards.py::test_a")
    _exits(monkeypatch, lambda copy: 4 if copy.name == "base" else 1, _COLLECTING, _NO_COLLECTORS)
    assert mc.main(["--rounds", "1", "--jobs", "1", "--seed", "3"]) == 2
    assert ("tests/unit/test_mutation_shards.py::test_a fails on the UNMUTATED code — fix that first"
            in capsys.readouterr().out)


def test_a_module_the_copy_cannot_import_is_still_refused_first(tmp_path, monkeypatch):
    """unmeasurable, before the exit is read: its line said, whatever the exit."""
    _exits(monkeypatch, 5, "E   ModuleNotFoundError: No module named 'nowhere'\n")
    with pytest.raises(RuntimeError, match="No module named 'nowhere'") as raised:
        mc._run(tmp_path, 1, target="tests/unit/test_x.py")
    assert not isinstance(raised.value, mc.NoMeasure)


def _one_mutant(monkeypatch, target: str):
    mutants = [("M0", "bug 0", "code.py", "line 0\n", "LINE 0\n")]
    monkeypatch.setattr(mc, "MUTANTS", mutants)
    monkeypatch.setattr(mc, "CONTROL", [])
    monkeypatch.setattr(mc, "TESTS", {"M0": target})
    monkeypatch.setattr(mc, "_copy_repo", lambda dest: (dest.mkdir(parents=True), (dest / "code.py").write_text(
        "line 0\n")))


def test_at_the_gate_a_k_that_selects_nothing_on_a_machine_stops_the_pass(monkeypatch):
    """The counter-proof: `--skip-machine-baseline` leaves out the unmutated run of a machine's file
    (baseline_of) — the one run that said it before. The mutant's own run now stops the pass: never
    CAUGHT."""
    target = "tests/unit/test_invariants.py -k no_test_is_named_so"
    assert mc.machine(target) and mc.baseline_of(target, True) == ""
    _one_mutant(monkeypatch, target)
    seen: list = []
    _exits(monkeypatch, 5, "1 deselected\n", seen=seen)
    with pytest.raises(mc.NoMeasure, match="no_test_is_named_so: no test selected"):
        mc.main(["--rounds", "1", "--jobs", "1", "--seed", "3", "--skip-machine-baseline"])
    assert [name for name, _ in seen] == ["M0"]                 # no unmutated run: the mutant's said it


def test_an_unmutated_run_that_selected_nothing_says_so_and_stops_the_shard(monkeypatch, capsys):
    """The unmutated run stops on it as before (2); its line says what pytest found, never « fails »."""
    _one_mutant(monkeypatch, "tests/unit/test_x.py -k gone")
    _exits(monkeypatch, lambda copy: 5 if copy.name == "base" else 1)
    assert mc.main(["--rounds", "1", "--jobs", "1", "--seed", "3"]) == 2
    out = capsys.readouterr().out
    assert ("tests/unit/test_x.py -k gone: no test selected — a -k that matches none, a file without a test "
            "(pytest exit 5) on the UNMUTATED code — fix that first: this shard measured nothing") in out
    assert "fails on the UNMUTATED code" not in out and "never a catch" not in out     # MTN4: its motif alone


def test_narrow_says_what_pytest_found_on_the_unmutated_code(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "_copy_repo", lambda dest: (dest.mkdir(parents=True), (dest / "code.py").write_text("a\n")))
    said: list = []
    _exits(monkeypatch, 4)
    assert mc.narrow("tests/unit/test_gone.py", [], 1, 1, 1, path=tmp_path / "n.json", say=said.append, seed=1) == 2
    assert said[-1] == ("tests/unit/test_gone.py: a test path or node not found, or an option pytest refused "
                        "(pytest exit 4) on the UNMUTATED code — fix that first")     # MTN4: its motif alone
    _exits(monkeypatch, 1)
    assert mc.narrow("tests/unit/test_cd.py", [], 1, 1, 1, path=tmp_path / "n.json", say=said.append, seed=1) == 2
    assert said[-1] == "tests/unit/test_cd.py fails on the UNMUTATED code — fix that first"


# ── MTN4 (#2109): the follow-ups of MTN2 and MTN3 ─────────────────────────────────────────────────

def test_stdout_and_stderr_are_read_each_on_its_own_lines(tmp_path, monkeypatch):
    """A stdout whose last line has no end: the « not found » pytest writes on stderr is still read at
    the start of its line — a node not found beside a broken module stays no measure."""
    _exits(monkeypatch, 4, _COLLECTING.rstrip("\n"), "ERROR: not found: /tmp/M0/tests/unit/test_x.py::test_gone\n")
    assert mc.output_of(mc.subprocess.CompletedProcess([], 4, "a", "b")) == "a\nb"
    assert mc.output_of(mc.subprocess.CompletedProcess([], 4, None, None)) == "\n"
    with pytest.raises(mc.NoMeasure, match="pytest exit 4"):
        mc._run(tmp_path, 1, target="tests/unit/test_mutation_shards.py::test_a tests/unit/test_x.py::test_gone")


def _junit(path: Path, names: list) -> None:
    body = "".join(f'<testcase classname="tests.unit.test_cd" name="{n}" time="0.1"><failure message="x"/>'
                   "</testcase>" for n in names)
    path.write_text(f'<?xml version="1.0"?><testsuites><testsuite>{body}</testsuite></testsuites>')


def test_narrow_stops_whole_on_a_run_of_its_nodes_that_measured_nothing(tmp_path, monkeypatch):
    """`--narrow`: the run of the nodes read from the JUnit report measured nothing (pytest exit 4,
    a node not found): the pass stops whole, raised, and narrowed.json is left as it was — never a
    narrowing on a measure there was not."""
    mutants = [("M0", "bug 0", "code.py", "a\n", "b\n")]
    monkeypatch.setattr(mc, "MUTANTS", mutants)
    monkeypatch.setattr(mc, "_copy_repo", lambda dest: (dest.mkdir(parents=True), (dest / "code.py").write_text("a\n")))
    ran: list = []

    def pytest_(copy, examples, target, *more, seed=None, timeout=None):
        ran.append((copy.name, target, more))
        if copy.name == "base":
            return mc.subprocess.CompletedProcess([], 0, "1 passed\n", "")
        if any(m.startswith("--junitxml=") for m in more):
            _junit(Path(more[0].split("=", 1)[1]), ["test_a"])
            return mc.subprocess.CompletedProcess([], 1, "1 failed\n", "")
        return mc.subprocess.CompletedProcess([], 4, "no tests ran\n",
                                              "ERROR: not found: /tmp/M0/tests/unit/test_cd.py::test_a\n")
    monkeypatch.setattr(mc, "_pytest", pytest_)
    path = tmp_path / "narrowed.json"
    path.write_text('{"mutants": {}}\n')
    with pytest.raises(mc.NoMeasure, match="tests/unit/test_cd.py::test_a: a test path or node not found"):
        mc.narrow("tests/unit/test_cd.py", mutants, 1, 1, 1, path=path, say=lambda *a, **k: None, seed=1)
    assert path.read_text() == '{"mutants": {}}\n'
    assert [(name, target) for name, target, _ in ran][-1] == ("M0", "tests/unit/test_cd.py::test_a")
