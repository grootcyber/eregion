"""REP1 (#2136; Jonathan's decision of 21/12, « la reprise finit la levée »): the resume of a lift cut midway.

Before every lift (the watch's, a human's), the probation is prepared ``pending`` (``release_precondition.
_before_release``, ``human_lift.prepare``), its ports rule placed when administration ports are exposed. A lift
that says ``release_partial`` leaves it ``pending``: nothing confirms it (``after_release``, ``human_lift.after``
read ``released`` only). The resume — the same gesture again, its cause fixed — finds no rule of ours left:
``gestures.release_needed`` clears the state and the gesture said « nothing to release », the probation left
``pending`` for ever (``probation.due`` reads ``active`` and ``ending`` only), its ports rule never taken off.

Now the resume finishes what a lift done would have: the probation turns ``active``, its 24 h counted from the
resume, then ends at its clock and takes its ports rule off as usual; the cards that held the lift close; the
VM keeps its watch. By the same code as a lift done (``release_precondition.settle``), never a copy. Only when
the resume PROVED the lift done (``release_needed`` False): a read refused or the config unreadable
(``ReleaseRefused``) raise before, and the probation stays ``pending``. A probation ``active``, ``ending``,
``suspended`` or unreadable: untouched. Never raises: the resume stands, said.
"""
from __future__ import annotations

import logging
from datetime import datetime

log = logging.getLogger(__name__)

RESUMED = "the lift was already done (a partial lift resumed): its probation, prepared before it, now begins"
# REP1, the review r1 (3): the watch's lift on a verdict that prepares none — it may have taken a rule left off
# itself, or found none: what it knows is the probation found pending, never « the lift was already done »
FOUND = "a probation an earlier lift prepared, found still prepared: this lift done, it now begins"
# REP1, the review r1 (2): its confirmation failed (a disk full) — the lift done, the probation still prepared
UNCONFIRMED = ("the lift was already done (a partial lift resumed): its probation, prepared before it, not confirmed "
               "— it stays prepared")


def pending(resource_id: str) -> dict | None:
    """The VM's probation when it is ``pending`` (prepared, its lift never confirmed), else None — an unreadable
    state is never « pending » (SEC3: read as a probation, never confirmed blind). Never raises."""
    from glorfindel import probation
    try:
        state = probation.load(resource_id)
    except Exception:                                        # noqa: BLE001 — unread: nothing to finish
        return None
    return state if isinstance(state, dict) and state.get("status") == "pending" else None


def finish(resource_id: str, by: str, record=None, now: datetime | None = None) -> dict:
    """After a resume that found nothing to release (its state cleared), a probation ``pending``: finished as a
    lift done — B3a's facts forgotten (``gestures.released``), the cards that held it closed and the probation
    confirmed (``release_precondition.settle``), the lift traced as a release (``record``: the CLI's manual
    action). ``{}`` when nothing is pending; else the outcome, ``released``, with ``lines`` for a human — its
    probation's confirmation failed, the lift said done and the probation still prepared (``UNCONFIRMED``)."""
    state = pending(resource_id)
    if state is None:
        return {}
    from glorfindel import probation
    from glorfindel.gestures import released
    from glorfindel.release_precondition import settle
    released(resource_id)
    said: list[str] = []
    verdict = {**(state.get("verdict") or {}), "kind": "probation", "incident": state.get("incident") or {}}
    active = settle(resource_id, verdict, {"signal_id": f"the resume of the lift ({by})"}, by, said.append, now=now,
                    why="the resume found this isolation lifted; this card's hold no longer applies.")
    out = {"status": "released", "resource_id": resource_id, "resumed": RESUMED if active else UNCONFIRMED,
           "probation": probation.said(active) if active else "", **({"said": said} if said else {})}
    out["lines"] = [out["resumed"], *([out["probation"]] if out["probation"] else []), *said]
    log.info("lift of %s resumed by %s: %s", resource_id, by, "; ".join(out["lines"]))
    if record is not None:
        try:
            record("release_isolation", resource_id, {k: v for k, v in out.items() if k != "lines"})
        except Exception as exc:                             # noqa: BLE001 — the resume stands, said
            log.warning("the resume of the lift of %s not recorded: %s", resource_id, exc)
    return out
