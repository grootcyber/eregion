"""The reassertion of the probation's ports rule (LEV4, #690; docs/design/levee-probation.md §7.3, L5).

Read like a block: each active probation whose rule is placed — or held, a put-back refused that left it (PRB3)
—, its rule read on its NSGs under the VM's lock. A put-back takes off nothing it placed (the VM is out of its
quarantine): what landed stays placed and named, the alert says what is missing.
There → ``verified_at``. Gone (a `terraform apply`, a hand on the portal) → put back **once** outside
`human_only` (placed and read back, as before the lift), then an alert only, never a fight; in `human_only`,
an alert only. There but out of its place (a wide allow added before it, a narrow source the chain admits now
passed after it: its precedence moved since it was placed; its card's addresses changed, its card moved to an
NSG it no longer passes, a card added since that the internet reaches with no rule, LEV4 r2) → an alert, once,
never placed again: moving it would be a fight, and cutting an office is never Glorfindel's (LEV4 r1). Not readable → said, nothing
written. Displaced, the card names where the rule stayed: a card's old address and the VM that holds it now, read
again each pass, said again only for a fact not said yet (INV6b, glorfindel/probation_displaced.py). A suspended
probation (the quarantine covers the VM, §6.5 — or an active one whose VM was isolated again) is read too, never
written on the cloud: its rule displaced is said as an active one's; gone, it is the next lift's to place (INV6b).
A probation pending (its lift running) or ending (its rule being taken off) is not read. Every pass of the
reassertion, whatever the isolations' state.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from glorfindel import probation, probation_displaced

log = logging.getLogger(__name__)
_LOCK_WAIT_S = 30
# The rules read: placed, and held — one a put-back refused left on the NSG, named by the state (PRB3).
_READ = ("placed", "held")
# The probations read: active, and suspended — read only, never written on the cloud (INV6b).
_STATUSES = ("active", "suspended")


def _vm(resource_id: str) -> str:
    return str(resource_id or "").rstrip("/").rsplit("/", 1)[-1]


def reassert_probations(connector, autonomy, report: list[dict]) -> None:
    """Every active probation's ports rule read, put back once or alerted; a suspended one's read, its
    displacement said. Never raises."""
    if getattr(connector, "dry_run", False) is True or not hasattr(connector, "probation_rule_state"):
        return
    try:
        states, _ = probation.recorded()
    except Exception as exc:                                 # noqa: BLE001 — said, the next pass reads again
        report.append({"kind": "probation", "vm": "?", "outcome": "unreadable", "detail": str(exc)[:200]})
        return
    from glorfindel.response.locks import _vm_lock
    for s in states:
        rid = str(s.get("resource_id") or "")
        if s.get("status") == "abandoned":                 # a lift held: cleared once AL1's window has passed
            _forget(rid)
            continue
        if s.get("status") not in _STATUSES or (s.get("ports_rule") or {}).get("status") not in _READ:
            continue
        try:
            with _vm_lock(_vm(rid), timeout=_LOCK_WAIT_S):
                _one(connector, autonomy, rid, report)
        except TimeoutError:
            continue                                         # a write of the VM runs: the next pass
        except Exception as exc:                             # noqa: BLE001 — one VM never stops the others
            report.append({"kind": "probation", "vm": _vm(rid), "outcome": "failed", "detail": str(exc)[:200]})


def _forget(rid: str) -> None:
    from glorfindel.response.locks import _vm_lock
    try:
        with _vm_lock(_vm(rid), timeout=_LOCK_WAIT_S):
            probation.forget(rid)
    except Exception as exc:                                 # noqa: BLE001 — the next pass tries again
        log.warning("abandoned probation of %s not cleared: %s", _vm(rid), exc)


def _one(connector, autonomy, rid: str, report: list[dict]) -> None:
    """One probation, read fresh under its lock."""
    state = probation.load(rid)
    if (not state or state.get("status") not in _STATUSES
            or (state.get("ports_rule") or {}).get("status") not in _READ):
        return
    held = state.get("status") != "active" or probation.reisolated(rid, state)   # in quarantine: read only
    where = probation.placements(state)
    seen = connector.probation_rule_state(rid, where)
    now = datetime.now(timezone.utc).isoformat()
    if seen == "present":
        rule = {k: v for k, v in state["ports_rule"].items()
                if k not in ("alerted_at", "displaced_at", "displaced", "displaced_said")}
        probation._write(rid, {**state, "ports_rule": {**rule, "verified_at": now}})
        return
    if seen == "displaced":
        _displaced(connector, rid, state, held, now, report)
        return
    if seen != "absent":
        report.append({"kind": "probation", "vm": _vm(rid), "outcome": "unreadable",
                       "detail": "the ports rule can't be read on its NSG"})
        return
    if held:
        return                     # the quarantine covers the VM: its next lift places the rule and reads it back
    from glorfindel.reassert import _mode
    put_back = int(state.get("ports_reasserted") or 0)
    if _mode(autonomy, _vm(rid), rid) != "human_only" and put_back < 1:
        probation._write(rid, {**state, "ports_reasserted": put_back + 1})   # the intent first: once, never twice
        why = probation.place_ports(connector, rid)
        if not why:
            report.append({"kind": "probation", "vm": _vm(rid), "outcome": "reapplied",
                           "detail": "the ports rule was gone: placed again and read back (once)"})
            return
        _say(rid, f"The probation's ports rule was gone and could not be placed again: {why}.", report)
        _said(rid, state, now)                               # PRB3: its rule held, read again — said once
        return
    if (state.get("ports_rule") or {}).get("alerted_at"):
        return                                               # said already: never a card a pass
    _say(rid, "The probation's ports rule is gone from its NSG" + (
        " again, after it was put back once: never a fight (L5)." if put_back else
        " — the VM's mode is human_only: an alert only."), report)
    _said(rid, state, now)


def _displaced(connector, rid: str, state: dict, held: bool, now: str, report: list[dict]) -> None:
    """The rule out of its place: said once, and again only for a fact not said yet — a card's old address,
    the VM holding it now (INV6b). Where it stayed is read each pass, kept when it changed; never moved."""
    rule = state.get("ports_rule") or {}
    record = probation_displaced.read(connector, rid, probation.placements(state))
    said = set(rule.get("displaced_said") or [])
    new = probation_displaced.facts(record) - said
    if rule.get("displaced_at") and not new:
        if record != (rule.get("displaced") or {}):
            _keep(rid, {"displaced": record})                # the line follows the world, no card
        return
    where = probation_displaced.card_said(_vm(rid), record)
    _say(rid, "The probation's ports rule is still on its NSG but no longer in its place: a wide allow now "
              "comes before it, a narrow source of the customer now comes after it, a network card of the VM "
              "changed its address or its subnet, or a card added since is reached with no rule (it changed "
              "since the rule was placed). Never moved by Glorfindel: an alert only." + (f" {where}" if where else ""),
         report, held=held, taken=bool(any(m.get("taken_by") for m in record.get("moved") or [])))
    _keep(rid, {"displaced_at": rule.get("displaced_at") or now, "displaced": record,
                "displaced_said": sorted(said | probation_displaced.facts(record))})


def _keep(rid: str, fields: dict) -> None:
    """Fields of the ports rule written, read fresh (its status unchanged since the pass read it)."""
    fresh = probation.load(rid) or {}
    if fresh.get("status") in _STATUSES:
        probation._write(rid, {**fresh, "ports_rule": {**(fresh.get("ports_rule") or {}), **fields}})


def _said(rid: str, state: dict, now: str) -> None:
    """The disappearance said: `alerted_at`, never a card a pass (read fresh: the put-back rewrote the state)."""
    fresh = probation.load(rid) or state
    if fresh.get("status") == "active":
        probation._write(rid, {**fresh, "ports_rule": {**(fresh.get("ports_rule") or {}), "alerted_at": now}})


def _say(rid: str, reason: str, report: list[dict], held: bool = False, taken: bool = False) -> None:
    """The alert: a card on the VM (verification_failed, as a block's), and the line of the pass. `held`: the
    probation suspended, the VM in quarantine; `taken`: another VM holds the rule's old address (INV6b)."""
    from glorfindel.actions import _rid_hash
    from glorfindel.reassert import _alert
    from glorfindel.vm_command import group_and_name
    end = f"`glorfindel probation end {group_and_name(rid)}`"
    _alert(f"reassert-probation-{_vm(rid)}-{_rid_hash(rid)}".lower(), resource_id=rid, action="",
           severity="high", reason=reason + (
               " The probation is suspended, the VM in quarantine again: said now, before its next lift." if held
               else " The administration ports (22, 3389, 5985, 5986) may be open from the Internet again during "
                    "the probation."),
           suggested_steps=["Read who removed the rule (activity log of the NSG).",
                            f"Put the rule back by hand, or end the probation: {end}.",
                            *([f"Read whether the VM holding the old address should stay cut: {end} takes the "
                               "rule off it."] if taken else [])])
    report.append({"kind": "probation", "vm": _vm(rid), "outcome": "escalated", "detail": reason[:200]})
