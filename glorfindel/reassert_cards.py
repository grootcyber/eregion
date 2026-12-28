"""What the reassertion says without acting on it (SEC4b): an isolation or a block that an
allow of someone else's passes before (V-16), a local state it can't read, and a check that
raises (SEC13, V-16).

None is fixed by putting rules back. A bypass is a rule someone else wrote, evaluated
before our deny: Glorfindel never removes it (I2) — it says it, on a card of its own type,
once per change (not at every pass), and the card closes once the isolation or the block
holds again. A state file that can't be read may hold anything: the readers that would
conclude "nothing" from it stop (SEC3, SEC4b) — the card says which file, and why the
operations that need it wait. A check that raises leaves the isolation or the block
unchecked: one card while it lasts, closed once the check passes again.
"""
from __future__ import annotations

import functools
import hashlib
import logging

log = logging.getLogger(__name__)

BYPASS_TYPE = "bypassed"
_BYPASS_ACTION = "review_bypass"
_BYPASS_PREFIX = "reassert-bypass-"
STATE_TYPE = "state_unreadable"
_STATE_ACTION = "repair_local_state"
_STATE_PREFIX = "state-unreadable-"
_STATE_RESOURCE = "~/.glorfindel"
UNVERIFIED_TYPE = "unverified"
_UNVERIFIED_ACTION = "review_unverified"
_UNVERIFIED_PREFIX = "reassert-unverified-"


def same_sid(a, b) -> bool:
    """One card of the reassertion, whatever the case of its id: the VM's name is part of it,
    and Azure's names are case-insensitive — the state of a VM taken up again by its lowercase
    id (Log Analytics' `_ResourceId`) names it so. Read exactly, a card said under the
    canonical name was neither found nor closed: said again at every pass, or put back after
    it was said, its text folded into a card that said something else (I3C, #436). The ids
    are written in lowercase now, whole — the IP too: an IPv6 in capitals (`2001:DB8::9`), read
    against the store's ids in lowercase, was never its own card (I3C, review); a card of an
    older one is still found."""
    return (a or "").lower() == (b or "").lower()


def _digest(parts) -> str:
    return hashlib.sha1("|".join(sorted(parts)).lower().encode()).hexdigest()[:8]


def _allow_key(f: dict) -> str:
    """One allow before our deny, as a change is told by: where, which, how."""
    return "/".join(str(f.get(k) or "") for k in ("nsg", "rule", "priority", "direction", "ports"))


def _describe(found: list[dict]) -> str:
    """As _describe_shadowing, whatever the verification left out of an entry. What a listing gave — a rule's
    name, its NSG, its ports — said as one line of text (`one_line`, ISO12c): never a second line forged in the
    card, never a sequence a terminal obeys."""
    from glorfindel.terminal import one_line
    return ", ".join(f"'{one_line(f.get('rule'))}' (priority {one_line(f.get('priority', '?'))}, "
                     f"{one_line(f.get('direction', '?'))}, ports {one_line(f.get('ports', '*'))}"
                     + (f", {one_line(f['nsg'])}" if f.get("nsg") else "") + ")"
                     for f in found)


def _shape(own: list, perim: list, vm_held: bool) -> str:
    """What a bypass card says, whatever its allows' text (ISO12c): the VM's own deny passed (`own`), the perimeter
    pair passed (`perimeter`), the VM said held by its own rules beside it (`vm-held`). Its id says which allows;
    this, which side they reach — the same allows, the VM's deny moved before or after them, the card said wrong."""
    return "+".join(w for w, on in (("own", own), ("perimeter", perim), ("vm-held", perim and vm_held)) if on)


def _said_shape(cards: list[dict], prefix: str, sid: str) -> str | None:
    """The shape the change's card said: its pending card's, or — acknowledged last (`_last_word`) — its latest
    card's (`said_shape`). None: no such card, or one from before ISO12c, which never wrote it."""
    current = next((e for e in cards if same_sid(e.get("signal_id"), sid)), None)
    if current is not None:
        return current.get("said_shape")
    if not _last_word(prefix, sid):
        return None
    last = next(e for e in reversed(_history()) if (e.get("signal_id") or "").lower().startswith(prefix.lower()))
    return last.get("said_shape")


def _refresh(card_id: str, reason: str, steps: list[str], shape: str) -> None:
    """A pending card's text brought to the state now, its shape beside it: one card, nothing written to Azure."""
    from glorfindel import escalations
    try:
        escalations.refresh(card_id, reason, suggested_steps=steps, said_shape=shape)
    finally:
        new_pass()


_HISTORY: dict[str, list[dict]] = {}    # the reassertion's cards, read once per pass (L2C)


def new_pass() -> None:
    """A pass starts, or the reassertion just wrote a card: its cards are read again."""
    _HISTORY.clear()


def _history() -> list[dict]:
    """The reassertion's cards (its signal ids), in the store's order — read once per pass,
    not once per change acknowledged; by store, as the tests move it. A card closed by the
    operator meanwhile reads as still open: said once more, never silenced."""
    from glorfindel import escalations
    k = str(escalations._STORE)
    if k not in _HISTORY:
        _HISTORY[k] = [e for e in escalations.all_escalations()
                       if (e.get("signal_id") or "").startswith(("reassert-", _STATE_PREFIX))]
    return _HISTORY[k]


def _resolve(card_id: str, note: str) -> None:
    from glorfindel import escalations
    escalations.resolve(card_id, note=note)
    new_pass()


def _record(**card) -> str:
    """A card written — with, in the same write, the closure of those it `replaces` (L1A):
    closed first, a write refused (a full disk) left the change with no card at all. Its id."""
    from glorfindel import escalations
    try:
        return escalations.record(**card)
    finally:
        new_pass()


def _close(replaced: dict[str, str]) -> None:
    """Cards no new card replaces (the change said already, or acknowledged): closed now."""
    for card, note in replaced.items():
        _resolve(card, note=note)


def _last_word(prefix: str, sid: str) -> bool:
    """The operator's word is the last on this change: the latest card of the resource
    (its signal ids start with `prefix`) is `sid`'s, closed by a human — Glorfindel's own
    closures carry a note. A mark alone is never enough (L2Q, L2C): its write fails (a full
    disk) after the card closed or after another change was said, it keeps the former
    change, and once the situation comes back to it, read « said » with no card left."""
    last = next((e for e in reversed(_history()) if (e.get("signal_id") or "").lower().startswith(prefix.lower())),
                None)
    return (last is not None and same_sid(last.get("signal_id"), sid)
            and last.get("status") == "resolved" and not last.get("resolution"))


# Disappearances this process saw open — its mark written after its card —, by (state key,
# ip). Only these are silenced by their mark (L2C, second review): one seen over, its mark
# kept (a full disk), or one from before a restart, is said again — once, then silent.
_EPISODE_OPEN: set[tuple[str, str]] = set()


def episode(key: str, ip: str, over: bool) -> None:
    """Once a drift mark is written after its card: open. Seen over (its rules read back),
    before any write of the pass: no longer — whatever the write of the mark does."""
    (_EPISODE_OPEN.discard if over else _EPISODE_OPEN.add)((key.lower(), ip))
    _NARROWED.pop((key.lower(), ip), None)          # a new card, or over: its own record


# What still holds of what a block's drift card said, once better (L1Q, #363): a rule back,
# the pair still gone. The card said a merged entry's pair and its VM rules gone, it was
# acknowledged; the VM rules back, the episode went on — and the VM rules gone again read
# « not worse than said », in silence. Narrowed at every pass better than the card, pending
# or acknowledged: narrowed only once acknowledged, a drift better while the card waited,
# then acknowledged, then gone again before the next pass, read « not worse » for the whole
# episode (L1Q, second review). Known limit, wanted: under a pending card, a drift that comes
# and goes makes a card at each return — a card too many rather than a disappearance unsaid.
# In memory only, as the episode it narrows: after a restart the disappearance is said again
# anyway (`drift_said`), and no write is refused. An isolation's (its ip "") is the set of what
# its card read gone or unread (`iso_said`, `iso_worse`, INV10).
_NARROWED: dict[tuple[str, str], dict | frozenset] = {}


def drift_baseline(key: str, ip: str, said):
    """What a block's drift is compared with to tell a worse one: what still holds of its card."""
    return _NARROWED.get((key.lower(), ip), said)


def narrow_drift(key: str, ip: str, now: dict) -> None:
    """Not worse than the card: what holds now is the new baseline, the card pending or not."""
    _NARROWED[(key.lower(), ip)] = now


def _iso_gone(v: dict) -> set[str]:
    """What an isolation's check reads gone: its NICs no deny of ours covers, its rules missing."""
    return {str(x) for f in ("uncovered_nics", "missing_rules", "held_missing") for x in v.get(f) or []}


def iso_said(key: str, v: dict) -> None:
    """An isolation's drift card marked: what it read gone, or could not read, is what it said (INV10).
    In memory, as the episode it belongs to (`episode`, which clears it): after a restart, said again."""
    _NARROWED[(key.lower(), "")] = frozenset(_iso_gone(v) | {str(x) for x in v.get("unreadable_nics") or []})


def iso_worse(key: str, v: dict) -> bool:
    """An isolation's episode open: worse than what still holds of its card — a NIC or a rule read gone that the
    card neither said gone nor could read, or that was read back since. And what holds now narrows it, before
    any write of the pass, worse or not (the block's L1Q, `drift_meet`): one NIC of a VM held back (its rules
    put back) while another stayed gone (our quarantine NSG read altered) left the episode open, the card
    acknowledged — and the first NIC's rules gone again read « said », in silence (L1, INV10, the 0.8.2 gate's
    machine). No record (a card from before this process, or marked by an older version): as before."""
    k = (key.lower(), "")
    said = _NARROWED.get(k)
    if not isinstance(said, frozenset):
        return False
    gone = _iso_gone(v)
    _NARROWED[k] = said & (gone | {str(x) for x in v.get("unreadable_nics") or []})
    return bool(gone - said)


def drift_meet(said, now: dict):
    """What holds both in what was said and now — the better of each: what got better since is
    the baseline before the card is written. Its write refused (a full disk), the improvement is
    kept all the same: a return to what the card said reads worse, and is said (L1, the nightly
    machine after SEC13). No record (an older entry): unchanged."""
    if not isinstance(said, dict):
        return said
    return {"gone": sorted(set(said.get("gone") or []) & set(now["gone"])),
            "held": sorted(set(said.get("held") or []) & set(now["held"])),
            "open": sorted(set(said.get("open") or []) & set(now["open"])),
            "unsure": sorted(set(said.get("unsure") or []) & set(now["unsure"])),
            "blocked": bool(said.get("blocked")) or now["blocked"],
            "rules": {k: (now.get("rules") or {}).get(k) or (said.get("rules") or {}).get(k)       # there in either
                      for k in {**(said.get("rules") or {}), **(now.get("rules") or {})}},
            # Gone by NSG in both (INV3): one record missing, none — as before.
            **({"gone_at": sorted(set(said["gone_at"]) & set(now["gone_at"]))}
               if "gone_at" in said and "gone_at" in now else {})}


def unrecorded(vm: str, exc: Exception, ip: str = "") -> dict:
    """A VM's local state not written during the pass (a full disk): the pass goes on with
    the others, and says it — logged and in the pass's report, which the watch prints."""
    what = f"the block of {ip} on {vm}" if ip else f"the isolation of {vm}"
    detail = (f"Local state not written ({exc}): {what} could not record what the pass saw. "
              "A disappearance may be said again at the next pass, or a mark (already said, bypassed) "
              "stay until the write passes again; free the disk of ~/.glorfindel.")
    log.warning("reassert: %s", detail)
    return {"kind": "block" if ip else "isolation", "vm": vm, **({"ip": ip} if ip else {}),
            "outcome": "failed", "detail": detail}


def drift_over(key: str, ip: str = "") -> None:
    """Its rules back, an allow of someone else's passing them (said on its own card): the
    disappearance is over — the next one said, whether the mark goes or its write is refused.
    Only a hold ended it: a block put back under an allow kept the episode for ever."""
    from glorfindel.actions import _load_isolation_state, _save_isolation_state, _update_block_entry
    episode(key, ip, over=True)
    if ip:
        _update_block_entry(key, ip, drift_alerted_at=None)
    else:
        state = _load_isolation_state(key)
        if state is not None:
            state.pop("drift_alerted_at", None)
            _save_isolation_state(key, state)


def drift_said(key: str, ip: str, sid: str) -> bool:
    """A disappearance whose mark stands is already said only if this process saw it open
    (not seen over since, nor from before a restart), and the latest card of its alert
    (`sid`, exact) is pending or closed by the operator — `_alert`'s closures carry a note.
    Read on the mark alone, acknowledged once and held again with the mark kept, the VM's
    next disappearance went unsaid; after a restart, the memory empty, too (L2C, review 2)."""
    if (key.lower(), ip) not in _EPISODE_OPEN:
        return False
    last = next((e for e in reversed(_history()) if same_sid(e.get("signal_id"), sid)), None)
    return last is not None and (last.get("status") == "pending" or not last.get("resolution"))


def _bypassing(verification: dict, ip: str) -> list[dict] | None:
    """The allows that pass before our deny, [] when it holds, None when that wasn't read
    (unknown; rules missing with nothing read bypassed: the drift card's alone). Rules
    missing beside a bypass read (L1C) give the list: both cards. A perimeter pair on an NSG off its
    subnet, nothing else gone nor passed (RSM3, #1057): [] — « contourné » supposes the hold intact; a
    card of it said before the NSG was taken off closes.
    A merged entry's perimeter pair bypassed (`perimeter_bypassed`, ISO12, R-B18): its allows join the card,
    whatever the VM's own block reads — `True` too, the VM held by its own rules, the subnet's other VMs reached.
    Under a check that concluded nothing (`None`), left as before."""
    found = _own_bypassing(verification, ip)
    perim = _perimeter_bypassing(verification, ip)
    if not perim:
        return found
    return (found or []) + [f for f in perim if f not in (found or [])]


def _perimeter_bypassing(verification: dict, ip: str) -> list[dict]:
    """A merged entry's perimeter pair: the allows before it (`perimeter_bypassed`, ISO12), [] else — and under
    a check that concluded nothing (`None`), as before ISO12."""
    if not ip or verification.get("verified") is None:
        return []
    return [f for f in verification.get("perimeter_bypassed") or [] if isinstance(f, dict)]


def _perimeter_unknown(verification: dict, ip: str) -> bool:
    """A merged entry's perimeter pair neither bypassed for sure nor held: its order, the subnet's ranges or its
    `-out` priority unread (`perimeter_precedence_unknown`, ISO12c). That side is unknown, as under `verified:
    None`: a card that waits is neither closed (« holds again »: a 429 on the subnet's ranges said held) nor
    stripped of the perimeter it said — and no card is made of an unknown (r1)."""
    return bool(ip and verification.get("perimeter_precedence_unknown")
                and not _perimeter_bypassing(verification, ip))


def _says_both(card: dict) -> bool:
    """A bypass card that said the VM reached and the perimeter bypassed (its `said_shape`): kept as it is while
    the perimeter is unknown and the VM still reached — its VM's side said, its perimeter never dropped on a 429.
    A card that said the VM held is brought to the VM's state as before (never « stays blocked », the VM reached)."""
    return {"own", "perimeter"} <= set((card.get("said_shape") or "").split("+"))


def _own_bypassing(verification: dict, ip: str) -> list[dict] | None:
    """The block's (or the isolation's) own deny: the allows before it, [] when it holds, None unknown."""
    if verification.get("verified") is True or (verification.get("perimeter_off") and not (
            verification.get("missing_rules") or verification.get("shadowed_by"))):
        return []
    found = verification.get("shadowed_by") if verification.get("verified") is False else None
    if not found or not isinstance(found, list):
        return None
    found = [f for f in found if isinstance(f, dict)]
    # A block: what lets the threat through (verify_block_ip's bypass); the rest is exposure.
    return [f for f in found if f.get("threat_port_open", True)] if ip else found


def say_bypass(vm: str, rid: str, verification: dict, report: list[dict], ip: str = "", ref: str = "") -> None:
    """The isolation (or, with `ip`, the block) of `vm` read as bypassed: one card, once
    per change — marked `bypass_said` in its state after the card exists (L1F) — never a
    write to Azure. Held again: the card closes, the mark goes. The mark silences a change
    only while its card is pending, or once the operator closed it last (`_last_word`)."""
    from glorfindel import escalations
    from glorfindel.actions import (
        _load_block_entries, _load_isolation_state, _rid_hash, _save_isolation_state, _update_block_entry,
    )
    found = _bypassing(verification, ip)
    if found is None:
        return
    key = ref or vm
    if ip:
        entry = next((e for e in _load_block_entries(key) if e.get("ip") == ip), None)
        if entry is None:
            return
        mark = entry.get("bypass_said")

        def remember(sid):
            _update_block_entry(key, ip, bypass_said=sid)
    else:
        state = _load_isolation_state(key)
        if state is None:
            return
        mark = state.get("bypass_said")

        def remember(sid):
            fresh = _load_isolation_state(key)
            if fresh is not None:
                if sid is None:
                    fresh.pop("bypass_said", None)
                _save_isolation_state(key, {**fresh, **({"bypass_said": sid} if sid else {})})
    prefix = (f"{_BYPASS_PREFIX}{'block' if ip else 'iso'}-{vm}-{_rid_hash(rid)}" + (f"-{ip}" if ip else "")).lower()
    cards = [e for e in escalations.pending() if (e.get("signal_id") or "").lower().rsplit("-", 1)[0] == prefix]
    if _perimeter_unknown(verification, ip) and (not found or any(_says_both(e) for e in cards)):
        return      # the perimeter's side unknown: the card that waits, as it was (ISO12c, r1)
    if not found:
        for e in cards:
            _resolve(e["id"], note="No longer bypassed: Glorfindel's deny holds again.")
        if mark:
            remember(None)
        return
    sid = f"{prefix}-{_digest(_allow_key(f) for f in found)}"
    stale = [e for e in cards if not same_sid(e.get("signal_id"), sid)]
    from glorfindel.terminal import one_line
    what = f"The block of {one_line(ip)} on {one_line(vm)}" if ip else f"The isolation of {one_line(vm)}"
    # Each read on its own side, never `found` cut in two (ISO12, c1): one allow before the VM's deny and the pair,
    # both on the subnet's NSG, is in both — the VM said reached, the perimeter said bypassed.
    perim = _perimeter_bypassing(verification, ip)
    own = _own_bypassing(verification, ip) or []
    reason = ((f"{what} is bypassed: {_describe(own)} passes before "
               "Glorfindel's deny (the NSG of the NIC or of the subnet). " if own else "")
              + (f"The perimeter block of {one_line(ip)} on "
                 f"{one_line(verification.get('perimeter_nsg') or 'the subnet NSG')} is "
                 f"bypassed: {_describe(perim)} passes before Glorfindel's subnet deny — the other VMs of the subnet "
                 "are reached" + (f"; {one_line(vm)} itself stays blocked by its own rules"
                                  if verification.get("verified") is True else "") + ". " if perim else "")
              + "Putting the rules back changes nothing; Glorfindel never removes a third party's rule.")
    steps = [f"Read {', '.join(sorted({one_line(f.get('nsg') or '?') for f in found}))}: who placed "
             f"{', '.join(sorted({one_line(f.get('rule')) for f in found}))} (activity log), and why.",
             "If it has no reason to be: remove it, or give it a priority above 999 "
             "(Glorfindel takes 100–999); the card closes at the next pass.",
             "Else: lift the isolation or the block, or isolate otherwise."]
    shape = _shape(own, perim, verification.get("verified") is True)
    current = next((e for e in cards if same_sid(e.get("signal_id"), sid)), None)
    # Said already — pending, or acknowledged (L2C) — and still what it says (ISO12c): the same allows, the VM's
    # deny moved before or after them, its card said the state before. A card from before ISO12c (no shape): its
    # text brought to the state, pending; acknowledged, left as the operator left it — never said at every pass.
    was = _said_shape(cards, f"{prefix}-", sid)
    if same_sid(mark, sid) and not stale and (cards or _last_word(f"{prefix}-", sid)) and was in (shape, None):
        if was is None and current is not None:
            _refresh(current["id"], reason, steps, shape)
        return
    # Closed in the write of the new card, never before it (L1A): refused, the former still waits.
    replaced = {e["id"]: "Bypass changed: a new card says it." for e in stale}
    if current is None:
        card = _record(signal_id=sid, resource_id=rid, action=_BYPASS_ACTION, escalation_type=BYPASS_TYPE,
                       reason=reason, severity="high", suggested_steps=steps,
                       action_params={"ip": ip} if ip else None, replaces=replaced)
        _refresh(card, reason, steps, shape)    # its shape beside it; refused, said once more (`was` None)
    else:
        _close(replaced)                        # its card waits already: the others close
        if current.get("said_shape") != shape or current.get("reason") != reason:
            _refresh(current["id"], reason, steps, shape)   # one card, its text the state now
    remember(sid)
    report.append({"kind": "block" if ip else "isolation", "vm": vm, **({"ip": ip} if ip else {}),
                   "outcome": "bypassed", "detail": reason})


# The checks that raised and were said by this process, by signal id (SEC13, V-16): a card
# the operator closed silences its failure only while this process saw that failure open —
# the check passed since, or a restart, and the next failure is said, once (as a drift, L2C).
_UNVERIFIED_OPEN: set[str] = set()


def _card_write_may_fail(fn):
    """The `unverified` card's writes on a full disk (an OSError): logged, said again at the next
    pass — never raised into the pass, where it cut a block's or an isolation's own (its drift
    not said, nor put back: L1, the nightly machine after SEC13)."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except OSError as exc:
            log.warning("reassert: “unverified” card not written (%s) — said again at the next pass", exc)
            new_pass()
    return wrapper


def _unverified_id(vm: str, rid: str, ip: str = "") -> str:
    from glorfindel.actions import _rid_hash
    return (f"{_UNVERIFIED_PREFIX}{'block' if ip else 'iso'}-{vm}-{_rid_hash(rid)}" + (f"-{ip}" if ip else "")).lower()


def _perimeter_said_unverified(verification: dict | None, ip: str) -> str:
    """The sentence a block's « unverified » card adds when its check concluded nothing for the VM (`verified:
    None`) but read for sure that the merged entry's perimeter pair is bypassed (`perimeter_bypassed`, ISO12b,
    Q16 A, 07/12): the other VMs of the subnet reached, said on the card that exists — no card more, nothing
    written. Only a certain bypass: a « may be » (`perimeter_precedence_unknown`) adds nothing; "" else."""
    from glorfindel.terminal import one_line
    if not ip or not verification or verification.get("verified") is not None:
        return ""
    if not any(isinstance(f, dict) for f in verification.get("perimeter_bypassed") or []):
        return ""
    return (f" The perimeter pair on {one_line(verification.get('perimeter_nsg') or 'the subnet NSG')} is "
            "bypassed: the other VMs of the subnet are reached.")


def _group_said_unverified(verification: dict | None, ip: str, rid: str) -> str:
    """The sentence a block's « unverified » card adds when an allow of an application security group precedes the
    perimeter rule on a NIC (`perimeter_group`, N1228b; the error names both): the rules were read, no read right
    is missing — and the VM's own block, as the « uncovered » card advises it, with what it is worth: it ends the doubt
    on a NIC with an NSG of its own; on the subnet's, a customer's allow passes before our priorities. "" else."""
    from glorfindel.vm_command import group_and_name
    group = (verification or {}).get("perimeter_group") or {}
    if not group:
        return ""
    return (f" On {', '.join(sorted(group))} the rules were read: only who is in that group is not known. Block the VM "
            f"too (scope vm): `glorfindel block {ip} {group_and_name(rid)} --scope vm --yes` — it holds on a NIC with an "
            "NSG of its own; on the subnet's NSG alone, that allow may pass before it too: look at the allow itself.")


@_card_write_may_fail
def say_unverified(vm: str, rid: str, exc, report: list[dict], ip: str = "", verification: dict | None = None) -> None:
    """The check of `vm`'s isolation (or, with `ip`, its block) raised — a right removed, the
    API down — or answered « can't tell » (`verified: None`, its error): logged, and said on
    one card while it lasts, not at every pass, its text kept to the last error; closed by
    the operator, silent until the check passes (SEC13, V-16). Nothing is written to Azure:
    what isn't checked is neither put back nor lifted. Its perimeter pair read bypassed for sure
    (`verification`, ISO12b): one sentence more on that card, its text refreshed as it comes or goes."""
    from glorfindel import escalations
    what = f"the block of {ip} on {vm}" if ip else f"the isolation of {vm}"
    log.warning("reassert: %s not checked (%s)", what, exc)
    sid = _unverified_id(vm, rid, ip)
    error = (str(exc).strip().splitlines() or [type(exc).__name__])[0][:300]
    behind = _group_said_unverified(verification, ip, rid)
    perimeter = _perimeter_said_unverified(verification, ip) + behind
    cards = [e for e in _history() if same_sid(e.get("signal_id"), sid)]       # this card's, any case
    waiting = next((e for e in cards if e.get("status") == "pending"), None)
    if waiting is not None:                     # said: its text kept to the last error
        if not _same_error(waiting.get("unverified_last", error), error):
            first = waiting.get("unverified_first") or waiting["unverified_last"]
            escalations.refresh(waiting["id"], _unverified_reason(what, first, error) + perimeter,
                                unverified_last=error, unverified_perimeter=perimeter)
            new_pass()
        elif (waiting.get("unverified_perimeter") or "") != perimeter:     # the perimeter alone came or went (ISO12b)
            kept = waiting.get("unverified_last", error)
            escalations.refresh(waiting["id"], _unverified_reason(what, waiting.get("unverified_first") or kept, kept)
                                + perimeter, unverified_perimeter=perimeter)
            new_pass()
        return
    last = cards[-1] if cards else None
    if sid in _UNVERIFIED_OPEN and last is not None and last.get("status") == "resolved" and not last.get("resolution"):
        return                                  # acknowledged by the operator, still failing
    reason = _unverified_reason(what, error, error) + perimeter
    steps = ["Read the error: a read right taken from Glorfindel's identity (the NSG, the NIC, "
             "the subnet), an API unavailable, a resource deleted.",
             "The card closes by itself when the check passes again; acknowledged, it comes back only at "
             "the next failure."]
    if behind:
        steps.insert(0, "Look up who is in the application security group named above (its NICs, in Azure): a NIC of "
                        f"{vm} in it, the allow lets the IP through.")
    card = escalations.record(signal_id=sid, resource_id=rid, action=_UNVERIFIED_ACTION,
                              escalation_type=UNVERIFIED_TYPE, reason=reason, severity="high",
                              suggested_steps=steps, action_params={"ip": ip} if ip else None)
    escalations.refresh(card, reason, unverified_first=error, unverified_last=error, unverified_perimeter=perimeter)
    new_pass()
    _UNVERIFIED_OPEN.add(sid)
    report.append({"kind": "block" if ip else "isolation", "vm": vm, **({"ip": ip} if ip else {}),
                   "outcome": "unverified", "detail": reason})


def _unverified_reason(what: str, first: str, last: str) -> str:
    said = f"({last})" if first == last else f"(first error: {first}; last: {last})"
    of = f"of {what}"     # « of the block »: English needs no « du blocage » (RSM3)
    return (f"The check {of} fails {said}: while it fails, the reassertion does not know "
            "whether it still holds — nothing is put back nor lifted.")


@_card_write_may_fail
def unverified_over(vm: str, rid: str, ip: str = "") -> None:
    """The check passed: its card closes, with a note — the next failure is a new card."""
    sid = _unverified_id(vm, rid, ip)
    _UNVERIFIED_OPEN.discard(sid)
    for e in _history():
        if same_sid(e.get("signal_id"), sid) and e.get("status") == "pending":
            _resolve(e["id"], note="The check passes again.")


@_card_write_may_fail
def unverified_released() -> None:
    """A card whose isolation or block is no longer recorded (released, unblocked) closes —
    not while a state can't be read: what it holds is unknown (SEC4b)."""
    from glorfindel.actions import active_blocks, active_isolations, unreadable_states
    if unreadable_states():
        return
    held = {_unverified_id(e["vm_name"], e["resource_id"]) for e in active_isolations() if e.get("resource_id")}
    held |= {_unverified_id(e["vm_name"], e["resource_id"], e["ip"]) for e in active_blocks()
             if e.get("resource_id") and e.get("ip")}
    for e in _history():
        sid = (e.get("signal_id") or "").lower()
        if sid.startswith(_UNVERIFIED_PREFIX) and e.get("status") == "pending" and sid not in held:
            _UNVERIFIED_OPEN.discard(sid)
            _resolve(e["id"], note="No isolation nor block recorded left to check.")


LEFT_TYPE = "rule_left"
_LEFT_ACTION = "review_left_rule"
_LEFT_PREFIX = "reassert-left-"


def say_left(vm: str, rid: str, ip: str, entry: dict, report: list[dict], ref: str = "") -> None:
    """A rule of this block left as it was by the block that wrote it (I4A): someone
    turned it into an allow, and it aims at an address that is no longer the VM's —
    another VM's now, or nobody knows. Rewritten, it changed that VM's flows; taken off,
    too. Said on one card per set of such rules, once (`left_said`, after the card),
    never a write; another set closes the former card, with a note (L2C)."""
    from glorfindel import escalations
    from glorfindel.actions import _rid_hash, _update_block_entry
    left = [x for p in entry.get("placements") or [] for x in p.get("left") or [] if isinstance(x, dict)]
    if not left:
        return
    prefix = f"{_LEFT_PREFIX}{vm}-{_rid_hash(rid)}-{ip}-".lower()
    sid = prefix + _digest(f"{x.get('nsg')}/{x.get('rule')}" for x in left)
    cards = [e for e in escalations.pending() if (e.get("signal_id") or "").lower().startswith(prefix)]
    stale = [e for e in cards if not same_sid(e.get("signal_id"), sid)]
    if same_sid(entry.get("left_said"), sid) and not stale and (cards or _last_word(prefix, sid)):
        return                                  # said: pending, or acknowledged (L2C)
    # Another set: the store folded its card into this one, which kept naming the former rules
    # (L2C). Closed in the write of the new card, never before it (L1A).
    replaced = {e["id"]: "Other rules left: a new card says them." for e in stale}
    what = "; ".join(f"{x.get('rule')} ({x.get('nsg')}), "
                      + (f"ours, aims at {x.get('to')} and could not be removed ({x.get('on')})"
                         if x.get("kind") == "drop_failed" else
                         f"our deny, aims at {x.get('to')}, passes before {x.get('on')} and its replacement after: "
                         f"removing it would open {vm}" + (f"; it also covers {x['also']}" if x.get("also") else "")
                         if x.get("kind") == "before_allow" else
                         ("our deny, which a rule in our name, turned, waits behind, "
                          if x.get("kind") == "deny" else "turned into an allow by a third party, ")
                         + f"aims at {x.get('to')}, which belongs to {x.get('on')}") for x in left)
    reason = (f"The block of {ip} on {vm} left as they were rules in its name that aim at an address "
              f"that is no longer {vm}'s: {what}. Rewriting or removing them would change the flows of that "
              f"other VM; the block of {vm} is placed under a second name.")
    steps = [f"Read {', '.join(sorted({str(x.get('nsg')) for x in left}))}: who turned "
             f"{', '.join(sorted({str(x.get('rule')) for x in left}))} (activity log), and why.",
             "If it is no longer wanted: remove it by hand (az network nsg rule delete); "
             "if it is, replace it with a rule of the customer's, outside Glorfindel's name."]
    if not any(same_sid(e.get("signal_id"), sid) for e in cards):
        _record(signal_id=sid, resource_id=rid, action=_LEFT_ACTION, escalation_type=LEFT_TYPE,
                reason=reason, severity="medium", suggested_steps=steps, action_params={"ip": ip},
                replaces=replaced)
    else:
        _close(replaced)
    _update_block_entry(ref or vm, ip, left_said=sid)
    report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "escalated", "detail": reason})


def _alerts_path():
    """Beside the isolation states (~/.glorfindel/state_alerts.json): which set of
    unreadable state files was said."""
    from glorfindel import actions
    return actions._ISOLATION_STATE_DIR.parent / "state_alerts.json"


def _load_alerts() -> dict:
    import json
    try:
        data = json.loads(_alerts_path().read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_alerts(alerts: dict) -> None:
    import json
    from glorfindel import actions
    try:
        actions._atomic_write_text(_alerts_path(), json.dumps(alerts, sort_keys=True))
    except Exception as exc:                  # said again at the next pass: noisier, not silent
        log.warning("reassert: unreadable-state alert not recorded (%s)", exc)


def say_unreadable_states(report: list[dict]) -> None:
    """The local state files that can't be read, said on one card per set of files (once,
    acknowledged or not, while that set stands); closed once every file reads again. The
    record (state_alerts.json) alone never silences a set (L2C): its write may have failed."""
    from glorfindel import escalations
    from glorfindel import actions
    from glorfindel.actions import unreadable_states
    files = unreadable_states()
    sid = f"{_STATE_PREFIX}{_digest(files)}" if files else ""
    alerts = _load_alerts()
    cards = [e for e in escalations.pending() if (e.get("signal_id") or "").startswith(_STATE_PREFIX)]
    replaced = {e["id"]: "Local state readable again, or other files unreadable." for e in cards
                if e.get("signal_id") != sid}
    said = any(e.get("signal_id") == sid for e in cards)
    quiet = alerts.get("unreadable_states") == sid and (said or _last_word(_STATE_PREFIX, sid))
    if not files or said or quiet:
        _close(replaced)                        # no new card: the others close now
    if not files:
        if alerts.pop("unreadable_states", None) is not None:
            _save_alerts(alerts)
        return
    if quiet:
        return                                  # said: pending, or acknowledged (L2C)
    more = f" (+{len(files) - 5})" if len(files) > 5 else ""
    # What waits depends on which: a block file stops the orphan sweep only; an isolation
    # file, the release, the reset and verify_release of a NIC in quarantine or bare too.
    isolations = any(f.startswith(f"{actions._ISOLATION_STATE_DIR.name}/") for f in files)
    reason = (f"Local state unreadable: {', '.join(files[:5])}{more} — what it holds is unknown. "
              "While it is, the reassertion does not check it and no orphan rule is "
              "removed" + ("; the release, the reset and the check of a NIC in quarantine or "
                           "without an NSG stop: nothing is removed nor said released on an unknown. "
                           "An isolation goes ahead all the same (its unknown original is not written)"
                           if isolations else "") + ".")
    aside = [f for f in files if f.startswith((f"{actions._ISOLATION_STATE_DIR.name}/{actions.ASIDE_DIR}/",
                                               f"{actions._BLOCK_STATE_DIR.name}/{actions.ASIDE_DIR}/"))]
    steps = (["Read these files under ~/.glorfindel/: repair them if they can be recovered "
              "(the form Glorfindel writes).",
              "Else remove them by hand, then run again what was waiting; `glorfindel reset "
              "<group>/<name> --from-azure` reads Azure again for a VM whose state is lost."]
             if len(aside) < len(files) else [])
    if aside:
        # Set aside when its VM's state was written since: never a state again, repaired or not.
        steps.append(f"Set aside ({', '.join(aside[:5])}): a new state of the VM was written "
                     "since. Read it, carry by hand into the current state what it lacks (an original "
                     "NSG, a placement), then remove it — repairing it does not put it back in service.")
    if isolations:
        steps.append("The VMs isolated meanwhile one of whose NICs had no NSG will ask, at their "
                     "release, for the tag glorfindel-orig-<hash> on the quarantine NSG (“original "
                     "unknown” on their NIC).")
    steps.append("The card closes by itself when everything reads again and nothing is set aside.")
    if not said:
        # Another set: its card closed in the write of this one, never before it (L1A).
        _record(signal_id=sid, resource_id=_STATE_RESOURCE, action=_STATE_ACTION,
                escalation_type=STATE_TYPE, reason=reason, severity="high", suggested_steps=steps,
                replaces=replaced)
    alerts["unreadable_states"] = sid
    _save_alerts(alerts)
    report.append({"kind": "state", "vm": "local state", "outcome": "escalated", "detail": reason})


# The words of a check that could not conclude, as reassert.py writes them (ENG1c): in English now, in
# French on the cards filed before — kept as `unverified_last`, read back by `say_unverified` to tell a new
# error. The same error in either language: a card is never refreshed for its translation alone.
INCONCLUSIVE = ("check inconclusive", "vérification non concluante")


def _same_error(said: str, now: str) -> bool:
    """`said`, the card's last error, is `now`'s — or both are the inconclusive check, in either language."""
    return said == now or {said, now} <= set(INCONCLUSIVE)
