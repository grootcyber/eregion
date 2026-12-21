"""LEV5 (#1655; docs/design/levee-probation.md §3, §4.4, §4.6, §6, Codex 9): what a human sees of the lift after a
restore and of the probation, on the watch's side — the door as the server confirms a lift with it
(glorfindel/lift_door.py), « Verify » asked on a card and answered by the watch's pass, a lift by ``--yes`` refused
on a door that reads open or unreadable (``release`` and ``reset``, ``--door``), the approval in one click refused
there too (``approval_door``), the probation's line in ``glorfindel list`` and its card ``probation_started``, and
the bot's cards of the lift (glorfindel/bot_lift.py).

Every identifier is made up; a throwaway HOME (the conftest); no Azure, no network, no model. Mutants M9927–M9940
(scripts/mutants/LEV5.py).
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pytest
from click.testing import CliRunner

from glorfindel import escalations, lift_door, probation, probation_view, recovery_watch
from glorfindel.actions import _save_isolation_state

VM = "/subscriptions/s/resourceGroups/rg-l/providers/Microsoft.Compute/virtualMachines/vm-l"
ISOLATED_AT = "2026-12-01T10:00:00+00:00"
T_READ = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc).timestamp()


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)


def _isolated(rid: str = VM, at: str = ISOLATED_AT) -> None:
    _save_isolation_state(rid.rsplit("/", 1)[-1], {"resource_id": rid, "isolated_at": at})


def _read(verdict: str, rid: str = VM, now: float = T_READ, job: str = "job-1", why=("x acted and keeps Owner",)):
    """The watch's reading of the door, noted beside its job as its pass notes it."""
    recovery_watch._note(rid, job, now, {rid.lower()}, door_read=lift_door.reading({"verdict": verdict,
                                                                                   "why": list(why)}, now))


def _get(esc_id: str) -> dict:
    return next(e for e in escalations.all_escalations() if e.get("id") == esc_id)


def _door_card(rid: str = VM) -> str:
    return escalations.record(signal_id=f"recovery-{rid}", resource_id=rid, action="review_door",
                              escalation_type="lift_door_open", reason="the door is not proven closed")


# ── The door as the server confirms a lift with it ──────────────────────────────────────────────

def test_no_reading_no_card_is_not_read_and_a_lift_is_as_before():
    _isolated()
    s = lift_door.state(VM)
    assert s == {"door": "not_read", "why": [], "read_at": "", "card": ""}
    assert lift_door.refusal(VM, None) == ""
    assert "not read" in lift_door.said(s)


@pytest.mark.parametrize("verdict", ["open", "unreadable"])
def test_a_door_read_open_or_unreadable_refuses_a_lift_that_does_not_carry_its_state(verdict):
    """Codex 9: never one click — refused without the state, refused with another, given with that very one."""
    _isolated()
    _read(verdict)
    s = lift_door.state(VM)
    assert s["door"] == verdict and s["read_at"].startswith("2026-12-01T12:00")
    for wrong in (None, "", "closed", "not_read", "open" if verdict == "unreadable" else "unreadable"):
        why = lift_door.refusal(VM, wrong)
        assert why.startswith("Nothing lifted:") and f"the door reads {verdict}" in why, wrong
    assert lift_door.refusal(VM, verdict) == ""


def test_a_door_read_closed_lifts_as_its_rule_says():
    _isolated()
    _read("closed", why=())
    assert lift_door.state(VM)["door"] == "closed"
    assert lift_door.refusal(VM, None) == "" and lift_door.refusal(VM, "open") == ""
    assert lift_door.said(lift_door.state(VM)).startswith("the door reads closed — rights not held")


def test_the_last_reading_wins_and_one_of_another_quarantine_is_never_read():
    _isolated()
    _read("open", now=T_READ, job="job-1")
    _read("closed", now=T_READ + 60, job="job-2")
    assert lift_door.state(VM)["door"] == "closed"
    _isolated(at="2026-12-02T10:00:00+00:00")          # isolated again after both readings
    assert lift_door.state(VM)["door"] == "not_read"


def test_a_door_card_with_no_reading_is_unreadable_never_closed():
    _isolated()
    esc_id = _door_card()
    s = lift_door.state(VM)
    assert s["door"] == "unreadable" and s["card"] == esc_id
    assert lift_door.refusal(VM, None).startswith("Nothing lifted")


def test_a_state_that_cannot_be_read_is_unreadable(monkeypatch):
    _isolated()
    monkeypatch.setattr(recovery_watch, "_load", lambda: (_ for _ in ()).throw(OSError("disk gone")))
    s = lift_door.state(VM)
    assert s["door"] == "unreadable" and "disk gone" in s["why"][0]


def test_a_reading_of_any_other_verdict_is_unreadable():
    r = lift_door.reading({"verdict": "half-open", "why": ["a"] * 9}, T_READ)
    assert r["verdict"] == "unreadable" and len(r["why"]) == 4 and r["read_at"] == "2026-12-01T12:00:00+00:00"
    assert lift_door.reading(None, T_READ)["verdict"] == "unreadable"


# ── « Verify »: asked on the card, answered by the watch's pass ─────────────────────────────────

def test_verify_is_asked_on_a_door_card_only():
    _isolated()
    esc_id = _door_card()
    at = escalations.request_door_check(esc_id)
    assert [e["id"] for e in escalations.door_checks_requested()] == [esc_id]
    assert _get(esc_id)["door_check_requested"] == at
    other = escalations.record(signal_id="s-other", resource_id=VM, action="review_recovery",
                               escalation_type="lift_human", reason="marked")
    with pytest.raises(ValueError):
        escalations.request_door_check(other)
    with pytest.raises(KeyError):
        escalations.request_door_check("no-such-card")


def test_a_reading_after_the_request_answers_it_on_the_card_and_clears_it():
    _isolated()
    esc_id = _door_card()
    asked = escalations.request_door_check(esc_id)
    when = datetime.fromisoformat(asked).timestamp()
    read = lift_door.reading({"verdict": "open", "why": ["x keeps Owner"]}, when)   # the same second
    assert escalations.note_door_read(VM, read) == 1
    card = _get(esc_id)
    assert card["door_read"]["verdict"] == "open" and "door_check_requested" not in card
    assert escalations.door_checks_requested() == []


def test_a_reading_before_the_request_does_not_answer_it():
    _isolated()
    esc_id = _door_card()
    escalations.request_door_check(esc_id)
    old = lift_door.reading({"verdict": "open"}, time.time() - 3600)
    assert escalations.note_door_read(VM, old) == 1                    # its verdict is new: noted
    assert _get(esc_id)["door_check_requested"]            # the request still waits
    assert escalations.note_door_read(VM, old) == 0                    # nothing new: no rewrite


def test_a_request_and_a_reading_compare_as_moments_not_as_text():
    assert escalations._not_after("2026-12-01T12:00:00.900000+00:00", "2026-12-01T12:00:00+00:00")
    assert not escalations._not_after("2026-12-01T12:00:01+00:00", "2026-12-01T12:00:00+00:00")
    assert escalations._not_after("2026-12-01T11:00:00+00:00", "2026-12-01T12:00:00+01:00")          # the same
    assert not escalations._not_after("2026-12-01T11:00:01+00:00", "2026-12-01T12:00:00+01:00")
    assert not escalations._not_after("", "2026-12-01T12:00:00+00:00")
    assert not escalations._not_after("garbage", "2026-12-01T12:00:00+00:00")


def test_the_watchs_pass_notes_the_door_beside_its_job_and_on_the_cards(monkeypatch):
    """`_one` notes what `judge` read of the door (recoveries.json, then the cards)."""
    _isolated()
    esc_id = _door_card()
    escalations.request_door_check(esc_id)
    recovery_watch._note_door(VM, "job-9", time.time() + 5, {VM.lower()}, {"verdict": "open", "why": ["w"]})
    assert recovery_watch.seen(VM, "job-9")["door_read"]["verdict"] == "open"
    card = _get(esc_id)
    assert card["door_read"]["why"] == ["w"] and "door_check_requested" not in card


def test_the_watchs_pass_on_a_restore_notes_the_door_its_rule_read(monkeypatch):
    """The same calculation as the lift's: the pass of the recoveries (REC1 + LEV3, on the in-memory Azure)
    notes the door its rule judged — what the console and the bot then say, and confirm a lift with."""
    from . import test_recovery_watch as rw
    rw._NOW = time.time()
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", rw.VAULT)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{rw.CONSOLE}, another-restorer")
    monkeypatch.setenv("GLORFINDEL_OWN_CALLERS", rw.H0)
    monkeypatch.delenv("GLORFINDEL_LIFT_LOG_SETTLE_S", raising=False)
    monkeypatch.delenv("GLORFINDEL_INJECTOR_PRINCIPALS", raising=False)
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    _, report = rw._pass(c, 60)
    assert [r["outcome"] for r in report] == ["emitted"], report
    s = lift_door.state(vm)
    assert s["door"] == "closed" and s["read_at"], s


def test_a_card_that_cannot_be_noted_leaves_the_reading_beside_its_job(monkeypatch):
    _isolated()
    monkeypatch.setattr(escalations, "note_door_read", lambda *a: (_ for _ in ()).throw(OSError("full")))
    recovery_watch._note_door(VM, "job-9", T_READ, {VM.lower()}, {"verdict": "closed"})
    assert lift_door.state(VM)["door"] == "closed"


class _HK:
    """The housekeeping's door checks on a stand-in watch: what it ran."""

    def __init__(self, busy=False, every=60.0):
        from glorfindel.watch.housekeeping import Housekeeping
        self.ran = []
        self.dry_run, self._recovery_every_s, self._last_recovery = False, every, 123.0
        self._recovery_thread = type("T", (), {"busy": lambda _self: busy})()
        self._recoveries = lambda: self.ran.append(self._last_recovery)
        self.check = lambda: Housekeeping._door_checks(self)


def test_a_verify_request_runs_the_recoveries_pass_at_once_and_once():
    _isolated()
    esc_id = _door_card()
    hk = _HK()
    hk.check()
    assert hk.ran == []                                   # nothing asked: the pass at its own cadence
    escalations.request_door_check(esc_id)
    hk.check()
    hk.check()
    assert hk.ran == [0.0]                                # forced (its clock set back), once per request


@pytest.mark.parametrize("kw", [{"busy": True}, {"every": 0}])
def test_a_verify_request_waits_for_a_busy_pass_and_never_runs_a_pass_turned_off(kw):
    _isolated()
    escalations.request_door_check(_door_card())
    hk = _HK(**kw)
    hk.check()
    assert hk.ran == []


# ── A lift by --yes: never on a door open or unreadable unless its state is said ────────────────

def test_door_refused_and_said_by_the_lift_read_at_the_gesture():
    from glorfindel.human_lift import door_refused, door_said
    lift = {"door": "open", "door_why": ["x keeps Owner"]}
    why = door_refused(lift, None, VM)
    assert "the door reads open now (x keeps Owner)" in why and "--door open" in why and "Nothing lifted" in why
    assert door_refused(lift, "unreadable", VM) and door_refused(lift, "open", VM) == ""
    assert door_refused({"door": "closed"}, None, VM) == "" and door_refused({}, None, VM) == ""
    assert door_refused({"door": "ajar"}, "unreadable", VM) == ""               # any other verdict: unreadable
    assert door_said({"door": "unreadable"}, VM) == " — the door reads unreadable, read above"
    assert door_said({"door": "closed"}, VM) == "" and door_said({}, VM) == ""
    # LEV5b r1: read again at the gesture, not the server's door (not_read): the way out, never the caller's words
    # (the console sends no door on not_read, and would loop); the server reading that very door: the caller's words
    assert "read now with glorfindel's CLI (--door open)" in door_refused(lift, None, VM, how="via the queue")
    _isolated()
    _read("open")
    assert "via the queue" in door_refused(lift, None, VM, how="via the queue")


def test_a_lift_whose_gesture_read_no_door_is_held_to_the_servers(monkeypatch):
    """LEV5 r1 (blocking 2): WAIT, a hold of cases 1 to 3, a restore unread — no door read at the gesture: the
    server's (the watch's last reading, a pending card) counts, never « nothing to confirm »."""
    from glorfindel.human_lift import door_of, door_refused, door_said
    _isolated()
    assert door_of({}, VM) == ("not_read", [], False) and door_refused({}, None, VM) == ""
    _read("open")
    why = door_refused({"said": ["case 3"]}, None, VM)
    assert "the door reads open as the watch last read it" in why and "x acted and keeps Owner" in why
    assert door_refused({}, "open", VM) == "" and door_refused({}, "unreadable", VM)
    assert door_said({}, VM) == " — the door reads open as the watch last read it, read above"
    assert door_of({"door": "closed"}, VM)[0] == "closed"                      # the gesture's reading first


def test_judged_carries_the_door_read_at_the_gesture(monkeypatch):
    from glorfindel import human_lift, lift_facts
    from glorfindel.response.lift import Verdict
    v = Verdict("hold", 5, "the door is open", "lift_door_open", (), ())
    monkeypatch.setattr(lift_facts, "judge", lambda *a, **k: (v, {"door": {"verdict": "open", "why": ["a", "b"]}}))
    out = human_lift._judged(None, {}, {"name": "j", "start": "2026-12-01T10:00:00+00:00"}, 0.0,
                             {"point": 0.0}, [], now=10 ** 10)
    assert out["door"] == "open" and out["door_why"] == ["a", "b"]


class _Conn:
    def __init__(self, **k):
        self.released = []

    def release_isolation(self, rid):
        self.released.append(rid)
        return {"status": "released"}


def _cli_lift(monkeypatch, door: str):
    from glorfindel import cli, gestures, human_lift
    ran = []
    monkeypatch.setattr("glorfindel.actions.AzureConnector", _Conn)
    monkeypatch.setattr(gestures, "release_needed", lambda c, rid, **_: True)
    monkeypatch.setattr(human_lift, "plan", lambda c, rid: {"probation": True, "warn": False, "said": ["read"],
                                                            "door": door, "door_why": ["x keeps Owner"]})
    monkeypatch.setattr(human_lift, "engage", lambda rid, lift, by, fn, **k: ran.append(rid) or {"status": "x"})
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    return cli, ran


@pytest.mark.parametrize("door", ["open", "unreadable"])
def test_release_yes_on_a_door_open_or_unreadable_lifts_nothing_without_its_state(monkeypatch, door):
    cli, ran = _cli_lift(monkeypatch, door)
    r = CliRunner().invoke(cli.cli, ["release", VM, "--yes"])
    assert r.exit_code != 0 and ran == [] and f"the door reads {door} now" in " ".join(r.output.split())
    r = CliRunner().invoke(cli.cli, ["release", VM, "--yes", "--door", "closed"])
    assert r.exit_code != 0 and ran == []
    CliRunner().invoke(cli.cli, ["release", VM, "--yes", "--door", door])
    assert ran == [VM]


def test_release_without_yes_asks_and_says_the_door(monkeypatch):
    cli, ran = _cli_lift(monkeypatch, "open")
    r = CliRunner().invoke(cli.cli, ["release", VM], input="n\n")
    assert "the door reads open, read above" in " ".join(r.output.split()) and ran == []


def test_release_yes_on_a_door_closed_lifts_as_before(monkeypatch):
    cli, ran = _cli_lift(monkeypatch, "closed")
    CliRunner().invoke(cli.cli, ["release", VM, "--yes"])
    assert ran == [VM]


@pytest.mark.parametrize("verb", ["reset", "revert"])     # LEV5 r1 (minor 4): the hidden alias takes --door
def test_reset_yes_on_a_door_open_lifts_nothing_without_its_state(monkeypatch, verb):
    from glorfindel import cli, gestures, human_lift
    applied = []
    monkeypatch.setattr("glorfindel.actions.AzureConnector", _Conn)
    monkeypatch.setattr(gestures, "reset_targets", lambda rid: ([{"resource_id": rid}], []), raising=False)
    monkeypatch.setattr(human_lift, "plan", lambda c, rid: {"probation": True, "said": [], "door": "open",
                                                            "door_why": []})
    monkeypatch.setattr(gestures, "reset_apply", lambda *a, **k: applied.append(a[1]) or [])
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    _isolated()
    r = CliRunner().invoke(cli.cli, [verb, VM, "--yes"])
    assert r.exit_code != 0 and applied == [] and "--door open" in " ".join(r.output.split())
    r = CliRunner().invoke(cli.cli, [verb, VM, "--yes", "--door", "open"])
    assert applied == [VM], r.output


def test_release_yes_held_by_a_rule_reads_the_servers_door(monkeypatch):
    """LEV5 r1 (blocking 2, case 3): « Keep in quarantine » held, a plan that read no door (stubbed here; since
    LEV5c the real plan reads it past the hold: tests/unit/test_lift_door_held.py) — the server's door (open)
    counts: --yes lifts nothing, ``--door open`` lifts."""
    from glorfindel import cli, gestures, human_lift
    ran = []
    _isolated()
    _read("open")
    monkeypatch.setattr("glorfindel.actions.AzureConnector", _Conn)
    monkeypatch.setattr(gestures, "release_needed", lambda c, rid, **_: True)
    monkeypatch.setattr(human_lift, "plan", lambda c, rid: {"probation": True, "warn": True,
                                                            "said": ["the rule would hold this lift (case 3)"]})
    monkeypatch.setattr(human_lift, "engage", lambda rid, lift, by, fn, **k: ran.append(rid) or {"status": "x"})
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    r = CliRunner().invoke(cli.cli, ["release", VM, "--yes"])
    out = " ".join(r.output.split())
    assert r.exit_code != 0 and ran == [] and "the door reads open as the watch last read it" in out
    CliRunner().invoke(cli.cli, ["release", VM, "--yes", "--door", "open"])
    assert ran == [VM]


class _Sweep(_Conn):
    def sweep_vm_rules(self, rid, dry_run=False):
        return {"failed": [], "deleted": ["glorfindel-isolate-in"], "kept_perimeter": [],
                "lifts": ["glorfindel-isolate-in"]}


def test_reset_from_azure_yes_on_a_door_open_lifts_nothing_without_its_state(monkeypatch):
    """LEV5 r1: ``reset --from-azure`` lifts a quarantine too — the same gate (by no path), ``--door`` its
    confirmation."""
    from glorfindel import cli, human_lift
    ran = []
    monkeypatch.setattr("glorfindel.actions.AzureConnector", _Sweep)
    monkeypatch.setattr(human_lift, "plan", lambda c, rid: {"probation": False, "said": [], "door": "unreadable",
                                                            "door_why": ["a tenant unread"]})
    monkeypatch.setattr(human_lift, "engage", lambda rid, lift, by, fn, *a, **k: ran.append(rid) or {
        "deleted": ["glorfindel-isolate-in"], "failed": [], "kept_perimeter": []})
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    r = CliRunner().invoke(cli.cli, ["reset", VM, "--from-azure", "--yes"])
    assert r.exit_code != 0 and ran == [] and "the door reads unreadable now" in " ".join(r.output.split())
    CliRunner().invoke(cli.cli, ["reset", VM, "--from-azure", "--yes", "--door", "unreadable"])
    assert ran == [VM]


def test_list_never_offers_a_lift_in_one_click_on_a_door_open(monkeypatch):
    """LEV5 r1: ``glorfindel list`` offers ``release --yes`` only where the lift would pass — a door that reads
    open or unreadable: said, ``glorfindel door`` then the command without --yes."""
    from glorfindel import cli
    from glorfindel.lift_door import command
    _isolated()
    assert command(VM, "release", "rg-l/vm-l") == "glorfindel release rg-l/vm-l --yes"
    _read("unreadable")
    said = command(VM, "release", "rg-l/vm-l")
    assert "--yes" not in said.replace("without --yes", "") and "glorfindel door rg-l/vm-l" in said
    assert command(VM, "reset", "rg-l/vm-l", lifts=False) == "glorfindel reset rg-l/vm-l --yes"   # blocks only
    r = CliRunner().invoke(cli.cli, ["list"])
    out = " ".join(r.output.split())
    assert "release rg-l/vm-l --yes" not in out and "reset rg-l/vm-l --yes" not in out, out
    assert "the door reads unreadable (never one click)" in out


# ── The approval in one click (the console's, the queue's, the breaker's) ───────────────────────

def _release_card() -> dict:
    return {"id": "c-1", "action": "release_isolation", "escalation_type": "mode_hold", "resource_id": VM,
            "status": "pending", "timestamp": datetime.now(timezone.utc).isoformat()}


def test_an_approved_release_on_a_door_open_is_refused_by_its_guard():
    from glorfindel import approval
    _isolated()
    card = _release_card()
    assert approval.approval_refusal(card, "vm-l") is None
    _read("open")
    why = approval.approval_refusal(card, "vm-l")
    assert why and why.startswith("Nothing lifted: the door reads open")
    assert approval._door_not_closed({**card, "action": "isolate_vm"}) is None     # only a lift


# ── The probation: its line, its tile's state, its card ─────────────────────────────────────────

def _probation(hours: float = 24.0, status: str = "active") -> dict:
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    probation.start(VM, verdict={"kind": "probation"}, incident={"job_end": t0.isoformat()}, disks=["/d/os-1"],
                    now=t0)
    probation._write(VM, {**probation.load(VM), "status": status,
                          "ends_at": (t0 + timedelta(hours=hours)).isoformat()})
    return probation.load(VM)


def test_the_probation_line_says_until_when_and_what_ends_it():
    _probation()
    line = probation_view.line(VM)
    assert line.startswith("PROBATION · until 10:00 UTC (2026-12-02)")
    assert "reisolates it at once" in line and "glorfindel probation end rg-l/vm-l" in line
    assert probation_view.line(VM.replace("vm-l", "vm-none")) == ""


@pytest.mark.parametrize("status, words", [
    ("suspended", "never ends by its clock"), ("pending", "lift not confirmed"), ("ending", "next pass"),
    ("abandoned", "nothing left"), ("unreadable", "held as in probation")])
def test_what_suspends_or_ends_it_follows_its_status(status, words):
    assert words in probation_view.what_next({"status": status, "resource_id": VM}, VM)
    assert probation_view.what_next(None) == ""


def test_the_tiles_state_of_a_probation():
    _probation()
    v = probation_view.view(VM)
    assert v["type"] == "probation" and v["status"] == "active" and v["said"].startswith("PROBATION · until")
    assert v["until"].startswith("2026-12-02T10:00") and v["reisolations"] == 0 and v["next"]
    assert probation_view.ids() == [VM]
    assert probation_view.view(VM.replace("vm-l", "vm-none")) is None


def test_a_probation_begun_files_its_card_closed_at_once():
    state = _probation()
    probation_view.started(VM, state, "cli")
    [card] = [e for e in escalations.all_escalations() if e["escalation_type"] == "probation_started"]
    assert card["status"] == "resolved" and "lifted by cli" in card["reason"] and "/d/os-1" in card["reason"]
    assert any("probation extend rg-l/vm-l" in s for s in card["suggested_steps"])
    probation_view.started(VM, {**state, "status": "pending"}, "cli")          # only an active one
    probation_view.started(VM, None, "cli")
    assert len([e for e in escalations.all_escalations() if e["escalation_type"] == "probation_started"]) == 1


def test_a_card_that_cannot_be_filed_never_stops_the_lift(monkeypatch):
    state = _probation()
    monkeypatch.setattr(escalations, "record", lambda **k: (_ for _ in ()).throw(OSError("full")))
    probation_view.started(VM, state, "watch")                                 # never raises


def test_the_watchs_release_confirms_the_probation_and_files_its_card(monkeypatch):
    from glorfindel import release_precondition
    _probation(status="pending")
    monkeypatch.setattr(probation, "confirm", lambda rid, now=None: {**probation.load(rid), "status": "active"})
    incidents = type("I", (), {"forget_facts": lambda self, rid: None})()
    release_precondition.after_release({"signal_id": "s", "event": "recovery_complete"}, "release_isolation",
                                       {"status": "released"}, VM, incidents, lambda *a: None,
                                       verdict={"kind": "probation"})
    [card] = [e for e in escalations.all_escalations() if e["escalation_type"] == "probation_started"]
    assert "by the watch" in card["reason"]


def test_list_shows_a_vm_in_probation_once_lifted(monkeypatch):
    from glorfindel import cli
    _probation()
    r = CliRunner().invoke(cli.cli, ["list"])
    out = " ".join(r.output.split())
    assert r.exit_code == 0, r.output
    assert "vm-l" in out and "PROBATION · until 10:00 UTC (2026-12-02)" in out


# ── The bot: the same cards, the same confirmation ──────────────────────────────────────────────

def _lift_card(etype: str = "lift_door_open") -> dict:
    return {"id": "abcdef12-0000", "resource_id": VM, "action": "review_door", "escalation_type": etype,
            "status": "pending", "reason": "held", "run_id": "", "timestamp": "2026-12-01T12:00:00+00:00"}


def test_the_bots_field_says_the_door_and_the_probation():
    from glorfindel import bot_lift
    _isolated()
    _read("open")
    _probation()
    name, value = bot_lift.field(_lift_card())
    assert name == "Lift" and "the door reads open" in value and "never lifted in one click" in value
    assert "PROBATION · until" in value
    assert bot_lift.field({**_lift_card(), "escalation_type": "mode_hold"}) is None
    _, started = bot_lift.field(_lift_card("probation_started"))
    assert "door" not in started and "PROBATION" in started


def test_the_bot_gives_no_revert_button_on_a_door_open(monkeypatch):
    pytest.importorskip("discord")
    from glorfindel import bot
    monkeypatch.setenv("EREGION_ACTION_QUEUE", "1")     # FS1e: the queue off, no Revert on any door
    _isolated()
    card = {**_lift_card("verification_failed"), "action": "isolate_vm"}
    assert bot._make_action_button(card) is not None
    _read("unreadable")
    assert bot._make_action_button(card) is None


def test_the_bots_commands_of_a_lift_ask_at_the_gesture():
    pytest.importorskip("discord")
    from glorfindel import bot
    cmd = bot._cli_command(_lift_card())
    assert "glorfindel door rg-l/vm-l" in cmd and "glorfindel release rg-l/vm-l\n" in cmd
    assert "--yes" not in cmd.replace("never --yes", "")
    assert bot._cli_command(_lift_card("probation_started")).startswith("glorfindel list\n")


def test_the_bots_embed_carries_the_lift_field():
    pytest.importorskip("discord")
    from glorfindel import bot
    _isolated()
    _read("open")
    embed = bot._build_embed(_lift_card())
    [field] = [f for f in embed.fields if f.name == "Lift"]
    assert "the door reads open" in field.value
