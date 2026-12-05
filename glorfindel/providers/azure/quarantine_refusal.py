"""A quarantine refused to a NIC (an Azure Policy, a right the permissions read can't see): told to the readiness
gate (S7), read again at a put-back of the isolation that met it (ISO34), and said not tried again while that
isolation holds, the date of the last try kept (ISO36). Moved out of quarantine.py by ISO36, nothing of ISO34
changed in it.
"""
from __future__ import annotations

# ISO36: what a put-back, or an isolation asked again while one stands, says of a refusal it only read again.
NOT_RETRIED_NOTE = ("Glorfindel's quarantine NSG not tried again while this isolation holds (refused earlier, "
                    "the isolation keeps its rules as placed; an isolation after the release tries it again): ")


def _remember_quarantine_outcome(resource_id: str, refused: list, placements: list) -> None:
    """Tell the readiness gate what the isolation met (sixth review, S7): a quarantine
    swap refused at execution — an Azure Policy, a right the permissions read can't see —
    becomes a reserve of the VM; an isolation that put the quarantine on every NIC clears
    it. ISO36: a refusal only read again (`quarantine_not_retried`, nothing tried) keeps the
    date of the last try. Best effort: never in the way of an isolation."""
    try:
        from glorfindel import readiness
        if refused:
            tried = any(p.get("quarantine_error") and not p.get("quarantine_not_retried") for p in placements)
            readiness.record_quarantine_refusal(resource_id, refused, tried=tried)
        elif placements and all(p.get("kind") == "quarantine" for p in placements):
            readiness.clear_quarantine_refusal(resource_id)
    except Exception:
        pass


def refused_here(prior: dict | None, t: dict) -> str:
    """ISO34: why this standing isolation's quarantine was refused to this NIC, its rules on an NSG it still has —
    put back, it keeps them, as placed: the quarantine NSG is not rewritten for a VM it does not hold (E8). A release
    begun or left (never put back, `_held_by_an_operation`): an isolation again, the quarantine tried again."""
    nic, prior = (t.get("nic_id") or "").rstrip("/").lower(), prior or {}
    mine = [p for p in prior.get("placements") or [] if (p.get("nic_id") or "").rstrip("/").lower() == nic]
    held = any(prior.get(k) for k in ("partial", "release_failed", "releasing_at"))    # an operation's, not standing
    return "" if held or not t.get("nsg_name") or any(p.get("kind") == "quarantine" for p in mine) else next(
        (str(p["quarantine_error"]) for p in mine if p.get("quarantine_error")), "")


def refusal_noted(error: str, kept: str) -> dict:
    """ISO36: what a placement keeps of its quarantine's refusal — marked `quarantine_not_retried` when it is the
    refusal `refused_here` read again, nothing tried: never said, nor dated, as refused anew."""
    if not error:
        return {}
    return {"quarantine_error": error, **({"quarantine_not_retried": True} if kept and error == kept else {})}


def refusal_said(placements: list) -> dict:
    """The isolation's answer: each refusal, as before (`quarantine_refused`, S7) — ISO36: the NICs whose refusal
    was only read again, said not tried again while the isolation holds (`quarantine_not_retried`, and the note a
    card or a notification carries, `quarantine_note`)."""
    refused = [p["quarantine_error"] for p in placements if p.get("quarantine_error")]
    kept = [str(p.get("nic_id") or "").rstrip("/").rsplit("/", 1)[-1]
            for p in placements if p.get("quarantine_error") and p.get("quarantine_not_retried")]
    return {**({"quarantine_refused": refused} if refused else {}),
            **({"quarantine_not_retried": kept, "quarantine_note": NOT_RETRIED_NOTE + ", ".join(kept)} if kept else {})}
