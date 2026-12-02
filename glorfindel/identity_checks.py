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
reader not configured, or its token refused, « unreadable », why said. A
card written before IR1ca says no tenant: its rule says it, as the watch polls it
(`dedicated_backends.tenant_of_rule`); a rule the watch does not poll, and its tenant is not known —
Graph not read at all.
"""
from __future__ import annotations

LEGACY_UNKNOWN = ("a card written before IR1ca whose rule the watch does not poll: its tenant is not known, "
                  "Graph is not read for it")


def card_reader(card: dict, reader):
    """The reader of Graph for this card: `reader` (the watch's) for a card of the watch's own tenant only."""
    from glorfindel.dedicated_backends import tenant_of_rule
    from glorfindel.providers.azure import graph
    plan = card.get("identity_plan") or {}
    tenant = plan["tenant"] if "tenant" in plan else tenant_of_rule(card.get("rule_name"))
    if tenant is None:
        return graph.NoGraph(LEGACY_UNKNOWN)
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
