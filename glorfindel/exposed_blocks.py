"""The expiry of a block in the exposed zone (SEC2c, #1107; decision 7 of 23/11): lifted by the watch, said.

A block written on one host of the exposed zone (glorfindel/exposed_zone.py) carries `exposed` in its entry
(~/.glorfindel/blocks/<vm>.json): its zone, its deadline (`expires_at`, 24 h after its first write) and who
held the address then (`holder`). Written, never in memory: the deadline outlives a restart of the watch.

Each pass of the watch's housekeeping (about every minute, `expiry_pass`), in a thread of its own, each
entry that carries it is lifted, under its VM's lock, by the connector's own unblock (`unblock_ip`: every
rule of the block, the guards of I4B kept):

- **at its deadline** — then re-judged: a new detection blocks again, for 24 h more;
- **as soon as the address is held by another VM** than when it was blocked — the discovery's read (every
  10 min), fresh only: a list that can't be trusted tells no holder, the deadline alone then.

Said each time, on the console and on Discord (a card, `LIFTED_TYPE`, by the path of every card), and in
the watch's log. **A lift that fails** (Azure refuses, a 429, a list that can't be read, the watch
read-only) keeps the entry — the rules still there keep blocking — and is said on a card of its own
(`FAILED_TYPE`, high, folded while it lasts, closed once the lift passes); it is tried again at the next pass,
every minute, until it passes or a human lifts the block. **A lift held** (RET1, the review r1, 3): the config
read first, as the Internet's lift; unreadable, nothing is unblocked — the outcome `held`, its line
(« glorfindel-config.yaml unreadable (…) ») said once in the log per block and reason (`_held_said`, forgotten
once the lift is no longer held, REP1), never a card; tried again at the next pass. Blocks of the Internet have
their own expiry (glorfindel/internet_blocks.py, BLK1).

**A rule the unblock keeps on purpose is no failure** (ISO27, the rest of R-C08; ISO26 for the Internet's): the
guard of I4B and I5Q keeps one of our rules someone turned into an allow, that opens what it names to another
VM (or a deny that holds such a rule back) — taken off, that VM's flows would change. When they are all the
unblock did not take off (`internet_lift.kept_on_purpose`), the lift is `kept`: said once per set of rules kept
and their reasons, in the VM's thread (`KEPT_KIND`, ⚠️, the words of BLK1's card, `internet_lift.kept_said`:
the rule, its NSG, why, the gesture — never « put it back as a deny »), and in the log; a card of a failed lift
of the block still open is closed, said why. The entry and its deadline stay while one of its rules stays.
**It rests** as BLK1's (`internet_lift.resting`, `rested`, its rests apart from the Internet's: `_rest`): tried
again after 5 minutes, then twice as long each time, every hour at most — each try reads the subscription's
NSGs; its rule taken off by hand, the next try lifts the block. A detection that writes the block again while
it rests takes a new mark, a new deadline (`state`'s rewrite, SEC2c): a new episode, judged anew, its rest
forgotten. The rest is held in memory: a watch that restarts tries at once, never a second card.

**What it reads is written in ~/.glorfindel**, which the console and the bot mount writable
(docs/design/modele-de-menace.md, as for every block's entry): a writer of theirs could move a deadline
sooner — a block lifted early, what an unblock of theirs already can — or remove it — the block then kept,
an Internet one's fate. Never a block written: the lift only ever takes off what Glorfindel put.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

logger = logging.getLogger("glorfindel.exposed_blocks")

LIFTED_TYPE = "exposed_block_lifted"
FAILED_TYPE = "exposed_block_lift_failed"
KEPT_KIND = "exposed_block_rule_kept"   # ISO27: a rule the unblock keeps on purpose, said in the VM's thread
_LOCK_WAIT_S = 30
_rest: dict = {}                        # ISO27: a lift kept on purpose rests (internet_lift.rested), the zone's own
_held_said: dict = {}                   # RET1: (VM, address, mark) → the reason a lift was held, said once


def _when(text) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def marked() -> list[dict]:
    """The recorded blocks of the exposed zone (a cheap local read: no Azure call when there are none)."""
    from glorfindel.actions import active_blocks
    return [b for b in active_blocks() if isinstance(b.get("exposed"), dict) and b.get("resource_id")]


def _at_deadline(entry: dict, now: datetime) -> str:
    """Why the deadline of this block of the exposed zone lifts it now — "" when it does not. A deadline that
    can't be read is a deadline past: never a block of the zone kept without end on a value nobody can read."""
    mark = entry.get("exposed") or {}
    deadline = _when(mark.get("expires_at"))
    if deadline is None:
        return f"deadline unreadable ({str(mark.get('expires_at'))[:40]!r}): lifted as if due"
    if now >= deadline:
        return f"24 h deadline reached (placed at {str(mark.get('at') or entry.get('blocked_at'))[:16]} UTC)"
    return ""


def due(entry: dict, now: datetime, snap) -> str:
    """Why this block of the exposed zone is to be lifted now — "" when not yet: its deadline (`_at_deadline`),
    then the address held by another VM."""
    from glorfindel.exposed_zone import holder_of
    if at := _at_deadline(entry, now):
        return at
    mark = entry.get("exposed") or {}
    if snap.state != "fresh":
        return ""
    now_held, then = holder_of(entry.get("ip", ""), snap), str(mark.get("holder") or "")
    if now_held and now_held != then:
        short = ", ".join(v.rsplit("/", 1)[-1] for v in now_held.split(","))
        return (f"the address passed to another VM ({short}"
                + (f", held before by {', '.join(v.rsplit('/', 1)[-1] for v in then.split(','))}" if then else "")
                + ")")
    return ""


def expiry_pass(connector, now: datetime | None = None) -> list[dict]:
    """Each block of the exposed zone due, lifted and said: `[{vm, ip, why, outcome, detail}]`. Never
    raises for one entry: the others are still read. Then (SEC2d) the cards of a failed lift whose episode
    was replaced are closed — after the lifts, and a fault there (the cards' file unreadable, a disk full) is
    logged, never a lift held back."""
    from glorfindel.client_network import load
    from glorfindel.internet_lift import rested, resting
    entries = marked()
    _forget_holds(entries)
    if not entries:
        return []
    now = now or datetime.now(timezone.utc)
    snap = load(now)
    report: list[dict] = []
    waiting = resting(entries, now, _rest)      # ISO27: a lift kept on purpose rests until its next try
    for entry in entries:
        why = "" if id(entry) in waiting else due(entry, now, snap)
        if why:
            report.append(r := _lift(connector, entry, why, now, snap))
            rested(entry, r["outcome"] == "kept", now, _rest)
    try:
        _close_replaced(entries)     # SEC2d: after the lifts, guarded — the cards' file never holds a lift back
    except Exception as exc:
        logger.warning("cards of failed lifts replaced, not closed (%s: %s) — next pass",
                       type(exc).__name__, exc)
    return report


def _close_replaced(entries: list[dict]) -> None:
    """SEC2d (the review of SEC2c): the card of a failed lift whose episode was replaced — its block written
    again since, on the address and the VM (a new mark, a new deadline: `state`'s rewrite) — is closed: what it
    said is over, the new block has its own deadline. Before, it stayed open until the next lift that passed,
    24 h later. A card of the block still there, its mark unchanged since the card was first said, stays."""
    from glorfindel import escalations
    failed = [e for e in escalations.pending() if e.get("escalation_type") == FAILED_TYPE]
    for e in failed:
        rid = str(e.get("resource_id") or "").rstrip("/").lower()
        ip = (e.get("action_params") or {}).get("ip")
        entry = next((b for b in entries if b["resource_id"].rstrip("/").lower() == rid and b.get("ip") == ip), None)
        said_at, marked_at = _when(e.get("first_seen") or e.get("timestamp")), _when((entry or {}).get("exposed", {}).get("at"))
        if entry is not None and said_at is not None and marked_at is not None and marked_at > said_at:
            escalations.resolve(e["id"], "replaced: a new block of the address since, with its own deadline")
            logger.info("failed lift of %s on %s: episode replaced (a new block since), card closed",
                        ip, entry.get("vm_name"))


def _forget_holds(entries: list[dict]) -> None:
    """The holds said of a block no longer marked forgotten (REP1, the review r1, 1): lifted by a human, or written
    again (a new mark) between two passes — never seen again by ``_lift``. In place: the module's dict."""
    for key in set(_held_said) - {_held_key(e) for e in entries}:
        del _held_said[key]


def _lift(connector, entry: dict, why: str, now: datetime, snap) -> dict:
    """``_lift_once``; a lift no longer held (lifted, kept, failed, renewed, gone) forgets that its hold was said
    (REP1, RET1's review: ``_held_said`` emptied); a block no longer marked, at the next pass (``_forget_holds``) —
    never a memory that grows with each block ever held."""
    out = _lift_once(connector, entry, why, now, snap)
    if out.get("outcome") not in ("held", "busy"):
        _held_said.pop(_held_key(entry), None)
    return out


def _lift_once(connector, entry: dict, why: str, now: datetime, snap) -> dict:
    """Under the VM's lock, the entry read again and judged again (`due`): lifted only when the block it
    holds now is the one judged due — the same mark, still due. A human lifted it and a detection took it
    again since (a new entry, 24 h new): that block is left (the review of SEC2c)."""
    from glorfindel.actions import _load_block_entries, _vm_lock
    from glorfindel.response.policy import _first_line
    vm, ip, rid = entry["vm_name"], entry.get("ip", ""), entry["resource_id"]
    out: dict = {}
    try:
        with _vm_lock(vm, timeout=_LOCK_WAIT_S):
            now_entry = next((e for e in _load_block_entries(rid) if e.get("ip") == ip), None)
            if not now_entry or not isinstance(now_entry.get("exposed"), dict):
                return {"vm": vm, "ip": ip, "why": why, "outcome": "gone", "detail": "lifted meanwhile"}
            if now_entry["exposed"] != entry["exposed"] or not due(now_entry, now, snap):
                return {"vm": vm, "ip": ip, "why": why, "outcome": "renewed",
                        "detail": "a new block since: its own deadline"}
            if held := _config_unread():         # RET1 (the review r1, 3): as the Internet's lift, never a card
                return _said_held(entry, why, held)
            try:
                out = connector.unblock_ip(ip, rid)
            except Exception as exc:
                out = {"status": "error", "failed": [f"{type(exc).__name__}: {_first_line(exc)}"]}
    except TimeoutError:
        return {"vm": vm, "ip": ip, "why": why, "outcome": "busy", "detail": "VM busy: next pass"}
    if out.get("status") in ("unblocked", "not_found"):
        return _said_lifted(entry, why, out, now)
    from glorfindel.internet_lift import kept_on_purpose
    if kept := kept_on_purpose(out):
        return _said_kept(entry, why, kept)
    return _said_failed(entry, why, out)


def _config_unread() -> str:
    """Why the lift is held — the config read first, as the Internet's lift (`internet_lift._judged_again`), its
    line — or "". RET1 (the review r1, 3): unreadable, the unblock read a bare NIC's tag in the VM's group alone
    and said `unblock_partial` though every rule was taken off — a card « The rules still placed keep blocking
    the address », high, false, said again at each pass."""
    from glorfindel.config import load_glorfindel_config
    try:
        load_glorfindel_config()
    except Exception as exc:
        return f"glorfindel-config.yaml unreadable ({type(exc).__name__})"
    return ""


def _held_key(entry: dict) -> tuple:
    """The key of a hold said: the VM, the address, the block's mark (a new episode, a new key)."""
    return (str(entry.get("resource_id") or "").lower(), entry.get("ip", ""),
            str((entry.get("exposed") or {}).get("at")))


def _said_held(entry: dict, why: str, held: str) -> dict:
    """A lift held, nothing deleted: in the log once per block and reason (`_held_said`), tried at the next pass."""
    vm, ip = entry["vm_name"], entry.get("ip", "")
    mark = _held_key(entry)
    if _held_said.get(mark) != held:
        _held_said[mark] = held
        logger.warning("block of %s on %s not lifted, its lift held (%s): %s", ip, vm, why, held)
    return {"vm": vm, "ip": ip, "why": why, "outcome": "held", "detail": held}


def _card_id(entry: dict) -> str:
    from glorfindel.actions import _rid_hash
    return f"exposed-{entry['vm_name']}-{_rid_hash(entry['resource_id'])}-{entry.get('ip', '')}".lower()


def _pending_of(entry: dict, kinds: tuple[str, ...]) -> list[dict]:
    """The pending cards of this block's lift (its VM, its address) of these types."""
    from glorfindel import escalations
    rid, ip = entry["resource_id"].rstrip("/").lower(), entry.get("ip", "")
    return [e for e in escalations.pending() if e.get("escalation_type") in kinds
            and str(e.get("resource_id") or "").rstrip("/").lower() == rid
            and (e.get("action_params") or {}).get("ip") == ip]


def _said_lifted(entry: dict, why: str, out: dict, now: datetime) -> dict:
    """The lift said on a card of its own: it replaces this address's card of a failed lift (closed, the
    lift passed) and a lift said before (a new block of the address, lifted again) — never folded into it."""
    from glorfindel import escalations
    from glorfindel.vm_command import group_and_name
    vm, ip, mark = entry["vm_name"], entry.get("ip", ""), entry.get("exposed") or {}
    reason = (f"Block of {ip} on {vm} lifted by Glorfindel alone: {why}. Exposed zone {mark.get('zone')} "
              f"({mark.get('source')}) — a block there expires after 24 h, then the next detection "
              "takes it again if the attack goes on.")
    replaced = {e["id"]: ("lift passed" if e.get("escalation_type") == FAILED_TYPE
                          else "replaced: a new block of the address, lifted in its turn")
                for e in _pending_of(entry, (FAILED_TYPE, LIFTED_TYPE))}
    protected = _protected_closed(entry, why, bool(_at_deadline(entry, now)))
    if protected:
        replaced.update(protected)
        reason += (" Its address said protected since: its card is closed with this lift — the expiry of the "
                   "exposed zone lifts a block, protected or not.")
    escalations.record(signal_id=f"{_card_id(entry)}-{str(mark.get('at'))[:19]}", resource_id=entry["resource_id"],
                       action="none", escalation_type=LIFTED_TYPE, severity="medium", source="real", reason=reason,
                       action_params={"ip": ip}, replaces=replaced or None,
                       suggested_steps=["Nothing to do if the address shows up no more",
                                        f"Block it again by hand: glorfindel block {ip} "
                                        f"{group_and_name(entry['resource_id'])} --yes (it will expire the same way)"])
    logger.warning("%s", reason)
    return {"vm": vm, "ip": ip, "why": why, "outcome": "lifted", "detail": out.get("status", "")}


def _protected_closed(entry: dict, why: str, at_deadline: bool) -> dict[str, str]:
    """ISO9b (#1701): the pending card `protected_block` of this block (glorfindel/reassert_protected.py) — its
    address protected since, said « held » — closed by the lift, its reason said: the expiry (decision 7 of 23/11)
    lifts a block of the zone, protected or not. Pending only: a card the human acknowledged stays as it is. The
    cause told by its value (`at_deadline`), never searched in `why`: that text names VMs the discovery read (a VM
    `vm-deadline-01` made a change of holder « at its exposed-zone deadline », the review r1)."""
    from glorfindel.reassert_protected import CARD_TYPE
    head = ("Lifted at its exposed-zone deadline" if at_deadline
            else "Lifted by the exposed zone's expiry: the address passed to another VM")
    return {e["id"]: f"{head} ({why}), by Glorfindel alone." for e in _pending_of(entry, (CARD_TYPE,))}


def _said_failed(entry: dict, why: str, out: dict) -> dict:
    """A lift that failed: one card while it lasts (folded at each pass), the entry kept for the next."""
    from glorfindel import escalations
    from glorfindel.vm_command import group_and_name
    vm, ip = entry["vm_name"], entry.get("ip", "")
    failed = "; ".join(str(f) for f in out.get("failed") or []) or str(out.get("status") or "?")
    reason = (f"Lift of the block of {ip} on {vm} failed ({why}): {failed[:600]}. The rules still "
              "placed keep blocking the address; Glorfindel tries again at each pass (about every minute).")
    escalations.record(signal_id=_card_id(entry), resource_id=entry["resource_id"], action="none",
                       escalation_type=FAILED_TYPE, severity="high", source="real", reason=reason,
                       action_params={"ip": ip},
                       suggested_steps=["Read what Azure refuses (the watch's rights, a lock, a turned "
                                        "rule)",
                                        f"Lift it by hand: glorfindel unblock {ip} "
                                        f"{group_and_name(entry['resource_id'])} --yes"])
    logger.warning("%s", reason)
    return {"vm": vm, "ip": ip, "why": why, "outcome": "failed", "detail": failed}


def _said_kept(entry: dict, why: str, kept: list[dict]) -> dict:
    """ISO27: a lift whose unblock kept rules on purpose — said once per set of rules kept and their reasons, in
    the VM's thread (BLK1's words, `kept_said`) and in the log; then a card of a failed lift of this block,
    still open, closed — never before the notice is written (a full disk: both stay, the next try says it)."""
    from glorfindel import escalations, vm_notices
    from glorfindel.internet_lift import _key, kept_said, kept_text
    vm, ip, rid, mark = entry["vm_name"], entry.get("ip", ""), entry["resource_id"], entry.get("exposed") or {}
    row = {"vm": vm, "ip": ip, "why": why, "outcome": "kept", "detail": kept_text(kept)[:600], "rules": kept}
    text = (kept_said(rid, row) + f" Exposed zone {mark.get('zone')} ({mark.get('source')}): a detection meanwhile "
            "writes the block again, for 24 h more.")
    try:
        if vm_notices.say(rid, f"exposed-rule-kept-{_key(rid, ip, mark.get('at'), row['detail'])}", KEPT_KIND,
                          "Exposed zone block: a rule kept on purpose", text, level="unknown",
                          detail={"ip": ip, "kept": kept}) != "already":
            logger.warning("%s", text)
        for e in _pending_of(entry, (FAILED_TYPE,)):
            escalations.resolve(e["id"], "the lift is kept on purpose now (a rule the unblock's guard keeps): "
                                         "no longer a failure, said in the VM's thread")
    except OSError as exc:
        logger.warning("lift of the block of %s on %s kept, not said (%s) — at its next try", ip, vm, exc)
    return row


def said(entry: dict, now: datetime | None = None) -> str:
    """What `glorfindel list` adds to a block of the exposed zone — "" for any other."""
    mark = entry.get("exposed")
    if not isinstance(mark, dict):
        return ""
    deadline = _when(mark.get("expires_at"))
    if deadline is None:
        return "  · exposed zone, deadline unreadable (lifted at the next pass)"
    left_h = ((deadline - (now or datetime.now(timezone.utc))).total_seconds()) / 3600
    return (f"  · exposed zone {mark.get('zone')}, lifted alone at {deadline.isoformat()[:16].replace('T', ' ')} UTC"
            + (f" (in {left_h:.1f} h)" if left_h > 0 else " (due: lifted at the next pass)"))
