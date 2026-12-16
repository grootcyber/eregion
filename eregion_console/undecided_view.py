"""UND2 (#2044; Jonathan 16/12, on a mockup, « Un doublon jugé seul »): the card a duplicate followed, said beside it.

The watch writes on a card `undecided_detection` the decision whose dedup's window held its latest duplicate
(`dedup_of`, UND1: glorfindel/card_rows.py): its signal, its time, its action, whether it ran, its address. Not the
card that decision wrote: a decision without an action writes none, and a card folded into an earlier one keeps that
one's signal. Here, from the cards of the store, each card `undecided_detection` that carries `dedup_of` gets
`dedup_card`, the card of that decision:

    id        its id: the console opens it where the page holds it (« ▸ its card »)
    verdict   its verdict, when it was judged — said beside the link, or in its place once out of the page
    status    its status (pending, resolved…)

Found by its signal: a card of the store whose `signal_id` is the decision's, that is not this card, and is no
`undecided_detection` (a duplicate's card carries the signal of the detection it held, never the decision's). Several
(a card resolved, then a new one for the same signal): the one with the decision's action, else the latest of the
file. None when no card carries the signal: the console says « its card: not found », never a link.

Every card gets the field (None where nothing is said): a store's card that carried `dedup_card` itself is never
read — the field is the console's. Display only: nothing here is written, judged, or read by a guard; out of
`eregion_console/api.py`, which holds its ceiling (WCH1).
"""
from __future__ import annotations

FIELD = "dedup_card"
UNDECIDED = "undecided_detection"


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _of(card) -> dict | None:
    """The decision a card `undecided_detection` followed (`dedup_of`), None on any other card."""
    if not isinstance(card, dict) or card.get("escalation_type") != UNDECIDED:
        return None
    d = card.get("dedup_of")
    return d if isinstance(d, dict) and _text(d.get("signal_id")) else None


def index(store: list[dict]) -> dict[str, list[dict]]:
    """The store's decided cards by signal, in file order — the cards `undecided_detection` left out."""
    out: dict[str, list[dict]] = {}
    for e in store:
        if not isinstance(e, dict) or e.get("escalation_type") == UNDECIDED:
            continue
        sid = _text(e.get("signal_id"))
        if sid and _text(e.get("id")):
            out.setdefault(sid, []).append(e)
    return out


def decided(card: dict, by: dict[str, list[dict]]) -> dict | None:
    """`dedup_card` of one card, from the store's `index`."""
    d = _of(card)
    if d is None:
        return None
    own = _text(card.get("id"))
    found = [e for e in by.get(_text(d.get("signal_id")), []) if _text(e.get("id")) != own]
    if not found:
        return None
    action = _text(d.get("action"))
    same = [e for e in found if action and _text(e.get("action")) == action]
    e = (same or found)[-1]
    verdict = _text(e.get("verdict"))
    return {"id": _text(e.get("id")), "verdict": verdict or None, "status": _text(e.get("status")) or None}


def store_once(cards: list[dict]) -> list[dict]:
    """The store, read once for both views of /api/state and To judge (JUG12, UND2's relecture): only when a card
    carries `who` (JUG8's `who_seen`) or `dedup_of` (this `dedup_card`), passed to both; [] when none does — neither
    then reads it."""
    from eregion_console import who_view
    if not any(_of(c) is not None or who_view._who(c) is not None for c in cards):
        return []
    from glorfindel import escalations
    return escalations.all_escalations()


def with_decided(cards: list[dict], store: list[dict] | None = None) -> list[dict]:
    """Each card with its `dedup_card` (None where nothing is said), from every card of the store — read only when a
    card carries `dedup_of` (/api/state asks every few seconds)."""
    if not any(_of(c) is not None for c in cards):
        return [{**c, FIELD: None} if isinstance(c, dict) else c for c in cards]
    if store is None:
        from glorfindel import escalations
        store = escalations.all_escalations()
    by = index(store)
    return [{**c, FIELD: decided(c, by)} if isinstance(c, dict) else c for c in cards]
