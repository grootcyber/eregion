"""FS1g (#1127): the bot's Restore as a request for the restore executor — behind
``EREGION_RESTORE_QUEUE=1`` only. Without it, the ``glorfindel restore`` the bot ran is refused since FS1i where
``~/.glorfindel`` is read-only — it writes it: ``arun`` gives that refusal (``restore_queue.cli_refusal``), the
restore starts from the operator's workstation; None only where the state is writable (the CLI, glorfindel/bot.py).

With the flag, the confirmed restore is deposited in ``runs/bot/restore/``, signed by the bot's key,
the human named by Discord (``by``: their id and their name — said, never proved; the executor reads
the id against its own copy of DISCORD_ALLOWED_*); then the executor's receipt is followed without
holding a thread, each state said in the VM's thread as it comes, then what the final receipt says.
Done (the restore started): code 0, and the card is acknowledged as before; anything else — refused,
failed, not taken —: said, the card stays open (SEC4c).

TOT1 (#685): with the flag, the confirmation opens a Discord modal (``code_modal``) asking the VM's name and the
one-time code the operator's app shows — typed there, never posted in a channel nor said back; carried as typed in
the signed request, which only the bot and the restore executor can read (TOT1c: masked at the watch and the
console). The executor alone judges them (glorfindel/restore_code.py); the
bot never holds the secret. Without the secret on the executor's side, every request is refused
(``second_factor``), and said.
"""
from __future__ import annotations

import asyncio

from eregion_core import restore_queue as rq

SERVICE = "bot"
POLL_S = 1.0
RUN_S = 900                 # a restore's start waits for the VM's deallocation (minutes)
_STATE_SAID = {"received": "📥 Restore ({rid}): received by the restore executor.",
               "accepted": "⚙️ Restore ({rid}): accepted — the executor starts the restore."}


def code_asked() -> bool:
    """The confirmation asks the VM's name and the one-time code (TOT1): with the restore's flag."""
    return rq.enabled()


def code_modal(go):
    """The modal of the VM's name and the one-time code: ``go(interaction, {"vm", "code"})`` on its submit —
    carried as typed, never said back (the modal's answer is the operator's alone)."""
    import discord

    class CodeModal(discord.ui.Modal, title="Restore: the VM's name and the code"):
        vm = discord.ui.TextInput(label="The VM's name (the card's)", max_length=rq.TYPED_MAX)
        code = discord.ui.TextInput(label="The one-time code your app shows", min_length=6, max_length=6)

        async def on_submit(self, interaction) -> None:
            await go(interaction, {"vm": str(self.vm.value).strip(), "code": str(self.code.value).strip()})
    return CodeModal(timeout=300)


def arun(esc: dict, before: str, interaction, typed: dict | None = None):
    """The coroutine's maker ``_execute_and_report`` awaits in place of the CLI — None when the
    queue is off (the CLI, as before), save where ~/.glorfindel is read-only (FS1i): the refusal, said.
    ``typed``: the VM's name and the one-time code from ``code_modal`` (TOT1)."""
    if not rq.enabled():
        refusal = rq.cli_refusal("bot")
        if not refusal:
            return None

        async def refused() -> tuple[int, str]:
            return 1, refusal
        return refused
    user, channel, typed = interaction.user, interaction.channel, dict(typed or {})
    return lambda: ask(esc, before, user, channel, typed=typed)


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


async def ask(esc: dict, before: str, user, channel, poll_s: float | None = None, typed: dict | None = None,
              ) -> tuple[int, str]:
    """The card's restore deposited, then its receipt followed — (code, what it says). ``typed``: the VM's name
    and the one-time code (TOT1), carried as typed, never said."""
    from glorfindel import restore_plan
    poll_s = POLL_S if poll_s is None else poll_s
    try:
        moment = restore_plan.parse_moment(before)
    except ValueError as exc:
        return 1, f"restore: the moment does not read ({exc})"
    by = {"via": "discord", "user": str(getattr(user, "id", "") or ""),
          "name": str(getattr(user, "display_name", "") or "")[:100]}
    loop = asyncio.get_running_loop()
    typed = typed or {}
    deposited = await loop.run_in_executor(None, lambda: rq.deposit(
        SERVICE, str(esc.get("resource_id") or ""), card=str(esc.get("id") or ""), before=moment, by=by,
        vm=str(typed.get("vm") or "")[:rq.TYPED_MAX], code=str(typed.get("code") or "")[:rq.TYPED_MAX]))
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
