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
A reading again (« 1 bis », at T + 5 and T + 15 min) and a pass of KQL alone (ARM held by its budget) say
nothing of their own: each step says **every fact written since the last step said before it** (`since_of`:
step 1, since step 0; step 2, since step 1; the settling, since the last of them) — what a pass of KQL alone
wrote before step 1, what « 1 bis » and the KQL wrote between 1 and 2, are said by the next step. A notice that
could not be recorded (the store refused) is not a step said: its facts are said by the next one. The key holds
the dossier's file and the moment it was composed: a dossier written again from step 0 (a second cycle of the
same signal) is said again; the same step of the same dossier never twice, after a restart of the watch too
(the notices' store).

**Where.** As every notice: the bot configured, in the VM's thread (`glorfindel/bot.py`, `_post_notices`);
else the webhook; neither, recorded only, and the dossier stays on the console's card. Never a field of the
card's embed: the embed and its signature (`_card_signature`) do not change — the maintainer's choice of Q5,
a long dossier reads better in messages. Not relayed by the webhook when the bot is mute (`RELAY_KINDS`): it
waits for the bot, 24 h at most, and stays on the card.

**What.** Its title (the step, an isolation or a proposal, an exercise, an unattributed detection), then the
line at a glance, as the console composes it (DOS6, eregion_console/dossier_view.py — never imported: D1, the
bot reads no console): one segment by family (Platform, Host, Recurrence, Logins, After the action, Decision,
and Other for a code of none), the state that speaks for it, the unreadable first — « unreadable (n of m) »,
« not composed: ceiling reached » or « not composed: off » for what a budget held, « waiting, N min » since the
signal, else its lead fact's sentence, or « empty », « not applicable ». A state the dossier does not know is
unreadable, with why, never empty. Then at most `FACTS_SAID` facts of this step, the unreadable first; what is
left is counted (« on the console's card »), and the glance line still says what the other steps said. Kept as
written in the notices' store; at its post (`discord_message`, `webhook_message`), each line made inert
(glorfindel/chat_text.py, SEC6: what Azure and the guest wrote — an account, an error — is never Markdown, a link
nor a mention), no subscription's id (MSK3), and the whole within one Discord message (`DISCORD_MAX`, counted in
code points — how Discord counts an emoji is to measure at the bench): a fact that does not fit is dropped from
the end and counted, the glance line cut last.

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
# What a fact « to measure » says it with: the words of DOS4's reads and of DOS5's, as they write them —
# and, for a dossier filed before ENG1m (kept 30 days after its lift), DOS4's words in French.
TO_MEASURE_FILED = "à mesurer"
TO_MEASURE = tuple(sorted({m.split(" (")[0] for m in (*PLATFORM_MEASURE.values(), *GUEST_MEASURE.values())}
                          | {TO_MEASURE_FILED}))

KIND = "dossier"
LEVEL = "info"
DISCORD_MAX = 2000            # Discord's limit of a message's content (the webhook's /slack endpoint too)
FACTS_SAID = 4                # §4.3: the glance line, then at most four facts
LINE_CUT = 300                # a fact's line, as composed (its text and why cut first)
LEAD_CUT = 90                 # a family's lead sentence in the glance line (DOS6's LEAD_MAX)
GLANCE_CUT = 900
STEPS = ("0", "1", "2", "settled")
# The steps said before each: its facts are those written since the last of them said (`since_of`).
PRIOR = {"0": (), "1": ("0",), "2": ("0", "1"), "settled": ("0", "1", "2")}
_STEP_SAID = {"0": "step 0, what the cycle knows", "1": "step 1, the reads of Azure",
              "2": "step 2, the cut settled", "settled": "settled"}
FAMILIES = (("F1", "Platform"), ("F2", "Host"), ("F3", "Recurrence"), ("F4", "Logins"),
            ("F5", "After the action"), ("F6", "Decision"))
OTHER = "Other"
# The words of the console (DOS6): the dossier's five states, and « not composed » for an unreadable a budget held.
HELD = "held"
WORDS = {LU: "read", VIDE: "empty", SANS_OBJET: "not applicable", ILLISIBLE: "unreadable", EN_ATTENTE: "waiting"}
RANK = (ILLISIBLE, HELD, EN_ATTENTE, LU, VIDE, SANS_OBJET)      # what speaks for a family, what is said first
_HELD = BUDGET_HELD.split(":")[0]         # « not composed »: DOS5's reason when its budget held, or is off
CEILING = f"{_HELD}: ceiling reached"
OFF = f"{_HELD}: off"
# The leads of a family all read (DOS6's LEADS): the fact whose sentence speaks for it.
LEADS = {"F1": ("backup_job", "reboot", "health_events", "extensions_log", "availability", "guest_context"),
         "F2": ("host_vs_guest", "host_metric", "guest_series"),
         "F3": ("recurrence", "recurrence_vs_backup", "past_cards"),
         "F4": ("ssh_accepted", "ssh_failed", "model_saw_auth"),
         "F5": ("drain", "own_operations", "verification"),
         "F6": ("decision", "model", "gates")}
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


def _known(f: dict) -> bool:
    return f.get("etat") in WORDS


def _off(why: str) -> bool:
    """A budget turned off, not held: its reason names its variable at 0, or says « off » (DOS6's rule)."""
    return bool(re.search(r"=0(?!\d)", why) or re.search(r"\boff\b", why, re.I))


def _not_composed(why: str) -> str:
    return OFF if _off(why) else CEILING


def state_of(f: dict, doc: dict | None = None) -> tuple[str, str, str]:
    """(its state, its word, why) as the console says them: a state the dossier does not know is unreadable,
    with why, never empty; an unreadable a budget held is « not composed » — a query of KQL (DOS5), or F1's
    summary of reads of Azure not composed (DOS4)."""
    etat, why = str(f.get("etat") or ""), str(f.get("pourquoi") or "")
    if not _known(f):
        etat, why = ILLISIBLE, f"unknown state '{_cut(etat, 40)}'" + (f": {why}" if why else "")
    elif etat == ILLISIBLE and not why:
        why = "no reason said"
    lec = (doc or {}).get("lectures") if isinstance((doc or {}).get("lectures"), dict) else {}
    if etat == ILLISIBLE and (why.lower().startswith(_HELD) or ((f.get("code"), f.get("id")) == ("F1", "platform_reads")
                                                               and lec.get("etat") == NOT_COMPOSED)):
        return HELD, _not_composed(why), why
    return etat, WORDS[etat], why


def _family(code) -> str:
    return next((prefix for prefix, _ in FAMILIES if str(code or "").startswith(prefix)), "?")


def _waited(doc: dict, at) -> str:
    t, now = _when(doc.get("T")), _when(at)
    if t is None or now is None:
        return ""
    return f", {int(max(0.0, (now - t).total_seconds()) // 60)} min"


def _segment(code: str, label: str, facts: list[dict], doc: dict, at) -> str:
    """One family's segment, as DOS6's console composes it: the state that speaks for it, and what it says."""
    views = [(f, *state_of(f, doc)) for f in facts]
    states = [s for _, s, _, _ in views]
    state = next(s for s in RANK if s in states)
    if state == ILLISIBLE:
        n = states.count(ILLISIBLE)
        said = WORDS[ILLISIBLE] + (f" ({n} of {len(facts)})" if len(facts) > 1 else "")
    elif state == HELD:
        held = [w for _, s, w, _ in views if s == HELD]
        said = CEILING if CEILING in held else held[0]
    elif state == EN_ATTENTE:
        said = WORDS[EN_ATTENTE] + _waited(doc, at)
    elif state == LU:
        read = [f for f, s, _, _ in views if s == LU]
        lead = next((f for i in LEADS.get(code, ()) for f in read if f.get("id") == i), read[0])
        said = _cut(lead.get("dit"), LEAD_CUT) or WORDS[LU]
    else:
        said = WORDS[state]
    return f"{label}: {said}"


def glance(doc: dict, at=None) -> str:
    """The line at a glance: one segment by family the dossier holds, in their order, then Other — « Platform:
    unreadable (1 of 10) · Host: waiting, 3 min · Logins: <its lead sentence> · … »."""
    facts = doc.get("faits")
    if not isinstance(facts, list):
        return "Facts: unreadable (the dossier holds no list of facts)"
    facts = _facts(doc)
    if not facts:
        return "Facts: none in the dossier"
    segments = [_segment(code, label, mine, doc, at) for code, label in FAMILIES
                if (mine := [f for f in facts if _family(f.get("code")) == code])]
    if loose := [f for f in facts if _family(f.get("code")) == "?"]:
        segments.append(_segment("?", OTHER, loose, doc, at))
    return _cut(" · ".join(segments), GLANCE_CUT)


def _cut(text, n: int) -> str:
    s = " ".join(str(text if text is not None else "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def fact_line(f: dict, doc: dict | None = None) -> str:
    """One fact, on one line: its state, its code, whose word it is, what it says, why. The author beside the code,
    apart from the why (DOS9, #1485: « [guest, forgeable] » after the why read as part of the refusal)."""
    state, said, why = state_of(f, doc)
    line = f"{said} · {f.get('code') or '?'} {f.get('id') or ''}".rstrip()
    author = str(f.get("auteur") or "")
    if "forgeable" in author or "provocable" in author:
        line += " [guest, forgeable]" if "forgeable" in author else " [guest, provocable]"
    if f.get("dit"):
        line += f" — {f['dit']}"
    if why:
        line += f" — why: {why}"
    if str(f.get("mesure") or "").startswith(TO_MEASURE):
        line += " (to measure)"
    return _cut(line, LINE_CUT)


def _when(value):
    from glorfindel.enquiry import catalog
    return catalog._when(value)


def since_of(name: str, doc: dict, step: str, at) -> tuple[object, bool]:
    """(from when a fact is this step's, whether strictly after): after the mark of the last step said before
    it (`PRIOR`; `etapes`) — what a pass of KQL alone, « 1 bis », the KQL between two steps or the settling
    wrote since — and a step whose notice was never recorded is not one said: its facts go to the next.
    Step 0, or none said before: every fact."""
    from glorfindel import vm_notices
    etapes = doc.get("etapes") if isinstance(doc.get("etapes"), dict) else {}
    marks = [w for p in PRIOR.get(step, ()) if (w := _when(etapes.get(p))) is not None
             and vm_notices.said(key(name, doc, p)) is not None]
    return (max(marks), True) if marks else (None, False)


def _of_step(f: dict, since, strict: bool) -> bool:
    if not _known(f):
        return True                          # a state the dossier does not know: always said, never hidden
    if since is None:
        return True
    at = _when(f.get("lu_a"))
    return at is not None and (at > since if strict else at >= since)


def facts_said(name: str, doc: dict, step: str, at) -> tuple[list[str], int]:
    """(the lines of the facts of this step, how many are left): the unreadable first, then the not composed,
    the waiting, the read, the empty, the not applicable — each in the order of its codes. What the other steps
    said stays in the glance line."""
    since, strict = since_of(name, doc, step, at)
    own = _OWN.get(step, "")
    ranked = sorted((f for f in _facts(doc) if _of_step(f, since, strict)),
                    key=lambda f: (RANK.index(state_of(f, doc)[0]), not (own and str(f.get("code")).startswith(own)),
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


def compose(name: str, doc: dict, step: str, at) -> tuple[str, str]:
    """(title, text) of the notice of `step`, made at `at`: the glance line, the facts said, what is left.
    Lines joined by a newline; cut and made inert at the post, never here."""
    lines, left = facts_said(name, doc, step, at)
    text = [glance(doc, at), *(lines or [NOTHING_NEW])]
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
        head, text = compose(path.name, doc, step, at)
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
    """The notice's lines as composed — the glance line and `FACTS_SAID` facts at most, the others counted (a
    store written by another hand) — and the count of the facts left that its last line says."""
    lines = [ln for ln in str(notice.get("text", "") or "").split("\n") if ln.strip()]
    left = 0
    if len(lines) > 1 and (m := _MORE.fullmatch(lines[-1].strip())):
        lines, left = lines[:-1], int(m.group(1))
    kept = lines[:FACTS_SAID + 1]
    return kept, left + len(lines) - len(kept)


def discord_message(notice: dict, icon: str, vm: str) -> str:
    """The notice as the bot posts it in the VM's thread (`notice` already masked: vm_notices._shown)."""
    from glorfindel.chat_text import discord_code, discord_text
    head = f"{icon} **{discord_text(_cut(notice.get('title', ''), 200))}** · {discord_code(_cut(vm, 100))}"
    lines, left = _split(notice)
    return _fit(head, lines, left, discord_text, DISCORD_MAX)


def webhook_message(notice: dict, icon: str, vm: str) -> dict:
    """The notice in the webhook's (Slack) format, one line each, within the same limit."""
    from glorfindel.chat_text import webhook_code, webhook_text
    head = f"{icon} *{webhook_text(_cut(notice.get('title', ''), 200))}*  |  `{webhook_code(_cut(vm, 100))}`"
    lines, left = _split(notice)
    return {"text": _fit(head, lines, left, webhook_text, DISCORD_MAX)}


