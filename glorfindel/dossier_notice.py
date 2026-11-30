"""The dossier of an isolation in its VM's thread: a notice at each settled step (DOS7, #1321;
`docs/design/dossier-isolation.md` §4.3, Q5).

**When.** At each settled step of a dossier (§4.5), the watch says it by a notice of the VM
(`glorfindel/vm_notices.py`, `say`), once per key — the dossier and its step (`key`):
  0        at the end of the cycle, once its file is written (`glorfindel/dossier.py`, `at_cycle_end`);
  1        the first pass of its reads of Azure made (ARM, and the queries of KQL of the same pass:
           `glorfindel/dossier_pass.py`);
  2        the cut settled (DRN1), F5b and F5a read again;
  settled  its last reading made (T + 35 min) or its reads of Azure not composed: what still waited is
           unreadable, with why. The last word of the dossier.
A reading again (« 1 bis », at T + 5 and T + 15 min) says nothing of its own: what it changed is said at the
settling. A pass of KQL alone (ARM held by its budget) neither: its facts are said with step 1, or at the
settling. The key holds the dossier's file and the moment it was composed: a dossier written again from
step 0 (a second cycle of the same signal) is said again; the same step of the same dossier never twice,
after a restart of the watch too (the notices' store).

**Where.** As every notice: the bot configured, in the VM's thread (`glorfindel/bot.py`, `_post_notices`);
else the webhook; neither, recorded only, and the dossier stays on the console's card. Never a field of the
card's embed: the embed and its signature (`_card_signature`) do not change — the maintainer's choice of Q5,
a long dossier reads better in messages. Not relayed by the webhook when the bot is mute (`RELAY_KINDS`): it
waits for the bot, 24 h at most, and stays on the card.

**What.** Its title (the step, an isolation or a proposal, an exercise, an unattributed detection), then the
line at a glance — one segment by family, each with the states of its facts, said as they are: `unreadable`,
`not composed` (its budget held), `waiting`, `read`, `empty`, `not applicable` — the words of DOS6's console —
and `state unknown` for a state the dossier does not know (never shown as empty) — then at most `FACTS_SAID` facts, those this step wrote (the settling: all written since the last step
said, what « 1 bis » read again with them), the unreadable first; what is left is counted (« on the console's
card »), and the glance line still counts what the other steps said. Kept as written in the notices' store;
at its post (`discord_message`, `webhook_message`), each line made inert (glorfindel/chat_text.py, SEC6: what
Azure and the guest wrote — an account, an error — is never Markdown, a link nor a mention), no
subscription's id (MSK3), and the whole within one Discord message (`DISCORD_MAX`): a fact that does not fit
is dropped from the end and counted, the glance line cut last.

Facts only, for the human: nothing here reaches the model, the signal, the memory or a gate.
"""
from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path

from glorfindel.dossier import EN_ATTENTE, ILLISIBLE, LU, SANS_OBJET, VIDE
from glorfindel.dossier_guest import BUDGET_HELD, MEASURE as GUEST_MEASURE
from glorfindel.dossier_platform import MEASURE as PLATFORM_MEASURE

log = logging.getLogger(__name__)
# What a fact « to measure » says it with: the words of DOS4's reads and of DOS5's, as they write them.
TO_MEASURE = tuple({m.split(" (")[0] for m in (*PLATFORM_MEASURE.values(), *GUEST_MEASURE.values())})

KIND = "dossier"
LEVEL = "info"
DISCORD_MAX = 2000            # Discord's limit of a message's content (the webhook's /slack endpoint too)
FACTS_SAID = 4                # §4.3: the glance line, then at most four facts
LINE_CUT = 300                # a fact's line, as composed (its text and why cut first)
GLANCE_CUT = 600
STEPS = ("0", "1", "2", "settled")
_STEP_SAID = {"0": "step 0, what the cycle knows", "1": "step 1, the reads of Azure",
              "2": "step 2, the cut settled", "settled": "settled"}
FAMILIES = (("F1", "Platform"), ("F2", "Host"), ("F3", "Recurrence"), ("F4", "Logins"),
            ("F5", "After the action"), ("F6", "Decision"))
# The dossier's five words (glorfindel/dossier.py, `ETATS`), said as DOS6's console says them
# (eregion_console/dossier_view.py — never imported: D1, the bot reads no console), and « not composed » for an
# unreadable its budget held. Said in `WORDS`' order: what a human must look at first.
STATES = ((ILLISIBLE, "unreadable"), (EN_ATTENTE, "waiting"), (LU, "read"), (VIDE, "empty"),
          (SANS_OBJET, "not applicable"))
UNKNOWN = "state unknown"
NOT_COMPOSED_WORD = "not composed"
WORDS = (UNKNOWN, "unreadable", NOT_COMPOSED_WORD, "waiting", "read", "empty", "not applicable")
_RANK = {w: i for i, w in enumerate(WORDS)}
_WORD = dict(STATES)
_HELD = BUDGET_HELD.split(":")[0]         # DOS5's « not composed: … » (its budget held, or off)
_OWN = {"2": "F5"}                        # step 2 is the cut's: its facts first within a state
NOT_COMPOSED = "non_composees"            # glorfindel/dossier_pass.py, NOT_COMPOSED
NOTHING_NEW = "no fact written since the last step said: the dossier stays as it was said"


def key(name: str, doc: dict, step: str) -> str:
    """Once per dossier and step: its file's name, the moment it was composed, the step."""
    composed = hashlib.sha256(str(doc.get("compose_a") or "").encode()).hexdigest()[:8]
    return f"dossier:{name}:{composed}:{step}"


def _facts(doc: dict) -> list[dict]:
    facts = doc.get("faits")
    return [f for f in facts if isinstance(f, dict)] if isinstance(facts, list) else []


def _state(f: dict) -> str:
    return str(f.get("etat")) if f.get("etat") in _WORD else ""


def word(f: dict, doc: dict | None = None) -> str:
    """A fact's state as said: « state unknown » for one the dossier does not know (never shown empty);
    « not composed » for an unreadable its budget held — a query of KQL (DOS5), or F1's summary of reads of
    Azure not composed (DOS4); else its word."""
    state = _state(f)
    if not state:
        return UNKNOWN
    lec = (doc or {}).get("lectures") if isinstance((doc or {}).get("lectures"), dict) else {}
    why = str(f.get("pourquoi") or "")
    if state == ILLISIBLE and (why.startswith(f"{_HELD}:") or f": {_HELD}:" in why     # F2's ratio, of a series held
                               or ((f.get("code"), f.get("id")) == ("F1", "platform_reads")
                                   and lec.get("etat") == NOT_COMPOSED)):
        return NOT_COMPOSED_WORD
    return _WORD[state]


def _family(code) -> str:
    return next((label for prefix, label in FAMILIES if str(code or "").startswith(prefix)), "Other")


def glance(doc: dict) -> str:
    """The line at a glance: one segment by family, the count of each state of its facts, in `WORDS`' order
    — « Platform: 1 unreadable, 4 read · Host: 2 waiting · … ». A fact of a state the dossier does not know
    is « state unknown », never left out."""
    facts = doc.get("faits")
    if not isinstance(facts, list):
        return "Facts: unreadable (the dossier holds no list of facts)"
    by: dict[str, dict[str, int]] = {}
    for f in _facts(doc):
        said = word(f, doc)
        fam = by.setdefault(_family(f.get("code")), {})
        fam[said] = fam.get(said, 0) + 1
    if not by:
        return "Facts: none in the dossier"
    order = [label for _, label in FAMILIES] + ["Other"]
    segments = [f"{fam}: " + ", ".join(f"{by[fam][w]} {w}" for w in WORDS if w in by[fam])
                for fam in order if fam in by]
    return _cut(" · ".join(segments), GLANCE_CUT)


def _cut(text, n: int) -> str:
    s = " ".join(str(text if text is not None else "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def fact_line(f: dict, doc: dict | None = None) -> str:
    """One fact, on one line: its state, its code, what it says, why it is unreadable, whose word it is."""
    line = f"{word(f, doc)} · {f.get('code') or '?'} {f.get('id') or ''}".rstrip()
    if f.get("dit"):
        line += f" — {f['dit']}"
    if f.get("pourquoi") or not _state(f):
        line += f" — why: {f.get('pourquoi') or 'not said'}"
    author = str(f.get("auteur") or "")
    if "forgeable" in author or "provocable" in author:
        line += " [guest, forgeable]" if "forgeable" in author else " [guest, provocable]"
    if str(f.get("mesure") or "").startswith(TO_MEASURE):
        line += " (to measure)"
    return _cut(line, LINE_CUT)


def _when(value):
    from glorfindel.enquiry import catalog
    return catalog._when(value)


def since_of(doc: dict, step: str, at) -> tuple[object, bool]:
    """(from when a fact is this step's, whether strictly after): a step's own pass (`at`, its facts written
    at that moment); the settling, whatever was written after the last step said — what « 1 bis » read
    again, what the settling made unreadable."""
    if step != "settled":
        return _when(at), False
    marks = [w for k, v in (doc.get("etapes") or {}).items() if k in ("0", "1", "2") and (w := _when(v))] \
        if isinstance(doc.get("etapes"), dict) else []
    return (max(marks), True) if marks else (None, False)


def _of_step(f: dict, since, strict: bool) -> bool:
    if not _state(f):
        return True                          # a state the dossier does not know: always said, never hidden
    if since is None:
        return True
    at = _when(f.get("lu_a"))
    return at is not None and (at > since if strict else at >= since)


def facts_said(doc: dict, step: str, at) -> tuple[list[str], int]:
    """(the lines of the facts this step wrote, how many are left): the unknown and the unreadable first,
    then the not composed, the waiting, the read, the empty, the not applicable — each in the order of its
    codes. What the other steps said stays counted in the glance line."""
    since, strict = since_of(doc, step, at)
    own = _OWN.get(step, "")
    ranked = sorted((f for f in _facts(doc) if _of_step(f, since, strict)),
                    key=lambda f: (_RANK[word(f, doc)], not (own and str(f.get("code")).startswith(own)),
                                   str(f.get("code")), str(f.get("id"))))
    return [fact_line(f, doc) for f in ranked[:FACTS_SAID]], max(0, len(ranked) - FACTS_SAID)


def title(doc: dict, step: str) -> str:
    what = "proposal" if doc.get("perimetre") == "proposition" else "isolation"
    marks = [m for m, on in (("exercise", doc.get("source") == "exercise"),
                             ("unattributed", doc.get("attribution") == "unattributed")) if on]
    said = _STEP_SAID.get(step, step)
    lec = doc.get("lectures") if isinstance(doc.get("lectures"), dict) else {}
    if step == "settled" and lec.get("etat") == NOT_COMPOSED:
        said = "settled, its reads of Azure not composed"
    return f"Dossier of the {what}" + (f" ({', '.join(marks)})" if marks else "") + f" · {said}"


def compose(doc: dict, step: str, at) -> tuple[str, str]:
    """(title, text) of the notice of `step`, made at `at`: the glance line, the facts said, what is left.
    Lines joined by a newline; cut and made inert at the post, never here."""
    lines, left = facts_said(doc, step, at)
    text = [glance(doc), *(lines or [NOTHING_NEW])]
    if left:
        text.append(_more(left))
    return title(doc, step), "\n".join(text)


def _more(n: int) -> str:
    return f"+{n} more fact(s) on the console's card"


_MORE = re.compile(r"\+(\d{1,4}) more fact\(s\) on the console's card")


def say(path: Path, doc: dict, step: str, at) -> str:
    """The notice of `step` for the dossier `doc` of file `path`, its pass made at `at`, once per key: where
    it went (`bot`, `webhook`, `queued`, `none`, `already`), or "" when it could not be said — said in the
    log, never raised: a notice never costs the dossier, its pass, nor the cycle."""
    try:
        from glorfindel import vm_notices
        head, text = compose(doc, step, at)
        detail = {"dossier": path.name, "etape": step}
        return vm_notices.say(str(doc.get("resource_id") or ""), key(path.name, doc, step), KIND, head, text,
                              level=LEVEL, detail=detail)
    except Exception as exc:
        log.warning("dossier %s: step %s not said (%s)", path.name, step, type(exc).__name__)
        return ""


# ── At its post: inert, masked, within one message ───────────────────────────────────────────────────

def _fit(head: str, lines: list[str], left: int, esc, limit: int) -> str:
    """`head`, then `lines` (the glance line first) each quoted and escaped by `esc`, within `limit`
    characters: the facts dropped from the end and counted, the glance line cut last; never past `limit`."""
    def built(glance_line: str, facts: list[str], dropped: int) -> str:
        quoted = [glance_line, *facts] + ([_more(dropped)] if dropped else [])
        return head + "".join("\n> " + esc(q) for q in quoted)
    glance_line, facts = (lines[0] if lines else ""), lines[1:]
    for k in range(len(facts), -1, -1):
        msg = built(glance_line, facts[:k], left + len(facts) - k)
        if len(msg) <= limit:
            return msg
    dropped = left + len(facts)
    lo, hi = 0, len(glance_line)
    while lo < hi:                       # the longest cut of the glance line that fits
        mid = (lo + hi + 1) // 2
        if len(built(glance_line[:mid] + "…", [], dropped)) <= limit:
            lo = mid
        else:
            hi = mid - 1
    msg = built(glance_line[:lo] + "…", [], dropped)
    return msg if len(msg) <= limit else msg[:limit]


def _split(notice: dict) -> tuple[list[str], int]:
    """The notice's lines as composed, and the count of the facts left that its last line says."""
    lines = [ln for ln in str(notice.get("text", "") or "").split("\n") if ln.strip()]
    if len(lines) > 1 and (m := _MORE.fullmatch(lines[-1].strip())):
        return lines[:-1], int(m.group(1))
    return lines, 0


def discord_message(notice: dict, icon: str, vm: str) -> str:
    """The notice as the bot posts it in the VM's thread (`notice` already masked: vm_notices._shown)."""
    from glorfindel.chat_text import discord_code, discord_text
    head = f"{icon} **{discord_text(_cut(notice.get('title', ''), 200))}** · {discord_code(vm)}"
    lines, left = _split(notice)
    return _fit(head, lines, left, discord_text, DISCORD_MAX)


def webhook_message(notice: dict, icon: str, vm: str) -> dict:
    """The notice in the webhook's (Slack) format, one line each, within the same limit."""
    from glorfindel.chat_text import webhook_code, webhook_text
    head = f"{icon} *{webhook_text(_cut(notice.get('title', ''), 200))}*  |  `{webhook_code(vm)}`"
    lines, left = _split(notice)
    return {"text": _fit(head, lines, left, webhook_text, DISCORD_MAX)}
