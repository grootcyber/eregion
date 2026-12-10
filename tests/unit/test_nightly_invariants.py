"""NGT1 (#1310): a counterexample of the nightly invariants opens its issue (scripts/nightly_invariants.py).

No call to GitHub: a fake `gh` answers from the test's world (a run, its jobs, their logs, the week's runs, the
open issues) and records every call. The logs are written as the API gives them (a timestamp before each line,
a step begun by its group), with the lines the run really writes: the seed said by tests/unit/hypothesis_seed.py,
the watchdog's words (tests/unit/invariant_watchdog.py), pytest's short summary, GitHub's line for a step cut.
And the workflow as Jonathan pushed it (NGT1b, PR #1476): invariants.yml's `issues` job holds the rules of
tests/unit/test_workflows.py; CODEOWNERS owns what that job runs.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from . import invariant_budget as ib
from .hypothesis_seed import said

ROOT = Path(__file__).resolve().parents[2]
SLUG = "owner/repo"
NOW = datetime(2026, 11, 29, 5, 30, tzinfo=timezone.utc)
SHA = "ab" * 20
LOG_FLAG = "--allow-escape-sequences"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ni = _load("nightly_invariants", ROOT / "scripts" / "nightly_invariants.py")


# ── The logs, as the API gives them ────────────────────────────────────────────────────────────────

def _stamped(lines: list[str]) -> str:
    return "".join(f"2026-11-28T03:{17 + i // 60:02d}:{i % 60:02d}.1234567Z {line}\n" for i, line in enumerate(lines))


def _step(path: str, output: list[str], examples: int = 10000) -> list[str]:
    return [f"##[group]Run python -m pytest {path} -q -s", f"python -m pytest {path} -q -s",
            "shell: /usr/bin/bash -e {0}", "env:", "  GLORFINDEL_INVARIANT_DB: .hypothesis-invariants",
            f"  GLORFINDEL_INVARIANT_EXAMPLES: {examples}", "  EREGION_HYPOTHESIS_SEED: draw", "##[endgroup]",
            *output]


AZURE, AWS = "tests/unit/test_invariants.py", "tests/unit/test_invariants_aws.py"
# A failure's own words name a fake VM, an address, a GUID, an Azure path and an e-mail: never written.
LEAKY = ("vm-web-01's older-version state on 10.0.0.5 under /subscriptions/00000000-0000-0000-0000-000000000000/"
         "resourceGroups/rg-x, told to ops@example.com")


def green(seed: int = 11) -> list[str]:
    return [said(seed), "." * 3, "1 passed in 3600.12s"]


def broken(invariant: str, seed: int = 570502938) -> list[str]:
    return [said(seed), "F", "=" * 20 + " FAILURES " + "=" * 20, "_" * 10 + " TestIsolation.runTest " + "_" * 10,
            "state = IsolationMachine()", "state.isolate(vm='vm-web-01')",
            f"E       AssertionError: {invariant}: a partial release made {LEAKY}",
            "--- Hypothesis seed (SEED1) ---", said(seed),
            "=" * 10 + " short test summary info " + "=" * 10,
            f"FAILED tests/unit/test_invariants.py::TestIsolation::runTest - AssertionError: {invariant}: {LEAKY}",
            "1 failed in 4100.55s", "##[error]Process completed with exit code 1."]


def raised(kind: str = "KeyError", seed: int = 4242) -> list[str]:
    return [said(seed), "F", f"E       {kind}: '{LEAKY}'",
            f"FAILED tests/unit/test_invariants.py::TestIsolation::runTest - {kind}: '{LEAKY}'",
            "1 failed in 100.00s", "##[error]Process completed with exit code 1."]


def cut(seed: int = 836401501) -> list[str]:
    return [said(seed), "collected 1 item",
            "=== CI13 watchdog: 115.0 min since the run began (GLORFINDEL_INVARIANT_WATCHDOG=115), "
            "test_invariants.py::TestIsolation::runTest still running ===",
            f"seed {seed} — replay: EREGION_HYPOTHESIS_SEED={seed} python -m pytest <the same tests>",
            "##[error]The action 'Isolation, release, blocks, reassertion, crashes, a world that moves' has timed out "
            "after 125 minutes."]


def job_log(azure: list[str] | None, aws: list[str] | None = None) -> str:
    lines = ["##[group]Run actions/checkout@v5", "##[endgroup]", "##[group]Run bash scripts/retry.sh python -m pip",
             "##[endgroup]"]
    if azure is not None:
        lines += _step(AZURE, azure)
    if aws is not None:
        lines += _step(AWS, aws)
    return _stamped(lines + ["Post job cleanup."])


# ── A fake gh ──────────────────────────────────────────────────────────────────────────────────────

class World:
    """The repository as `gh api` sees it: runs {id: (run, jobs)}, logs {job id: text}, issues, and every call."""

    def __init__(self):
        self.runs: dict[int, tuple[dict, list[dict]]] = {}
        self.logs: dict[int, str] = {}
        self.issues: list[dict] = []
        self.calls: list[tuple[list[str], str | None]] = []
        self.fail: set[str] = set()
        self.log_errors: dict[bool, str] = {}
        self._job = 100

    def night(self, run_id: int, day: str, linux: str | None, mac: str | None = None, *, event: str = "schedule",
              status: str = "completed", conclusions: tuple = (None, None)) -> None:
        jobs = []
        for system, log, conclusion in (("ubuntu", linux, conclusions[0]), ("macos", mac, conclusions[1])):
            self._job += 1
            jobs.append({"id": self._job, "name": f"invariants ({system}-latest)",
                         "conclusion": conclusion or ("success" if log is None else "failure")})
            if log is not None:
                self.logs[self._job] = log
        run = {"id": run_id, "path": ".github/workflows/invariants.yml", "event": event, "status": status,
               "created_at": f"{day}T03:17:20Z", "head_sha": SHA}
        self.runs[run_id] = (run, jobs)

    def sliced_night(self, run_id: int, day: str, slices: list[str | None], mac: str | None = None) -> None:
        """A night of NGT2 (#1941): Linux in slices (`invariants (ubuntu-latest, slice N)`, each its log, None: green),
        macOS one job."""
        self.night(run_id, day, None, mac)
        run, jobs = self.runs[run_id]
        jobs[:] = [j for j in jobs if "macos" in j["name"]]
        for n, log in enumerate(slices, start=1):
            self._job += 1
            jobs.append({"id": self._job, "name": f"invariants (ubuntu-latest, slice {n})",
                         "conclusion": "success" if log is None else "failure"})
            if log is not None:
                self.logs[self._job] = log
        jobs.append({"id": 1, "name": "database", "conclusion": "success"})

    def bot_issue(self, number: int, name: str, klass: str, **kw) -> None:
        self.issues.append({"number": number, "state": "open", "user": {"login": "github-actions[bot]"},
                            "body": "text\n" + ni.key_text(name, klass), **kw})

    def gh(self, args: list[str], stdin: str | None = None) -> str:
        self.calls.append((list(args), stdin))
        if args[0] in self.fail:
            raise ni.GitHubError(f"gh {args[0]}: HTTP 502")
        if args[0] == "issue":
            assert "--repo" in args and args[args.index("--repo") + 1] == SLUG, args
            return "https://github.com/owner/repo/issues/900\n" if args[1] == "create" else ""
        assert args[0] == "api", args
        path = next(a for a in args[1:] if a.startswith("repos/"))
        assert path.startswith(f"repos/{SLUG}/"), path
        rest = path[len(f"repos/{SLUG}/"):]
        if rest.startswith("issues?"):
            assert "state=open" in rest and "--paginate" in args, args
            return "\n".join(json.dumps({"number": i["number"], "body": i["body"], "pull_request": i.get("pull_request"),
                                         "user": i["user"]}) for i in self.issues if i["state"] == "open")
        if rest.startswith("actions/workflows/invariants.yml/runs?"):
            return json.dumps({"workflow_runs": [r for r, _ in self.runs.values() if r["event"] == "schedule"]})
        if rest.startswith("actions/jobs/"):
            error = self.log_errors.get(LOG_FLAG in args)
            if error is not None:
                raise ni.GitHubError(error)
            return self.logs[int(rest.split("/")[2])]
        parts = rest.split("?")[0].split("/")       # actions/runs/ID[/jobs]
        run, jobs = self.runs[int(parts[2])]
        return json.dumps({"jobs": jobs} if len(parts) > 3 else run)

    def writes(self) -> list[tuple[list[str], str | None]]:
        return [(a, s) for a, s in self.calls if a[0] == "issue"]


@pytest.fixture
def world():
    return World()


def run(world: World, *args: str, run_id: int = 7, summary: Path | None = None) -> int:
    argv = ["issues", "--repo", SLUG, "--run-id", str(run_id), *args]
    if summary is not None:
        argv += ["--summary", str(summary)]
    return ni.main(argv, gh=world.gh, now=NOW, env={})


# ── The issue opened ───────────────────────────────────────────────────────────────────────────────

def test_a_counterexample_opens_its_issue_with_its_invariant_class_seed_replay_and_run(world):
    world.night(7, "2026-11-28", job_log(broken("I7"), green()))
    assert run(world) == 0
    ((args, text),) = world.writes()
    assert args[:2] == ["issue", "create"] and args[args.index("--title") + 1] == "Invariant night: I7, counterexample"
    assert "**Invariant**: I7" in text and "**Class**: counterexample" in text
    assert "| the simulated Azure machine, Linux | 570502938 | 10000 |" in text
    assert ("CI=true EREGION_HYPOTHESIS_SEED=570502938 GLORFINDEL_INVARIANT_EXAMPLES=10000 python -m pytest "
            "tests/unit/test_invariants.py -q -s") in text
    assert "[run 7](https://github.com/owner/repo/actions/runs/7), commit `abababababab`" in text
    assert "`tests/unit/test_invariant_regressions.py`" in text
    assert text.rstrip().endswith('<!-- eregion-invariant-night: {"name":"I7","class":"counterexample"} -->')
    assert ni.parse_key(text) == ("I7", "counterexample")


def test_the_same_invariant_on_both_systems_and_machines_is_one_issue(world):
    world.night(7, "2026-11-28", job_log(broken("I7", seed=1), broken("I7", seed=2)), job_log(broken("I7", seed=3)))
    run(world)
    ((args, text),) = world.writes()
    assert args[1] == "create"
    for row in ("| the simulated Azure machine, Linux | 1 |", "| the simulated AWS machine, Linux | 2 |",
                "| the simulated Azure machine, macOS | 3 |"):
        assert row in text, row
    assert "tests/unit/test_invariants_aws.py -q -s" in text and "`tests/unit/test_invariant_regressions_aws.py`" in text


# ── The night in two slices (NGT2, #1941) ─────────────────────────────────────────────────────────────

def _batch_red(invariant: str, seed: int, batch_seed_of: int = 3) -> list[str]:
    """A red under a time budget: the machine's own line (tests/unit/invariant_budget.py) before pytest's end."""
    count = ib.Count("Azure machine", 5000, 1000, False, 900.0, 6600.0, seed, 2)
    line = count.red(batch_seed_of, 1000, 500, ib.batch_seed(seed, batch_seed_of), AZURE)
    out = broken(invariant, seed)
    return out[:-3] + [line] + out[-3:]


def test_both_slices_are_read_each_its_invariant_its_issue(world):
    world.sliced_night(7, "2026-11-28", [job_log(broken("I7", seed=1)), job_log(broken("I11", seed=2))])
    assert run(world) == 0
    texts = {a[a.index("--title") + 1]: t for a, t in world.writes()}
    assert set(texts) == {"Invariant night: I7, counterexample", "Invariant night: I11, counterexample"}
    assert "| the simulated Azure machine, Linux, slice 1 | 1 | 10000 |" in texts["Invariant night: I7, counterexample"]
    assert "| the simulated Azure machine, Linux, slice 2 | 2 | 10000 |" in texts["Invariant night: I11, counterexample"]


def test_the_same_invariant_in_both_slices_and_macos_is_one_issue_and_one_row_of_the_week(world, tmp_path):
    world.sliced_night(7, "2026-11-28", [job_log(broken("I7", seed=1)), job_log(broken("I7", seed=2))],
                       job_log(broken("I7", seed=3)))
    summary = tmp_path / "summary.md"
    run(world, summary=summary)
    ((args, text),) = world.writes()
    assert args[1] == "create"
    for row in ("| the simulated Azure machine, Linux, slice 1 | 1 |", "| the simulated Azure machine, Linux, slice 2 | 2 |",
                "| the simulated Azure machine, macOS | 3 |"):
        assert row in text, row
    for seed in (1, 2, 3):
        assert f"EREGION_HYPOTHESIS_SEED={seed} " in text
    assert "| counterexample | 1 | 11-28: I7 (Azure, macOS) ; 11-28: I7 (Azure, Linux) |" in summary.read_text()


def test_a_red_batch_under_the_budget_is_replayed_by_its_own_seed_and_size(world):
    world.sliced_night(7, "2026-11-28", [None, job_log(_batch_red("I7", seed=99))])
    run(world)
    ((_, text),) = world.writes()
    seed = ib.batch_seed(99, 3)
    assert f"| the simulated Azure machine, Linux, slice 2 | {seed} | 500 |" in text
    assert (f"CI=true EREGION_HYPOTHESIS_SEED={seed} GLORFINDEL_INVARIANT_EXAMPLES=500 python -m pytest "
            "tests/unit/test_invariants.py -q -s") in text


# ── A job of no name expected (NGT2b, #1945) ──────────────────────────────────────────────────────────

def test_a_job_of_no_name_expected_that_did_not_succeed_is_unread_by_its_name(world):
    """A machine's job renamed in the workflow, red: never passed over, the night never counted green."""
    world.night(7, "2026-11-28", None)
    world.runs[7][1].append({"id": 5, "name": "invariants (ubuntu-latest) renamed", "conclusion": "failure"})
    night = ni.read_night(world.gh, SLUG, 7)
    assert night.unread == ["invariants (ubuntu-latest) renamed: a job of no name expected, failure, not read"]
    assert night.reds == []
    assert not any("actions/jobs/5/" in " ".join(a) for a, _ in world.calls)     # its log never read
    assert "(1 scheduled night(s) read, 0 green, 1 unread)" in ni.week_text([night], 7)
    assert run(world) == 1 and world.writes() == []


def test_a_green_job_of_another_name_and_the_nights_other_jobs_are_passed_over(world):
    """A job that succeeded carries no red: passed over, whatever its name. The night's other jobs (`issues`,
    running while it reads; the merge of the databases, NGT2's patch) hold no machine: never read, even red."""
    world.sliced_night(7, "2026-11-28", [None, None])
    world.runs[7][1].extend([{"id": 5, "name": "a job added later", "conclusion": "success"},
                             {"id": 6, "name": "the night's database, both slices", "conclusion": "failure"},
                             {"id": 8, "name": "a counterexample of the night, an issue", "conclusion": None}])
    night = ni.read_night(world.gh, SLUG, 7)
    assert (night.unread, night.reds) == ([], [])
    assert run(world) == 0


def test_every_job_the_workflow_names_is_one_the_script_expects():
    """The night's jobs as invariants.yml names them (a machine's, by the matrix; the others, fixed): each one
    the script reads or passes over by name — a job renamed there fails here first, never a night green."""
    jobs = yaml.safe_load((ROOT / ".github" / "workflows" / "invariants.yml").read_text(encoding="utf-8"))["jobs"]
    for key, job in jobs.items():
        name = str(job.get("name") or key)
        if "${{" in name:
            assert key == "invariants" and name.startswith("invariants (${{ matrix.os }}"), name
        else:
            assert name in ni.OTHER_JOBS, name


def test_hypothesis_s_explanation_is_no_exception():
    """r2 of NGT2: the explain phase draws `| Explanation:` in a group, like a sub-exception — no `error`."""
    lines = [said(3),
             "E   ExceptionGroup: Hypothesis found 2 distinct failures. (2 sub-exceptions)",
             "E     +-+---------------- 1 ----------------",
             f"E       | AssertionError: I7: {LEAKY}",
             "E       | Explanation:",
             "E       |     These lines were always and only run by failing examples:",
             "E       |         /home/runner/work/eregion/glorfindel/x.py:12",
             "E       +---------------- 2 ----------------",
             f"E       | KeyError: '{LEAKY}'",
             "E       +------------------------------------",
             "FAILED tests/unit/test_invariants.py::TestIsolation::runTest - ExceptionGroup: Hypothesis found 2",
             "1 failed in 9.00s"]
    assert [(r.klass, r.name) for r in ni.judge_step("azure", "ubuntu", lines)] == [("counterexample", "I7"),
                                                                                    ("error", "KeyError")]
    assert [r.name for r in ni.judge_step("azure", "ubuntu", lines[:3] + lines[4:])] == ["KeyError"]


def test_two_invariants_and_an_error_of_the_machine_are_three_issues(world):
    world.night(7, "2026-11-28", job_log(broken("I11"), broken("I7")), job_log(raised("KeyError")))
    run(world)
    titles = sorted(a[a.index("--title") + 1] for a, _ in world.writes())
    assert titles == ["Invariant night: I11, counterexample", "Invariant night: I7, counterexample",
                      "Invariant night: KeyError, error of the machine"]


# ── A later night comments, never one more issue ───────────────────────────────────────────────────

def test_a_later_night_comments_the_open_issue_and_opens_none(world):
    world.bot_issue(42, "I7", "counterexample")
    world.bot_issue(57, "I7", "counterexample")          # a double a human made: the lowest is commented
    world.night(8, "2026-11-29", job_log(broken("I7", seed=99)))
    assert run(world, run_id=8) == 0
    ((args, text),) = world.writes()
    assert args[:3] == ["issue", "comment", "42"]
    assert text.startswith("The night of 2026-11-29 sees **I7** (counterexample) again: [run 8]")
    assert "EREGION_HYPOTHESIS_SEED=99 " in text and "eregion-invariant-night" not in text


def test_the_same_invariant_in_another_class_is_its_own_issue(world):
    world.bot_issue(42, "I7", "error")
    world.night(8, "2026-11-29", job_log(broken("I7")))
    run(world, run_id=8)
    assert [a[1] for a, _ in world.writes()] == ["create"]


@pytest.mark.parametrize("issue", [
    {"user": {"login": "someone"}},                                   # anyone else's: never read
    {"state": "closed"},                                              # fixed: the counterexample back opens anew
    {"pull_request": {"url": "x"}},                                   # a pull request carrying the key
    {"body": '<!-- eregion-invariant-night: {"name":"I7"} -->'},      # a key of the wrong shape
    {"body": '<!-- eregion-invariant-night: {"name":"I7","class":"timeout"} -->'},
    {"body": '<!-- eregion-invariant-night: {"name":"I7 x","class":"counterexample"} -->'},
])
def test_only_the_bots_open_issue_with_a_key_of_its_shape_is_commented(world, issue):
    world.bot_issue(42, "I7", "counterexample")
    world.issues[0].update(issue)
    world.night(8, "2026-11-29", job_log(broken("I7")))
    run(world, run_id=8)
    assert [a[1] for a, _ in world.writes()] == ["create"]


# ── The text: neutral ──────────────────────────────────────────────────────────────────────────────

def test_nothing_of_the_logs_free_text_reaches_an_issue(world):
    world.bot_issue(42, "I11", "counterexample")
    world.night(7, "2026-11-28", job_log(broken("I7"), raised()), job_log(broken("I11")))
    run(world)
    assert len(world.writes()) == 3
    for args, text in world.writes():
        whole = " ".join(args) + "\n" + text
        assert ni.neutral(whole) == []
        for word in ("vm-web-01", "10.0.0.5", "00000000-0000", "/subscriptions/", "rg-x", "example.com",
                     "partial release", "IsolationMachine"):
            assert word not in whole, word


@pytest.mark.parametrize("text, said_", [
    ("seen on 10.1.2.3", "an IPv4 address"),
    ("id 0a1b2c3d-0000-4000-8000-00000000abcd", "a GUID"),
    ("at /subscriptions/x/resourceGroups/y", "an Azure path"),
    ("ask ops@example.com", "an e-mail address"),
    ('<!-- eregion-pip-audit: {"package":"x"} -->', "another workflow's key"),
    ("<!-- hidden -->", "a comment other than its key"),
])
def test_neutral_says_what_a_text_must_never_say(text, said_):
    assert said_ in ni.neutral(text)
    assert ni.neutral("Invariant night: I7, counterexample\n" + ni.key_text("I7", "counterexample")) == []


def test_a_text_that_is_not_neutral_is_never_written(world):
    done, failed = ni.write(world.gh, SLUG, [("create", "Invariant night: I7", "seen on 10.1.2.3")], dry_run=False)
    assert failed and world.writes() == [] and "an IPv4 address" in done[0]


# ── --dry-run ──────────────────────────────────────────────────────────────────────────────────────

def test_a_dry_run_reads_github_and_writes_nothing_there(world, capsys):
    world.bot_issue(42, "I11", "counterexample")
    world.night(7, "2026-11-28", job_log(broken("I7")), job_log(broken("I11")))
    assert run(world, "--dry-run") == 0
    assert world.writes() == [] and world.calls                       # read, never written
    out = capsys.readouterr().out
    assert "dry run: would create Invariant night: I7, counterexample" in out and "dry run: would comment 42" in out


# ── The classes of a red ───────────────────────────────────────────────────────────────────────────

def test_a_step_cut_by_its_bound_is_a_timeout_and_opens_no_issue(world):
    world.night(7, "2026-11-28", job_log(cut(), green()))
    assert run(world) == 0 and world.writes() == []
    assert ni.judge_job("invariants (ubuntu-latest)", "failure", job_log(cut())) == [
        ni.Red("timeout", "", "azure", "ubuntu", 836401501, 10000)]


@pytest.mark.parametrize("conclusion, log, klass", [
    ("cancelled", job_log(["collected 1 item"]), "timeout"),          # the job's own bound
    ("failure", job_log(["collected 1 item", "Killed"]), "other"),    # pytest killed, no bound said
    ("failure", job_log(None), "other"),                              # the install failed: no machine ran
    ("failure", job_log(["1 error in 2.00s"]), "other"),              # a collection error
])
def test_a_red_outside_the_properties_is_said_by_its_class(conclusion, log, klass):
    (red,) = ni.judge_job("invariants (macos-latest)", conclusion, log)
    assert red.klass == klass and red.name == "" and red.system == "macos"


@pytest.mark.parametrize("words, invariant", [
    ("I3 (said): unblock said not_found", "I3"),            # the night of 25/11, read as an error before
    ("I5Q: the quarantine opened", "I5"),
    ("L1 for a block (L1Qs): gone", "L1"),
    ("I7b (#1265, seed 1048 at 60): a partial release", "I7"),
    ("I11: operations stuck (deadlock?)", "I11"),
])
def test_an_invariant_is_read_however_the_machine_words_it(words, invariant):
    (red,) = ni.judge_step("azure", "macos", [said(5), f"E   AssertionError: {words} {LEAKY}", "1 failed in 9.00s"])
    assert (red.klass, red.name) == ("counterexample", invariant)


def test_a_green_job_or_a_green_step_has_no_red():
    assert ni.judge_job("invariants (ubuntu-latest)", "success", job_log(broken("I7"))) == []
    assert ni.judge_job("invariants (ubuntu-latest)", "failure", job_log(green(), broken("I3"))) == [
        ni.Red("counterexample", "I3", "aws", "ubuntu", 570502938, 10000)]
    assert ni.judge_job("lint + tests (py3.12)", "failure", job_log(broken("I7"))) == []


def test_not_an_invariants_run_writes_nothing(world):
    world.night(7, "2026-11-28", job_log(broken("I7")))
    world.runs[7][0]["path"] = ".github/workflows/ci.yml"
    assert run(world) == 1 and world.writes() == []


def test_an_exception_beside_an_invariant_is_an_error_of_the_machine_too():
    """A group that holds an invariant's assertion and a KeyError, and another test of the file that crashed:
    each is said, never lost behind the invariant (the review of 3b8111be). A line of code inside a
    sub-traceback is no exception."""
    lines = [said(3),
             "E   ExceptionGroup: Hypothesis found 2 distinct failures. (2 sub-exceptions)",
             "E     +-+---------------- 1 ----------------",
             "E       | Traceback (most recent call last):",
             'E       |   File "tests/unit/test_invariants.py", line 4100, in every_claim_is_true',
             "E       |     else:",
             f"E       | AssertionError: I3 (said): {LEAKY}",
             "E       +---------------- 2 ----------------",
             f"E       | KeyError: '{LEAKY}'",
             "E       +------------------------------------",
             "FAILED tests/unit/test_invariants_aws.py::test_aws_invariants - ExceptionGroup: Hypothesis found 2",
             f"FAILED tests/unit/test_invariants_aws.py::test_a_plain_test - TypeError: {LEAKY}",
             "2 failed in 9.00s"]
    reds = ni.judge_step("aws", "ubuntu", lines)
    assert [(r.klass, r.name) for r in reds] == [("counterexample", "I3"), ("error", "KeyError"),
                                                  ("error", "TypeError")]
    # without an invariant, a group still says what it holds; a wrapper alone says « Exception »
    assert [r.name for r in ni.judge_step("aws", "ubuntu", lines[:6] + lines[7:])] == ["KeyError", "TypeError"]
    assert [r.name for r in ni.judge_step("aws", "ubuntu", [
        "FAILED x.py::t - hypothesis.errors.FlakyFailure: x", "1 failed in 1.00s"])] == ["Exception"]


def test_the_replay_says_a_workstation_counts_the_seed_alone(world):
    world.night(7, "2026-11-28", job_log(broken("I7")))
    run(world)
    ((_, text),) = world.writes()
    assert "Replay it on a workstation, where only the seed counts" in text
    assert "is replayed only by a dispatch on GitHub" in text and "saved from Linux" in text
    assert "replays first" not in text


# ── An answer of another shape (exit 1), a call that failed (exit 2) ───────────────────────────────

def _answer(world: World, when, answer):
    """The world's gh, its answer replaced for the calls `when` picks: a text, or an exception raised."""
    calls = world.gh

    def gh(args, stdin=None):
        if when(args):
            world.calls.append((list(args), stdin))
            if isinstance(answer, Exception):
                raise answer
            return answer
        return calls(args, stdin)
    return gh


RUN_CALL = lambda a: a[0] == "api" and a[1] == f"repos/{SLUG}/actions/runs/7"            # noqa: E731
JOBS_CALL = lambda a: a[0] == "api" and a[1].startswith(f"repos/{SLUG}/actions/runs/7/jobs")   # noqa: E731
LOG_CALL = lambda a: a[0] == "api" and any(x.startswith(f"repos/{SLUG}/actions/jobs/") for x in a)  # noqa: E731
WEEK_CALL = lambda a: a[0] == "api" and "/workflows/invariants.yml/runs" in a[1]          # noqa: E731
ISSUES_CALL = lambda a: a[0] == "api" and any(x.startswith(f"repos/{SLUG}/issues") for x in a)   # noqa: E731


@pytest.mark.parametrize("when, answer, code, written", [
    (RUN_CALL, ni.GitHubError("gh api: HTTP 502"), 2, False),     # the run not read: a call failed
    (RUN_CALL, "<html>", 1, False),                                 # not JSON
    (RUN_CALL, "[]", 1, False),                                     # JSON, not an object
    (JOBS_CALL, '"jobs"', 1, False),
    (JOBS_CALL, '{"jobs": {"id": 1}}', 1, False),                   # its jobs not a list
    (LOG_CALL, ni.GitHubError("gh api: HTTP 410"), 2, False),       # a log not read: said, nothing to open
    (WEEK_CALL, "[1, 2]", 1, True),                                 # the week of another shape: the issue still
    (WEEK_CALL, ni.GitHubError("gh api: HTTP 502"), 2, True),
    (ISSUES_CALL, "{not json", 1, False),                           # the open issues unread: nothing written
    (ISSUES_CALL, ni.GitHubError("gh api: HTTP 502"), 2, False),
])
def test_an_answer_of_another_shape_is_not_a_call_that_failed(world, when, answer, code, written):
    world.night(7, "2026-11-28", job_log(broken("I7")))
    gh = _answer(world, when, answer)
    assert ni.main(["issues", "--repo", SLUG, "--run-id", "7"], gh=gh, now=NOW, env={}) == code
    assert bool(world.writes()) is written


def test_runner_requires_the_escape_sequences_flag(world):
    world.night(7, "2026-11-28", job_log(broken("I7")))
    world.log_errors[False] = (
        "the response contains terminal escape sequences; pass --allow-escape-sequences to output it anyway"
    )
    assert run(world) == 0
    ((args, body),) = world.writes()
    assert args[:2] == ["issue", "create"] and "**Invariant**: I7" in body


def test_old_gh_retries_the_log_once_without_the_flag(world):
    world.night(7, "2026-11-28", job_log(broken("I7")))
    world.log_errors[True] = "unknown flag: --allow-escape-sequences"
    assert run(world) == 0
    path = f"repos/{SLUG}/actions/jobs/101/logs"
    assert [args for args, _ in world.calls if LOG_CALL(args)] == [["api", path, LOG_FLAG], ["api", path]]
    ((args, body),) = world.writes()
    assert args[:2] == ["issue", "create"] and "**Invariant**: I7" in body


@pytest.mark.parametrize("error", ["HTTP 502", "\x1b[31mHTTP 502\x1b[0m\r"])
def test_other_log_errors_are_reported_without_retry_or_controls(world, capsys, error):
    world.night(7, "2026-11-28", job_log(broken("I7")))
    world.log_errors[True] = error
    message = "invariants (ubuntu-latest): its log not read (HTTP 502)"
    night = ni.read_night(world.gh, SLUG, 7)
    assert night.unread == [message] and night.gh_failed
    world.calls.clear()
    assert run(world) == 2
    assert [args for args, _ in world.calls if LOG_CALL(args)] == [
        ["api", f"repos/{SLUG}/actions/jobs/101/logs", LOG_FLAG]
    ]
    assert world.writes() == []
    out = capsys.readouterr().out
    assert f"- {message}\n" in out
    assert all(c.isprintable() or c in "\t\n" for c in out)


def test_colored_log_matches_plain_reds_and_writes_neutral_text(world, capsys, tmp_path):
    plain = job_log(broken("I7"), raised())
    colored = plain.replace("FAILED ", "\x1b[36;1mFAI\x01LED ")
    colored = colored.replace(" - KeyError:", " - Key\x1b]0;window title\x07Error:")
    colored = colored.replace(" failed in ", " failed\x9b0m in ")
    colored = colored.replace("s\n", "s\x1b[0m\r\n")
    world.night(7, "2026-11-28", plain)
    expected = ni.read_night(world.gh, SLUG, 7).reds
    assert {(red.klass, red.name) for red in expected} == {("counterexample", "I7"), ("error", "KeyError")}
    world.logs[101] = colored
    assert ni.read_night(world.gh, SLUG, 7).reds == expected

    summary = tmp_path / "summary.md"
    assert run(world, summary=summary) == 0
    assert len(world.writes()) == 2
    captured = capsys.readouterr()
    texts = [captured.out, captured.err, summary.read_text(encoding="utf-8")]
    for args, body in world.writes():
        texts += [args[args.index("--title") + 1], body]
    for text in texts:
        assert all(c.isprintable() or c in "\t\n" for c in text)
        assert "window title" not in text
        assert ni.neutral(text) == []


def test_a_job_without_its_id_is_said_of_another_shape_and_the_others_read(world):
    world.night(7, "2026-11-28", job_log(broken("I7")), job_log(broken("I11")))
    world.runs[7][1][0]["id"] = "101; x"
    assert run(world) == 1
    assert [a[a.index("--title") + 1] for a, _ in world.writes()] == ["Invariant night: I11, counterexample"]


@pytest.mark.parametrize("answer", ["[]", '"x"', "3", "null"])
def test_json_wants_an_object(answer):
    with pytest.raises(ni.Unexpected):
        ni._json(lambda args: answer, ["api", "x"])
    assert issubclass(ni.Unexpected, RuntimeError) and not issubclass(ni.Unexpected, ni.GitHubError)


# ── The week's reds, by class ──────────────────────────────────────────────────────────────────────

def _week(world: World) -> None:
    world.night(1, "2026-11-21", job_log(broken("I3")))                       # 8 days before: out of the week
    world.night(2, "2026-11-23", None)
    world.night(3, "2026-11-24", job_log(cut()), conclusions=("failure", None))
    world.night(4, "2026-11-25", job_log(None))                               # the install failed
    world.night(5, "2026-11-26", job_log(cut()), job_log(cut()))
    world.night(6, "2026-11-27", job_log(broken("I11")))
    world.night(66, "2026-11-27", job_log(broken("I9")), event="workflow_dispatch")   # by hand: not a night
    world.night(67, "2026-11-28", job_log(broken("I5")), status="in_progress")        # not ended
    world.night(7, "2026-11-28", job_log(green(), broken("I7")))


def test_the_week_counts_the_nights_reds_by_class(world, tmp_path):
    _week(world)
    summary = tmp_path / "summary.md"
    run(world, summary=summary)
    text = summary.read_text(encoding="utf-8")
    assert "**The reds of the last 7 nights, by class** (6 scheduled night(s) read, 1 green)" in text
    assert "| counterexample | 2 | 11-27: I11 (Azure, Linux) ; 11-28: I7 (AWS, Linux) |" in text
    assert "| cut by its bound | 2 | 11-24: (Azure, Linux) ; 11-26: (Azure, Linux) ; 11-26: (Azure, macOS) |" in text
    assert "| another red | 1 | 11-25: (Linux) |" in text
    assert "| error of the machine | 0 | — |" in text
    assert "I3" not in text and "I9" not in text and "I5" not in text
    ((_, body),) = world.writes()
    assert "| cut by its bound | 2 |" in body                         # the issue says the week too


def test_the_week_alone_reads_and_writes_nothing(world, capsys):
    _week(world)
    assert ni.main(["week", "--repo", SLUG], gh=world.gh, now=NOW, env={}) == 0
    assert world.writes() == [] and "| counterexample | 2 | 11-27: I11 (Azure, Linux) ; 11-28: I7 (AWS, Linux) |" in \
        capsys.readouterr().out


# ── GitHub failing ─────────────────────────────────────────────────────────────────────────────────

def test_the_open_issues_unread_write_nothing_never_a_double(world):
    world.night(7, "2026-11-28", job_log(broken("I7")))
    calls = world.gh

    def gh(args, stdin=None):
        if args[0] == "api" and any(a.startswith(f"repos/{SLUG}/issues") for a in args):
            raise ni.GitHubError("gh api: HTTP 502")
        return calls(args, stdin)
    assert ni.main(["issues", "--repo", SLUG, "--run-id", "7"], gh=gh, now=NOW, env={}) == 2
    assert world.writes() == []


def test_a_github_error_on_one_issue_leaves_the_others_written(world):
    world.bot_issue(42, "I7", "counterexample")
    world.night(7, "2026-11-28", job_log(broken("I7"), broken("I11")))
    calls = world.gh

    def gh(args, stdin=None):
        if args[:2] == ["issue", "comment"]:
            world.calls.append((list(args), stdin))
            raise ni.GitHubError("gh issue: HTTP 502")
        return calls(args, stdin)
    assert ni.main(["issues", "--repo", SLUG, "--run-id", "7"], gh=gh, now=NOW, env={}) == 2
    assert [a[1] for a, _ in world.writes()] == ["create", "comment"]       # I11, then I7's comment


def test_the_repository_must_be_said(world):
    for env in ({}, {"GH_REPO": "x/y; rm -rf"}):
        with pytest.raises(SystemExit):
            ni.main(["issues", "--run-id", "7"], gh=world.gh, now=NOW, env=env)
    assert world.calls == []


# ── The workflow, applied (NGT1b) ──────────────────────────────────────────────────────────────────────
# Jonathan pushed the `issues` job and the script's CODEOWNERS line himself (PR #1476): the tests read them as
# they are, no longer a patch applied to a copy.

WORKFLOW = ROOT / ".github" / "workflows" / "invariants.yml"
CODEOWNERS = ROOT / ".github" / "CODEOWNERS"


def test_the_workflow_holds_its_issues_job_in_the_rules_of_the_workflows():
    from . import test_workflows as tw
    doc = tw._load(WORKFLOW)
    assert set(doc["jobs"]) == {"invariants", "database", "issues"}     # NGT2: both slices' database
    tw.check_invariant_issues(doc)
    assert [s["run"] for s in tw._steps(doc) if tw._chosen(str(s.get("run") or ""))] == []
    assert {("invariants.yml", a) for a in tw._actions(doc) if not tw.PINNED.match(a)} <= tw.TAGGED_WITHOUT_SECRETS
    # the machines' job keeps the workflow's `contents: read`, and never runs the script
    machines = doc["jobs"]["invariants"]
    assert "permissions" not in machines
    assert not any(tw.NIGHTLY_SCRIPT in str(s.get("run") or "") for s in machines["steps"])


def test_the_codeowners_owns_what_the_job_runs():
    from . import test_codeowners as tc
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = doc["jobs"]["issues"]
    assert tc.credential(doc, job)
    ran = tc.closure(ROOT, tc.job_files(ROOT, job))
    assert "scripts/nightly_invariants.py" in ran
    lines = [pattern for pattern, _ in tc.owned_lines(CODEOWNERS)]
    assert [rel for rel in ran if not any(tc.covers(p, rel) for p in lines)] == []
    assert tc.shadows(ROOT, "scripts/nightly_invariants.py") == []
