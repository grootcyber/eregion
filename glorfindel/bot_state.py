"""FS1i (#1770): the bot's gestures on Glorfindel's local state — asked of the watch, never written here.

docs/design/file-actions-signee.md §16. The bot mounts ``~/.glorfindel`` read-only: a card acknowledged, judged,
skipped, its proposed verdict confirmed or refused, a hypothesis judged — each is a request of the local state
(eregion_core/state_queue.py), signed by the bot's key, deposited in ``runs/bot/queue/``, which the watch verifies,
replays against its store's guards, and writes. The click is answered within Discord's three seconds: the receipt
is followed for ``WAIT_S`` at most (the watch takes a request every second); past it, said — « asked » — never taken
for done. A refusal is said with the watch's reason; the queue off, refused with its way.

FS1i r1: past the click's moment, the receipt is followed on in the background (``later``, as the Revert's,
``bot._queue_revert``), never longer than the request's life (``aq.TAKE_S``): written, the button's words said in the
card's thread and the thread archived when nothing is left pending in it; refused or failed, the watch's reason said
there — never silent. The card's message itself (its buttons greyed, its state) follows at the bot's next sync.
"""
from __future__ import annotations

import asyncio

WAIT_S = 2.0            # within Discord's three seconds for the interaction's answer
POLL_S = 0.25
FOLLOW_S = 1.0          # the background follow: a read of the receipt a second, as the Revert's
_pause = asyncio.sleep     # the wait between two reads of the receipt (a test's seam)
_FOLLOWING: set = set()    # the background follows, held: a task nothing refers to may be collected before its end


def _by(user) -> dict:
    return {"via": "discord", "user": str(getattr(user, "id", "") or ""),
            "name": str(getattr(user, "display_name", "") or "")[:100]}


NOTE_FIELD = "watch_note"     # FS1i r3: the watch's note on a receipt done, carried in the result the bot says


def _said(followed: dict) -> tuple[dict | None, str]:
    """(result, "") once done; (None, what to say) otherwise — the watch's reason, never « done ». FS1i r3 (XR): a
    receipt done with the watch's note (what it could not do once the change written, the page's ``receipt_note``)
    carries it in the result (``NOTE_FIELD``), said as a warning beside the button's words (``unacked``)."""
    r = followed.get("receipt")
    if not isinstance(r, dict):
        return None, f"✗ {followed.get('state', '?')} — {followed.get('error') or '?'}"
    if r.get("state") == "done":
        result = r.get("result")
        result = dict(result) if isinstance(result, dict) else {"ok": True}
        if note := str(r.get("reason") or "").strip():
            result[NOTE_FIELD] = note[:300]
        return result, ""
    return None, f"✗ {r.get('reason') or r.get('code') or r.get('state')}"


async def archive_if_done(channel, esc: dict, reason: str) -> None:
    """The VM's thread archived when nothing is left pending in it (the card's own, ``bot._thread_key``)."""
    import discord

    from glorfindel import escalations
    from glorfindel.bot import _thread_key
    if isinstance(channel, discord.Thread) and not any(_thread_key(e) == _thread_key(esc)
                                                       for e in escalations.pending()):
        await channel.edit(archived=True, reason=reason)


def later_in(channel, esc: dict, done_said, *, archive: str = ""):
    """What the bot says in the card's thread once the watch answered past the click (``ask``'s ``later``):
    ``done_said(result)`` once written — Discord's text already, escaped by the caller — and the thread archived
    (``archive``: the reason; "" never); the watch's refusal with its reason, masked, otherwise."""
    async def said(result: dict | None, text: str) -> None:
        from glorfindel.bot import _masked
        from glorfindel.chat_text import discord_text
        if result is None:
            await channel.send(discord_text(_masked(text, esc)))
            return
        await channel.send(done_said(result) + unacked(result, esc))
        if archive:
            await archive_if_done(channel, esc, archive)
    return said


def unacked(result: dict | None, esc: dict) -> str:
    """What is said beside « done »: a judgement written whose acknowledgement failed (``state_requests._ack_after``),
    and the watch's note on its receipt (FS1i r3, ``NOTE_FIELD``) — each a warning, never told done alone."""
    from glorfindel.bot import _masked
    from glorfindel.chat_text import discord_text
    why, note = (result or {}).get("unacked"), (result or {}).get(NOTE_FIELD)
    return ((f" — ⚠ not acknowledged: {discord_text(_masked(why, esc))}" if why else "")
            + (f" — ⚠ the watch says: {discord_text(_masked(note, esc))}" if note else ""))


def _withdraw(rid: str) -> None:
    """The bot's request removed once its receipt is read — a cleaning apart (FS1i r3, XR): its failure (the
    directory unwritable…) said in the bot's log, never the receipt kept from the click nor from the thread."""
    from eregion_core import action_queue as aq
    try:
        aq.withdraw("bot", rid)
    except Exception as exc:                     # noqa: BLE001 — the receipt is said all the same
        print(f"Bot: request {rid[:8]} not withdrawn — {type(exc).__name__}: {str(exc)[:200]}")


async def _follow_later(op: str, rid: str, public, later) -> None:
    from eregion_core import action_queue as aq
    loop = asyncio.get_running_loop()
    started = loop.time()
    try:
        while True:
            followed = aq.follow("bot", rid, watch_public=public)
            if followed.get("final"):
                _withdraw(rid)
                result, said = _said(followed)
                await later(result, said if result is not None
                            else f"✗ {op} not written by the watch ({rid[:8]}): {said.removeprefix('✗ ')} — "
                                 "the card stays as it was")
                return
            if loop.time() - started > aq.TAKE_S:
                await later(None, f"⏳ {op} ({rid[:8]}) still “{followed.get('state', '?')}” after "
                                  f"{aq.TAKE_S:.0f} s — its receipt will say; the card stays as it was")
                return
            await _pause(FOLLOW_S)
    except Exception as exc:                     # noqa: BLE001 — a follow never stops the bot; said in its log
        print(f"Bot: the follow of request {rid[:8]} ({op}) stopped — {type(exc).__name__}: {str(exc)[:200]}")


async def ask(op: str, args: dict, user, *, wait_s: float | None = None, later=None) -> tuple[dict | None, str]:
    """The gesture asked of the watch, its receipt followed a moment: ``(result, "")`` done — what the store
    answered —, ``(None, "✗ why")`` refused, failed or not asked, ``(None, "⏳ …")`` still on its way: then, with
    ``later`` (``later_in``), the receipt followed on in the background and what it says given to ``later``."""
    from eregion_core import action_queue as aq
    from eregion_core import state_queue, watch_key
    loop = asyncio.get_running_loop()
    asked = await loop.run_in_executor(None, lambda: state_queue.deposit("bot", op, args, by=_by(user)))
    if "error" in asked:
        return None, f"✗ {asked['error']}"
    rid = asked["request"]
    public, _ = watch_key.pinned()
    started = loop.time()
    wait_s = WAIT_S if wait_s is None else wait_s
    while True:
        followed = aq.follow("bot", rid, watch_public=public)
        if followed.get("final"):
            _withdraw(rid)
            return _said(followed)
        if loop.time() - started >= wait_s:
            state = followed.get("state", "?")
            if later is None:
                return None, (f"⏳ asked to the watch ({rid[:8]}, {state}): its receipt will say — the card's message "
                              "shows it once written")
            task = asyncio.get_running_loop().create_task(_follow_later(op, rid, public, later))
            _FOLLOWING.add(task)
            task.add_done_callback(_FOLLOWING.discard)
            return None, (f"⏳ asked to the watch ({rid[:8]}, {state}): the bot follows its receipt and says the "
                          "watch's answer in this thread")
        await _pause(POLL_S)
