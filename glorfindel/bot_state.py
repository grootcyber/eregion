"""FS1i (#1770): the bot's gestures on Glorfindel's local state — asked of the watch, never written here.

docs/design/file-actions-signee.md §16. The bot mounts ``~/.glorfindel`` read-only: a card acknowledged, judged,
skipped, its proposed verdict confirmed or refused, a hypothesis judged — each is a request of the local state
(eregion_core/state_queue.py), signed by the bot's key, deposited in ``runs/bot/queue/``, which the watch verifies,
replays against its store's guards, and writes. The click is answered within Discord's three seconds: the receipt
is followed for ``WAIT_S`` at most (the watch takes a request every second); past it, said — « asked, its receipt
will say » — never taken for done. A refusal is said with the watch's reason; the queue off, refused with its way.
"""
from __future__ import annotations

import asyncio

WAIT_S = 2.0            # within Discord's three seconds for the interaction's answer
POLL_S = 0.25
_pause = asyncio.sleep     # the wait between two reads of the receipt (a test's seam)


def _by(user) -> dict:
    return {"via": "discord", "user": str(getattr(user, "id", "") or ""),
            "name": str(getattr(user, "display_name", "") or "")[:100]}


def _said(followed: dict) -> tuple[dict | None, str]:
    """(result, "") once done; (None, what to say) otherwise — the watch's reason, never « done »."""
    r = followed.get("receipt")
    if not isinstance(r, dict):
        return None, f"✗ {followed.get('state', '?')} — {followed.get('error') or '?'}"
    if r.get("state") == "done":
        result = r.get("result")
        return (result if isinstance(result, dict) else {"ok": True}), ""
    return None, f"✗ {r.get('reason') or r.get('code') or r.get('state')}"


async def ask(op: str, args: dict, user, *, wait_s: float | None = None) -> tuple[dict | None, str]:
    """The gesture asked of the watch, its receipt followed a moment: ``(result, "")`` done — what the store
    answered —, ``(None, "✗ why")`` refused, failed or not asked, ``(None, "⏳ …")`` still on its way."""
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
            aq.withdraw("bot", rid)
            return _said(followed)
        if loop.time() - started >= wait_s:
            return None, (f"⏳ asked to the watch ({rid[:8]}, {followed.get('state', '?')}): its receipt will say — "
                          "the card's message follows it")
        await _pause(POLL_S)
