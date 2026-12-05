"""The lift after a restore and the probation in the bot (LEV5, #1655; docs/design/levee-probation.md §3, §4.6, §6,
Codex 9 of LEV3's first review) — out of glorfindel/bot.py (WCH1: `bot.py` only calls it).

The bot shows the cards of the lift as the console does, and asks the same confirmation:

- **the embed's field** (`field`): on a card of the lift (glorfindel/response/lift.py ``CARDS``) or
  ``probation_started``, the door as the server reads it (glorfindel/lift_door.py: the watch's last reading) and
  the VM's probation (« PROBATION · until … », what suspends or ends it); escaped (`discord_text`), masked by
  the caller;
- **no lift in one click** (`withheld`): a card whose button would lift the VM (« Revert ») has no button when
  its door reads open or unreadable — the lift goes through the CLI, which reads the door again and asks it;
- **the commands** (`commands`): on a card of the lift, `glorfindel door` (who acted, read only), then
  `glorfindel release` WITHOUT ``--yes`` — the CLI reads the door at the gesture and asks; with ``--yes`` it
  refuses a door that reads open or unreadable unless ``--door <state>`` says it.

Nothing here lifts, holds or writes: the server decides, the bot says it.
"""
from __future__ import annotations

from glorfindel.chat_text import discord_text

FIELD_MAX = 1024                     # Discord's limit of a field's value


def _types() -> frozenset[str]:
    from glorfindel.probation_view import STARTED_TYPE
    from glorfindel.response.lift import CARDS
    return frozenset({*CARDS.values(), STARTED_TYPE})


def is_lift_card(esc: dict) -> bool:
    """A card of the lift after a restore, or of a probation begun."""
    return str(esc.get("escalation_type") or "") in _types()


def _door(resource_id: str) -> dict:
    from glorfindel import lift_door
    return lift_door.state(resource_id)


def field(esc: dict) -> tuple[str, str] | None:
    """The embed's field of a card of the lift: the door the server reads, the probation. None elsewhere."""
    if not is_lift_card(esc) or not esc.get("resource_id"):
        return None
    from glorfindel import lift_door, probation_view
    lines = []
    if esc.get("escalation_type") != probation_view.STARTED_TYPE:
        s = _door(esc["resource_id"])
        word = "never lifted in one click" if s["door"] in lift_door.NOT_ONE_CLICK else "the lift as its rule says"
        lines.append(f"⚿ {lift_door.said(s)} ({word})")
    if p := probation_view.line(esc["resource_id"]):
        lines.append(p)
    return ("Lift", discord_text("\n".join(lines))[:FIELD_MAX]) if lines else None


def withheld(esc: dict) -> bool:
    """Codex 9: no button that lifts a VM whose door reads open or unreadable."""
    from glorfindel import lift_door
    rid = esc.get("resource_id")
    return bool(rid) and _door(rid)["door"] in lift_door.NOT_ONE_CLICK


def commands(esc: dict, vm: str, esc_id: str) -> str | None:
    """The commands of a card of the lift (``vm`` and ``esc_id`` quoted already); None for any other card."""
    if not is_lift_card(esc):
        return None
    from glorfindel.probation_view import STARTED_TYPE
    if esc.get("escalation_type") == STARTED_TYPE:
        return f"glorfindel list\nglorfindel ack {esc_id}"
    return ("# who acted on the VM and their rights (read only)\n"
            f"glorfindel door {vm}\n"
            "# the lift: the door read again at the gesture, and asked (never --yes on a door open or unreadable)\n"
            f"glorfindel release {vm}\n"
            f"glorfindel ack {esc_id}")
