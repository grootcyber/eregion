"""The « Verify » of an identity card (IR1a), answered by the watch: the console writes the request
on the card (`escalations.request_identity_check`) — it never reads Graph itself —, the watch reads
it at its housekeeping, reads Graph read only (`entra_check.verify`), and notes the result on the
card's thread (`escalations.note_identity_check`): held, not held, or unreadable, each item said.

Graph unreadable — a right missing (Imladris today), an error, a delay — the thread says « unreadable »,
with why, never « held ».

IR1ca: a card is checked on the Graph of its tenant only (`card_reader`). Its plan says it (`tenant`, ""
the watch's own): any other — the test tenant's — never on the watch's Graph, where its objects are a
404 (a principal's disabling read « held »): on the watch's reader of the test tenant (IR1cg,
`providers/azure/dir_reader.py`), which reads `accountEnabled` again — « held » or « not held »; that
reader not configured, or its token refused, « unreadable », why said.

A card written before IR1ca says no tenant, and nothing else on it says which tenant it was read in: its
rule's backend today is not proof of the one it had then (a rule moved from the watch's workspace to the
test tenant's, or back, under the same name, would have a card of one tenant read in the other's Graph —
where its principal is a 404). So Graph is not read for it at all (IR1cg, Codex's review): « unreadable »,
why said, never the wrong reader. The human checks it by hand, with the commands of its steps.
"""
from __future__ import annotations

LEGACY_UNKNOWN = ("a card written before IR1ca: its plan does not say its tenant, and its rule's backend today "
                  "is no proof of the one it had then — Graph is not read for it; check it by hand")


def card_reader(card: dict, reader):
    """The reader of Graph for this card: `reader` (the watch's) for a card of the watch's own tenant only."""
    from glorfindel.providers.azure import graph
    plan = card.get("identity_plan") or {}
    if not isinstance(plan.get("tenant"), str):     # written before IR1ca: its tenant is not on the card
        return graph.NoGraph(LEGACY_UNKNOWN)
    tenant = plan["tenant"]
    return reader if tenant == "" else graph.reader_for(tenant)


def run_requested(reader=None) -> list[dict]:
    """Every request waiting, answered; the results, with their card's id. `reader`: Graph (the
    watch's, `graph.default_reader()` when None) — for the cards of its own tenant only."""
    from glorfindel import escalations
    from glorfindel.providers.azure import entra_check, graph
    cards = escalations.identity_checks_requested()
    if not cards:
        return []
    reader = reader if reader is not None else graph.default_reader()
    out = []
    for card in cards:
        result = entra_check.verify(card.get("identity_plan") or {}, card_reader(card, reader),
                                    requested_at=str(card.get("identity_check_requested") or ""))
        escalations.note_identity_check(card["id"], result)
        out.append({"id": card["id"], **result})
    return out
