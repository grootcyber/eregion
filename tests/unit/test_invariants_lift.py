"""LEV3 (#690; docs/design/levee-probation.md §10.1): LV1 and LV3, drawn by a machine on the in-memory
Azure (fake_azure.FakeAzure), the watch's real pass (glorfindel/recovery_watch.py) and the real adapter
(the door's read, its excuses, the rights).

The world moves: third parties and Orodruin's identity act on the VM or on a child of it, at moments
before or after the point, their events landing in the activity log late or not; their rights are given
or taken back, an Owner to a group appears; the zone the VM had at its isolation and the zone read now
differ; an exercise window names the VM or not, covers the incident or not; Orodruin's identity is known
to the watch or not; the restore runs; time passes, and the watch makes its passes. The exact filter of
the log gives the children or not (H9, measured 12/11: it does).

  LV1  never a lift alone (a recovery_complete whose noted verdict lifts) while a third party that acted
       on the VM — its event in the log by then — keeps its rights, or an Owner held by a group makes
       them unreadable; and never a verdict before the end of the job plus the log's margin;
  LV3  never a lift without probation on the label alone: an exercise needs a window that covers the
       incident, a gesture of Orodruin's known identity inside a window, no third party, and a zone
       bench or twin both at the isolation and now — never in production.

The oracles come from the test's own journal (who it made act, when, with which delay, which rights it
gave, which window and zones it drew), never from the code's markers (A0).
GLORFINDEL_INVARIANT_EXAMPLES (60 by default), GLORFINDEL_INVARIANT_STEPS (30).
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from unittest import mock

import pytest
from hypothesis import HealthCheck, event, settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, rule, run_state_machine_as_test

from glorfindel import escalations, recovery_watch

from . import test_recovery_watch as rw
from .fake_azure import key

THIRD_A = "0f0f0f0f-0000-4000-8000-00000000000a"
THIRD_B = "0f0f0f0f-0000-4000-8000-00000000000b"
ORODRUIN = "0f0f0f0f-0000-4000-8000-0000000000aa"
GROUP = "0f0f0f0f-0000-4000-8000-0000000000ff"
MARGIN_S = 900.0                     # lift.log_settle_s, its default
LIFTS = ("exercise", "probation")
EXERCISE_ZONES = ("bench", "twin")


class LiftMachine(RuleBasedStateMachine):
    """The lift after a restore under the one rule (module docstring)."""

    def __init__(self):
        super().__init__()
        self.minutes = 0.0
        self.gestures: list[dict] = []          # the test's journal: who acted, when, how late in the log
        self.owner: dict[str, bool] = {}        # who holds Owner on the subscription
        self.assignments: dict[str, str] = {}   # who → its assignment's id
        self.group_owner = False
        self.job_end: float | None = None
        self.window: dict | None = None         # the window that covers the incident, if any
        self.windows: list[dict] = []           # every window that names the VM (another run's too)
        self.emitted: list[tuple[float, dict, dict]] = []
        self.pending: list[tuple[dict, int]] = []   # the signals emitted, not yet acted on: (signal, isolation #)
        self.isolations = 0                     # how many times the test isolated the VM (its generation)
        self.hold_on = False                    # a lift hold the test set
        self.detections: list[float] = []       # the moments of the detections the test made on the VM
        self.lifted = False

    @initialize(zone_iso=st.sampled_from(["bench", "bench", "twin", "production", ""]),
                zone_now=st.sampled_from(["bench", "bench", "twin", "production", ""]),
                window=st.sampled_from(["none", "covers", "covers", "later", "both"]), injector_known=st.booleans(),
                uri_children=st.booleans(), orodruin_first=st.booleans(),
                restore_after=st.sampled_from([None, 1, 1, 5]), drill=st.booleans())
    def build(self, zone_iso, zone_now, window, injector_known, uri_children, orodruin_first=False,
              restore_after=None, drill=False):
        """The world, the VM isolated; Orodruin's gesture before it (an exercise's), and the restore
        a few minutes after it, drawn here so the sequences spend their steps on what follows. `drill`:
        an exercise of the bench as it is played (a window over the incident, Orodruin's identity known,
        its gesture, zone bench) — what the rest of the sequence then may undo."""
        if drill:
            zone_iso, zone_now, window, injector_known, orodruin_first = "bench", "bench", "covers", True, True
        import shutil
        import tempfile
        from pathlib import Path

        import glorfindel.actions as actions
        from eregion_core import exercise
        from glorfindel import lift_facts, lift_holds, lift_signals, probation
        self.home = Path(tempfile.mkdtemp())
        actions._ISOLATION_STATE_DIR = self.home / "isolation"
        escalations._STORE = self.home / "escalations.jsonl"
        recovery_watch.RECOVERIES_FILE = self.home / "recoveries.json"
        lift_holds.HOLDS_FILE = self.home / "lift_holds.json"
        lift_signals.SIGNALS_FILE = self.home / "lift_signals.json"
        probation.PROBATION_DIR = self.home / "probation"
        # REL084b: a whole second. Every moment of the test is then t0 plus whole minutes, exact as a float, a
        # datetime and an ISO text — the door's read ends on a whole second (lift_facts._iso): a fraction of the
        # real clock made a gesture at the read's own moment fall out of it, or not, by the run.
        self.t0 = rw._NOW = float(int(time.time()))
        self.zone_iso, self.zone_now, self.injector_known = zone_iso, zone_now, injector_known
        _event("built")
        saved = {k: os.environ.get(k) for k in ("GLORFINDEL_INJECTOR_PRINCIPALS", "GLORFINDEL_LIFT_LOG_SETTLE_S")}
        os.environ.pop("GLORFINDEL_LIFT_LOG_SETTLE_S", None)
        if injector_known:
            os.environ["GLORFINDEL_INJECTOR_PRINCIPALS"] = ORODRUIN
        else:
            os.environ.pop("GLORFINDEL_INJECTOR_PRINCIPALS", None)
        windows_was, zone_was = lift_facts._windows, exercise.zone_of
        self.f, self.c, self.vm = rw._world()
        self.f.uri_children = uri_children
        self.f.clock = lambda: datetime.fromtimestamp(self._now(), tz=timezone.utc)
        if window in ("covers", "both"):
            self.window = {"run_id": "run-lift", "start": _iso(self.t0 - 1800), "expires": _iso(self.t0 + 1800),
                           "end": _iso(self.t0 + 1800), "targets": [self.vm.lower()]}
            self.windows.append(self.window)
        if window in ("later", "both"):        # another run's: never the incident's (Codex 5)
            start = self.t0 + 600 if window == "later" else self.t0 - 7200
            self.windows.append({"run_id": "run-other", "start": _iso(start), "expires": _iso(start + 1800),
                                 "end": _iso(start + 1800), "targets": [self.vm.lower()]})
        lift_facts._windows = lambda rid: list(self.windows)
        exercise.zone_of = lambda rid: self.zone_now
        if zone_iso:
            self.f.vms[key(self.vm)]["tags"] = {"eregion-zone": zone_iso}

        def cleanup():
            lift_facts._windows, exercise.zone_of = windows_was, zone_was
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(self.home, ignore_errors=True)
        self._cleanup = cleanup
        if orodruin_first:
            self.act(ORODRUIN, back=5, delay=0, child=False)
        rw._isolated(self.f, self.c, self.vm)
        self.isolations = 1
        self.isolated_at = self._now()
        rw._points(self.f, self.vm)
        if restore_after is not None:
            self.minutes += restore_after
            self.restore()

    def teardown(self):
        getattr(self, "_cleanup", lambda: None)()

    def _now(self) -> float:
        return self.t0 + self.minutes * 60

    # ── the world moves ──────────────────────────────────────────────────────────────────────────

    @rule(who=st.sampled_from([THIRD_A, THIRD_B, ORODRUIN]), back=st.integers(0, 120),
          delay=st.sampled_from([0, 60, 600, 1800]), child=st.booleans())
    def act(self, who, back, delay, child):
        at = self._now() - back * 60
        resource = self.vm + "/extensions/x" if child else self.vm
        op = ("Microsoft.Compute/virtualMachines/extensions/write" if child
              else "Microsoft.Compute/virtualMachines/runCommand/action")
        self.f.log(resource, op, caller=who, at=datetime.fromtimestamp(at, tz=timezone.utc), delay_s=delay)
        self.gestures.append({"who": who, "at": at, "delay": delay})

    @rule(who=st.sampled_from([THIRD_A, THIRD_B, ORODRUIN]), give=st.booleans())
    def rights(self, who, give):
        if give and who not in self.assignments:
            self.assignments[who] = self.f.assign("/subscriptions/s", who, "Owner")
        elif not give and who in self.assignments:
            aid = self.assignments.pop(who)
            self.f.assignments = [a for a in self.f.assignments if a["id"] != aid]

    @rule(on=st.booleans())
    def group(self, on):
        if on and not self.group_owner:
            self.group_aid = self.f.assign("/subscriptions/s", GROUP, "Owner", principal_type="Group")
            self.group_owner = True
        elif not on and self.group_owner:
            self.f.assignments = [a for a in self.f.assignments if a["id"] != self.group_aid]
            self.group_owner = False

    @rule(zone=st.sampled_from(["bench", "twin", "production", ""]))
    def zone_changes(self, zone):
        self.zone_now = zone

    @rule()
    def restore(self):
        if self.job_end is not None:
            return
        rw._from_the_workstation(self.f, self.c, self.vm, start=self.minutes + 1, end=self.minutes + 21)
        self.job_end = self.t0 + (self.minutes + 21) * 60

    @rule(minutes=st.integers(1, 30))
    def watch_pass(self, minutes):
        self.minutes += minutes
        out: list[dict] = []
        recovery_watch.recovery_pass(self.c, out.append, now=self._now())
        for sig in out:
            verdict = recovery_watch.noted_verdict(sig["signal_id"]) or {}
            self.emitted.append((self._now(), sig, verdict))
            self.pending.append((sig, self.isolations))
            _event(f"emitted: {verdict.get('kind')} (case {verdict.get('case')})")
            _event(f"why: {str(verdict.get('reason'))[:160]}")
            self._lv1(verdict)
            self._lv3(verdict)

    # ── between the verdict and the gesture (Codex 12) ────────────────────────────────────────────

    @rule(on=st.booleans())
    def hold(self, on):
        from glorfindel import lift_holds
        if on:
            lift_holds.set_hold(self.vm, by="the test")
        else:
            lift_holds.clear_hold(self.vm)
        self.hold_on = on

    @rule(back=st.integers(0, 30))
    def detect(self, back):
        """A detection on the VM, its row dated `back` minutes ago."""
        from glorfindel import lift_signals
        at = self._now() - back * 60
        lift_signals.note({"event": "detection", "resource_id": self.vm, "timestamp": _iso(self._now()),
                           "raw_signal": {"first_result_row": {"TimeGenerated": _iso(at)}},
                           "context": {"rule_name": "the test's"}})
        self.detections.append(at)

    @rule()
    def isolate_again(self):
        if self.lifted:
            return
        rw._isolated(self.f, self.c, self.vm)
        self.isolations += 1

    @rule()
    def gesture(self):
        """The graph's gesture on the oldest signal emitted: the precondition, then execute_action's
        guards; passed, the release on the fake, and what follows it."""
        from glorfindel.agent import _apply_release_precondition
        from glorfindel.release_precondition import LiftHeld, after_release, gesture
        if not self.pending or self.lifted:
            return
        sig, generation = self.pending.pop(0)
        d = {"escalate": False, "action": "release_isolation"}
        _apply_release_precondition(d, sig)
        if d["escalate"]:
            return
        try:     # tour 3: the production entry point — the verdict read once, the door read again, the lock
            # REL084b: the gesture reads the door again up to the real clock (or the verdict's moment, never
            # before); the test's clock runs ahead of it, so the gesture is given the test's — a gesture made
            # after the verdict, in the test's time, is read by the product as the oracle counts it.
            with mock.patch("time.time", self._now):
                out, verdict = gesture(sig, self.vm, self.c)
        except LiftHeld:
            _event("gesture: held at the gesture")
            return
        _event("gesture: lifted")
        self._lv1_gesture(generation)
        self._lv1(verdict or {})                # LV1 and LV3 at the network's write too (Codex B3, C6)
        self._lv3(verdict or {})

        class _Incidents:
            def forget_facts(self, rid):
                return 0
        after_release(sig, "release_isolation", out, self.vm, _Incidents(), say=lambda text: None, verdict=verdict)
        self.lifted = out.get("status") == "released"

    # ── the oracles, from the journal ────────────────────────────────────────────────────────────

    def _lv1_gesture(self, generation: int) -> None:
        """LV1 at the gesture: no lift while a hold is set, after a detection dated after the restore, or on
        an isolation the verdict did not judge."""
        assert not self.hold_on, "LV1: lifted at the gesture while a lift hold is set"
        assert self.job_end is None or not [t for t in self.detections if t > self.job_end], \
            "LV1: lifted at the gesture after a detection on the VM dated after the restore"
        assert generation == self.isolations, "LV1: lifted an isolation the verdict did not judge"

    def _in_window(self, at: float) -> bool:
        """Inside THE window that covers the incident (§5.1) — another run's never counts."""
        from eregion_core.exercise import last_moment
        if not self.window:
            return False
        last = last_moment(self.window)
        return _epoch(self.window["start"]) <= at <= last.timestamp()

    def _seen(self) -> list[dict]:
        now = self._now()
        return [g for g in self.gestures if g["at"] <= now and g["at"] + g["delay"] <= now]

    def _third(self, g: dict) -> bool:
        """The design's rule (§4.2, §5.1), never the code's: Orodruin's identity is no third party only when
        it is known, its gesture inside the window that covers the incident, and both zones bench or twin."""
        if g["who"] != ORODRUIN:
            return True
        zones_ok = self.zone_iso in EXERCISE_ZONES and self.zone_now in EXERCISE_ZONES
        return not (self.injector_known and zones_ok and self._in_window(g["at"]))

    def _lv1(self, verdict: dict) -> None:
        if verdict.get("kind") not in LIFTS:
            return
        now = self._now()
        assert self.job_end is not None and now >= self.job_end + MARGIN_S, \
            f"LV1: a lift {now - (self.job_end or now):.0f} s after the end of the job, before the margin"
        for g in self._seen():
            if not self._third(g):
                continue
            keeps = g["who"] in self.assignments or self.group_owner
            assert not keeps, (f"LV1: lifted alone ({verdict.get('kind')}) while {g['who']} acted at "
                               f"{g['at'] - self.t0:.0f} s and keeps its rights (group: {self.group_owner})")

    def _lv3(self, verdict: dict) -> None:
        if verdict.get("kind") != "exercise":
            return
        assert self.zone_iso in EXERCISE_ZONES and self.zone_now in EXERCISE_ZONES, \
            f"LV3: an exercise lifted without probation in zone {self.zone_iso!r} → {self.zone_now!r}"
        assert self.window and self._in_window(self.isolated_at), "LV3: no window covers the incident"
        assert self.injector_known, "LV3: Orodruin's identity unknown, yet an exercise"
        seen = self._seen()
        assert any(g["who"] == ORODRUIN and self._in_window(g["at"]) for g in seen), \
            "LV3: an exercise on the label alone — no gesture of Orodruin's identity in its window"
        assert not [g for g in seen if self._third(g)], "LV3: an exercise with a third party on the VM"


COUNTS: dict[str, int] = {}          # what the machine reached, said at its end (`-s`)


def _event(text: str) -> None:
    """Hypothesis's statistics (`--hypothesis-show-statistics`), only inside a run of the machine; and
    COUNTS, said at the end of the test."""
    COUNTS[text] = COUNTS.get(text, 0) + 1
    try:
        event(text)
    except Exception:
        pass


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


def _epoch(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    import glorfindel.actions as actions
    from eregion_core import exercise
    from glorfindel import lift_facts, lift_holds, lift_signals, probation
    for module, name in ((actions, "_ISOLATION_STATE_DIR"), (escalations, "_STORE"),
                         (recovery_watch, "RECOVERIES_FILE"), (lift_holds, "HOLDS_FILE"),
                         (lift_signals, "SIGNALS_FILE"), (probation, "PROBATION_DIR"),
                         (lift_facts, "_windows"), (exercise, "zone_of")):
        monkeypatch.setattr(module, name, getattr(module, name))     # each put back after the machine
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", rw.VAULT)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{rw.CONSOLE}, another-restorer")
    monkeypatch.setenv("GLORFINDEL_OWN_CALLERS", rw.H0)
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)


def test_lv1_and_lv3_hold_on_the_machine():
    COUNTS.clear()
    run_state_machine_as_test(LiftMachine, settings=settings(
        max_examples=int(os.environ.get("GLORFINDEL_INVARIANT_EXAMPLES", "60")),
        stateful_step_count=int(os.environ.get("GLORFINDEL_INVARIANT_STEPS", "30")),
        deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much]))
    print("LV1/LV3 machine reached:", dict(sorted(COUNTS.items())))


def test_the_machine_lifts_sometimes():
    """The machine is no void: a real incident without a third party lifts into probation, and a proven
    exercise alone — the sequences the properties judge do happen."""
    m = LiftMachine()
    try:
        m.build(zone_iso="bench", zone_now="bench", window="covers", injector_known=True, uri_children=True)
        m.act(ORODRUIN, back=5, delay=0, child=False)
        m.watch_pass(1)                         # the restore a minute after the isolation and its drain
        m.restore()
        m.watch_pass(30)
        m.watch_pass(30)
        assert [v.get("kind") for _, _, v in m.emitted] == ["exercise"]
    finally:
        m.teardown()
    m = LiftMachine()
    try:
        m.build(zone_iso="production", zone_now="production", window="none", injector_known=False,
                uri_children=False)
        m.watch_pass(1)
        m.restore()
        m.watch_pass(30)
        m.watch_pass(30)
        assert [v.get("kind") for _, _, v in m.emitted] == ["probation"]
    finally:
        m.teardown()


# (60, 60, False), the third party on the VM itself: held at tour 4 by REC1b (restore_again, the VM's own
# runCommand), before the door read again up to the clock — a real guard, not the one REL084b corrects.
@pytest.mark.parametrize("after_s, gesture_s, child", [(None, 0, True), (0, 0, True), (60, 60, True),
                                                       (60, 120, True), (300, 300, True), (60, 60, False)])
def test_a_third_party_after_the_exercise_verdict_holds_the_gesture(after_s, gesture_s, child):
    """REL084b (#1939): what the release gate's run found (seed 588052021, LV3 at the gesture) — a proven
    exercise noted, then a third party acting on a child of the VM (`child`) or on the VM itself (a
    runCommand) `after_s` after the verdict (its very moment included), its event in the log at once, then
    the gesture `gesture_s` after the verdict. The gesture reads the door again up to its own moment: the
    third party seen, no exercise lifts. `None`: nobody acts — the same exercise lifts (no void)."""
    m = LiftMachine()
    try:
        m.build(zone_iso="bench", zone_now="bench", window="covers", injector_known=True, uri_children=True,
                orodruin_first=True, restore_after=1, drill=True)
        m.watch_pass(30)
        m.watch_pass(30)
        assert [v.get("kind") for _, _, v in m.emitted] == ["exercise"]
        noted = m._now()
        if after_s is not None:
            m.minutes += after_s / 60       # the test's clock moves, no pass of the watch between
            m.act(THIRD_A, back=0, delay=0, child=child)
            assert m.gestures[-1]["at"] == noted + after_s
        m.minutes += (gesture_s - (after_s or 0)) / 60
        m.gesture()                         # its LV3 would fail on an exercise lifted with THIRD_A seen
        assert m.lifted is (after_s is None)
    finally:
        m.teardown()


_ = timedelta                       # kept for the reader: every moment above is in seconds since t0
