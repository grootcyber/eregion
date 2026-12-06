"""LEV5 (#1655; docs/design/levee-probation.md §3, §4.4, §4.6, §6, Codex 9): the lift after a restore and the
probation as the console shows them — ``GET /api/lift/<vm>`` (the door the server reads, the hold, ``lift_human``
read only and what it lacks, the probation), « Verify » (``POST /api/lift/verify/<id>``), the gate of a lift by a
button (release, reset) before anything is done or queued, ``/api/state`` (the lift of an isolated VM, a VM in
probation), the hold's wait, and the page's own functions (lift_card.js) run as they are: a lift whose door reads
open or unreadable is never one click, the confirmation says the state the server read.

A throwaway HOME (the conftest), the queue never deposited (``_queued`` stubbed, FS1e); no Azure, no network, no model.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

import eregion_console.api as api  # noqa: E402
from glorfindel import escalations, probation  # noqa: E402

from . import js_engine  # noqa: E402
from .console_client import console  # noqa: E402
from .test_lift_door import VM, _door_card, _isolated, _read  # noqa: E402

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
LIFT_JS = (STATIC / "lift_card.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.delenv("GLORFINDEL_WARROOM_TOKEN", raising=False)
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)


@pytest.fixture
def ran(monkeypatch):
    """The requests the routes would deposit in the queue, never deposited (FS1e: a gesture is a request of the
    queue, never a command run by the console): ``(verb, resource_id, door)``."""
    out: list = []

    async def _queued(verb, resource_id, *, door="", **k):
        out.append((verb, resource_id, door))
        return {"via": "queue", "request": "r", "pending": True}
    monkeypatch.setattr(api, "_queue_on", lambda: True)
    monkeypatch.setattr(api, "_queued", _queued)
    return out


# ── GET /api/lift/<vm> ──────────────────────────────────────────────────────────────────────────

def test_the_lift_of_a_vm_says_the_door_the_server_read():
    _isolated()
    _read("open")
    d = console().get("/api/lift/vm-l").json()
    assert d["door"] == "open" and d["one_click"] is False and d["words"] == "held"
    assert d["said"].startswith("the door reads open — rights held") and d["hold"] is None
    assert d["lift_human"] == {"marked": False, "why": "", "settable": False,
                               "missing": "set in glorfindel-config.yaml only (assets.lift_human): no operation "
                                          "of the console's configuration carries it yet"}
    assert d["probation"] is None


def test_the_lift_of_a_vm_with_no_reading_is_one_click_and_its_hold_is_said(monkeypatch):
    from glorfindel import lift_holds
    _isolated()
    d = console().get("/api/lift/vm-l").json()
    assert d["door"] == "not_read" and d["one_click"] is True
    monkeypatch.setattr(lift_holds, "held", lambda rid: {"at": "2026-12-01T10:00:00+00:00", "by": "console",
                                                         "why": "<b>kept</b>"})
    assert console().get("/api/lift/vm-l").json()["hold"] == {"at": "2026-12-01T10:00:00+00:00", "by": "console",
                                                               "why": "<b>kept</b>"}


def test_a_vm_marked_lift_human_is_said_read_only(monkeypatch):
    from glorfindel import lift_facts
    from glorfindel.config_lift import LiftConfig
    _isolated()
    monkeypatch.setattr(lift_facts, "config", lambda: (LiftConfig(), ("vm-*",), ""))
    lh = console().get("/api/lift/vm-l").json()["lift_human"]
    assert lh["marked"] is True and lh["settable"] is False and "no operation" in lh["missing"]


def test_the_lift_of_an_unknown_vm_is_an_error():
    assert "error" in console().get("/api/lift/nowhere").json()


# ── « Verify » ──────────────────────────────────────────────────────────────────────────────────

def test_verify_writes_the_request_on_the_door_card_and_lifts_nothing(ran):
    _isolated()
    esc_id = _door_card()
    d = console().post(f"/api/lift/verify/{esc_id}", json={}).json()
    assert d["ok"] is True and d["requested_at"]
    assert [e["id"] for e in escalations.door_checks_requested()] == [esc_id] and ran == []
    assert "error" in console().post("/api/lift/verify/no-such", json={}).json()
    other = escalations.record(signal_id="s2", resource_id=VM, action="review_recovery", escalation_type="lift_human",
                               reason="marked")
    assert console().post(f"/api/lift/verify/{other}", json={}).json()["error"] == "this card has no door to verify"


# ── The gate of a lift by a button (Codex 9) ────────────────────────────────────────────────────

@pytest.mark.parametrize("route, verb", [("release", "release_isolation"), ("revert", "reset")])
@pytest.mark.parametrize("door", ["open", "unreadable"])
def test_a_lift_on_a_door_open_or_unreadable_runs_only_with_that_state(ran, route, verb, door):
    _isolated()
    _read(door)
    c = console()
    for asked in ("", "closed", "nonsense", "not_read"):
        d = c.post(f"/api/action/{route}/vm-l" + (f"?door={asked}" if asked else ""), json={}).json()
        assert d["door_refused"] is True and d["error"].startswith("Nothing lifted:"), asked
    assert ran == []
    assert c.post(f"/api/action/{route}/vm-l?door={door}", json={}).json().get("door_refused") is None
    assert ran == [(verb, VM, door)]


@pytest.mark.parametrize("route", ["release", "revert"])
def test_a_lift_on_a_door_closed_runs_as_before(ran, route):
    _isolated()
    _read("closed", why=())
    assert console().post(f"/api/action/{route}/vm-l", json={}).json().get("door_refused") is None
    [(_, _, door)] = ran
    assert door == ""


def test_the_gate_comes_before_the_queue(ran):
    _isolated()
    _read("open")
    assert console().post("/api/action/release/vm-l", json={}).json()["door_refused"] is True and ran == []
    console().post("/api/action/release/vm-l?door=open", json={})
    assert [verb for verb, _, _ in ran] == ["release_isolation"]


def test_a_hold_is_a_request_of_the_queue_its_lock_the_watchs(ran):
    """FS1e: the hold deposited, never run by the console — the watch takes the VM's lock as long as a gesture
    (tests/unit/test_lift.py::test_a_hold_waits_for_the_lock_a_gesture_holds)."""
    _isolated()
    console().post("/api/action/hold_lift/vm-l", json={})
    assert ran == [("hold_lift", VM, "")]


@pytest.mark.parametrize("route", ["release", "revert", "hold_lift"])
def test_a_lift_with_the_queue_off_is_refused_and_runs_nothing(ran, monkeypatch, route):
    """FS1e: the queue off, no lift by the console — the watch's CLI is the way left."""
    monkeypatch.setattr(api, "_queue_on", lambda: False)
    _isolated()
    _read("closed", why=())
    d = console().post(f"/api/action/{route}/vm-l", json={}).json()
    assert d.get("queue_off") is True and ran == []


# ── /api/state: the lift of an isolated VM, a VM in probation ───────────────────────────────────

def test_state_carries_the_lift_of_an_isolated_vm():
    _isolated()
    _read("unreadable")
    vm = next(r for r in console().get("/api/state").json()["resources"] if r["vm_name"] == "vm-l")
    iso = next(s for s in vm["states"] if s["type"] == "isolated")
    assert iso["lift"]["door"] == "unreadable" and iso["lift"]["one_click"] is False


def test_state_reads_the_doors_files_once_per_poll(monkeypatch):
    """LEV5 r1 (minor 5): the recoveries and the pending cards read once for every isolated VM of a poll; unread,
    each VM reads its own (never the state lost)."""
    from glorfindel import recovery_watch
    other = VM.replace("vm-l", "vm-m")
    _isolated()
    _isolated(other)
    _read("open")
    _door_card(other)
    loads = []
    real = recovery_watch._load
    monkeypatch.setattr(recovery_watch, "_load", lambda *a, **k: loads.append(1) or real(*a, **k))
    res = {r["vm_name"]: r for r in console().get("/api/state").json()["resources"]}
    doors = {n: next(s for s in res[n]["states"] if s["type"] == "isolated")["lift"]["door"] for n in ("vm-l", "vm-m")}
    assert doors == {"vm-l": "open", "vm-m": "unreadable"} and len(loads) == 1, loads
    from glorfindel import lift_door
    monkeypatch.setattr(lift_door, "read_once", lambda: (_ for _ in ()).throw(OSError("gone")))
    res = {r["vm_name"]: r for r in console().get("/api/state").json()["resources"]}
    assert next(s for s in res["vm-l"]["states"] if s["type"] == "isolated")["lift"]["door"] == "open"


def test_state_keeps_a_lifted_vm_in_probation_on_its_tile():
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    probation.start(VM, verdict={"kind": "probation"}, incident={"job_end": t0.isoformat()}, disks=[], now=t0)
    probation._write(VM, {**probation.load(VM), "status": "active", "ends_at": (t0 + timedelta(hours=24)).isoformat()})
    vm = next(r for r in console().get("/api/state").json()["resources"] if r["vm_name"] == "vm-l")
    [p] = [s for s in vm["states"] if s["type"] == "probation"]
    assert p["said"].startswith("PROBATION · until 10:00 UTC (2026-12-02)") and "reisolates" in p["next"]


def test_a_probation_that_cannot_be_listed_leaves_the_state_as_it_is(monkeypatch):
    from eregion_console import lift_view
    from glorfindel import probation_view
    monkeypatch.setattr(probation_view, "ids", lambda: (_ for _ in ()).throw(OSError("gone")))
    resources = [{"resource_id": VM, "vm_name": "vm-l", "states": []}]
    lift_view.add_probations(resources)
    assert resources == [{"resource_id": VM, "vm_name": "vm-l", "states": []}]


# ── The page: lift_card.js run as it is ─────────────────────────────────────────────────────────

_FNS = js_engine.take(JS, "_attr", "_on") + js_engine.take(
    LIFT_JS, "_LIFT_DOOR_CHIP", "_LIFT_NOT_ONE_CLICK", "_LIFT_CARDS", "_LIFT_WORDS", "_LIFT_CSS", "_probationBadge",
    "_probationRow", "_liftChip", "_liftNote", "liftAsk")

_ASK = r"""
const calls = [];
let readOnly = false;
const _guardReadOnly = () => readOnly;
const _seg = s => encodeURIComponent(s);
const toast = t => calls.push(['toast', t]);
const fetch = async url => ({ json: async () => (calls.push(['fetch', url]), ANSWER) });
const openModal = (title, body, cmd, label, cls, fn) => { calls.push(['modal', title, body, cmd, label]); fn(); };
const _typedModal = (title, body, cmd, label, want, fn) => { calls.push(['typed', title, body, cmd, want]); fn(); };
const doRelease = (vm, door) => calls.push(['release', vm, door]);
const doRevert = (vm, door) => calls.push(['revert', vm, door]);
FNS
(async () => { await liftAsk('vm-l', 'GESTURE'); readOnly = true; await liftAsk('vm-l', 'GESTURE');
               emit(JSON.stringify(calls)); })();
"""


def _ask(answer: dict, gesture: str = "release") -> list:
    return json.loads(js_engine.run(_ASK.replace("ANSWER", json.dumps(answer)).replace("FNS", _FNS)
                                    .replace("GESTURE", gesture)))


@pytest.mark.parametrize("door", ["open", "unreadable"])
def test_a_lift_on_a_door_open_or_unreadable_asks_its_state_typed(door):
    calls = _ask({"door": door, "said": f"the door reads {door} — rights x", "hold": None})
    assert calls[0] == ["fetch", "/api/lift/vm-l"]
    [typed] = [c for c in calls if c[0] == "typed"]
    assert typed[4] == door and f"The door, as the server read it: the door reads {door}" in typed[2]
    assert typed[3] == f"glorfindel release vm-l --yes --door {door}"
    assert ["release", "vm-l", door] in calls and not any(c[0] == "modal" for c in calls)
    assert len([c for c in calls if c[0] == "fetch"]) == 1                    # read-only: nothing asked


def test_a_lift_on_a_door_closed_is_the_usual_confirmation_saying_the_door():
    calls = _ask({"door": "closed", "said": "the door reads closed — rights not held", "hold": None,
                  "probation": {"said": "PROBATION · until 10:00 UTC"}}, gesture="revert")
    [modal] = [c for c in calls if c[0] == "modal"]
    assert modal[1] == "Reset vm-l" and "the door reads closed" in modal[2] and "Probation: PROBATION" in modal[2]
    assert ["revert", "vm-l", ""] in calls


def test_a_lift_the_server_could_not_read_lifts_nothing():
    calls = _ask({"error": "No VM found for vm-l"})
    assert ["toast", "✗ No VM found for vm-l"] in calls
    assert not any(c[0] in ("modal", "typed", "release") for c in calls)


_DRAW = r"""
FNS
const bad = BAD;
emit(JSON.stringify({
  chip: _liftChip({ lift: { door: 'open', said: bad, hold: { by: bad, at: bad, why: bad } } }, 'vm-l', true),
  free: _liftChip({ lift: { door: 'closed', said: '', hold: null } }, 'vm-l', true),
  ro: _liftChip({ lift: { door: 'open', said: '' } }, 'vm-l', false),
  note: _liftNote({ id: 'e1', escalation_type: 'lift_door_open', status: 'pending', resource_id: '/x/vm-l',
                    door_read: { verdict: 'open', why: [bad], read_at: '2026-12-01T12:00:00+00:00' } }, 'vm-l'),
  human: _liftNote({ id: 'e2', escalation_type: 'lift_human', status: 'pending' }, 'vm-l'),
  other: _liftNote({ id: 'e3', escalation_type: 'mode_hold', status: 'pending' }, 'vm-l'),
  badge: _probationRow({ type: 'probation', said: bad, next: bad }),
}));
"""


def test_the_page_draws_the_lift_and_writes_nothing_from_outside_raw():
    bad = '"><img src=x onerror=alert(1)>'
    d = json.loads(js_engine.run(_DRAW.replace("BAD", json.dumps(bad)).replace("FNS", _FNS)))
    for key in ("chip", "note", "badge"):
        assert "<img" not in d[key] and "&lt;img" in d[key], key
    assert "⚿ door open" in d["chip"] and "HELD" in d["chip"] and "confirmReleaseHold" in d["chip"]
    assert "confirmKeepInQuarantine" in d["free"] and "door closed" in d["free"]
    assert "button" not in d["ro"]
    assert "verifyDoor" in d["note"] and "liftAsk" in d["note"] and "Lift into probation" in d["note"]
    assert "verifyDoor" not in d["human"] and "no operation of the console" in d["human"]
    assert d["other"] == ""
    assert "onclick" not in d["chip"] + d["note"] + d["free"]


def test_the_page_loads_lift_card_and_names_its_handlers():
    html = (STATIC / "glorfindel.html").read_text(encoding="utf-8")
    assert '<script src="/static/lift_card.js"></script>' in html
    assert html.index("lift_card.js") < html.index("/static/glorfindel.js")
    table = JS[JS.index("const ACTIONS = {"):JS.index("\n};", JS.index("const ACTIONS = {"))]
    for name in ("liftAsk", "confirmKeepInQuarantine", "confirmReleaseHold", "verifyDoor"):
        assert name in table, name
    assert "function confirmRelease(vmName) { liftAsk(vmName, 'release'); }" in JS
    assert "function confirmReset(vmName) { liftAsk(vmName, 'revert'); }" in JS
