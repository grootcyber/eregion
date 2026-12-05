"""ISO20 (R-C14): the orphan rules this process took off, as its own writes in the Activity Log.

An orphan is a rule no state names (U1, A3, sweep.py `remove_orphan_rule`): when the watch takes it off, the
delete lands minutes later under Glorfindel's identity on a rule no state records — before ISO20 it read as a
write of someone else, « NSG changed outside Glorfindel », critical. The removal is noted among this
process's writes (OWN2, `state.written_states`, kind `removal`) before the call to Azure — a cut between the
write and its answer never leaves it without its note — and the exclusion (activity.py, `is_own_call`) drops
its row only when all hold: Glorfindel's identity (checked there), the delete of a security rule, on the exact
rule noted (its NSG's id and its name), at a time within the removal's window (from SKEW_S before the note, the
host's clock against Azure's, to LATE_S after it: an ARM write past its wait may still land). Anything else —
another rule of that NSG, a write of that rule, a row out of the window or without a time, a note that can't
be read — is judged as before: a card more, never one less. Within the window, a delete of the noted rule under
Glorfindel's identity is dropped whoever made it — a `reset`, the console, anyone holding the identity — even
after a call that failed (the note comes first): a row doesn't say which process wrote it, and its effect is the
removal the watch wanted, as OWN2's `written_targets`. The notes live in this process only and are read
RECORDED_TTL_S at most (the exclusion's memory): a restart forgets, as OWN2 does.
"""
from __future__ import annotations

import re

KIND = "removal"
DELETE = "microsoft.network/networksecuritygroups/securityrules/delete"
SKEW_S = 300.0
LATE_S = 1800.0
_NSG_RE = re.compile(r"^/subscriptions/[^/]+/resourcegroups/[^/]+/providers/microsoft\.network"
                     r"/networksecuritygroups/[^/]+$")
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")


def note(nsg_id: str, rule: str) -> None:
    """The removal of `rule` from the NSG `nsg_id`, noted now — before the call to Azure."""
    from glorfindel.response.state import _note_written
    _note_written(KIND, {"nsg_id": str(nsg_id or ""), "rule": str(rule or "")})


def rule_id(nsg_id, rule) -> str:
    """The rule's id, lowercase — "" when the note's NSG id or rule name can't be read."""
    nsg, name = str(nsg_id or "").rstrip("/").lower(), str(rule or "").lower()
    return f"{nsg}/securityrules/{name}" if _NSG_RE.match(nsg) and _NAME_RE.match(name) else ""


def noted(now: float, ttl: float) -> dict[str, list[float]]:
    """{rule id: [the times it was noted]} of the removals this process noted within `ttl` of `now`. A note
    that can't be read is left out (its delete then escalates)."""
    try:
        from glorfindel.response.state import written_states
        notes = written_states()
    except Exception:
        return {}
    out: dict[str, list[float]] = {}
    for at, kind, what in notes:
        if kind == KIND and isinstance(what, dict) and now - at < ttl:
            if rid := rule_id(what.get("nsg_id"), what.get("rule")):
                out.setdefault(rid, []).append(at)
    return out


def taken_off(op: str, target: str, at: float | None, removals: dict[str, list[float]] | None) -> bool:
    """The row (its operation, its target, its time) is the delete of a rule this process took off, within
    that removal's window. A row without a time is no removal of it."""
    if op != DELETE or at is None or not removals:
        return False
    return any(t - SKEW_S <= at <= t + LATE_S for t in removals.get(target.rstrip("/").lower(), ()))
