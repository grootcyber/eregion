"""What a human sees of a probation (LEV5, #1655; docs/design/levee-probation.md §6, §11): its line in
`glorfindel list`, its tile in the console's `/api/state`, and the card `probation_started` filed when it begins.

A probation is the VM back in service after a quarantine, under watch (glorfindel/probation.py holds its state;
LEV4 its ports rule, its reisolation and its end). Here only what is said of it, read from that state — nothing
here writes the state, lifts, or isolates. Every line in English (the console and the CLI's words); what comes
from the cloud is escaped by whoever draws it.
"""
from __future__ import annotations

import logging

from glorfindel import probation

STARTED_TYPE = "probation_started"


def _vm(resource_id: str) -> str:
    return str(resource_id or "").rstrip("/").rsplit("/", 1)[-1]


def _group_and_name(resource_id: str) -> str:
    try:
        return probation.group_and_name(resource_id)
    except Exception:                                        # noqa: BLE001 — the name alone, then
        return _vm(resource_id)


def what_next(state: dict | None, resource_id: str = "") -> str:
    """What suspends or ends this probation, in a few words — by its status (§6.3, §6.4, §6.5)."""
    if not state:
        return ""
    end = f"`glorfindel probation end {_group_and_name(resource_id or str(state.get('resource_id') or ''))}`"
    status = str(state.get("status") or "")
    if status == probation.UNREADABLE:
        return "held as in probation: any detection on the VM reisolates it"
    if status == "pending":
        return "the lift not confirmed: read as a probation, any detection on the VM reisolates it"
    if status == "suspended":
        return f"the VM is in quarantine again: it never ends by its clock — {end} ends it"
    if status == "ending":
        return "its ports rule being taken off: the next pass of the watch tries again"
    if status == "abandoned":
        return "nothing left to end"
    return f"any detection on the VM reisolates it at once; it ends at its clock, or by {end}"


def line(resource_id: str) -> str:
    """One line for `glorfindel list`: « PROBATION · until HH:MM UTC (date) · its ports rule · what suspends or
    ends it ». "" when the VM has no probation."""
    try:
        state = probation.load(resource_id)
    except Exception:                                        # noqa: BLE001 — unreadable is a probation (SEC3)
        state = {"resource_id": resource_id, "status": probation.UNREADABLE}
    if not state:
        return ""
    return f"{probation.said(state)} · {what_next(state, resource_id)}"


def ids() -> list[str]:
    """The VMs a probation state is recorded for (their ids as written), so that a VM lifted into probation is
    still listed once it is no longer isolated."""
    try:
        states, _ = probation.recorded()
    except Exception:                                        # noqa: BLE001 — nothing listed more
        return []
    return sorted({str(s.get("resource_id") or "").rstrip("/") for s in states if s.get("resource_id")})


def view(resource_id: str) -> dict | None:
    """The tile's state of a VM in probation, for `/api/state` ({"type": "probation", …}); None without one."""
    try:
        state = probation.load(resource_id)
    except Exception:                                        # noqa: BLE001
        state = {"resource_id": resource_id, "status": probation.UNREADABLE}
    if not state:
        return None
    return {"type": "probation", "status": str(state.get("status") or ""), "said": probation.said(state),
            "until": str(state.get("ends_at") or ""), "since": str(state.get("started_at") or ""),
            "reisolations": int(state.get("reisolations") or 0), "next": what_next(state, resource_id),
            "ports": probation.ports_said(state)}


def started(resource_id: str, state: dict | None, by: str) -> None:
    """The card `probation_started` (§3.1, case 8): the VM back in service under watch, until when, what reisolates
    it, its ports rule, the original disks — information, closed at once. Never raises: the lift stands."""
    if not isinstance(state, dict) or state.get("status") != "active":
        return
    try:
        from glorfindel import escalations
        end = str(state.get("ends_at") or "")
        until = f"{end[11:16]} UTC ({end[:10]})" if len(end) >= 16 else "its end"
        disks = ", ".join(str(d) for d in state.get("original_disks") or []) or "none recorded"
        who = "by the watch" if by == "watch" else f"lifted by {by}"
        target = _group_and_name(resource_id)
        card = escalations.record(
            signal_id=f"probation-start:{str(resource_id).lower()}:{state.get('started_at') or ''}",
            resource_id=resource_id, action="", escalation_type=STARTED_TYPE, severity="low",
            reason=(f"Lifted into probation ({who}): the VM is back in service, under watch until {until}. Any "
                    f"detection on it reisolates it at once. {probation.ports_said(state)[:300]}. The original disks "
                    f"of the incident stay for the investigation: {disks}."),
            suggested_steps=[f"Extend it: glorfindel probation extend {target} --hours <n>",
                             f"End it before its clock: glorfindel probation end {target}",
                             "Investigate the original disks (never written nor deleted by Glorfindel)."])
        escalations.resolve(card, note="the probation began: information only")
    except Exception as exc:                                 # noqa: BLE001 — the lift stands, said in the log
        logging.getLogger(__name__).warning("probation_started card not filed for %s: %s", resource_id, exc)
