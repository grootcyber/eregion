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


# ── Third round (cross-review xr2) ──────────────────────────────────────────────────────────────

def test_a_re_isolation_keeps_the_bound_of_a_state_dated_after_its_own_isolation():
    """xr2, blocking 1: a state isolated at 10:00 whose recorded start reads 10:40 (the reader caps it
    to 10:00), re-isolated at 11:00: the writer keeps 10:00 — the earliest of the start and of the
    PREVIOUS state's isolation, never the re-isolation's. A point at 10:20 is never proposed nor taken."""
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    path = _state_file()
    st = json.loads(path.read_text())
    st["isolated_at"], st[incident.KEY] = _iso(rw._NOW - 60 * MIN), _iso(rw._NOW - 20 * MIN)
    path.write_text(json.dumps(st))
    assert restore_plan.incident_start(vm)[0] == pytest.approx(rw._NOW - 60 * MIN, abs=1e-3)
    rw._isolated(f, c, vm)                                    # 11:00
    st = _load_isolation_state(vm)
    assert incident.epoch(st[incident.KEY]) == pytest.approx(rw._NOW - 60 * MIN, abs=1e-3), st
    assert st[incident.FROM] == incident.FROM_ISOLATION
    f.add_point(vm, "p-1020", rw._t(-40))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    later = _card(vm, 0, "snapshot", "later")
    plan = restore_plan.proposed_moment(vm, _pending(later))
    assert incident.epoch(plan["before"]) <= rw._NOW - 60 * MIN + 1e-3, plan
    assert _ranked_first(f, vm, plan) == "p-old" and _marks(f, vm)["p-1020"] is True
    escalations.resolve(later)
    _restored_from_the_workstation_is_refused(f, c, vm, "p-1020")


def test_a_re_isolation_of_an_unknown_start_stays_unknown():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    path = _state_file()
    st = json.loads(path.read_text())
    st["isolated_at"], st[incident.KEY], st[incident.FROM] = _iso(rw._NOW - 60 * MIN), incident.UNKNOWN, "why"
    path.write_text(json.dumps(st))
    rw._isolated(f, c, vm)
    assert _load_isolation_state(vm)[incident.KEY] == incident.UNKNOWN


def test_a_card_acknowledged_between_the_two_reads_never_lets_the_exercise_pass_the_bound(tmp_path, monkeypatch):
    """xr2, blocking 2: the state dated 10:55, a real card pending at 10:30, an exercise card opened at
    11:00, its attack_started at 10:50. The real card acknowledged between the plan's bound and the
    exercise's own read: the moment is never after 10:30 — the bound already read is passed down."""
    monkeypatch.setattr("glorfindel.signal_origin.SIGNALS_DIR", tmp_path)
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 5)                                # 10:55
    real = _card(vm, 30)                                      # 10:30, written after the isolation
    _attack_started(tmp_path, vm, rw._NOW - 10 * MIN)         # 10:50
    drill = _drill(vm)
    read = restore_plan.exercise_moment

    def acknowledged_meanwhile(*a, **k):
        escalations.resolve(real)
        return read(*a, **k)
    monkeypatch.setattr(restore_plan, "exercise_moment", acknowledged_meanwhile)
    f.add_point(vm, "p-1040", rw._t(-20))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    plan = restore_plan.proposed_moment(vm, drill)
    assert incident.epoch(plan["before"]) <= rw._NOW - 30 * MIN + 1e-3, plan
    assert plan["source"] == "card"
    assert read(vm, tmp_path, RUN, not_after=rw._NOW - 30 * MIN) == ("", "")


def test_a_failed_write_after_the_set_aside_keeps_the_proof_of_the_lost_start(monkeypatch):
    """xr2, blocking 3: detection 09:00, isolation 10:00, the card resolved, the state truncated. The
    write after the set-aside fails once: the unreadable state stays where it was (the copy set aside
    beside it), nothing dates the incident; the isolation run again writes UNKNOWN — never its own time."""
    from glorfindel.response import state as state_mod
    f, c, vm = rw._world()
    cid = _card(vm, 120)
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 60)
    escalations.resolve(cid)
    path = _state_file()
    path.write_text(path.read_text()[:20])
    real, failed = state_mod._write_state, []

    def once(*a, **k):
        if not failed:
            failed.append(1)
            raise OSError("disk full")
        return real(*a, **k)
    monkeypatch.setattr(state_mod, "_write_state", once)
    with pytest.raises(OSError):
        actions._save_isolation_state(vm, {"resource_id": vm, "isolated_at": _iso(rw._NOW)}, isolating=True)
    assert path.exists() and actions._isolation_unreadable(vm)
    assert len(list((actions._ISOLATION_STATE_DIR / "aside").glob("*.json"))) == 1
    start, why = restore_plan.incident_start(vm)
    assert start is None and "can't be read" in why
    rw._isolated(f, c, vm)                                    # run again, the write restored
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == incident.UNKNOWN and "set aside" in st[incident.FROM]
    assert len(list((actions._ISOLATION_STATE_DIR / "aside").glob("*.json"))) == 1   # one copy, not two
    f.add_point(vm, "p-0930", rw._t(-90))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    _unknown_everywhere(vm)
    _restored_from_the_workstation_is_refused(f, c, vm, "p-0930")
    assert c.release_isolation(vm)["status"] == "released"    # the full lift ends the incident
    rw._isolated(f, c, vm)
    st = _load_isolation_state(vm)
    # A fresh incident: dated again (no longer UNKNOWN), never after its isolation, never the old card's
    # 09:00 — the card the refused restore left pending may date it a few ms earlier.
    started = incident.start_epoch(st[incident.KEY])
    assert started is not None and rw._NOW - MIN < started <= datetime.fromisoformat(st["isolated_at"]).timestamp()


@pytest.mark.parametrize("undated", [{"first_seen": None, "timestamp": None}, {}], ids=["null", "absent"])
def test_a_pending_card_without_a_date_at_the_isolation_leaves_the_start_unknown(undated):
    """xr2, B: a pending card of the VM whose first detection is null or absent counts as one whose
    time can't be read: the start is UNKNOWN, never the isolation's own time."""
    f, c, vm = rw._world()
    cid = _card_dated(vm, "")
    lines = []
    for line in escalations._STORE.read_text().splitlines():
        e = json.loads(line)
        if e.get("id") == cid:
            e = {k: v for k, v in e.items() if k not in ("first_seen", "timestamp")} | undated
        lines.append(json.dumps(e))
    escalations._STORE.write_text("\n".join(lines) + "\n")
    assert any(e["id"] == cid for e in escalations.pending())
    rw._isolated(f, c, vm)
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == incident.UNKNOWN and cid[:8] in st[incident.FROM], st
    escalations.resolve(cid)
    _unknown_everywhere(vm)


def test_the_window_of_a_lift_reads_the_bound_and_its_fallback_from_one_state(monkeypatch):
    """xr2, E: a copy of the state taken before ISO3 (no start), then UNKNOWN written in the active
    state: the start that can't be told never falls back on the old copy's isolation."""
    from eregion_core import exercise
    monkeypatch.setattr(exercise, "live", lambda window, at: True)
    window = {"run_id": RUN}
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    path = _state_file()
    st = json.loads(path.read_text())
    old = {k: v for k, v in st.items() if k not in (incident.KEY, incident.FROM)}
    path.write_text(json.dumps({**old, incident.KEY: incident.UNKNOWN, incident.FROM: "why"}))
    assert lift_facts._incident_window([window], vm, old) is None
    path.write_text(json.dumps(old))                          # truly before ISO3: the fallback holds
    assert lift_facts._incident_window([window], vm, old) == window
    path.write_text("{}")                                     # xr3, 3: present but empty — never the copy's
    assert lift_facts._incident_window([window], vm, old) is None
    path.unlink()                                             # no state left: the copy's isolation
    assert lift_facts._incident_window([window], vm, old) == window


# ── G: the commands to copy carry the plan's moment ─────────────────────────────────────────────

def _restore_card(vm: str, minutes_ago: float) -> dict:
    from .test_incident_start import _antedate
    cid = escalations.record(signal_id="restore", resource_id=vm, action="restore_from_backup",
                             escalation_type="destructive_action", reason="restore needs a human", ttp="T1486")
    _antedate(cid, rw._NOW - minutes_ago * MIN)
    return _pending(cid)


def _commands(card: dict) -> dict:
    import io

    from rich.console import Console

    from glorfindel import cli, tui
    screen = Console(width=300, record=True)
    screen.print(tui._escalations_renderable(datetime.now(timezone.utc), None, True))
    buf = io.StringIO()
    real, cli.console = cli.console, Console(file=buf, width=300)
    try:
        cli._render_next_steps(card)
    finally:
        cli.console = real
    bot = pytest.importorskip("glorfindel.bot")
    pytest.importorskip("fastapi")
    import eregion_console.api as api
    # The console's 📋 Cmd writes `_zonedOr(esc.restore_before, '<ISO8601>')` (test_restore_time_zone).
    served = api._with_watch_titles([card])[0]["restore_before"]
    return {"tui": " ".join(screen.export_text().split()), "cli": " ".join(buf.getvalue().split()),
            "bot": bot._cli_command(card), "console": f"--before {served or '<ISO8601>'}"}


def test_the_commands_to_copy_carry_the_start_of_the_incident_not_the_card_s_date():
    """xr2, blocking 4: the incident dated 09:00 (a card then, resolved), the restore card written at
    10:30: every command to copy writes --before 09:00, never the card's own 10:30."""
    f, c, vm = rw._world()
    cid = _card(vm, 120)
    rw._isolated(f, c, vm)
    escalations.resolve(cid)
    card = _restore_card(vm, 30)
    start, late = _iso(rw._NOW - 120 * MIN), card["first_seen"]
    for face, said in _commands(card).items():
        assert f"--before {start}" in said and f"--before {late}" not in said, (face, said)


def test_the_commands_to_copy_write_no_moment_when_the_start_is_unknown():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    path = _state_file()
    st = json.loads(path.read_text())
    path.write_text(json.dumps({**st, incident.KEY: incident.UNKNOWN, incident.FROM: "set aside"}))
    card = _restore_card(vm, 30)
    for face, said in _commands(card).items():
        assert "--before <ISO8601>" in said and f"--before {card['first_seen']}" not in said, (face, said)


# ── Fourth round (review 3, cross review 3) ──────────────────────────────────────────────────────

@pytest.mark.parametrize("kind", ["no_read_right", "a_directory"])
def test_a_state_the_process_cannot_read_never_fails_the_isolation(kind):
    """r3 1, xr3 1: a state without read rights, or a directory at its name, is moved aside as before
    the third round (it can't be copied): the gesture on the network made, the write passes, UNKNOWN."""
    import os
    if kind == "no_read_right" and os.geteuid() == 0:
        pytest.skip("root reads a file without its read right")
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    path = _state_file()
    if kind == "no_read_right":
        path.chmod(0)
    else:
        path.unlink()
        path.mkdir()
    rw._isolated(f, c, vm)
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == incident.UNKNOWN and "set aside" in st[incident.FROM]
    assert len(list((actions._ISOLATION_STATE_DIR / "aside").iterdir())) == 1


def test_a_failed_write_beside_an_old_named_state_keeps_it_unreadable_for_both_reads(monkeypatch):
    """xr3 2: the unreadable state under its old name `web.json`, the write after the copy fails: the
    old entry stays where it was — read by the full id or by the short name, the start can't be told."""
    from glorfindel.response import state_files
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    path = _state_file()
    old = path.with_name("web.json")
    old.write_text(path.read_text()[:20])
    path.unlink()
    real, failed = state_files._atomic_write_text, []

    def once(*a, **k):
        if not failed:
            failed.append(1)
            raise OSError("disk full")
        return real(*a, **k)
    monkeypatch.setattr(state_files, "_atomic_write_text", once)
    with pytest.raises(OSError):
        actions._save_isolation_state(vm, {"resource_id": vm, "isolated_at": _iso(rw._NOW)}, isolating=True)
    for ref in (vm, "web"):
        assert actions._isolation_unreadable(ref), ref
    short = {"id": "short", "resource_id": "web", "action": "restore_from_backup",
             "first_seen": _iso(rw._NOW - 30 * MIN), "timestamp": _iso(rw._NOW - 30 * MIN)}
    assert restore_plan.command_before(short)[0] == ""
    rw._isolated(f, c, vm)                                    # run again, the write restored
    assert _load_isolation_state(vm)[incident.KEY] == incident.UNKNOWN and not old.exists()


def test_a_card_naming_no_resource_gets_no_moment_from_another_such_card():
    """xr3: two cards without a resource — the empty id is no key: no moment, and the why says so."""
    from .test_incident_start import _antedate
    older = escalations.record(signal_id="s-9", resource_id="", action="isolate_vm", escalation_type="mode_hold",
                               reason="r")
    _antedate(older, rw._NOW - 120 * MIN)
    card = _restore_card("", 30)
    before, why = restore_plan.command_before(card)
    assert before == "" and "no resource" in why


def test_the_commands_to_copy_read_an_unreadable_state_in_silence(capsys):
    """r3 2: each render of the TUI, each /api/state reads the commands to copy — an unreadable state
    gives no moment, and no warning printed at every read (the writers warn)."""
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    _state_file().write_text("{")
    capsys.readouterr()
    card = _restore_card(vm, 30)
    assert restore_plan.command_before(card)[0] == ""
    assert "unreadable" not in capsys.readouterr().out


# ── Fifth round (cross review 4) ─────────────────────────────────────────────────────────────────

def test_a_lift_window_whose_state_can_t_be_resolved_takes_no_copy_and_never_raises(monkeypatch):
    """xr4 2: the state's lookup refused (a directory it can't cross): not a confirmed absence — counted
    as a state present and unreadable, never the lift's copy, and the lift's judgment goes on."""
    from eregion_core import exercise
    monkeypatch.setattr(exercise, "live", lambda window, at: True)
    window = {"run_id": RUN}
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    path = _state_file()
    old = {k: v for k, v in json.loads(path.read_text()).items() if k not in (incident.KEY, incident.FROM)}
    path.unlink()
    assert lift_facts._incident_window([window], vm, old) == window     # the copy would choose one

    def refused(*a, **k):
        raise PermissionError("state directory")
    monkeypatch.setattr(actions, "_state_file", refused)
    assert lift_facts._incident_window([window], vm, old) is None
    assert lift_facts._incident_window([], vm, old) is None


@pytest.mark.parametrize("value", [["not", "a", "card"], "card", 7])
def test_a_command_to_copy_for_a_value_that_is_no_card_never_raises(value):
    """xr4: a value outside the contract gets no moment, and a reason — never an exception."""
    before, why = restore_plan.command_before(value)
    assert before == "" and why
