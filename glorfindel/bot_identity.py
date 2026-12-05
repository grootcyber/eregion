"""IR1cm (#1611): what the Discord card of an identity change shows the operator to type in
``make identity-act`` — the first 8 characters of the object id of each principal the watch proposes a heavy
verb on (eregion_core/identity_operator.py, ``target_prefix``) — out of glorfindel/bot.py (WCH1).

**From the watch's proposal, never from the console.** The store of cards has other writers (the console, the
bot, the CLI): a field read there proves nothing. Here a line is shown only from a proposal the watch signed
(``action_queue.watch_refusal`` with the key the bot pins, ``EREGION_WATCH_KEY``), of the plane ``identity``,
for this very card; ``identity`` compares the 8 characters typed with that same proposal (IR1cf). A proposal
that does not hold is said not shown — never its characters. No key pinned: nothing shown, and said.

**The limit** (docs/design/reponse-identite.md, §9.13): an attacker who holds both the console and Discord —
or the bot and its key — shows the operator what he wants on both channels; the 8 characters bound a console
alone.

The bot never imports the identity queue (§9.14): its card's type and field are written here, a test checks
them against ``eregion_core/identity_queue.py``.
"""
from __future__ import annotations

from collections.abc import Mapping

from eregion_core import action_queue as aq
from eregion_core import identity_operator as op
from eregion_core import watch_key
from glorfindel.chat_text import discord_code, discord_text

CARD_TYPE = "identity_change"         # eregion_core/identity_queue.CARD_TYPE (never imported here)
CARD_FIELD = "identity_proposals"     # eregion_core/identity_queue.CARD_FIELD
TITLE = "Confirm the target (make identity-act)"
_SHOWN = 4               # lines at most: the embed stays under Discord's 6000 characters
_NAME_MAX = 48           # a principal's name as shown here, cut
NOT_SIGNED = "• a proposal the watch did not sign for this card: not shown"


def confirm_fields(esc, watch_public: bytes | None = None) -> list[tuple[str, str, bool]]:
    """The field « Confirm the target » of an identity card that carries a heavy proposal, or []. ``watch_public``:
    the watch's key the bot pins (``watch_key.pinned``) when not given."""
    if not isinstance(esc, Mapping) or esc.get("escalation_type") != CARD_TYPE:
        return []
    proposals = esc.get(CARD_FIELD)
    heavy = [p for p in proposals if isinstance(p, dict) and p.get("weight") == "heavy"] \
        if isinstance(proposals, list) else []
    if not heavy:
        return []
    why = ""
    if watch_public is None:
        watch_public, why = watch_key.pinned()     # its reason: absent, or not a key (never the value read)
    if not watch_public:
        said = why if why and not why.startswith("no watch key") else \
            f"the bot pins no watch key ({watch_key.KEY_ENV})"
        return [(TITLE, f"not shown: {said[:400]} — no approval can be typed from this card", False)]
    lines = []
    for p in heavy[:_SHOWN]:
        prefix = op.proposed_prefix(p)
        if aq.watch_refusal(p, "proposal", watch_public) or p.get("card") != esc.get("id") or not prefix:
            lines.append(NOT_SIGNED)
            continue
        name = str(p["target"].get("name") or "?")[:_NAME_MAX]
        lines.append(f"• {discord_code(str(p.get('verb'))[:40])} — {discord_text(name)}: type "
                     f"{discord_code(prefix)}")
    if len(heavy) > _SHOWN:
        lines.append(f"• … {len(heavy) - _SHOWN} more: not shown here")
    head = (f"The first {op.PREFIX_LEN} characters of the principal's object id, from the proposal the watch "
            "signed — type them when `make identity-act` asks; another principal, and nothing runs.")
    return [(TITLE, "\n".join([head, *lines]), False)]
