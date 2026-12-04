"""ISO3, second round (#1532, PR #1569): one bound on the start of an incident, the same for every reader.

The proposed moment, its warning, the points marked « during the incident », an exercise's moment and
REC1's guard read one start (`restore_plan.incident_bound`): the earliest of the start the VM's state
records, its isolation, every pending card of the VM and the card opened. A start that can't be told —
a value present but unreadable, a card undatable at the isolation, a state set aside — is the unknown
marker: no moment proposed, the guard refuses, no exercise window chosen for a lift. Only the absence
of the field is a state written before ISO3. On the in-memory Azure (fake_azure.FakeAzure), the real
code of the isolation, the restore's moment and REC1's watch.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from glorfindel import actions, escalations, lift_facts, restore_plan
from glorfindel.actions import _load_isolation_state
from glorfindel.response import incident

from . import test_recovery_watch as rw
from .fake_azure import key
from .test_incident_start import MIN, _card, _env, _first_isolated_ago, _iso  # noqa: F401

RUN = "20261029T100000Z"


def _vault(f):
    return SimpleNamespace(list_recovery_points=lambda rid, **k: [
        {"name": p["name"], "time": p["time"].isoformat(), "vault_tier": True} for p in f.points[key(rid)]])


def _pending(cid: str) -> dict:
    return next(e for e in escalations.pending() if e["id"] == cid)


def _state_file():
    return next(actions._ISOLATION_STATE_DIR.glob("*.json"))


def _ranked_first(f, vm, plan) -> str | None:
    """The point the restore takes for that plan: the first one `points_before` lists."""
    points = restore_plan.points_before(vm, plan["before"], connector=_vault(f))
    return points[0]["name"] if points else None


def _marks(f, vm) -> dict:
    return {p["name"]: p["during_incident"]
            for p in restore_plan.points_before(vm, _iso(rw._NOW), connector=_vault(f))}


def _attack_started(runs, vm: str, at: float) -> None:
    line = {"signal_id": f"{RUN}_attack_started", "timestamp": _iso(at), "provider": "azure",
            "resource_id": vm, "resource_type": "vm", "ttp": "T1486", "severity": "high",
            "event": "attack_started", "raw_signal": {"attack_time": at},
            "context": {"run_id": RUN, "scenario": "s"}}
    with (runs / f"{RUN}_signals.jsonl").open("a") as out:
        out.write(json.dumps(line) + "\n")


def _drill(vm: str) -> dict:
    return _pending(escalations.record(f"{RUN}_x", vm, "restore_from_backup", "destructive_action", "r",
                                       ttp="T1486", source="exercise", exercise_run=RUN))


def _card_dated(vm: str, text, signal: str = "det-1") -> str:
    """A pending card whose first detection is `text`, as it stands in the store."""
    cid = escalations.record(signal_id=signal, resource_id=vm, action="isolate_vm",
                             escalation_type="mode_hold", reason="ransomware")
    lines = []
    for line in escalations._STORE.read_text().splitlines():
        e = json.loads(line)
        if e.get("id") == cid:
            e["first_seen"] = e["timestamp"] = text
        lines.append(json.dumps(e))
    escalations._STORE.write_text("\n".join(lines) + "\n")
    return cid


def _restored_from_the_workstation_is_refused(f, c, vm, point: str) -> None:
    """REC1's guard: the restore of `point` lifts nothing, a card says the point is not earlier."""
    rw._from_the_workstation(f, c, vm, point=point, start=20, end=40)
    signals, _ = rw._pass(c, 80)
    assert signals == [] and "is not earlier than" in rw._mine()[0]["reason"]
    assert _load_isolation_state(vm) is not None


# ── A: one bound for every reader ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("reisolated", [False, True])
def test_an_exercise_never_dates_a_restore_after_the_incident_began(tmp_path, monkeypatch, reisolated):
    """Review 1 (blocking): a real card 30 min ago, resolved; an exercise on the same VM began 10 min
    ago. Its attack_started comes after the incident began: never the moment, never the point first."""
    monkeypatch.setattr("glorfindel.signal_origin.SIGNALS_DIR", tmp_path)
    f, c, vm = rw._world()
    real = _card(vm, 30)
    rw._isolated(f, c, vm)
    escalations.resolve(real)
    if reisolated:
        rw._isolated(f, c, vm)
    _attack_started(tmp_path, vm, rw._NOW - 10 * MIN)
    f.add_point(vm, "p-between", rw._t(-20))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    plan = restore_plan.proposed_moment(vm, _drill(vm))
    assert plan["source"] == "card" and incident.epoch(plan["before"]) <= rw._NOW - 30 * MIN + 1e-3, plan
    assert _ranked_first(f, vm, plan) == "p-old"
    assert restore_plan.exercise_moment(vm, tmp_path, RUN, not_after=rw._NOW) == ("", "")
    # The run's line from before the incident began: still the moment of the exercise.
    _attack_started(tmp_path, vm, rw._NOW - 40 * MIN)
    plan = restore_plan.proposed_moment(vm, _drill(vm))
    assert plan["source"] == "exercise" and plan["before"] == _iso(rw._NOW - 40 * MIN)
    assert "nor the start of the incident" in plan["why"]


def test_a_card_older_than_the_isolation_written_after_it_bounds_every_reader():
    """Review X1: card A dated 09:00 written after the isolation of 10:00, then card B at 10:30, opened.
    Every reader takes 09:00: the moment, its warning, the point 09:30 marked, REC1's guard."""
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 60)                               # 10:00, now 11:00
    a = _card(vm, 120, "snapshot", "a")                       # 09:00, written after the isolation
    b = _card(vm, 30, "block_suspicious_ip", "b")             # 10:30, the card opened
    f.add_point(vm, "p-0930", rw._t(-90))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    plan = restore_plan.proposed_moment(vm, _pending(b))
    assert incident.epoch(plan["before"]) <= rw._NOW - 120 * MIN + 1e-3 and a[:8] in plan["why"], plan
    assert _ranked_first(f, vm, plan) == "p-old"
    assert _marks(f, vm) == {"p-0930": True, "p-old": False}
    said = restore_plan.moment_warning(vm, _iso(rw._NOW - 90 * MIN))
    assert "after the incident began" in said and a[:8] in said
    start, why = restore_plan.incident_start(vm)
    assert start == pytest.approx(rw._NOW - 120 * MIN, abs=1e-3) and a[:8] in why
    _restored_from_the_workstation_is_refused(f, c, vm, "p-0930")


def test_two_pending_cards_without_a_state_the_earliest_dates_the_restore():
    """Review X1, no state: card A 90 min ago, card B 30 min ago opened — A dates it."""
    f, c, vm = rw._world()
    a = _card(vm, 90, "snapshot", "a")
    b = _card(vm, 30, "block_suspicious_ip", "b")
    f.add_point(vm, "p-between", rw._t(-60))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    plan = restore_plan.proposed_moment(vm, _pending(b))
    assert plan["before"] == _iso(rw._NOW - 90 * MIN) and a[:8] in plan["why"]
    assert _ranked_first(f, vm, plan) == "p-old"


def test_a_point_taken_at_the_start_itself_is_marked_during_the_incident():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 60)
    at = incident.epoch(_load_isolation_state(vm)[incident.KEY])
    f.add_point(vm, "p-edge", datetime.fromtimestamp(at, tz=timezone.utc))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    assert _marks(f, vm) == {"p-edge": True, "p-old": False}


# ── B: a value present but unreadable is unknown, never a state before ISO3 ─────────────────────

def _unknown_everywhere(vm: str) -> None:
    later = _card(vm, 0, "snapshot", f"later-{len(escalations.pending())}")
    plan = restore_plan.proposed_moment(vm, _pending(later))
    assert plan["before"] == "" and (plan.get("unknown") or plan.get("no_zone")) and plan["why"], plan
    start, why = restore_plan.incident_start(vm)
    assert start is None and why
    assert "Cannot tell whether" in restore_plan.moment_warning(vm, _iso(rw._NOW - 5 * MIN))
    escalations.resolve(later)


@pytest.mark.parametrize("resolved", [False, True], ids=["card-pending", "card-resolved"])
@pytest.mark.parametrize("bad", ["", None, "garbage", "2026-10-29T05:00:00", "2099-01-01T00:00:00+00:00",
                                 "0001-01-01T00:00:00+01:00", 12345])
def test_a_recorded_start_present_but_unreadable_is_unknown(bad, resolved):
    """Review X3: empty, null, malformed, without its zone, ahead of now, out of range: unknown — never
    read as a state before ISO3 (the isolation). The writer never raises: it writes the marker, and why."""
    f, c, vm = rw._world()
    real = _card(vm, 30)
    rw._isolated(f, c, vm)
    if resolved:
        escalations.resolve(real)
    path = _state_file()
    st = json.loads(path.read_text())
    st[incident.KEY] = bad
    path.write_text(json.dumps(st))
    _unknown_everywhere(vm)
    rw._isolated(f, c, vm)                                    # the writer, reading it
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == incident.UNKNOWN and "can't be read" in st[incident.FROM]
    _unknown_everywhere(vm)
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    _restored_from_the_workstation_is_refused(f, c, vm, "p-old")


@pytest.mark.parametrize("bad", ["2026-10-29T05:00:00", "not-a-date", "2099-01-01T00:00:00+00:00"])
def test_a_pending_card_undatable_at_the_isolation_leaves_the_start_unknown(bad):
    """Review X3: the card pending when the VM is isolated can't be dated — the start is the unknown
    marker, and it outlives the card's resolution (it never becomes the isolation)."""
    f, c, vm = rw._world()
    cid = _card_dated(vm, bad)
    rw._isolated(f, c, vm)
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == incident.UNKNOWN and cid[:8] in st[incident.FROM]
    assert restore_plan.incident_start(vm)[0] is None
    escalations.resolve(cid)
    _unknown_everywhere(vm)
    rw._isolated(f, c, vm)                                    # a re-isolation keeps it
    assert _load_isolation_state(vm)[incident.KEY] == incident.UNKNOWN
    _unknown_everywhere(vm)
    assert c.release_isolation(vm)["status"] == "released"    # the full lift ends the incident
    rw._isolated(f, c, vm)
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == st["isolated_at"] and st[incident.FROM] == incident.FROM_ISOLATION


def test_a_recorded_start_after_the_isolation_is_never_taken():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 60)
    path = _state_file()
    st = json.loads(path.read_text())
    st[incident.KEY] = _iso(rw._NOW - 5 * MIN)                # by hand, later than the isolation
    path.write_text(json.dumps(st))
    start, why = restore_plan.incident_start(vm)
    assert start == pytest.approx(rw._NOW - 60 * MIN, abs=1e-3) and "earlier than the start its state records" in why


def test_the_writer_never_raises_when_the_start_cannot_be_computed(monkeypatch):
    f, c, vm = rw._world()

    def broken(resource_id):
        raise RuntimeError("the store")
    monkeypatch.setattr(incident, "detections", broken)
    rw._isolated(f, c, vm)
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == incident.UNKNOWN and "could not be computed" in st[incident.FROM]


def test_a_state_before_iso3_and_an_unreadable_one_are_told_apart():
    """Only the absence of the field is a state written before ISO3."""
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    path = _state_file()
    st = json.loads(path.read_text())
    before = {k: v for k, v in st.items() if k not in (incident.KEY, incident.FROM)}
    path.write_text(json.dumps(before))
    assert restore_plan.BEFORE_ISO3 in restore_plan.incident_start(vm)[1]
    path.write_text(json.dumps({**before, incident.KEY: ""}))
    start, why = restore_plan.incident_start(vm)
    assert start is None and restore_plan.BEFORE_ISO3 not in why


# ── C: a state set aside at an isolation ────────────────────────────────────────────────────────

def test_a_state_set_aside_leaves_the_start_unknown_until_the_full_lift():
    """Review X2: detection 09:00, isolation 10:00, the card resolved, the state truncated, a
    re-isolation at 11:00: the point 09:30 is neither proposed nor accepted."""
    f, c, vm = rw._world()
    cid = _card(vm, 120)
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 60)
    escalations.resolve(cid)
    path = _state_file()
    path.write_text(path.read_text()[:20])
    rw._isolated(f, c, vm)
    assert list((actions._ISOLATION_STATE_DIR / "aside").glob("*.json"))
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == incident.UNKNOWN and "set aside" in st[incident.FROM]
    f.add_point(vm, "p-0930", rw._t(-90))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    _unknown_everywhere(vm)
    rw._isolated(f, c, vm)
    assert _load_isolation_state(vm)[incident.KEY] == incident.UNKNOWN
    _restored_from_the_workstation_is_refused(f, c, vm, "p-0930")


# ── E: the exercise window of a lift ────────────────────────────────────────────────────────────

def test_a_start_unknown_chooses_no_exercise_window(monkeypatch):
    """Review 1, point 4: an unknown or unreadable start chooses no window; falling back on the
    isolation is kept for a state written before ISO3."""
    from eregion_core import exercise
    monkeypatch.setattr(exercise, "live", lambda window, at: True)
    window = {"run_id": RUN}
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    assert lift_facts._incident_window([window], vm, _load_isolation_state(vm)) == window
    _card_dated(vm, "2026-10-29T05:00:00")            # pending, undatable: the bound can't be told
    path = _state_file()
    st = json.loads(path.read_text())
    before = {k: v for k, v in st.items() if k not in (incident.KEY, incident.FROM)}
    path.write_text(json.dumps(before))
    assert lift_facts._incident_window([window], vm, before) == window
    for bad in ("garbage", incident.UNKNOWN, ""):
        written = {**before, incident.KEY: bad}
        path.write_text(json.dumps(written))
        assert lift_facts._incident_window([window], vm, written) is None, bad


# ── F: what the command line says ───────────────────────────────────────────────────────────────

def test_the_command_says_the_recorded_start_and_why_it_is_unknown():
    from glorfindel import cli
    f, c, vm = rw._world()
    cid = _card(vm, 30)
    rw._isolated(f, c, vm)
    escalations.resolve(cid)
    before, said = cli._restore_before(vm, None)
    assert before == "" and "The incident began no later than " + _iso(rw._NOW - 30 * MIN) in said
    path = _state_file()
    path.write_text(path.read_text()[:20])
    rw._isolated(f, c, vm)                                    # set aside: the start is lost
    _card(vm, 0, "snapshot", "later")
    before, said = cli._restore_before(vm, None)
    assert before == "" and "Cannot infer the attack time" in said and "set aside" in said
