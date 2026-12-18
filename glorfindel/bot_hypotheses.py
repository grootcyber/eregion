"""The verdict per hypothesis in the bot (ENQ6a, #1312; `docs/design/enquete-raisonnee.md` §8.2, Q6 of 23/11) — out
of glorfindel/bot.py (WCH1: `bot.py` only calls it).

A card whose cycle had an enquiry (``GLORFINDEL_ENQUIRY=loop``) carries its hypotheses (`enquete.hypotheses`):
- **the embed's field** (`field`, at most 1 024 characters, Discord's): one line per hypothesis — its id, its
  state, its verdict on this cycle and what settled it, what the base learned (the human's only), and the
  verdict given on it; every value escaped (`discord_text`), nothing of the card written raw;
- **one menu** (`HypothesisSelect`, a row of its own: Discord allows five rows of five buttons, and a sheet has
  up to nine hypotheses) — one choice per hypothesis and per word (right, wrong, unsure); a choice asks what the
  console's button does (`hypothesis_verdict.set_hypothesis_verdict`): since FS1i (#1770) a request of the local
  state, the watch writes it (glorfindel/bot_state.py; never a write to Azure), then the message is drawn again;
- **the card's signature** (`signature`, read by `bot._card_signature`): the verdicts per hypothesis, so that the
  message is edited when one is given elsewhere (the console, another click) — added only when there is one, as
  VP1b's state: no message posted before is edited for ENQ6a alone.

Open while the card's buttons are (`bot._stale_reason`: 14 days, its VM known), judged or not: a verdict on a
hypothesis may come after the card's.
"""
from __future__ import annotations

import discord

from glorfindel import hypothesis_verdict
from glorfindel.chat_text import discord_text

KIND = "hypothesis"                  # bot._button_kind: neither a judge's button nor an act's
PREFIX = "glorfindel_hypverdict_"
FIELD_MAX = 1024                     # Discord's limit of a field's value
SHOWN_MAX = 8                        # 8 × 3 choices: within a menu's 25 options
WORDS = {"right": "✓ right", "wrong": "✗ wrong", "unsure": "? unsure"}


def hypotheses(esc: dict) -> list[dict]:
    """The card's hypotheses, as its enquiry shows them — at most `SHOWN_MAX`. DOS12b (#2074): read only from a
    list, as `hypothesis_verdict.hypotheses_of`; anything else (a line written by hand) shows none, never raises."""
    q = esc.get("enquete") if isinstance(esc.get("enquete"), dict) else {}
    hyps = q.get("hypotheses")
    if not isinstance(hyps, list):
        return []
    return [h for h in hyps if isinstance(h, dict) and h.get("id")][:SHOWN_MAX]


def custom_id(short: str) -> str:
    return f"{PREFIX}{short}"


def signature(esc: dict) -> str:
    """The verdicts per hypothesis the card carries, for its signature — "" when none was given."""
    given = hypothesis_verdict.of(esc)
    return "hyp:" + ",".join(f"{hid}={given[hid]['verdict']}" for hid in sorted(given)) if given else ""


def _line(h: dict, given: dict) -> str:
    appris = h.get("appris") if isinstance(h.get("appris"), dict) else {}
    learned = (f" · learned: {appris.get('etat')} ({float(appris.get('confirmations') or 0):g} for, "
               f"{float(appris.get('contradictions') or 0):g} against)") if appris else ""
    mine = f" · your verdict: {given[h['id']]['verdict']}" if h["id"] in given else ""
    return discord_text(f"{h['id']} [{h.get('etat')} · {h.get('effet')}] {h.get('verdict')} — {h.get('par')}"
                        f"{learned}{mine}")


def field(esc: dict) -> tuple[str, str] | None:
    """The embed's field of the hypotheses, or None — its value at most `FIELD_MAX` characters."""
    hyps = hypotheses(esc)
    if not hyps:
        return None
    given = hypothesis_verdict.of(esc)
    lines, used = [], 0
    for h in hyps:
        line = _line(h, given)[:300]
        if used + len(line) + 1 > FIELD_MAX - 40:
            lines.append(discord_text(f"… {len(hyps) - len(lines)} more, in the console"))
            break
        lines.append(line)
        used += len(line) + 1
    return "Hypotheses (your verdict on each, in the menu)", "\n".join(lines)[:FIELD_MAX]


class HypothesisSelect(discord.ui.Select):
    """One choice per hypothesis and per word: the verdict on that hypothesis (the module's docstring)."""

    def __init__(self, esc: dict) -> None:
        options = [discord.SelectOption(label=f"{str(h['id'])[:60]} · {WORDS[v]}"[:100], value=f"{h['id']}|{v}"[:100])
                   for h in hypotheses(esc) for v in WORDS]
        super().__init__(custom_id=custom_id(esc["id"][:8]), placeholder="Verdict on a hypothesis…",
                         min_values=1, max_values=1, options=options[:25], row=4)
        self.esc = esc

    async def callback(self, interaction: discord.Interaction) -> None:
        from glorfindel import bot_state
        from glorfindel.bot import _build_embed, _build_view, _current, _masked
        hid, _, verdict = str(self.values[0] if self.values else "").rpartition("|")
        judged = discord_text(f"{hid}: {WORDS.get(verdict, verdict)} — judged by {interaction.user.display_name}")
        done, said = await bot_state.ask("hypothesis", {"card": self.esc["id"], "hypothese": hid[:200],
                                                        "verdict": verdict[:200], "note": ""}, interaction.user,
                                         later=bot_state.later_in(interaction.channel, self.esc, lambda _r: judged))
        if done is None:                    # FS1i: the watch writes — its refusal said, or the request on its way
            await interaction.response.send_message(discord_text(_masked(said, self.esc)), ephemeral=True)
            return
        noted = bot_state.unacked(done, self.esc)                   # FS1i r3: the watch's note said beside it
        e = _current(self.esc["id"]) or self.esc
        await interaction.response.edit_message(embed=_build_embed(e), view=_build_view(e))
        await interaction.followup.send(judged + noted)


def select(esc: dict) -> HypothesisSelect | None:
    """The card's menu, or None — a card without hypotheses has none."""
    return HypothesisSelect(esc) if hypotheses(esc) else None


def stale(esc: dict) -> str:
    """Why the menu no longer does anything ("" while it does): only a card without hypotheses — the
    expiry and a VM gone are `bot._stale_reason`'s, before."""
    return "" if hypotheses(esc) else "no hypothesis on this card"


def settled(short: str) -> discord.ui.Select:
    """The menu of a settled card's message (`bot._SettledView`): it answers « carte réglée »."""
    return discord.ui.Select(custom_id=custom_id(short), disabled=True, row=4,
                             options=[discord.SelectOption(label="—", value="—")])
