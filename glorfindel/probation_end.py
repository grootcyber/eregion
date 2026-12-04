"""The probation's end (LEV4, #690; docs/design/levee-probation.md §6.4, §7.5): the watch's pass, and a human's
gesture (`glorfindel probation end`).

At ``ends_at``, the watch takes the ports rule off each of its placements, reads it gone, then clears the state
(glorfindel/probation.py, ``end``): a card `probation_ended` says it, closes itself, and recalls the
investigation of the original disks — a weekly persistence escapes a probation of a day. A removal that fails
keeps the state ``ending``: the next pass tries again, never a rule left named nowhere (LV5). Under the VM's
lock, as every write of the VM. Never in dry run.

Ending is no lift: the VM is in service already. A suspended probation (reisolated, §6.5) does not end by its
clock — only by the human's gesture.
"""
from __future__ import annotations

import logging

from glorfindel import probation

ENDED_TYPE = "probation_ended"


def _vm_name(resource_id: str) -> str:
    return str(resource_id or "").rstrip("/").rsplit("/", 1)[-1]


def end_one(connector, resource_id: str, *, by: str, now=None) -> dict:
    """One probation ended, under the VM's lock — the card `probation_ended` filed when it is (closed at
    once). {"status": "ended" | "partial" | "none" | "unreadable" | "dry_run", "removed", "failed"}.
    Raises TimeoutError when the VM's lock is not had (another write runs): the next pass tries again."""
    from glorfindel.response.locks import _vm_lock, writer_wait_s
    with _vm_lock(_vm_name(resource_id), timeout=writer_wait_s()):
        out = probation.end(connector, resource_id, by=by, now=now)
    if out.get("status") == "ended":
        _card(resource_id, out, by)
    return out


def _card(resource_id: str, out: dict, by: str) -> None:
    """The card `probation_ended`: what was taken off, the original disks to investigate — closed at once
    (information). Never raises: the end stands."""
    try:
        from glorfindel import escalations
        disks = ", ".join(out.get("original_disks") or []) or "none recorded"
        removed = ", ".join(out.get("removed") or []) or "no ports rule was placed"
        who = "at its end" if by == "watch" else f"ended by {by}"
        card = escalations.record(
            signal_id=f"probation-end:{resource_id.lower()}", resource_id=resource_id, action="",
            escalation_type=ENDED_TYPE, severity="low",
            reason=(f"Probation over ({who}): the administration ports rule taken off ({removed}). The original "
                    f"disks of the incident remain to investigate: {disks} — a persistence that waits longer than "
                    "the probation escapes it."),
            suggested_steps=["Investigate the original disks (never written nor deleted by Glorfindel).",
                             "Delete them once the investigation is done, by hand."])
        escalations.resolve(card, note="the probation ended: information only")
    except Exception as exc:                                 # noqa: BLE001 — the end stands, said in the log
        logging.getLogger(__name__).warning("probation_ended card not filed for %s: %s", resource_id, exc)


def end_pass(connector, *, now=None) -> list[dict]:
    """The watch's pass: every probation due (``ends_at`` past, or its end begun) ended. One line per VM:
    {"vm", "outcome", "detail"}. Never raises: what fails is said, and tried again at the next pass."""
    report: list[dict] = []
    if getattr(connector, "dry_run", False):
        return report
    for state in probation.due(now):
        rid = str(state.get("resource_id") or "")
        try:
            out = end_one(connector, rid, by="watch", now=now)
        except Exception as exc:                             # noqa: BLE001 — the next pass tries again
            report.append({"vm": _vm_name(rid), "outcome": "failed", "detail": str(exc)[:200]})
            continue
        detail = "; ".join(out.get("failed") or []) or ", ".join(out.get("removed") or []) or "no rule placed"
        report.append({"vm": _vm_name(rid), "outcome": out.get("status", "?"), "detail": detail[:300]})
    return report
