"""What the console shows of the lift after a restore and of the probation (LEV5, #1655) — out of api.py (its
ceiling, WCH1). docs/design/levee-probation.md §3, §4.4, §4.6, §6.

- ``GET /api/lift/{vm}``: the VM's door as the server confirms a lift with it (glorfindel/lift_door.py), its
  hold (« Keep in quarantine »), whether it is marked ``lift_human`` (read only: no operation of the
  configuration sets it yet — what is missing is said), and its probation. The confirmation of a lift is
  opened from this answer: the page says the state the SERVER read, never one of its own;
- ``POST /api/lift/verify/{esc_id}``: « Verify » on a card ``lift_door_open`` — the request written on the
  card; the watch reads the door at once (its pass of the recoveries) and notes it there. Nothing lifted, nothing
  written on Azure: a button the read-only mode leaves on (as IR1a's Verify);
- the gate of every lift by a button (release, reset): a door that reads open or unreadable, and a lift that
  does not carry that very state, is refused before anything is done or queued (Codex 9);
- the probation's state, and the lift's, in ``/api/state`` (``add_probations``, ``lift_of``).

Every text from the cloud reaches the page as data; the page escapes it (#254).
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter

router = APIRouter()

# A VM marked « human lift after a restore »: read here, set nowhere from the console (no operation of the
# configuration carries it, glorfindel/config_edit.py OPS) — said, so the human knows where it is set.
LIFT_HUMAN_MISSING = ("set in glorfindel-config.yaml only (assets.lift_human): no operation of the console's "
                      "configuration carries it yet")


def _lift_human(resource_id: str) -> dict:
    from glorfindel import lift_facts
    from glorfindel.config_lift import lift_human
    _, patterns, why = lift_facts.config()
    name = str(resource_id or "").rstrip("/").rsplit("/", 1)[-1]
    return {"marked": bool(why) or lift_human(patterns, name), "why": why, "settable": False,
            "missing": LIFT_HUMAN_MISSING}


def _hold(resource_id: str) -> dict | None:
    from glorfindel import lift_holds
    h = lift_holds.held(resource_id)
    return {"at": str(h.get("at") or ""), "by": str(h.get("by") or ""), "why": str(h.get("why") or "")} if h else None


def read_once() -> dict | None:
    """LEV5 r1: the files of the doors read once per poll of /api/state (``lift_door.read_once``); None when
    unread — each VM then reads its own (its door unreadable on its error)."""
    from glorfindel import lift_door
    try:
        return lift_door.read_once()
    except Exception:                                        # noqa: BLE001
        return None


def lift_of(resource_id: str, once: dict | None = None) -> dict:
    """The lift of an isolated VM, for its tile: the door as the server reads it, its line, its hold."""
    from glorfindel import lift_door
    door = lift_door.state(resource_id, once)
    return {**door, "said": lift_door.said(door), "one_click": door["door"] not in lift_door.NOT_ONE_CLICK,
            "hold": _hold(resource_id)}


def add_probations(resources: list[dict]) -> None:
    """Each VM in probation gets a state ``probation`` (« PROBATION · until … », what suspends or ends it) —
    a VM lifted, no longer isolated nor blocked, gets its entry; never raises (the page reads the rest)."""
    from glorfindel import probation_view
    try:
        ids = probation_view.ids()
    except Exception:                                        # noqa: BLE001
        return
    by_id = {str(r.get("resource_id") or "").rstrip("/").lower(): r for r in resources}
    for rid in ids:
        view = probation_view.view(rid)
        if not view:
            continue
        entry = by_id.get(rid.lower())
        if entry is None:
            entry = {"resource_id": rid, "vm_name": rid.rsplit("/", 1)[-1], "states": []}
            resources.append(entry)
            by_id[rid.lower()] = entry
        entry["states"].append(view)


def door_refusal(resource_id: str, door: str) -> str:
    """Codex 9: why a lift of this VM by a button is refused before anything is done, or ""."""
    from glorfindel import lift_door
    return lift_door.refusal(resource_id, door or None)


def door_asked(door: str) -> str:
    """The state a lift carries back, as asked — anything else refused (never passed to a command)."""
    from glorfindel import lift_door
    return door if door in lift_door.STATES else ""


@router.get("/api/lift/{vm_name}")
async def lift(vm_name: str) -> dict:
    """The lift of a VM as the confirmation says it: its door read by the server, its hold, lift_human, its
    probation. Read only."""
    from eregion_console import api
    from glorfindel import lift_door, probation_view
    try:
        resource_id = api._find_resource_id(vm_name)
    except Exception as exc:                                 # noqa: BLE001 — two VMs of one name: said
        return {"error": str(exc)[:300]}
    if not resource_id:
        return {"error": f"No VM found for {vm_name}"}
    view = await asyncio.to_thread(lift_of, resource_id)
    return {"vm": vm_name, **view, "words": lift_door.WORDS.get(view["door"], view["door"]),
            "lift_human": await asyncio.to_thread(_lift_human, resource_id),
            "probation": await asyncio.to_thread(probation_view.view, resource_id)}


@router.post("/api/lift/verify/{esc_id}")
async def verify(esc_id: str) -> dict:
    """« Verify » on a card ``lift_door_open`` (§4.6): asked to the watch, which reads the door again at once
    and notes it on the card — held, not held or unreadable. Writes nothing on Azure, lifts nothing."""
    from glorfindel import escalations
    try:
        at = escalations.request_door_check(esc_id)
    except KeyError:
        return {"error": f"Escalation {esc_id} not found or already resolved"}
    except ValueError as exc:
        return {"error": str(exc)}
    return {"ok": True, "requested_at": at,
            "said": "asked to the watch: it reads the door at its next pass (~10 s) and notes it on the card"}
