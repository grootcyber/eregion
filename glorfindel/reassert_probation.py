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
written. A probation pending (its lift running), ending (its rule
being taken off) or suspended (the quarantine covers the VM) is not read. Every pass of the reassertion,
whatever the isolations' state.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from glorfindel import probation

log = logging.getLogger(__name__)
_LOCK_WAIT_S = 30
# The rules read: placed, and held — one a put-back refused left on the NSG, named by the state (PRB3).
_READ = ("placed", "held")


def _vm(resource_id: str) -> str:
    return str(resource_id or "").rstrip("/").rsplit("/", 1)[-1]


def reassert_probations(connector, autonomy, report: list[dict]) -> None:
    """Every active probation's ports rule read, put back once or alerted. Never raises."""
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
        if s.get("status") != "active" or (s.get("ports_rule") or {}).get("status") not in _READ:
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
    if (not state or state.get("status") != "active" or probation.reisolated(rid, state)
            or (state.get("ports_rule") or {}).get("status") not in _READ):
        return
    where = probation.placements(state)
    seen = connector.probation_rule_state(rid, where)
    now = datetime.now(timezone.utc).isoformat()
    if seen == "present":
        rule = {k: v for k, v in state["ports_rule"].items() if k not in ("alerted_at", "displaced_at")}
        probation._write(rid, {**state, "ports_rule": {**rule, "verified_at": now}})
        return
    if seen == "displaced":
        if (state.get("ports_rule") or {}).get("displaced_at"):
            return                                           # said already: never a card a pass
        _say(rid, "The probation's ports rule is still on its NSG but no longer in its place: a wide allow now "
                  "comes before it, a narrow source of the customer now comes after it, a network card of the VM "
                  "changed its address or its subnet, or a card added since is reached with no rule (it changed "
                  "since the rule was placed). Never moved by Glorfindel: an alert only.", report)
        fresh = probation.load(rid) or state
        if fresh.get("status") == "active":
            probation._write(rid, {**fresh, "ports_rule": {**(fresh.get("ports_rule") or {}), "displaced_at": now}})
        return
    if seen != "absent":
        report.append({"kind": "probation", "vm": _vm(rid), "outcome": "unreadable",
                       "detail": "the ports rule can't be read on its NSG"})
        return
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


def _said(rid: str, state: dict, now: str) -> None:
    """The disappearance said: `alerted_at`, never a card a pass (read fresh: the put-back rewrote the state)."""
    fresh = probation.load(rid) or state
    if fresh.get("status") == "active":
        probation._write(rid, {**fresh, "ports_rule": {**(fresh.get("ports_rule") or {}), "alerted_at": now}})


def _say(rid: str, reason: str, report: list[dict]) -> None:
    """The alert: a card on the VM (verification_failed, as a block's), and the line of the pass."""
    from glorfindel.actions import _rid_hash
    from glorfindel.reassert import _alert
    _alert(f"reassert-probation-{_vm(rid)}-{_rid_hash(rid)}".lower(), resource_id=rid, action="",
           severity="high", reason=reason + " The administration ports (22, 3389, 5985, 5986) may be open from "
           "the Internet again during the probation.",
           suggested_steps=["Read who removed the rule (activity log of the NSG).",
                            "Put the rule back by hand, or end the probation: `glorfindel probation end <vm>`."])
    report.append({"kind": "probation", "vm": _vm(rid), "outcome": "escalated", "detail": reason[:200]})
