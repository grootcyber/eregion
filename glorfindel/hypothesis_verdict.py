"""The verdict per hypothesis, and the acceptance of a lesson of the client's layer (ENQ6a, #1312;
`docs/design/enquete-raisonnee.md` §8.2, Q6 of 23/11, §3.4) — the store's two gestures, out of
glorfindel/escalations.py.

**The same path as a card's verdict**: the cards' store of this host (`escalations._STORE`), read, changed and
rewritten whole under its lock — written by the console, the bot and the CLI as `set_verdict` is; **never a
write to Azure**, never a request signed. The watch reads them at its housekeeping and reports them in the base
(`glorfindel/enquiry/apprentissage.py`, `du_carte`).

- **A verdict on a hypothesis** (`set_hypothesis_verdict`): right, wrong or unsure — the observation's three
  words — on one hypothesis the card's enquiry shows (`enquete.hypotheses`), kept in the card's own field
  (`hypothesis_verdicts`), never in `verdict`: the card's verdict, its report, its acknowledgement, the
  memory's precedents and what the model is given stay as they were. Right: the hypothesis was right on this
  cycle; wrong: it misled; unsure: said, taught nothing. Given again, the last word is the hypothesis's.
- **A lesson accepted** (`accept_lesson`): on a card of `escalations.LESSON_TYPE`, pending, its deadline in
  days (1 to `relache.JOURS_MAX`) — the lesson in force on its one VM, its one rule, its one hypothesis until
  then, the card acknowledged. Acknowledged without it, the lesson is left: nothing relaxes.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from glorfindel import escalations

FIELD = "hypothesis_verdicts"
VERDICTS = escalations.VERDICTS
NOTE_MAX = 300


def hypotheses_of(card: dict) -> list[str]:
    """The ids of the hypotheses the card's enquiry shows — the only ones a verdict may be given on. DOS12b (#2074):
    read only from a list (the watch writes one, `enquiry/decision.py`); anything else — a line written by hand, a
    number, a string — shows none, never an error that would take TO JUDGE down for every card."""
    q = card.get("enquete") if isinstance(card, dict) and isinstance(card.get("enquete"), dict) else {}
    hyps = q.get("hypotheses")
    if not isinstance(hyps, list):
        return []
    return [str(h["id"])[:60] for h in hyps if isinstance(h, dict) and h.get("id")]


def of(card: dict) -> dict[str, dict]:
    """The verdicts per hypothesis a card carries, read again: only on a hypothesis it shows, only one of
    the three words — anything else (a line written by hand) is not read."""
    given = card.get(FIELD) if isinstance(card, dict) and isinstance(card.get(FIELD), dict) else {}
    shown = set(hypotheses_of(card))
    return {hid: dict(v) for hid, v in given.items()
            if hid in shown and isinstance(v, dict) and v.get("verdict") in VERDICTS}


@escalations._locked
def set_hypothesis_verdict(escalation_id: str, hypothese: str, verdict: str, note: str = "") -> dict:
    """The operator's verdict on one hypothesis of a card (the module's docstring). ValueError: an unknown
    verdict, a hypothesis the card does not show, a prefix too short or ambiguous; KeyError: no card. The card."""
    if verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {', '.join(VERDICTS)}")
    lines, i, e = escalations._one_card(escalation_id)
    hid = str(hypothese or "")
    if hid not in hypotheses_of(e):
        raise ValueError(f"the card shows no hypothesis {hid[:60]!r}")
    given = e.get(FIELD) if isinstance(e.get(FIELD), dict) else {}
    given[hid] = {"verdict": verdict, "at": datetime.now(timezone.utc).isoformat(), "note": str(note or "")[:NOTE_MAX]}
    e[FIELD] = given
    lines[i] = json.dumps(e, default=str)
    escalations._write_lines(lines)
    return e


@escalations._locked
def accept_lesson(escalation_id: str, jours: int, note: str = "") -> dict:
    """The lesson a card of the client's layer proposes, accepted until `jours` days from now (the module's
    docstring). ValueError: not such a card, accepted or left already, a deadline outside its bounds. The card."""
    from glorfindel.enquiry import relache
    if isinstance(jours, bool) or not isinstance(jours, int) or not 1 <= jours <= relache.JOURS_MAX:
        raise ValueError(f"the deadline is 1 to {relache.JOURS_MAX} days")
    lines, i, e = escalations._one_card(escalation_id)
    lecon = e.get("lecon")
    if e.get("escalation_type") != escalations.LESSON_TYPE or not isinstance(lecon, dict):
        raise ValueError("the card proposes no lesson")
    if lecon.get("acceptee") or e.get("status") != "pending":
        raise ValueError("the lesson was accepted or left already")
    if not relache.etroite(lecon):
        raise ValueError("the lesson is broader than its object: one VM, one rule, one hypothesis")
    now = datetime.now(timezone.utc)
    lecon["acceptee"] = {"at": now.isoformat(), "echeance": (now + timedelta(days=jours)).isoformat(),
                         "jours": jours, "note": str(note or "")[:NOTE_MAX]}
    e["status"], e["resolved_at"] = "resolved", now.isoformat()
    lines[i] = json.dumps(e, default=str)
    escalations._write_lines(lines)
    return e
