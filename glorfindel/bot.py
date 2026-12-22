from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import sys
from pathlib import Path

import discord
from discord import app_commands
from rich.markup import escape as _esc_markup

from glorfindel import (bot_beat, bot_hypotheses, bot_identity, bot_lift, bot_state, bot_verdict, masking,
                        verdict_cause)
from glorfindel import escalations as esc_module
from glorfindel.bot_threads import (  # noqa: F401 — said as before: bot._thread_name, bot._thread_key …
    _IDENTITY_THREAD, _is_watch_card, _renamed_if_it_names_a_subscription, _thread_key, _thread_name)
from glorfindel.chat_text import discord_code, discord_fenced, discord_text
from glorfindel.escalations import _ACTION_LABELS, _ESCALATION_LABELS, WATCH_TITLES, card_title, escalation_label
from glorfindel.terminal import GlorfindelConsole, outside as _outside, say_failure as _say_failure

# SEC-F (#845): a print never raises on markup — the last guard; what comes from outside (a card's
# fields, a member's or a channel's name, an exception) is escaped where it is printed.
_console = GlorfindelConsole()
# FS1i (#1770): its stores in its own directory (glorfindel/bot_beat.py, STATE_DIR), ~/.glorfindel read-only.
_POSTED_STORE = bot_beat.STATE_DIR / "bot_posted.json"
_THREADS_STORE = bot_beat.STATE_DIR / "bot_threads.json"
# escalation id → the Discord message that carries its buttons. A restarted bot gives each
# message its view back (add_view): without it, every button posted before a redeploy
# answered « interaction failed » (16/10).
_MESSAGES_STORE = bot_beat.STATE_DIR / "bot_messages.json"
_RESTORE_DAYS = 14
# escalation id → the card state its Discord message last showed (status|verdict|count).
# The bot only posted new cards: a card acknowledged or judged in the War Room kept live
# buttons in Discord, and repeats never showed (16/10).
_SYNCED_STORE = bot_beat.STATE_DIR / "bot_synced.json"
_SYNC_EVERY = 3  # watch-loop turns (5 s each) between two syncs of the posted messages
# The observation's week, posted in the channel every Monday from 08:00 UTC — what
# `glorfindel report --since 7d` says, without opening anything.
_WEEKLY_STORE = bot_beat.STATE_DIR / "bot_weekly.json"
_WEEKLY_HOUR_UTC = 8
# DRN2 (#754): the keys of the notices (glorfindel/vm_notices.py) this bot posted in a VM's thread —
# a restart of the bot never posts one twice.
_NOTICES_POSTED_STORE = bot_beat.STATE_DIR / "bot_notices_posted.json"
# DRL1b (#613): the verdicts of the drill (DRL2c) this bot posted in the drill's thread, by their key
# (glorfindel/drill_watch.py ``key``) — a restart never posts one twice.
_DRILL_POSTED_STORE = bot_beat.STATE_DIR / "bot_drill_posted.json"


def _write_store(path: Path, data) -> None:
    """A bot's file, written whole and owner-only (0600), as every state (SEC13, V-27)."""
    from glorfindel.response.state import _atomic_write_text
    _atomic_write_text(path, json.dumps(data))


def _load_posted() -> set[str]:
    if _POSTED_STORE.exists():
        return set(json.loads(_POSTED_STORE.read_text()))
    return set()


def _save_posted(ids: set[str]) -> None:
    _write_store(_POSTED_STORE, list(ids))


# A notice older than this is not posted (a bot started late, or its store lost): it closed what
# was said long ago.
_NOTICE_MAX_AGE_H = 24


def _younger(at, oldest) -> bool:
    from datetime import datetime, timezone
    try:
        when = datetime.fromisoformat(str(at))
    except (TypeError, ValueError):
        return False
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)) >= oldest


def _load_notices_posted() -> set[str]:
    try:
        return {str(k) for k in json.loads(_NOTICES_POSTED_STORE.read_text())}
    except (OSError, ValueError, TypeError):
        return set()


def _load_drill_posted() -> set[str]:
    try:
        return {str(k) for k in json.loads(_DRILL_POSTED_STORE.read_text())}
    except (OSError, ValueError, TypeError):
        return set()


def _load_threads() -> dict[str, int]:
    if _THREADS_STORE.exists():
        data = json.loads(_THREADS_STORE.read_text())
        return {k: int(v) for k, v in data.items()}
    return {}


def _save_threads(threads: dict[str, int]) -> None:
    _write_store(_THREADS_STORE, threads)


# Escalation types whose card is anchored on a VM the detection may not concern (AL1;
# an identity detection names no VM — C2): never a command, nor a button, aimed at that VM.
# Since AL1c a card of the control plane or of an identity is filed on what it names, never on a
# VM it has nothing to do with — still never a command nor a button: the answer is a human's.
_ANCHORED_TYPES = {"control_plane_change", "identity_change", "unattributed_signal"}

# ── MSK3 (#772): no subscription's id in what the bot posts ───────────────────────────────────
# A message of the bot is posted in a channel, from which an operator may paste it in an issue of
# the public repository: as the CLI (MSK2), every text it shows is masked (glorfindel/masking.py) —
# at the display only. The card's store, the signals and the journals keep the full id, and so do
# the buttons' arguments: they act, they are not shown. What the model sees is never filtered here.

def _card_subscriptions(esc) -> set[str]:
    """The subscriptions a card names anywhere (an ARM id of its resource, its target, the model's
    words…) and the environment's: a bare id of one of them in any text of the card is masked too."""
    if not isinstance(esc, dict):
        return masking.subscriptions_known("")
    return masking.subscriptions_known(json.dumps(esc, default=str))


def _masked(text, esc=None) -> str:
    """`text` as the bot shows it: no subscription's id (an ARM id said by its name and group)."""
    return masking.ids_masked(text, subscriptions=_card_subscriptions(esc))


# The keys of a plan's item that hold a command to copy: masked, it would no longer be one.
_COMMAND_KEYS = ("command", "find", "before", "rollback")
_COMMAND_HELD = "<the command names a subscription: the card in the console>"


def _deep_masked(value, subs, key: str = ""):
    if isinstance(value, str):
        masked = masking.ids_masked(value, subscriptions=subs)
        if key in _COMMAND_KEYS and masked != value:
            return _COMMAND_HELD         # a command is shown whole or not at all, never altered
        return masked
    if isinstance(value, list):
        return [_deep_masked(v, subs, key) for v in value]
    if isinstance(value, dict):
        return {k: (v if k == "kind" else _deep_masked(v, subs, k)) for k, v in value.items()}
    return value


# What a card shows of its own words: the model's (explanation, steps), Azure's names, the code's.
_SHOWN_TEXTS = ("explanation", "reason", "rule_name", "run_id", "ttp", "severity", "action", "forensic_note")
_SHOWN_TREES = ("target", "executed", "identity_plan")


def _shown(esc: dict) -> dict:
    """The card as the bot shows it (MSK3): a copy, every text it displays masked. The logic's keys
    (`id`, `resource_id`, `escalation_type`, `status`) are left as they are; the store is not
    touched."""
    subs = _card_subscriptions(esc)
    out = dict(esc)
    rid = str(esc.get("resource_id") or "")
    for k in _SHOWN_TEXTS:
        if isinstance(out.get(k), str):
            out[k] = masking.shown(out[k], rid, subs)
    if isinstance(out.get("suggested_steps"), list):
        # A step's command names its VM by `<groupe>/<nom>` first (the card's own written by the
        # code with its id or its short name): masked, it would be no command; short, a homonym's.
        steps = [masking.commands_named(str(x), rid) for x in out["suggested_steps"]]
        out["suggested_steps"] = [masking.ids_masked(str(x), subscriptions=subs) for x in steps]
    for k in _SHOWN_TREES:
        if isinstance(out.get(k), dict):
            out[k] = _deep_masked(out[k], subs)
    return out


def _vm_for_a_command(resource_id: str) -> str:
    """What a command to copy names the VM by: « <groupe>/<nom> » (MSK3, review), never its full id,
    never its name alone — the bot's host is not the one the command is pasted on: a short name
    checked here could take, there, a homonym of another group. `glorfindel` resolves this form on
    its own host (the group and the name matching) or refuses. No group in the id:
    « <id: glorfindel list --ids> »."""
    return masking.group_and_name(resource_id)


def _args_said(args: list[str]) -> str:
    """A command the bot runs, as it says it ran: each ARM id by `<groupe>/<nom>`."""
    return " ".join(_vm_for_a_command(a) if "subscriptions/" in str(a).lower() else str(a) for a in args)


def _arg(value) -> str:
    """One argument of a command to copy, quoted for the shell (SEC-F, V-22): the card's fields come
    from its store, which the bot and the console write — never a substitution pasted."""
    return shlex.quote(str(value))


def _plain(value) -> str:
    """A name from the card's store said on one line of a command to copy (ATT1): its control
    characters and backticks dropped (a newline would start a line of its own), then cut."""
    return "".join(ch for ch in str(value) if ch.isprintable() and ch != "`")[:_NAME_MAX]


def _cli_command(esc: dict) -> str:
    """Return CLI command(s) the operator should run for this escalation. Every argument read from
    the card quoted for the shell (`_arg`; the VM by `_vm_for_a_command`, quoted already, MSK3)."""
    action = esc["action"]
    esc_id = _arg(esc["id"])
    loose = esc_module.unattributed(esc)
    if loose is not None:
        # ATT1 (#936): a detection attributed to no VM — whatever the card's type, never a command
        # on the VM it is filed on: « non attribuée », its candidates, and the judgement to the CLI.
        said = _unattributed_said(loose, _plain)
        # SEC-Ed (#954): a snapshot there — the human chooses the VM, never the one it is filed on.
        choose = ("# the detection names no VM: choose the VM to capture, then glorfindel "
                  "snapshot <group>/<name> --yes on that one\n" if action == "snapshot" else "")
        return (f"# {said}\n# judge from the CLI which VM it concerns (glorfindel pending, the "
                f"detection's line), then act on that one\n{choose}glorfindel ack {esc_id}")
    if esc.get("escalation_type") in _ANCHORED_TYPES:
        return f"glorfindel ack {esc_id}"
    # MSK3: the VM by the name a command takes back to it, never its full id — the message is
    # pasted from the channel; an ambiguous name gives « <id: glorfindel list --ids> ».
    rid = _vm_for_a_command(esc["resource_id"])
    if (lift := bot_lift.commands(esc, rid, esc_id)) is not None:   # LEV5: the door read, the lift asked
        return lift
    if esc.get("escalation_type") == esc_module.EXECUTED_TYPE:
        # JUG1: an action Glorfindel took alone — judged, and undone (if judged wrong) by the
        # usual path, never by a button of its card.
        vm = rid
        ip = (esc.get("action_params") or {}).get("ip")
        ip = _arg(ip) if ip else "<ip>"
        undo = (f"glorfindel release {vm} --yes" if action == "isolate_vm"
                else f"glorfindel unblock {ip} {vm} --yes")
        return (f"glorfindel verdict {_arg(str(esc['id'])[:8])} right|wrong|unsure\n"
                f"# judged wrong: undo it by the usual path\n{undo}\n"
                f"glorfindel ack {esc_id}")
    if action == "restore_from_backup":
        # The moment is asked (SEC4c): the plan's, the start of the incident (ISO3, xr2) — never the
        # card's own date; none planned (unknown, RTZ1): left to the operator.
        from glorfindel.restore_plan import command_before
        before = command_before(esc)[0]
        before = _arg(before) if before else "<ISO8601>"
        return (
            "# --before: a moment before the attack began (here the start of the incident, as planned)\n"
            f"glorfindel restore {rid} --yes --before {before}\n"
            f"glorfindel ack {esc_id}"
        )
    if esc["escalation_type"] == "verification_failed":
        return (
            f"glorfindel revert {rid} --yes\n"
            f"glorfindel ack {esc_id}"
        )
    if esc["escalation_type"] == "readiness_hold":
        return (
            f"# Read the caveats, then accept them:\n"
            f"glorfindel activate {rid}"
        )
    # No restore on a low_confidence card: a held snapshot never ran — restoring would
    # overwrite the disk the model wanted preserved (fourth review, Q16).
    return f"glorfindel ack {esc_id}"


# What a card asks for, as a recommendation: a held decision is not a done action. The
# first real card of the pre-observation read « IP suspecte bloquée » for a block that
# human_only had held (16/10) — _ACTION_LABELS are past participles, for what ran.
_RECOMMEND_LABELS = {
    "isolate_vm": "isolate the VM",
    "release_isolation": "release the isolation",
    "snapshot": "take a forensic snapshot",
    "block_suspicious_ip": "block the suspicious IP",
    "restore_from_backup": "restore from the backup",
    "delete_resource": "delete the resource",
    "wipe_storage": "wipe the storage",
    "modify_network_rule": "modify a network rule",
    "escalate_permissions": "elevate permissions",
}
_RAN = {"verification_failed"}                   # the action ran; its check failed
_ATTEMPTED = {"write_blocked", "action_failed"}  # tried, did not go through


def _embed_title(esc: dict) -> str:
    """Never a past participle for what did not run. An action or a type Glorfindel has no
    label for (the model may name any action) is shown as written, never as Markdown."""
    esc = _shown(esc)                                   # MSK3: no subscription's id shown
    action, etype = esc.get("action", ""), esc.get("escalation_type", "")
    type_label = discord_text(card_title(esc)) or (escalation_label(esc) if etype in _ESCALATION_LABELS else discord_text(etype))  # RTT1a, DJA1b
    if etype in _RAN:
        return f"🚨 {_ACTION_LABELS.get(action) or discord_text(action)} — {type_label}"
    if etype == esc_module.EXECUTED_TYPE:
        # JUG1: it ran alone and its check held — said done, to judge.
        return f"✅ {_ACTION_LABELS.get(action) or discord_text(action)} — ran alone, to judge"
    rec = _RECOMMEND_LABELS.get(action)
    if etype in _ATTEMPTED:
        return f"🚨 {rec.capitalize() if rec else discord_text((action or '?').capitalize())} — {type_label}"
    if _is_watch_card(esc) and etype in WATCH_TITLES:   # WTH1: the console's title, to the byte
        return f"🚨 {WATCH_TITLES[etype]}"
    if not rec or not esc_module.is_decision(esc):
        return f"🚨 {_ACTION_LABELS.get(action) or type_label[:1].upper() + type_label[1:]}"
    return f"🚨 Recommended: {rec} (not executed)"


_TARGET_KINDS = {"vm": "VM", "nsg": "NSG", "resource_group": "resource group"}
_NAME_MAX = 120          # a name from outside, cut before it is escaped: never a cut escape
_VMS_SHOWN = 8           # the VMs an NSG covers, named; beyond, counted


def _unattributed_said(loose: dict, name) -> str:
    """SLF1 (#929): « non attribuée », then the VMs watched that it could be (up to _VMS_SHOWN, the
    rest counted), or the appliance it came through — every name cut, then escaped."""
    if loose.get("appliance"):
        return (f"unattributed — the call comes from the address of {name(loose['appliance'])}, which "
                "forwards the packets: the source VM is behind it")
    cands = [str(c) for c in loose.get("candidates") or []]
    if not cands:
        return "unattributed — the detection names no VM"
    shown = cands[:_VMS_SHOWN]
    more = f" and {len(cands) - len(shown)} other(s)" if len(cands) > len(shown) else ""
    return f"unattributed — candidates: {', '.join(name(c) for c in shown)}{more}"


def _target_fields(esc: dict) -> list[tuple[str, str, bool]]:
    """What the card is about (AL1c, #597): the resource a card of the control plane is filed on
    — the NSG and the VMs it covers, the VM of a disk, a role's scope, the group, the control
    plane —, or the identity of an identity card, then what the row could not say. A card of
    either type filed before AL1c, on a VM it may have nothing to do with, says so, as the console
    does.
    Every name from outside cut, then escaped (SEC6)."""
    def name(v) -> str:
        return discord_code(str(v or "?")[:_NAME_MAX])

    t = esc.get("target")
    rid = str(esc.get("resource_id") or "")
    if not isinstance(t, dict) or not t.get("kind"):
        loose = esc_module.unattributed(esc)
        if loose is not None:
            # SLF1 (#929): a detection attributed to no VM — never the name of the VM it is filed on.
            return [("Resource", _unattributed_said(loose, name), False)]
        short = name(masking.name_said(rid))            # never a subscription's own id (MSK3)
        if esc.get("escalation_type") in ("control_plane_change", "identity_change"):
            # Filed before AL1c: on the first VM online — or on the VM itself (a role on the VM,
            # `attribution: asset`; a signal of `respond`): the card cannot tell which (review).
            return [("Resource", f"{short} — filed there, the detection may not concern it", False)]
        return [("Resource", short, True)]
    kind = t["kind"]
    via = f" — {discord_text(str(t['via'])[:_NAME_MAX])}" if t.get("via") else ""
    if kind == "identity":
        oid = f" ({discord_code(t['object_id'])})" if t.get("object_id") else ""
        what = f"{discord_text(t.get('identity_type') or 'identity')} {name(t.get('name'))}{oid}"
        out = [("Identity concerned", what, False)]
    elif kind in _TARGET_KINDS:
        vms = [str(v) for v in (t.get("vm_names") or [])]
        head = f"{_TARGET_KINDS[kind]} {name(t.get('name'))}{via}"
        value = head
        # A field Discord refuses past 1024 characters (the whole embed would not be sent): the
        # VMs named up to _VMS_SHOWN while the field holds them, whole — never a cut escape —,
        # the rest counted.
        for n in range(min(len(vms), _VMS_SHOWN), -1, -1):
            if n:
                more = f" and {len(vms) - n} other(s)" if len(vms) > n else ""
                value = f"{head}; covers {', '.join(name(v) for v in vms[:n])}{more}"
            else:
                value = f"{head}; covers {len(vms)} VM(s)" if vms else head
            if len(value) <= 1024:
                break
        out = [("Resource concerned", value, False)]
    else:
        out = [("Resource concerned", f"the control plane{via}", False)]
    if t.get("limit"):
        out.append(("Limit", discord_text(str(t["limit"])[:900]), False))
    return out


def _embed_body(esc: dict) -> tuple[str, list[tuple[str, str, bool]]]:
    """The description and fields: the evidence to judge on (the model's explanation, the
    IP a block targets, the rule, the confidence), then why it did not run.

    Every text from outside — the model's, Azure's names (an Entra application's display
    name), a rule's — is escaped (SEC6, N-09: glorfindel/chat_text.py), then cut; masked first,
    no subscription's id in it (MSK3, `_shown`)."""
    esc = _shown(esc)
    explanation = (esc.get("explanation") or "").strip()
    reason = (esc.get("reason") or "").strip()
    # WTH1: a card of the watch — no action, no resource — without « Action — » and « Resource ? », which say nothing.
    watch = _is_watch_card(esc) and not esc.get("action")
    fields: list[tuple[str, str, bool]] = [] if watch else [
        ("Action", discord_code(esc.get("action") or "—"), True),
        *_target_fields(esc),
    ]
    params = esc.get("action_params") or {}
    if params.get("ip"):
        target = str(params["ip"]) + (f":{params['port']}" if params.get("port") else "")
        fields.append(("Target", discord_code(target), True))
    if esc.get("rule_name"):
        fields.append(("Rule", discord_code(esc["rule_name"]), True))
    if esc.get("confidence"):
        fields.append(("Confidence", f"{round(float(esc['confidence']) * 100)}%", True))
    rec = esc.get("recurrence")
    if rec:
        verdict = f", judged {rec['last_verdict']}" if rec.get("last_verdict") else ""
        fields.append(("Seen before", f"↻ same IP {rec['previous']}× in 7 days — last on "
                       f"{str(rec.get('last_seen') or '')[:16].replace('T', ' ')} UTC{verdict}", False))
    # DJA1b: the breaker's alert says its count (and its perimeter, here too); WTH1: a card titled as the console titles
    # it (WATCH_TITLES) says its type in its title already.
    type_label = "" if watch and esc.get("escalation_type") in WATCH_TITLES else escalation_label(esc)
    context = " · ".join(filter(None, [str(esc.get("ttp") or ""), str(esc.get("severity") or ""), type_label]))
    if context:
        fields.append(("Context", discord_text(context), False))
    # The reason of a decision built by the code (AL1, C2) begins with the explanation the
    # description already shows: said once (AL1c) — what is left says why nothing runs.
    why = reason.replace(explanation, "", 1).strip() if explanation and explanation in reason else reason
    executed = esc.get("executed") if esc.get("escalation_type") == esc_module.EXECUTED_TYPE else None
    if isinstance(executed, dict):
        fields += _executed_fields(executed, why)
    elif explanation and why and reason != explanation:
        fields.append(("Why nothing runs", discord_text(why)[:1024], False))
    if esc.get("forensic_note") and not isinstance(executed, dict):   # ISO10c: before the click, never after it
        fields.append(("Forensic source", "⚠ " + discord_text(str(esc["forensic_note"]))[:1000], False))
    hint = esc.get("audit_hint")
    for name, said in (("Audit hint", hint), ("Model", esc.get("refusal"))):     # SEC-A3e: never a proof; RFS1: refused
        fields += [(name, discord_text(str(said["said"]))[:_FIELD_MAX], False)] if isinstance(said, dict) and said.get("said") else []
    fields += _proposed_fields(esc)
    fields += bot_identity.confirm_fields(esc)          # IR1cm: the 8 characters, from the watch's proposal
    plan = esc.get("identity_plan")
    if isinstance(plan, dict) and plan.get("items"):
        fields += _plan_fields(plan)
    elif esc.get("suggested_steps"):
        steps = "\n".join(f"• {discord_text(s)}" for s in esc["suggested_steps"][:3])
        loose_steps = esc_module.unattributed(esc)
        if loose_steps is not None:
            # ATT1 (#936): the model's steps may name the VM the card is filed on — said first, by the code.
            said = _unattributed_said(loose_steps, lambda v: discord_code(str(v or "?")[:_NAME_MAX]))
            steps = f"⚓ {said}; judge from the CLI, these steps concern the anchor VM\n{steps}"
        fields.append(("Next steps", steps[:1024], False))
    return discord_text(explanation or reason)[:2048], fields


def _proposed_fields(esc: dict) -> list[tuple[str, str, bool]]:
    """VP1 (#615): the verdict proposed on an exercise card — the detection the drill
    expected — or why none; never on another card. Every value escaped (SEC6, chat_text)."""
    if esc.get("source") != "exercise" or esc.get("verdict"):
        return []
    p = esc.get(esc_module.PROPOSED_FIELD)
    if isinstance(p, dict):
        said = (f"{discord_code(p.get('verdict'))} — the detection the drill "
                f"{discord_code(p.get('drill'))} expected: rule {discord_code(p.get('rule'))}, on its target, "
                f"{int(p.get('after_s') or 0)} s after T0 (≤ {int(p.get('within_s') or 0)} s). Only the "
                "detection is compared: confirm only if the action was proportionate.")
        return [("Proposed verdict", said[:_FIELD_MAX], False)]
    if isinstance(esc.get(esc_module.PROPOSED_REFUSED), dict):
        return [("Proposed verdict", "refused — to judge", False)]
    why = esc.get(esc_module.PROPOSED_WHY)
    if isinstance(why, dict) and why.get("said"):
        return [("No proposed verdict", discord_text(str(why["said"]))[:_FIELD_MAX], False)]
    return []


def _executed_fields(executed: dict, said: str) -> list[tuple[str, str, bool]]:
    """JUG1 (#760): what the card of an action taken alone says — what ran and how it was checked,
    the mode, the evidence of the row. Every value from outside escaped, then cut (SEC6)."""
    v = executed.get("verification") if isinstance(executed.get("verification"), dict) else {}
    check = " · ".join(filter(None, [
        "verified" if v.get("verified") is True else "", str(v.get("method") or ""),
        f"{v['nics_covered']} NIC(s)" if v.get("nics_covered") else "",
        str(v.get("nsg") or ""), f"host TCP cut: {v['drain']}" if v.get("drain") else "",
        str(v.get("verified_at") or "")[:19].replace("T", " ") + " UTC" if v.get("verified_at") else ""]))
    out = [("Executed", discord_text(said)[:_FIELD_MAX], False),
           ("Mode", discord_code(str(executed.get("mode") or "?")), True)]
    if check:
        out.append(("Check", discord_text(check)[:_FIELD_MAX], False))
    evidence = [str(x) for x in (executed.get("evidence") or []) if isinstance(x, (str, int, float))]
    if evidence:
        lines, value = [], ""
        for x in evidence:
            line = f"• {discord_text(x)}"
            if len(value) + len(line) + 1 > _FIELD_MAX:
                break
            lines.append(line)
            value = "\n".join(lines)
        if value:
            out.append(("Evidence", value, False))
    return out


_FIELD_MAX = 1024          # a field's value (Discord)
_STEP_FIELDS = 2           # the plan's fields at most: the embed stays under its 6000 characters
_TAIL_ROOM = 120           # kept in the last one, to say what did not fit
_SAID_MAX = 600            # who is protected, the hour not read (IR1f): its own field, short


def _plan_block(i: dict) -> list[str]:
    """One item: what, its command as code, then what is not read (by why), what to keep before,
    the command that finds what is missing."""
    head = f"• {discord_text(i.get('n', '?'))}. {discord_text(i.get('what') or '')}"
    lines = [head + (f": {discord_code(i['command'])}" if i.get("command") else "")]
    unread: dict[str, list[str]] = {}
    for p in i.get("params") or []:
        if isinstance(p, dict) and not p.get("read"):
            unread.setdefault(str(p.get("why") or "not read"), []).append(str(p.get("name") or "?"))
    if unread:
        lines.append("  ↳ not read: " + discord_text("; ".join(f"{', '.join(n)} ({w})" for w, n in unread.items())))
    if i.get("protected"):          # IR1f: why a human's, never_target's reason said here too
        lines.append("  ↳ by hand: " + discord_text(i["protected"]))
    if i.get("weight_said"):        # IR1ca: how a human will approve it (heavy: the operator's key)
        lines.append("  ↳ " + discord_text(i["weight_said"]))
    if i.get("before"):
        lines.append(f"  ↳ before: {discord_code(i['before'])}")
    if i.get("find"):
        lines.append(f"  ↳ to find it: {discord_code(i['find'])}")
    return lines


def _said_title(plan: dict) -> str:
    """IR1f: « Identité de la défense » for Glorfindel's alone; another identity never_target
    protects (an operator's account, Orodruin), « Identité protégée »; an hour not read alone,
    « À savoir »."""
    if plan.get("defense") == "glorfindel":
        return "The defense's identity"
    if plan.get("window") and not (plan.get("defense") or plan.get("protected")):
        return "The test tenant"         # IR1ca: window B said alone
    return "Protected identity" if plan.get("defense") or plan.get("protected") else "Good to know"


def _plan_fields(plan: dict) -> list[tuple[str, str, bool]]:
    """The plan of an identity card (IR1a) in « Prochaines étapes », its commands as code (C2b, #607).

    Its steps as prose — every backtick escaped (SEC6) — left each command to Discord's
    Markdown: its URL became a link, and the backslash of an escape a `/` in it
    (`…/roleAssignments//<id>`, 06/11): a command no one could paste. Here a command is in
    Glorfindel's own backticks (`discord_code`: one line, no backtick of its own, nothing
    rendered), its text written by the code (ids only, or a template that says what to replace);
    the rest — what, a parameter not read, a name from outside — escaped as before. An item stays
    whole, in two fields of 1024 characters at most: what does not fit is said, the console holds
    it all (with the side effects, the ways back and « Verify »)."""
    blocks = [[f"• {discord_text(plan['confirm'])}"]] if plan.get("confirm") else []
    blocks += [_plan_block(i) for i in plan.get("items") or [] if isinstance(i, dict)]
    fields: list[list[str]] = [[]]

    def fits(lines: list[str]) -> bool:
        room = _FIELD_MAX - (_TAIL_ROOM if len(fields) == _STEP_FIELDS else 0)
        return len("\n".join(fields[-1] + lines)) <= room

    for k, block in enumerate(blocks):
        if not fits(block) and fields[-1] and len(fields) < _STEP_FIELDS:
            fields.append([])
        if not fits(block):
            fields[-1].append(f"• … {len(blocks) - k} more, with side effects and ways back: "
                              "the card in the console")
            break
        fields[-1].extend(block)
    names = ["Next steps", "Next steps (continued)"]
    # IR1f: who is protected and why (an identity of the defense, an author never_target lists),
    # and an hour of the event not read — in their own field, ahead of the steps, never cut by them.
    # IR1ca: a plan of the test tenant says first where its commands are typed (window B), never cut.
    said = ([str(plan["window"])] if plan.get("window") else []) + [str(x) for x in plan.get("protected") or [] if x] \
        + ([str(plan["event_at_why"])] if plan.get("event_at_why") else [])
    value = "\n".join(f"• {discord_text(x)}" for x in said)
    value = value if len(value) <= _SAID_MAX else value[:_SAID_MAX - 30].rstrip() + " … (the card in the console)"
    head = [(_said_title(plan), value, False)] if said else []
    return head + [(names[n], "\n".join(f)[:_FIELD_MAX], False) for n, f in enumerate(fields) if f]


def _load_messages() -> dict[str, int]:
    if _MESSAGES_STORE.exists():
        try:
            return {k: int(v) for k, v in json.loads(_MESSAGES_STORE.read_text()).items()}
        except (ValueError, AttributeError):
            return {}
    return {}


def _save_messages(messages: dict[str, int]) -> None:
    _write_store(_MESSAGES_STORE, messages)


def _posted_at(esc: dict):
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(esc.get("first_seen") or esc.get("timestamp")).replace("Z", "+00:00"))
    except ValueError:
        return None


def _posted_within(escs: list[dict], messages: dict[str, int], now=None) -> list[tuple[dict, int]]:
    """(escalation, message id) of every card posted in the last _RESTORE_DAYS days — what the
    sync keeps in line with its card, settled ones included (their buttons greyed)."""
    from datetime import datetime, timedelta, timezone
    now = now or datetime.now(timezone.utc)
    out = []
    for e in escs:
        mid = messages.get(e.get("id", ""))
        when = _posted_at(e) if mid else None
        # VP1c (#920): a card's time without a zone — its age not known, never guessed — stays in line.
        if when is not None and (when.tzinfo is None or now - when <= timedelta(days=_RESTORE_DAYS)):
            out.append((e, mid))
    return out


def _known_vms() -> set[str] | None:
    """The VMs the discovery knows (lowercase resource ids), or None when it knows none — an
    empty or unreadable registry says nothing of a VM, never that it is gone."""
    try:
        from glorfindel.discovery import AssetRegistry
        known = {a.resource_id.lower() for a in AssetRegistry().all() if a.resource_id}
    except Exception:
        return None
    return known or None


# What a button does: `act` (the card's action, its ack, its command — while it is pending) or
# `judge` (its verdict — a decision not judged yet, acknowledged or not).
_JUDGE_PREFIX = "glorfindel_verdict_"


def _button_kind(custom_id: str) -> str:
    if str(custom_id or "").startswith(bot_hypotheses.PREFIX):     # ENQ6a: the verdict per hypothesis
        return bot_hypotheses.KIND
    return "judge" if str(custom_id or "").startswith(_JUDGE_PREFIX) else "act"


def _stale_reason(esc: dict | None, kind: str, now=None, known_vms: set[str] | None = None) -> str:
    """Why a button of this card no longer does anything ("" while it still waits) — V-08: a
    card settled, expired, or whose VM the discovery no longer knows has no live button."""
    from datetime import datetime, timedelta, timezone
    if not isinstance(esc, dict):
        return "card not found"
    now = now or datetime.now(timezone.utc)
    when = _posted_at(esc)
    if when is not None and when.tzinfo is None:
        # VP1c (#920): its age is not known, never guessed — judged all the same, never acted on here.
        if kind != "judge":
            return "time unreadable (no time zone)"
    elif when is None or now - when > timedelta(days=_RESTORE_DAYS):
        return f"expired (over {_RESTORE_DAYS} days)"
    rid = str(esc.get("resource_id") or "").lower()
    if (known_vms is not None and esc.get("escalation_type") not in _ANCHORED_TYPES
            and "/virtualmachines/" in rid and rid.rstrip("/") not in known_vms):
        return "its VM is no longer in the discovery"
    if kind == bot_hypotheses.KIND:                     # ENQ6a: open, judged or not, while its hypotheses are
        return bot_hypotheses.stale(esc)
    if kind == "judge":
        if not esc_module.is_decision(esc):
            return "nothing to judge"
        if esc.get("verdict"):
            return f"judged already ({esc['verdict']})"
        if esc.get(esc_module.SKIPPED_FIELD):           # JUG6: left unjudged, out of TO JUDGE
            return "skipped, never judged"
        return ""
    if esc.get("status") != "pending":
        return "acknowledged"
    return ""


def _waits(esc: dict, now=None, known_vms: set[str] | None = None) -> bool:
    """The card still waits for something: its action or ack, its verdict, or one on a hypothesis (ENQ6a)."""
    return any(not _stale_reason(esc, k, now, known_vms) for k in ("act", "judge", bot_hypotheses.KIND))


def _views_to_restore(escs: list[dict], messages: dict[str, int], now=None,
                      known_vms: set[str] | None = None) -> list[tuple[dict, int]]:
    """(escalation, message id) whose buttons must answer again after a restart: the cards
    posted in the last _RESTORE_DAYS days that still wait — pending, or a decision still to
    judge (V-08). A card acknowledged and judged, expired, or whose VM is gone is not
    re-armed: its buttons stay greyed, and a click on one answers « carte réglée »."""
    return [(e, mid) for e, mid in _posted_within(escs, messages, now) if _waits(e, now, known_vms)]


def _current(esc_id: str) -> dict | None:
    """The card as the store holds it now — never as it was when its view was built."""
    return next((e for e in esc_module.all_escalations() if e.get("id") == esc_id), None)


async def _still_waits(interaction: discord.Interaction, esc_id: str, kind: str) -> bool:
    """At the click, the card read again (V-08): a button of a card settled since its view was
    built — acknowledged or judged elsewhere, expired, its VM gone — runs nothing, and says so."""
    why = _stale_reason(_current(esc_id), kind, known_vms=_known_vms())
    if not why:
        return True
    custom_id = (getattr(interaction, "data", None) or {}).get("custom_id", "?")
    _console.print(f"[dim]Stale button on {_outside(esc_id[:8])} {_outside(f'[{custom_id}]')} — "
                   f"{_outside(why)}[/dim]")
    await interaction.response.send_message(
        f"✓ Card settled — {why}: this button no longer runs anything.", ephemeral=True)
    return False


def _load_synced() -> dict[str, str]:
    if _SYNCED_STORE.exists():
        try:
            return {k: str(v) for k, v in json.loads(_SYNCED_STORE.read_text()).items()}
        except (ValueError, AttributeError):
            return {}
    return {}


def _save_synced(synced: dict[str, str]) -> None:
    _write_store(_SYNCED_STORE, synced)


def _card_signature(esc: dict) -> str:
    """What the card's message shows of it: a message whose signature did not change is never edited.
    VP1's state is added only when there is one (VP1b, #917): an empty suffix changed every signature
    kept before it, and the first pass edited at once every message of the last 14 days."""
    sig = f"{esc.get('status', '')}|{esc.get('verdict') or ''}|{int(esc.get('occurrences') or 1)}"
    state = _proposed_state(esc)
    sig = f"{sig}|{state}" if state else sig
    sig = f"{sig}|{hyp}" if (hyp := bot_hypotheses.signature(esc)) else sig      # ENQ6a: as VP1b, only when given
    return f"{sig}|skipped" if esc.get(esc_module.SKIPPED_FIELD) else sig     # JUG6: as VP1b, only when skipped


def _proposed_state(esc: dict) -> str:
    """VP1: what the card says of its verdict proposed — made, refused, or why none — so that its
    message is edited when the watch's pass proposes one (it comes after the card, with the run's report)."""
    if esc.get("source") != "exercise":
        return ""
    if isinstance(esc.get(esc_module.PROPOSED_FIELD), dict):
        return "proposed:" + str(esc[esc_module.PROPOSED_FIELD].get("verdict") or "")
    if isinstance(esc.get(esc_module.PROPOSED_REFUSED), dict):
        return "refused"
    why = esc.get(esc_module.PROPOSED_WHY)
    return "why:" + str(why.get("code") or "") if isinstance(why, dict) else ""


def _card_state_line(esc: dict) -> str:
    """What became of the card, wherever it was handled (Discord, War Room, CLI)."""
    parts = []
    if esc.get("verdict"):
        parts.append(f"judged {verdict_cause.said(esc)}")
    elif esc.get(esc_module.SKIPPED_FIELD):         # JUG6: left unjudged — never a verdict
        parts.append("skipped, never judged")
    parts.append("acknowledged" if esc.get("status") == "resolved" else "pending")
    n = int(esc.get("occurrences") or 1)
    if n > 1:
        parts.append(f"{n}× (last: {str(esc.get('last_seen') or '')[11:16]} UTC)")
    return " · ".join(parts)


def _weekly_due(now, last_sent: str | None) -> bool:
    """Monday from 08:00 UTC, once per week."""
    if now.weekday() != 0 or now.hour < _WEEKLY_HOUR_UTC:
        return False
    return last_sent != now.date().isoformat()


def _weekly_summary(report: dict, to_judge: int, now) -> str:
    from datetime import timedelta
    start = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    d = report.get("disruptive") or {}
    rate = "—" if d.get("false_rate") is None else f"{round(d['false_rate'] * 100)}%"
    lines = [
        f"📊 **Observation — week of {start} to {now.strftime('%Y-%m-%d')}**",
        f"{report.get('cards', 0)} decision card(s) · {report.get('judged', 0)} judged · "
        f"isolate/block judged wrong: **{rate}**{bot_verdict.causes_said(d)}"
        + (f" · {report['exercises']} exercise(s) set aside" if report.get("exercises") else "")
        + (f" · {report['skipped']} skipped (no verdict)" if report.get("skipped") else ""),   # JUG6
    ]
    blocks = report.get("blocks") or {}
    if blocks.get("cards"):
        lines.append(f"🔁 blocks recommended: {blocks['cards']} card(s) for {blocks['distinct_ips']} distinct IP(s)")
    rules = sorted((report.get("by_rule") or {}).items(), key=lambda kv: -sum(kv[1].values()))
    for name, b in rules[:5]:
        lines.append(f"• {discord_code(name)}: {b.get('right', 0)} right · {b.get('wrong', 0)} wrong · "
                     f"{b.get('unsure', 0)} unsure · {b.get('unjudged', 0)} unjudged")
    lines.append(f"⚖️ **{to_judge} card(s) to judge**" if to_judge else "✓ Nothing to judge.")
    return "\n".join(lines)


# M-3 (#183): who may press a card's buttons. They set verdicts, acknowledge cards and run
# restores; Discord shows them to whoever reads the channel. Closed by default: with no list,
# every click is refused, said to the clicker and logged — an open default would let a
# forgotten variable hand the buttons to the whole server, and the War Room (behind its
# token) still judges every card meanwhile.
_ALLOWED_USERS_ENV = "DISCORD_ALLOWED_USERS"
_ALLOWED_ROLES_ENV = "DISCORD_ALLOWED_ROLES"


def _parse_ids(raw: str) -> tuple[frozenset[int], list[str]]:
    """Discord ids, comma- or space-separated. What is not an id (a name, a mention) is
    returned apart, never matched."""
    ids, bad = set(), []
    for part in (raw or "").replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if part.isdigit():
            ids.add(int(part))
        else:
            bad.append(part)
    return frozenset(ids), bad


class ButtonPolicy:
    """The users (by id) and the roles (by id) allowed to press the buttons."""

    def __init__(self, users: frozenset[int] = frozenset(), roles: frozenset[int] = frozenset()):
        self.users = frozenset(users)
        self.roles = frozenset(roles)

    @classmethod
    def from_env(cls, environ) -> tuple["ButtonPolicy", list[str]]:
        users, bad_users = _parse_ids(environ.get(_ALLOWED_USERS_ENV, ""))
        roles, bad_roles = _parse_ids(environ.get(_ALLOWED_ROLES_ENV, ""))
        return cls(users, roles), bad_users + bad_roles

    @property
    def configured(self) -> bool:
        return bool(self.users or self.roles)

    def allows(self, user) -> bool:
        if user is None:
            return False
        if getattr(user, "id", None) in self.users:
            return True
        # A guild member carries its roles; a user outside a guild (a DM) has none.
        held = {getattr(r, "id", None) for r in (getattr(user, "roles", None) or ())}
        return bool(held & self.roles)


def _refusal_logged(what: str, user, where: str, why: str) -> None:
    """The log of a refused click or command (M-3). SEC-F: the member's name is theirs to choose,
    the button's id comes with the click — each said as it is."""
    _console.print(
        f"[yellow]{what} refused: user {_outside(getattr(user, 'id', '?'))} "
        f"({_outside(getattr(user, 'display_name', '?'))}) on {_outside(where)} — {why}[/yellow]"
    )


async def _refuse(interaction: discord.Interaction, esc_id: str, policy, command: str = "") -> None:
    """Refused, said to the clicker and logged. `command`: a slash command's name, refused
    under the same policy as the buttons (SEC13, R-16)."""
    user = interaction.user
    why = ("no user nor role allowed (closed by default)"
           if not isinstance(policy, ButtonPolicy) or not policy.configured
           else "not among the allowed users and roles")
    if command:
        where, what = f"/{command}", "Command"
    else:
        custom_id = (getattr(interaction, "data", None) or {}).get("custom_id", "?")
        where, what = f"{esc_id[:8]} [{custom_id}]", "Button"
    # SEC-F: the log never stands between the refusal and its answer.
    try:
        _refusal_logged(what, user, where, why)
    except Exception as exc:
        _say_failure(_console, f"{what} refused (log)", exc)
    await interaction.response.send_message(
        f"✗ {'Command' if command else 'Button'} refused: {why}. An operator "
        f"adds your Discord id to `{_ALLOWED_USERS_ENV}` (or one of your roles to `{_ALLOWED_ROLES_ENV}`).",
        ephemeral=True,
    )


async def _pending_reply(interaction: discord.Interaction) -> None:
    """/pending: the cards that wait — VM names, actions — to an allowed user only, under the
    buttons' policy (SEC13, R-16): refused and logged otherwise, everyone with no list."""
    policy = getattr(interaction.client, "button_policy", None)
    if not (isinstance(policy, ButtonPolicy) and policy.allows(interaction.user)):
        await _refuse(interaction, "", policy, command="pending")
        return
    escs = esc_module.pending()
    if not escs:
        await interaction.response.send_message("✓ No escalation pending.", ephemeral=True)
        return
    lines = []
    for e in escs[:5]:
        # RTT1a; HLD1: a card held says its verb, held — never « blocked » for a block that never left.
        label = esc_module.action_label(e) or discord_text(_masked(card_title(e) or e["action"], e))
        short = masking.name_said(e["resource_id"])     # MSK3
        # SLF1: a detection attributed to no VM is on none — never its anchor's name.
        on = "unattributed" if esc_module.unattributed(e) is not None else f"on {discord_code(short)}"
        lines.append(f"• {discord_code(e['id'][:8])} — **{label}** {on}")
    if len(escs) > 5:
        lines.append(f"_... and {len(escs) - 5} other(s)_")
    await interaction.response.send_message("\n".join(lines), ephemeral=True)


def _glorfindel_bin() -> str:
    """Find the glorfindel CLI binary next to the current Python."""
    candidate = Path(sys.executable).parent / "glorfindel"
    if candidate.exists():
        return str(candidate)
    return "glorfindel"  # fall back to PATH


class _ExecuteButton(discord.ui.Button):
    """The Revert of a card ``verification_failed``: a request of the queue, signed by the bot's key, its
    receipt said in the VM's thread (FS1c). FS1e (#1599): never a command the bot runs itself — the watch
    judges the request and runs it; the queue off, no such button (``_make_action_button``)."""

    def __init__(
        self,
        esc: dict,
        label: str,
        style: discord.ButtonStyle,
        cli_args: list[str],
    ) -> None:
        super().__init__(
            label=label,
            style=style,
            custom_id=f"glorfindel_exec_{esc['id'][:8]}",
            row=1,
        )
        self.esc = esc
        self.cli_args = cli_args

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()

        # Disable all buttons immediately so nobody double-clicks
        for item in self.view.children:  # type: ignore[union-attr]
            item.disabled = True  # type: ignore[attr-defined]
        await interaction.message.edit(  # type: ignore[union-attr]
            view=self.view  # type: ignore[union-attr]
        )

        # MSK3: said by the VM's name — the request it deposits keeps the full id.
        cmd_display = "glorfindel " + _args_said(self.cli_args)
        await interaction.channel.send(  # type: ignore[union-attr]
            f"⚡ **{discord_text(interaction.user.display_name)}** → {discord_code(cmd_display)}"
        )

        channel = interaction.channel
        user = interaction.user
        # FS1c: the Revert deposited, then its receipt followed without holding a thread — each state
        # said in the VM's thread as it comes. FS1e: no other way — the bot runs no command of its own.
        asyncio.create_task(_execute_and_report(self.esc, self.cli_args, channel, None, interaction.message,
                                                self.view, arun=lambda: _queue_revert(self.esc, user, channel)))


# FS1c: how often the bot reads the receipt of its request, and what it says of each state — `rid`:
# the request's id (8 characters), never a resource's (MSK3).
QUEUE_POLL_S = 1.0
_STATE_SAID = {"received": "📥 Action queue ({rid}): received by the watch.",
               "accepted": "⚙️ Action queue ({rid}): accepted — the watch runs the reset."}


def _deposit_reset(esc: dict, user) -> dict:
    """FS1b (docs/design/file-actions-signee.md §2.7): the Revert of a card ``verification_failed``
    as a request of the queue — the verb ``reset``, bound to the card and to the proposal the watch
    signed on it, the human named by Discord (``by``: their id and their name, said, never proved).
    FS1c: deposited, never awaited — ``{"request": id}`` or ``{"error": …}``. FS1e (#1599): the queue off, a
    button drawn before refuses at the click, said — no request the watch would never read, no command run."""
    from eregion_core import action_queue as aq
    if not aq.enabled():
        return {"error": aq.QUEUE_OFF}
    card = _current(esc["id"]) or esc
    proposal = card.get("proposal")
    if not isinstance(proposal, dict):
        return {"error": f"refused (proposal_missing): {aq.REFUSALS['proposal_missing']}"}
    by = {"via": "discord", "user": str(getattr(user, "id", "") or ""),
          "name": str(getattr(user, "display_name", "") or "")[:100]}
    # SEC-B: the target as the watch signed it, at the byte — what the watch compares and runs.
    target = proposal.get("resource_id") if isinstance(proposal.get("resource_id"), str) else ""
    return aq.deposit_request("bot", "reset", target or str(card.get("resource_id") or ""), by=by,
                              card=(card["id"], aq.digest(proposal)))


def _receipt_text(request_id: str, followed: dict) -> tuple[int, str]:
    """(0, what the receipt says) once ``done``; 1 otherwise — refused, failed, not taken, a receipt
    not to believe: said, and the card stays open (SEC4c)."""
    head = f"action queue ({request_id[:8]})"
    if "receipt" not in followed:
        return 1, f"{head}: {followed.get('state', '?')} — {followed.get('error') or '?'}"
    r = followed["receipt"]
    said = f"{head}: {r['state']}"
    if r.get("code"):
        said += f" — {r['code']}"
    if r.get("reason"):
        said += f": {r['reason']}"
    result = r.get("result") or {}
    if isinstance(result, dict) and result.get("status"):
        said += f"\nreset → {result['status']}"
    if isinstance(result, dict) and isinstance(left := result.get("left"), list) and left:   # ISO23c r2: said, bounded
        said += f"\n{len(left)} rule(s) left in place — take each off by its gesture, in the console or the CLI:" + "".join(f"\n• {masking.cut(s, 400)}{'…' if len(s) > 400 else ''}" for s in (" ".join(str(x).split()) for x in left[:3])) + ("\n• …" if len(left) > 3 else "")
    return (0 if r["state"] == "done" else 1), said


async def _queue_revert(esc: dict, user, channel, poll_s: float | None = None) -> tuple[int, str]:
    """FS1c: the Revert as a request of the queue — deposited (a thread, briefly), then its receipt
    followed with no thread held (``asyncio.sleep`` between two reads): « déposée », « reçue »,
    « acceptée » said in the VM's thread as they come, then what the final receipt says. Never
    longer than the request's life and the run's (``TAKE_S + RUN_S``): past it, said, the card open."""
    from eregion_core import action_queue as aq
    from eregion_core import watch_key
    poll_s = QUEUE_POLL_S if poll_s is None else poll_s
    loop = asyncio.get_running_loop()
    deposited = await loop.run_in_executor(None, _deposit_reset, esc, user)
    if "error" in deposited:
        return 1, f"action queue: {deposited['error']}"
    rid = deposited["request"]
    await channel.send(f"📨 Action queue ({rid[:8]}): request deposited — the watch judges it.")
    public, _ = watch_key.pinned()
    said: set[str] = set()
    started = loop.time()
    while True:
        followed = aq.follow("bot", rid, watch_public=public)
        state = followed["state"]
        if state in _STATE_SAID and state not in said:
            said.add(state)
            await channel.send(_STATE_SAID[state].format(rid=rid[:8]))
        if followed["final"]:
            break
        if loop.time() - started > aq.TAKE_S + aq.RUN_S:
            return 1, (f"action queue ({rid[:8]}): still “{state}” after {aq.TAKE_S + aq.RUN_S:.0f} s — "
                       "its receipt will say; the card stays open")
        await asyncio.sleep(poll_s)
    # FS1c review: the Revert noted, from its receipt, by the read that withdrew its request — once.
    if aq.withdraw("bot", rid) and "receipt" in followed:
        _note_revert(followed["receipt"])
    return _receipt_text(rid, followed)


def _note_revert(receipt: dict) -> None:
    """The bot's Revert by the queue noted in runs/bot/manual_actions.jsonl (the bot's hand), from
    its receipt — the feed, the overview and the containment analysis read it as the CLI's."""
    if receipt.get("state") not in ("done", "failed"):
        return
    try:
        from eregion_core import runs_layout
        from glorfindel.cli import _record_manual_action
        _record_manual_action("reset", str(receipt.get("resource_id") or ""), {
            **(receipt.get("result") if isinstance(receipt.get("result"), dict) else {}),
            "via": "queue", "request": str(receipt.get("request") or ""),
            **({"approved_escalation": receipt["card"]} if receipt.get("card") else {})}, hand=runs_layout.BOT)
    except Exception:
        pass


def _run_cli(cli_args: list[str]) -> tuple[int, str]:
    """(return code, output) of a glorfindel command — the restore alone since FS1e (#1599), while the restore
    executor is off (TOT1; FS1g's queue behind EREGION_RESTORE_QUEUE): no other command runs from the bot.
    Its gestures noted in the bot's own directory, runs/bot (FS1c, ``EREGION_RUNS_WRITER=bot``)."""
    import subprocess
    from eregion_core import runs_layout
    result = subprocess.run(
        [_glorfindel_bin()] + cli_args,
        capture_output=True,
        text=True,
        timeout=1800,  # 30 min max (restore ~20 min)
        env={**os.environ, runs_layout.WRITER_ENV: runs_layout.BOT},
    )
    out = (result.stdout + result.stderr).strip()
    if result.returncode and _AUTH_GAP.search(out):     # FS1d: the bot's restore meets a 403, said
        out += _said_403(cli_args)
    return result.returncode, out


# FS1d (#1598): the bot's identity only reads — what a restore it runs meets, and why.
_AUTH_GAP = re.compile(r"AuthorizationFailed|does not have authorization", re.IGNORECASE)
# C6 (FS1d): the restore stays out of the queue (Q2) — while the restore executor is off (TOT1), it runs here,
# under the bot's own pair and the restore's roles it keeps; never « the restore principal's ».
RESTORE_403 = ("Permission denied (Azure 403) on the restore: while the restore executor is off (TOT1), it "
               "runs from the bot under the bot's identity — its own pair, with the restore's roles it keeps; on "
               "Imladris, the VM's managed identity, which never restores (docs/operations.md, its section on the "
               "Azure identities). The action denied is named above.")


def _said_403(cli_args: list[str]) -> str:
    """C6 (FS1d): what the bot adds to a 403 — the restore's sentence on a restore. FS1e: no other command
    runs from the bot; one would get nothing added — never « turn the queue back on »."""
    return "\n" + RESTORE_403 if cli_args[:1] == ["restore"] else ""


async def _execute_and_report(esc: dict, cli_args: list[str], channel, run, card_message=None,
                              card_view=None, on_done=None, arun=None) -> None:
    """Run the command, say its output in the thread; the card is acknowledged only once it
    succeeded (SEC4c) — a refusal or a failure is said, the card stays open and its buttons
    come back. ``arun``: a coroutine's maker that gives (code, output) without a thread (FS1c, the
    queue's Revert — FS1e: its only way —, FS1g's restore), in place of ``run``."""
    try:
        loop = asyncio.get_running_loop()
        code, output = (await arun()) if arun is not None else await loop.run_in_executor(None, run)
        # The CLI's output (names from Azure in it): no ``` of its own closes the block. Masked
        # again here (MSK3): the CLI masks what it says, the queue's receipt is the bot's own.
        short = _masked(output.strip(), esc)[:1800].replace("`", "ˋ") or "(no output)"
        await channel.send(f"```\n{short}\n```")
        if code != 0:
            await channel.send(f"✗ Refused or failed (code {code}): the card stays open.")
            if card_message is not None and card_view is not None:
                for item in card_view.children:
                    item.disabled = False  # type: ignore[attr-defined]
                await card_message.edit(view=card_view)
            return
        # FS1i: the watch acknowledges it — past the click's moment, its answer said here and the thread archived (r1).
        acked, said = await bot_state.ask("ack", {"card": esc["id"]}, None, later=bot_state.later_in(
            channel, esc, lambda _r: "✓ Acknowledged by the watch", archive="All escalations acknowledged"))
        if said:
            await channel.send(discord_text(_masked(said, esc)))
            return
        if noted := bot_state.unacked(acked, esc):          # FS1i r3: the watch's note, never left unsaid
            await channel.send("✓ Acknowledged by the watch" + noted)
        await bot_state.archive_if_done(channel, esc, "All escalations acknowledged")   # nothing left pending in it
    except Exception as exc:
        await channel.send(f"✗ Error while running: {discord_text(_masked(exc, esc))} — the card stays open.")
    finally:
        if on_done is not None:
            on_done()


# The cards whose restore this bot is running (SEC4c): a second confirmation — a second form,
# a double click — is refused and says so, until the first one ends.
_RESTORING: set[str] = set()


async def _allowed(interaction: discord.Interaction, esc_id: str) -> bool:
    """The clicker is allowed by the bot's ButtonPolicy (M-3), or refused and told."""
    policy = getattr(interaction.client, "button_policy", None)
    if isinstance(policy, ButtonPolicy) and policy.allows(interaction.user):
        return True
    await _refuse(interaction, esc_id, policy)
    return False


# The field's label, by where its moment comes from (a Discord label: 45 characters at most).
_MOMENT_LABELS = {"exercise": "Point before… (start of the exercise, UTC)",
                  "card": "Point before… (first detection, UTC)",
                  "": "Point before… (start of the attack, UTC)"}


class _RestoreButton(discord.ui.Button):
    """A restore asks for its moment (SEC4c): a form, filled with restore_plan.proposed_moment —
    an exercise card's run's attack_started, never after its first detection; else the earliest
    the defender recorded (SEC8)."""

    def __init__(self, esc: dict) -> None:
        super().__init__(label="🔄 Restore", style=discord.ButtonStyle.primary,
                         custom_id=f"glorfindel_exec_{esc['id'][:8]}", row=1)
        self.esc = esc

    async def callback(self, interaction: discord.Interaction) -> None:
        from glorfindel import restore_plan
        # Discord wants the form within 3 s: runs/ is read off the event loop, and given up
        # past 2 s (the card's own moment then).
        rid = self.esc["resource_id"]
        loop = asyncio.get_running_loop()
        try:
            plan = await asyncio.wait_for(
                loop.run_in_executor(None, lambda: restore_plan.proposed_moment(rid, self.esc)), timeout=2.0)
        except Exception:
            plan = restore_plan.proposed_moment(rid, self.esc, read_runs=False)
        await interaction.response.send_modal(
            _RestoreModal(self.esc, plan, interaction.message, self.view))


class _RestoreModal(discord.ui.Modal):
    def __init__(self, esc: dict, plan: dict, card_message=None, card_view=None) -> None:
        super().__init__(title="Restore from the backup", timeout=600)
        self.esc, self.plan = esc, plan
        self.card_message, self.card_view = card_message, card_view
        text = _MOMENT_LABELS.get(plan.get("source", ""), _MOMENT_LABELS[""])
        if hasattr(discord.ui, "Label"):     # discord.py ≥ 2.6 (the lock: 2.7)
            self.moment = discord.ui.TextInput(
                default=plan.get("before") or None, placeholder="2026-10-29T08:00:00+00:00",
                required=True, max_length=40)
            # Where the moment comes from, under the field (a description: 100 characters).
            self.field = discord.ui.Label(
                text=text, description=(_masked(plan.get("why") or "", esc)[:100] or None),
                component=self.moment)
        else:
            self.moment = self.field = discord.ui.TextInput(
                label=text, default=plan.get("before") or None,
                placeholder="2026-10-29T08:00:00+00:00", required=True, max_length=40)
        self.add_item(self.field)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return (await _allowed(interaction, self.esc["id"])
                and await _still_waits(interaction, self.esc["id"], "act"))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        from glorfindel import restore_plan
        try:
            before = restore_plan.parse_moment(self.moment.value)
        except ValueError as exc:
            await interaction.response.send_message(f"✗ {discord_text(_masked(exc, self.esc))}", ephemeral=True)
            return
        await interaction.response.defer()
        loop = asyncio.get_running_loop()
        try:
            points = await loop.run_in_executor(
                None, lambda: restore_plan.points_before(self.esc["resource_id"], before))
            unread = ""
        except Exception as exc:  # unreadable vault: said, the restore stays possible
            points, unread = [], f"{type(exc).__name__}: {exc}"
        await interaction.channel.send(  # type: ignore[union-attr]
            _points_text(self.esc, before, self.plan, points, unread),
            view=_RestoreConfirmView(self.esc, before, self.card_message, self.card_view))


def _points_text(esc: dict, before: str, plan: dict, points: list[dict], unread: str) -> str:
    """What the confirmation shows: the moment, where it came from, the points before it — no
    subscription's id (MSK3): a vault's error names its scope."""
    vm = masking.name_said(esc.get("resource_id")) or "?"
    lines = [f"🔄 Restore **{discord_text(vm)}** to the latest point before "
             f"{discord_code(before)}"]
    if plan.get("why") and plan.get("before") == before:
        lines.append(f"Proposed moment: {discord_text(_masked(plan['why'], esc))}")
    from glorfindel.restore_plan import moment_warning
    warning = moment_warning(str(esc.get("resource_id") or ""), before)
    if warning:
        lines.append(f"⚠ {discord_text(_masked(warning, esc))}")
    if unread:
        lines.append(f"Restore points unreadable: {discord_text(_masked(unread, esc)[:300])}")
    elif not points:
        lines.append("No restore point before this moment: the restore will be refused.")
    else:
        lines.append("Points before this moment (read only):")
        for i, p in enumerate(points[:8]):
            tier = " · vault tier" if p.get("vault_tier") else ""
            during = " · **taken during the incident**" if p.get("during_incident") else ""
            lines.append(f"• {discord_code(str(p.get('time')))}{tier}{during}" + (" ← restored" if i == 0 else ""))
    return "\n".join(lines)


class _RestoreConfirmView(discord.ui.View):
    """Confirm, and the restore runs with --before; the card is acknowledged once it started."""

    def __init__(self, esc: dict, before: str, card_message=None, card_view=None) -> None:
        super().__init__(timeout=900)
        self.esc, self.before, self.card_message, self.card_view = esc, before, card_message, card_view

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return (await _allowed(interaction, self.esc["id"])
                and await _still_waits(interaction, self.esc["id"], "act"))

    @discord.ui.button(label="🔄 Confirm the restore", style=discord.ButtonStyle.primary)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        from glorfindel import bot_restore
        if bot_restore.code_asked():      # TOT1: the VM's name and the one-time code, in a modal never posted
            return await interaction.response.send_modal(bot_restore.code_modal(self._go))
        await self._go(interaction, {})

    async def _go(self, interaction: discord.Interaction, typed: dict):
        from glorfindel import bot_restore, restore_plan
        esc_id = self.esc["id"]
        if esc_id in _RESTORING:
            await interaction.response.send_message(
                "✗ A restore of this card is running already: wait for its end (its result is in the thread).",
                ephemeral=True)
            return
        _RESTORING.add(esc_id)
        for item in self.children:
            item.disabled = True  # type: ignore[attr-defined]
        await interaction.response.edit_message(view=self)
        if self.card_view is not None and self.card_message is not None:
            for item in self.card_view.children:
                item.disabled = True  # type: ignore[attr-defined]
            await self.card_message.edit(view=self.card_view)
        args = restore_plan.restore_args(self.esc["resource_id"], self.before)
        await interaction.channel.send(  # type: ignore[union-attr]
            f"⚡ **{discord_text(interaction.user.display_name)}** → {bot_restore.said() or discord_code('glorfindel ' + _args_said(args))}")
        asyncio.create_task(_execute_and_report(self.esc, args, interaction.channel,
                                                lambda: _run_cli(args), self.card_message,
                                                self.card_view, on_done=lambda: _RESTORING.discard(esc_id),
                                                arun=bot_restore.arun(self.esc, self.before, interaction, typed)))

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        for item in self.children:
            item.disabled = True  # type: ignore[attr-defined]
        await interaction.response.edit_message(content="Restore cancelled.", view=self)


def _make_action_button(esc: dict) -> discord.ui.Button | None:
    """Return an execute button for this escalation, or None."""
    action = esc["action"]
    esc_type = esc["escalation_type"]
    rid = esc["resource_id"]

    # A control-plane change or an unattributed signal (AL1): the card's VM is an anchor,
    # chosen among the watched ones — one click on it would restore or revert a VM the
    # detection says nothing of.
    if esc_type in _ANCHORED_TYPES:
        return None
    # ATT1 (#936): nor on a card that says it is unattributed, whatever its type — a restore or a
    # revert there would act on the VM the card is filed on, not one the detection names.
    if esc_module.unattributed(esc) is not None:
        return None
    if action == "restore_from_backup":
        return _RestoreButton(esc)
    if esc_type == "verification_failed":
        if bot_lift.withheld(esc):          # LEV5, Codex 9: a revert lifts — never one click on a door open
            return None
        from eregion_core import action_queue
        if not action_queue.enabled():      # FS1e (#1599): the queue off, no Revert — the bot never runs one itself
            return None
        return _ExecuteButton(
            esc, "↩️ Revert",
            discord.ButtonStyle.danger,
            ["revert", rid, "--yes"],
        )
    # No Restore on a low_confidence card: a held snapshot never ran (fourth review, Q16).
    return None


# The verdict's buttons, VRD1's causes with them: glorfindel/bot_verdict.py (WCH1, no button added here).
_VERDICT_WORDS = bot_verdict.WORDS
_VerdictButton = bot_verdict.VerdictButton


async def _judged(button: discord.ui.Button, interaction: discord.Interaction, said: str) -> None:
    """A card judged from Discord — by a verdict's button, or by confirming its proposed verdict (VP1b,
    #917: one path for both). One click: the card also acknowledged (Jonathan, 16/10); its buttons
    greyed; who judged said (``said``, escaped by the caller); and the VM's thread archived when
    nothing is left pending in it. FS1i: acknowledged by the watch, in the judgement's own request (``ack``)."""
    esc = button.esc  # type: ignore[attr-defined]
    for item in button.view.children:  # type: ignore[union-attr]
        item.disabled = True  # type: ignore[attr-defined]
    await interaction.response.edit_message(view=button.view)  # type: ignore[union-attr]
    await interaction.followup.send(said)
    await bot_state.archive_if_done(interaction.channel, esc, "All escalations handled")


_PROPOSED_WORDS = {"confirm": "✓ Confirm the proposed verdict", "refuse": "✗ Refuse the proposal"}


class _ProposedButton(discord.ui.Button):
    """VP1 (#615): the verdict proposed on an expected exercise card, confirmed — it becomes the
    verdict of whoever clicks (``confirm_proposed``) — or refused (``refuse_proposed``: gone, the
    card still to judge). A judge's button (``_JUDGE_PREFIX``): greyed once the card is judged."""

    def __init__(self, esc: dict, what: str, style: discord.ButtonStyle) -> None:
        super().__init__(label=_PROPOSED_WORDS[what], style=style,
                         custom_id=f"{_JUDGE_PREFIX}{what}_{esc['id'][:8]}", row=3)
        self.esc = esc
        self.what = what

    async def callback(self, interaction: discord.Interaction) -> None:
        who = discord_text(interaction.user.display_name)
        args = {"card": self.esc["id"], "note": ""}          # FS1i: asked of the watch, which writes
        done = (lambda e: f"{_VERDICT_WORDS.get(e['verdict'], discord_code(e['verdict']))} (proposed, confirmed) — "
                f"judged by **{who}**") if self.what == "confirm" else (
            lambda _e: f"Proposed verdict refused by **{who}** — the card stays to judge")
        e, said = await bot_state.ask(f"{self.what}_proposed", {**args, "ack": True} if self.what == "confirm"
                                      else args, interaction.user, later=bot_state.later_in(
            interaction.channel, self.esc, done, archive="All escalations handled" if self.what == "confirm" else ""))
        if e is None:
            await interaction.response.send_message(discord_text(_masked(said, self.esc)), ephemeral=True)
            return
        if self.what == "refuse":
            noted = bot_state.unacked(e, self.esc)                 # FS1i r3: the watch's note said beside it
            e = _current(self.esc["id"]) or self.esc
            await interaction.response.edit_message(embed=_build_embed(e), view=_build_view(e))
            await interaction.followup.send(done(e) + noted)
            return
        # VP1b: the path of any verdict given — acknowledged, greyed, said, the thread archived.
        await _judged(self, interaction, done(e) + bot_state.unacked(e, self.esc))


class EscalationView(discord.ui.View):
    def __init__(self, esc: dict, legacy: bool = False):
        super().__init__(timeout=None)
        self.esc_id = esc["id"]
        self.esc = esc
        btn = _make_action_button(esc)
        if btn:
            self.add_item(btn)
        if esc_module.is_decision(esc):
            for button in bot_verdict.buttons(esc, legacy):    # legacy: a message of before VRD1, given back
                self.add_item(button)
            if esc.get("source") == "exercise" and isinstance(esc.get(esc_module.PROPOSED_FIELD), dict):
                self.add_item(_ProposedButton(esc, "confirm", discord.ButtonStyle.success))
                self.add_item(_ProposedButton(esc, "refuse", discord.ButtonStyle.secondary))
        if (menu := bot_hypotheses.select(esc)) is not None:      # ENQ6a: the verdict per hypothesis, row 4
            self.add_item(menu)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Every button of the card, before its callback (M-3): the clicker must be allowed
        by the bot's ButtonPolicy. No policy, or an empty one: refused."""
        policy = getattr(interaction.client, "button_policy", None)
        if not (isinstance(policy, ButtonPolicy) and policy.allows(interaction.user)):
            await _refuse(interaction, self.esc_id, policy)
            return False
        # Then the card as it is now (V-08): a view re-armed after a restart, or built before
        # the card was settled elsewhere, runs nothing on a card that no longer waits.
        custom_id = (getattr(interaction, "data", None) or {}).get("custom_id", "")
        return await _still_waits(interaction, self.esc_id, _button_kind(custom_id))

    @discord.ui.button(
        label="✓ Acknowledge",
        style=discord.ButtonStyle.green,
        custom_id="glorfindel_ack",
    )
    async def ack_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        who = discord_text(interaction.user.display_name)
        acked, said = await bot_state.ask("ack", {"card": self.esc_id}, interaction.user, later=bot_state.later_in(
            interaction.channel, self.esc, lambda _r: f"✓ Acknowledged by **{who}**",
            archive="All escalations acknowledged"))                                # FS1i: the watch writes
        if said:
            await interaction.response.send_message(discord_text(_masked(said, self.esc)), ephemeral=True)
            return
        for item in self.children:
            item.disabled = True  # type: ignore[attr-defined]
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(f"✓ Acknowledged by **{who}**" + bot_state.unacked(acked, self.esc))
        await bot_state.archive_if_done(interaction.channel, self.esc, "All escalations acknowledged")

    @discord.ui.button(
        label="📋 Command",
        style=discord.ButtonStyle.secondary,
        custom_id="glorfindel_cmd",
    )
    async def cmd_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        cmds = _cli_command(self.esc)
        await interaction.response.send_message(
            f"Command to run:\n```\n{discord_fenced(cmds)}\n```",     # never closed by its content
            ephemeral=True,
        )


def _build_embed(esc: dict) -> discord.Embed:
    color = discord.Color.red() if esc.get("escalation_type") == "destructive_action" else discord.Color.orange()
    if esc.get("status") == "resolved":
        color = discord.Color.dark_grey()
    try:
        esc = {**esc, "recurrence": esc_module.recurrence(esc)}
    except Exception:  # a label must never stop a post
        pass
    description, fields = _embed_body(esc)
    embed = discord.Embed(title=_embed_title(esc), description=description, color=color)
    for name, value, inline in fields + ([(*hf, False)] if (hf := bot_hypotheses.field(esc)) else []):
        embed.add_field(name=name, value=value, inline=inline)          # ENQ6a: the hypotheses' field
    if lf := bot_lift.field(esc):                                       # LEV5: the door, the probation
        embed.add_field(name=lf[0], value=_masked(lf[1], esc)[:1024], inline=False)
    embed.add_field(name="State", value=_card_state_line(esc), inline=False)
    embed.set_footer(text=f"Run: {_masked(esc.get('run_id', ''), esc)} · ID: {esc['id'][:8]}")
    return embed


class _SettledView(discord.ui.View):
    """The buttons of a posted card that waits for nothing any more (V-08): every custom id a
    card's message can carry, none of them doing anything — a click says « carte réglée »."""

    def __init__(self, esc_id: str) -> None:
        super().__init__(timeout=None)
        self.esc_id = esc_id
        short = str(esc_id)[:8]
        ids = ["glorfindel_ack", "glorfindel_cmd", f"glorfindel_exec_{short}",
               *(f"{_JUDGE_PREFIX}{v}_{short}" for v in (*_VERDICT_WORDS, *_PROPOSED_WORDS))]
        for cid in ids:
            self.add_item(discord.ui.Button(label=cid, custom_id=cid, disabled=True))
        self.add_item(bot_hypotheses.settled(short))        # ENQ6a: the hypotheses' menu, settled too

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        await interaction.response.send_message(
            "✓ Card settled: this button no longer runs anything.", ephemeral=True)
        return False


def _build_view(esc: dict, known_vms: set[str] | None = None) -> EscalationView:
    """A button that no longer does anything is greyed (V-08, the rule of the click,
    `_stale_reason`): an acknowledged card's action, ack and command; a judged card's verdict;
    every button of an expired card or of a VM the discovery no longer knows."""
    view = EscalationView(esc)
    for item in view.children:
        if _stale_reason(esc, _button_kind(getattr(item, "custom_id", "")), known_vms=known_vms):
            item.disabled = True  # type: ignore[attr-defined]
    return view


class GlorfindelBot(discord.Client):
    def __init__(self, channel_id: int, ping_role: int | None,
                 button_policy: ButtonPolicy | None = None):
        intents = discord.Intents.default()
        # No mention from any text the bot posts (SEC6, N-09): only the role it is set to
        # ping, and only in that message (_get_or_create_thread).
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.tree = app_commands.CommandTree(self)
        self.channel_id = channel_id
        self.ping_role = ping_role
        self.button_policy = button_policy or ButtonPolicy()  # none given: closed
        self._posted: set[str] = _load_posted()
        self._threads: dict[str, int] = _load_threads()
        self._messages: dict[str, int] = _load_messages()
        self._synced: dict[str, str] = _load_synced()
        self._notices_posted: set[str] = _load_notices_posted()
        self._drill_posted: set[str] = _load_drill_posted()
        try:
            self._weekly_last: str | None = json.loads(_WEEKLY_STORE.read_text()).get("last")
        except (OSError, ValueError, AttributeError):
            self._weekly_last = None

    async def setup_hook(self) -> None:
        @self.tree.command(
            name="pending", description="List the pending escalations"
        )
        async def pending_cmd(interaction: discord.Interaction) -> None:
            await _pending_reply(interaction)

        await self.tree.sync()
        self._restore_views()

    def _restore_views(self) -> int:
        """Give the messages posted before this start their buttons back: the cards that still
        wait their own view; every other posted message a settled one (V-08), whose click
        answers « carte réglée » — never « l'interaction a échoué », never an action, even when
        its message still shows live buttons (a card expired, its VM gone, never synced)."""
        restored = settled = 0
        escs = esc_module.all_escalations()
        waiting = {e.get("id"): e for e, _ in _views_to_restore(escs, self._messages, known_vms=_known_vms())}
        for esc_id, message_id in self._messages.items():
            try:
                if esc_id in waiting:
                    self.add_view(EscalationView(waiting[esc_id], legacy=True), message_id=message_id)
                    restored += 1
                else:
                    self.add_view(_SettledView(esc_id), message_id=message_id)
                    settled += 1
            except Exception as exc:  # one bad card must not stop the bot
                _console.print(f"[yellow]View not restored for {_outside(str(esc_id)[:8])}: "
                               f"{_outside(exc)}[/yellow]")
        if restored or settled:
            _console.print(f"[dim]  → {restored} message(s) given their buttons back, {settled} settled[/dim]")
        return restored

    async def on_ready(self) -> None:
        _console.print(
            f"[green]🔵 Glorfindel bot connected: {_outside(self.user)}[/green]"
        )
        channel = self.get_channel(self.channel_id)
        if channel is None:
            _console.print(
                f"[red]✗ Channel {self.channel_id} not found — "
                "check DISCORD_CHANNEL_ID, and that the bot is "
                "invited to the server.[/red]"
            )
        else:
            _console.print(f"[green]  → Channel: #{_outside(channel.name)}[/green]")

        if self._posted:
            _console.print(
                f"[dim]  → {len(self._posted)} escalation(s) "
                "already posted (bot_posted.json)[/dim]"
            )

        # SEC-F: the loop runs under its guard — an error that ends it is said, and the loop
        # started again; a reconnection (on_ready again) never starts a second one.
        if getattr(self, "bg_task", None) is None or self.bg_task.done():
            self.bg_task = self.loop.create_task(self._watch_forever())

    async def _watch_forever(self) -> None:
        """The bot's loop, never left ended (SEC-F): whatever stops `_watch_escalations` — an
        error its own guards let through — is said, and the loop is started again after a
        pause: its cards, its notices and its heartbeat go on. Only a cancellation stops it."""
        while True:
            try:
                await self._watch_escalations()
                why: object = "the loop returned"
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                why = exc
            _say_failure(_console, "Bot loop stopped — started again in 5 s", why)
            await asyncio.sleep(5)

    async def _get_or_create_thread(
        self, channel: discord.TextChannel, resource_id: str, ping: bool = True
    ) -> discord.Thread:
        vm_name = _thread_name(resource_id)
        thread_id = self._threads.get(resource_id)
        if thread_id:
            thread = self.get_channel(thread_id)
            if isinstance(thread, discord.Thread):
                try:
                    if thread.archived:
                        await thread.edit(archived=False)
                    await _renamed_if_it_names_a_subscription(thread, resource_id, vm_name)
                    return thread
                except discord.NotFound:
                    _console.print(
                        f"[yellow]Thread {thread_id} deleted on Discord, "
                        "creating new one[/yellow]"
                    )

        thread = await channel.create_thread(
            name=f"{'🎯' if resource_id.startswith('drill:') else '🔴'} {vm_name}",
            type=discord.ChannelType.public_thread,
        )
        self._threads[resource_id] = thread.id
        _save_threads(self._threads)
        _console.print(
            f"[cyan]New thread created: {_outside(thread.name)} "
            f"(id={_outside(thread.id)})[/cyan]"
        )

        if self.ping_role and ping:
            await thread.send(
                f"<@&{self.ping_role}> Incident opened on {discord_code(vm_name)}",
                # Every field said: the message mentions its role alone, whatever the client's
                # own allowed mentions (send merges the two).
                allowed_mentions=discord.AllowedMentions(everyone=False, users=False, replied_user=False,
                                                         roles=[discord.Object(id=self.ping_role)]),
            )
        return thread

    def _role_mentions(self) -> discord.AllowedMentions:
        """The ping role alone, every field said (as the thread's opening message): JUG1's card."""
        return discord.AllowedMentions(everyone=False, users=False, replied_user=False, roles=[
            discord.Object(id=self.ping_role)])

    async def _watch_escalations(self) -> None:
        channel: discord.TextChannel | None = None
        _console.print("[dim]Watch loop started[/dim]")
        turn = 0
        while True:
            try:
                await asyncio.sleep(5)
                turn += 1
                if channel is None:
                    channel = self.get_channel(self.channel_id)  # type: ignore
                    if channel is None:
                        _console.print(
                            f"[yellow]Watch: channel {self.channel_id} "
                            "not in cache yet[/yellow]"
                        )
                        continue
                    _console.print(
                        f"[dim]Watch: channel #{_outside(channel.name)} ready[/dim]"
                    )
                # JUG2 (#765): alive, its channel read — the watch leaves the announcements of the
                # actions taken alone to it; mute, the webhook says them (glorfindel/bot_beat.py).
                try:
                    bot_beat.write()
                except OSError as e:
                    _console.print(f"[yellow]Bot heartbeat not written: {_esc_markup(str(e))}[/yellow]")
                pending = esc_module.pending()
                new = [e for e in pending if e["id"] not in self._posted]
                if new:
                    _console.print(
                        f"[dim]Watch: {len(new)} new escalation(s)[/dim]"
                    )
                for esc in new:
                    try:
                        await self._post_escalation(channel, esc)
                        self._posted.add(esc["id"])
                        _save_posted(self._posted)
                        _console.print(     # the action is the model's free text (SEC-F)
                            f"[green]✓ Posted {_outside(str(esc['id'])[:8])} "
                            f"({_outside(esc['action'])})[/green]"
                        )
                    except Exception as e:      # one card never stops the others (SEC-F)
                        _say_failure(_console, "Bot post error", e)
                try:
                    await self._post_notices(channel)
                except Exception as e:      # the notices never stop the cards, the week, the sync
                    _console.print(f"[red]Bot notices error: {_esc_markup(str(e))}[/red]")
                try:
                    await self._post_drill(channel)
                except Exception as e:      # the drill never stops the cards, the week, the sync
                    _say_failure(_console, "Bot drill error", e)
                await self._post_weekly(channel)
                if turn % _SYNC_EVERY == 0:
                    try:
                        await self._sync_messages()
                    except Exception as e:
                        _say_failure(_console, "Bot sync error", e)
            except Exception as e:
                _say_failure(_console, "Watch loop error", e)

    async def _post_escalation(
        self, channel: discord.TextChannel, esc: dict
    ) -> None:
        # JUG1 (Jonathan, 12/11): the card of an action taken alone pings the role in its VM's
        # thread, new or already open — the action's one ping: its thread opened without the
        # « Incident opened » ping, its announcement and the cut's closure ping nothing, and the card
        # is posted once (`_posted`, after a restart too). Any other card as before: the role pinged
        # when its post opens the thread.
        # JUG2 (#765): the bot mute, the watch's webhook announced the action and pinged the role
        # (vm_notices.relayed_ping): the card, posted at the bot's return, pings no more.
        if esc.get("escalation_type") == esc_module.EXECUTED_TYPE:
            from glorfindel import vm_notices
            thread = await self._get_or_create_thread(channel, _thread_key(esc), ping=False)
            ping = ({"content": f"<@&{self.ping_role}>", "allowed_mentions": self._role_mentions()}
                    if self.ping_role and not vm_notices.relayed_ping(esc.get("action_keys")) else {})
            message = await thread.send(embed=_build_embed(esc), view=_build_view(esc), **ping)
        else:
            thread = await self._get_or_create_thread(channel, _thread_key(esc))
            message = await thread.send(embed=_build_embed(esc), view=_build_view(esc))
        self._messages[esc["id"]] = message.id
        _save_messages(self._messages)
        self._synced[esc["id"]] = _card_signature(esc)
        _save_synced(self._synced)

    async def _sync_messages(self) -> int:
        """Bring each posted message in line with its card: acknowledged or judged in the
        War Room → buttons off and the state said; repeats → « N× »; a VM with nothing
        left pending → its thread archived. Returns the number of messages edited."""
        edited, touched, changed = 0, set(), False
        known_vms = _known_vms()
        for esc, message_id in _posted_within(esc_module.all_escalations(), self._messages):
            sig = _card_signature(esc)
            if self._synced.get(esc["id"]) == sig:
                continue
            thread = await self._thread_of(_thread_key(esc))
            if thread is None:
                continue
            # One attempt per state change, whatever happens: a failing edit retried every
            # 15 s logged 10 800 errors in a day (19/10).
            self._synced[esc["id"]] = sig
            changed = True
            try:
                if getattr(thread, "archived", False):
                    # Discord archives an idle thread on its own; a message in it can't be
                    # edited until it is reopened (50083) — archived again below.
                    await thread.edit(archived=False, reason="Card updated")
                try:
                    await thread.get_partial_message(message_id).edit(
                        embed=_build_embed(esc), view=_build_view(esc, known_vms))
                except discord.HTTPException as exc:
                    if exc.code != 50083:
                        raise
                    # The cached thread read open, Discord had archived it without a
                    # THREAD_UPDATE (#169, 20/10): reopen it, try again once.
                    await thread.edit(archived=False, reason="Card updated")
                    await thread.get_partial_message(message_id).edit(
                        embed=_build_embed(esc), view=_build_view(esc, known_vms))
            except discord.NotFound:
                # The message is gone (deleted in Discord): forget it.
                self._messages.pop(esc["id"], None)
                _save_messages(self._messages)
                continue
            except discord.HTTPException as exc:
                _console.print(f"[yellow]Sync {_outside(str(esc['id'])[:8])}: {_outside(exc)}[/yellow]")
                continue
            finally:
                touched.add(_thread_key(esc))
            edited += 1
        if changed:
            _save_synced(self._synced)
        pending_rids = {_thread_key(e) for e in esc_module.pending()}
        for rid in touched - pending_rids:
            thread = await self._thread_of(rid)
            if thread is not None and not thread.archived:
                await thread.edit(archived=True, reason="All escalations handled")
        return edited

    async def _post_notices(self, channel) -> int:
        """The notices of the watch (glorfindel/vm_notices.py: a session cut's closure, DRN2; an
        autonomous action's announcement, JUG1) not posted yet, each in its VM's thread — the thread
        the VM's cards are in, opened again or created — never pinging the role: a closure closes
        what was said, and an action's announcement leaves the ping to its card (`_post_escalation`,
        one ping per action, whichever of the two the bot reads first). Each posted once: its key
        kept before the next. Returns the number posted."""
        from datetime import datetime, timedelta, timezone

        from glorfindel import vm_notices
        try:
            notices = vm_notices.for_bot()
        except (OSError, ValueError) as e:   # the store unreadable: said, read again next turn
            _console.print(f"[yellow]Notices unreadable: {_esc_markup(str(e))}[/yellow]")
            return 0
        posted = 0
        oldest = datetime.now(timezone.utc) - timedelta(hours=_NOTICE_MAX_AGE_H)
        for notice in notices:
            if notice["key"] in self._notices_posted or not _younger(notice.get("at"), oldest):
                continue
            # JUG2 (#765): read again just before its post — the watch may have said it by the webhook
            # since (the bot read mute, or the notice waited too long): never said twice.
            current = vm_notices.said(notice["key"])
            if current is not None and current.get("via") != "bot":
                continue
            rid = str(notice.get("resource_id") or "")
            key = next((k for k in self._threads if k.lower() == rid.lower()), rid)
            try:
                thread = await self._get_or_create_thread(channel, key, ping=False)
                await thread.send(vm_notices.bot_message(notice))
            except Exception as e:      # the next turn tries again
                _console.print(f"[red]Bot notice error ({_esc_markup(str(notice['key']))}): {_esc_markup(str(e))}[/red]")
                continue
            # Only the keys the store still holds: the others can never come back (KEPT).
            self._notices_posted = (self._notices_posted | {notice["key"]}) & {n["key"] for n in notices}
            _write_store(_NOTICES_POSTED_STORE, sorted(self._notices_posted))
            posted += 1
        return posted

    async def _post_drill(self, channel) -> bool:
        """DRL1b (#613; docs/design/drill-banc.md §4.2): the drill's verdict (DRL2c), as the watch
        judged it (glorfindel/drill_watch.py), posted once in the drill's own thread (« drill · <name> »),
        opened again or created without the « Incident opened » ping. Its text passes by
        glorfindel/chat_text.py (``drill_watch.bot_message``); it mentions the role configured — and no
        one else — only when §4.2 says so. A quiet verdict (disarmed, waiting) says nothing. Returns
        whether one was posted."""
        from glorfindel import drill_watch
        v = drill_watch.load().get("current")
        if not isinstance(v, dict) or not drill_watch.alerts(v) or not v.get("drill"):
            return False
        from eregion_core import drill as dr
        if not dr.valid_name(v["drill"]):          # a thread's name: a drill's name only, never a store's word
            return False
        k = drill_watch.key(v)
        if k in self._drill_posted:
            return False
        thread = await self._get_or_create_thread(channel, drill_watch.thread_key(str(v["drill"])), ping=False)
        text = drill_watch.bot_message(v)
        if v.get("mention") and self.ping_role:
            await thread.send(f"<@&{self.ping_role}> {text}", allowed_mentions=self._role_mentions())
        else:
            await thread.send(text, allowed_mentions=discord.AllowedMentions.none())
        self._drill_posted = (self._drill_posted | {k})
        _write_store(_DRILL_POSTED_STORE, sorted(self._drill_posted)[-200:])
        return True

    async def _post_weekly(self, channel) -> bool:
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        if not _weekly_due(now, self._weekly_last):
            return False
        report = esc_module.observation_report(now - timedelta(days=7))
        to_judge = len(esc_module.to_judge(now - timedelta(days=7)))
        await channel.send(_weekly_summary(report, to_judge, now))
        self._weekly_last = now.date().isoformat()
        _write_store(_WEEKLY_STORE, {"last": self._weekly_last})
        return True

    async def _thread_of(self, resource_id: str):
        tid = self._threads.get(resource_id)
        if not tid:
            return None
        thread = self.get_channel(tid)
        if thread is None:
            try:
                thread = await self.fetch_channel(tid)
            except discord.HTTPException:
                return None
        return thread if isinstance(thread, discord.Thread) else None


def _say_queue_key() -> None:
    """FS1b: the queue on (its default, FSD1), the bot's key of the action queue drawn at its start
    (~/.eregion/bot/queue_ed25519), its fingerprint said — `make queue-keys` pins it at the watch. FS1e: the
    queue off, said once — no Revert from Discord then, never a command the bot would run itself."""
    from eregion_core import action_queue, watch_key
    if not action_queue.enabled():
        _console.print(f"[yellow]Action queue off ({action_queue.FLAG_ENV}={action_queue.FLAG_OFF}): no Revert "
                       "from Discord — the watch's CLI on its host[/yellow]")
        return
    try:
        signer = action_queue.load_service_key("bot")
    except watch_key.KeyUnavailable as exc:
        _console.print(f"[red]Action queue: the bot's key is unavailable ({_outside(exc)}) — "
                       "its Revert is not requested[/red]")
        return
    _console.print(f"[dim]  → Action queue: the bot's key {signer.fingerprint} (make queue-keys "
                   "pins it at the watch)[/dim]")


def run() -> None:
    token = os.environ.get("DISCORD_BOT_TOKEN", "")
    channel_id_str = os.environ.get("DISCORD_CHANNEL_ID", "")
    ping_role_str = os.environ.get("DISCORD_PING_ROLE", "")
    if not token:
        raise RuntimeError(
            "DISCORD_BOT_TOKEN is not set — create a bot at "
            "https://discord.com/developers/applications"
        )
    if not channel_id_str:
        raise RuntimeError(
            "DISCORD_CHANNEL_ID is not set — right-click the channel → "
            "Copy Channel ID (Developer Mode required)"
        )
    ping_role = int(ping_role_str) if ping_role_str else None
    policy, bad = ButtonPolicy.from_env(os.environ)
    for b in bad:
        _console.print(f"[yellow]⚠ “{_outside(b)}” is not a Discord id: ignored "
                       f"({_ALLOWED_USERS_ENV} / {_ALLOWED_ROLES_ENV})[/yellow]")
    if policy.configured:
        _console.print(f"[dim]  → Buttons: {len(policy.users)} user(s), "
                       f"{len(policy.roles)} role(s) allowed[/dim]")
    else:
        _console.print(
            f"[yellow]⚠ {_ALLOWED_USERS_ENV} and {_ALLOWED_ROLES_ENV} empty: every button "
            "refuses (closed by default). The cards are judged in the console (Glorfindel page, TO JUDGE).[/yellow]")
    _say_queue_key()
    bot_beat.carry_legacy()                 # FS1i: its files of ~/.glorfindel, once, into runs/bot/state
    bot = GlorfindelBot(channel_id=int(channel_id_str), ping_role=ping_role, button_policy=policy)
    previous = _stop_on_sigterm()
    try:
        bot.run(token, log_handler=None)
    finally:
        # JUG2: a bot that stops says it at once — the watch announces by the webhook without
        # waiting for its beat to age (a SIGKILL, a host cut, leave it: read mute after MUTE_AFTER_S).
        bot_beat.clear()
        _restore_sigterm(previous)


def _on_sigterm(_signum, _frame) -> None:
    raise KeyboardInterrupt


def _stop_on_sigterm() -> None:
    """JUG2 review: `docker stop` sends SIGTERM to `glorfindel bot`, PID 1 of its container, where
    Python installs no handler — the kernel ignored it and docker killed the bot 10 s later, its beat
    left behind. Read as a Ctrl-C: discord.py's `Client.run` stops its loop and returns, the beat is
    removed. Returns the handler it replaced, for `run()` to put back (JUG2b)."""
    import signal
    return signal.signal(signal.SIGTERM, _on_sigterm)


def _restore_sigterm(previous) -> None:
    """JUG2b (#768): the SIGTERM handler `run()` found put back once the bot stopped — a caller that
    goes on (a test's worker) keeps its own. None (no handler known): nothing to put back."""
    if previous is None:
        return
    import signal
    signal.signal(signal.SIGTERM, previous)
