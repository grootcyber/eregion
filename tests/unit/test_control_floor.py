"""CTL1 (#1516): the control set never falls back — its floor, a guard of the code.

The control set measures what the suite was never shaped to find. Its floor
(scripts/mutants/control.json, scripts/control_floor.py): the mutants caught in every round of the
measures that raised it, which only rises, by a command. A floor mutant caught in no round, at the
floor's budget or above, makes the release gate and the night red (their `--total`, read from the
workflows themselves here), and a run of its own (`--control`). Caught in some rounds only: a draw,
said. Every other control mutant has its reason. Here on results written by the test: no suite runs.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


mc = _load("mutation_check_ctl1", "scripts/mutation_check.py")
anchors = _load("mutant_anchors_ctl1", "scripts/mutant_anchors.py")
CTL = mc.CTL

# The floor as CTL1 raised it (02/12): it only rises. Lowering it takes this list down too, in the
# same change — never by the floor's file alone. Lowered once so: CTL2 (#1570, Jonathan's decision of
# 04/12) took M631 out, caught in no round at a release gate of 0.7.4 as on the tree of v0.7.3 at the
# same seed, a draw — a DRAW survivor since, its reason in scripts/mutants/control.json.
RAISED = ["C01", "C02", "C04", "C11", "C12", "C13", "C14", "C16",
          "M632", "M634", "M635", "M637", "M639", "M642", "M645"]


@pytest.fixture(autouse=True)
def _no_model(monkeypatch):
    monkeypatch.setattr(mc, "prepare_embedding_model", lambda say=print: None)


def _control(n=4):
    return [(f"C{i}", f"control bug {i}", "code.py", f"line {i}\n", f"LINE {i}\n") for i in range(n)]


def _floor_doc(floor=("C0", "C1"), survivors=None, examples=500, rounds=2):
    reasons = {"C2": "DRAW: caught at times", "C3": "BLIND: the machine never plays it"}
    return {"floor": {"examples": examples, "rounds": rounds, "caught": len(floor), "mutants": list(floor)},
            "survivors": reasons if survivors is None else survivors}


@pytest.fixture
def floor(monkeypatch, tmp_path):
    """Four control mutants of the test's own, C0 and C1 in a floor at 500 sequences, two rounds."""
    path = tmp_path / "floor" / "control.json"
    path.parent.mkdir()
    path.write_text(json.dumps(_floor_doc()), encoding="utf-8")
    monkeypatch.setattr(mc, "FLOOR", path)
    monkeypatch.setattr(mc, "CONTROL", _control())
    monkeypatch.setattr(mc, "MUTANTS", [("M0", "bug 0", "code.py", "a\n", "b\n")])
    return path


def _row(mid, verdict="CAUGHT", detail="2/2 (3s)"):
    return (mid, f"control bug {mid[1:]}", verdict, detail)


def _shard(where: Path, name, rows, *, control, k=1, n=1, examples=500, rounds=2, machines=False, seed=7):
    where.mkdir(parents=True, exist_ok=True)
    (where / f"{name}.json").write_text(json.dumps({
        "control": control, "shard": k, "shards": n, "examples": examples, "rounds": rounds,
        "machines": machines, "seed": seed, "rows": [list(r) for r in rows]}), encoding="utf-8")


def _results(tmp_path, control_rows, *, shards=1, control_shards=1, examples=500, rounds=2, machines=False):
    """A total's directory: the mutants (every one caught) and the control set, in their shards."""
    out = tmp_path / "results"
    mutants = mc.selected(mc.MUTANTS, machines=machines)
    for k in range(1, shards + 1):
        _shard(out / f"mutants-{k}", f"mutants-{k}", [_row(m[0]) for m in mutants[k - 1::shards]], control=False,
               k=k, n=shards, examples=examples, rounds=rounds, machines=machines)
    for k in range(1, control_shards + 1):
        _shard(out / f"control-{k}", f"control-{k}", control_rows[k - 1::control_shards], control=True, k=k,
               n=control_shards, examples=examples, rounds=rounds, seed=100 + k)
    return out


def _all(**verdicts):
    return [_row(m[0], *verdicts.get(m[0], ("CAUGHT", "2/2 (3s)"))) for m in mc.CONTROL]


def _total(results, examples=500, rounds=2):
    return mc.total(results, 1, 1, examples, rounds)


# ── the floor of the tree ───────────────────────────────────────────────────────────────────

def test_the_tree_s_floor_is_read_and_true_of_its_control_set():
    doc = CTL.read(mc.FLOOR)
    assert CTL.faults(doc, {m[0] for m in mc.CONTROL}) == []
    assert doc["floor"]["caught"] == len(doc["floor"]["mutants"]) >= len(RAISED)
    assert (doc["floor"]["examples"], doc["floor"]["rounds"]) == (500, 2)      # the release gate's budget


def test_the_tree_s_floor_only_rises():
    """Every mutant CTL1 put in the floor, but M631 that CTL2 took out by hand, is still in it: a floor
    comes down in no change of the file alone (the command never lowers it; a hand that would must take
    this list down too)."""
    assert set(RAISED) <= set(CTL.read(mc.FLOOR)["floor"]["mutants"])


def test_every_survivor_of_the_tree_has_its_reason_none_guessed():
    doc = CTL.read(mc.FLOOR)
    survivors = {m[0] for m in mc.CONTROL} - set(doc["floor"]["mutants"])
    assert set(doc["survivors"]) == survivors
    assert all(CTL.mark(why) and len(why.split(":", 1)[1].strip()) > 20 for why in doc["survivors"].values())


# ── the total: the gate's and the night's ───────────────────────────────────────────────────

def test_the_floor_held_none_fell_back(floor, tmp_path, capsys):
    rows = _all(C2=("SURVIVES", "0/2 (3s)"))
    assert _total(_results(tmp_path, rows)) == 0
    out = capsys.readouterr().out
    assert "control: 3/4 caught in every round" in out
    assert "control floor: 2 mutants at 500 sequences, 2 rounds, held: none fell back" in out
    assert "· C2  SURVIVES 0/2 (3s): DRAW: caught at times" in out and "✗" not in out


@pytest.mark.parametrize("verdict,detail", [("SURVIVES", "0/2 (3s)"), ("FIXED-ONLY", "0/2 (9s)"),
                                            ("STALE", "0 matches")])
def test_a_floor_mutant_caught_in_no_round_is_red(floor, tmp_path, capsys, verdict, detail):
    """SURVIVES, the frozen sequences alone (FIXED-ONLY), its text gone from the code (STALE): the
    control set fell back. Red, said with the command that replays it on its shard's seed."""
    assert _total(_results(tmp_path, _all(C1=(verdict, detail)))) == 1
    out = capsys.readouterr().out
    assert f"✗ C1  {verdict} {detail}: control bug 1 — in the control floor, caught in no round" in out
    assert "replay: python scripts/mutation_check.py --control --only C1 --seed 101 --examples 500" in out
    assert "held: 1 fell back" in out


def test_a_floor_mutant_caught_in_some_rounds_is_a_draw_said_never_red(floor, tmp_path, capsys):
    assert _total(_results(tmp_path, _all(C0=("flaky", "1/2 (3s)")))) == 0
    out = capsys.readouterr().out
    assert "~ C0  flaky 1/2 (3s): control bug 0 — a floor mutant caught in some rounds only: a draw" in out
    assert "1 caught in some rounds only (a draw)" in out and "✗" not in out


def test_a_replay_without_its_seed_says_none():
    """A shard that said no seed (before SEED1): the replay draws one, never `--seed None`."""
    assert CTL.replay_of("C1", None, 500, 2) == "python scripts/mutation_check.py --control --only C1 --examples 500 --rounds 2"


def test_below_the_floor_s_budget_the_floor_is_said_not_held(floor, tmp_path, capsys):
    """At 60 sequences a draw tells nothing of a floor measured at 500: said, never held."""
    results = _results(tmp_path, _all(C1=("SURVIVES", "0/2 (3s)")), examples=60)
    assert _total(results, examples=60) == 0
    assert "not held at 60 sequences, 2 rounds" in capsys.readouterr().out


def test_a_fall_back_lists_the_floor_seeds_for_replay(floor, tmp_path, capsys):
    doc = CTL.read(floor)
    doc["floor"]["seeds"] = [23, 47]
    CTL.write(doc, floor)
    rows = _all(C1=("SURVIVES", "0/2 (3s)"))
    assert _total(_results(tmp_path, rows, examples=1000), examples=1000) == 1
    out = capsys.readouterr().out
    assert "--only C1 --seed 101 --examples 1000 --rounds 2" in out
    assert "floor replay: use --examples 500 --rounds 2 and try these floor seeds with --seed: 23, 47" in out


@pytest.mark.parametrize("text", ["not json", "{}", '{"floor": {"examples": 500, "rounds": 2, "caught": 3, '
                                  '"mutants": ["C0"]}, "survivors": {}}'])
def test_a_floor_s_file_unreadable_is_red(floor, tmp_path, capsys, text):
    floor.write_text(text, encoding="utf-8")
    assert _total(_results(tmp_path, _all())) == 1
    assert "✗ control floor:" in capsys.readouterr().out


def test_a_floor_mutant_the_tree_lost_is_red(floor, tmp_path, monkeypatch, capsys):
    """A floor comes down by no one: its mutant removed from the tree is red, never a smaller set."""
    monkeypatch.setattr(mc, "CONTROL", _control()[1:])
    assert _total(_results(tmp_path, _all())) == 1
    assert "C0: in the control floor (scripts/mutants/control.json), no control mutant of this tree" in (
        capsys.readouterr().out)


def test_a_survivor_caught_in_every_round_says_the_floor_may_rise(floor, tmp_path, capsys):
    assert _total(_results(tmp_path, _all())) == 0
    assert "↑ caught in every round, outside the floor: C2, C3 — the floor rises by --raise-control-floor" in (
        capsys.readouterr().out)


def _workflow_total(path: Path, results: Path) -> list[str]:
    """The `--total` the workflow runs, its options as written, its inputs at their defaults."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    (step,) = [s for s in doc["jobs"]["mutants-total"]["steps"] if "--total" in (s.get("run") or "")]
    run = step["run"]
    for name, value in (step.get("env") or {}).items():
        run = run.replace(f'"${name}"', re.search(r"'(\d+)'", value).group(1))
    words = shlex.split(run)
    assert words[:2] == ["python3", "scripts/mutation_check.py"], words
    return [str(results) if w == "mutants-results" else w for w in words[2:]]


def _opt(argv, name):
    return int(argv[argv.index(name) + 1])


@pytest.mark.parametrize("workflow", ["release-gate.yml", "mutants.yml"])
def test_a_fall_back_makes_the_gate_and_the_night_red(floor, tmp_path, capsys, workflow):
    """The release gate's total and the night's, as their workflows run them: a floor mutant caught in
    no round is red there; the same results with it caught, green."""
    path = ROOT / ".github" / "workflows" / workflow
    argv = _workflow_total(path, tmp_path / "results")
    shards, control_shards, examples = _opt(argv, "--shards"), _opt(argv, "--control-shards"), _opt(argv, "--examples")
    machines = "--machines" in argv
    kw = dict(shards=shards, control_shards=control_shards, examples=examples, rounds=_opt(argv, "--rounds"),
              machines=machines)
    _results(tmp_path, _all(), **kw)
    assert mc.main(argv) == 0, capsys.readouterr().out
    capsys.readouterr()
    _results(tmp_path, _all(C0=("SURVIVES", "0/2 (3s)")), **kw)
    assert mc.main(argv) == 1
    assert "✗ C0  SURVIVES 0/2 (3s)" in capsys.readouterr().out


# ── a run of its own ────────────────────────────────────────────────────────────────────────

def _harness(monkeypatch, survives=("C1",)):
    """main()'s copy of the repository and its test runs replaced: a control mutant in `survives`
    is caught in no round, the others in each."""
    monkeypatch.setattr(mc, "TESTS", {m[0]: f"tests/unit/test_{m[0]}.py" for m in mc.CONTROL})
    monkeypatch.setattr(mc, "_copy_repo", lambda dest: (dest.mkdir(parents=True), (dest / "code.py").write_text(
        "".join(m[3] for m in mc.CONTROL))))

    def run(copy, examples, show=False, target=mc.INVARIANTS, seed=None, timeout=None):
        if copy.name == "base":
            return False
        return not any(f"LINE {s[1:]}" in (copy / "code.py").read_text() for s in survives)
    monkeypatch.setattr(mc, "_run", run)


def test_a_run_of_its_own_is_red_on_a_fall_back_a_shard_leaves_it_to_the_total(floor, tmp_path, monkeypatch,
                                                                                 capsys):
    _harness(monkeypatch)
    argv = ["--control", "--examples", "500", "--rounds", "2", "--jobs", "2", "--seed", "5"]
    assert mc.main(argv) == 1
    out = capsys.readouterr().out
    assert "✗ C1  SURVIVES 0/2" in out and "--control --only C1 --seed 5 --examples 500 --rounds 2" in out
    assert mc.main([*argv, "--json", str(tmp_path / "c.json")]) == 0
    assert "1 floor mutant(s) of the control set caught in no round: the total (--total) holds it" in (
        capsys.readouterr().out)
    _harness(monkeypatch, survives=("C2",))          # a survivor out of the floor: said, never red
    assert mc.main(argv) == 0
    assert "· C2  SURVIVES 0/2" in capsys.readouterr().out


def test_a_run_of_its_own_measures_only_its_floor_mutants(floor, monkeypatch, capsys):
    """`--only`: the floor held on the mutants measured; the others are the total's."""
    _harness(monkeypatch)
    assert mc.main(["--control", "--only", "C0,C2", "--examples", "500", "--rounds", "2", "--jobs", "1"]) == 0
    assert "none fell back" in capsys.readouterr().out


# ── the raise: by a command, never lower ────────────────────────────────────────────────────

def _measure(where: Path, rows, examples=500, rounds=2, seed=3):
    _shard(where, "control-1", rows, control=True, examples=examples, rounds=rounds, seed=seed)
    return where


def test_the_floor_rises_to_what_every_measure_caught_in_every_round(floor, tmp_path, capsys):
    one = _measure(tmp_path / "gate", _all(C3=("flaky", "1/2 (3s)")), seed=11)
    two = _measure(tmp_path / "night", _all(), examples=1000, seed=12)
    assert mc.main(["--raise-control-floor", str(one), str(two)]) == 0
    doc = CTL.read(floor)
    assert doc["floor"]["mutants"] == ["C0", "C1", "C2"] and doc["floor"]["caught"] == 3
    assert (doc["floor"]["examples"], doc["floor"]["rounds"], doc["floor"]["seeds"]) == (500, 2, [11, 12])
    assert doc["survivors"] == {"C3": "BLIND: the machine never plays it"}       # C2's reason removed
    assert "control floor: 2 → 3 at 500 sequences, 2 rounds; taken in: C2" in capsys.readouterr().out


def test_a_floor_mutant_at_the_edge_of_a_measure_stays_in_the_floor(floor, tmp_path):
    """Caught in one round of two in a measure: a draw — it stays; the floor never comes down."""
    assert mc.main(["--raise-control-floor", str(_measure(tmp_path / "m", _all(C1=("flaky", "1/2 (3s)"))))]) == 0
    assert CTL.read(floor)["floor"]["mutants"] == ["C0", "C1", "C2", "C3"]


def test_the_floor_never_rises_over_a_fall_back(floor, tmp_path, capsys):
    before = floor.read_text(encoding="utf-8")
    lost = _measure(tmp_path / "m", _all(C0=("SURVIVES", "0/2 (3s)")))
    assert mc.main(["--raise-control-floor", str(lost)]) == 1
    assert floor.read_text(encoding="utf-8") == before
    out = capsys.readouterr().out
    assert "✗ C0: a floor mutant caught in no round" in out and "the control floor stays at 2" in out


@pytest.mark.parametrize("stuck", ["C0", "C3"])
def test_the_floor_never_rises_over_a_hang(floor, tmp_path, capsys, stuck):
    """MTO1: a mutant HUNG is no verdict — a floor mutant's, no proof it still holds; another's, a
    measure not whole. The floor stays, said, where it would have taken in C2 and C3."""
    before = floor.read_text(encoding="utf-8")
    rows = _all(**{stuck: ("HUNG", mc.hung_detail(1, 2, 3, 2400))})
    assert mc.main(["--raise-control-floor", str(_measure(tmp_path / "m", rows))]) == 1
    assert floor.read_text(encoding="utf-8") == before
    out = capsys.readouterr().out
    assert (f"✗ {stuck}: HUNG at 500 sequences (round 1 of 2, seed 3, past 2400s) — no verdict, the floor "
            "rises over none") in out and "the control floor stays at 2" in out


@pytest.mark.parametrize("examples,rounds", [(60, 2), (500, 1)])
def test_a_raise_below_the_floor_s_budget_is_refused(floor, tmp_path, capsys, examples, rounds):
    before = floor.read_text(encoding="utf-8")
    gate = _measure(tmp_path / "gate", _all())
    rows = [_row(mid, "CAUGHT", f"{rounds}/{rounds} (3s)") for mid, *_ in mc.CONTROL]
    small = _measure(tmp_path / "small", rows, examples=examples, rounds=rounds)
    assert mc.main(["--raise-control-floor", str(gate), str(small)]) == 1
    assert floor.read_text(encoding="utf-8") == before
    assert (f"measure at {examples} sequences, {rounds} rounds is below the control floor "
            "budget of 500 sequences, 2 rounds") in capsys.readouterr().out


@pytest.mark.parametrize("broken", ["missing", "twice", "budgets", "no_control"])
def test_a_measure_not_whole_raises_nothing(floor, tmp_path, capsys, broken):
    before, where = floor.read_text(encoding="utf-8"), tmp_path / "m"
    rows = _all()
    if broken == "missing":
        _shard(where, "control-1", rows[:3], control=True)
    elif broken == "twice":
        _shard(where, "control-1", rows + rows[:1], control=True)
    elif broken == "budgets":
        _shard(where, "control-1", rows[:2], control=True, n=2)
        _shard(where, "control-2", rows[2:], control=True, k=2, n=2, examples=60)
    else:
        _shard(where, "mutants-1", [_row("M0")], control=False)
    assert mc.main(["--raise-control-floor", str(where)]) == 1
    assert floor.read_text(encoding="utf-8") == before and "✗" in capsys.readouterr().out


# ── the reasons: written, marked, checked before a push ─────────────────────────────────────

def _faults(doc):
    return CTL.faults(CTL.check(doc), {m[0] for m in _control()})


def test_a_survivor_without_its_reason_is_a_fault():
    assert _faults(_floor_doc(survivors={"C2": "DRAW: at times"})) == [
        "C3: a control mutant out of the floor, without its reason (scripts/mutants/control.json, survivors)"]


def test_a_reason_without_its_mark_is_a_fault():
    (fault,) = _faults(_floor_doc(survivors={"C2": "DRAW: at times", "C3": "it just survives"}))
    assert fault.startswith("C3: its reason opens with no mark (DRAW, BLIND, TO UNDERSTAND")


def test_a_reason_for_a_floor_mutant_or_for_none_is_a_fault():
    doc = _floor_doc(survivors={"C1": "DRAW: x", "C2": "DRAW: x", "C3": "TO UNDERSTAND: x", "C9": "DRAW: x"})
    assert [f.split(":")[0] for f in _faults(doc)] == ["C1", "C9"]


def test_mutant_anchors_holds_the_floor_s_file(floor, monkeypatch):
    tracked = {CTL.FILE}
    assert anchors.floor_faults(mc, tracked) == []
    assert anchors.floor_faults(mc, set()) == [f"{CTL.FILE}: not tracked by git: the gate's total would hold no floor"]
    floor.write_text(json.dumps(_floor_doc(survivors={"C2": "DRAW: x"})), encoding="utf-8")
    assert anchors.floor_faults(mc, tracked) == [
        "C3: a control mutant out of the floor, without its reason (scripts/mutants/control.json, survivors)"]
    floor.write_text("{", encoding="utf-8")
    (fault,) = anchors.floor_faults(mc, tracked)
    assert fault.startswith(f"{CTL.FILE}: ") and "no JSON" in fault


def test_the_floor_needs_nothing_installed():
    """The gate's total runs with the runner's python3, nothing installed: the floor's rules import the
    standard library only."""
    proc = subprocess.run([sys.executable, "-I", "-S", "-c",
                           "import runpy; runpy.run_path('scripts/control_floor.py')"], cwd=ROOT,
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
