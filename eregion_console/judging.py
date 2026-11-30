"""The console's judging gestures (observation, docs/observation.md) — out of api.py (its ceiling, WCH1): a verdict
and why a « wrong » (VRD1), a verdict proposed on an exercise confirmed or refused (VP1), the Skip (JUG6, #1304), a
verdict on a hypothesis and a lesson of the client's layer accepted (ENQ6a, #1312) — and what the enquiry's base
learned, read only —, and the answer to an exception of the gate proposed after three false alarms (PRT3, #1308).
Each gesture writes the cards' store of this host, as the CLI and the bot do (glorfindel/escalations.py); none
writes in Azure.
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


# ENQ6a (#1312; docs/design/enquete-raisonnee.md §8.2, §3.4): a verdict on a hypothesis of a card's enquiry, and a
# lesson of the client's layer accepted — the same path as a card's verdict (glorfindel/hypothesis_verdict.py), never
# a write to Azure; and what the base learned, read only (glorfindel/enquiry/apprentissage.py): the human's alone.

@router.post("/api/escalations/{esc_id}/hypotheses/{hypothese}/verdict")
async def set_hypothesis_verdict(esc_id: str, hypothese: str, body: dict) -> dict:
    """The operator's verdict on one hypothesis of the card (right / wrong / unsure)."""
    from glorfindel import hypothesis_verdict
    try:
        e = hypothesis_verdict.set_hypothesis_verdict(esc_id, hypothese, str((body or {}).get("verdict", "")),
                                                      str((body or {}).get("note", ""))[:300])
    except (KeyError, ValueError) as exc:
        return {"error": str(exc).strip("'")}
    return {"ok": True, "hypothese": hypothese, "verdict": hypothesis_verdict.of(e)[hypothese]["verdict"]}


@router.post("/api/escalations/{esc_id}/lesson/accept")
async def accept_lesson(esc_id: str, body: dict) -> dict:
    """A lesson that relaxes, proper to this environment, accepted until its deadline (in days)."""
    from glorfindel import hypothesis_verdict
    jours = (body or {}).get("jours")
    try:
        e = hypothesis_verdict.accept_lesson(esc_id, jours if isinstance(jours, int) else -1,
                                             str((body or {}).get("note", ""))[:300])
    except (KeyError, ValueError) as exc:
        return {"error": str(exc).strip("'")}
    return {"ok": True, "echeance": e["lecon"]["acceptee"]["echeance"]}


@router.get("/api/enquiry/learned")
async def learned() -> dict:
    """What the base learned, the lessons that relax proposed by their two paths, the client's layer in force —
    read only, for the human: the model is shown the seed (ENQ6b brings the rest, after its run)."""
    from glorfindel.enquiry import apprentissage
    try:
        return apprentissage.vue_humaine()
    except Exception as exc:              # an unreadable store: said, never an empty base
        return {"error": f"the enquiry's base cannot be read ({type(exc).__name__})"}


# CAL1 (#1323; docs/observation.md, « Le seuil appris »): the confidence threshold learned per action, read only,
# and a lowering the calibration holds accepted on its card — the same path as a card's verdict
# (glorfindel/learned_threshold.py), never a write to Azure. Raising applies alone, in decide; never here.

@router.get("/api/thresholds")
async def thresholds() -> dict:
    """Each action's threshold as the gate applies it, its target, its minimal count, its bands — read only."""
    from glorfindel import learned_threshold
    try:
        return learned_threshold.state()
    except Exception as exc:              # never an empty state: said
        return {"error": f"the learned threshold cannot be read ({type(exc).__name__})"}


@router.post("/api/escalations/{esc_id}/threshold/accept")
async def accept_threshold(esc_id: str, body: dict) -> dict:
    """A lower threshold the calibration holds for one action, accepted — held again to the table, the base and
    the floor."""
    from glorfindel import learned_threshold
    try:
        e = learned_threshold.accept(esc_id, str((body or {}).get("note", ""))[:300])
    except (KeyError, ValueError) as exc:
        return {"error": str(exc).strip("'")}
    return {"ok": True, "action": e["threshold"]["action"], "vers": e["threshold"]["vers"]}
