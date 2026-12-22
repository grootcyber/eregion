from __future__ import annotations

import functools
import hashlib
import json
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glorfindel import decision_refusal, gate_exceptions, own_cards, rule_title, verdict_cause

_STORE = Path.home() / ".glorfindel" / "escalations.jsonl"
# ENQ6a (#1312; docs/design/enquete-raisonnee.md §3.4): the card of a lesson that relaxes, proper to one
# environment — one VM, one rule, one hypothesis —, accepted by a human with its deadline, or left
# (glorfindel/enquiry/relache.py). Never a decision: nothing to judge, nothing to approve, no action.
LESSON_TYPE = "lesson_proposal"
# CAL1 (#1323): the card of a lower confidence threshold the calibration holds for one action, to accept
# (glorfindel/learned_threshold.py). Never a decision, never an action: nothing to judge, nothing to approve.
THRESHOLD_TYPE = "threshold_proposal"
ESSENTIAL_LOSS_TYPE = "essential_priority_lost"
log = logging.getLogger(__name__)

# SEC3 (V-10): the store has many writers — the watch's workers and its reassertion pass, the
# console, the bot, the CLI. Each read-modify-write holds an flock on `<store>.lock`, and the
# store is rewritten whole (temporary file + os.replace): no card lost between two writers,
# no reader ever sees half a file.
_AFTER = threading.local()


def _locked(fn):
    """`fn` reads, changes and rewrites the store under its lock; what it hands to
    `_after_unlock` (a webhook) runs once the lock is released."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        from glorfindel.response.locks import _file_lock
        outer = getattr(_AFTER, "calls", None) is None
        if outer:
            _AFTER.calls = []
        try:
            with _file_lock(_STORE.with_name(_STORE.name + ".lock")):
                result = fn(*args, **kwargs)
            calls = _AFTER.calls if outer else []
        finally:
            if outer:
                _AFTER.calls = None
        for call, arg in calls:
            call(arg)
        return result
    return wrapper


def _after_unlock(call, arg) -> None:
    pending_calls = getattr(_AFTER, "calls", None)
    if pending_calls is None:
        call(arg)
    else:
        pending_calls.append((call, arg))


# FS1a (#551, docs/design/file-actions-signee.md §2.4): who signs the proposals — set by the watch
# alone (glorfindel/cli.py, `watch`: its key, SEC19). A card the watch writes that holds an action
# (`action_queue.proposable`) carries the proposal it signs, signed again when the card is seen
# again; a card the console, the bot or the CLI writes carries none. Nobody reads it yet to act
# (FS1b). A signer unavailable, or a signature that fails, never stops a card being written.
_PROPOSER = None


def sign_proposals(signer_of) -> None:
    """The watch's: `signer_of()` gives its key's Signer, or None while it is unavailable. FS1i (#1770): what it
    signed before its restart read back (`_signed_file`)."""
    global _PROPOSER
    _PROPOSER = signer_of
    if signer_of is not None:
        _SIGNED.update(_signed_read())
        own_cards.start(_store_ids)         # FS1i: the dedup folds into the watch's own cards alone
    else:
        own_cards.stop()


def _store_ids() -> list[str]:
    """The cards of the store, by id — the register's first start (glorfindel/own_cards.py). SEC-M r2: a store
    refused raises StoreUnreadable — an empty list would be adopted as the register, its cards then folded into none."""
    lines = _read_lines() if _STORE.exists() else []
    return [str(e.get("id") or "") for e in map(_card_of, lines) if isinstance(e, dict)]


# FS1b (§7, « Ne re-signer qu'au-delà d'un âge »): a card seen again keeps the proposal it carries
# while that one still stands (this watch's, for the card as it is) and is younger than this —
# re-signed at each refresh, its digest changed under a request just named. Short enough for the
# age of an approval, read from the proposal's signed issued_at, to stay right.
RESIGN_AFTER_S = 600

# SEC-B (audit du 06/11, V-06): what this watch signed, in its memory only — by the id of the card
# it joined the proposal to (an id the watch drew when it wrote the card, uuid4, or the card its own
# decision folded into; never the signal's, which anyone can predict), the digest of that proposal
# and the fields it signed. A refresh signs a card again only while it still carries that very
# proposal, and from those fields — never from the card as the store gives it: the store has other
# writers (the CLI; the console and the bot until FS1i). FS1i (#1770, §16): that memory kept in a file of the
# watch's own directory (`_signed_file`, ~/.eregion/watch-queue, which no other service mounts), written by the
# watch alone, read back at its start — a restart no longer leaves a card's proposal unsigned until the watch's
# own decision signs it again (`record`). A file unreadable or malformed: the memory empty, as before.
_SIGNED: dict[str, tuple[str, dict]] = {}
_SIGNED_KEPT = 4096
SIGNED_NAME = "signed_proposals.json"


def _signed_file() -> Path:
    from eregion_core import action_queue
    return action_queue.queue_dir() / SIGNED_NAME


def _signed_read() -> dict[str, tuple[str, dict]]:
    """What the watch signed, as it wrote it — only the entries of its form (an id, a digest, its fields)."""
    try:
        raw = json.loads(_signed_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    kept = {}
    for cid, entry in (raw.items() if isinstance(raw, dict) else ()):
        if (isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str) and isinstance(entry[1], dict)
                and cid):
            kept[str(cid)] = (entry[0], dict(entry[1]))
    return dict(list(kept.items())[-_SIGNED_KEPT:])


def _signed_write() -> None:
    """The memory written whole, the watch's own (0600); a failure never stops a card being written."""
    try:
        from glorfindel.response.state import _atomic_write_text
        _atomic_write_text(_signed_file(), json.dumps({k: [d, f] for k, (d, f) in _SIGNED.items()}, default=str))
    except Exception:
        pass


def _memory_key(e: dict) -> str:
    return str(e.get("id") or "")


def _held(e: dict) -> dict | None:
    """The fields this watch signed for the card `e`, while `e` still carries that proposal."""
    from eregion_core import action_queue
    kept = _SIGNED.get(_memory_key(e))
    proposal = e.get("proposal")
    if kept is None or not isinstance(proposal, dict) or action_queue.digest(proposal) != kept[0]:
        return None
    return kept[1]


def _propose(e: dict, decision: dict | None = None) -> bool:
    """The watch's proposal on the card `e` (§2.4): `decision`, the fields of its own decision
    (`action_queue.decision_fields`, from `record`'s arguments); None when the card is only seen
    again (`refresh`): then the fields it signed before, while the card still carries them (`_held`).
    Kept while it stands and is young, else signed again. True when the card carries the watch's
    proposal after."""
    if _PROPOSER is None:
        return False
    try:
        from eregion_core import action_queue
        cid = str(e.get("id") or "")
        fields = _held(e) if decision is None else decision
        if not cid or fields is None or not action_queue.proposable(fields) or not action_queue.signable(fields):
            return False
        if action_queue.unattributed_aim(e):    # ATT1: never a proposal on a VM the detection does not name
            return False
        signer = _PROPOSER()
        if signer is None:
            return False
        now = datetime.now(timezone.utc)
        if not action_queue.proposal_fresh(cid, fields, e.get("proposal"), signer.public, now, RESIGN_AFTER_S):
            e["proposal"] = action_queue.sign_fields(cid, fields, signer, now)
        before = _SIGNED.pop(_memory_key(e), None)
        _SIGNED[_memory_key(e)] = (action_queue.digest(e["proposal"]), dict(fields))
        while len(_SIGNED) > _SIGNED_KEPT:
            _SIGNED.pop(next(iter(_SIGNED)))
        if before != _SIGNED[_memory_key(e)]:
            _signed_write()             # FS1i: kept across a restart — written only when it changed
        return True
    except Exception:       # the card first: a proposal is never worth a card lost
        return False


# SEC-B (audit du 06/11, V-12): a line of the store that is not a card — unreadable JSON, JSON that
# is not an object, or an object one of whose strings is not UTF-8 (`_encodable`) — is passed over by every reader, kept as it is in every rewrite (never lost: it
# may be a card half-written by an older version, or what a hand wrote), and said once by this
# process: a warning of the log, by its length and a digest — never its text, which anyone writing
# the store chose. Said again only after a restart.
_UNREADABLE_SAID: set[str] = set()
_UNREADABLE_KEPT = 1024


def _encodable(e: dict) -> bool:
    """A card every reader can write out again — the console's JSON, a log, a rewrite: none of its
    strings holds a lone surrogate (SEC-B). A byte that is not UTF-8 in one of its strings, read in
    `surrogateescape`, or a `\\udcff` its JSON escapes, would make `/api/state` fail on it."""
    try:
        json.dumps(e, ensure_ascii=False).encode("utf-8")
    except Exception:          # UnicodeEncodeError, RecursionError, ValueError
        return False
    return True


def _card_of(line: str) -> dict | None:
    """The card a line of the store holds — None for a blank line, or for one that is not a card
    (said once, `_UNREADABLE_SAID`)."""
    if not line.strip():
        return None
    try:
        e = json.loads(line)
    except Exception:          # ValueError, RecursionError: never raised into a reader
        e = None
    if isinstance(e, dict) and _encodable(e):
        return e
    mark = hashlib.sha256(line.encode("utf-8", "surrogatepass")).hexdigest()[:12]
    if mark not in _UNREADABLE_SAID:
        if len(_UNREADABLE_SAID) >= _UNREADABLE_KEPT:
            _UNREADABLE_SAID.clear()
        _UNREADABLE_SAID.add(mark)
        log.warning("escalations.jsonl: a line that is not a card (%d characters, fingerprint %s) — "
                    "passed over, kept as it is in the file (SEC-B)", len(line), mark)
    return None


def _decision(action, resource_id, escalation_type, action_params) -> dict:
    from eregion_core import action_queue
    return action_queue.decision_fields(action, resource_id, escalation_type, action_params)


class StoreUnreadable(OSError):
    """SEC-M: the store refused by its reader — `replaceable` when it is no regular file (a link, a pipe…: it
    holds no card, the next write replaces it, never written through), else a regular file past its ceiling, never
    rewritten from a read that did not see it whole."""

    def __init__(self, why: str, replaceable: bool) -> None:
        super().__init__(why)
        self.replaceable = replaceable


# SEC-M (audit of 04/12, V-18): what the last read refused — "" when it read the store; `unreadable()`.
_REFUSED = {"why": ""}
_REFUSAL_SAID: set[str] = set()


def _read_lines() -> list[str]:
    """The store's lines — a byte that is not UTF-8 never fails the read (SEC-B): kept as it is
    (`surrogateescape`), its line said once and passed over (`_card_of`), written back unchanged.
    SEC-M: read as runs/ is (eregion_core/channel_reader.py) — a regular file only, never through a link,
    never waiting on a pipe, at most CARDS_BYTES; anything else raises StoreUnreadable, said once in the log."""
    from eregion_core import channel_reader
    try:
        data = channel_reader.read_file(_STORE, channel_reader.CARDS_BYTES)
    except FileNotFoundError:
        _REFUSED["why"] = ""
        return []
    except channel_reader.Refused as exc:
        replaceable = not channel_reader.is_regular(_STORE)
        _REFUSED["why"] = why = f"{_STORE.name}: {exc} — no card read" + ("" if replaceable else ", never rewritten")
        if why not in _REFUSAL_SAID:
            _REFUSAL_SAID.add(why)
            log.warning("%s (SEC-M)", why)
        raise StoreUnreadable(why, replaceable) from None
    _REFUSED["why"] = ""
    return data.decode("utf-8", "surrogateescape").splitlines()


def _readable_lines() -> list[str]:
    """For a reader: the store's lines — none when it is refused (SEC-M, said by `_read_lines`, `unreadable`)."""
    try:
        return _read_lines()
    except StoreUnreadable:
        return []


def _lines_to_rewrite() -> list[str]:
    """For a writer, under the lock: the store's lines — none in place of an entry that is no regular file (it held
    no card: the write replaces it); StoreUnreadable for a regular file past its ceiling, never rewritten (SEC-M)."""
    try:
        return _read_lines()
    except StoreUnreadable as exc:
        if exc.replaceable:
            return []
        raise


def unreadable() -> str:
    """SEC-M: why the store's last read saw no card although it is there — "" when it was read (the console says
    it beside the cards: a store refused never reads as « no card »); "" once the store is gone."""
    return _REFUSED["why"] if _STORE.exists() else ""


def _write_lines(lines: list[str]) -> None:
    """The whole store, through a temporary file: owner-only (0600), never half-written."""
    from glorfindel.response.state import _atomic_write_text
    _atomic_write_text(_STORE, "\n".join(lines) + "\n")

# A re-fired escalation refreshes its (LLM-generated) content only when confidence
# moves at least this much — keeps a standing card current without flickering its
# reason/steps on every poll for a stable finding.
_MATERIAL_CONFIDENCE_DELTA = 0.1
# COR1 (#407): what a card that says a possible compromise opens with (agent._correlation_said).
# A card that did not say it, re-fired by a signal that does, is a material change: never a
# silent fold. So is a severity that rises (high → critical).
COMPROMISE_MARK = "Account possibly compromised"
# ENG1b (#1332): the mark a card filed before the product spoke English opens with — such a card is read
# back in either language: a plain re-fire never wipes its compromise off, nor says it anew.
COMPROMISE_MARKS = (COMPROMISE_MARK, "Compte peut-être compromis")


def _verdict_changed(before, now) -> bool:
    """ISO9b (#1701): the corroboration's verdict a card folds in says another thing than the one it carried —
    its status, its source or its address. No verdict now: nothing changed (the card keeps the one it has)."""
    if not isinstance(now, dict):
        return False
    before = before if isinstance(before, dict) else {}
    return any(str(before.get(k) or "") != str(now.get(k) or "") for k in ("status", "source", "ip"))


def _says_compromise(reason) -> bool:
    """The reason says a possible compromise (COR1), in either language (ENG1b)."""
    text = str(reason or "")
    return any(mark in text for mark in COMPROMISE_MARKS)


_SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
# I3G (#446): the signal ids of what the reassertion says (glorfindel/reassert.py,
# reassert_cards.py, reassert_quarantine.py). Its cards never fold into a card of another
# origin — the graph's, say —, nor one of those into its own: see `record`.
_REASSERTION = ("reassert-", "state-unreadable-")


def _reassertion(signal_id) -> bool:
    """A card the reassertion wrote: its signal id, whatever its case (I3C)."""
    return str(signal_id or "").lower().startswith(_REASSERTION)


# DRN1 (#677): the cards of the session drain followed by the reassertion (glorfindel/drain_watch.py)
# — a card of its own on its VM, never folded into another card of the reassertion (a rule gone)
# nor one of those into it: the reason of the one would overwrite the other's. Its `:` is never in an
# Azure VM's name: the reassertion's card on a VM named `drain-web` is not one (DRN1 review).
_DRAIN_FOLLOW = "reassert-drain:"


def _drain_follow(signal_id) -> bool:
    return str(signal_id or "").lower().startswith(_DRAIN_FOLLOW)


_ACTION_LABELS = {
    "isolate_vm": "VM isolated from the network",
    "release_isolation": "Isolation released",
    "snapshot": "Forensic snapshot taken",
    "block_suspicious_ip": "Suspicious IP blocked",
    "revoke_temp_access": "Temporary access revoked",
    "restore_from_backup": "Restored from backup",
    "delete_resource": "Resource deleted",
    "wipe_storage": "Storage wiped",
    "modify_network_rule": "Network rule modified",
    "escalate_permissions": "Permissions elevated",
    "improve_detection": "Detection rule proposed",
    "investigate_detection_gap": "Detection prevented — investigation needed",
    "activate_autonomy": "Autonomous response awaiting confirmation",
    "review_isolation": "Isolation to review (TTL exceeded)",
    "review_recovery": "Recovery to review (restore read on Azure, release held)",
    "review_door": "Door to review (a third party may keep its rights; never lifted in one click)",   # LEV5
    "review_bypass": "Bypass to review (a third party's rule)",
    "repair_local_state": "Local state to repair",
    "review_left_rule": "Rule left to review (it concerns another VM)",
    "review_unverified": "Isolation or block not verified (the check fails)",
    "review_gone_vm": "VM deleted: isolation or block to lift (nothing is written)",
    "review_drain": "Session cut pending (Run Command running on Azure)",
    "review_dormant_isolation": "Possible old isolation to check (nothing is removed)",
}

# HLD1 (#1486): the labels above are past participles, for what ran. A decision's card whose action did not run
# — held for a human by a mode, a gate, the corroboration — says its verb, held: « Suspicious IP blocked » over
# cards the corroboration held read blocks that never left (Imladris, 02/12). `action_label`.
_HELD_VERBS = {
    "isolate_vm": "Isolate VM",
    "release_isolation": "Release isolation",
    "snapshot": "Create forensic snapshot",
    "block_suspicious_ip": "Block suspicious IP",
}
# The cards written once their action ran: alone (JUG1), its check failed, a probation's reisolation by the code
# (LEV4). The console's `_DID_RUN` — its own `_RAN_TYPES` is ATT1's, wider (a write tried counts there).
_DID_RUN_TYPES = frozenset({"autonomous_action", "verification_failed", "probation_reisolated"})
_TRIED_TYPES = frozenset({"write_blocked", "action_failed"})            # tried, did not go through
# A card closed by its action run on approval says so in its resolution: the action queue's (« executed by the
# action queue (FS1b) », queue_watch._settle); the console's direct path (`EXECUTED_ON_APPROVAL`) on the cards
# closed before FS1e (#1599) removed it — still read, never written again.
EXECUTED_ON_APPROVAL = "executed on approval in the console"
_EXECUTED_PREFIX = "executed "


def ran_on_approval(e: dict) -> bool:
    """HLD1: a closed card whose action ran once approved — its resolution says it (`_EXECUTED_PREFIX`)."""
    return (str(e.get("status") or "pending") != "pending"
            and str(e.get("resolution") or "").startswith(_EXECUTED_PREFIX))


def action_label(e: dict) -> str:
    """What a card's action is called, as the card stands (HLD1): its past label when it ran (alone, or once
    approved), or on a card that holds no decision (the reassertion's, housekeeping: about an action that was
    taken); else its verb — « Block suspicious IP — held » while it waits, « … — not done » when it was tried and
    refused, the verb bare on a card closed without it running (acknowledged). "" for an action without a label."""
    e = e or {}
    action = str(e.get("action") or "")
    verb = _HELD_VERBS.get(action)
    etype = e.get("escalation_type")
    if verb is None or etype in _DID_RUN_TYPES or not is_decision(e) or ran_on_approval(e):
        return _ACTION_LABELS.get(action, "")
    if etype in _TRIED_TYPES:
        return f"{verb} — not done"
    if str(e.get("status") or "pending") != "pending":
        return verb                       # closed, nothing ran: never « held » on a card no longer holding
    return f"{verb} — held"


_ESCALATION_LABELS = {
    "low_confidence": "confidence too low",
    "destructive_action": "destructive action",
    "proposed_action": "unknown action",
    "verification_failed": "check failed",
    "proposed_rule": "detection rule proposed",
    "posture_gap": "posture gap",
    "orphan_rule": "orphan rule (its card gone)",
    "dormant_isolation": "possible old isolation by Glorfindel (fixed names, never removed alone)",
    "quarantine_altered": "quarantine NSG altered",
    "vm_gone": "VM deleted (isolation or block still recorded)",
    "perimeter_off": "perimeter rule on an NSG taken off its subnet",
    "detection_blocked": "detection prevented (rule already in place)",
    "mode_hold": "action held (human_only mode)",
    "write_blocked": "write refused (rights)",
    "action_failed": "action failed",
    "cycle_failed": "signal not processed (cycle interrupted)",
    "uncharacterized_signal": "signal not characterized (safeguard)",
    "release_hold": "release held (restore not finished, or a replay possible at start)",
    "ttl_exceeded": "isolation past its TTL (to review, never released alone)",   # JUG2d: never released
    "unattributed_signal": "detection not attributed to this VM",
    "telemetry_gap": "telemetry incomplete (enquiry queries failed)",
    "unstable_decision": "unstable decision (the draws disagree)",
    # SEC-A3b (#1391, Q8): a disruptive action on a line the VM writes, its proof from another source not there.
    "corroboration_pending": "awaiting corroboration (the proof from another source not there yet, or not read)",
    "uncorroborated_signal": "not corroborated (a source the VM does not write shows nothing), never in one click",
    "floor_proposal": ("isolation proposed by a floor of the code (a brute force that succeeded then root, or a "
                       "severe technique the decision does not hold), never executed alone"),
    "ceiling_proposal": "isolation proposed under the rule's ceiling (its evidence alone is not enough), never executed alone",
    "readiness_hold": "VM held in observation (readiness)",
    "queue_tampered": "action queue: a request its service did not write (FS1b)",
    "queue_unavailable": "action queue: the watch's register unreadable (FS1b)",
    # IR1cf (#1603, option C): identity held a verb — one per card, one an hour for the test tenant.
    "identity_held": "identity verb held by the rate (one per card, one an hour for the test tenant)",
    # IR1cf r1: a verb whose outcome is not known (the write failed, not held, cut by a stop) — Graph may have acted.
    "identity_uncertain": "identity verb's outcome uncertain (Graph may have acted: check the principal by hand)",
    "control_plane_change": "control plane changed (detection only)",
    # LEV4 (#690, §6.3): a signal on a VM in probation, its reisolation by the code, the probation's end.
    "probation_signal": "signal during the probation (reisolation proposed)",
    "probation_reisolated": "reisolated during the probation (reinfection?)",
    "probation_ended": "probation ended (ports rule taken off)",
    # LEV5 (#1655): the lift after a restore held by its rule (glorfindel/response/lift.py), the probation begun.
    "lift_signal_after_restore": "lift held: a detection on the VM after the restore",
    "lift_human": "lift held: the VM is marked 'human lift after a restore'",
    "lift_door_open": "lift held: the door is not proven closed (a third party may keep its rights)",
    "lift_reinfection": "lift held: the VM was reisolated during an earlier probation",
    "lift_ports_open": "lift held: an administration port open from the Internet",
    "probation_started": "lifted into probation (information)",
    "identity_change": "identity changed in Entra ID (detection only)",
    "protected_address": "protected address (never blocked)",
    # ISO9 (#1678, R-B06): a block held whose address became protected since (glorfindel/reassert_protected.py). The
    # protection never lifts it; the expiry of the exposed zone (SEC2c) still does, its card saying when (ISO9b).
    "protected_block": "block held on an address now protected (the protection never lifts it: unblock by hand)",
    # SEC2d (#1147): a brute force from the client's network (glorfindel/lateral.py), behind its switch.
    "lateral_source": "isolation of the source VM proposed (brute force from the client's network), never executed alone",
    "lateral_unknown_source": "brute force from the client's network, no watched VM to isolate (to examine)",
    # SEC2b (#1089): the client's network, read by the discovery (glorfindel/client_network_watch.py).
    "client_network_unreadable": "client's network not reliable (blocks off the Internet refused)",
    "network_changed": "named network changed (what the name stands for changed)",
    # SEC2c (#1107): a block of the exposed zone lifted by the watch (glorfindel/exposed_blocks.py).
    "exposed_block_lifted": "block of the exposed zone lifted alone (24 h, or the address passed to another VM)",
    "exposed_block_lift_failed": "lifting a block of the exposed zone failed (tried again at each pass)",
    "uncontained_detection": "detection not contained (snapshot only)",
    "bypassed": "bypassed (an allow rule comes before the deny)",
    "state_unreadable": "local state unreadable",
    # MEM2b (#1161): the memory by keys asked for and not opened — the watch decides on the distance's.
    "memory_fallback": "memory by keys not opened (the watch falls back on the distance)",
    "rule_left": "rule of the block left (turned, it concerns another VM)",
    # BLK2b4 (#1822): the pairs per address moved into the grouped pair, in every mode (BLK2-Q1, the form only).
    "grouped_migrated": "blocks per address moved into the grouped pair (the form only, never a block)",
    "unverified": "not verified (the check fails)",
    "account_compromised": "account possibly compromised (brute force, then a successful login)",
    "compromise_unchecked": "login after a brute force not checked",
    "undecided_detection": "detection not decided by the model (deduplicated, ceiling, queue full, budget)",
    # PRT2 (#1160): the model's breaker in dollars tripped (glorfindel/model_budget.py), once a day for each.
    "model_budget_tripped": "model's breaker tripped (the day's budget, or the provider's limit)",
    # LOGF1 (#1183): a table the rules read receives nothing past the threshold — once an episode, per table.
    "logs_silent": "logs silent (a table the rules read receives nothing any more)",
    ESSENTIAL_LOSS_TYPE: "essential priority lost outside the queue",
    # DJA1 (#1307): the breaker of the actions (glorfindel/action_breaker.py) — a card it held, its alert.
    "action_breaker": "held: action breaker (beyond 5 isolations or blocks alone in 15 min)",
    "action_breaker_tripped": "action breaker tripped (the disruptive autonomy suspended on the whole fleet)",
    "drain_pending": "session cut pending (the isolation holds, the cut is followed)",
    "autonomous_action": "autonomous action executed and verified (to judge)",
    # ENQ6a (#1312): a lesson that relaxes, proper to the environment — the client's layer, to accept (§3.4).
    LESSON_TYPE: "lesson that relaxes, proper to this environment (to accept, narrow and dated)",
    # CAL1 (#1323): a lower confidence threshold the calibration holds for one action (glorfindel/learned_threshold.py).
    THRESHOLD_TYPE: "lower confidence threshold held by the verdicts, to accept (never applied alone)",
}

# DJA1b (#1386): the breaker's alert of the exercises says its perimeter — never « the whole fleet ».
_EXERCISE_BREAKER_LABEL = ("action breaker of the exercises tripped (the disruptive autonomy of the exercises "
                           "suspended: campaigns, drills, faults)")


# WTH1b (#1424): the Discord bot's watch-card titles, also served with each matching console card.
# The action breaker's alert keeps its label for a title: it says its perimeter, the exercises' or the fleet's (DJA1b).
WATCH_TITLES = {
    "model_budget_tripped": "Model breaker tripped",
    "logs_silent": "Logs silent — a table the rules read receives nothing",
    ESSENTIAL_LOSS_TYPE: "Essential priority lost outside the queue",
}


def escalation_label(e: dict) -> str:
    """A card's type, said — its label (`_ESCALATION_LABELS`), else the type itself. DJA1b: the action
    breaker's alert says the count that tripped, the exercises' by its `source`; any other, the real's (the
    whole fleet)."""
    etype = str((e or {}).get("escalation_type") or "")
    if etype == "action_breaker_tripped" and (e or {}).get("source") == "exercise":
        return _EXERCISE_BREAKER_LABEL
    return _ESCALATION_LABELS.get(etype, etype)


def _breaker_envelope(e: dict) -> str:
    """DJA1b: the count a card the action breaker held was held in (`action_breaker.envelope_of`, its one
    rule: an exercise on the sentinel of production is the real's), "" for any other card — what the
    console's GUARDRAILS filters TO JUDGE by."""
    from glorfindel import action_breaker
    held = action_breaker.held_of(e) if e.get("escalation_type") == action_breaker.HELD_TYPE else {}
    return action_breaker.envelope_of(held) if held else ""


# JUG1 (#760): the card of a disruptive action Glorfindel took alone (`non_disruptive`,
# `full_auto`), once its check held — a judgement after the fact, never an action to approve (not in
# `action_queue.APPROVABLE_TYPES`: no one-click execute, no proposal signed). Its `action` is the
# action that ran, so the report counts it among the disruptive ones; `executed` says the mode, the
# check and the evidence; `action_keys`, the action it stands for: one card per action, whatever
# the watch's restarts (`record`, `action_key`), never folded into another's.
EXECUTED_TYPE = "autonomous_action"


def executed_key(signal_id: str, resource_id: str, action: str, ip: str = "") -> str:
    """The key of one autonomous action: the cycle's signal (one per cycle), the VM, the action and
    the address it blocked — never the time it ran."""
    return ":".join(("executed", str(signal_id or "?"), str(resource_id or "").rstrip("/").lower(),
                     str(action or ""), str(ip or "")))


def _keys_of(e: dict) -> list[str]:
    keys = e.get("action_keys")
    return [k for k in keys if isinstance(k, str)] if isinstance(keys, list) else []


UNATTRIBUTED = "unattributed"


def card_title(e: dict) -> str:
    """RTT1a (#1174): the title of a cloud detection's card — its rule's (`rule_title`, written with
    the card), else the neutral one of its type (a card written before RTT1a); '' for a card of any
    other type. Raw text: each surface escapes it as it escapes any (SEC6)."""
    return rule_title.shown(e)


def unattributed(e: dict) -> dict | None:
    """SLF1 (#929): what a card on a detection attributed to no VM says in place of its resource —
    ``{"candidates": [the VMs watched, sorted], "appliance": ""}`` —, or None for a card whose
    resource is its own. The RulePoller anchors such a detection on a VM it does not name (one card,
    VM-aimed actions held): the card is filed there, never about it. A card recorded so
    (`attribution`), or held by the attribution guard (`unattributed_signal`, before SLF1: its
    candidates not kept). Never a card filed on its target (AL1c): it names what it is about."""
    if not isinstance(e, dict) or isinstance(e.get("target"), dict):
        return None
    a = e.get("attribution")
    if isinstance(a, dict) and a.get("state") == UNATTRIBUTED:
        cands = a.get("candidates")
        return {"candidates": [str(c) for c in cands if isinstance(c, str)] if isinstance(cands, list) else [],
                "appliance": str(a.get("appliance") or "")}
    if e.get("escalation_type") == "unattributed_signal":
        return {"candidates": [], "appliance": ""}
    return None


def _attribution_of(e: dict) -> str:
    """The dedup's word on a card (SEC-A4's anchor, SLF1): an unattributed detection never folds into
    a card of its anchor VM, nor the reverse."""
    a = e.get("attribution") if isinstance(e, dict) else None
    return UNATTRIBUTED if isinstance(a, dict) and a.get("state") == UNATTRIBUTED else ""


def _rows_of(card_id: str, rows: list[dict], rows_omitted: int, rows_since: str | None, rows_card: str,
             rows_fresh: tuple[list[dict], int, str] | None) -> tuple[list[dict], int, str | None]:
    """UND1 (r2): the entries a card written takes — those held, when they are its own or not yet any card's;
    the detection's alone (`rows_fresh`) when they are another card's."""
    if rows_fresh is not None and rows_card and card_id != rows_card:
        return rows_fresh
    return rows, rows_omitted, rows_since


@_locked
def record(
    signal_id: str,
    resource_id: str,
    action: str,
    escalation_type: str,
    reason: str,
    run_id: str = "",
    suggested_steps: list[str] | None = None,
    ttp: str = "",
    severity: str = "",
    proposal_id: str = "",
    proposed_query: str = "",
    confidence: float = 0.0,
    action_params: dict | None = None,
    rule_name: str = "",
    source: str = "",
    exercise_run: str = "",
    explanation: str = "",
    replaces: dict[str, str] | None = None,
    identity_plan: dict | None = None,
    target: dict | None = None,
    action_key: str = "",
    executed: dict | None = None,
    attribution: dict | None = None,
    ceiling: dict | None = None,
    enquete: dict | None = None,
    gate_exception: dict | None = None,
    breaker: dict | None = None,
    lecon: dict | None = None,
    threshold: dict | None = None,
    corroboration: dict | None = None,
    forensic: dict | None = None,
    audit_hint: dict | None = None,
    who: dict | None = None,
    wrote: dict | None = None,
    rows: list[dict] | None = None,
    rows_omitted: int = 0,
    rows_since: str | None = None,
    dedup_of: dict | None = None,
    rows_card: str = "",
    rows_fresh: tuple[list[dict], int, str] | None = None,
    refusal: dict | None = None,
) -> str:
    """Append an escalation and return its id.

    `rows`, `rows_omitted`, `rows_since`, `dedup_of` (UND1, #2040, glorfindel/card_rows.py): on a card
    `undecided_detection`, its entries, one per address (source, attempts, VM, the login the correlation saw),
    how many the bound left out, since when the watch holds them (its restart starts them again: a card whose
    `first_seen` is before `rows_since` saw more), and the decision whose dedup's window held a duplicate. For
    the console; display only. Never part of the dedup, nor of what the model reads; the latest each time the
    card folds (`dedup_of` kept when the detection folded is no duplicate: the latest duplicate's, maybe not
    the latest row's). None: no key — a card written before UND1 has none. `rows_card`, the card these
    entries are (`card_rows.Kept.card`, "" not yet written): a card written that is another — new, or another
    attribution's — takes `rows_fresh` in their place, (`rows`, `rows_omitted`, `rows_since`) of the detection
    alone (UND1 r2): never the entries of a card judged before it, nor another's (`_rows_of`).

    `who` (WHO1, #1976, glorfindel/caller_who.py): on a card of the control plane, who made the operation —
    its name and where it was read, its ids, its address, its time, its status, its marks, whether it is a
    known caller (an operator, Glorfindel, an injector: WHO2) and, in an exercise window, why the card is real
    all the same (`window`, WHO2). For the console; display only. Never part of the dedup: two
    rows that fold today fold still. None: no key, the card as it was; a card written before WHO1 has none.

    `wrote` (CPW1, #2024, glorfindel/card_wrote.py): on a card of the control plane, what the operation wrote — a
    role assigned (the role, the principal, the scope, a privileged role's mark) or a NSG's rules (each rule, one
    open to any source marked), and what could not be read (`limits`). For the console; display only, as `who`:
    never part of the dedup, the severity, the mode nor the action. None: no key; a card written before CPW1 has
    none.

    `forensic` (ISO10c, #1698): on a card that proposes `isolate_vm`, the signal's sources within a declared
    forensic source (`forensic_signal_sources`, `forensic_note`, `forensic_sources_unread`:
    glorfindel/response/forensic_source.py, `card_field`) — said before the click, the isolation not holding
    against them. Never part of the dedup; a card folded keeps what it said (`card_merged`). None or {}: the
    card as it was, byte for byte.

    `corroboration` (SEC-A3b, #1391): the verdict of the corroboration (glorfindel/corroboration.py) — its
    status, its source, the address it proves, why. Kept on the card for the console and the bot, the latest
    each time the card folds; never part of the dedup (the type is: `corroboration_pending` and
    `uncorroborated_signal` never fold into one another).

    `audit_hint` (SEC-A3e, #1699, glorfindel/audit_source.py): what the audit channel's table found for this
    card, said as a hint — never a proof (CR17). Beside the card, the latest each time it folds; never part of
    the dedup nor of what is material: it changes neither the type, nor the key, nor the debit of the card.

    `refusal` (RFS1, #2183, glorfindel/decision_refusal.py): the model refused this decision — which one, which one
    decided in its place (or none), its line. For the console, the bot, the CLI and the learned threshold; never part
    of the dedup. It follows the decision the card says: written (or taken away) when a decision made again rewrites
    the card; a refusal that left nobody to decide, not said yet, rewrites it. None: no key.

    `gate_exception` (PRT3, #1308, glorfindel/gate_exceptions.py): the exception the watch proposes on a card
    `gate_exception_proposed` — its VM, rule, motif, base; the human's answer is written beside it
    (`answer_exception`). And PRT3's motif: a card written while a detection's decision is in flight carries
    that detection's motif (`gate_exceptions.stamp`), what three « False alarm » verdicts are counted by.

    `breaker` (DJA1, #1307): on a card the breaker of the actions held (`action_breaker`), its incident —
    the rule, the source, its key (`motif`) —, what approving it gives back to the autonomy. Part of the
    dedup: a card of one incident never folds into another's.

    `lecon` (ENQ6a, #1312): on a card of `LESSON_TYPE`, the lesson that relaxes it proposes — its
    hypothesis, its VM, its rule, its sources (`glorfindel/enquiry/relache.py`). Such a card never folds
    into another: each is one lesson on one object.

    `threshold` (CAL1, #1323): on a card of `THRESHOLD_TYPE`, the lowering it proposes — its action, the base
    it lowers, the threshold it proposes, the bands that hold it (`glorfindel/learned_threshold.py`). Such a
    card never folds into another: each is one lowering, from one base.

    `enquete` (ENQ5b, #1284, GLORFINDEL_ENQUIRY=loop): what the cycle's enquiry says — each hypothesis of
    the sheet, its state, its verdict on this cycle and what settled it, each read with its state, the gaps
    (`glorfindel/enquiry/decision.py`, `carte`). Kept on the card for the console, which writes none of it
    raw; never part of the dedup. None (``fixed``): the card is today's, no key added.

    `ceiling` (RDW1, #994): the rule's ceiling brought the decision back — the rule, the model's
    proposal and its confidence, the action it was brought back to, what the rule allows, why. Kept on
    the card for the console, which says both proposals; never part of the dedup.

    `attribution` (SLF1, #929): on a detection of the data plane attributed to no VM, what the card
    says in place of its resource — ``{"state": "unattributed", "candidates": […]}`` (`unattributed`);
    its `resource_id` stays the VM it is anchored on, where it is filed. Part of the dedup: such a
    card never folds into a card of its anchor VM, nor the reverse.

    `action_key` (JUG1, #760: `executed_key`): the autonomous action this card stands for. A card
    that already holds it — pending or not, judged or not — is the one: its id is returned and
    nothing is written, after a restart of the watch too. `executed`: what the action's card says
    (its mode, its check, its evidence).

    `target` (AL1c, #597): what a card of the control plane or of an identity is about
    (glorfindel/card_target.py) — kept on the card for the console and Discord; its `resource_id`
    is the target's.

    `replaces` (L1A, #480): the pending cards this one takes the place of, by id, each with
    the note of its closure — closed in the same write as this card is written, never before.
    Closed first, then the new card refused (a full disk), no card was left: the old one
    closed, the mark of what was said kept from before, and a pass that could not read the
    block again (its check unverified) said nothing — a disappearance in silence (L1). The
    write refused, both stay as they were. Closed before the dedup below: a replaced card
    never takes the new one in.

    Dedup: a pending escalation with the same action + resource_id + escalation_type
    is NOT duplicated — instead the standing one is kept as a single card and made
    *live*:
      - `occurrences` is incremented and `last_seen` bumped (cheap, every re-fire) so
        the operator sees "this keeps happening" at a glance (`first_seen` is preserved);
      - the expensive content (reason / suggested_steps / confidence) is refreshed ONLY
        on a MATERIAL change (a confidence shift ≥ _MATERIAL_CONFIDENCE_DELTA) so the
        card reflects the current situation without flickering on every poll, and the
        FIRST triage is preserved (`first_reason` / `first_suggested_steps`).
    This stops the re-decide output from being silently discarded on a persistent
    finding (the stale-card behaviour seen in the field).

    `source` (B2, eregion_core/exercise.py): `exercise` when an injector's window covers
    this VM, else `real` (empty on older cards = real). It is part of the dedup key: a
    real detection never merges into a pending exercise card, nor the reverse.
    A `control_plane_change` card (AL1) never merges: each is one operation. Nor an
    `identity_change` card (C2): each is one finding on one identity. Nor two cards whose
    action names two addresses (`action_params.ip`, SEC2): one card per address.
    Nor a card of the reassertion's (`reassert-…`, `state-unreadable-…`) and a card of
    another origin, either way (I3G): the graph's `verification_failed` card on a VM, still
    pending, took in the alert that its isolation vanished — its text, kept or overwritten,
    no notification, and the reassertion, which reads its own ids, never found it; folded
    the other way, the graph's re-fire overwrote the alert's text, its id still read « said ».
    """
    rid_lower = resource_id.lower()
    now = datetime.now(timezone.utc).isoformat()
    steps = suggested_steps or []
    lines = _lines_to_rewrite() if _STORE.exists() else []
    if replaces:
        lines = _replaced(lines, replaces, now)
    if action_key:
        for line in lines:
            e = _card_of(line)
            if isinstance(e, dict) and action_key in _keys_of(e):
                # FS1i: a card another hand wrote with the key never takes the watch's action in (own_cards).
                if own_cards.owns(e.get("id")):
                    return str(e.get("id") or "")   # JUG1: one card per action, never a second
    if lines:
        for i, line in enumerate(lines):
            e = _card_of(line)
            if e is None:
                continue
            if escalation_type == ESSENTIAL_LOSS_TYPE and e.get("escalation_type") == escalation_type:
                if e.get("signal_id") == signal_id and own_cards.owns(e.get("id")):
                    return str(e["id"])  # Same transition retried after a failed state write.
                continue
            if (
                e.get("status") == "pending"
                # FS1i (#1770, §2.4): never into a card another hand wrote — the watch writes its own beside
                # it, and the other's never carries the watch's decision nor its proposal (own_cards).
                and own_cards.owns(e.get("id"))
                and str(e.get("resource_id") or "").lower() == rid_lower
                and e.get("action") == action
                and e.get("escalation_type") == escalation_type
                and (e.get("source") or "real") == (source or "real")
                # SLF1: a detection attributed to no VM, on its anchor's card, would be counted as
                # that VM's (a hundred re-fires of the watch's own channel on one VM's card).
                and _attribution_of(e) == _attribution_of({"attribution": None if target else attribution})
                # A control-plane card is one operation (who, what, which resource — AL1):
                # the next one, perhaps on Glorfindel's own rules, is never folded into it.
                and escalation_type != "control_plane_change"
                # Nor an identity card (C2): the next, perhaps on Glorfindel's own identity.
                and escalation_type != "identity_change"
                # Nor a breaker's alert (PRT2): each is one breaker on one day, said once already.
                and escalation_type != "model_budget_tripped"
                # Nor logs gone silent (LOGF1): each is one table's episode — two tables never one card.
                and escalation_type != "logs_silent"
                # Nor PRT3's proposals and breaks: each is one exception, answered or said on its own.
                and escalation_type not in (gate_exceptions.PROPOSAL_TYPE, gate_exceptions.BROKEN_TYPE)
                # Nor the breaker of the actions' alert (DJA1): each is one trip, said once.
                and escalation_type != "action_breaker_tripped"
                # A card it held is one incident's (DJA1): approving it gives that incident back, never another.
                and (escalation_type != "action_breaker"
                     or (e.get("breaker") or {}).get("motif") == (breaker or {}).get("motif"))
                # Two addresses are two cards (SEC2): folded into one, its approval
                # blocked the first address only, the other never said.
                and (e.get("action_params") or {}).get("ip") == (action_params or {}).get("ip")
                # One origin, one card (I3G): what the reassertion says is said by its own card,
                # with its text and its notification — never folded into the graph's.
                and _reassertion(e.get("signal_id")) == _reassertion(signal_id)
                and _drain_follow(e.get("signal_id")) == _drain_follow(signal_id)
                # A detection without a decision of the model (SEC-A2): one card per VM and rule,
                # never one rule's folded into another's.
                and (escalation_type != "undecided_detection" or e.get("rule_name", "") == rule_name)
                # JUG1: each action taken alone has its own card — judged on its own, counted once
                # each among the disruptive actions; never folded into the card of another.
                and escalation_type != EXECUTED_TYPE
                # ENQ6a: each lesson its own card — two hypotheses on one VM are two lessons to accept.
                and escalation_type != LESSON_TYPE
                # CAL1: each lowering its own card, accepted or left as it was proposed.
                and escalation_type != THRESHOLD_TYPE
            ):
                e["occurrences"] = int(e.get("occurrences", 1)) + 1
                e["last_seen"] = now
                gate_exceptions.stamp(e, new=False)     # PRT3: a detection of another motif folded, mixed
                try:
                    material = abs(
                        float(confidence or 0.0) - float(e.get("confidence") or 0.0)
                    ) >= _MATERIAL_CONFIDENCE_DELTA
                except (TypeError, ValueError):
                    material = False
                # COR1: a compromise said now, or a severity that rises — the card says it.
                rises = _SEVERITY_RANK.get(severity or "", 0) > _SEVERITY_RANK.get(e.get("severity") or "", 0)
                said = _says_compromise(reason) and not _says_compromise(e.get("reason"))
                material = material or rises or said
                # SEC-A2: the card of the detections without a decision names the latest of them.
                material = material or escalation_type == "undecided_detection"
                # ISO9b (#1701): a verdict of the corroboration that changes (its status, its source, its
                # address) — the card says why it waits now, never the reason of a verdict it no longer carries
                # (R-B05: « no proof » before, « its flows alone » now); the first kept in `first_reason`.
                material = material or _verdict_changed(e.get("corroboration"), corroboration)
                material = material or decision_refusal.newly_undecided(e, refusal)      # RFS1: nobody decided
                # DJA1b: a breaker's card held again names the latest trip that held it — approved, it
                # gives its incident back under the trip open now; its text says that trip's (a state read
                # unreadable included).
                if escalation_type == "action_breaker" and breaker:
                    material = material or (e.get("breaker") or {}).get("trip") != breaker.get("trip")
                    e["breaker"] = dict(breaker)
                if rises:
                    e["severity"] = severity
                if material:
                    # Preserve the initial triage before overwriting with the latest.
                    e.setdefault("first_reason", e.get("reason", ""))
                    e.setdefault("first_suggested_steps", e.get("suggested_steps", []))
                    e.setdefault("first_confidence", e.get("confidence", 0.0))
                    # COR1: a card that says a compromise keeps saying it — a plain re-fire of
                    # the same address (a scanner that goes on) never wipes it out.
                    if _says_compromise(reason) or not _says_compromise(e.get("reason")):
                        e["reason"] = reason
                    e["suggested_steps"] = steps
                    e["confidence"] = confidence
                    e.pop("refusal", None)                      # RFS1: that of the decision said, never another's
                    if refusal:
                        e["refusal"] = dict(refusal)
                    if explanation:
                        e["explanation"] = explanation
                    e["updated_at"] = now
                    # DOS13 (#2076): a decision made again — the only rewrite that moves its time; a note never does.
                    e["decided_at"] = now
                # FS1a, FS1b: seen again — signed again past an age. SEC-B: from the watch's own
                # decision, its port included, never the card's; the card then says that decision.
                if _propose(e, _decision(action, resource_id, escalation_type, action_params)):
                    e["action_params"] = dict(action_params or {})
                if ceiling and (material or "ceiling" not in e):
                    e["ceiling"] = dict(ceiling)            # RDW1: the latest proposal the rule capped
                if enquete and (material or "enquete" not in e):
                    e["enquete"] = dict(enquete)            # ENQ5b: the latest enquiry's hypotheses
                if corroboration:
                    e["corroboration"] = dict(corroboration)    # SEC-A3b: the latest verdict
                if forensic:                                    # ISO10c: what it said kept, the new one added
                    from glorfindel.response.forensic_source import card_merged
                    e.update(card_merged(e, forensic))
                if audit_hint:
                    e["audit_hint"] = dict(audit_hint)          # SEC-A3e: the latest hint, never a proof
                if who:
                    e["who"] = dict(who)                        # WHO1: the latest caller, never the dedup's
                if wrote:
                    e["wrote"] = dict(wrote)                    # CPW1: the latest write, never the dedup's
                if rows is not None:                            # UND1: the card's entries, the latest
                    held, n_omitted, since = _rows_of(e["id"], rows, rows_omitted, rows_since, rows_card, rows_fresh)
                    e["rows"], e["rows_omitted"] = [dict(r) for r in held], int(n_omitted)
                    e["rows_since"] = since                     # UND1: since the watch holds them
                if dedup_of:
                    e["dedup_of"] = dict(dedup_of)              # UND1: the decision the latest duplicate followed
                lines[i] = json.dumps(e, default=str)
                _write_lines(_followed(lines, replaces, now, e["id"]))
                return e["id"]

    esc = {
        "id": str(uuid.uuid4()),
        "timestamp": now,
        # DOS13 (#2076): the time of the card's decision — moved by a decision made again (`material`, above) only,
        # never by a note (`refresh`, `note_identity_check`, `note_door_read`), as `updated_at` is.
        "decided_at": now,
        "first_seen": now,
        "last_seen": now,
        "occurrences": 1,
        "signal_id": signal_id,
        "resource_id": resource_id,
        "action": action,
        "escalation_type": escalation_type,
        "reason": reason,
        "run_id": run_id,
        "suggested_steps": steps,
        "ttp": ttp,
        "severity": severity,
        "proposal_id": proposal_id,
        "proposed_query": proposed_query,
        "confidence": confidence,
        "action_params": action_params or {},
        "rule_name": rule_name,
        "source": source,
        "exercise_run": exercise_run,
        # The model's plain-language explanation of the decision — what an operator judges
        # on; `reason` is often the gate's wording (a mode hold, low confidence).
        "explanation": explanation,
        "status": "pending",
        "resolved_at": None,
    }
    if target:
        # AL1c (#597): what a card of the control plane or of an identity is filed on — its
        # `resource_id` is the target's id; `vms`, the VMs an NSG covers, where the console shows it.
        esc["target"] = target
    if isinstance(attribution, dict) and attribution.get("state") == UNATTRIBUTED and not target:
        # SLF1: filed on its anchor VM, about none — the card says so, and names the candidates.
        esc["attribution"] = {"state": UNATTRIBUTED,
                              "candidates": [str(c) for c in (attribution.get("candidates") or [])],
                              **({"appliance": str(attribution["appliance"])} if attribution.get("appliance") else {})}
    if identity_plan:
        # IR1a: the plan of an identity card, and the thread of its checks (« Verify »). Never a
        # proposal of FS1a: an identity card holds no action (`action_queue.proposed_verbs`).
        esc["identity_plan"] = identity_plan
        esc["identity_checks"] = []
        # IR1cd: the watch's proposals, one per verb of its own plan the identity executor may do (§3.2) —
        # signed by the watch alone, from its plan, never from a card read in the store.
        from glorfindel import identity_proposal
        identity_proposal.join(esc, identity_plan, _PROPOSER)
    if action_key:
        esc["action_keys"] = [action_key]
    if executed:
        esc["executed"] = executed
    if ceiling:
        esc["ceiling"] = dict(ceiling)
    if corroboration:
        esc["corroboration"] = dict(corroboration)      # SEC-A3b
    if forensic:
        esc.update(forensic)                            # ISO10c: the signal's forensic source, said before the click
    if audit_hint:
        esc["audit_hint"] = dict(audit_hint)            # SEC-A3e: a hint, never a proof
    if refusal:
        esc["refusal"] = dict(refusal)                  # RFS1: the model refused, which one decided
    if who:
        esc["who"] = dict(who)                          # WHO1: who made the operation, for the console
    if wrote:
        esc["wrote"] = dict(wrote)                      # CPW1: what the operation wrote, for the console
    if rows is not None:                                # UND1: one entry per address, for the console
        held, n_omitted, since = _rows_of(esc["id"], rows, rows_omitted, rows_since, rows_card, rows_fresh)
        esc["rows"], esc["rows_omitted"] = [dict(r) for r in held], int(n_omitted)
        esc["rows_since"] = since
    if dedup_of:
        esc["dedup_of"] = dict(dedup_of)                # UND1: the decision whose window held it
    if enquete:
        esc["enquete"] = dict(enquete)              # ENQ5b: the enquiry's hypotheses, for the console
    if gate_exception:
        esc["gate_exception"] = dict(gate_exception)    # PRT3: the exception proposed, its answer beside it
    gate_exceptions.stamp(esc, new=True)            # PRT3: the motif of the detection in flight
    if breaker:
        esc["breaker"] = dict(breaker)              # DJA1: the incident the breaker held it for
    if lecon and escalation_type == LESSON_TYPE:
        esc["lecon"] = dict(lecon)                  # ENQ6a: the lesson of the client's layer, to accept
    if threshold and escalation_type == THRESHOLD_TYPE:
        esc["threshold"] = dict(threshold)          # CAL1: the lowering of a learned threshold, to accept
    if escalation_type in rule_title.NEUTRAL:
        # RTT1a (#1174): the title its rule declares, read from the rule (its name only chooses which),
        # never from the signal nor the model; written once, here — a rule renamed later never rewrites
        # it. A cloud card never folds (above): no re-fire writes it again either.
        esc[rule_title.FIELD] = rule_title.for_card(rule_name, escalation_type)
    # FS1a: the watch's proposal, when the card holds an action — its own decision (SEC-B).
    _propose(esc, _decision(action, resource_id, escalation_type, action_params))
    # Rewritten whole, as every write of the store: an append seen half-done by a reader
    # made its last line unreadable (SEC3, V-10). The cards it replaces closed in it (L1A).
    lines = _followed(lines, replaces, now, esc["id"])     # HLD1: the cards it closed name it
    _write_lines([ln for ln in lines if ln.strip()] + [json.dumps(esc, default=str)])
    own_cards.add(esc["id"])                        # FS1i: the watch's, kept across its restart
    _after_unlock(_notify, esc)
    return esc["id"]


# HLD1 (#1486): a card closed by the card that takes its place (`replaces`) names it, and when (`REPLACED_AT`). One
# event, one card to judge: it leaves TO JUDGE and the report's counts while its successor carries its verdict
# (`covered`). A card awaiting its proof (corroboration_wait) stood in TO JUDGE beside its « Not corroborated ».
REPLACED_FIELD = "replaced_by"
REPLACED_AT = "replaced_at"


def _followed(lines: list[str], replaces: dict[str, str] | None, now: str, by: str) -> list[str]:
    """The store's lines, each card of `replaces` this write closed (`_replaced`: closed at `now`) naming `by`, its
    successor — never one a human closed before."""
    if not replaces:
        return lines
    out = []
    for line in lines:
        e = _card_of(line)
        if isinstance(e, dict) and e.get("id") in replaces and e.get("resolved_at") == now and e.get("id") != by:
            e[REPLACED_FIELD], e[REPLACED_AT] = by, now
            line = json.dumps(e, default=str)
        out.append(line)
    return out


def _replaced(lines: list[str], replaces: dict[str, str], now: str) -> list[str]:
    """The store's lines, each pending card of `replaces` closed with its note (L1A) — a card
    closed since (by the operator) left as it is: its word stays the last."""
    out = []
    for line in lines:
        e = _card_of(line)
        if e is None:
            out.append(line)
            continue
        if isinstance(e, dict) and e.get("id") in replaces and e.get("status") == "pending":
            e["status"] = "resolved"
            e["resolved_at"] = now
            if replaces[e["id"]]:
                e["resolution"] = replaces[e["id"]]
            line = json.dumps(e, default=str)
        out.append(line)
    return out


@_locked
def resolve(escalation_id: str, note: str = "") -> None:
    """Mark an escalation as resolved — `note`: what resolved it, when Glorfindel did
    (an orphan rule taken off, A3)."""
    if not _STORE.exists():
        return
    lines = _lines_to_rewrite()
    updated = []
    for line in lines:
        e = _card_of(line)
        if e is None:                   # SEC-B: kept as it is, never lost, never a failure
            updated.append(line)
            continue
        if e.get("id") == escalation_id:
            e["status"] = "resolved"
            e["resolved_at"] = datetime.now(timezone.utc).isoformat()
            if note:
                e["resolution"] = note
        updated.append(json.dumps(e, default=str))
    _write_lines(updated)


@_locked
def refresh(escalation_id: str, reason: str, **fields) -> bool:
    """A pending card's text brought up to what it says now (SEC13: a check's last error),
    its first text kept in `first_reason`; `fields` written beside it. False when the card
    no longer waits. A note: its `updated_at` moves, never its `decided_at` (DOS13)."""
    if not _STORE.exists():
        return False
    lines, done = _lines_to_rewrite(), False
    for i, line in enumerate(lines):
        e = _card_of(line)
        if e is None:
            continue
        if e.get("id") == escalation_id and e.get("status") == "pending":
            now = datetime.now(timezone.utc).isoformat()
            e.setdefault("first_reason", e.get("reason", ""))
            e.update(fields, reason=reason, updated_at=now, last_seen=now)
            # FS1a, FS1b: seen again — signed again past an age. SEC-B: only the proposal this
            # watch signed on this card, while the card carries it — never from the card's fields.
            _propose(e)
            lines[i], done = json.dumps(e, default=str), True
    if done:
        _write_lines(lines)
    return done


# IR1a: the checks a card keeps (its thread), newest last.
IDENTITY_CHECKS_KEPT = 20


def _rewrite_one(escalation_id: str, change) -> dict | None:
    """`change(e)` on the pending card `escalation_id` (under the lock, by the caller); the card
    changed, or None."""
    if not _STORE.exists():
        return None
    lines, found = _lines_to_rewrite(), None
    for i, line in enumerate(lines):
        e = _card_of(line)
        if e is not None and e.get("id") == escalation_id and e.get("status") == "pending":
            change(e)
            lines[i], found = json.dumps(e, default=str), e
    if found is not None:
        _write_lines(lines)
    return found


@_locked
def request_identity_check(escalation_id: str) -> str:
    """The console's « Verify » on an identity card (IR1a): a request the watch reads, and answers
    by reading Graph (`identity_checks.run_requested`) — the console never reads Graph itself. The
    time of the request; KeyError when no pending card has this id, ValueError when it has no plan."""
    now = datetime.now(timezone.utc).isoformat()
    seen: dict = {}

    def change(e):
        seen["card"] = dict(e)
        if e.get("escalation_type") == "identity_change" and isinstance(e.get("identity_plan"), dict):
            e["identity_check_requested"] = now

    card = _rewrite_one(escalation_id, change)
    if card is None:
        raise KeyError(f"no pending card {escalation_id}")
    if "identity_check_requested" not in card or card["identity_check_requested"] != now:
        raise ValueError("this card has no identity plan to verify")
    return now


@_locked
def note_identity_check(escalation_id: str, result: dict) -> bool:
    """The watch's check, noted on the card's thread (`identity_checks`, the last
    IDENTITY_CHECKS_KEPT); the request it answers cleared, unless a newer one came meanwhile."""
    def change(e):
        thread = [c for c in (e.get("identity_checks") or []) if isinstance(c, dict)]
        e["identity_checks"] = (thread + [result])[-IDENTITY_CHECKS_KEPT:]
        asked = e.get("identity_check_requested") or ""
        if asked and asked <= (result.get("requested_at") or ""):
            e.pop("identity_check_requested", None)
        e["updated_at"] = datetime.now(timezone.utc).isoformat()

    return _rewrite_one(escalation_id, change) is not None


def identity_checks_requested() -> list[dict]:
    """The pending identity cards whose « Verify » waits for the watch."""
    return [e for e in pending() if e.get("escalation_type") == "identity_change"
            and isinstance(e.get("identity_plan"), dict) and e.get("identity_check_requested")]


@_locked
def request_door_check(escalation_id: str) -> str:
    """The console's « Verify » on a card ``lift_door_open`` (LEV5, §4.6): a request the watch reads, and
    answers by reading the door now (its pass of the recoveries, run at once) — nothing lifted. The time of
    the request; KeyError when no pending card has this id, ValueError when it is not such a card."""
    now = datetime.now(timezone.utc).isoformat()

    def change(e):
        if e.get("escalation_type") == "lift_door_open":
            e["door_check_requested"] = now

    card = _rewrite_one(escalation_id, change)
    if card is None:
        raise KeyError(f"no pending card {escalation_id}")
    if card.get("door_check_requested") != now:
        raise ValueError("this card has no door to verify")
    return now


@_locked
def note_door_read(resource_id: str, read: dict) -> int:
    """The watch's reading of the door (LEV5), noted on the VM's pending cards ``lift_door_open`` when a
    « Verify » asked before it (the request cleared) or the verdict changed — never a rewrite at each pass
    for nothing new. The number of cards noted."""
    if not _STORE.exists():
        return 0
    rid = str(resource_id or "").rstrip("/").lower()
    lines, n = _lines_to_rewrite(), 0
    for i, line in enumerate(lines):
        e = _card_of(line)
        if e is None or e.get("status") != "pending" or e.get("escalation_type") != "lift_door_open" \
                or str(e.get("resource_id") or "").rstrip("/").lower() != rid:
            continue
        answered = _not_after(e.get("door_check_requested"), read.get("read_at"))
        if not answered and (e.get("door_read") or {}).get("verdict") == read.get("verdict"):
            continue
        e["door_read"] = dict(read)
        if answered:
            e.pop("door_check_requested", None)
        e["updated_at"] = datetime.now(timezone.utc).isoformat()
        lines[i], n = json.dumps(e, default=str), n + 1
    if n:
        _write_lines(lines)
    return n


def _not_after(asked, read_at) -> bool:
    """A request answered by a reading: asked no later than read (to the second the reading notes)."""
    try:
        a, r = (datetime.fromisoformat(str(x).replace("Z", "+00:00")) for x in (asked, read_at))
        return bool(asked) and a.replace(microsecond=0) <= r
    except (TypeError, ValueError):
        return False


def door_checks_requested() -> list[dict]:
    """The pending cards ``lift_door_open`` whose « Verify » waits for the watch."""
    return [e for e in pending() if e.get("escalation_type") == "lift_door_open" and e.get("door_check_requested")]


@_locked
def resolve_by_resource(resource_id: str, action: str) -> int:
    """Resolve all pending escalations matching resource_id + action.

    resource_id comparison is case-insensitive — Azure ARM IDs are
    case-insensitive but Python string equality is not.
    """
    if not _STORE.exists():
        return 0
    rid_lower = resource_id.lower()
    lines = _lines_to_rewrite()
    updated = []
    count = 0
    now = datetime.now(timezone.utc).isoformat()
    for line in lines:
        e = _card_of(line)
        if e is None:                   # SEC-B: kept as it is, never lost, never a failure
            updated.append(line)
            continue
        if (
            e.get("status") == "pending"
            and str(e.get("resource_id") or "").lower() == rid_lower
            and e.get("action") == action
        ):
            e["status"] = "resolved"
            e["resolved_at"] = now
            count += 1
        updated.append(json.dumps(e, default=str))
    _write_lines(updated)
    return count


@_locked
def resolve_by_proposal(proposal_id: str) -> int:
    """Resolve all pending proposed_rule escalations for a given proposal_id."""
    if not _STORE.exists() or not proposal_id:
        return 0
    lines = _lines_to_rewrite()
    updated = []
    count = 0
    now = datetime.now(timezone.utc).isoformat()
    for line in lines:
        e = _card_of(line)
        if e is None:
            updated.append(line)
            continue
        if (
            e.get("status") == "pending"
            and e.get("escalation_type") == "proposed_rule"
            and e.get("proposal_id") == proposal_id
        ):
            e["status"] = "resolved"
            e["resolved_at"] = now
            count += 1
        updated.append(json.dumps(e, default=str))
    _write_lines(updated)
    return count


def pending(strict: bool = False) -> list[dict]:
    """Return all unresolved escalations, oldest first. ``strict`` (SEC-M r2): a store refused raises
    StoreUnreadable — for a guard that must fail closed (the lift's door, the breaker's witness), never « no card »."""
    if not _STORE.exists():
        return []
    result = []
    for line in (_read_lines() if strict else _readable_lines()):
        e = _card_of(line)              # SEC-B: a line that is not a card passed over, said once
        if e is not None and e.get("status") == "pending":
            result.append(e)
    return result


def card_of(escalation_id: str) -> dict:
    """The card a reference names — its full id, or a unique prefix of at least 6 characters (the
    console, the TUI and `pending`'s commands give 8; CMD1: `glorfindel ack <8 characters>` used to
    match nothing and say « acknowledged »). ValueError on a prefix too short or ambiguous, or a store refused (its
    reason, SEC-M r2); KeyError when no card matches. The card as stored, whatever its status."""
    ref = (escalation_id or "").strip().lower()
    if len(ref) < 6:
        raise ValueError("give the card id, or at least its first 6 characters")
    try:
        lines = _read_lines() if _STORE.exists() else []
    except StoreUnreadable as exc:      # SEC-M r2: the reason said, never « no card »
        raise ValueError(f"no card read: {exc}") from None
    cards = [e for line in lines if (e := _card_of(line)) is not None]
    exact = [e for e in cards if str(e.get("id", "")).lower() == ref]
    hits = exact or [e for e in cards if str(e.get("id", "")).lower().startswith(ref)]
    if not hits:
        raise KeyError(f"no card {escalation_id}")
    if len(hits) > 1:
        raise ValueError(f"{escalation_id} matches {len(hits)} cards — give more characters")
    return hits[0]


# DOS7 (#1321): where an isolation's dossier is said — with the bot, in the VM's thread; without it, by the
# webhook, here (glorfindel/dossier_notice.py, vm_notices.say) — and always on the console's card.
DOSSIER_IN_THREAD = "Dossier: in the VM's thread, and on the console's card."
DOSSIER_BY_WEBHOOK = "Dossier: said here step by step, and on the console's card."


def _action_words(action: str, resource_id: str, run_id: str, confidence: float, explanation: str,
                  verified: bool | None, ttp: str, severity: str, note: str, card: str,
                  mode: str) -> tuple[str, str, str, dict]:
    """An autonomous action's announcement: (title, text, level) for the VM's thread, and the
    webhook's (Slack) message as it always was — the card to judge named in both (JUG1)."""
    from glorfindel.chat_text import webhook_code, webhook_text
    label = _ACTION_LABELS.get(action) or action
    status = "✓" if verified else ("⚠" if verified is None else "✗")
    pct = f"{int(confidence * 100)}% confidence"
    meta = " · ".join(filter(None, [ttp, severity, pct, f"mode {mode}" if mode else ""]))
    card_said = f"Card to judge: {card[:8]} (console, TO JUDGE)." if card else ""
    # DOS7 (#1321): an isolation has its dossier, said step by step after this announcement.
    dossier_said, dossier_hook = (DOSSIER_IN_THREAD, DOSSIER_BY_WEBHOOK) if action == "isolate_vm" else ("", "")
    # The card and the run before the explanation: a text cut (the webhook's 800 characters, the
    # fallback's: JUG2 review) never loses them.
    from glorfindel.masking import cut, name_said, subscriptions_known
    from glorfindel.masking import shown as masked
    # Kept as written in the notices' store, masked where it is shown — so cut never inside a GUID
    # (MSK3 review: a cut mid-id let its first characters through the masking).
    text = " ".join(filter(None, [
        f"{action} · {meta}.", card_said, dossier_said, f"Run {run_id}." if run_id else "", cut(explanation, 800),
        f"⚠ {cut(note, 300)}" if note else ""]))
    level = "ok" if verified else ("unknown" if verified is None else "failed")
    # Text from outside (the model's, Azure's names): one line each, no link nor mention
    # of its own (SEC6, N-09 — glorfindel/chat_text.py), and no subscription's id (MSK3: the
    # model's explanation may copy the signal's id). `text` goes to the notices' store as written:
    # masked where it is shown (vm_notices.bot_message, webhook_payload). Masked first, then cut
    # (MSK3 review); a command in it names its VM by `<groupe>/<nom>`.
    subs = subscriptions_known(resource_id)
    resource_short = webhook_code(name_said(resource_id))

    def shown(value: str) -> str:
        return masked(value, resource_id, subs)
    payload = {"text": (
        f":robot_face: *{_ACTION_LABELS.get(action) or webhook_text(shown(action))}* {status}  |  `{resource_short}`\n"
        f"`{webhook_code(shown(action))}` · {webhook_text(shown(meta))}\n"
        f"> {webhook_text(shown(explanation)[:800])}\n"
        + (f"> ⚠ {webhook_text(shown(note)[:300])}\n" if note else "")
        + (f"> {webhook_text(card_said)}\n" if card_said else "")
        + (f"> {webhook_text(dossier_hook)}\n" if dossier_hook else "")
        + f"`{webhook_code(shown(run_id))}`"
    )}
    return f"{label} {status}", text, level, payload


def notify_action(
    action: str,
    resource_id: str,
    run_id: str,
    confidence: float,
    explanation: str,
    verified: bool | None,
    ttp: str = "",
    severity: str = "",
    note: str = "",
    key: str = "",
    card: str = "",
    mode: str = "",
) -> str:
    """Announce an autonomous action: in the VM's Discord thread when the bot is configured, else
    by the webhook (GLORFINDEL_WEBHOOK_URL), as before — never both (JUG1, #760: until then it went
    by the webhook, in the channel, even with the bot). `note`: what the action left open (an
    isolation by rules: Azure's DNS / IMDS — S7). `key` (`executed_key`): once per action, after a
    restart too (glorfindel/vm_notices.py); none, every call is said. `card`: the card to judge
    (`EXECUTED_TYPE`), named. Where it went (`bot`, `webhook`, `relayed`, `pending`, `none`,
    `already`) — `pending`: relayed by the webhook, the bot mute, its post unanswered within
    `vm_notices.POST_DEADLINE_S`: the post goes on, and settles the notice at its end (JUG2b). A
    notification never stops the agent.

    JUG2 (#765): the bot configured but mute (its heartbeat absent or stale: glorfindel/bot_beat.py),
    the webhook says it in the channel, the role pinged (`relayed`, vm_notices.say) — and at the
    watch's passes after, an announcement the bot has not posted (vm_notices.relay_pass)."""
    import os
    try:
        title, text, level, payload = _action_words(action, resource_id, run_id, confidence, explanation,
                                                    verified, ttp, severity, note, card, mode)
    except Exception:
        return "none"
    from glorfindel import vm_notices
    detail = {"action": action, "verified": verified, "card": card, "mode": mode, "run_id": run_id}
    key = key or f"action:{uuid.uuid4()}"
    try:
        return vm_notices.say(resource_id, key, EXECUTED_TYPE, title, text,
                              level=level, detail=detail, webhook=payload)
    except Exception:
        # The notices' store refused (a full disk): an autonomous action is always said somewhere
        # (JUG1 review). The bot posts only what the stores hold: its card written and the bot
        # alive, the bot says it in the VM's thread; the bot mute, the webhook says it as the
        # fallback does, its ping with it (JUG2); else the webhook says it, as before the store.
        if not os.environ.get("GLORFINDEL_WEBHOOK_URL", ""):
            return "none"
        bot = discord_bot_configured()
        why = vm_notices.relay_reason() if bot else ""
        if bot and card and not why:
            return "none"
        if why:
            sent = vm_notices.relay({"key": key, "resource_id": resource_id, "kind": EXECUTED_TYPE,
                                     "title": title, "text": text, "level": level, "detail": detail}, why)
            return "relayed" if sent else "none"
        vm_notices.post_webhook(payload, key)
        return "webhook"


def discord_bot_configured(environ=None) -> bool:
    """The Discord bot posts the escalations (one thread per VM): the webhook then stays
    silent. A bot needs its token and its channel — a channel alone runs no bot, and an
    escalation always goes somewhere, or the watch says it does not.

    Only the bot's container holds the token (M-3, #183): docker compose tells the watch
    and the War Room that it is set with GLORFINDEL_DISCORD_BOT ("1" or "", from
    ${DISCORD_BOT_TOKEN:+1}), never its value. Outside compose, DISCORD_BOT_TOKEN itself."""
    import os
    env = os.environ if environ is None else environ
    token = env.get("GLORFINDEL_DISCORD_BOT") or env.get("DISCORD_BOT_TOKEN")
    return bool(token and env.get("DISCORD_CHANNEL_ID"))


def alerting_configured(environ=None) -> bool:
    """An escalation reaches someone: the webhook, or the Discord bot."""
    import os
    env = os.environ if environ is None else environ
    return bool(env.get("GLORFINDEL_WEBHOOK_URL") or discord_bot_configured(env))


def card_payload(esc: dict) -> dict:
    """A card's notification in the webhook's (Slack) format — what `_notify` posts, at once or from
    the notices' queue (JUG2c: glorfindel/vm_notices.py, `queue_card`)."""
    from glorfindel.chat_text import webhook_code, webhook_text
    from glorfindel.masking import name_said, subscriptions_known
    from glorfindel.masking import shown as masked
    # The reason carries the model's words and Azure's names (an Entra application's
    # display name): one line, no link nor mention of its own (SEC6, N-09) — and no
    # subscription's id (MSK3, #772): the message is pasted from the channel too. The action,
    # the TTP, the severity as the bot shows them (the model may name any action); a command of
    # the reason names its VM by `<groupe>/<nom>` (MSK3 review).
    rid = str(esc.get("resource_id") or "")
    subs = subscriptions_known(rid)

    def shown(value) -> str:
        return masked(str(value or ""), rid, subs)
    action = str(esc.get("action") or "")
    resource_short = webhook_code(name_said(rid))
    # RTT1a: a cloud card, which holds no action, is headed by its rule's title.
    # HLD1: a card held says its verb, held — never « blocked » for a block that never left.
    label = action_label(esc) or webhook_text(shown(card_title(esc) or action))
    type_label = escalation_label(esc)        # DJA1b: the breaker's alert says its count
    parts = [shown(esc.get("ttp", "")), shown(esc.get("severity", "")), type_label]
    meta = webhook_text(" · ".join(filter(None, parts)))
    # ISO10c: the isolation proposed, the signal's forensic source said before the click.
    note = str(esc.get("forensic_note") or "") if esc.get("escalation_type") != EXECUTED_TYPE else ""
    forensic = f"> ⚠ {webhook_text(shown(note)[:500])}\n" if note else ""
    return {
        "text": (
            f":rotating_light: *{label}*  |  `{resource_short}`\n"
            f"`{webhook_code(shown(action))}` · {meta}\n"
            f"> {webhook_text(masked(str(esc.get('reason') or ''), rid, subs)[:500])}\n"
            f"{forensic}"
            f"`{webhook_code(shown(esc.get('run_id')))}`"
        )
    }


def _notify(esc: dict) -> None:
    """POST an escalation notification to GLORFINDEL_WEBHOOK_URL if set.

    Skipped when the Discord bot is configured — the bot handles escalations in
    per-VM threads, which is a better UX than a flat channel message.

    JUG2c (#788): never where no webhook may be waited for — a VM's lock held (a cut's card, written
    by the reassertion under it), or the reassertion's pass (`vm_notices.must_defer`): the
    notification is queued, once by the card's id, and a pass of the watch posts it in its own
    thread, bounded, the name's resolution included (`vm_notices.queue_card`, `relay_pass`).
    Elsewhere (the graph's cycle, the console, the CLI), posted at once.

    JUG2d (#799): posted at once, bounded as every post of the notices — `vm_notices.post_webhook`:
    the POST in a thread of its own, waited for `POST_DEADLINE_S` (10 s), the name's resolution
    included, which `requests.post(…, timeout=5)` did not bound (`getaddrinfo`): a webhook whose name
    never resolves holds the graph's cycle 10 s a card (25 s with a short 429), no longer. Past the deadline the post goes on in its
    thread and may still deliver — never cut by the watch, never posted again: one post (a 429 asking
    ≤ 5 s tried once more, as every post), nothing queued; a failure now said in the log, masked (its
    types, never the webhook's path: `vm_notices._error_said`) — before, nothing was said.
    """
    import os
    if discord_bot_configured():
        return
    if esc.get("escalation_type") == EXECUTED_TYPE:
        return      # JUG1: the action's announcement says it, once (notify_action) — never twice
    url = os.environ.get("GLORFINDEL_WEBHOOK_URL", "")
    if not url:
        return
    try:
        from glorfindel import vm_notices
        if vm_notices.must_defer():
            vm_notices.queue_card(esc)
            return
        # Bounded, the name's resolution included (JUG2d): never `requests.post` from this thread.
        vm_notices.post_webhook(card_payload(esc), f"card:{esc.get('id') or '?'}", url)
    except Exception:
        pass  # notification failure must never block the agent


# ── Observation: was a recommendation right? ─────────────────────────────────────
#
# The decision to let Glorfindel act alone rests on a measured number: over weeks of
# human_only, how often would a disruptive action have been wrong. The operator judges
# each card (right / wrong / unsure); the report counts. See docs/observation.md.

VERDICTS = ("right", "wrong", "unsure")
# Recommended actions that disrupt the workload: a wrong one is the false positive the
# autonomy decision weighs.
DISRUPTIVE_ACTIONS = ("isolate_vm", "block_suspicious_ip")
# Cards that are not a decision on a detection: posture, housekeeping, proposals.
_NOT_DECISIONS = {"posture_gap", "orphan_rule", "quarantine_altered", "proposed_rule", "readiness_hold",
                  "ttl_exceeded", "detection_blocked", "bypassed", "state_unreadable", "rule_left",
                  "unverified", "queue_tampered", "queue_unavailable", "drain_pending", "identity_held",
                  "identity_uncertain",
                  # SEC2b, SEC2c: the client's network and the exposed zone's lifts — housekeeping.
                  "client_network_unreadable", "network_changed", "exposed_block_lifted",
                  "exposed_block_lift_failed",
                  # ISO9: a block held on an address now protected — said, its lift a human's.
                  "protected_block",
                  # BLK2b4: a migration of the grouped pair said — the form only, nothing to judge.
                  "grouped_migrated",
                  # ORPH2: an older isolation said on an NSG that governs nothing — nothing to judge.
                  "dormant_isolation",
                  # PRT2: the model's breaker tripped — said, nothing decided on a detection.
                  "model_budget_tripped",
                  # MEM2b: the memory by keys not opened — housekeeping.
                  "memory_fallback",
                  # LOGF1: the logs of a table gone silent — said, nothing decided.
                  "logs_silent",
                  ESSENTIAL_LOSS_TYPE,
                  # PRT3: an exception proposed (accepted or refused, never judged), one broken — said.
                  gate_exceptions.PROPOSAL_TYPE, gate_exceptions.BROKEN_TYPE,
                  # DJA1: the breaker of the actions tripped — said; its held cards are decisions to judge.
                  "action_breaker_tripped",
                  # ENQ6a: a lesson of the client's layer to accept — nothing decided on a detection.
                  LESSON_TYPE,
                  # CAL1: a lower threshold to accept — nothing decided on a detection.
                  THRESHOLD_TYPE}


def all_escalations() -> list[dict]:
    """Every card, resolved ones included, in file order. Unreadable lines are skipped."""
    if not _STORE.exists():
        return []
    return [e for line in _readable_lines() if (e := _card_of(line)) is not None]


@_locked
def set_verdict(escalation_id: str, verdict: str, note: str = "", cause: str | None = None) -> dict:
    """Record the operator's judgement of a card — independent of its acknowledgement. A verdict
    given here is given by hand: whatever the card said of where its verdict came from
    (``verdict_from``, VP1's confirmation) is gone.

    `escalation_id`: the full id or a unique prefix of at least 6 characters (the War
    Room and `pending` show 8). `cause` (VRD1, glorfindel/verdict_cause.py): why a « wrong » was
    wrong — a false alarm, or an action too strong (only on a card that made a gesture); none, the
    verdict reads as before VRD1. Raises ValueError on an unknown verdict or cause, a cause refused
    on this card, or an ambiguous prefix, KeyError when no card matches. Returns the updated card."""
    if verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {', '.join(VERDICTS)}")
    lines, i, e = _one_card(escalation_id)
    why = verdict_cause.checked(verdict, cause, e.get("action"))
    e["verdict"] = verdict
    e["verdict_at"] = datetime.now(timezone.utc).isoformat()
    e["verdict_note"] = note
    # VRD1: the cause given, or none — a card judged again never keeps the cause of its former verdict.
    if why:
        e[verdict_cause.FIELD] = why
    else:
        e.pop(verdict_cause.FIELD, None)
    # VP1b (#917): a verdict given by hand is the operator's own — a card confirmed from its
    # proposal, then judged again by hand, no longer says the verdict came from the proposal.
    e.pop("verdict_from", None)
    e.pop(SKIPPED_FIELD, None)          # JUG6: a verdict given after a Skip (the CLI) takes its place
    lines[i] = json.dumps(e, default=str)
    _write_lines(lines)
    return e


def _one_card(escalation_id: str) -> tuple[list[str], int, dict]:
    """The store's lines, and the one card `escalation_id` names (its full id, or a unique prefix of
    at least 6 characters) with its line's index. ValueError: a prefix too short or ambiguous;
    KeyError: no card. Read under the caller's lock."""
    ref = (escalation_id or "").strip().lower()
    if len(ref) < 6:
        raise ValueError("give the card id, or at least its first 6 characters")
    lines = _lines_to_rewrite() if _STORE.exists() else []
    hits = []
    for i, line in enumerate(lines):
        e = _card_of(line)
        if e is None:
            continue
        if str(e.get("id", "")).lower().startswith(ref):
            hits.append((i, e))
    exact = [h for h in hits if str(h[1].get("id", "")).lower() == ref]
    hits = exact or hits
    if not hits:
        raise KeyError(f"no card {escalation_id}")
    if len(hits) > 1:
        raise ValueError(f"{escalation_id} matches {len(hits)} cards — give more characters")
    i, e = hits[0]
    return lines, i, e


# ── VP1 (#615): a verdict proposed on an expected exercise card, confirmed in one click ──────────
#
# The drill of the week declares the detection it expects (docs/design/drill-banc.md §8.2): the card
# that is that detection — the right rule, on its target, in time — receives a *proposed* verdict
# (glorfindel/proposed_verdict.py computes it, the watch writes it here). Its own field, never
# `verdict`: a verdict proposed is never counted as given — not by the report, not by the indicators,
# and the card stays in TO JUDGE until the operator confirms it (it becomes their verdict, given by
# `confirm_proposed`) or refuses it (`refuse_proposed`: it is gone, and never proposed again).
# A card whose run is an exercise but no proposal could be made carries why (`proposed_why`).
PROPOSED_FIELD = "proposed_verdict"
PROPOSED_WHY = "proposed_why"
PROPOSED_REFUSED = "proposed_refused"


def proposable(e: dict) -> bool:
    """A card a verdict may be proposed on: a decision on a detection, of an exercise (its run named),
    not judged nor skipped (JUG6), its proposal neither made nor refused. Any other card never carries one."""
    return (is_decision(e) and e.get("source") == "exercise" and bool(e.get("exercise_run"))
            and e.get("verdict") not in VERDICTS and not e.get(PROPOSED_FIELD) and not e.get(PROPOSED_REFUSED)
            and not e.get(SKIPPED_FIELD))


@_locked
def note_proposals(results: dict[str, dict]) -> int:
    """The watch's pass of VP1 written on the cards (``glorfindel.proposed_verdict.refresh``):
    ``results`` maps a card's id to ``{"proposed": <the proposal>}`` or ``{"why": {"code", "said"}}``.
    Each card is held to ``proposable`` again, as the store holds it now — a card judged or refused
    since, or one that is no exercise's, is left as it is. A proposal once made stays, until the
    operator confirms or refuses it. Returns the number of cards changed."""
    if not results or not _STORE.exists():
        return 0
    lines = _lines_to_rewrite()
    changed = 0
    for i, line in enumerate(lines):
        e = _card_of(line)
        if e is None or str(e.get("id") or "") not in results or not proposable(e):
            continue
        r = results[str(e["id"])]
        proposal = r.get("proposed")
        if isinstance(proposal, dict) and proposal.get("verdict") in VERDICTS:
            e[PROPOSED_FIELD] = dict(proposal)
            e.pop(PROPOSED_WHY, None)
        elif isinstance(r.get("why"), dict) and e.get(PROPOSED_WHY) != r["why"]:
            e[PROPOSED_WHY] = dict(r["why"])
        else:
            continue
        lines[i] = json.dumps(e, default=str)
        changed += 1
    if changed:
        _write_lines(lines)
    return changed


@_locked
def confirm_proposed(escalation_id: str, note: str = "") -> dict:
    """The operator confirms the verdict proposed on a card: it becomes their verdict, given as
    ``set_verdict`` gives one (``verdict_from: proposed``). ValueError when the card carries no
    proposal — or one written on a card that is no exercise's —, or was judged already."""
    lines, i, e = _one_card(escalation_id)
    proposal = e.get(PROPOSED_FIELD)
    if e.get("verdict") in VERDICTS:
        raise ValueError(f"the card is judged already ({e['verdict']})")
    if e.get("source") != "exercise" or not isinstance(proposal, dict) or proposal.get("verdict") not in VERDICTS:
        raise ValueError("the card carries no proposed verdict")      # only an exercise card ever does
    e["verdict"] = proposal["verdict"]
    e["verdict_at"] = datetime.now(timezone.utc).isoformat()
    e["verdict_note"] = note
    e["verdict_from"] = "proposed"
    e.pop(SKIPPED_FIELD, None)          # JUG6: judged after all (the bot's Confirm), never said skipped too
    lines[i] = json.dumps(e, default=str)
    _write_lines(lines)
    return e


@_locked
def refuse_proposed(escalation_id: str, note: str = "") -> dict:
    """The operator refuses the verdict proposed on a card: the proposal is gone — kept as refused,
    never proposed again — and the card stays to judge. ValueError when it carries none."""
    lines, i, e = _one_card(escalation_id)
    proposal = e.get(PROPOSED_FIELD)
    if not isinstance(proposal, dict):
        raise ValueError("the card carries no proposed verdict")
    e.pop(PROPOSED_FIELD, None)
    e[PROPOSED_REFUSED] = {"at": datetime.now(timezone.utc).isoformat(),
                           "verdict": str(proposal.get("verdict") or ""), "note": note}
    lines[i] = json.dumps(e, default=str)
    _write_lines(lines)
    return e


# PRT3 (#1308): an exception proposed after three false alarms, answered on its card — accepted or refused by the
# operator (the console, `glorfindel exception`). Only the answer is written here, beside the proposal, and the
# card closed: the watch alone takes it, from the proposal it made itself (glorfindel/gate_exceptions.py), and
# writes the exception in its own state — a card it did not propose is never taken.
ANSWERS = ("accepted", "refused")


@_locked
def answer_exception(escalation_id: str, accept: bool, note: str = "") -> dict:
    """The operator's answer to an exception proposed: accepted or refused, once. ValueError on a card that
    proposes none, or answered already; KeyError when no card matches. Returns the card."""
    lines, i, e = _one_card(escalation_id)
    proposal = e.get("gate_exception")
    if e.get("escalation_type") != gate_exceptions.PROPOSAL_TYPE or not isinstance(proposal, dict):
        raise ValueError("the card proposes no exception")
    if proposal.get("answer") in ANSWERS:
        raise ValueError(f"the exception is {proposal['answer']} already")
    now = datetime.now(timezone.utc).isoformat()
    e["gate_exception"] = {**proposal, "answer": ANSWERS[0] if accept else ANSWERS[1], "answered_at": now,
                           "note": str(note or "")[:300]}
    e["status"], e["resolved_at"] = "resolved", now
    lines[i] = json.dumps(e, default=str)
    _write_lines(lines)
    return e


# JUG6 (#1304; Jonathan 29/11, « Un Skip dans To judge »): a card the operator will not judge — seen, its verdict
# never given. **Never a verdict**: VERDICTS stay three; the report counts it unjudged, and says how many were
# skipped; the memory reads nothing of it (memory_keys.card_verdicts reads a verdict only), and what the model is
# given is the same to the byte. The card leaves TO JUDGE, acknowledged; a verdict given later (the CLI) takes
# its place (set_verdict).
SKIPPED_FIELD = "skipped"


@_locked
def skip(escalation_id: str, note: str = "") -> dict:
    """The operator skips a card: acknowledged, never judged, out of TO JUDGE (``to_judge``). ValueError on a
    card judged already, or on one that carries no decision (nothing to judge); KeyError when none matches."""
    lines, i, e = _one_card(escalation_id)
    if e.get("verdict") in VERDICTS:
        raise ValueError(f"the card is judged already ({e['verdict']})")
    if not is_decision(e):
        raise ValueError("the card carries no decision: nothing to judge, nothing to skip")
    now = datetime.now(timezone.utc).isoformat()
    e[SKIPPED_FIELD] = {"at": now, "note": str(note or "")[:300]}
    if e.get("status") == "pending":
        e["status"], e["resolved_at"] = "resolved", now
    lines[i] = json.dumps(e, default=str)
    _write_lines(lines)
    return e


def rule_of(e: dict) -> str:
    """The detection rule behind a card: recorded since the observation kit, otherwise
    read from the RulePoller's signal id (`rule-<name>-<8 hex>`)."""
    if e.get("rule_name"):
        return e["rule_name"]
    sid = str(e.get("signal_id") or "")
    if sid.startswith("rule-"):
        parts = sid[len("rule-"):].rsplit("-", 1)
        if len(parts) == 2 and len(parts[1]) == 8:
            return parts[0]
    return ""


def is_decision(e: dict) -> bool:
    """A card that carries a decision on a detection — not posture, housekeeping, a
    proposal, or an alert of the reassertion."""
    sid = str(e.get("signal_id") or "")
    return (e.get("escalation_type") not in _NOT_DECISIONS
            and not sid.startswith(("reassert-", "ttl-", "posture-")))


def _ip_of(e: dict) -> str:
    return str((e.get("action_params") or {}).get("ip") or "").strip()


def _when(e: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(e.get("first_seen") or e.get("timestamp")).replace("Z", "+00:00"))
    except ValueError:
        return None


def _zoned(e: dict) -> datetime | None:
    """The card's time when it can be placed — read, and with a time zone; None otherwise (VP1c,
    #920). A time without a zone is never compared to one with a zone, nor taken for UTC: where it
    lies is not known, and never guessed."""
    at = _when(e)
    return at if at is not None and at.tzinfo is not None else None


def _aware(since: datetime | None) -> datetime | None:
    """`since` as the reads of the cards take it: with a time zone, or None. A `since` without one
    is a caller's mistake, said — never compared, never taken for UTC (VP1c)."""
    if since is not None and since.tzinfo is None:
        raise ValueError("since carries no time zone")
    return since


def recurrence(e: dict, escs: list[dict] | None = None, days: int = 7) -> dict | None:
    """The earlier cards on the same IP in the last `days` days — in observation nothing is
    blocked, so a scanner comes back and opens a new card after each ack (three cards for
    one attacker on bree, 16–17/10). Said on the card, never judged for the operator."""
    ip, me = _ip_of(e), _zoned(e)          # VP1c: only times with a zone are ever compared
    if not ip or me is None:
        return None
    window = timedelta(days=days)
    prev = [(w, x) for x in (all_escalations() if escs is None else escs)
            if x.get("id") != e.get("id") and _ip_of(x) == ip
            and (w := _zoned(x)) is not None and w < me and me - w <= window]
    if not prev:
        return None
    last = max(prev, key=lambda p: p[0])[1]
    return {"previous": len(prev), "last_id": last.get("id"), "last_seen": last.get("first_seen"),
            "last_verdict": last.get("verdict")}


def _instant(value) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo is not None else None


def replaced_unjudged(e: dict, by_id: dict[str, dict]) -> bool:
    """HLD1: a card another took the place of (`REPLACED_FIELD`), never judged, whose successor carries its
    verdict: that successor in `by_id` (the store's cards by id), a decision's card, and not judged yet — or
    judged after it took this one's place. Else (the successor gone, a card of housekeeping, or judged before: a
    new wait folded into a card judged already) the card stays to judge — never an event left unjudged."""
    if not e.get(REPLACED_FIELD) or e.get("verdict") in VERDICTS:
        return False
    s = by_id.get(str(e.get(REPLACED_FIELD)))
    if not isinstance(s, dict) or not is_decision(s):
        return False
    if s.get("verdict") not in VERDICTS:
        return True
    judged, replaced = _instant(s.get("verdict_at")), _instant(e.get(REPLACED_AT) or e.get("resolved_at"))
    return judged is not None and replaced is not None and judged >= replaced


def covered(cards: list[dict]) -> set[str]:
    """HLD1: the ids of `cards` that their successor, among `cards`, carries (`replaced_unjudged`) — out of TO
    JUDGE and the report's counts: one event, one card to judge."""
    by_id = {str(c.get("id")): c for c in cards if isinstance(c, dict) and c.get("id")}
    return {i for i, e in by_id.items() if replaced_unjudged(e, by_id)}


def _hypothesis_verdicts(e: dict) -> dict:
    """DOS12: a card's verdicts per hypothesis as `hypothesis_verdict.of` reads them — imported here, that module
    imports this one."""
    from glorfindel import hypothesis_verdict
    return hypothesis_verdict.of(e)


def to_judge(since: datetime | None = None, limit: int = 100) -> list[dict]:
    """The decision cards still waiting for the operator's verdict, newest first — pending
    or acknowledged (a verdict is independent of the ack): what the War Room's "To judge"
    list shows during an observation. An exercise card stays in the list, flagged
    (``exercise``, ``exercise_run``) — H-1: a window is a claim from the injectors' host, and
    whoever can write one could otherwise hide a real attack from the operator. The
    observation report still counts it apart (``observation_report``).

    VP1c (#920): a card whose time cannot be placed — without a time zone, or unreadable — is never
    dated by a guess, nor left out: it stays in the list whatever ``since``, flagged
    ``time_unreadable``, first, where ``limit`` never cuts it — for the operator to judge all the same.

    DOS12 (#2036): each card carries its ``enquete``, ``timestamp`` and ``updated_at`` — what the console's block
    « since the decision » reads (`eregion_console/dossier_view.since`), in TO JUDGE as in its VM's window; with its
    enquiry, its ``hypothesis_verdicts`` (None without an enquiry). DOS13 (#2076): and its ``decided_at``, the time
    of its decision — written at its creation and by a decision made again, never by a note (``updated_at`` moves
    with `refresh`, `note_identity_check`, `note_door_read`); the block reads it first. None on a card of before."""
    since = _aware(since)
    out = []
    escs = all_escalations()
    # JUG6: each card's rule, as the report counts it over all time (observation_report(None)["by_rule"]):
    # what helps the operator judge — said on the card, never judged for them.
    records = rule_counts([x for x in escs if is_decision(x) and x.get("source") != "exercise"])
    left = covered(escs)
    for e in escs:
        if not is_decision(e) or e.get("verdict") in VERDICTS or e.get(SKIPPED_FIELD):
            continue
        if str(e.get("id")) in left:       # HLD1: its successor is the one to judge
            continue
        at = _zoned(e)
        if since is not None and at is not None and at < since:
            continue
        card = {k: e.get(k) for k in (
            "id", "action", "escalation_type", "resource_id", "ttp", "severity", "confidence",
            "reason", "explanation", "action_params", "first_seen", "last_seen", "occurrences",
            "status", "rule_name", "target",
            # SLF1: a detection attributed to no VM — the line says so, never its anchor's name.
            "attribution",
            # WHO1: who made a control-plane operation, for TO JUDGE (JUG8) — None on a card of before.
            # CPW1: what it wrote — None on a card of before.
            "who", "wrote",
            # UND1: a card undecided_detection's entries and the decision it follows — None on a card of before.
            "rows", "rows_omitted", "rows_since", "dedup_of",
            # JUG1: what the console opens a line on — the card's steps, and what an action taken
            # alone did and how it was checked.
            "suggested_steps", "executed", "run_id", "signal_id",
            # DOS13 (#2076): the time of its decision, that no note moves — read first by the block (None: before).
            "decided_at",
            # DOS12 (#2036): the card's time and its last decision's (a card fired again), for the console's block
            # « since the decision » (dossier_view.since) — None on a card of before.
            "timestamp", "updated_at")}
        # DOS12: the cycle's enquiry as the watch wrote it (enquiry/decision.py `carte`, bounded there), served as
        # its VM's window serves it (`pending`), never rewritten; the console writes none of it raw. None: none.
        card["enquete"] = e.get("enquete") if isinstance(e.get("enquete"), dict) else None
        # DOS12: the verdicts given on its hypotheses, read again (hypothesis_verdict.of: a hypothesis it shows, one of
        # the three words) — the line says « your verdict » as its VM's window does. None: no enquiry served.
        card["hypothesis_verdicts"] = _hypothesis_verdicts(e) if card["enquete"] is not None else None
        # HLD1: acknowledged, or closed by its action run on approval — the console's title says which.
        card["resolution"] = e.get("resolution")
        # VRD1: an action can have been too strong only after a gesture — what the console offers.
        card["gesture"] = verdict_cause.gesture(e.get("action"))
        card["exercise"] = e.get("source") == "exercise"
        card["exercise_run"] = (e.get("exercise_run") or "") if card["exercise"] else ""
        card["breaker_envelope"] = _breaker_envelope(e)      # DJA1b: the count that held it (the sentinel: real)
        # VP1: the verdict proposed, apart from a verdict given — on an exercise card only.
        for k in (PROPOSED_FIELD, PROPOSED_WHY, PROPOSED_REFUSED):
            card[k] = e.get(k) if card["exercise"] and isinstance(e.get(k), dict) else None
        # RTT1a (#1174): a cloud card's title, checked again (a line of the store written by hand, forged):
        # None when it cannot be read, or on a card of before — the console takes the neutral one.
        card[rule_title.FIELD] = e.get(rule_title.FIELD) if not rule_title.refusal(e.get(rule_title.FIELD)) else None
        card["recurrence"] = recurrence(e, escs)
        card["rule_record"] = records.get(rule_of(e)) if rule_of(e) else None
        card["time_unreadable"] = at is None
        out.append((at, card))
    # Newest first by the time itself (an offset is no string order); those without one ahead of all.
    out.sort(key=lambda p: (p[0] is None, p[0].timestamp() if p[0] is not None else 0.0), reverse=True)
    return [card for _, card in out[:limit]]


_NO_ACTION_LABELLED = frozenset({"account_compromised", "compromise_unchecked"})


def rule_counts(cards: list[dict]) -> dict[str, dict]:
    """The verdicts by detection rule over ``cards``: the report's ``by_rule`` (``observation_report``) and, over
    all time, each card's record in TO JUDGE (JUG6: « this rule so far ») — counted one way, never two."""
    out: dict[str, dict] = {}
    left = covered(cards)
    for e in cards:
        if str(e.get("id")) in left:       # HLD1: one event, counted on its successor
            continue
        v = e.get("verdict") if e.get("verdict") in VERDICTS else "unjudged"
        out.setdefault(rule_of(e) or "(no rule)", {"right": 0, "wrong": 0, "unsure": 0, "unjudged": 0})[v] += 1
    return out


def observation_report(since: datetime | None = None) -> dict:
    """Counts of the operator's verdicts on decision cards since `since` (all if None).
    A card counts once, however many times it re-fired (its `occurrences`). An exercise
    card (B2: an injector's window covered the VM) is left out — counted in `exercises`.

    VP1c (#920): a card whose time cannot be placed — without a time zone, or unreadable — is never
    dated by a guess: with a `since`, whether it lies in the window is not known, so it is left out
    of the counts and said apart, in `undated`.

    B4a (#991): the same cards by the confidence their verdict judged, by rule × band, above the
    gate's threshold, and by provenance (glorfindel/calibration.py) — read from the cards alone. CAL1
    (#1323): the threshold learned per action (glorfindel/learned_threshold.py), over every card."""
    from eregion_core.inscription import Scope
    from glorfindel import calibration, learned_threshold
    since = _aware(since)

    def bucket() -> dict:
        return {"right": 0, "wrong": 0, "unsure": 0, "unjudged": 0}

    by_action: dict[str, dict] = {}
    disruptive = bucket()
    # VRD1 (#1285): the « wrong » by their cause — a false alarm, an action too strong, or unsaid (a verdict
    # of before, or given without one) —, on every card and on the disruptive ones.
    causes, disruptive_causes = verdict_cause.counts(), verdict_cause.counts()
    cards = 0
    exercises = 0
    undated = 0
    skipped = 0
    block_ips: list[str] = []
    counted: list[dict] = []
    escs = all_escalations()
    left = covered(escs)
    for e in escs:
        if not is_decision(e) or str(e.get("id")) in left:     # HLD1: one event, counted on its successor
            continue
        if since is not None:
            at = _zoned(e)
            if at is None:                  # VP1c: in the window or not, unknown — said, never guessed
                undated += 1
                continue
            if at < since:
                continue
        if e.get("source") == "exercise":
            exercises += 1
            continue
        cards += 1
        counted.append(e)
        v = e.get("verdict") if e.get("verdict") in VERDICTS else "unjudged"
        # A card that recommends no action is named by its type when it has a label (COR1).
        key = e.get("action") or (_ESCALATION_LABELS.get(e.get("escalation_type") or "")
                                  if e.get("escalation_type") in _NO_ACTION_LABELLED else "") or "?"
        by_action.setdefault(key, bucket())[v] += 1
        skipped += v == "unjudged" and bool(e.get(SKIPPED_FIELD))       # JUG6: unjudged, said apart
        verdict_cause.count(causes, e)
        if e.get("action") in DISRUPTIVE_ACTIONS:
            disruptive[v] += 1
            verdict_cause.count(disruptive_causes, e)
        if e.get("action") == "block_suspicious_ip" and _ip_of(e):
            block_ips.append(_ip_of(e))
    judged = disruptive["right"] + disruptive["wrong"]
    return {
        "since": since.isoformat() if since else None,
        "cards": cards,
        "exercises": exercises,
        "undated": undated,
        # A returning scanner opens a card per visit: how many attackers behind the blocks.
        "blocks": {"cards": len(block_ips), "distinct_ips": len(set(block_ips))},
        "judged": sum(b["right"] + b["wrong"] + b["unsure"] for b in by_action.values()),
        # JUG6: the cards skipped — never judged, counted in « unjudged » too.
        "skipped": skipped,
        "by_action": by_action,
        "by_rule": rule_counts(counted),
        # The rate of the disruptive ones judged wrong keeps its definition: both causes count in it (VRD1) —
        # each said apart, over the same judged ones.
        "disruptive": {**disruptive, "false_rate": (disruptive["wrong"] / judged) if judged else None,
                       "causes": disruptive_causes,
                       **{f"{c}_rate": (disruptive_causes[c] / judged) if judged else None
                          for c in verdict_cause.CAUSES}},
        "causes": causes,
        **calibration.tables(counted, threshold=calibration.gate_threshold(), scope=Scope.for_bench()),
        # CAL1 (#1323): the threshold learned per action, over every verdict and the bench — never the window's.
        "thresholds": learned_threshold.state(),
    }

