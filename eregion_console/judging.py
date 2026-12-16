"""The console's gestures on Glorfindel's local state (observation, docs/observation.md) — out of api.py (its ceiling,
WCH1): a verdict and why a « wrong » (VRD1), a verdict proposed on an exercise confirmed or refused (VP1), the Skip
(JUG6, #1304), a verdict on a hypothesis and a lesson of the client's layer accepted (ENQ6a, #1312) — and what the
enquiry's base learned, read only —, the answer to an exception of the gate proposed after three false alarms (PRT3,
#1308), a lower threshold accepted (CAL1), the card acknowledged, the check of an identity or a door asked (IR1a,
LEV5), a proposed rule approved or rejected.

**The console asks, the watch writes** (FS1i, #1770): the console mounts ``~/.glorfindel`` read-only. Each gesture is a
request of the local state (eregion_core/state_queue.py), signed by the console's key and deposited in
``runs/console/queue/``; the route answers at once with its id (``pending``), the page follows its receipt
(``_settled``, ``GET /api/queue/<id>``) and reads there what the route answered before — or the watch's refusal, with
its reason. The queue off (``EREGION_ACTION_QUEUE=0``): refused, as every gesture (FS1e, ``QUEUE_OFF``). None writes
in Azure.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter

router = APIRouter()


def _note(body) -> str:
    return str((body or {}).get("note", ""))[:300]


def _ack(body) -> bool:
    """FS1i r1: the card acknowledged in the judgement's own request — the page's one click, as the bot's — never a
    second request: a batch of verdicts asks one request a card. Only a JSON ``true``; anything else, not asked."""
    return (body or {}).get("ack") is True


async def ask(op: str, args: dict) -> dict:
    """The gesture deposited as a request of the local state, never awaited (FS1c): ``pending`` and its id — or
    the error that kept it from being asked (the queue off, the key, the write), said."""
    from eregion_console import api
    from eregion_core import state_queue
    by = {"via": "console-token", "session": api._SESSION_TAG.get()}
    asked = await api._gesture(state_queue.deposit, "console", op, args, by=by, root=api._RUNS)
    if "error" in asked:
        return {"via": "queue", "request": "", **asked}
    return {"via": "queue", "request": asked["request"], "state": "deposited", "pending": True,
            "follow": f"/api/queue/{asked['request']}", "op": op}


@router.post("/api/escalations/{esc_id}/verdict")
async def set_verdict(esc_id: str, body: dict) -> dict:
    """The operator's judgement of a card: right / wrong / unsure (observation), and why a « wrong » (VRD1)."""
    from glorfindel import verdict_cause
    verdict, note, cause = verdict_cause.asked(body)
    return await ask("verdict", {"card": esc_id, "verdict": verdict[:200], "note": note[:300], "cause": cause[:200],
                                 "ack": _ack(body)})


@router.post("/api/escalations/{esc_id}/proposed/confirm")
async def confirm_proposed(esc_id: str, body: dict) -> dict:
    """VP1 (#615): the verdict proposed on an expected exercise card, confirmed — it becomes the
    operator's verdict (``escalations.confirm_proposed``). Never on a card without a proposal."""
    return await ask("confirm_proposed", {"card": esc_id, "note": _note(body), "ack": _ack(body)})


@router.post("/api/escalations/{esc_id}/proposed/refuse")
async def refuse_proposed(esc_id: str, body: dict) -> dict:
    """VP1: the verdict proposed refused — gone, never proposed again; the card stays to judge."""
    return await ask("refuse_proposed", {"card": esc_id, "note": _note(body)})


@router.post("/api/escalations/{esc_id}/exception")
async def answer_exception(esc_id: str, body: dict) -> dict:
    """PRT3: the exception proposed on a card accepted or refused (``escalations.answer_exception``) — only the
    answer is written; the watch takes it at its next pass and writes the exception in its own state."""
    answer = str((body or {}).get("answer", ""))
    if answer not in ("accept", "refuse"):
        return {"error": "answer must be accept or refuse"}
    return await ask("exception", {"card": esc_id, "answer": answer, "note": _note(body)})


@router.post("/api/escalations/{esc_id}/skip")
async def skip(esc_id: str, body: dict) -> dict:
    """JUG6: a card the operator will not judge — acknowledged, out of TO JUDGE, never a verdict
    (``escalations.skip``). Refused on a card judged already, or one that carries no decision."""
    return await ask("skip", {"card": esc_id, "note": _note(body)})     # it acknowledges the card itself (FS1i r2)


@router.post("/api/action/ack/{esc_id}")
async def ack(esc_id: str) -> dict:
    """The card acknowledged (``escalations.resolve``). IR1ce: its identity requests withdrawn by the page's next
    read of the state (``identity_requests.settle``), once the watch has resolved it."""
    return await ask("ack", {"card": esc_id})


@router.post("/api/identity/verify/{esc_id}")
async def identity_verify(esc_id: str) -> dict:
    """« Verify » on an identity card (IR1a): the request written on the card, by the watch — which reads Graph,
    read only, and notes held, not held or unreadable on the card's thread (`identity_checks`). The console never
    reads Graph itself (it holds no right on Entra ID), and writes nothing on Azure: a button the read-only mode
    leaves on."""
    return await ask("identity_check", {"card": esc_id})


@router.post("/api/action/approve-rule/{proposal_id}")
async def approve_rule(proposal_id: str) -> dict:
    """Approve a proposed rule: written by the watch to the client's layer (P1, ~/.glorfindel/client_rules.yaml), the
    shipped base read to resolve its asset. Its receipt says where it went, as the CLI does."""
    return await ask("approve_rule", {"proposal": proposal_id})


@router.post("/api/action/reject-rule/{proposal_id}")
async def reject_rule(proposal_id: str) -> dict:
    """Reject a proposed detection rule without adding it to detection_rules.yaml."""
    return await ask("reject_rule", {"proposal": proposal_id})


# ENQ6a (#1312; docs/design/enquete-raisonnee.md §8.2, §3.4): a verdict on a hypothesis of a card's enquiry, and a
# lesson of the client's layer accepted — the same path as a card's verdict (glorfindel/hypothesis_verdict.py), never
# a write to Azure; and what the base learned, read only (glorfindel/enquiry/apprentissage.py): the human's alone.

@router.post("/api/escalations/{esc_id}/hypotheses/{hypothese}/verdict")
async def set_hypothesis_verdict(esc_id: str, hypothese: str, body: dict) -> dict:
    """The operator's verdict on one hypothesis of the card (right / wrong / unsure)."""
    return await ask("hypothesis", {"card": esc_id, "hypothese": hypothese[:200],
                                    "verdict": str((body or {}).get("verdict", ""))[:200], "note": _note(body)})


@router.post("/api/escalations/{esc_id}/lesson/accept")
async def accept_lesson(esc_id: str, body: dict) -> dict:
    """A lesson that relaxes, proper to this environment, accepted until its deadline (in days)."""
    jours = (body or {}).get("jours")
    return await ask("lesson", {"card": esc_id, "jours": jours if isinstance(jours, int) and not isinstance(
        jours, bool) else -1, "note": _note(body)})


@router.get("/api/enquiry/learned")
async def learned() -> dict:
    """What the base learned, the lessons that relax proposed by their two paths, the client's layer in force —
    read only, for the human: the model is shown the seed (ENQ6b brings the rest, after its run)."""
    from glorfindel.enquiry import apprentissage
    try:
        return await asyncio.to_thread(apprentissage.vue_humaine)     # SEC-M r2: off the loop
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
        return await asyncio.to_thread(learned_threshold.state)     # SEC-M r2: off the loop
    except Exception as exc:              # never an empty state: said
        return {"error": f"the learned threshold cannot be read ({type(exc).__name__})"}


@router.post("/api/escalations/{esc_id}/threshold/accept")
async def accept_threshold(esc_id: str, body: dict) -> dict:
    """A lower threshold the calibration holds for one action, accepted — held again to the table, the base and
    the floor, by the watch."""
    return await ask("threshold", {"card": esc_id, "note": _note(body)})
