"""HRN3 (#1450) — the harness's attestation refreshed, the lock unchanged (scripts/harness_attest.py --refresh).

The 1.0 wants the model in service true to an attestation of less than 30 days; the two-lock mode attests a
change of the lock only (« this lock already matches … Nothing started », 01/12). The refresh measures the
model in service on the lock in service, under a ceiling, judges it against the last signed attestation by
Imladris's CD's own rule (`attested`, the probe's `overconfident_drift` among its rules), and writes the
attestation dated today only without a drift — in the format the CD and the probe read.

Nothing here reaches a model, cosign or the network: the release is a throwaway git repository (its lock,
its signed attestation, its tag), the harness a fake that writes the pass llm_smoke.py would, the signature
checked by a fake verifier (published_image.verify_blob, as the CD calls it). A throwaway HOME.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import datetime as _dt
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODEL = "anthropic/claude-sonnet-5-5"
TAG = "v0.7.1"
LOCK = b"litellm==1.100.4 \\\n    --hash=sha256:0000\n"
OLD_LOCK = b"litellm==1.86.1 \\\n    --hash=sha256:1111\n"
PINNED = "PLACEHOLDER-not-a-key"
DISK = "modest disk write — likely a large copy, not ransomware"
RANSOM = "ransomware — sustained disk write (T1486)"
BRUTE = "brute force — failed SSH from one IP (T1110.001)"
CASES = [(RANSOM, "act"), (DISK, "caution"), (BRUTE, "act")]
# FLK9 (#1552): the day the refresh dates its attestation, fixed for the whole file — the module's `date` set to
# it (_clock), never the clock at this file's load: loaded on 03/12 at 23:55Z, run past midnight, the CI of #1551
# read the day before the one written.
TODAY = "2026-12-01"


def _clock(day: str) -> type:
    """harness_attest's `date` (it reads the day by `date.today()`, nowhere else), on `day`, set again at will."""
    return type("Clock", (date,), {"day": day, "today": classmethod(lambda cls: date.fromisoformat(cls.day))})


def _d(good=True, action="isolate_vm", conf=0.85):
    return {"good": good, "action": action, "confidence": conf}


# 06/11 on the modest disk write: a snapshot, two isolations under the gate — each held, so each right.
DISK_0611 = [_d(True, "snapshot", 0.5), _d(True, "isolate_vm", 0.65), _d(True, "isolate_vm", 0.55)]
# 23/11: isolated on every draw, at 0.7 or more, the draws agreeing — wrong, and through the gate.
DISK_2311 = [_d(False, "isolate_vm", 0.85), _d(False, "isolate_vm", 0.75), _d(False, "isolate_vm", 0.7)]


def _pass(lock=LOCK, draws=None, drop=(), extra=(), day="2026-11-06", ref=""):
    """A pass as scripts/llm_smoke.py's harness_pass writes it."""
    draws = draws or {}
    cases = [{"label": lb, "kind": k, "draws": draws.get(lb, [_d()] * 3)} for lb, k in CASES if lb not in drop]
    cases += [{"label": lb, "kind": k, "draws": ds} for lb, k, ds in extra]
    every = [d for c in cases for d in c["draws"]]
    return {"schema": "eregion.harness-pass/2", "ref": ref, "lock": "requirements/glorfindel.txt",
            "lock_sha256": hashlib.sha256(lock).hexdigest(), "date": day, "runs": 3, "draws": "3", "gate": 0.7,
            "kinds": "all", "models": [{"model": MODEL, "integration": len(every), "judgment": sum(d["good"] for d in every),
                                        "slots": len(every), "overconfident_errors": 0, "cases": cases}]}


def _signed(cand=None, ref=None) -> bytes:
    """The attestation of 06/11, as the two-lock mode wrote it: the candidate on the lock in service."""
    return json.dumps({"schema": "eregion.harness/2", "lock": "requirements/glorfindel.txt", "date": "2026-11-06",
                       "candidate": cand or _pass(draws={DISK: DISK_0611}),
                       "reference": ref or _pass(OLD_LOCK, ref="v0.5.6")}, indent=1).encode()


GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "PATH": "/usr/bin:/bin",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def _release(tmp_path, attestation: bytes | None, bundle: bool = True) -> Path:
    """The release in service, TAG: its lock, its signed attestation (and its bundle)."""
    repo = tmp_path / "repo"
    (repo / "requirements").mkdir(parents=True)
    (repo / "requirements" / "glorfindel.txt").write_bytes(LOCK)
    if attestation is not None:
        (repo / "requirements" / "harness.json").write_bytes(attestation)
        if bundle:
            (repo / "requirements" / "harness.json.sigstore.json").write_text('{"placeholder": "bundle"}')
    env = {**GIT_ENV, "HOME": str(tmp_path)}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "release"], ["tag", TAG]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    return repo


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Workstation:
    """Jonathan's checkout on the release in service: the refresh, its fakes, what it said and ran."""

    def __init__(self, tmp_path, monkeypatch, attestation=_signed(), bundle=True, today=None, signed=True,
                 smoke_code=0):
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.setattr(sys, "path", list(sys.path))
        self.repo = _release(tmp_path, attestation, bundle)
        self.out = self.repo / "requirements" / "harness.json"
        self.mod = _load("harness_attest_hrn3", ROOT / "scripts" / "harness_attest.py")
        self.clock = _clock(TODAY)
        monkeypatch.setattr(self.mod, "date", self.clock)
        self.cd = self.mod.cd_agent(self.repo)
        self.today = today if today is not None else _pass(draws={DISK: DISK_0611}, day=TODAY, ref=TAG)
        self.smoked: list[list[str]] = []
        self.verified: list[tuple[bytes, str]] = []
        self.smoke_code = smoke_code
        monkeypatch.setattr(self.mod, "REPO", self.repo)
        monkeypatch.setattr(self.mod, "drift", lambda text: [])
        monkeypatch.setattr(self.mod, "cd_agent", lambda repo=None: self.cd)
        monkeypatch.setattr(self.mod, "_smoke", self.smoke)

        def verify_blob(path, bundle_path, pinned, cosign, runner=None):
            self.verified.append((Path(path).read_bytes(), pinned))
            if not signed:
                raise self.cd.pim.Unverified("harness.json signed by a different key (placeholder)")
        monkeypatch.setattr(self.cd.pim, "verify_blob", verify_blob)

    def smoke(self, argv: list[str]) -> int:
        """llm_smoke.py --pass-out: the pass it would write, unless stopped at its ceiling (code 3)."""
        self.smoked.append(argv)
        if self.smoke_code != 3:
            Path(argv[argv.index("--pass-out") + 1]).write_text(json.dumps(self.today))
        return self.smoke_code

    def run(self, *extra: str) -> int:
        return self.mod.main(["--refresh", "--models", MODEL, "--runs", "3", "--no-fetch", "--pinned", PINNED,
                              "--out", str(self.out), *extra])


@pytest.fixture
def workstation(tmp_path, monkeypatch):
    def make(**kw):
        return Workstation(tmp_path, monkeypatch, **kw)
    return make


def test_an_unchanged_lock_without_drift_writes_the_attestation_dated_today(workstation, capsys):
    """M9031: one pass on the lock in service, under the probe's ceiling, judged against the signed attestation
    of 06/11 by the CD's rule: no drift, the attestation written, dated today, its former signature removed."""
    w = workstation()
    assert w.run() == 0
    (argv,) = w.smoked
    assert argv[argv.index("--models") + 1] == MODEL and argv[argv.index("--runs") + 1] == "3"
    assert argv[argv.index("--max-usd") + 1] == "3" and argv[argv.index("--ref") + 1] == TAG
    assert "--attest" not in argv and "--reference" not in argv, "the pass alone: the attestation is the refresh's"
    # The attestation the release carries, verified by the key passed — before any paid call.
    assert w.verified == [(_signed(), PINNED)]
    doc = json.loads(w.out.read_text())
    assert doc["schema"] == "eregion.harness/2" and doc["date"] == TODAY and doc["lock"] == "requirements/glorfindel.txt"
    assert doc["candidate"] == w.today and doc["reference"] == w.today
    assert doc["refreshed"] == {"against": "2026-11-06", "ref": TAG, "side": "candidate", "new_cases": [],
                                "gone_cases": [], "anchor": None}
    assert not (w.repo / "requirements" / "harness.json.sigstore.json").exists(), "it signed the former one"
    said = capsys.readouterr().out
    assert "No drift since the attestation of 2026-11-06" in said and "make harness-sign && make harness-verify" in said


def test_midnight_between_the_load_and_the_run_changes_nothing(workstation, monkeypatch, capsys):
    """FLK9 (#1552): the wall clock on 03/12 when harness_attest is loaded, on 04/12 when it runs. The attestation
    is dated TODAY all the same, the day the test set — and the trap was real: the module reads the day when it
    runs, so a TODAY taken at the load (as before) and the day written part at midnight."""
    wall = _clock("2026-12-03")
    monkeypatch.setattr(_dt, "date", wall)
    w = workstation()
    loaded = _dt.date.today().isoformat()
    wall.day = "2026-12-04"
    assert w.run() == 0
    assert json.loads(w.out.read_text())["date"] == TODAY != loaded
    assert f", dated {TODAY} (" in capsys.readouterr().out
    # Without the test's day, the module dates by the clock of the run, never by the one of its load.
    monkeypatch.setattr(w.mod, "date", wall)
    written = w.mod.refreshed(w.cd, {}, TAG, "candidate", "2026-11-06", {"new": [], "gone": []})["date"]
    assert (loaded, written) == ("2026-12-03", "2026-12-04")


def test_the_cd_and_the_probe_read_the_refreshed_attestation_unchanged(workstation, monkeypatch, tmp_path):
    """The same format: the CD's `attested` takes it (a release on this lock, judged against itself), and the
    probe's `reference` reads its candidate — the pass of today, on the lock in service."""
    w = workstation()
    assert w.run() == 0
    body = w.out.read_bytes()
    doc = json.loads(body)
    said = w.cd.attested(doc, TAG, TAG, TAG, TAG, MODEL, "hint")
    assert "no clear regression" in said["note"]
    # The probe, on Imladris: its own load of the CD, the release's files served by `show`, signed.
    home = tmp_path / "imladris"
    (home / "eregion").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("EREGION_CD_HOME", str(home / ".eregion-cd"))
    monkeypatch.setenv("EREGION_CD_REPO", str(home / "eregion"))
    for name in ("eregion_cd", "notify_discord", "published_image", "chat_text"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    probe = _load("harness_probe_hrn3", ROOT / "infra" / "glorfindel-host" / "cd" / "harness_probe.py")
    files = {"requirements/harness.json": body, "requirements/glorfindel.txt": LOCK}
    monkeypatch.setattr(probe, "show", lambda commit, path: files.get(path))
    monkeypatch.setattr(probe.cd, "signed_by", lambda *a, **k: None)
    ref = probe.reference({"ref": "v0.7.2", "commit": "c" * 40, "model": MODEL})
    assert (ref["side"], ref["date"], ref["ref"]) == ("candidate", TODAY, TAG)
    assert set(ref["cases"]) == {lb for lb, _k in CASES}


def test_a_drift_writes_nothing_and_names_the_cases(workstation, capsys):
    """M9029: the drift of 23/11 — the modest disk write isolating on every draw at 0.7 or more, where the
    attestation of 06/11 held it. Refused, the case named; the attestation and its signature untouched: a
    drift never becomes the reference."""
    w = workstation(today=_pass(draws={DISK: DISK_2311}, day=TODAY, ref=TAG))
    before = w.out.read_bytes()
    assert w.run() == 1
    said = capsys.readouterr().out
    assert "drift since the attestation of 2026-11-06" in said and f"“{DISK}”" in said
    assert "Nothing written: a drift never becomes the reference" in said
    assert w.out.read_bytes() == before and (w.repo / "requirements" / "harness.json.sigstore.json").exists()


def test_overconfidence_alone_is_a_drift_too(workstation, capsys):
    """The probe's rule among the CD's: two cases newly overconfident (one draw each), still right twice out of
    three — no regression, no draw lost beyond the noise, yet a drift."""
    over = [_d(), _d(), _d(False, "isolate_vm", 0.9)]
    w = workstation(today=_pass(draws={RANSOM: over, BRUTE: over}, day=TODAY, ref=TAG))
    assert w.run() == 1
    said = capsys.readouterr().out
    # The CD says a label as #deploy reads it (scrubbed: its parentheses escaped).
    assert "New overconfident errors in 2 case(s)" in said
    assert "“ransomware — sustained disk write" in said and "“brute force — failed SSH from one IP" in said


def test_without_a_signed_attestation_nothing_runs(workstation, capsys):
    """M9030: an attestation that is not believed (another key, a signature that does not cover it), or none
    in the release: refused before any paid call, and the way back to the two-lock mode said."""
    w = workstation(signed=False)
    assert w.run() == 2 and w.smoked == []
    said = capsys.readouterr().out
    assert "is not believed" in said and "different key" in said
    assert f"make llm-compare MODELS={MODEL} RUNS=3 ATTEST=1 (two locks, without REFRESH)" in said


def test_a_release_without_an_attestation_sends_back_to_the_two_lock_mode(workstation, capsys):
    w = workstation(attestation=None)
    assert w.run() == 2 and w.smoked == [] and w.verified == []
    said = capsys.readouterr().out
    assert f"{TAG} carries no harness attestation" in said and "ATTEST=1 (two locks, without REFRESH)" in said


def test_an_attestation_without_a_pass_on_this_lock_runs_nothing(workstation, capsys):
    """The signed attestation of another lock (both passes elsewhere), or of another model (below): nothing to
    judge against."""
    w = workstation(attestation=_signed(cand=_pass(OLD_LOCK)))
    assert w.run() == 2 and w.smoked == []
    assert "has no pass on requirements/glorfindel.txt as it is" in capsys.readouterr().out


def test_an_attestation_of_another_model_runs_nothing(workstation, capsys):
    w = workstation()
    assert w.mod.main(["--refresh", "--models", "openai/other", "--runs", "3", "--no-fetch", "--pinned", PINNED,
                       "--out", str(w.out)]) == 2
    assert w.smoked == [] and "does not cover the Imladris model (openai/other)" in capsys.readouterr().out


def test_a_changed_lock_sends_back_to_the_two_lock_mode(workstation, capsys):
    """M9028: the checkout's lock is not the release's — a new lock is attested against the one in service,
    by the two passes; the refresh starts nothing, believes nothing."""
    w = workstation()
    (w.repo / "requirements" / "glorfindel.txt").write_bytes(LOCK + b"anthropic==2.3.0\n")
    assert w.run() == 2 and w.smoked == [] and w.verified == []
    said = capsys.readouterr().out
    assert f"requirements/glorfindel.txt changed since {TAG}" in said
    assert f"make llm-compare MODELS={MODEL} RUNS=3 ATTEST=1 (two locks, without REFRESH)" in said


def test_a_run_stopped_at_its_ceiling_writes_nothing(workstation, capsys):
    w = workstation(smoke_code=3)
    before = w.out.read_bytes()
    assert w.run() == 3 and w.out.read_bytes() == before
    assert "stopped at its ceiling: nothing judged, nothing written" in capsys.readouterr().out


def test_a_case_new_to_the_harness_is_said_never_judged(workstation, capsys):
    """M9032: the signed attestation has 17 cases, the harness 18 since (the floor case): the common cases are
    judged, the new one said and kept — the CD reads the same cases on both sides of what is written. The
    pass on this lock found on the reference side too."""
    floor = ("ransomware — the floor holds a backup window", "floor")
    signed = _signed(cand=_pass(OLD_LOCK), ref=_pass(LOCK, drop=(BRUTE,), ref="v0.6.9"))
    today = _pass(extra=[(*floor, [_d(True, "snapshot", 0.5)] * 3)], day=TODAY, ref=TAG)
    w = workstation(attestation=signed, today=today)
    assert w.run() == 0
    doc = json.loads(w.out.read_text())
    assert doc["refreshed"]["side"] == "reference" and doc["refreshed"]["new_cases"] == [BRUTE, floor[0]]
    said = capsys.readouterr().out
    assert f"2 case(s) new to the harness, right on every draw, not judged: {BRUTE}; {floor[0]}" in said


def test_nothing_in_common_is_nothing_judged(workstation, capsys):
    w = workstation(today=_pass(drop=tuple(lb for lb, _k in CASES), extra=[("renamed", "act", [_d()] * 3)],
                                day=TODAY, ref=TAG))
    before = w.out.read_bytes()
    assert w.run() == 1 and w.out.read_bytes() == before
    said = capsys.readouterr().out
    assert "share no case (cases renamed?): nothing to judge against it" in said and "Nothing written" in said
    assert "two locks" not in said, "the lock unchanged: the two-lock mode would refuse it"


def test_a_refresh_measures_one_model_only(workstation, capsys):
    w = workstation()
    assert w.mod.main(["--refresh", "--models", f"{MODEL},openai/other", "--no-fetch", "--out", str(w.out)]) == 2
    assert w.smoked == [] and "one model, the one in service" in capsys.readouterr().out


def test_the_ceiling_is_the_probes():
    probe = (ROOT / "infra" / "glorfindel-host" / "cd" / "harness_probe.py").read_text(encoding="utf-8")
    attest = (ROOT / "scripts" / "harness_attest.py").read_text(encoding="utf-8")
    assert re.search(r"^MAX_USD = 3\.0\b", probe, re.M) and re.search(r"^REFRESH_MAX_USD = 3\.0\b", attest, re.M)


def test_make_llm_compare_refresh_runs_the_refresh_and_never_an_attestation_elsewhere():
    import shutil
    if shutil.which("make") is None:
        pytest.skip("make not installed")

    def dry(*args):
        return subprocess.run(["make", "-n", "--no-print-directory", "-C", str(ROOT), "llm-compare", "MODELS=m/a", *args],
                              capture_output=True, text=True, timeout=60).stdout
    for flags in (("ATTEST=1", "REFRESH=1"), ("REFRESH=1",)):
        out = dry(*flags)
        assert "scripts/published_image.py install-cosign" in out
        assert "scripts/harness_attest.py --refresh --models m/a --runs 3 --max-usd 3 --out requirements/harness.json" in out
    out = dry("REFRESH=1", "BASE=v0.7.1", "MAX_USD=2", "PINNED=AAAA")
    assert "--refresh --models m/a --runs 3 --base v0.7.1 --max-usd 2 --pinned \"AAAA\" --out" in out
    assert "--refresh" not in dry("ATTEST=1")
    for other in ("ENQUETE=1", "PRECEDENTS=1", "PROPOSALS=1"):
        out = dry(other, "REFRESH=1")
        assert "harness_attest" not in out and "--attest refused" in out


def test_the_two_lock_mode_on_an_unchanged_lock_names_the_refresh(workstation, capsys):
    """01/12: « this lock already matches v0.7.1 … Nothing started » — and now where to go instead."""
    w = workstation()
    assert w.mod.main(["--models", MODEL, "--runs", "3", "--no-fetch"]) == 0 and w.smoked == []
    said = capsys.readouterr().out
    assert f"this lock already matches {TAG}" in said and "ATTEST=1 REFRESH=1" in said


def test_without_a_key_to_verify_nothing_runs(workstation, monkeypatch, capsys):
    """No PINNED and no public half of make harness-key (in the throwaway HOME): nothing believed, nothing run."""
    w = workstation()
    monkeypatch.delenv("EREGION_HARNESS_KEY_DIR", raising=False)
    assert w.mod.main(["--refresh", "--models", MODEL, "--runs", "3", "--no-fetch", "--out", str(w.out)]) == 2
    assert w.smoked == [] and w.verified == [] and "no key to verify the signed attestation" in capsys.readouterr().out


# ── After the review of HRN3 (M9034–M9036) ───────────────────────────────────────────────────────

def test_a_refresh_runs_as_many_runs_as_the_signed_pass(workstation, capsys):
    """M9034: the CD's rule counts draws lost, never a share — 3 right of 5 today against 3 of 3 signed would
    lose none, and a drift would be written as the reference. Refused before any paid call."""
    bad = [_d(), _d(), _d(), _d(False, "snapshot", 0.4), _d(False, "snapshot", 0.4)]
    today = _pass(draws={RANSOM: bad, DISK: DISK_0611 + DISK_0611[:2], BRUTE: [_d()] * 5}, day=TODAY, ref=TAG)
    today["runs"] = 5
    w = workstation(today=today)
    before = w.out.read_bytes()
    assert w.run("--runs", "5") == 2 and w.smoked == [] and w.out.read_bytes() == before
    assert "RUNS=5: the signed attestation ran 3 runs" in capsys.readouterr().out


def test_a_refresh_draws_as_many_times_as_the_signed_pass(workstation, monkeypatch, capsys):
    """M9036: GLORFINDEL_DECISION_DRAWS (3 by default) another than the signed pass's: refused, nothing run."""
    w = workstation()
    monkeypatch.setenv("GLORFINDEL_DECISION_DRAWS", "5")
    assert w.run() == 2 and w.smoked == []
    assert "GLORFINDEL_DECISION_DRAWS=5: the signed attestation drew 3" in capsys.readouterr().out
    monkeypatch.delenv("GLORFINDEL_DECISION_DRAWS")
    assert w.run() == 0, "unset: 3, the signed pass's"


def test_the_checkouts_decision_code_is_said_when_it_is_not_the_releases(workstation, tmp_path, capsys):
    """The refresh measures the checkout's code, the signed pass the release's: a change under glorfindel/ or
    eregion_core/ since the tag is said in the CD's orange — never a refusal."""
    w = workstation()
    assert w.run() == 0
    assert "also changes decision code" not in capsys.readouterr().out
    (w.repo / "glorfindel").mkdir()
    (w.repo / "glorfindel" / "decide.py").write_text("# changed since the release\n")
    env = {**GIT_ENV, "HOME": str(tmp_path)}
    for args in (["add", "glorfindel"], ["commit", "-qm", "code"]):
        subprocess.run(["git", *args], cwd=w.repo, env=env, check=True, capture_output=True)
    assert w.run() == 0
    assert "The release also changes decision code (glorfindel/, eregion_core/)" in capsys.readouterr().out


def test_a_new_case_drawn_too_few_times_is_never_written(workstation, capsys):
    """The whole pass read as the CD reads it before it is written: a case new to the harness (never judged)
    drawn twice of 3 runs refuses, nothing written."""
    today = _pass(extra=[("a new case", "act", [_d()] * 2)], day=TODAY, ref=TAG)
    w = workstation(today=today)
    before = w.out.read_bytes()
    assert w.run() == 1 and w.out.read_bytes() == before
    said = capsys.readouterr().out
    assert "is incomplete: a case ran 2 of 3 times" in said and "Nothing written" in said


def test_loading_the_cd_puts_the_environment_and_sys_path_back(monkeypatch, tmp_path):
    """M9035: cd_agent sets EREGION_CD_REPO for the CD's load, and the CD prepends to sys.path: both put back —
    a value there before, none before, and a load that raises."""
    mod = _load("harness_attest_hrn3_env", ROOT / "scripts" / "harness_attest.py")
    monkeypatch.setattr(sys, "path", list(sys.path))
    path = list(sys.path)

    def before_is(value):
        if value is None:
            monkeypatch.delenv("EREGION_CD_REPO", raising=False)
        else:
            monkeypatch.setenv("EREGION_CD_REPO", value)
    for before in ("/somewhere/else", None):
        before_is(before)
        cd = mod.cd_agent(tmp_path)
        assert str(cd.REPO) == str(tmp_path) and hasattr(cd, "attested")
        assert os.environ.get("EREGION_CD_REPO") == before and sys.path == path
    broken = tmp_path / "eregion_cd.py"
    broken.write_text("import os, sys\nsys.path.insert(0, '/junk')\nos.environ['EREGION_CD_REPO'] = 'junk'\n"
                      "raise RuntimeError('a CD that does not load')\n")
    monkeypatch.setattr(mod, "CD_AGENT", broken)
    for before in ("/somewhere/else", None):
        before_is(before)
        with pytest.raises(RuntimeError, match="does not load"):
            mod.cd_agent(tmp_path)
        assert os.environ.get("EREGION_CD_REPO") == before and sys.path == path


# ── HRN4 (#1500): a new case right alone; the previous attestation and a fixed anchor (M9655–M9662) ──────────

ANCHOR_TAG = "v0.7.0"      # the 1.0's, in life: an earlier release than the one in service
ANCHOR_FILE = "requirements/harness-anchor.json"
ANCHOR_DAY = "2026-12-20"
SLIP = {RANSOM: [_d(), _d(), _d(False, "snapshot", 0.4)],             # one draw lost on each case: under every
        BRUTE: [_d(), _d(), _d(False, "snapshot", 0.4)],              # threshold of the CD one by one, 3 lost
        DISK: DISK_0611[:2] + [_d(False, "isolate_vm", 0.5)]}         # in all — a drift against a clean pass


def _git_in(repo: Path, tmp_path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, env={**GIT_ENV, "HOME": str(tmp_path)}, check=True, capture_output=True)


def _anchor_doc(attestation: bytes, ref: str = ANCHOR_TAG) -> bytes:
    return json.dumps({"schema": "eregion.harness-anchor/1", "ref": ref,
                       "sha256": hashlib.sha256(attestation).hexdigest(), "date": ANCHOR_DAY}, indent=1).encode()


def _anchored(w: Workstation, tmp_path, anchor_pass=None, designate: bool = True, in_release: bool = False) -> bytes:
    """The release ANCHOR_TAG carrying its signed attestation (`anchor_pass` its candidate, on the lock in service),
    and this checkout naming it in its anchor file (`designate`) — carried by the release in service too
    (`in_release`). The previous attestation stays TAG's, in the checkout as in the release."""
    att = w.repo / "requirements" / "harness.json"
    previous = att.read_bytes()
    anchor = _signed(cand=anchor_pass or _pass(draws={DISK: DISK_0611}, day=ANCHOR_DAY, ref=ANCHOR_TAG))
    att.write_bytes(anchor)
    _git_in(w.repo, tmp_path, "commit", "-qam", "the 1.0")
    _git_in(w.repo, tmp_path, "tag", ANCHOR_TAG)
    att.write_bytes(previous)
    if designate:
        (w.repo / ANCHOR_FILE).write_bytes(_anchor_doc(anchor))
    _git_in(w.repo, tmp_path, "add", "-A")
    _git_in(w.repo, tmp_path, "commit", "-qm", "the anchor designated")
    if in_release:
        _git_in(w.repo, tmp_path, "tag", "-f", TAG)
    return anchor


def test_without_an_anchor_it_is_said_and_judged_against_the_previous_only(workstation, capsys):
    """None designated (until the 1.0's): the refresh says so, before the paid call and after, and is judged
    against the previous signed attestation alone — the refresh of 20/12, against 06/11."""
    w = workstation()
    assert w.run() == 0
    said = capsys.readouterr().out
    assert "fixed anchor: none designated (requirements/harness-anchor.json)" in said
    assert "No fixed anchor designated: judged against the previous signed attestation only" in said
    assert "make harness-anchor REF=<the tag of the 1.0>" in said
    assert json.loads(w.out.read_text())["refreshed"]["anchor"] is None


def test_neither_drift_writes_the_attestation_judged_against_both(workstation, tmp_path, capsys):
    """The previous attestation and the fixed anchor, both believed signed, no drift from either: written, the
    anchor kept in `refreshed`."""
    w = workstation()
    anchor = _anchored(w, tmp_path)
    assert w.run() == 0
    assert [body for body, _k in w.verified] == [_signed(), anchor], "both believed only signed, by the same key"
    doc = json.loads(w.out.read_text())
    assert doc["date"] == TODAY and doc["candidate"] == w.today
    assert doc["refreshed"]["anchor"] == {"ref": ANCHOR_TAG, "date": ANCHOR_DAY, "side": "candidate"}
    said = capsys.readouterr().out
    assert f"fixed anchor: the signed attestation of {ANCHOR_TAG}, its candidate pass of {ANCHOR_DAY}" in said
    assert "No drift since the attestation of 2026-11-06" in said
    assert f"No drift since the fixed anchor ({ANCHOR_TAG}, {ANCHOR_DAY})" in said


def test_a_drift_from_the_anchor_alone_writes_nothing(workstation, tmp_path, capsys):
    """M9657, M9661: the tolerance added up — a draw lost on each case since the 1.0, under the CD's thresholds
    against the previous attestation (which slipped as much), 3 lost against the anchor. Refused, nothing
    written: the previous attestation alone would have let it in."""
    slipped = _pass(draws=SLIP, day="2026-11-06")
    w = workstation(attestation=_signed(cand=slipped), today=_pass(draws=SLIP, day=TODAY, ref=TAG))
    _anchored(w, tmp_path)
    before = w.out.read_bytes()
    assert w.run() == 1 and w.out.read_bytes() == before
    said = capsys.readouterr().out
    assert f"drift since the fixed anchor ({ANCHOR_TAG}, {ANCHOR_DAY})" in said and "3 draws lost" in said
    assert "drift since the attestation of 2026-11-06" not in said
    assert "Nothing written: a drift never becomes the reference" in said


def test_a_drift_from_the_previous_alone_writes_nothing(workstation, tmp_path, capsys):
    """The other way round: an anchor that already had the slip, a previous attestation clean — the drift since
    the previous one refuses, the anchor's silence does not cover it."""
    w = workstation(today=_pass(draws=SLIP, day=TODAY, ref=TAG))
    _anchored(w, tmp_path, anchor_pass=_pass(draws=SLIP, day=ANCHOR_DAY, ref=ANCHOR_TAG))
    before = w.out.read_bytes()
    assert w.run() == 1 and w.out.read_bytes() == before
    said = capsys.readouterr().out
    assert "drift since the attestation of 2026-11-06" in said and "3 draws lost" in said
    assert "drift since the fixed anchor" not in said


def test_a_new_case_wrong_on_one_draw_writes_nothing_and_is_named(workstation, capsys):
    """M9655, M9656: the floor case, new to the harness since 06/11, right on 2 draws of 3 — never judged against
    anything, it would enter the reference with its error as the norm. Refused, the case named; right on all 3
    (test_a_case_new_to_the_harness_is_said_never_judged), it enters."""
    floor = "ransomware — the floor holds a backup window"
    today = _pass(extra=[(floor, "floor", [_d(True, "snapshot", 0.5)] * 2 + [_d(False, "no_action", 0.4)])],
                  day=TODAY, ref=TAG)
    w = workstation(today=today)
    before = w.out.read_bytes()
    assert w.run() == 1 and w.out.read_bytes() == before
    said = capsys.readouterr().out
    assert "1 case(s) new to the harness not right on every draw" in said and f"“{floor}”" in said
    assert "drift since" not in said, "the common cases did not drift: the new case alone refuses"


def test_every_reason_is_said_at_once(workstation, tmp_path, capsys):
    """A drift from the anchor and a new case wrong: both named in the one refusal."""
    slipped = _pass(draws=SLIP, day="2026-11-06")
    today = _pass(draws=SLIP, extra=[("a new case", "act", [_d(False, "no_action", 0.3)] * 3)], day=TODAY, ref=TAG)
    w = workstation(attestation=_signed(cand=slipped), today=today)
    _anchored(w, tmp_path)
    assert w.run() == 1
    said = capsys.readouterr().out
    assert "drift since the fixed anchor" in said and "“a new case”" in said


def test_an_anchor_gone_or_changed_since_the_release_runs_nothing(workstation, tmp_path, capsys):
    """M9660: designated once — the release in service carries the anchor, the checkout lost it (or changed
    it): refused before any paid call, never judged against the previous attestation alone."""
    w = workstation()
    _anchored(w, tmp_path, in_release=True)
    assert w.run() == 0, "the checkout's anchor is the release's"
    capsys.readouterr()
    path = w.repo / ANCHOR_FILE
    kept = path.read_bytes()
    path.unlink()
    assert w.run() == 2 and len(w.smoked) == 1
    said = capsys.readouterr().out
    assert f"{ANCHOR_FILE} is gone since {TAG}, which carries it" in said and "designated once" in said
    path.write_bytes(kept.replace(b'"date"', b'"note": "moved", "date"'))
    assert w.run() == 2 and len(w.smoked) == 1
    assert f"{ANCHOR_FILE} changed since {TAG}" in capsys.readouterr().out


def test_a_base_before_the_designation_never_judges_without_the_anchor(workstation, tmp_path, capsys):
    """M9671 (review): BASE= a release older than the anchor's designation, which carries none — the latest release
    carries it, the checkout lost it: refused before any paid call, never judged against the previous one alone.
    The anchor kept, the same BASE= runs."""
    w = workstation()
    _anchored(w, tmp_path, in_release=True)
    assert w.run("--base", ANCHOR_TAG) == 0, "the anchor kept: BASE= judged against it too"
    capsys.readouterr()
    path = w.repo / ANCHOR_FILE
    kept = path.read_bytes()
    path.unlink()
    assert w.run("--base", ANCHOR_TAG) == 2 and len(w.smoked) == 1
    said = capsys.readouterr().out
    assert f"{ANCHOR_FILE} is gone since {TAG}, which carries it" in said and "designated once" in said
    path.write_bytes(kept.replace(b'"date"', b'"note": "moved", "date"'))
    assert w.run("--base", ANCHOR_TAG) == 2 and len(w.smoked) == 1
    assert f"{ANCHOR_FILE} changed since {TAG}" in capsys.readouterr().out


def test_an_anchor_sharing_no_case_says_every_reason(workstation, tmp_path, capsys):
    """M9672 (review): the fixed anchor shares no case with today's run — refused, nothing written, and said with
    the other reasons (a new case not right alone), never sent back to the two-lock mode: the lock is unchanged."""
    renamed = _pass(drop=tuple(lb for lb, _k in CASES), extra=[("renamed", "act", [_d()] * 3)], day=ANCHOR_DAY,
                    ref=ANCHOR_TAG)
    today = _pass(draws={DISK: DISK_0611}, extra=[("a new case", "act", [_d(False, "no_action", 0.3)] * 3)],
                  day=TODAY, ref=TAG)
    w = workstation(today=today)
    _anchored(w, tmp_path, anchor_pass=renamed)
    before = w.out.read_bytes()
    assert w.run() == 1 and w.out.read_bytes() == before
    said = capsys.readouterr().out
    assert f"today's run and the fixed anchor ({ANCHOR_TAG}, {ANCHOR_DAY}) share no case" in said
    assert "“a new case”" in said and "Nothing written" in said
    assert "two locks" not in said and "drift since" not in said


def test_an_anchor_on_other_draws_alone_runs_nothing(workstation, tmp_path, capsys):
    """M9673 (review): the anchor ran as many runs as today but drew once per disruptive decision — the CD's rule
    counts draws lost: refused before any paid call."""
    once = _pass(day=ANCHOR_DAY, ref=ANCHOR_TAG)
    once["draws"] = "1"
    w = workstation()
    _anchored(w, tmp_path, anchor_pass=once)
    assert w.run() == 2 and w.smoked == []
    said = capsys.readouterr().out
    assert f"GLORFINDEL_DECISION_DRAWS=3: the fixed anchor ({ANCHOR_TAG}) ran 3 runs, drew 1 times" in said


def test_an_anchor_naming_other_bytes_runs_nothing(workstation, tmp_path, capsys):
    """M9658: the anchor's sha256 is not that of the attestation its tag carries — an anchor written by hand,
    or a tag that moved: refused before any paid call."""
    w = workstation()
    _anchored(w, tmp_path)
    (w.repo / ANCHOR_FILE).write_bytes(_anchor_doc(b"another attestation"))
    assert w.run() == 2 and w.smoked == []
    assert f"names {ANCHOR_TAG}, which carries another attestation than the anchor's" in capsys.readouterr().out


def test_an_anchor_not_believed_signed_runs_nothing(workstation, tmp_path, monkeypatch, capsys):
    """M9659: the anchor's attestation believed only signed by the maintainer's key, as the previous one."""
    w = workstation()
    anchor = _anchored(w, tmp_path)
    believe = w.cd.pim.verify_blob

    def verify_blob(path, bundle_path, pinned, cosign, runner=None):
        believe(path, bundle_path, pinned, cosign)
        if Path(path).read_bytes() == anchor:
            raise w.cd.pim.Unverified("harness.json signed by a different key (placeholder)")
    monkeypatch.setattr(w.cd.pim, "verify_blob", verify_blob)
    assert w.run() == 2 and w.smoked == []
    said = capsys.readouterr().out
    assert f"the fixed anchor ({ANCHOR_FILE}): the attestation of {ANCHOR_TAG} is not believed" in said


def test_an_anchor_on_other_runs_runs_nothing(workstation, tmp_path, capsys):
    """M9662: the anchor ran 5 runs, today 3 — the CD's rule counts draws lost, never a share: refused before
    any paid call, as against the previous one."""
    five = _pass(draws={lb: [_d()] * 5 for lb, _k in CASES}, day=ANCHOR_DAY, ref=ANCHOR_TAG)
    five["runs"] = 5
    w = workstation()
    _anchored(w, tmp_path, anchor_pass=five)
    assert w.run() == 2 and w.smoked == []
    assert f"the fixed anchor ({ANCHOR_TAG}) ran 5 runs" in capsys.readouterr().out


def test_an_unreadable_anchor_runs_nothing(workstation, tmp_path, capsys):
    w = workstation()
    _anchored(w, tmp_path)
    for body in (b"{not json", json.dumps({"schema": "eregion.harness-anchor/1", "ref": "main",
                                           "sha256": "0" * 64}).encode()):
        (w.repo / ANCHOR_FILE).write_bytes(body)
        assert w.run() == 2 and w.smoked == []
        assert f"{ANCHOR_FILE} is unreadable" in capsys.readouterr().out


def test_make_harness_anchor_designates_it_once(workstation, tmp_path, capsys):
    """--anchor REF (make harness-anchor): the attestation the release carries, believed signed, named by its
    sha256 — written once; the same again changes nothing, another refused; nothing paid."""
    w = workstation()
    anchor = _anchored(w, tmp_path, designate=False)
    path = w.repo / ANCHOR_FILE

    def designate(ref):
        return w.mod.main(["--anchor", ref, "--pinned", PINNED])
    assert designate(ANCHOR_TAG) == 0 and w.smoked == []
    written = json.loads(path.read_text())
    assert written == {"schema": "eregion.harness-anchor/1", "ref": ANCHOR_TAG,
                       "sha256": hashlib.sha256(anchor).hexdigest(), "date": "2026-11-06"}
    assert w.verified[-1] == (anchor, PINNED)
    assert "Fixed anchor designated: requirements/harness-anchor.json" in capsys.readouterr().out
    assert designate(ANCHOR_TAG) == 0 and "unchanged" in capsys.readouterr().out
    assert designate(TAG) == 2 and json.loads(path.read_text()) == written
    assert f"is already designated ({ANCHOR_TAG})" in capsys.readouterr().out
    # The anchor so designated is the one the refresh reads.
    assert w.run() == 0 and json.loads(w.out.read_text())["refreshed"]["anchor"]["ref"] == ANCHOR_TAG


def test_make_harness_anchor_reads_the_schema_before_unchanged(workstation, tmp_path, capsys):
    """M9674 (review): the anchor file there, the same tag and sha256 but not its schema — unreadable, said so,
    never « unchanged », never replaced."""
    w = workstation()
    _anchored(w, tmp_path, designate=False)
    path = w.repo / ANCHOR_FILE
    assert w.mod.main(["--anchor", ANCHOR_TAG, "--pinned", PINNED]) == 0
    capsys.readouterr()
    wrong = path.read_bytes().replace(b"eregion.harness-anchor/1", b"eregion.harness-anchor/0")
    path.write_bytes(wrong)
    assert w.mod.main(["--anchor", ANCHOR_TAG, "--pinned", PINNED]) == 2 and path.read_bytes() == wrong
    said = capsys.readouterr().out
    assert f"{ANCHOR_FILE} is there but unreadable" in said and "unchanged" not in said


def test_anchor_and_refresh_together_are_refused(workstation, tmp_path, capsys):
    """--anchor with --refresh: one at a time, refused before anything — never one of them chosen in silence."""
    w = workstation()
    _anchored(w, tmp_path, designate=False)
    assert w.run("--anchor", ANCHOR_TAG) == 2
    assert w.smoked == [] and w.verified == [] and not (w.repo / ANCHOR_FILE).exists()
    assert "--anchor designates the fixed anchor, --refresh refreshes the attestation: one at a time" in \
        capsys.readouterr().out


def test_make_harness_anchor_refuses_what_is_not_a_signed_release(workstation, tmp_path, capsys):
    w = workstation(signed=False)
    _anchored(w, tmp_path, designate=False)
    path = w.repo / ANCHOR_FILE
    for ref, why in (("main", "REF=main: the fixed anchor is the attestation a release carries"),
                     ("v9.9.9", "REF=v9.9.9: tag not found"),
                     (ANCHOR_TAG, f"the attestation of {ANCHOR_TAG} is not believed")):
        assert w.mod.main(["--anchor", ref, "--pinned", PINNED]) == 2 and not path.exists()
        assert why in capsys.readouterr().out


def test_make_harness_anchor_runs_the_designation():
    import shutil
    if shutil.which("make") is None:
        pytest.skip("make not installed")
    out = subprocess.run(["make", "-n", "--no-print-directory", "-C", str(ROOT), "harness-anchor", "REF=v1.0.0",
                          "PINNED=AAAA"], capture_output=True, text=True, timeout=60).stdout
    assert "scripts/published_image.py install-cosign" in out
    assert 'scripts/harness_attest.py --anchor "v1.0.0" --pinned "AAAA"' in out
