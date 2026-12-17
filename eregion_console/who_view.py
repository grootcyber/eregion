"""JUG8 (#1977; Jonathan 11/12, on a mockup, « La source en tête »): what the console says beside a card's caller —
the address the operation came from, seen before on this caller's cards, or new.

The watch writes who made an operation of the control plane (`who`, WHO1: glorfindel/caller_who.py); the console
never reads the card's phrase, nor a name to say who it is (`known` is the watch's). Here, from the cards of the
store (those below set apart), each card that carries `who` gets `who_seen`:

    address_cards   the cards of the same caller, from the same address, in the 30 days before this one
    new_address     none of them older than a day: an address on none of this caller's cards of the 30 days, the
                    last 24 hours aside. A token used from elsewhere looks like its owner, and comes in a burst: each
                    card of the burst says « new address », not its first only

The caller's key is the watch's (`caller_who._key`): its object id, else its application, else its name, lower case.
A card's time: its operation's (`who.at`), else when the watch wrote it (`first_seen`); a time without a zone is never
placed (VP1c): a card that cannot be placed says nothing, never a guess.

What never makes an address seen, the safe way (a claim may say more is new, never less):
- an exercise card (`source: exercise`): a window is the injectors' host's claim (H-1);
- a card whose lines name several callers (`several_callers`, AL1d): the caller named is the last line's, perhaps
  not the one the address is of. Its own address is not said either: the card says « several callers », in amber.
- a card judged a real threat (`verdict: right`) or unsure: the address is the attacker's, or may be — a stolen
  token judged so, back a day later from the same address, would be grey again, the card reassuring on the
  attacker's address. Only a card judged a false alarm (`wrong`), or not yet judged, makes its address seen.

A limit, said: a burst is 24 hours. An attacker who stays more than a day on one address, his cards unjudged,
makes it seen on his own later cards. A card judged right (or unsure) no longer counts, that card only: the address
stays seen on a card as long as another card of the same caller and the same address, unjudged or judged wrong,
comes more than a day before it.

`None` for a card without `who`, without a key, without an address, or without a time.

WHO3 (#2063; Jonathan 17/12, on a mockup, « Qui a fait l'exercice », A): each card that carries `who` gets
`who_outside` too — True when an injector made the operation and no exercise window covered it, two facts of the
watch: its `known` is « injector » (one caller named: never with `several_callers`) and the cycle's source is
`real` (WHO2 gives `exercise` only when a window covers it *and* its injector made it), with no `window` on `who`
(a window said, its line says why). An injector's identity used out of its window: « ⚠ outside any window », amber.
None else — an exercise, a window said, a source unreadable (`unknown`) or absent: nothing said, never a guess. The
source is the card's own (`source`, /api/state serves the store's lines), else its line's in the store, by its id
(To judge's cards carry `exercise`, not `source`: glorfindel/escalations.py `to_judge`).

Display only: nothing here is written, judged, or read by a guard; out of `eregion_console/api.py`, which holds its
ceiling (WCH1).
"""
from __future__ import annotations

from datetime import datetime, timedelta

FIELD = "who_seen"
OUTSIDE = "who_outside"            # WHO3
WINDOW = timedelta(days=30)
RECENT = timedelta(hours=24)


def _who(card) -> dict | None:
    w = card.get("who") if isinstance(card, dict) else None
    return w if isinstance(w, dict) else None


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def key(who: dict) -> str:
    """The caller's key, as the watch keys it: its object id, else its application, else its name — lower case."""
    return (_text(who.get("oid")) or _text(who.get("app")) or _text(who.get("name"))).lower()


def _aware(value) -> datetime | None:
    try:
        t = datetime.fromisoformat(_text(value))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def at(card: dict) -> datetime | None:
    """When a card's operation was made (`who.at`), else when the watch wrote it; None when neither can be placed."""
    return _aware((_who(card) or {}).get("at")) or _aware(card.get("first_seen"))


def _placed(card) -> tuple[str, str, datetime] | None:
    """A card's caller, its address and its time — None when one is missing, or its lines name several callers."""
    w = _who(card)
    if w is None or "several_callers" in (w.get("marks") if isinstance(w.get("marks"), list) else []):
        return None
    k, ip, t = key(w), _text(w.get("ip")), at(card)
    return (k, ip, t) if k and ip and t is not None else None


# A verdict that never makes an address seen: the threat was real, or may have been (escalations.VERDICTS).
_NOT_SEEN = ("right", "unsure")


def index(store: list[dict]) -> dict[tuple[str, str], list[tuple[datetime, str]]]:
    """The store's cards by caller and address: their times and ids — the exercises left out, and the cards judged a
    real threat or unsure."""
    out: dict[tuple[str, str], list[tuple[datetime, str]]] = {}
    for e in store:
        if not isinstance(e, dict) or e.get("source") == "exercise":
            continue
        if e.get("verdict") in _NOT_SEEN:
            continue
        p = _placed(e)
        if p is not None:
            out.setdefault((p[0], p[1]), []).append((p[2], str(e.get("id") or "")))
    return out


def seen(card: dict, by: dict) -> dict | None:
    """`who_seen` of one card, from the store's `index`."""
    p = _placed(card)
    if p is None:
        return None
    k, ip, t = p
    own = str(card.get("id") or "")
    before = [u for u, i in by.get((k, ip), []) if (i != own or not own) and t - WINDOW <= u < t]
    # JUG12 (JUG8's relecture): « older than a day » — a card exactly 24 hours before is still of the burst.
    return {"address_cards": len(before), "new_address": not any(u < t - RECENT for u in before)}


def sources(store: list[dict]) -> dict[str, object]:
    """WHO3: each line's source in the store (`source`, as the watch wrote it), by its id."""
    return {str(e["id"]): e.get("source") for e in store if isinstance(e, dict) and e.get("id")}


def outside(card: dict, by_id: dict) -> bool | None:
    """WHO3: `who_outside` of one card — True when an injector made the operation and no window covered it (the
    module's docstring), None else."""
    w = _who(card)
    if w is None or w.get("known") != "injector" or w.get("window"):
        return None
    if "several_callers" in (w.get("marks") if isinstance(w.get("marks"), list) else []):
        return None
    src = card["source"] if "source" in card else by_id.get(str(card.get("id") or ""))
    return True if src == "real" else None


def with_seen(cards: list[dict], store: list[dict] | None = None) -> list[dict]:
    """Each card with its `who_seen` and its `who_outside` (None where nothing is said), from every card of the
    store — read only when a card carries `who` (/api/state asks every few seconds)."""
    if not any(_who(c) is not None for c in cards):
        return [{**c, FIELD: None, OUTSIDE: None} for c in cards]
    if store is None:
        from glorfindel import escalations
        store = escalations.all_escalations()
    by, by_id = index(store), sources(store)
    return [{**c, FIELD: seen(c, by), OUTSIDE: outside(c, by_id)} for c in cards]
