"""IR1cd (#1505; docs/design/reponse-identite.md §3.2, §9.5 step 4, §9.14): the watch's proposals on an identity
card — one for each verb of its plan the identity executor may do (``identity_queue.proposal_fields``), signed by
the watch's key, from the plan the watch wrote itself (``escalations.record``'s argument), never from a card read
in the store: the store has other writers (the console, the bot, the CLI).

Nothing here acts: the watch holds no right on Entra ID and never will (§3.3). A proposal is what the console
names when a human clicks (IR1ce), and what ``identity`` checks with the watch's public key it pins (IR1cf). A
signer unavailable, or a signature that fails, never stops a card being written: the card keeps its plan, and
its steps stay a human's.
"""
from __future__ import annotations

from datetime import datetime, timezone

from eregion_core import identity_queue


def join(card: dict, plan, signer_of) -> int:
    """The watch's proposals joined to ``card`` (``identity_proposals``), from its own ``plan``: how many.
    ``signer_of``: the watch's (``escalations.sign_proposals``) — None in any other process."""
    if signer_of is None or not isinstance(plan, dict):
        return 0
    try:
        fields = [f for f in (identity_queue.proposal_fields(card["id"], plan, item)
                              for item in plan.get("items") or []) if f]
        if not fields:
            return 0
        signer = signer_of()
        if signer is None:
            return 0
        now = datetime.now(timezone.utc)
        card[identity_queue.CARD_FIELD] = [identity_queue.sign_proposal(f, signer, now) for f in fields]
        return len(fields)
    except Exception:       # the card first: a proposal is never worth a card lost
        return 0
