"""The console's judging gestures (observation, docs/observation.md) — out of api.py (its ceiling, WCH1): a verdict
and why a « wrong » (VRD1), a verdict proposed on an exercise confirmed or refused (VP1), the Skip (JUG6, #1304), and
the answer to an exception of the gate proposed after three false alarms (PRT3, #1308).
Each writes the cards' store of this host, as the CLI and the bot do (glorfindel/escalations.py); none writes in Azure.
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.post("/api/escalations/{esc_id}/verdict")
async def set_verdict(esc_id: str, body: dict) -> dict:
    """The operator's judgement of a card: right / wrong / unsure (observation), and why a « wrong » (VRD1)."""
    from glorfindel import escalations as esc_module, verdict_cause
    try:
        e = esc_module.set_verdict(esc_id, *verdict_cause.asked(body))
    except (KeyError, ValueError) as exc:
        return {"error": str(exc).strip("'")}
    return {"ok": True, "verdict": e["verdict"], **({"cause": c} if (c := verdict_cause.of(e)) else {})}


@router.post("/api/escalations/{esc_id}/proposed/confirm")
async def confirm_proposed(esc_id: str, body: dict) -> dict:
    """VP1 (#615): the verdict proposed on an expected exercise card, confirmed — it becomes the
    operator's verdict (``escalations.confirm_proposed``). Never on a card without a proposal."""
    from glorfindel import escalations as esc_module
    try:
        e = esc_module.confirm_proposed(esc_id, str((body or {}).get("note", ""))[:300])
    except (KeyError, ValueError) as exc:
        return {"error": str(exc).strip("'")}
    return {"ok": True, "verdict": e["verdict"]}


@router.post("/api/escalations/{esc_id}/proposed/refuse")
async def refuse_proposed(esc_id: str, body: dict) -> dict:
    """VP1: the verdict proposed refused — gone, never proposed again; the card stays to judge."""
    from glorfindel import escalations as esc_module
    try:
        esc_module.refuse_proposed(esc_id, str((body or {}).get("note", ""))[:300])
    except (KeyError, ValueError) as exc:
        return {"error": str(exc).strip("'")}
    return {"ok": True}


@router.post("/api/escalations/{esc_id}/exception")
async def answer_exception(esc_id: str, body: dict) -> dict:
    """PRT3: the exception proposed on a card accepted or refused (``escalations.answer_exception``) — only the
    answer is written; the watch takes it at its next pass and writes the exception in its own state."""
    from glorfindel import escalations as esc_module
    answer = str((body or {}).get("answer", ""))
    if answer not in ("accept", "refuse"):
        return {"error": "answer must be accept or refuse"}
    try:
        e = esc_module.answer_exception(esc_id, answer == "accept", str((body or {}).get("note", ""))[:300])
    except (KeyError, ValueError) as exc:
        return {"error": str(exc).strip("'")}
    return {"ok": True, "answer": e["gate_exception"]["answer"]}


@router.post("/api/escalations/{esc_id}/skip")
async def skip(esc_id: str, body: dict) -> dict:
    """JUG6: a card the operator will not judge — acknowledged, out of TO JUDGE, never a verdict
    (``escalations.skip``). Refused on a card judged already, or one that carries no decision."""
    from glorfindel import escalations as esc_module
    try:
        e = esc_module.skip(esc_id, str((body or {}).get("note", ""))[:300])
    except (KeyError, ValueError) as exc:
        return {"error": str(exc).strip("'")}
    return {"ok": True, "skipped": e[esc_module.SKIPPED_FIELD]["at"]}
