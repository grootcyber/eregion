"""SRD1 (#2090): a run of the Stratus engine, on the dedicated subscription's path, waits for its
detection on the return channel after its teardown, the window still open, and writes its report
again with it — detected and its latency, missed under the watch's heartbeat, unknown otherwise,
the channel's refusals said (SEC21). The directory's path, a dry run, a run without Glorfindel, a
run that detonated nothing and a dirty teardown never wait. No Azure, no LLM, no real sleep: a fake
executor, a fake clock on the engine module, the channel's reads patched (as
tests/unit/test_annatar_detection.py does).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import annatar.runner.engine as engine_module
from annatar.runner import stratus_detection
from annatar.runner.engine import Engine
from eregion_core import watch_channel, watch_gate

from .test_annatar_stratus import (
    DIR_ENV,
    SUB_SCOPE,
    _dir_scenario,
    _fake_dir_executor,
    _fake_executor,
    _on_dedicated,
    _report,
    _scenario,
    _session,
    _signals,
)

RUN = "20260101T000030Z"
TTP = "T1651"   # _scenario()'s technique


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


class _Clock:
    """The engine module's clock: sleep advances time, the wait never blocks."""

    def __init__(self, start: float):
        self.now = start

    def time(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.now += s


@pytest.fixture
def channel(tmp_path, monkeypatch, signed_channel):
    """As an armed Orodruin stands on the dedicated subscription, with a return channel whose
    heartbeat is fresh and knows the run's window; ``detections`` are signed by the watch's key
    the injector pins (SEC21), ``raw`` filed as they are. ``reads`` counts the channel's reads of
    detections — none means the run never waited."""
    import time as _time

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    _on_dedicated(monkeypatch)
    clock = _Clock(_time.time())
    monkeypatch.setattr(engine_module, "time", clock)
    ch = SimpleNamespace(detections=[], raw=[], heartbeat=None, reads=[], clock=clock,
                         start=clock.now, carried=[], interrupt=False)
    monkeypatch.setenv(watch_channel.CHANNEL_ENV, "https://account.blob.core.windows.net/watch")

    def read_named(run_id, **k):
        ch.reads.append(run_id)
        if ch.interrupt:
            raise KeyboardInterrupt("Ctrl-C during the wait")
        return [signed_channel.sign(d, run_id, n) for n, d in enumerate(ch.detections)] + list(ch.raw)

    monkeypatch.setattr(watch_channel, "read_named", read_named)
    # SEC21b: the heartbeat lists what the watch delivered for the run — every detection filed.
    monkeypatch.setattr(watch_channel, "read_heartbeat", lambda **k: ch.heartbeat or {
        "at": _iso(clock.now), "since": _iso(clock.now - 86400), "windows": [RUN],
        "covers": {RUN: sorted(signed_channel.sign(d, RUN, n)[0] for n, d in enumerate(ch.detections))}})

    def carry(run_id, runs_dir):   # what publish_report carries, as it was then
        ch.carried.append(json.loads(next((tmp_path / "runs" / "annatar").glob("2*.json")).read_text()))

    monkeypatch.setattr(engine_module, "carry_run", carry)
    return ch


def _detection(seen: float, ttp: str = TTP, resource_id: str = SUB_SCOPE) -> dict:
    """A detection as the watch signs it for a run of the engine (CHN1): filed under the window's
    one target, the subscription."""
    return {"event": "detection", "ttp": ttp, "resource_id": resource_id, "detected_at": _iso(seen)}


def _run(tmp_path, engine=None, scenario=None, **fake):
    ex, r, calls = _fake_executor(tmp_path, **fake)
    out = (engine or Engine(publish_report=True))._run_stratus(
        scenario or _scenario(), RUN, _session(tmp_path), r, executor=ex)
    return out, calls


def _window(tmp_path) -> dict:
    return json.loads((tmp_path / "exercises" / f"{RUN}.json").read_text())


# ── The run waits, and its report says what the channel said ─────────────────────────────

def test_a_signed_detection_of_the_run_is_read_its_report_and_outcome_say_it(tmp_path, channel):
    channel.detections = [_detection(channel.start + 42)]
    out, calls = _run(tmp_path)
    assert calls[-1] == "probe:after"                       # the wait comes after the teardown
    assert channel.reads and set(channel.reads) == {RUN}
    assert (out.detection, out.detection_latency_s, out.error) == ("detected", 42.0, None)
    m = _report(tmp_path)["metrics"]
    assert (m["detection"], m["detection_latency_s"]) == ("detected", 42.0)
    assert m["detection_note"] == stratus_detection.READ
    # The first report said the run waits; the one after the wait replaced it, on the channel too.
    assert [c["metrics"]["detection"] for c in channel.carried] == ["unknown", "detected"]
    assert channel.carried[0]["metrics"]["detection_note"] == stratus_detection.PENDING
    assert _window(tmp_path)["end"] is not None              # closed after the wait
    assert "detection_missed" not in _signals(tmp_path)


def test_the_wait_runs_with_the_window_still_open(tmp_path, channel, monkeypatch):
    seen = []
    wait = Engine._wait_and_emit_feedback

    def spy(self, run_id, *a, **k):
        seen.append(_window(tmp_path)["end"])
        return wait(self, run_id, *a, **k)

    monkeypatch.setattr(Engine, "_wait_and_emit_feedback", spy)
    channel.detections = [_detection(channel.start + 5)]
    _run(tmp_path)
    assert seen == [None]


@pytest.mark.parametrize("record", [
    {"ttp": "T1078.004"},                                                             # another technique
    {"resource_id": "/subscriptions/44444444-4444-4444-4444-444444444444"},          # another target
    {"before": True},                                                                 # before T0
], ids=["other-technique", "other-target", "before-t0"])
def test_a_detection_not_of_this_run_never_counts(tmp_path, channel, record):
    """Of another technique, on another subscription, or seen before T0: never this run's — under
    a heartbeat that vouches for the wait, the run is missed and says so to Glorfindel."""
    record = dict(record)
    seen = channel.start - 60 if record.pop("before", False) else channel.start + 10
    channel.detections = [{**_detection(seen), **record}]
    out, _ = _run(tmp_path)
    assert out.detection == "missed"
    assert _report(tmp_path)["metrics"]["detection"] == "missed"
    assert "detection_missed" in _signals(tmp_path)


def test_a_detection_signed_for_another_run_is_refused_never_counted(tmp_path, channel,
                                                                     signed_channel):
    """SEC21: a detection signed for another run, copied under this one — refused, said in the
    report, never detected and never a miss."""
    channel.raw = [signed_channel.sign(_detection(channel.start + 10), "20260101T000099Z", 7)]
    out, _ = _run(tmp_path)
    m = _report(tmp_path)["metrics"]
    assert out.detection == "unknown" and m["detection"] == "unknown"
    assert m["detection_refused_total"] >= 1 and m["detection_refused"]
    assert "detection_missed" not in _signals(tmp_path)


def test_an_unsigned_detection_is_refused_and_said(tmp_path, channel):
    channel.raw = [("rule-forged-00000001", {**_detection(channel.start + 10), "exercise_run": RUN})]
    out, _ = _run(tmp_path)
    m = _report(tmp_path)["metrics"]
    assert out.detection == "unknown"
    assert m["detection_refused_total"] == 1
    assert "detection_missed" not in _signals(tmp_path)


def test_silence_under_the_heartbeat_is_a_miss_and_detection_missed_is_emitted(tmp_path, channel):
    out, _ = _run(tmp_path)
    assert out.detection == "missed" and out.detection_latency_s is None
    assert _report(tmp_path)["metrics"]["detection"] == "missed"
    assert "detection_missed" in _signals(tmp_path)


def test_a_heartbeat_that_no_longer_knows_the_window_is_never_a_miss(tmp_path, channel):
    """A wire whose wait outlived its window and grace: the watch's heartbeat no longer lists the
    run — unknown, never a miss (watch_channel.miss_unprovable)."""
    channel.heartbeat = {"at": _iso(channel.start + 10_000), "since": _iso(channel.start - 86400),
                         "windows": [], "covers": {}}
    out, _ = _run(tmp_path)
    assert out.detection == "unknown"
    assert "detection_missed" not in _signals(tmp_path)


def test_without_a_channel_the_detection_is_unknown(tmp_path, channel, monkeypatch):
    monkeypatch.delenv(watch_channel.CHANNEL_ENV)
    out, _ = _run(tmp_path)
    assert out.detection == "unknown" and _report(tmp_path)["metrics"]["detection"] == "unknown"
    assert channel.reads == []
    assert "detection_missed" not in _signals(tmp_path)


def test_a_watch_stopped_since_the_detonation_measures_nothing(tmp_path, channel):
    """The watch stops during the teardown and is not back within 30 s: unknown, never a miss."""
    def run():
        ex, r, calls = _fake_executor(tmp_path)
        cleanup = ex.cleanup

        def stop_then_cleanup():
            channel.heartbeat = {"at": _iso(channel.start - 3600), "since": _iso(channel.start - 86400),
                                 "windows": [RUN], "covers": {RUN: []}}
            cleanup()

        ex.cleanup = stop_then_cleanup
        return Engine()._run_stratus(_scenario(), RUN, _session(tmp_path), r, executor=ex)

    out = run()
    assert out.detection == "unknown"
    assert channel.reads == []
    assert "detection_missed" not in _signals(tmp_path)


# ── The run never waits ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("engine, scenario, fake, why", [
    (Engine(dry_run=True), None, {}, stratus_detection.DRY_RUN),
    (Engine(without_glorfindel=True), None, {}, watch_gate.NOT_MEASURED),
    (None, None, {"before": False}, stratus_detection.NOT_STARTED),          # nothing detonated
    (None, _scenario(detection={}), {}, stratus_detection.NOT_STARTED),      # no attack_started
], ids=["dry-run", "without-glorfindel", "not-detonated", "no-detection-block"])
def test_a_run_that_does_not_wait_says_why(tmp_path, channel, engine, scenario, fake, why):
    out, _ = _run(tmp_path, engine=engine, scenario=scenario, **fake)
    assert channel.reads == []
    assert out.detection == "unknown"
    assert _report(tmp_path)["metrics"]["detection_note"] == why


@pytest.mark.parametrize("fake, said", [
    ({"after": False}, "initial_state_after FAIL"),
    ({"after_raises": True}, "initial_state_after ERROR"),
], ids=["return-not-restored", "after-probe-failed"])
def test_a_dirty_teardown_is_said_at_once_never_waited_on(tmp_path, channel, fake, said):
    out, _ = _run(tmp_path, **fake)
    assert channel.reads == []
    assert out.detection == "unknown" and out.error
    note = _report(tmp_path)["metrics"]["detection_note"]
    assert note.startswith("not measured: the teardown did not pass") and said in note


def test_a_failed_cleanup_is_never_waited_on(tmp_path, channel):
    ex, r, _ = _fake_executor(tmp_path)

    def broken():
        raise RuntimeError("cleanup failed")

    ex.cleanup = broken
    out = Engine()._run_stratus(_scenario(), RUN, _session(tmp_path), r, executor=ex)
    assert channel.reads == [] and out.detection == "unknown"
    assert "cleanup ERROR" in _report(tmp_path)["metrics"]["detection_note"]


def test_the_directory_path_never_waits(tmp_path, channel, monkeypatch):
    """The channel signs nothing for a run of the dedicated tenant: its run never waits, its
    report says why."""
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    ex, r, calls = _fake_dir_executor(tmp_path)
    out = Engine()._run_stratus(_dir_scenario(), RUN, _session(tmp_path), r, executor=ex)
    assert "detonate" in calls and "cleanup" in calls
    assert channel.reads == [] and out.detection == "unknown"
    assert _report(tmp_path)["metrics"]["detection_note"] == stratus_detection.DIRECTORY


# ── Interrupted during the wait ──────────────────────────────────────────────────────────

def test_a_ctrl_c_during_the_wait_leaves_the_first_report_and_closes_the_window(tmp_path, channel):
    channel.interrupt = True
    with pytest.raises(KeyboardInterrupt):
        _run(tmp_path)
    assert channel.reads == [RUN]
    m = _report(tmp_path)["metrics"]
    assert (m["detection"], m["detection_note"]) == ("unknown", stratus_detection.PENDING)
    assert [c["metrics"]["detection"] for c in channel.carried] == ["unknown"]
    assert _window(tmp_path)["end"] is not None


# ── Why a run does not wait, in order ────────────────────────────────────────────────────

_CLEAN = {"warmup": "PASS", "detonate": "PASS", "revert": "PASS", "cleanup": "PASS",
          "initial_state_after": "PASS"}


def _no_wait(**over):
    kw = {"directory": False, "dry_run": False, "without_glorfindel": False, "timeout_s": 300.0,
          "checks": dict(_CLEAN)}
    kw.update(over)
    return stratus_detection.no_wait(**kw)


def test_no_wait_waits_only_on_a_clean_detonated_run_of_the_subscription():
    assert _no_wait() == ""
    assert _no_wait(checks={**_CLEAN, "revert": "SKIPPED"}) == ""   # a revert not supported: clean
    assert _no_wait(directory=True, dry_run=True) == stratus_detection.DIRECTORY
    assert _no_wait(dry_run=True, without_glorfindel=True) == stratus_detection.DRY_RUN
    assert _no_wait(timeout_s=0.0) == stratus_detection.NOT_STARTED
    assert _no_wait(checks={**_CLEAN, "revert": "INTERRUPTED"}).startswith(
        "not measured: the teardown")
    assert "cleanup not run" in _no_wait(checks={"detonate": "PASS"})


def test_what_the_channel_signs_for_the_engine_run_is_what_the_run_reads(tmp_path, channel,
                                                                        signed_channel, monkeypatch):
    """The reader held against CHN1's writer: the watch notes a control-plane detection it read as
    this run's exercise; the channel files it, against the run's own window (still open, read at
    the wait), under the window's one target — the run counts it, its latency from T0."""
    noted = {"event": "detection", "signal_id": "rule-bastion-00000001", "ttp": TTP,
             "resource_id": f"{SUB_SCOPE}/resourceGroups/stratus-red-team-abc1/providers/x/y",
             "detected_at": _iso(channel.start + 75), "rule": "r", "watch_run_id": "w",
             watch_channel.ENGINE_RUN: RUN}

    def read_named(run_id, **k):
        channel.reads.append(run_id)
        delivered = watch_channel.Publisher._deliveries(noted, [_window(tmp_path)])
        return [signed_channel.sign(body, run, 0) for run, body in delivered if run == run_id]

    monkeypatch.setattr(watch_channel, "read_named", read_named)
    out, _ = _run(tmp_path)
    assert (out.detection, out.detection_latency_s) == ("detected", 75.0)


# ── T0: just before the detonation, never before the warmup ─────────────────────────────

def _slow_warmup_run(tmp_path, channel, warmup_s: float):
    """A warmup that lasts ``warmup_s`` on the engine's clock (a Bastion takes minutes)."""
    ex, r, _ = _fake_executor(tmp_path)
    warmup, detonate = ex.warmup, ex.detonate
    at = {}

    def slow():
        out = warmup()
        channel.clock.sleep(warmup_s)
        return out

    def detonating():
        at["detonate"] = channel.clock.now
        detonate()

    ex.warmup, ex.detonate = slow, detonating
    out = Engine()._run_stratus(_scenario(), RUN, _session(tmp_path), r, executor=ex)
    return out, at["detonate"]


def test_t0_is_taken_just_before_the_detonation_never_before_the_warmup(tmp_path, channel):
    channel.detections = [_detection(channel.start + 600 + 42)]
    out, detonated_at = _slow_warmup_run(tmp_path, channel, 600)
    assert detonated_at == channel.start + 600
    m = _report(tmp_path)["metrics"]
    assert m["attack_time"] == detonated_at
    assert (out.detection, out.detection_latency_s, m["detection_latency_s"]) == ("detected", 42.0, 42.0)


def test_a_detection_raised_by_the_warmup_is_never_the_runs(tmp_path, channel):
    """The warmup's own writes may fire a rule: seen before the detonation, never this run's."""
    channel.detections = [_detection(channel.start + 300)]
    out, _ = _slow_warmup_run(tmp_path, channel, 600)
    assert out.detection == "missed"


# ── A wait that fails never raises a clean run ──────────────────────────────────────────

SECRET = "https://account.blob.core.windows.net/watch?sig=SECRET"


def test_a_wait_that_fails_leaves_the_run_unknown_never_raised(tmp_path, channel, monkeypatch):
    """The wait raises (not a Ctrl-C — a read of the channel already falls toward unknown on its
    own): the run returns, unknown, its report says the wait failed by the exception's type alone
    — never its text — and the window is closed."""
    def broken(self, run_id, *a):
        channel.reads.append(run_id)
        raise RuntimeError(f"read failed at {SECRET}")

    monkeypatch.setattr(Engine, "_channel_latency", broken)
    out, _ = _run(tmp_path)
    assert channel.reads and out.detection == "unknown" and out.error is None
    m = _report(tmp_path)["metrics"]
    assert m["detection"] == "unknown"
    assert m["detection_note"] == stratus_detection.FAILED.format("RuntimeError")
    assert "SECRET" not in json.dumps(m)
    assert [c["metrics"]["detection_note"] for c in channel.carried][-1] == m["detection_note"]
    assert _window(tmp_path)["end"] is not None


def test_a_report_after_the_wait_that_fails_keeps_the_first_never_raised(tmp_path, channel,
                                                                         monkeypatch):
    """The wait read a detection, but carrying the report after it fails: the run returns, never
    raised, the first report carried stays the last that reached the channel."""
    channel.detections = [_detection(channel.start + 42)]
    carried = []

    def carry(run_id, runs_dir):
        if carried:
            raise OSError("channel unwritable")
        carried.append(run_id)

    monkeypatch.setattr(engine_module, "carry_run", carry)
    out, _ = _run(tmp_path)
    assert out.detection == "unknown" and out.error is None
    assert carried == [RUN]
    assert _report(tmp_path)["metrics"]["detection_note"] == stratus_detection.FAILED.format("OSError")
