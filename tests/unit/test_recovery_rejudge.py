"""ISO8c (#1767): what the cross review of ISO8b (#1766) left — the rejudges Q17 promises, kept until the record
reads; a mark « acted on » that does not read; the deallocation operation read whole; the holds a lift closes,
recognized by the head of their reason; the outside text of a reason stored without its control characters
(docs/design/levee-probation.md, docs/design/registre-isolation.md R-E03 and R-E10).

The oracle: the lift on the in-memory Azure, the isolation's state, the card's text, the rejudges kept
(``recovery_watch._REJUDGE_LATER``) — never a marker of the code.
"""
from __future__ import annotations

import json
import logging
import unicodedata

import pytest

from glorfindel import escalations, recovery_watch
from glorfindel.actions import _load_isolation_state

from .fake_azure import open_flows
from .test_recovery_lift_tie import _held, _process, _restored, _unreadable_record
from .test_recovery_watch import CONSOLE, H0, _env, _isolated, _pass, _points, _run, _t, _world  # noqa: F401

UNREADABLE = "the recoveries' record cannot be read"
REJUDGED = "the watch judges the restore job again at its next pass"


def _record() -> str:
    return recovery_watch.RECOVERIES_FILE.read_text()


def _rec_of(signal_id: str, **fields) -> None:
    """The record's entry that carries `signal_id`, given `fields` — as a hand would write them."""
    data = json.loads(_record())
    for rec in data.values():
        if isinstance(rec, dict) and rec.get("signal_id") == signal_id:
            rec.update(fields)
    recovery_watch.RECOVERIES_FILE.write_text(json.dumps(data))


# ── P2: a rejudge on a record that does not read is kept, never « nothing to rejudge » ─────────────────────

@pytest.mark.parametrize("spoilt", ["{", "[]", '"a text"'])
def test_a_rejudge_on_an_unreadable_record_is_kept_until_the_record_reads(tmp_path, monkeypatch, caplog, spoilt):
    """P2 (Q17): the record of the watch's emissions does not read when a lift held asks the watch to judge the
    job again — red on main, whose permissive read gave {} : nothing rejudged, True, the queue empty, the old
    emission left once the file read again. The request is kept (False, said in the log), tried again at the
    next pass, and the watch then judges the job anew: a new recovery_complete, which lifts."""
    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    design = open_flows(f.snapshot(), vm)
    sig = _restored(f, c, vm)
    sid = sig["signal_id"]
    kept = _record()
    recovery_watch.RECOVERIES_FILE.write_text(spoilt)
    with caplog.at_level(logging.WARNING):
        assert recovery_watch.rejudge(sid) is False
    assert sid in recovery_watch._REJUDGE_LATER, "the rejudge lost"
    assert any(sid in r.getMessage() and "judged again" in r.getMessage() for r in caplog.records), "not said"
    recovery_watch.RECOVERIES_FILE.write_text(kept)
    again, report = _pass(c, minutes=62)
    assert len(again) == 1 and again[0]["signal_id"] != sid, ("judged anew once the record reads", report)
    assert recovery_watch._REJUDGE_LATER == {}, "kept after a read and a write that succeeded"
    lifted = _process(tmp_path, c, again[0])
    assert lifted["escalate"] is False, lifted["escalation_reason"]
    assert _load_isolation_state(vm) is None and open_flows(f.snapshot(), vm) == design


def test_a_rejudge_on_an_unreadable_record_waits_for_it_pass_after_pass(tmp_path, monkeypatch):
    """P2: still unreadable at the next pass — kept again; nothing emitted, nothing lifted."""
    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    sig = _restored(f, c, vm)
    recovery_watch.RECOVERIES_FILE.write_text("{")
    assert recovery_watch.rejudge(sig["signal_id"]) is False
    recovery_watch._rejudge_later()
    assert sig["signal_id"] in recovery_watch._REJUDGE_LATER
    assert _load_isolation_state(vm)


def test_a_rejudge_with_no_record_has_nothing_to_judge_again(tmp_path, monkeypatch):
    """P2: no record at all — nothing to rejudge: True, nothing kept."""
    monkeypatch.chdir(tmp_path)
    recovery_watch.RECOVERIES_FILE.unlink(missing_ok=True)
    assert recovery_watch.rejudge("w-none_recovery_complete") is True
    assert recovery_watch._REJUDGE_LATER == {}


# ── P1: case 1 on a record that does not read takes Q17's path ─────────────────────────────────────────────

def _case_1(f, c, vm) -> dict:
    """The watch's recovery_complete held by its own rule (case 1): a Run Command of the identity that
    restores after the neutralization, not attested."""
    _isolated(f, c, vm)
    _points(f, vm)
    f.caller = CONSOLE
    try:
        assert c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web")) == {
            "run_command_neutralized": True}
        f.deallocate(vm)
    finally:
        f.caller = H0
    f.restore(vm, "p-clean", _t(20), _t(40))
    f.clock = lambda: _t(45)
    _run(f, c, vm, "uptime", CONSOLE)
    signals, _ = _pass(c)
    assert len(signals) == 1 and signals[0]["raw_signal"]["run_command_neutralized"] is not True, signals
    return signals[0]


def test_case_1_on_an_unreadable_record_is_said_and_judged_again(tmp_path, monkeypatch):
    """P1 (Q17): a vouched recovery_complete the watch holds (case 1), its record unreadable at the decision —
    red on main, whose card said the generic text, without the record nor a rejudge. The card says the record
    cannot be read and that the watch judges the job again; it does once the record reads."""
    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    sig = _case_1(f, c, vm)
    lock = _unreadable_record()
    writes = len(f.journal)
    final = _process(tmp_path, c, sig)
    _held(final, UNREADABLE)
    assert REJUDGED in final["escalation_reason"], final["escalation_reason"]
    assert "--wait" not in final["escalation_reason"], final["escalation_reason"]
    assert sig["signal_id"] in recovery_watch._REJUDGE_LATER, "no rejudge kept"
    assert _load_isolation_state(vm) and len(f.journal) == writes, "nothing lifted, nothing written"
    lock.rmdir()
    again, report = _pass(c, minutes=62)
    assert len(again) == 1 and again[0]["signal_id"] != sig["signal_id"], ("judged anew", report)

@pytest.mark.parametrize("neutralized, said", [
    (False, "the last Run Command could not be neutralized before the restore"),
    (None, "the neutralization of the last Run Command is not confirmed")])
def test_an_unneutralized_restore_on_an_unreadable_record_still_says_its_neutralization(tmp_path, monkeypatch,
                                                                                         neutralized, said):
    """r1 (4): a vouched recovery_complete whose neutralization failed (`glorfindel restore --wait`) or is not
    confirmed, its record unreadable at the decision — red on 1aa5910e, whose card said only that the record
    cannot be read. The card says Q17's reason first (the head ``close_held`` reads), the rejudge, and what the
    neutralization was: the restored disk may have replayed the command."""
    from glorfindel.signal_origin import vouch
    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    _isolated(f, c, vm)
    raw = {} if neutralized is None else {"run_command_neutralized": neutralized}
    sig = vouch({"signal_id": f"w-{neutralized}_recovery_complete", "event": "recovery_complete",
                 "resource_id": vm, "timestamp": _t(50).isoformat(), "raw_signal": raw})
    lock = _unreadable_record()
    writes = len(f.journal)
    final = _process(tmp_path, c, sig)
    _held(final, UNREADABLE)
    card = next(e for e in escalations.pending() if e.get("signal_id") == sig["signal_id"])
    reason = str(card.get("reason"))
    assert reason.startswith(f"Restore completed, {UNREADABLE} (") and REJUDGED in reason, reason
    assert said in reason and "the restored disk may have replayed it at boot" in reason, reason
    assert _load_isolation_state(vm) and len(f.journal) == writes
    lock.rmdir()



def test_case_1_on_a_readable_record_keeps_the_watch_s_reason(tmp_path, monkeypatch):
    """P1: the record reads — the watch's own reason (case 1), no rejudge."""
    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    final = _process(tmp_path, c, _case_1(f, c, vm))
    _held(final, "lift held by the rule (case 1): neutralization not proven")
    assert UNREADABLE not in final["escalation_reason"] and recovery_watch._REJUDGE_LATER == {}


# ── P4: the last read of ``consume`` is strict ─────────────────────────────────────────────────────────────

def test_a_record_spoilt_before_its_mark_holds_the_gesture_with_q17_s_reason(tmp_path, monkeypatch):
    """P4: the record turns unreadable between the decision's reads and the mark « acted on » — red on main,
    whose gesture said « no recovery noted for this recovery_complete ». The gesture says Q17's reason, its
    card the rejudge; the record readable again, the watch judges the job anew and its new signal lifts."""
    from glorfindel import agent
    from glorfindel.incidents import IncidentRegistry
    monkeypatch.chdir(tmp_path)
    reg = IncidentRegistry(path=tmp_path / "inc.jsonl")
    f, c, vm = _world()
    design = open_flows(f.snapshot(), vm)
    sig = _restored(f, c, vm)
    kept, real = _record(), recovery_watch.consume

    def spoilt(signal_id, now=None):
        recovery_watch.RECOVERIES_FILE.write_text("{")
        return real(signal_id, now)
    monkeypatch.setattr(recovery_watch, "consume", spoilt)
    writes = len(f.journal)
    out = agent.execute_action({"signal": sig, "action": "release_isolation", "incident": None}, connector=c,
                               incidents=reg)
    why = out["escalation_reason"]
    assert out["outcome"]["status"] == "release_held" and out["outcome"]["executed"] is False, out["outcome"]
    assert why.startswith(f"Lift held at the gesture: {UNREADABLE}") and REJUDGED in why, why
    assert "no recovery noted" not in why, why
    assert _load_isolation_state(vm) and len(f.journal) == writes
    agent.escalate_to_human(out)
    assert any(UNREADABLE in str(e.get("reason")) and REJUDGED in str(e.get("reason"))
               for e in escalations.pending()), "the card"
    monkeypatch.setattr(recovery_watch, "consume", real)
    recovery_watch.RECOVERIES_FILE.write_text(kept)
    again, report = _pass(c, minutes=62)
    assert len(again) == 1 and again[0]["signal_id"] != sig["signal_id"], ("judged anew", report)
    assert _process(tmp_path, c, again[0])["escalate"] is False
    assert _load_isolation_state(vm) is None and open_flows(f.snapshot(), vm) == design


# ── r1 (1): the mark's lock that can't be taken at the gesture is a record that can't be read (Q17) ───────

@pytest.mark.parametrize("spoil", ["lock_a_directory", "lock_busy"])
def test_a_lock_that_cannot_be_taken_at_the_mark_is_rejudged_and_its_card_closed(tmp_path, monkeypatch, spoil):
    """r1 (1, Q17, R-E03): at the gesture, the record's lock that can't be taken when the signal is marked acted
    on — its `.lock` that can't be opened, or busy past its wait — red on 1aa5910e, whose gesture said « cannot be
    marked acted on »: no « REJUDGED » on the card, a head ``close_held`` never reads. The gesture says Q17's
    reason, its card the rejudge; nothing lifted, nothing marked; the record readable again, the watch judges the
    job anew, its new signal lifts — and that lift closes the card."""
    from glorfindel import agent
    from glorfindel.incidents import IncidentRegistry
    monkeypatch.chdir(tmp_path)
    reg = IncidentRegistry(path=tmp_path / "inc.jsonl")
    f, c, vm = _world()
    design = open_flows(f.snapshot(), vm)
    sig = _restored(f, c, vm)
    real_consume, real_locked = recovery_watch.consume, recovery_watch._locked

    def busy():
        raise TimeoutError("the recoveries' lock busy past its wait")

    def spoilt(signal_id, now=None):
        if spoil == "lock_a_directory":
            _unreadable_record()
            return real_consume(signal_id, now)
        monkeypatch.setattr(recovery_watch, "_locked", busy)
        try:
            return real_consume(signal_id, now)
        finally:
            monkeypatch.setattr(recovery_watch, "_locked", real_locked)
    monkeypatch.setattr(recovery_watch, "consume", spoilt)
    writes = len(f.journal)
    out = agent.execute_action({"signal": sig, "action": "release_isolation", "incident": None}, connector=c,
                               incidents=reg)
    why = out["escalation_reason"]
    assert out["outcome"]["status"] == "release_held" and out["outcome"]["executed"] is False, out["outcome"]
    assert why.startswith(f"Lift held at the gesture: {UNREADABLE} (") and REJUDGED in why, why
    assert "cannot be marked" not in why, why
    assert _load_isolation_state(vm) and len(f.journal) == writes, "nothing lifted, nothing written"
    agent.escalate_to_human(out)
    held = [e["id"] for e in escalations.pending() if e.get("signal_id") == sig["signal_id"]]
    assert held, "the card of the hold"
    monkeypatch.setattr(recovery_watch, "consume", real_consume)
    lock = recovery_watch.RECOVERIES_FILE.with_name(recovery_watch.RECOVERIES_FILE.name + ".lock")
    if lock.is_dir():
        lock.rmdir()
    assert recovery_watch.consumed(sig["signal_id"]) == "", "marked although its lock was never taken"
    again, report = _pass(c, minutes=62)
    assert len(again) == 1 and again[0]["signal_id"] != sig["signal_id"], ("judged anew", report)
    assert _process(tmp_path, c, again[0])["escalate"] is False
    assert _load_isolation_state(vm) is None and open_flows(f.snapshot(), vm) == design
    for card in held:
        closed = escalations.card_of(card)
        assert closed.get("status") != "pending" and f"Lifted by {again[0]['signal_id']}" in str(closed), closed


def test_a_mark_that_cannot_be_written_says_so(tmp_path, monkeypatch):
    """r1 (1): only the write that fails — the lock taken, the record read — says the mark cannot be written;
    nothing marked."""
    from glorfindel.response import state
    monkeypatch.chdir(tmp_path)
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-w"
    recovery_watch._note(vm.lower(), "job-1", 0.0, {vm.lower()}, signal_id="w-1_recovery_complete")
    real = state._atomic_write_text

    def full(*_a, **_k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(state, "_atomic_write_text", full)
    why = recovery_watch.consume("w-1_recovery_complete")
    assert why.startswith("the recovery_complete cannot be marked acted on (") and UNREADABLE not in why, why
    monkeypatch.setattr(state, "_atomic_write_text", real)
    assert recovery_watch.consumed("w-1_recovery_complete") == ""


# ── B1: a mark « acted on » that does not read holds the lift ──────────────────────────────────────────────

@pytest.mark.parametrize("mark", ["2026-12-06T10:00:00+00:00", ["w-x"], None, {"w-other_recovery_complete": 5}])
def test_a_malformed_acted_on_mark_holds_the_lift(tmp_path, monkeypatch, mark):
    """B1 (Q17): a `consumed` field present that is not an object of texts — red on main, which read it as
    « never acted on » and lifted. Held at the decision and at the gesture, Q17's reason, the rejudge kept;
    nothing written on Azure."""
    from glorfindel import agent
    from glorfindel.incidents import IncidentRegistry
    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    sig = _restored(f, c, vm)
    _rec_of(sig["signal_id"], consumed=mark)
    writes = len(f.journal)
    final = _process(tmp_path, c, sig)
    _held(final, UNREADABLE)
    assert REJUDGED in final["escalation_reason"], final["escalation_reason"]
    assert sig["signal_id"] in recovery_watch._REJUDGE_LATER, "the rejudge not kept: the job emitted again, held again"
    out = agent.execute_action({"signal": sig, "action": "release_isolation", "incident": None}, connector=c,
                               incidents=IncidentRegistry(path=tmp_path / "inc.jsonl"))
    assert out["outcome"]["status"] == "release_held", out["outcome"]
    assert out["escalation_reason"].startswith(f"Lift held at the gesture: {UNREADABLE}"), out["escalation_reason"]
    assert _load_isolation_state(vm) and len(f.journal) == writes, "nothing lifted, nothing written"
    again, _ = _pass(c, minutes=62)
    assert again == [], "the job emitted anew while its record does not read: a model's call each pass"


def test_a_malformed_mark_is_never_overwritten_by_the_gesture(tmp_path, monkeypatch):
    """B1, at the mark's pose: ``consume`` on a record whose `consumed` does not read writes nothing and says
    Q17's reason (red on main: it replaced the field and said nothing); ``consumed`` raises. An absent field —
    the form before ISO8 — stays admitted: marked, read back."""
    monkeypatch.chdir(tmp_path)
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-b"
    recovery_watch._note(vm.lower(), "job-1", 0.0, {vm.lower()}, signal_id="w-1_recovery_complete",
                         consumed="2026-12-06T10:00:00+00:00")
    before = _record()
    assert UNREADABLE in recovery_watch.consume("w-1_recovery_complete")
    assert _record() == before, "the malformed mark overwritten"
    with pytest.raises(ValueError):
        recovery_watch.consumed("w-1_recovery_complete")
    data = json.loads(_record())
    data[next(iter(data))].pop("consumed")
    recovery_watch.RECOVERIES_FILE.write_text(json.dumps(data))
    assert recovery_watch.consumed("w-1_recovery_complete") == ""
    assert recovery_watch.consume("w-1_recovery_complete") == ""
    assert recovery_watch.consumed("w-1_recovery_complete")


# ── B2: the deallocation operation read whole, through the adapter ────────────────────────────────────────

def _arm(minutes, status, op, caller="oid-1", oid="oid-1", when=None, user=False) -> dict:
    """A deallocation event as ARM's activity log gives it (the bench of 09/11: `caller` and `claims.oid`);
    `user`: a user's delegated token (its scope)."""
    from glorfindel.providers.azure.recovery import _OID_CLAIM, DEALLOCATE_OP
    claims = {**({_OID_CLAIM: oid} if oid else {}), **({"scp": "user_impersonation"} if user else {})}
    return {"operationName": {"value": DEALLOCATE_OP}, "resourceId": _VM, "status": {"value": status},
            "operationId": op, "eventTimestamp": when if when is not None else _t(minutes).isoformat(),
            "caller": caller, "claims": claims}


_VM = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-d"


def _tied(*events, runs=None):
    from glorfindel.providers.azure.recovery import _deallocations
    return recovery_watch.neutralized_by_the_control_plane({
        "run_commands": runs or [{"at": _t(5).isoformat(), "callers": ["oid-1"]}],
        "deallocations": _deallocations(list(events), _VM)}, _t(20).timestamp(), frozenset({"oid-1"}))


def test_a_deallocation_event_without_a_date_ties_nothing():
    """B2 (P5): an event of the operation whose date does not read — kept by the adapter, its `at` empty —
    makes the operation tie nothing (red on main, whose adapter dropped it: the identity's Succeeded tied)."""
    from glorfindel.providers.azure.recovery import _deallocations
    kept = _deallocations([_arm(0, "Failed", "op-1", when="not a date")], _VM)
    assert kept and kept[0]["at"] == "" and kept[0]["status"] == "Failed", kept
    for status in ("Failed", "Accepted"):
        got, why = _tied(_arm(5.05, "Started", "op-1"), _arm(0, status, "op-1", when=""),
                         _arm(5.6, "Succeeded", "op-1"))
        assert got is False and "not followed by the same principal's deallocation" in why, (status, why)
    # another operation of the identity, whole and dated, still ties
    assert _tied(_arm(5.05, "Started", "op-1"), _arm(0, "Accepted", "op-1", when=""),
                 _arm(5.3, "Started", "op-2"), _arm(5.9, "Succeeded", "op-2")) == (True, "")


def test_a_deallocation_naming_another_requester_ties_nothing():
    """B2 (P6): an event of the operation whose SEC-H ids are none (a user's UPN, no `oid` among its claims)
    but which names a requester — another caller: the operation ties nothing (red on main, whose filter of
    identities erased it). The identity's own events never count as another's for their `caller`: its UPN
    beside its oid, or a `caller` that is its oid without claims — the lift goes."""
    got, why = _tied(_arm(5.05, "Started", "op-1"), _arm(5.1, "Accepted", "op-1", caller="Someone@Example.Invalid",
                                                         oid="", user=True), _arm(5.6, "Succeeded", "op-1"))
    assert got is False and "another caller than the identity that restores (someone@example.invalid)" in why, why
    # the identity's own events: a user's UPN beside its oid, a `caller` that is its oid without an oid claim
    assert _tied(_arm(5.05, "Started", "op-1", caller="Restorer@Example.Invalid", user=True),
                 _arm(5.6, "Succeeded", "op-1", caller="Restorer@Example.Invalid", user=True)) == (True, "")
    assert _tied(_arm(5.05, "Started", "op-1", oid="", user=True), _arm(5.6, "Succeeded", "op-1")) == (True, "")
    assert _tied(_arm(5.05, "Started", "op-1", caller="", oid="", user=True),
                 _arm(5.6, "Succeeded", "op-1")) == (True, "")
    # the proof stays SEC-H's: a `caller` that is the identity's oid, in a user's token without its oid claim,
    # proves nothing — the operation has no event of the identity
    got, _ = _tied(_arm(5.05, "Started", "op-1", oid="", user=True), _arm(5.6, "Succeeded", "op-1", oid="", user=True))
    assert got is False


# ── P10: the holds a lift closes, by the head of their reason ─────────────────────────────────────────────

def test_the_lift_never_closes_a_hold_whose_outside_text_carries_a_mark():
    """P10 (Q18): a hold the lift does not answer — a detection after the restore — whose rule's label carries
    a mark (« was already acted on », the record's, case 1's) stays open (red on main, which read the mark
    anywhere in the reason). The heads the code writes itself, at the decision and at the gesture, close."""
    from glorfindel.release_precondition import close_held
    from glorfindel.signal_origin import vouch
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-p"
    verdict = {"incident": {"isolated_at": "2026-01-01T00:00:00+00:00"}}
    lift = vouch({"signal_id": "w-lift_recovery_complete", "event": "recovery_complete", "resource_id": vm})
    vouch({"signal_id": "w-old_recovery_complete"})
    detection = "a detection on the VM after the restore since the verdict ({}, 2026-…): only a human lifts it"
    cases = [(f"Restore completed, lift held: {detection.format(label)}", False)
             for label in ("was already acted on", UNREADABLE, "lift held by the rule (case 1)")]
    cases += [(f"Lift held at the gesture: {detection.format('was already acted on')}", False),
              ("Restore completed, lift held: the guards of the lift cannot be read again (was already acted on)",
               False),
              ("Lift held at the gesture: this recovery_complete was already acted on (2026-…): a replay lifts "
               f"nothing; {REJUDGED} (a new recovery_complete, its own lift)", True),
              (f"Lift held at the gesture: {UNREADABLE} (busy): lift held; {REJUDGED}", True)]
    for reason, closes in cases:
        escalations.record(signal_id="w-old_recovery_complete", resource_id=vm, action="release_isolation",
                           escalation_type="release_hold", reason=reason)
        card = next(e["id"] for e in escalations.pending() if e.get("resource_id") == vm)
        assert (close_held(lift, vm, verdict) == [card]) is closes, reason
        if not closes:
            assert escalations.card_of(card).get("status") == "pending", reason
            escalations.resolve(card, "next case")

@pytest.mark.parametrize("label", [UNREADABLE + " (x): lift held", "this recovery_complete was already acted on ("])
def test_a_hold_whose_rule_label_carries_a_mark_is_not_judged_again_for_it(tmp_path, monkeypatch, label):
    """r1 (2): a detection on the VM after the restore — a hold only a human lifts — whose rule's label carries
    a mark (the record's, a replay's) — red on 1aa5910e, which found the mark inside the reason. At the decision
    it never takes Q17's path (no rejudge, no « REJUDGED »: the card stays a detection's); at the gesture its
    reason gets no « REJUDGED » either."""
    from glorfindel import lift_signals
    from glorfindel.release_precondition import LiftHeld, before_release
    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    sig = _restored(f, c, vm)
    lift_signals.note({"event": "detection", "resource_id": vm, "signal_id": "rule-x",
                       "context": {"rule_name": label}})
    final = _process(tmp_path, c, sig)
    _held(final, "a detection on the VM after the restore")
    assert final["escalation_reason"].startswith("Restore completed, lift held: a detection"), final
    assert REJUDGED not in final["escalation_reason"] and recovery_watch._REJUDGE_LATER == {}, final
    with pytest.raises(LiftHeld) as held:
        before_release(sig, vm, connector=c)
    assert str(held.value).startswith("Lift held at the gesture: a detection") and REJUDGED not in str(held.value)
    assert _load_isolation_state(vm)



# ── P9: the outside text of a reason, stored without its control characters ───────────────────────────────

def _controls(text: str) -> list[str]:
    return [ch for ch in text if unicodedata.category(ch) == "Cc"]


def test_the_outside_text_of_a_deallocation_reason_carries_no_control_character():
    """P9: another caller and an operation id carrying ESC — read through the adapter, said in the reason the
    verdict stores: no control character left (red on main)."""
    got, why = _tied(_arm(5.05, "Started", "op-\x1b[2J1"), _arm(5.1, "Accepted", "op-\x1b[2J1", caller="x",
                                                               oid="evil\x1b[31m"),
                     _arm(5.6, "Succeeded", "op-\x1b[2J1"))
    assert got is False and "another caller" in why and not _controls(why), repr(why)
    got, why = _tied(_arm(5.05, "Started", "op-1"), _arm(5.6, "Succeeded", "op-1"),
                     runs=[{"at": _t(5).isoformat(), "callers": ["evil\x1b[31m"]}])
    assert got is False and not _controls(why), repr(why)


def test_the_card_of_a_hold_carries_no_control_character_of_the_outside(tmp_path, monkeypatch):
    """P9, to the card: a Run Command after the neutralization by a caller whose id carries ESC — the watch's
    case 1, the card relu: no control character (red on main)."""
    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    f.caller = CONSOLE
    try:
        c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web"))
        f.deallocate(vm)
    finally:
        f.caller = H0
    f.restore(vm, "p-clean", _t(20), _t(40))
    f.clock = lambda: _t(45)
    _run(f, c, vm, "uptime", "evil\x1b[31m")
    signals, _ = _pass(c)
    final = _process(tmp_path, c, signals[0])
    assert final["escalate"] is True and "evil" in final["escalation_reason"], final["escalation_reason"]
    cards = [e for e in escalations.pending() if e.get("signal_id") == signals[0]["signal_id"]]
    assert cards and not _controls(str(cards[0].get("reason"))), repr(cards[0].get("reason"))
