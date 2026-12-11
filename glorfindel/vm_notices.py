"""What the watch says of a VM outside a card: a notice, once per key, in the VM's Discord thread
when the bot is configured, else by the webhook (DRN2, #754).

On the bench, 12/11, the session cut of gondolin's isolation ran 304 s on Azure: the autonomous
isolation's notification said « coupure en attente … suivie », the reassertion read it drained at
the next pass — and no message ever said so. A notice closes what an announcement left open:

- **once per key** (`key`: what it closes, its nonce in it — the cut's `asked_at`): recorded in
  `~/.glorfindel/vm_notices.jsonl` before it goes anywhere; a second `say` of the same key says
  nothing, after a restart of the watch too. A webhook that fails is not tried again — a short 429
  waited for once (`_post`) — but where the bot is configured and mute (JUG2, JUG2b, below).
- **where**: the bot configured (`escalations.discord_bot_configured`), the bot posts it in the
  VM's thread (glorfindel/bot.py, `_post_notices`: the notices it posted kept in
  `bot_notices_posted.json`); else the webhook (GLORFINDEL_WEBHOOK_URL); neither, it is recorded
  only (`via: none`), and what it says stays on the console's card.
- **what**: a title and a text written by Glorfindel, with names from Azure (a VM's, a status) —
  made inert at the post (glorfindel/chat_text.py, SEC6), never before: the store keeps the text.

**It decides nothing.** The watch writes it, but the console and the bot mount `~/.glorfindel`
writable too (docs/design/file-actions-signee.md §1.5): a writer of theirs could add a notice, or
remove one. So a notice only tells whether a closure was said — never an outcome: the cut's
outcome is the one read on Azure, written in the isolation's state (glorfindel/drain_watch.py).
Forged, a notice can silence a closure (its key taken first) or have one said twice (its line
removed), or have the bot post an escaped text in a VM's thread; never declare a session cut (DRN2
review; docs/design/modele-de-menace.md, until FS1f). A store unreadable (bytes that are not
UTF-8) is read line by line, what does not read skipped: a closure may be said twice, never block
the follow of the cuts.

**An autonomous action's announcement** (JUG1, #760) goes the same way: `escalations.notify_action`
says it under the action's key (`escalations.executed_key`), kind `autonomous_action` — the bot
posts it in the VM's thread, beside the action's card to judge; without the bot, the webhook carries
it as it always did (its own message, `webhook`), the card's own notification quiet. Forged, a notice
of that key silences the announcement, never the card: the card decides on its own store.

**The bot mute, the webhook says it** (JUG2, #765). The bot configured but its container stopped, the
announcement waited for it, and a notice older than 24 h was lost. The bot now writes its heartbeat at
each turn (glorfindel/bot_beat.py); the watch reads it:

- **before saying an action** (`say`): the bot mute (no beat, or one older than
  `bot_beat.MUTE_AFTER_S`) and a webhook set, the notice is recorded `via: webhook`, `relayed`
  (when, why, whether it pinged), and the webhook says it in the channel — on a Discord webhook by
  Discord's own endpoint, the role `DISCORD_PING_ROLE` pinged, no other mention allowed
  (`allowed_mentions`), the text escaped as the bot escapes it; on another (Slack, Teams), its
  Slack message, no ping (a Discord role means nothing there);
- **at the passes after** (`relay_pass`, the watch's housekeeping, every ~1 min): a notice of an
  action left to the bot that the bot has not posted (its key absent from `bot_notices_posted.json`)
  goes by the webhook the same way when the bot reads mute — or, whatever its beat says, once it is
  older than `CONFIRM_S` (10 min): a beat forged fresh only delays. Within 24 h, as the bot's own.

Once per action: the notice rewritten `via: webhook` before the webhook is called, the bot does
not post it (`for_bot`, and read again before it posts one), after its return too. The card to judge
is the bot's to post at its return, in the VM's thread, with its buttons — without the ping when the
webhook pinged for it (`relayed_ping`). The webhook pings no one when the bot posted the card already
(its id in `bot_posted.json`): one ping per action. These two stores of the bot, and its beat,
decide only the announcement's path and its ping — never the card, written first, nor any state
(DRN2).

**A webhook that fails is never counted as said** (JUG2 review). Only a 2xx answer is a post
(`_post`); then the notice is noted `relayed.sent`, and only a notice noted sent silences the card's
ping. Refused (a 404, a 500), unreachable, or rate limited (a 429 waited for once when it asks no
longer than `RETRY_MAX_S`), the notice goes back to the bot (`via: bot`, `relayed` removed): the next
pass tries again, or the bot posts it and its card pings at its return — a rare double rather than a
silence. A pass spaces its posts (`RELAY_SPACING_S`) and leaves the rest to the next one after a 429.
A mark never noted sent (the watch stopped mid-send, its note refused) is taken back after
`RESEND_AFTER_S`.

**A cut's closure falls back too** (JUG2b, #768, decided by Jonathan on 12/11): every closure of a
session cut (DRN2, kind `drain_closed`: drained, refused, sessions left open, never ended, no longer
followed — a drained one too) goes the same way as an action's announcement (`RELAY_KINDS`): the same
beat, the same passes, a webhook that fails gives it back to the bot, once per closure. But `say`
never posts it: said from the reassertion, under its VM's lock, it is recorded for the bot, and the
bot mute, the next `relay_pass` says it — about a minute later (two when a pass still runs), in
its own thread (JUG2b review: a webhook never holds the lock, an isolation of the same VM nor the
reassertion). **Never a ping**:
only an action taken alone pings (JUG1). It decides nothing either: the cut's outcome is the one read
on Azure, in the isolation's state.

**The fallback never holds the watch** (JUG2b). The watch runs `relay_pass` in a thread of its own
(glorfindel/cli.py, `_relay_notices`), one pass at a time (`_PASS`, and the thread not started again
while one runs): its loop — `runs/` read, its heartbeat, the reassertion, the TTL, « Verify » — never
waits for a webhook. Each POST is bounded: `CONNECT_TIMEOUT_S` to connect, `READ_TIMEOUT_S` to read,
and `POST_DEADLINE_S` for the whole of it, the name's resolution included (`_send`: the POST in a
thread its caller waits for). A pass stops at the first webhook rate limited, refusing them all (a
401, 403, 404 or 410: a webhook deleted refuses the next ones too), unreachable, that nothing reached,
or unanswered within the deadline (`STOPS_THE_PASS`):
the rest goes back to the bot, or to the next pass; and it starts no post once it has run
`RELAY_PASS_BUDGET_S`. A pass therefore lasts at most the budget and
one notice — 0.5 s of spacing, a POST, a short 429's wait, a second POST: some 86 s, in its own
thread. **The tries of a notice are capped**: a post that may have been delivered — a read timeout,
the connection cut once sent, a 5xx — counts a try, and so does a 4xx of its own (a 400, a 413: that
notice refused, not the webhook — the pass goes on, and the notice gives way in the end) (`tries`,
beside `relayed`, which goes when the notice goes back to the bot; a mark taken back counts one too);
after `RELAY_MAX_TRIES` the webhook says it no more, said once in the log: the notice waits for the
bot. A post that left nothing — the name not resolved, the connection refused or not made in time
(`_nothing_sent`) — and a refusal of the whole webhook (401, 403, 404, 410, a 429) count none: a
network cut, however long, stops the passes, never the fallback. **A post past `POST_DEADLINE_S`
settles its notice itself** (JUG2b review, round 3): the deadline stops waiting for it, not the post,
which may still deliver (an IPv6 route that loses its packets, then the IPv4; a dead resolver first in
resolv.conf). `_post` answers `pending`: the pass stops, no try, the mark kept — the notice is not due
again, the next ones go at the next pass. When the post ends, its own thread settles the notice
(`_settler`) by the usual rule: a late 2xx noted sent, nothing sent given back without a try, a read
timeout or a 5xx a try. Only under the mark it was posted with: a notice marked again, taken back or
settled since is left as it is. A post that never ends is the mark's take-back's, after
`RESEND_AFTER_S` (a try).

**Without the bot, no webhook waited for where it must not be** (JUG2c, #788). The bot not
configured, a cut's closure went by the webhook from `say`, under its VM's lock, and every card the
reassertion writes by `escalations._notify` (`requests.post`, its name's resolution unbounded) from its
thread. Now, where no webhook may be waited for (`must_defer`: this thread holds a VM's lock —
`locks.holds_vm_lock` — or runs the reassertion's pass — `deferred`, set by `reassert_pass`), nothing
is posted: the notice is queued (`via: outbox`, `queued`), once by its key — a closure's, or
`card:<id>` for a card (`queue_card`, kind `escalation`). A pass posts it (`relay_pass`, bot or no
bot), bounded as every post: at once in the watch (`serve`: a notice queued starts a pass in a thread
of its own, `_kick`; a pass running starts one more at its end), else at its next relay pass. Its
message is the one it always had, written at its post — never a payload kept in the store, which the
console and the bot write too: a card's as `_notify` writes it (`escalations.card_payload`), another's
in the webhook's format; never a ping. A 2xx notes it sent, never said again; refused, unreachable or
rate limited, it goes back to the queue (`_back`), not to an absent bot, with the same tries and their
cap — at the cap no pass posts it, and the log says it is shown on the console only (`_count_try`). A
notice posted at once before (`via: webhook`, never queued) is never taken up. The store refused, a
card is posted from a thread nobody waits for. Elsewhere — the graph's cycle, the console, the CLI
outside a lock — a card still goes at once, bounded as every post since JUG2d (#799: `post_webhook`
from `escalations._notify`, the name's resolution included — `requests.post(…, timeout=5)` did not
bound it): one post, never queued, never posted again. The CLI under a VM's lock: `check-ttl` (from cron, no watch
there) writes its card under it, queued, and runs a relay pass before it ends, outside the lock
(glorfindel/cli.py, `_post_queued_notices` — JUG2c review); no other command writes a card or a
closure under a VM's lock. Limits: a queued notice whose answer was lost (a read timeout, a 5xx) is
said again, `RELAY_MAX_TRIES` times at most, then only on the console's card; a post still running
when `check-ttl` ends is cut with it, its mark taken back by a later pass (`RESEND_AFTER_S`, a try); a
notice queued by another process than the watch, and not posted by it, waits for the watch's next pass.

Known limits: a webhook that delivered but whose answer was lost has the notice said again, an
action's ping with it, `RELAY_MAX_TRIES` times at most; then it is the bot's (an action's card is
in the console). A post pending longer than `RESEND_AFTER_S` has its mark taken back and the notice
said again: if the first one delivered after all, said twice, its ping with it (a try counted, the cap
holds); and while a post is pending, the bot back posts the card with its ping (the webhook's not yet
noted): two pings when the post delivers.
A post of the bot in flight while the watch relays (the beat aged, or `CONFIRM_S`
reached, during a `thread.send` held by Discord's rate limits) says the announcement twice, in the
thread and in the channel; the same race on the card's post can ping twice. A notice forged in the
store under an action's key, relayed and noted sent, silences the announcement and can silence the
card's ping too — never the card. A notice forged with its tries at the cap silences the fallback the
same way, never the bot's post.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

_STORE = Path.home() / ".glorfindel" / "vm_notices.jsonl"
# JUG2: what the bot posted, read by the watch to know what it still has to say — the bot's own
# stores (glorfindel/bot.py, `_NOTICES_POSTED_STORE`, `_POSTED_STORE`), the same files. FS1i (#1770): in the
# bot's directory (glorfindel/bot_beat.py, STATE_DIR), read-only here; absent (the bot not started since the
# upgrade), where they lay before (``~/.glorfindel``, `_bot_read`).
_BOT_NOTICES_POSTED = Path("runs") / "bot" / "state" / "bot_notices_posted.json"
_BOT_CARDS_POSTED = Path("runs") / "bot" / "state" / "bot_posted.json"
# The kind of an autonomous action's announcement (escalations.EXECUTED_TYPE).
ACTION_KIND = "autonomous_action"
# The kind of a session cut's closure (glorfindel/drain_watch.py, DRN2).
CLOSURE_KIND = "drain_closed"
# What falls back on the webhook when the bot is mute: an action's announcement (JUG2), a cut's
# closure (JUG2b). Only the first pings.
RELAY_KINDS = (ACTION_KIND, CLOSURE_KIND)
# JUG2c (#788): a card's notification queued for the webhook, the bot not configured — said where no
# webhook may be waited for (`must_defer`): the card's message as `escalations._notify` writes it.
CARD_KIND = "escalation"
# DOS7 (#1321): a dossier's settled step (glorfindel/dossier_notice.py) — its lines kept at its post, within
# one Discord message; never relayed when the bot is mute (it waits for the bot, and stays on the card).
DOSSIER_KIND = "dossier"
# A notice queued for the webhook (`queued`): `via: outbox` until a pass of the watch posts it.
OUTBOX = "outbox"
QUEUED_WHY = "deferred"
# An announcement left to the bot and still not posted this long after goes by the webhook, whatever
# the bot's beat says (JUG2): a beat forged fresh delays the announcement, never silences it.
CONFIRM_S = 600
# As the bot (glorfindel/bot.py, `_NOTICE_MAX_AGE_H`): an older announcement is not said late.
RELAY_MAX_AGE_H = 24
# JUG2 review: between two relayed announcements of one pass (Discord's webhooks take some 5
# requests in 2 s); a 429 is waited for once when it asks no longer than RETRY_MAX_S, else the rest
# of the pass waits for the next one.
RELAY_SPACING_S = 0.5
RETRY_MAX_S = 5.0
# A notice marked relayed but never noted sent (the watch stopped mid-send, its note refused) is
# taken back this long after: said again rather than never.
RESEND_AFTER_S = 120
# JUG2b (#768): each POST bounded — to connect and to read (requests' own timeouts), and the whole of
# it, the name's resolution included, by the deadline its caller waits for (`_send`).
CONNECT_TIMEOUT_S = 5.0
READ_TIMEOUT_S = 5.0
POST_DEADLINE_S = 10.0
# A pass starts no post once it has run this long: the rest goes back to the bot, or the next pass.
RELAY_PASS_BUDGET_S = 60.0
# A relayed notice whose post may have been delivered without its answer (unreachable, a 5xx), or
# that the webhook refused for itself (a 400, a 413), is tried this many times at most: then it waits
# for the bot, no new webhook (an action's ping each try).
RELAY_MAX_TRIES = 3
# The answers that refuse the whole webhook, not one notice: a token revoked, a webhook deleted, a
# channel archived (Slack's 410).
WEBHOOK_REFUSALS = (401, 403, 404, 410)
# What a post answered: `sent` (2xx), `limited` (a 429 still refused), `refused` (401, 403, 404, 410:
# the webhook refuses them all), `rejected` (another 4xx: this notice refused), `unsent` (nothing left:
# the name not resolved, the connection refused or not made in time), `pending` (no answer within the
# deadline: the post goes on in its thread, and settles its notice when it ends — JUG2b review, round
# 3), `failed` (a 5xx, an odd answer), `unreachable` (the read timed out, or the connection cut once
# the request was sent). `failed` and `unreachable` may have been
# delivered, `rejected` is the notice's own: they count a try (JUG2b review: a network cut no longer
# silences the fallback, a notice the webhook refuses gives way to the next).
COUNTS_A_TRY = ("failed", "unreachable", "rejected")
# What stops a pass: the next posts would go to the same webhook (JUG2b review).
STOPS_THE_PASS = ("pending",          # its post past the deadline, settled at its end (round 3)
                  "limited",
                  "unsent",           # nothing left: the network, the name
                  "unreachable",
                  "refused")          # a webhook deleted (404) refuses the next ones as well (not "rejected")
_sleep = time.sleep
_monotonic = time.monotonic
_PASS = threading.Lock()        # one relay pass at a time, whoever calls it
# JUG2c: the watch serves the queue (`serve`): a notice queued starts a pass in a thread of its own
# (`_kick`) — said within seconds, never waited for. Elsewhere (the CLI, a test), the watch's next
# pass says it.
_SERVED = False
_KICKED = threading.Event()     # a notice queued since the pass that runs read the store
_DEFER = threading.local()      # `deferred()`: this thread waits for no webhook
# The notices kept, newest last: a key older than these could be said again — a cut's closure is
# written in the isolation's state long before (glorfindel/drain_watch.py).
KEPT = 500
# What a notice's level shows: (Discord, the webhook's Slack format).
LEVELS = {"ok": ("✅", ":white_check_mark:"), "failed": ("🚨", ":rotating_light:"),
          "unknown": ("⚠️", ":warning:"),
          "info": ("📋", ":clipboard:")}       # DOS7: a dossier's step — facts, never an outcome


def _lock():
    from glorfindel.response.locks import _file_lock
    return _file_lock(_STORE.with_name(_STORE.name + ".lock"))


# SEC-M (audit of 04/12, V-18): the store read bounded — KEPT notices of a few hundred bytes each, far below. A link,
# a pipe, or a file past it, refused: no notice read, said once; the next record rewrites the store, trimmed to KEPT.
NOTICES_BYTES = 4 * 1024 * 1024
_REFUSAL_SAID: set[str] = set()


def _read() -> list[dict]:
    from eregion_core import channel_reader
    try:
        data = channel_reader.read_file(_STORE, NOTICES_BYTES)
    except FileNotFoundError:
        return []
    except channel_reader.Refused as exc:
        if str(exc) not in _REFUSAL_SAID:
            _REFUSAL_SAID.add(str(exc))
            log.warning("%s: %s — no notice read (SEC-M)", _STORE.name, exc)
        return []
    out = []
    # Bytes that are not UTF-8 (a store damaged or written by another hand) never stop a reader:
    # replaced, their line no longer reads as JSON and is skipped (DRN2 review).
    for line in data.decode("utf-8", errors="replace").splitlines():
        try:
            n = json.loads(line)
        except ValueError:
            continue
        if isinstance(n, dict) and isinstance(n.get("key"), str):
            out.append(n)
    return out


def said(key: str) -> dict | None:
    """The notice recorded under `key`, or None."""
    return next((n for n in _read() if n["key"] == key), None)


def _record(notice: dict) -> bool:
    """Under the store's lock: the notice appended, False when its key is already there."""
    from glorfindel.response.state import _atomic_write_text
    with _lock():
        notices = _read()
        if any(n["key"] == notice["key"] for n in notices):
            return False
        notices = (notices + [notice])[-KEPT:]
        _atomic_write_text(_STORE, "\n".join(json.dumps(n, default=str) for n in notices) + "\n")
    return True


def _where() -> str:
    from glorfindel.escalations import discord_bot_configured
    if discord_bot_configured():
        return "bot"
    return "webhook" if os.environ.get("GLORFINDEL_WEBHOOK_URL", "") else "none"


# ── JUG2c (#788): where no webhook is waited for ───────────────────────────────────────────────

@contextlib.contextmanager
def deferred():
    """This thread waits for no webhook while it runs (the reassertion's pass: glorfindel/reassert.py):
    what it would post is queued for a pass of the watch (`must_defer`)."""
    depth = getattr(_DEFER, "d", 0)
    _DEFER.d = depth + 1
    try:
        yield
    finally:
        _DEFER.d = depth


def must_defer() -> bool:
    """A webhook would hold what must never wait for it: the lock of a VM (`_vm_lock`, an isolation
    of the same VM behind it), or the reassertion's pass (`deferred`) — JUG2c."""
    from glorfindel.response.locks import holds_vm_lock
    return getattr(_DEFER, "d", 0) > 0 or holds_vm_lock()


def serve(on: bool = True) -> None:
    """The watch's (glorfindel/cli.py): a notice queued starts a pass at once, in its own thread."""
    global _SERVED
    _SERVED = bool(on)


def _start_pass() -> None:
    threading.Thread(target=_kicked_pass, daemon=True, name="notice-outbox").start()


def _kicked_pass() -> None:
    try:
        relay_pass()
    except Exception as exc:          # a notice never stops the watch: the next pass says it
        log.warning("notices: queued pass failed (%s)", exc)


def _kick() -> None:
    """A notice queued: a pass now, in a thread of its own, where the watch serves the queue; a pass
    already running starts one more at its end (`relay_pass`). Never waits."""
    _KICKED.set()
    if _SERVED:
        _start_pass()


# The fields of a card its queued notification is written from, at its post (`_outbox_payload`).
CARD_FIELDS = ("id", "resource_id", "action", "escalation_type", "ttp", "severity", "reason", "run_id",
               "rule_title")     # RTT1a: a cloud card's title, the head of its webhook message


def queue_card(esc: dict) -> str:
    """A card's notification queued for the webhook (JUG2c): the bot not configured, said where no
    webhook may be waited for (`must_defer`: under a VM's lock, in the reassertion's pass). Recorded
    once, by the card's id, `via: outbox` — a pass of the watch posts it, bounded (`_post`), and
    settles it (`relay_pass`). The store refused (a full disk): posted from a thread of its own, never
    waited for (`detached`) — said rather than never. Never raises."""
    from glorfindel.escalations import escalation_label
    card = {k: esc.get(k) for k in CARD_FIELDS}
    key = f"card:{esc.get('id') or '?'}"
    notice = {"key": key, "resource_id": str(esc.get("resource_id") or ""), "kind": CARD_KIND,
              "title": escalation_label(esc), "text": str(esc.get("reason") or ""),
              "level": "failed", "via": OUTBOX, "queued": True,
              "at": datetime.now(timezone.utc).isoformat(), "detail": {"card": card}}
    try:
        recorded = _record(notice)
    except Exception as exc:
        log.warning("notice %s: not queued (%s) — posted from its own thread", key, exc)
        try:
            payload = _outbox_payload(notice)
            threading.Thread(target=post_webhook, args=(payload, key), daemon=True,
                             name="notice-detached").start()
        except Exception as exc2:     # a notification never stops the agent
            log.warning("notice %s: not posted (%s)", key, exc2)
            return "none"
        return "detached"
    if not recorded:
        return "already"
    _kick()
    return "queued"


def _outbox_payload(notice: dict) -> dict:
    """A queued notice's message, written at its post as it would have been at once: a card's as
    `escalations._notify` writes it (escaped, masked: SEC6, MSK3), another notice's in the webhook's
    format (`webhook_payload`). Never from a payload kept in the store — the console and the bot
    write it too (DRN2): a forged notice posts only escaped text."""
    if notice.get("kind") == CARD_KIND:
        card = (notice.get("detail") or {}).get("card")
        if isinstance(card, dict):
            from glorfindel.escalations import card_payload
            try:
                return card_payload(card)
            except Exception as exc:
                log.warning("notice %s: card message unwritable (%s)", notice.get("key"), exc)
    return webhook_payload(notice)


def _back(n: dict) -> str:
    """Where a notice goes back to when its post did not end in a 2xx: the queue for a notice queued
    for the webhook (JUG2c), the bot for one the webhook relays (JUG2)."""
    return OUTBOX if n.get("queued") is True else "bot"


def say(resource_id: str, key: str, kind: str, title: str, text: str, level: str = "unknown",
        detail: dict | None = None, webhook: dict | None = None) -> str:
    """Say `text` of `resource_id`'s VM once for `key`: where it went (`bot`, `webhook`, `none`), or
    `already` when that key was said. Raises OSError when the store cannot be written (a full disk):
    the caller says it again at its next pass. `detail`: what it says, for the console — never read
    back as an outcome. `webhook`: the webhook's message when the caller has its own (an autonomous
    action's announcement, as it always was: JUG1), else `webhook_payload`.

    JUG2c (#788): where no webhook may be waited for (`must_defer`: a VM's lock held — a cut's
    closure, said by the reassertion under it —, or the reassertion's pass), nothing is posted here:
    a notice for the webhook is queued (`via: outbox`, `queued`, answer `queued`) and an action left
    to a mute bot recorded for it — a pass of the watch says them, in its own thread (`_kick`,
    `relay_pass`)."""
    defer = must_defer()
    notice = {"key": key, "resource_id": resource_id, "kind": kind, "title": title, "text": text,
              "level": level if level in LEVELS else "unknown", "via": _where(),
              "at": datetime.now(timezone.utc).isoformat()}
    if detail:
        notice["detail"] = detail
    # Only an action's announcement is posted at once (JUG2): a cut's closure, said from the
    # reassertion under its VM's lock, is recorded for the bot — the bot mute, the next relay pass
    # says it, in its own thread (JUG2b review: a webhook never holds the lock nor the reassertion).
    why = relay_reason() if notice["via"] == "bot" and kind == ACTION_KIND else ""
    why = "" if defer else why        # the bot mute, a pass of the watch relays it (JUG2c)
    if defer and notice["via"] == "webhook":
        notice["via"], notice["queued"] = OUTBOX, True      # a pass of the watch posts it (JUG2c)
    if why:
        _mark_relayed(notice, why)
    if not _record(notice):
        return "already"
    if notice.get("queued"):
        _kick()
        return "queued"
    if defer and notice["via"] == "bot" and kind in RELAY_KINDS:
        _kick()                       # the bot mute, a pass relays it now, in its own thread
        return "bot"
    if why:
        # Sent, it is noted sent; refused or unreachable, the notice goes back to the bot — the
        # next pass tries again, or the bot posts it at its return (JUG2 review: never a silence).
        result = _post(*fallback(notice), on_late=_settler(notice))
        _settle({key: result})
        return {"sent": "relayed", "pending": "pending"}.get(result, "bot")
    if notice["via"] == "webhook":
        post_webhook(webhook or webhook_payload(notice), key)
    return notice["via"]


# ── JUG2 (#765): the bot mute, the webhook says the action ──────────────────────────────────────

def relay_reason(now: datetime | None = None) -> str:
    """Why an autonomous action's announcement goes by the webhook rather than the bot — the bot
    configured, a webhook set, and the bot mute (glorfindel/bot_beat.py: `absent`, `stale`…) — or ""."""
    from glorfindel import bot_beat
    from glorfindel.escalations import discord_bot_configured
    if not (discord_bot_configured() and os.environ.get("GLORFINDEL_WEBHOOK_URL", "")):
        return ""
    return bot_beat.mute(now)


def _ping_role() -> str:
    role = os.environ.get("DISCORD_PING_ROLE", "").strip()
    return role if role.isdigit() else ""


def _discord_url(url: str) -> str:
    """A Discord webhook's own endpoint (its `/slack` or `/github` suffix taken off), or "" when
    `url` is not a Discord webhook."""
    from urllib.parse import urlsplit, urlunsplit
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return ""
    if parts.scheme != "https" or not (host in ("discord.com", "discordapp.com")
                                       or host.endswith((".discord.com", ".discordapp.com"))):
        return ""
    path = parts.path.rstrip("/")
    if not re.match(r"/api(/v\d+)?/webhooks/", path):
        return ""
    for suffix in ("/slack", "/github"):
        if path.endswith(suffix):
            path = path[: -len(suffix)]
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def _card_posted(card: str) -> bool:
    """The bot posted this card already (its id in its `bot_posted.json`): its ping went."""
    if not card:
        return False
    try:
        return card in {str(i) for i in json.loads(_bot_read(_BOT_CARDS_POSTED))}
    except (OSError, ValueError, TypeError):
        return False


def _bot_posted_notices() -> set[str]:
    try:
        return {str(k) for k in json.loads(_bot_read(_BOT_NOTICES_POSTED))}
    except (OSError, ValueError, TypeError):
        return set()


def _bot_read(path: Path) -> str:
    """A store of the bot, or — absent: the bot not started since FS1i (#1770) — the one it wrote before, in
    ``~/.glorfindel``: what it posted is never said again by the webhook for want of it."""
    try:
        return path.read_text()
    except FileNotFoundError:
        return (Path.home() / ".glorfindel" / path.name).read_text()


def _mark_relayed(notice: dict, why: str, now: datetime | None = None) -> None:
    """The notice goes by the webhook: said so in it, with whether the role is pinged — an action's
    announcement only (a cut's closure never pings: JUG1, JUG2b), a Discord webhook, a role set, the
    card not already posted by the bot (one ping per action)."""
    ping = bool(notice.get("kind") == ACTION_KIND
                and _ping_role() and _discord_url(os.environ.get("GLORFINDEL_WEBHOOK_URL", ""))
                and not _card_posted(str((notice.get("detail") or {}).get("card") or "")))
    if notice.get("queued") is True:
        ping = False                  # queued for the webhook, the bot not configured: never a ping (JUG2c)
    notice["via"] = "webhook"
    notice["relayed"] = {"at": (now or datetime.now(timezone.utc)).isoformat(), "why": why, "ping": ping}


_RELAY_LINE = ("The Discord bot is silent: announced here by the webhook. The card to judge is in the "
               "console (TO JUDGE), and in the VM's thread when the bot is back.")
# JUG2b: a cut's closure has no card to judge of its own — its isolation's card is in the console.
_CLOSURE_LINE = ("The Discord bot is silent: said here by the webhook. The VM's isolation and its cards "
                 "are in the console.")


def _relay_line(notice: dict) -> str:
    return _RELAY_LINE if notice.get("kind") == ACTION_KIND else _CLOSURE_LINE


def fallback(notice: dict) -> tuple[dict, str, str]:
    """(payload, key, url) of a relayed announcement. A Discord webhook: Discord's own endpoint, the
    bot's message (every outside word escaped, SEC6), the role first when it is pinged, no other
    mention allowed. Another webhook: its Slack message, no mention."""
    url = os.environ.get("GLORFINDEL_WEBHOOK_URL", "")
    if notice.get("queued") is True:
        # Queued, the bot not configured (JUG2c): the message the webhook always had, to its URL.
        return _outbox_payload(notice), notice["key"], url
    native = _discord_url(url)
    line = _relay_line(notice)
    if not native:
        payload = webhook_payload(notice)     # the card and the run first in its text (JUG2 review)
        payload["text"] += f"\n> {line}"
        return payload, notice["key"], url
    role = _ping_role() if (notice.get("relayed") or {}).get("ping") else ""
    head = f"<@&{role}> " if role else ""
    body = bot_message(notice)[: 1900 - len(head) - len(line)]
    return ({"content": f"{head}{body}\n*{line}*",
             "allowed_mentions": {"parse": [], "roles": [role] if role else []}}, notice["key"], native)


def relay_pass(now: datetime | None = None) -> int:
    """At the watch's housekeeping, in a thread of its own (JUG2b): each notice left to the bot and
    not posted by it — an action's announcement, a cut's closure (`RELAY_KINDS`) — said by the
    webhook when the bot reads mute, or once it waited `CONFIRM_S`; marked before the webhook is
    called, noted sent once the webhook answered 2xx; refused, unreachable or rate limited, given back
    to the bot (the next pass tries again, or the bot posts it at its return). Spaced by
    `RELAY_SPACING_S`; a webhook rate limited (a 429 that asks for longer than `RETRY_MAX_S`),
    refused, unreachable or that nothing reached (`STOPS_THE_PASS`) leaves the rest of the pass to the
    next one, and so does `RELAY_PASS_BUDGET_S` spent. A notice tried `RELAY_MAX_TRIES` times (posts
    that may have been delivered) waits for the bot. A notice marked but never noted sent
    (`RESEND_AFTER_S`) is taken back first. Within `RELAY_MAX_AGE_H`. One pass at a time: called while
    another runs, it does nothing. Returns the number sent."""
    # A notice queued while another pass runs: that pass starts one more at its end (JUG2c).
    if not _PASS.acquire(blocking=False):
        return 0
    try:
        _KICKED.clear()               # what is queued from here on, this pass may not have read
        return _relay_pass(now)
    finally:
        _PASS.release()
        if _KICKED.is_set() and _SERVED:
            _start_pass()             # queued while it ran (JUG2c): never left to the next minute


def _tries(n: dict) -> int:
    """The posts of a relayed notice that may have been delivered (0 when unread)."""
    t = n.get("tries")
    return t if isinstance(t, int) and not isinstance(t, bool) and t > 0 else 0


def _count_try(n: dict) -> None:
    """One more post of `n` that may have been delivered; the cap reached, said once (JUG2b review):
    the notice waits for the bot from now on — or, queued for the webhook without a bot (JUG2c), is
    said no more, but on the console's card."""
    n["tries"] = _tries(n) + 1
    if n["tries"] == RELAY_MAX_TRIES and n.get("queued") is True:
        log.warning("notice %s: %d posts without an answer that says they were refused — the webhook "
                    "says it no more, no bot to post it: it is shown on the console only",
                    n.get("key"), RELAY_MAX_TRIES)
    elif n["tries"] == RELAY_MAX_TRIES:
        log.warning("notice %s: %d posts without an answer that says they were refused — the webhook "
                    "says it no more, it waits for the bot", n.get("key"), RELAY_MAX_TRIES)


def _relay_pass(now: datetime | None) -> int:
    from datetime import timedelta

    from glorfindel.escalations import discord_bot_configured
    if not os.environ.get("GLORFINDEL_WEBHOOK_URL", ""):
        return 0
    if not _STORE.exists():
        return 0
    from glorfindel import bot_beat
    bot = discord_bot_configured()
    now = now or datetime.now(timezone.utc)
    mute = bot_beat.mute(now) if bot else ""
    posted = _bot_posted_notices() if bot else set()
    due: list[dict] = []
    with _lock():
        notices = _read()
        changed = False
        for n in notices:
            if n.get("queued") is True:     # for the webhook, the bot not configured (JUG2c)
                changed = _weigh_queued(n, now, due) or changed
                continue
            if not bot:
                continue
            if n.get("kind") not in RELAY_KINDS:
                continue
            if _unsent_since(n, now) >= RESEND_AFTER_S:
                n["via"] = "bot"            # marked, never noted sent: weighed again below
                n.pop("relayed", None)
                _count_try(n)               # its post may have gone (JUG2b)
                changed = True
            if n.get("via") != "bot" or n["key"] in posted:
                continue
            if _tries(n) >= RELAY_MAX_TRIES:
                continue                    # tried enough: the bot's, no new webhook (JUG2b)
            try:
                at = datetime.fromisoformat(str(n.get("at")))
            except ValueError:
                continue
            at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
            if at < now - timedelta(hours=RELAY_MAX_AGE_H):
                continue
            why = mute or ("unconfirmed" if (now - at).total_seconds() >= CONFIRM_S else "")
            if why:
                _mark_relayed(n, why, now)
                due.append(n)
        if due or changed:
            _write(notices)
    outcome: dict[str, str] = {}
    stop = False
    started = _monotonic()
    for i, n in enumerate(due):
        if i and _monotonic() - started >= RELAY_PASS_BUDGET_S:
            stop = True                     # the pass's budget spent (JUG2b)
        if stop:                            # the rest back to the bot, or the next pass
            outcome[n["key"]] = "skipped"
            continue
        if i:
            _sleep(RELAY_SPACING_S)
        result = _post(*fallback(n), on_late=_settler(n))
        outcome[n["key"]] = result
        stop = result in STOPS_THE_PASS
    if outcome:
        _settle(outcome)
    return sum(r == "sent" for r in outcome.values())


def _weigh_queued(n: dict, now: datetime, due: list[dict]) -> bool:
    """A notice queued for the webhook (JUG2c), the bot not configured: due at this pass unless it is
    marked already (taken back after `RESEND_AFTER_S`, a try counted), tried `RELAY_MAX_TRIES` times,
    or older than `RELAY_MAX_AGE_H`; marked before its post, never pinging. True when it changed."""
    from datetime import timedelta
    changed = False
    if _unsent_since(n, now) >= RESEND_AFTER_S:
        n["via"] = OUTBOX                # marked, never noted sent: weighed again below
        n.pop("relayed", None)
        _count_try(n)
        changed = True
    if n.get("via") != OUTBOX or _tries(n) >= RELAY_MAX_TRIES:
        return changed
    try:
        at = datetime.fromisoformat(str(n.get("at")))
    except ValueError:
        return changed
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    if at < now - timedelta(hours=RELAY_MAX_AGE_H):
        return changed
    _mark_relayed(n, QUEUED_WHY, now)
    due.append(n)
    return True


def _unsent_since(n: dict, now: datetime) -> float:
    """Seconds since a notice was marked relayed without being noted sent (0 when it was sent, or
    is not relayed)."""
    r = n.get("relayed")
    if not isinstance(r, dict) or r.get("sent") is True:
        return 0.0
    try:
        at = datetime.fromisoformat(str(r.get("at")))
    except ValueError:
        return float(RESEND_AFTER_S)
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    return (now - at).total_seconds()


def _write(notices: list[dict]) -> None:
    from glorfindel.response.state import _atomic_write_text
    _atomic_write_text(_STORE, "\n".join(json.dumps(n, default=str) for n in notices) + "\n")


def _settle(outcome: dict[str, str], marks: dict[str, str] | None = None) -> None:
    """Under the store's lock: each relayed notice noted sent (`outcome`: what `_post` answered), or
    given back to the bot (`via: bot`, `relayed` removed) — a try counted when its post may have been
    delivered, or was the notice's own refusal (`COUNTS_A_TRY`, JUG2b). `pending`: left marked, its
    post settles it at its end. `marks` (a late post's settling): the mark each post was made under —
    a notice marked again, taken back or settled since is left as it is. Never raises: a note refused
    (a full disk) leaves the mark, taken back after `RESEND_AFTER_S` — said twice rather than never."""
    try:
        with _lock():
            notices = _read()
            for n in notices:
                if n["key"] not in outcome or not isinstance(n.get("relayed"), dict):
                    continue
                if marks is not None and (n["relayed"].get("at") != marks.get(n["key"])
                                          or n["relayed"].get("sent") is True):
                    continue                # settled, or marked again, since: never overwritten
                result = outcome[n["key"]]
                if result == "pending":
                    continue                # its post settles it at its end (JUG2b review, round 3)
                if result == "sent":
                    n["relayed"]["sent"] = True
                else:
                    n["via"] = "bot"
                    n.pop("relayed")
                    n["via"] = _back(n)     # queued: back to the queue, never to an absent bot (JUG2c)
                    if result in COUNTS_A_TRY:
                        _count_try(n)
            _write(notices)
    except OSError as exc:
        log.warning("notices: relayed announcements not noted (%s)", exc)


def _settler(n: dict):
    """What settles `n` once its post ends past the deadline: the mark it was posted under, kept."""
    key, at = n["key"], (n.get("relayed") or {}).get("at")
    return lambda result: _settle({key: result}, marks={key: at})


def relay(notice: dict, why: str) -> bool:
    """An announcement the store could not keep (a full disk), the bot mute: said by the webhook now,
    as `relay_pass` would — nothing recorded, so nothing tells the bot at its return (its card, if
    written, pings again). True when the webhook took it."""
    _mark_relayed(notice, why)
    return _post(*fallback(notice)) == "sent"


def relayed_ping(keys) -> bool:
    """The webhook pinged the role for one of these actions — `relayed.ping`, and noted `sent`: the
    card the bot posts at its return pings no more. A notice forged so in the store can silence the
    card's ping too — never the card (DRN2)."""
    wanted = {k for k in (keys or []) if isinstance(k, str)}
    return bool(wanted) and any((n.get("relayed") or {}).get("ping") is True
                                and (n.get("relayed") or {}).get("sent") is True
                                for n in _read() if n["key"] in wanted)


def for_bot() -> list[dict]:
    """The notices the bot posts, oldest first."""
    return [n for n in _read() if n.get("via") == "bot"]


def _short(resource_id) -> str:
    """The VM's short name, never a subscription's id (MSK3)."""
    from glorfindel.masking import name_said
    return name_said(resource_id) or "?"


def _shown(notice: dict) -> dict:
    """The notice as a chat shows it (MSK3, #772): its title and text without a subscription's id —
    an ARM id said by its name and group (glorfindel/masking.py). A copy: the store keeps the text
    as written."""
    from glorfindel.masking import shown
    rid = str(notice.get("resource_id") or "")
    return {**notice, **{k: shown(str(notice.get(k, "") or ""), rid) for k in ("title", "text")}}


def bot_message(notice: dict) -> str:
    """The notice as the bot posts it in the VM's thread: every outside word escaped (SEC6), no
    subscription's id (MSK3) — the fallback's Discord message too (`fallback`)."""
    from glorfindel.chat_text import discord_code, discord_text
    notice = _shown(notice)
    icon = LEVELS.get(notice.get("level"), LEVELS["unknown"])[0]
    if notice.get("kind") == DOSSIER_KIND:       # DOS7: its lines kept, within one Discord message
        from glorfindel.dossier_notice import discord_message
        return discord_message(notice, icon, _short(notice.get("resource_id")))
    return (f"{icon} **{discord_text(notice.get('title', ''))}** · {discord_code(_short(notice.get('resource_id')))}\n"
            f"> {discord_text(' '.join(str(notice.get('text', '')).split())[:1500])}")


def webhook_payload(notice: dict) -> dict:
    """The notice in the webhook's (Slack) format: one line each, no link nor mention (SEC6), no
    subscription's id (MSK3)."""
    from glorfindel.chat_text import webhook_code, webhook_text
    notice = _shown(notice)
    icon = LEVELS.get(notice.get("level"), LEVELS["unknown"])[1]
    if notice.get("kind") == DOSSIER_KIND:       # DOS7: its lines kept, within the same limit
        from glorfindel.dossier_notice import webhook_message
        return webhook_message(notice, icon, _short(notice.get("resource_id")))
    return {"text": (f"{icon} *{webhook_text(notice.get('title', ''))}*  |  "
                     f"`{webhook_code(_short(notice.get('resource_id')))}`\n"
                     f"> {webhook_text(str(notice.get('text', ''))[:800])}")}


def _retry_after(resp) -> float | None:
    """The seconds a 429 asks to wait: its `Retry-After` header, else Discord's `retry_after`."""
    try:
        value = (getattr(resp, "headers", None) or {}).get("Retry-After")
        if value is None:
            value = resp.json().get("retry_after")
        return max(0.0, float(value))
    except Exception:
        return None


def _wait(done: threading.Event, seconds: float) -> bool:
    return done.wait(seconds)


class PostDeadline(TimeoutError):
    """No answer within `POST_DEADLINE_S` (`_send`)."""


def _send(url: str, payload: dict, late=None):
    """`requests.post`, bounded: `CONNECT_TIMEOUT_S` to connect and `READ_TIMEOUT_S` to read, and the
    whole of it — the name's resolution included, which requests does not bound — `POST_DEADLINE_S`:
    the POST in a thread of its own, waited for that long (JUG2b). Past it, PostDeadline — but the
    POST goes on, and may still reach the webhook (an IPv6 route that loses its packets, then the
    IPv4; a dead resolver first in resolv.conf): when it ends, its answer (`{"answer"}` or
    `{"error"}`) goes to `late` (JUG2b review, round 3)."""
    box: dict = {}
    done = threading.Event()
    gate = threading.Lock()
    abandoned = [False]

    def run() -> None:
        try:
            import requests
            box["answer"] = requests.post(url, json=payload, timeout=(CONNECT_TIMEOUT_S, READ_TIMEOUT_S))
        except Exception as exc:
            box["error"] = exc
        finally:
            with gate:
                done.set()
                ended_late = abandoned[0]
            if ended_late and late is not None:
                try:
                    late(box)
                except Exception as exc:  # a late answer never raises in its thread
                    log.warning("webhook: late answer not settled (%s)", exc)
    threading.Thread(target=run, daemon=True, name="webhook-post").start()
    if not _wait(done, POST_DEADLINE_S):
        with gate:
            if not done.is_set():
                abandoned[0] = True
                raise PostDeadline(f"no answer within {POST_DEADLINE_S:g} s")
    if "error" in box:
        raise box["error"]
    return box["answer"]


def _nothing_sent(exc: BaseException) -> bool:
    """Nothing of the request left (JUG2b review): the connection not made in time
    (`requests.ConnectTimeout`), or refused, or the name not resolved — urllib3's
    `NewConnectionError` and `NameResolutionError`, both `ConnectTimeoutError`s, found in the
    exception or what it wraps (`MaxRetryError.reason`, its arguments: requests and urllib3 put what
    they wrap there; an exception's `__cause__` would only lead below a connection error, to the
    socket's, so it is not read). A read timeout, a connection cut while reading: perhaps
    delivered — False. The deadline passed is `_post`'s to weigh (`PostDeadline`)."""
    try:
        import requests
        from urllib3.exceptions import ConnectTimeoutError
    except ImportError:                   # pragma: no cover — both ship with the watch
        return False
    seen: set[int] = set()
    todo: list = [exc]
    while todo:
        e = todo.pop()
        if not isinstance(e, BaseException) or id(e) in seen:
            continue
        seen.add(id(e))
        if isinstance(e, (requests.ConnectTimeout, ConnectTimeoutError)):
            return True
        todo.extend([getattr(e, "reason", None), *e.args])
    return False


def _error_said(exc: BaseException) -> str:
    """What the log says of a post that failed: the exception's type and the types of what it wraps
    (`MaxRetryError.reason`, its arguments, as `_nothing_sent` reads them) — never its text, which
    requests and urllib3 write with the webhook's whole path (`/api/webhooks/<id>/<token>`): the
    webhook's secret in the log (JUG2d review). « ConnectionError ← MaxRetryError ← NameResolutionError »."""
    names: list[str] = []
    seen: set[int] = set()
    todo: list = [exc]
    while todo and len(names) < 6:
        e = todo.pop(0)
        if not isinstance(e, BaseException) or id(e) in seen:
            continue
        seen.add(id(e))
        names.append(type(e).__name__)
        todo.extend([getattr(e, "reason", None), *e.args])
    return " ← ".join(names)


def _error_result(exc: BaseException, key: str) -> str:
    # Its type and what it wraps, never its text: the webhook's token in it (JUG2d review).
    log.warning("notice %s: webhook unreachable (%s)", key, _error_said(exc))
    if _nothing_sent(exc):
        return "unsent"
    return "unreachable"


def _answer_result(resp, key: str) -> str:
    """A webhook's answer, its 429 not waited for: `sent`, `limited`, `refused`, `rejected`, `failed`."""
    status = getattr(resp, "status_code", None)
    if isinstance(status, int) and 200 <= status < 300:
        return "sent"
    if status == 429:
        log.warning("notice %s: webhook rate limited", key)
        return "limited"
    log.warning("notice %s: webhook answered %s", key, status)
    if status in WEBHOOK_REFUSALS:
        return "refused"
    return "rejected" if isinstance(status, int) and 400 <= status < 500 else "failed"


def _post(payload: dict, key: str = "", url: str = "", on_late=None) -> str:
    """`payload` to `url` (GLORFINDEL_WEBHOOK_URL when none): `sent` on a 2xx answer only (JUG2
    review: a 429, a 404, a network cut are no announcement), `limited` on a 429 still refused after
    one wait of at most `RETRY_MAX_S`, `refused` on a refusal of the whole webhook
    (`WEBHOOK_REFUSALS`), `rejected` on another 4xx, `unsent` when nothing left (`_nothing_sent`),
    `unreachable` on a read timed out or a connection cut after the request, `failed` otherwise.
    No answer within `POST_DEADLINE_S` (`_send`): `pending` when `on_late` takes what the post ends
    with (a notice's settling: JUG2b review, round 3), else `unsent`. Never raises."""
    url = url or os.environ.get("GLORFINDEL_WEBHOOK_URL", "")
    if not url:
        return "failed"

    def late(box: dict) -> None:
        on_late(_error_result(box["error"], key) if "error" in box else _answer_result(box.get("answer"), key))
    for attempt in (0, 1):
        try:
            resp = _send(url, payload, late if on_late is not None else None)
        except PostDeadline as exc:       # the post goes on: what it ends with settles its notice
            log.warning("notice %s: webhook unanswered (%s)", key, exc)
            return "pending" if on_late is not None else "unsent"
        except Exception as exc:          # a notification never stops the watch
            return _error_result(exc, key)
        if getattr(resp, "status_code", None) == 429:
            wait = _retry_after(resp)
            if attempt == 0 and wait is not None and wait <= RETRY_MAX_S:
                _sleep(wait)
                continue
        return _answer_result(resp, key)
    return "failed"


def post_webhook(payload: dict, key: str = "", url: str = "") -> bool:
    """`payload` to `url` (GLORFINDEL_WEBHOOK_URL when none): True when the webhook took it (2xx).
    A short 429 is tried again once (`_post`: it asks no longer than `RETRY_MAX_S`); otherwise a
    webhook that fails is not tried again — outside the fallback, nothing says it later."""
    return _post(payload, key, url) == "sent"
