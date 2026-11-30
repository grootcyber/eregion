"""The bot's threads — which one a card goes to, what it is called, a thread of before renamed when it is used again.
Out of glorfindel/bot.py (WTH1, #1401: its size's ceiling), as they were; only names and keys — no post, no state."""
from __future__ import annotations

import discord

from glorfindel.card_target import IDENTITY_PREFIX as _IDENTITY_PREFIX
from glorfindel.terminal import GlorfindelConsole, outside as _outside

_console = GlorfindelConsole()

# Every identity card in one thread (AL1c): an identity's name is chosen by whoever registers
# it — never a thread's name — and one thread per identity would spread them.
_IDENTITY_THREAD = ("entra:identities", "Entra ID — identities")
# WTH1 (#1401): a card about no resource is the watch's (the console's `_isWatchCard`): its one thread, said — before,
# « unknown » (the name of no resource). Its key stays "", so a card posted there is still found and edited there.
_WATCH_THREAD_NAME = "the watch"
_OLD_WATCH_THREAD = "🔴 unknown"


def _is_watch_card(esc: dict) -> bool:
    return not str(esc.get("resource_id") or "").strip()


def _thread_key(esc: dict) -> str:
    """The card's thread: the resource it is filed on — its VM, its NSG, its group, the control
    plane —, or the identities' one thread (AL1c). By its `resource_id` alone: a card posted
    before AL1c, filed on a VM, stays in that VM's thread, where its message is."""
    if str(esc.get("resource_id") or "").startswith(_IDENTITY_PREFIX):
        return _IDENTITY_THREAD[0]
    return str(esc.get("resource_id") or "")


def _thread_name(key: str) -> str:
    """What the thread is called: the resource's short name, or « Entra ID — identités »."""
    if key == _IDENTITY_THREAD[0]:
        return _IDENTITY_THREAD[1]
    if key.startswith("drill:"):                         # DRL1b: the drill's own thread
        return f"drill · {key[len('drill:'):]}"
    if not key.strip():                                  # WTH1: the watch's cards
        return _WATCH_THREAD_NAME
    from glorfindel import masking                       # the display's only (tests/unit/test_cli_masking.py)
    return masking.name_said(key) or "unknown"          # never a subscription's id (MSK3)


async def _renamed_if_it_names_a_subscription(thread, key: str, vm_name: str) -> bool:
    """A thread opened before MSK3 on a card filed on a subscription was named by its id
    (« 🔴 <guid> »): renamed when it is used again (MSK3 review) — only when its name carries a
    subscription's id, so a name an operator chose is kept and a long name, cut by Discord, is not
    renamed at every post (Discord allows two renames per ten minutes). A refusal (the bot without
    the right to manage threads) is logged: the post goes on. True when renamed."""
    from glorfindel import masking                       # the display's only (tests/unit/test_cli_masking.py)
    name = str(getattr(thread, "name", "") or "")
    subs = masking.subscriptions_known(key)
    # WTH1: the watch's thread opened before WTH1 as « 🔴 unknown » — renamed « 🔴 the watch », its messages kept in it.
    legacy = not key.strip() and name == _OLD_WATCH_THREAD
    if not legacy and masking.ids_masked(name, subscriptions=subs) == name:
        return False
    try:
        await thread.edit(name=f"🔴 {vm_name}"[:100])
    except discord.NotFound:
        raise
    except discord.HTTPException as exc:
        _console.print(f"[yellow]Thread {_outside(getattr(thread, 'id', '?'))} not renamed: "
                       f"{_outside(exc)}[/yellow]")
        return False
    return True
