"""SEC3 (#274) — the runs/ channel and Glorfindel's local state.

runs/ is written by the injectors as well as by Glorfindel. The watch takes from it only what
an injector emits, each for what it is, and only its fields (glorfindel/signal_origin.py); a
recovery_complete lifts an isolation alone only when Glorfindel's own path built it. The state
files are owner-only and written whole. No Azure call, no model call.
"""
from __future__ import annotations

import ast
import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from glorfindel import signal_origin

ROOT = Path(__file__).resolve().parents[2]
VM = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/web"


def _line(event: str, **over) -> dict:
    sig = {"signal_id": f"20261028T100000Z_{event}", "timestamp": "2026-10-28T10:00:00+00:00",
           "provider": "azure", "resource_id": VM, "resource_type": "vm", "ttp": "T1486",
           "severity": "critical", "event": event, "raw_signal": {}, "context": {"run_id": "20261028T100000Z"}}
    sig.update(over)
    return sig


# ── What the channel admits ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("event", ["recovery_complete", "detection", "detection_timeout", "fault_started",
                                   "release_isolation", "", "x" * 500])
def test_only_what_an_injector_emits_is_admitted(event):
    adm = signal_origin.admit(_line(event))
    assert adm.signal is None and adm.refused
    if event == "recovery_complete":
        assert "glorfindel restore" in adm.refused


def test_an_attack_started_keeps_only_the_fields_an_injector_writes():
    """A line cannot hand the defender a query of its own, an IP to block, or a verdict:
    the detection comes from the watch's rule for the technique."""
    t0 = time.time() - 60
    data = _line("attack_started",
                 raw_signal={"attack_time": t0, "detection_timeout_s": 300, "detection_max_s": 180,
                             "detection_query": "print x=1", "log_analytics_workspace_id": "w",
                             "detection_source": "azure_monitor", "first_result_row": {"MaxWrite": 1e9}},
                 context={"run_id": "20261028T100000Z", "scenario": "s", "suspicious_ip": "203.0.113.9",
                          "attribution": "asset", "plane": "data"},
                 extra="x")
    adm = signal_origin.admit(data)
    assert adm.what == "poll"
    assert adm.signal["raw_signal"] == {"attack_time": t0, "detection_timeout_s": 300, "detection_max_s": 180}
    assert adm.signal["context"] == {"run_id": "20261028T100000Z", "scenario": "s"}
    assert "extra" not in adm.signal
    assert {"raw_signal.detection_query", "raw_signal.first_result_row", "context.suspicious_ip",
            "context.attribution", "extra"} <= set(adm.dropped)


def test_a_detection_missed_is_a_proposal_and_an_attack_adapted_no_more():
    missed = signal_origin.admit(_line("detection_missed", raw_signal={"failed_query": "q",
                                                                       "detection_hints": {"a": 1}},
                                       context={"run_id": "r1", "workspace_id": "", "detection_timeout_s": 300}))
    assert missed.what == "propose" and missed.signal["raw_signal"]["detection_hints"] == {"a": 1}
    # The blocks watcher that emitted it is gone (SEC3): an attack_adapted is no injector's.
    assert signal_origin.admit(_line("attack_adapted", raw_signal={"blocked_ip": "1.2.3.4"})).signal is None


@pytest.mark.parametrize("run_id", ["../../root/.glorfindel/escalations", "a/b", "..", "-x", "", None])
def test_a_run_id_is_a_plain_name(run_id):
    """It names files (runs/<run_id>_debug.jsonl): never a path."""
    adm = signal_origin.admit(_line("attack_started", context={"run_id": run_id}))
    assert (adm.signal is None) is (run_id not in ("", None))


def test_the_inventory_of_the_injectors_is_the_channels():
    """Every event Annatar emits, with every field it writes, is what the channel admits —
    an event or a field added on Annatar's side without the channel would be lost (or, the
    other way, a list grown with no one emitting it). Gothmog writes runs/gothmog/, unread."""
    tree = ast.parse((ROOT / "annatar" / "runner" / "engine.py").read_text(encoding="utf-8"))
    emitted: dict[str, dict[str, set]] = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "emit"):
            continue
        kw = {k.arg: k.value for k in node.keywords}
        event = kw["event"].value
        parts = emitted.setdefault(event, {"raw_signal": set(), "context": set()})
        for arg, part in (("raw_signal", "raw_signal"), ("metrics", "context")):
            if isinstance(kw.get(arg), ast.Dict):
                parts[part] |= {k.value for k in kw[arg].keys}
    assert set(emitted) == set(signal_origin.CHANNEL_EVENTS)
    for event, parts in emitted.items():
        fields = signal_origin._FIELDS[event]
        assert parts["raw_signal"] <= set(fields["raw_signal"]), event
        assert parts["context"] | {"run_id", "scenario"} <= set(fields["context"]), event
    emitter = (ROOT / "annatar" / "signals" / "emitter.py").read_text(encoding="utf-8")
    assert '"run_id": self.run_id' in emitter and '"scenario": self.scenario_name' in emitter
    gothmog = (ROOT / "gothmog" / "signals" / "emitter.py").read_text(encoding="utf-8")
    assert "SIGNALS_SUBDIR" in gothmog


# ── The contract's major (CTR3, #1360) ────────────────────────────────────────────────

def _admitted(data: dict):
    return signal_origin.admit(data, now=time.time(), known={"T1486"}, workspaces=frozenset())


def test_a_line_without_the_format_is_admitted_as_before():
    """A line of an Annatar from before CTR3 reads as format 1: admitted exactly as a line that
    says 1 — the same signal, nothing dropped; the number is never in what the watch decides on."""
    data = _line("attack_started", raw_signal={"attack_time": time.time() - 60})
    before, said = _admitted(data), _admitted({**data, "signal_format": 1})
    assert before.signal is not None and before.dropped == []
    assert said.signal == before.signal and said.dropped == [] and said.what == before.what == "poll"
    assert "signal_format" not in said.signal
    assert _admitted({**data, "signal_format": 1.0}).signal == before.signal      # the JSON number 1


@pytest.mark.parametrize("value", [2, 0, -1, 99, True, False, "1", None, 1.5, [1], {"major": 1}])
def test_a_major_this_watch_does_not_read_is_refused(value):
    """Another major, or no integer: refused, before anything else of the line — even an event the
    channel refuses anyway is refused for its format first."""
    for event in ("attack_started", "detection_missed", "recovery_complete"):
        adm = _admitted(_line(event, signal_format=value))
        assert adm.signal is None and adm.refused.startswith("signal_format "), (value, event, adm.refused)
    if value == 2:
        assert "reads the signal format 1 only" in _admitted(_line("attack_started", signal_format=2)).refused


def test_a_line_of_another_major_is_refused_and_counted_by_the_channel(tmp_path):
    """The watch says it and counts it (~/.glorfindel/channel_refusals.json), as an unknown event."""
    from rich.console import Console

    from glorfindel.watch.runs_channel import _admit_from_runs
    console = Console(file=open(tmp_path / "out.txt", "w"), width=200)
    data = _line("attack_started", raw_signal={"attack_time": time.time() - 60}, signal_format=2)
    assert _admit_from_runs(console, data, "r2_signals.jsonl") is None
    console.file.close()
    assert signal_origin.refused_counts() == {"attack_started": 1}
    kept = json.loads(signal_origin.REFUSALS_FILE.read_text())
    assert kept["counts"] == {"attack_started": 1} and "signal_format 2" in kept["last"]["why"]
    assert "signal_format 2" in (tmp_path / "out.txt").read_text()


def test_the_moment_of_a_restore_never_comes_from_a_line_of_another_major(tmp_path):
    t0 = time.time() - 600
    runs = tmp_path / "annatar"
    runs.mkdir()
    line = _line("attack_started", raw_signal={"attack_time": t0}, signal_format=2)
    (runs / "r_signals.jsonl").write_text(json.dumps(line) + "\n")
    assert signal_origin.attack_moment(VM, runs_dir=runs) is None
    (runs / "r_signals.jsonl").write_text(json.dumps({**line, "signal_format": 1}) + "\n")
    assert signal_origin.attack_moment(VM, runs_dir=runs) == (t0, "r_signals.jsonl")


# ── What `glorfindel respond` takes (CTR3, Q5.1) ──────────────────────────────────────

def test_respond_reads_the_channels_fields_by_its_admission():
    """A line of the channel's events: the fields an injector writes, an unknown one ignored and
    said, the same forms — never the admission's bounds (the watch never reads this file; the
    moment and the durations are bounded again by the search, resolve_attack_started)."""
    data = _line("attack_started", raw_signal={"attack_time": 1.0, "detection_query": "print x=1"},
                 context={"run_id": "r1", "suspicious_ip": "203.0.113.9"}, extra="x", ttp="T9999")
    adm = signal_origin.admit_local(data)
    assert adm.signal["raw_signal"] == {"attack_time": 1.0} and adm.signal["context"] == {"run_id": "r1"}
    assert "extra" not in adm.signal
    assert sorted(adm.dropped) == ["context.suspicious_ip", "extra", "raw_signal.detection_query"]
    assert signal_origin.admit_local(_line("attack_started", severity="urgent")).signal is None
    assert signal_origin.admit_local(_line("detection_missed", context={"run_id": "../x"})).signal is None


@pytest.mark.parametrize("event", signal_origin.LOCAL_EVENTS)
def test_respond_keeps_the_defenders_entries_apart(event):
    """`detection` (and its timeout) written by hand, `recovery_complete` written by `glorfindel
    restore`: refused by the channel, taken by `respond` — their raw_signal and context whole, an
    unknown top-level field ignored, the same format and forms."""
    raw, ctx = {"first_result_row": {"MaxWrite": 1e9}, "passed": True}, {"run_id": "r1", "detection_s": 4}
    data = _line(event, raw_signal=raw, context=ctx, extra="x", signal_format=1)
    assert signal_origin.admit(data).signal is None
    adm = signal_origin.admit_local(data)
    assert adm.what == "local" and adm.signal["raw_signal"] == raw and adm.signal["context"] == ctx
    assert adm.dropped == ["extra"] and "extra" not in adm.signal and "signal_format" not in adm.signal
    assert signal_origin.admit_local({**data, "signal_format": 2}).refused.startswith("signal_format 2")
    assert signal_origin.admit_local({**data, "signal_id": "a/b"}).signal is None


def test_respond_admits_the_recovery_complete_glorfindel_restore_writes():
    """The very line `glorfindel restore` builds and keeps in the defender's directory: admitted whole
    by `respond` — a form that changed one day would hold the release, and this says it."""
    from glorfindel import cli
    built = cli._build_recovery_signal(VM, {"recovery_point_time": "2026-11-30T00:00:00Z",
                                            "run_command_neutralized": True, "replay_vectors": ["x"],
                                            "run_command_refused": True}, 1120)
    adm = signal_origin.admit_local(json.loads(json.dumps(built)))
    assert adm.signal is not None and adm.dropped == [], adm.refused
    assert {k: adm.signal[k] for k in built} == built


@pytest.mark.parametrize("event", ["fault_started", "attack_adapted", "release_isolation", ""])
def test_respond_refuses_what_is_neither_an_injectors_nor_the_defenders(event):
    adm = signal_origin.admit_local(_line(event))
    assert adm.signal is None and "neither an injector's" in adm.refused
    assert signal_origin.admit_local([1]).signal is None


def test_respond_ignores_an_unknown_field_and_says_it(tmp_path, monkeypatch):
    """`glorfindel respond` used to build Signal(**line): a field it did not know raised. It is
    ignored now, and said; a line refused is said and never reaches the decision."""
    from click.testing import CliRunner

    from glorfindel import cli
    seen: list[dict] = []

    class _Agent:
        def __init__(self, **kw):
            pass

        def respond(self, data):
            seen.append(dict(data))
            return {"action": "none", "escalate": False, "confidence": 0.0, "outcome": {}}

    monkeypatch.setattr("glorfindel.agent.GlorfindelAgent", _Agent)
    monkeypatch.setattr(cli, "_render_decision", lambda *a, **k: None)
    path = tmp_path / "mine_signals.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in (
        _line("detection", added_by_a_newer_writer=True, signal_format=1),
        _line("detection", signal_id="refused_one", signal_format=2),
        _line("fault_started"))) + "\n")
    result = CliRunner().invoke(cli.cli, ["respond", str(path), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert [s["event"] for s in seen] == ["detection"]
    assert "added_by_a_newer_writer" not in seen[0] and "signal_format" not in seen[0]
    out = " ".join(result.output.split())
    assert "added_by_a_newer_writer" in out and "signal_format 2" in out and "neither an injector's" in out


def test_a_refusal_is_logged_and_counted(caplog):
    with caplog.at_level("WARNING"):
        signal_origin.refuse(_line("recovery_complete"), "pas d'ici", "x_signals.jsonl")
        signal_origin.refuse(_line("recovery_complete"), "pas d'ici", "x_signals.jsonl")
    assert signal_origin.refused_counts() == {"recovery_complete": 2}
    kept = json.loads(signal_origin.REFUSALS_FILE.read_text())
    assert kept["counts"] == {"recovery_complete": 2} and kept["last"]["source"] == "x_signals.jsonl"
    assert "recovery_complete" in caplog.text
    assert stat.S_IMODE(signal_origin.REFUSALS_FILE.stat().st_mode) == 0o600


# ── The watch, end to end ─────────────────────────────────────────────────────────────

_FORGER = """
import json, sys
lines = json.loads(sys.argv[2])
with open(sys.argv[1], "a") as f:
    for line in lines:
        f.write(json.dumps(line) + "\\n")
"""


def _run_watch(tmp_path, monkeypatch, lines, expect, prepare=None, slow_respond=0.0, slow_poll=0.0, exit_code=0):
    """The watch (dry-run) on tmp_path/runs, HOME in tmp_path; `lines` appended by ANOTHER
    process once it runs. Returns (what reached respond, what the poll was asked, output).
    `prepare(signals)`: what runs/annatar/ holds before the watch starts; `slow_respond`, `slow_poll`:
    how long a decision, a search take (SEC8) — counted from the end of the poll that read
    `lines`, never from the moment a worker takes one: on a loaded runner, the poll itself may
    last longer than the decision, which then ended — its room given back — while lines were
    still read (FLK4, #1131). Held on that event alone, never on a clock: a gate let go after 10 s
    brought `3 == 4` back on a poll that lasted longer (FLK5, #1220) — released when the watch
    returns too, so no decision is left waiting. `exit_code`: a watch that refuses to run
    (SEC-B) — then it never beat."""
    from click.testing import CliRunner

    from glorfindel import cli
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("glorfindel.watch.beat._INJECTORS_DIR", home / ".glorfindel" / "injectors")
    runs = tmp_path / "runs"
    signals = runs / "annatar"     # SEC18: an injector's signals, in Annatar's own directory
    signals.mkdir(parents=True)
    if prepare is not None:
        prepare(signals)
    responded: list[dict] = []
    polled: list[dict] = []
    read = threading.Event()     # the poll that read `lines` has ended (FLK4)

    class _Agent:
        def __init__(self, **kw):
            self.autonomy = SimpleNamespace(default="human_only", assets=[])
            self.config_error = ""
            self.connector = SimpleNamespace(permission_mode=lambda: "read_write")

        def respond(self, data):
            if slow_respond:
                read.wait()
            time.sleep(slow_respond)
            responded.append(data)
            return {"action": "none", "escalate": False, "confidence": 0.0, "outcome": {}}

    def _resolve(data, ip_owners=None):
        polled.append(data)
        if slow_poll:
            read.wait()
        time.sleep(slow_poll)
        return {**data, "event": "detection"}

    monkeypatch.setattr("glorfindel.agent.GlorfindelAgent", _Agent)
    monkeypatch.setattr("glorfindel.agent.resolve_attack_started", _resolve)
    monkeypatch.setattr(cli, "_find_rules_file", lambda: None)
    monkeypatch.setattr(cli, "_render_decision", lambda *a, **k: None)
    monkeypatch.setattr("eregion_core.inscription.TagEnrollment", lambda *a, **k: (lambda rid: True))
    import atexit
    import signal as signalmod
    monkeypatch.setattr(atexit, "register", lambda *a, **k: None)
    monkeypatch.setattr(signalmod, "signal", lambda *a, **k: None)
    real_sleep = time.sleep
    calls = [0]
    beat_seen: list[bool] = []
    inside = [False]

    def _sleep(s):
        # Only the watch's own loop: not a worker, nor subprocess's wait below.
        if threading.current_thread() is not threading.main_thread() or inside[0]:
            return real_sleep(s)
        calls[0] += 1
        if calls[0] == 1:
            beat = home / ".glorfindel" / "injectors" / "watch_heartbeat"
            # Theirs to read (the injectors' image may run as another user): nothing secret.
            beat_seen.append(beat.is_file() and stat.S_IMODE(beat.stat().st_mode) == 0o644)
            inside[0] = True
            try:
                subprocess.run([sys.executable, "-c", _FORGER, str(signals / "forged_signals.jsonl"),
                                json.dumps(lines)], check=True, timeout=60)
            finally:
                inside[0] = False
            return
        if calls[0] == 2:
            read.set()                         # the tick that read `lines` is over
            deadline = time.monotonic() + 10
            while len(responded) < expect and time.monotonic() < deadline:
                real_sleep(0.05)
            real_sleep(0.2)                    # what else would arrive, given the time
            raise KeyboardInterrupt
        return real_sleep(0)

    monkeypatch.setattr("glorfindel.watch.loop.time.sleep", _sleep)
    try:
        result = CliRunner().invoke(cli.cli, ["watch", str(runs), "--dry-run", "--interval", "0"])
    finally:
        read.set()                             # a decision still held is let go: none waits past the test
    assert result.exit_code == exit_code, result.output
    if exit_code:
        assert beat_seen == [] and not (home / ".glorfindel" / "injectors" / "watch_heartbeat").exists()
        return responded, polled, result.output
    assert beat_seen == [True]
    assert not (home / ".glorfindel" / "injectors" / "watch_heartbeat").exists()     # removed at stop
    return responded, polled, result.output


def test_the_watch_makes_the_injectors_directory_first(tmp_path, monkeypatch):
    """Before anything else — the config, the agent, the first heartbeat: a `docker compose
    run annatar` on a fresh host would otherwise have docker make it, as root."""
    from click.testing import CliRunner

    from glorfindel import cli
    made = tmp_path / "home" / ".glorfindel" / "injectors"
    monkeypatch.setattr("glorfindel.watch.beat._INJECTORS_DIR", made)

    class Started(Exception):
        pass

    def started(*a, **k):
        assert made.is_dir() and stat.S_IMODE(made.stat().st_mode) == 0o755
        raise Started

    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", started)
    monkeypatch.setenv("GLORFINDEL_DEBUG", "1")         # the CLI re-raises Started as it is
    runs = tmp_path / "runs"
    runs.mkdir()
    result = CliRunner().invoke(cli.cli, ["watch", str(runs), "--dry-run"])
    assert isinstance(result.exception, Started), result.output


def test_a_recovery_complete_written_in_runs_by_another_process_never_acts(tmp_path, monkeypatch):
    """V-05: the forged recovery_complete (Run Command "neutralized"), a forged detection
    carrying its own row, an unknown event and a run id that is a path never reach the
    defender's decision; the attack_started reaches the poll without the query it brought,
    the detection_missed its proposal. Each refusal is said and counted."""
    t0 = time.time() - 60
    lines = [
        _line("recovery_complete", raw_signal={"run_command_neutralized": True}),
        _line("detection", raw_signal={"first_result_row": {"Computer": "web", "MaxWrite": 1e9}}),
        _line("something_else"),
        _line("attack_started", context={"run_id": "../../x"}),
        _line("attack_started", raw_signal={"attack_time": t0, "detection_query": "print x=1"}),
        _line("detection_missed", raw_signal={"failed_query": "q"}),
        _line("attack_adapted", raw_signal={"blocked_ip": "203.0.113.9"}),
    ]
    responded, polled, out = _run_watch(tmp_path, monkeypatch, lines, expect=2)
    assert sorted(d["event"] for d in responded) == ["detection", "detection_missed"], out
    assert not [d for d in responded if d.get("raw_signal", {}).get("first_result_row")]
    assert [p["raw_signal"] for p in polled] == [{"attack_time": t0}]
    assert signal_origin.refused_counts() == {"recovery_complete": 1, "detection": 1, "something_else": 1,
                                              "attack_started": 1, "attack_adapted": 1}
    assert out.count("Signal refused") == 5


# ── recovery_complete: only Glorfindel's own path ─────────────────────────────────────

def test_respond_vouches_only_for_the_defenders_directory(tmp_path, monkeypatch):
    """`glorfindel respond` on a file of runs/ (which the injectors write) vouches for
    nothing; on a file of ~/.glorfindel/recovery_signals/, written by `glorfindel restore`,
    its recovery_complete is Glorfindel's."""
    from click.testing import CliRunner

    from glorfindel import cli
    seen: list[bool] = []

    class _Agent:
        def __init__(self, **kw):
            pass

        def respond(self, data):
            seen.append(signal_origin.vouched(data))
            return {"action": "none", "escalate": False, "confidence": 0.0, "outcome": {}}

    monkeypatch.setattr("glorfindel.agent.GlorfindelAgent", _Agent)
    monkeypatch.setattr(cli, "_render_decision", lambda *a, **k: None)
    forged = tmp_path / "runs" / "recovery" / "x_signals.jsonl"
    forged.parent.mkdir(parents=True)
    forged.write_text(json.dumps(_line("recovery_complete", signal_id="a_recovery_complete")) + "\n")
    ours = signal_origin.write_recovery_signal(_line("recovery_complete", signal_id="b_recovery_complete",
                                                     context={"run_id": "b"}))
    for f in (forged, ours):
        assert CliRunner().invoke(cli.cli, ["respond", str(f), "--dry-run"]).exit_code == 0
    assert seen == [False, True]
    assert stat.S_IMODE(ours.stat().st_mode) == 0o600
    assert stat.S_IMODE(ours.parent.stat().st_mode) == 0o700


def test_a_link_into_the_defenders_directory_is_judged_by_what_it_points_to(tmp_path):
    """A link placed in ~/.glorfindel/recovery_signals/ that points into runs/ is a file of
    runs/; a link elsewhere that points into the directory is the directory's file."""
    ours = signal_origin.write_recovery_signal(_line("recovery_complete", context={"run_id": "r1"}))
    forged = tmp_path / "runs" / "x_signals.jsonl"
    forged.parent.mkdir()
    forged.write_text("{}\n")
    inside = signal_origin.RECOVERY_SIGNALS_DIR / "link_signals.jsonl"
    inside.symlink_to(forged)
    outside = tmp_path / "runs" / "to_ours_signals.jsonl"
    outside.symlink_to(ours)
    assert signal_origin.in_recovery_dir(ours) is True
    assert signal_origin.in_recovery_dir(inside) is False
    assert signal_origin.in_recovery_dir(outside) is True


def test_the_restore_signal_is_vouched_for_in_its_own_process_only(tmp_path):
    """Built by `glorfindel restore`: vouched here. The same line in another process — the
    watch — is not."""
    from glorfindel.cli import _build_recovery_signal
    sig = _build_recovery_signal(VM, {"run_command_neutralized": True}, 60)
    assert signal_origin.vouched(sig)
    code = ("import json, sys; from glorfindel import signal_origin; "
            "print(signal_origin.vouched(json.loads(sys.argv[1])))")
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-c", code, json.dumps(sig)], capture_output=True, text=True,
                         env=env, timeout=60)
    assert out.stdout.strip() == "False", out.stderr


# ── V-27: owner-only state, written whole ─────────────────────────────────────────────

def test_state_files_are_owner_only(tmp_path):
    from glorfindel import actions, escalations
    actions._save_isolation_state(VM, {"resource_id": VM, "placements": []})
    actions._save_block_state("web", "203.0.113.9", VM)
    escalations.record(signal_id="s", resource_id=VM, action="isolate_vm", escalation_type="mode_hold",
                       reason="r")
    for d in (actions._ISOLATION_STATE_DIR, actions._BLOCK_STATE_DIR):
        assert stat.S_IMODE(d.stat().st_mode) == 0o700, d
        for f in d.glob("*.json"):
            assert stat.S_IMODE(f.stat().st_mode) == 0o600, f
    assert stat.S_IMODE(escalations._STORE.stat().st_mode) == 0o600


def test_the_watch_start_makes_an_earlier_versions_state_owner_only():
    from glorfindel import actions
    d = actions._ISOLATION_STATE_DIR
    d.mkdir(parents=True)
    f = d / f"web--{actions._rid_hash(VM)}.json"
    f.write_text(json.dumps({"resource_id": VM, "placements": []}))
    os.chmod(d, 0o755)
    os.chmod(f, 0o644)
    actions.migrate_state_files()
    assert stat.S_IMODE(d.stat().st_mode) == 0o700 and stat.S_IMODE(f.stat().st_mode) == 0o600


def test_unreadable_states_names_what_cannot_be_read():
    from glorfindel import actions
    actions._save_isolation_state(VM, {"resource_id": VM, "placements": []})
    actions._save_block_state("web", "203.0.113.9", VM)
    assert actions.unreadable_states() == []
    (actions._ISOLATION_STATE_DIR / "x--00000000.json").write_text("{")
    (actions._BLOCK_STATE_DIR / "y--00000000.json").write_text('[1]')
    assert actions.unreadable_states() == ["blocks/y--00000000.json", "isolation/x--00000000.json"]
