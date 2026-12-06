"""FS1g (#1127): the bot's Restore as a request for the restore executor — behind
``EREGION_RESTORE_QUEUE=1`` only. Without it, the ``glorfindel restore`` the bot ran is refused since FS1i where
``~/.glorfindel`` is read-only — it writes it: ``arun`` gives that refusal (``restore_queue.cli_refusal``), the
restore starts from the operator's workstation; None only where the state is writable (the CLI, glorfindel/bot.py).

With the flag, the confirmed restore is deposited in ``runs/bot/restore/``, signed by the bot's key,
the human named by Discord (``by``: their id and their name — said, never proved; the executor reads
the id against its own copy of DISCORD_ALLOWED_*); then the executor's receipt is followed without
holding a thread, each state said in the VM's thread as it comes, then what the final receipt says.
Done (the restore started): code 0, and the card is acknowledged as before; anything else — refused
(until TOT1, #685, every request: ``second_factor``), failed, not taken —: said, the card stays open
(SEC4c).
"""
from __future__ import annotations

import asyncio

from eregion_core import restore_queue as rq

SERVICE = "bot"
POLL_S = 1.0
RUN_S = 900                 # a restore's start waits for the VM's deallocation (minutes)
_STATE_SAID = {"received": "📥 Restore ({rid}): received by the restore executor.",
               "accepted": "⚙️ Restore ({rid}): accepted — the executor starts the restore."}


def arun(esc: dict, before: str, interaction):
    """The coroutine's maker ``_execute_and_report`` awaits in place of the CLI — None when the
    queue is off (the CLI, as before), save where ~/.glorfindel is read-only (FS1i): the refusal, said."""
    if not rq.enabled():
        refusal = rq.cli_refusal("bot")
        if not refusal:
            return None

        async def refused() -> tuple[int, str]:
            return 1, refusal
        return refused
    user, channel = interaction.user, interaction.channel
    return lambda: ask(esc, before, user, channel)


def said() -> str:
    """What the bot says it does once the restore is confirmed — with the flag, a request for the
    executor, never `glorfindel restore`; "" without it (the bot says the command, as before)."""
    return ("a signed restore request, deposited for the restore executor (which judges it)"
            if rq.enabled() else "")


def _text(request_id: str, followed: dict) -> tuple[int, str]:
    head = f"restore ({request_id[:8]})"
    if "receipt" not in followed:
        return 1, f"{head}: {followed.get('state', '?')} — {followed.get('error') or '?'}"
    r = followed["receipt"]
    said = f"{head}: {r['state']}" + (f" — {r['code']}" if r.get("code") else "")
    if r.get("reason"):
        said += f": {r['reason']}"
    result = r.get("result") if isinstance(r.get("result"), dict) else {}
    if result.get("recovery_point_time"):
        said += f"\nrestore point: {result['recovery_point_time']}"
    return (0 if r["state"] == "done" else 1), said


async def ask(esc: dict, before: str, user, channel, poll_s: float | None = None) -> tuple[int, str]:
    """The card's restore deposited, then its receipt followed — (code, what it says)."""
    from glorfindel import restore_plan
    poll_s = POLL_S if poll_s is None else poll_s
    try:
        moment = restore_plan.parse_moment(before)
    except ValueError as exc:
        return 1, f"restore: the moment does not read ({exc})"
    by = {"via": "discord", "user": str(getattr(user, "id", "") or ""),
          "name": str(getattr(user, "display_name", "") or "")[:100]}
    loop = asyncio.get_running_loop()
    deposited = await loop.run_in_executor(None, lambda: rq.deposit(
        SERVICE, str(esc.get("resource_id") or ""), card=str(esc.get("id") or ""), before=moment, by=by))
    if "error" in deposited:
        return 1, f"restore: {deposited['error']}"
    rid = deposited["request"]
    await channel.send(f"📨 Restore ({rid[:8]}): request deposited — the restore executor judges it.")
    public, said, started = rq.pinned_key(), set(), loop.time()
    while True:
        followed = rq.follow(SERVICE, rid, public=public)
        state = followed["state"]
        if state in _STATE_SAID and state not in said:
            said.add(state)
            await channel.send(_STATE_SAID[state].format(rid=rid[:8]))
        if followed["final"]:
            break
        if loop.time() - started > rq.TAKE_S + RUN_S:
            return 1, (f"restore ({rid[:8]}): still “{state}” after {rq.TAKE_S + RUN_S:.0f} s — its receipt "
                       "will say; the card stays open")
        await asyncio.sleep(poll_s)
    rq.withdraw(SERVICE, rid)
    return _text(rid, followed)
