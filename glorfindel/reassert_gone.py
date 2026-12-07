"""What the reassertion says of what is no longer there (RSM3, #1036, #1057; docs/design/reaffirmation.md
§3.5, §3.6, E7, E8): a VM deleted (Q6), and a perimeter pair on an NSG that no longer governs its subnet.
Neither is written to: nothing of a VM gone can be read nor put back, and the NSG the customer took off
the subnet is theirs (I2) — nor is the pair put on another one without the operator's decision.

- **A VM deleted** (Q6, Jonathan's decision of 21/11): its own card, « la VM n'existe plus », with the
  command that lifts its isolation or its block (the lift of a VM gone exists, I7S), closed at the lift.
  The card « non vérifiée » (« (ResourceNotFound) … ») and « le reposer a échoué : (ResourceNotFound) »
  said it in covered words, and the pass tried to write for it. Read gone only on the VM's own 404
  (`vm_gone`), and only where the check could not conclude or read rules gone: never on a guess (A0).
- **A perimeter pair on an NSG off the VM's subnet** (E7): gone for where it lies (§2.3: « bypassed »
  supposes the hold intact). Said on a card of the block — the NSG taken off, the subnet no longer
  covered by it —, once per NSG, its own mark (`perimeter_off_said`, as « never covered »'s
  `uncovered_said`), written after the card (L1F); closed once that NSG is read on the subnet again.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)

GONE_TYPE = "vm_gone"
OFF_TYPE = "perimeter_off"
_GONE_ACTION = "review_gone_vm"
_GONE_PREFIX = "reassert-gone-"
_OFF_PREFIX = "reassert-off-"
LIFTED = "Lifted: nothing recorded any more for this VM."     # a card closed at the lift (here, `reassert_skipped`)


def _gone_id(vm: str, rid: str, ip: str = "") -> str:
    from glorfindel.actions import _rid_hash
    return (f"{_GONE_PREFIX}{'block' if ip else 'iso'}-{vm}-{_rid_hash(rid)}" + (f"-{ip}" if ip else "")).lower()


def _off_id(vm: str, rid: str, ip: str) -> str:
    from glorfindel.actions import _rid_hash
    return f"{_OFF_PREFIX}{vm}-{_rid_hash(rid)}-{ip}".lower()


def _is_gone(connector, rid: str) -> bool:
    """The VM read gone by its own 404 — a provider that can't tell (None), or a stand-in, never."""
    try:
        return getattr(connector, "vm_gone", lambda _rid: None)(rid) is True
    except Exception:
        return False


GONE = {"verified": None, "method": "vm_gone", "vm_gone": True, "error": "the VM no longer exists"}


def _pair_not_home(verification: dict) -> bool:
    """The entry's perimeter pair is not read where its entry puts it: on an NSG off the subnet
    (`perimeter_off`), or unread there — its listing, its NICs or their subnet (`pair_unread`,
    `nics_unread`, A0). No put-back of the pair then, in either time (RSM3 and its review)."""
    return bool(verification.get("perimeter_off") or verification.get("pair_unread")
                or verification.get("nics_unread"))


class PairUnread(RuntimeError):
    """A put-back of the pair refused for want of a read of where it would land — not a decision to make:
    deferred, never spent (RSM3's second review)."""


def withheld(b: dict, said: dict, pair: dict | None) -> bool:
    """The entry's perimeter pair to put back, held back this pass for want of a read alone — its NICs, their
    subnet or its listing unread (`pair_unread`, `nics_unread`), or the first time's write refused unread
    (`PairUnread`, `pair["deferred"]`) — never on an NSG off the subnet (`perimeter_off`: a decision). Its
    put-back is then deferred, not spent: spent (`reasserted_at`), a 429 that passed lost it for good — the
    VM's rules put back, the pair never, and the next pass said « une deuxième fois » of a pair never put
    back, the subnet's other VMs reached (RSM3's second review). Only when something of the pair is to put back
    — never a pair read whole on its NSG (`pair_whole`) — and only once: a put-back spent (`reasserted_at`), the
    deferred one tried (`pair_only`), never deferred again here (RSM3's third review: the VM's rules put back at
    each pass, against the customer's Terraform) — refused unread again, it stays deferred by `deferred_again`,
    the VM's rules never written meanwhile (RSM6)."""
    return (b.get("scoped") is False and not said.get("perimeter_off") and not said.get("pair_whole")
            and not b.get("reasserted_at") and not (pair or {}).get("pair_only") and bool(
                said.get("pair_unread") or said.get("nics_unread") or (pair or {}).get("deferred")))


def defer_marks(b: dict, deferred: bool, now: str) -> dict:
    """The entry's fields once its rules are written again — or, deferred, once every write failed (RSM6): the
    VM's put-back spent (`reasserted_at`, as ever) where something was written, its pair deferred
    (`pair_deferred`: the first time puts it back once, once it reads); not deferred, the mark goes (RSM3's third
    review)."""
    return {"pair_deferred": now} if deferred else {"pair_deferred": None}


def pair_alone(pair: dict | None) -> bool:
    """The pair deferred, put back now by the first time, ALONE: the VM's rules spent before it (`pair_only`,
    RSM3's third review). Deferred by a put-back where nothing was written (`unspent`, RSM6), nothing was
    spent: the VM's rules, a merged entry's, are written with it — once, as any put-back."""
    return bool((pair or {}).get("pair_only") and not (pair or {}).get("unspent"))


def deferred_again(pair: dict | None) -> bool:
    """The pair deferred, tried by the first time, refused again for want of a read (`PairUnread`): still
    deferred — one read a pass, nothing written while where it would land is unknown, put back once the read
    passes, the VM's rules never written again meanwhile (`pair_only`) (Jonathan's decision, 27/11, RSM6)."""
    return bool((pair or {}).get("deferred") and (pair or {}).get("pair_only"))


def refresh_deferred(sid: str, reason: str, b: dict) -> bool:
    """The card of a pair deferred again, nothing written: the pending card of its block brought up to what it
    says now (`escalations.refresh`: the same card, never a new one a pass). None pending: acknowledged — its
    drift said (`drift_alerted_at`), left so —, or never said: False, a new card is written."""
    from glorfindel import escalations
    from glorfindel.reassert_cards import new_pass, same_sid
    for e in escalations.pending():
        if same_sid(e.get("signal_id"), sid):
            escalations.refresh(e["id"], reason)
            new_pass()
            return True
    return bool(b.get("drift_alerted_at"))


def _sentence(text: str) -> str:
    """`text` ended by its full stop: « — rien n'est posé Sa règle … » read as one sentence (RSM6)."""
    text = text.rstrip()
    return text if text.endswith((".", "!", "?")) else f"{text}."


def deferred_said(reason: str, deferred: bool, pair: dict | None = None) -> str:
    """The card of a put-back whose pair was held back for want of a read: said so, and that it comes, once, at
    the first pass the read allows — written or not, the pair deferred (RSM6) —; the VM's rules, rewritten once,
    are not again. The pair deferred put back alone (`pair_alone`): « sa règle de périmètre », never « ses
    règles réécrites une fois » of rules this pass did not write (RSM3's third review). Refused unread again
    (`deferred_again`), still deferred: said so again. Not deferred, the card ends with its full stop."""
    if pair_alone(pair) and not deferred:
        return reason.replace("its rules rewritten once",
                              "its perimeter rule put back once, deferred for want of a read", 1)
    if not deferred:
        return _sentence(reason)
    note = ("Its perimeter rule was not put back, for want of a read of where it lies: it will be, "
            "once, at the next pass if the read allows it, else at the first that allows it, on its "
            "own NSG only.")
    head = " Glorfindel does not rewrite them again: "
    return reason.replace(head, f" {note}{head}", 1) if head in reason else f"{_sentence(reason)} {note}"


def refused_elsewhere(connector, b: dict, scope: str) -> None:
    """A put-back of a perimeter pair never lands on an NSG other than the one its entry records
    (`b["nsg"]`): the provider asked which NSG the VM's subnet carries now (`perimeter_nsg_now`), another
    one, none, or unread — RAISES, said by the card of the put-back (« refusé »). Defence in depth behind
    `_pair_not_home` (the review of RSM3): the write itself reads the subnet's NSG of the moment. A
    provider that can't say — the interface's default kept, or a test double: asked nothing, as before. Read
    as a hook of the interface, on the class (`provided(…, on_class=True)`, CTR5b): a `MagicMock` that answers
    every name is no provider that says another NSG."""
    if scope != "subnet" or b.get("scoped") is not False:
        return
    from glorfindel.providers.interface import provided
    read = provided(connector, "perimeter_nsg_now", on_class=True)
    if read is None:
        return
    recorded = str(b.get("nsg") or "")
    try:
        now = read(b.get("resource_id") or "")
    except Exception as exc:
        raise PairUnread(f"refused: the subnet's NSG cannot be read ({exc}) — nothing is placed") from exc
    if (now or "").lower() != recorded.lower():
        raise RuntimeError(f"refused: the subnet carries {now or 'no NSG'}, the entry records {recorded} — "
                           "Glorfindel does not place the perimeter on another NSG without a decision")


def checked(connector, rid: str, check) -> dict:
    """The check of an isolation or a block, or, its VM gone, what says so (`vm_gone`): asked only where
    the check raised, could not conclude, or concluded without reading the VM's NICs (`nics_unread`) —
    where the pass would say « non vérifiée », or write for it: its rules gone, a VM deleted was put back,
    « le reposer a échoué : (ResourceNotFound) »; or say what it read on the placements alone: a rule turned
    before the deletion, the VM gone was said « contourné », never gone (the machine's E8, RSM3b). A check
    that read the NICs read the VM: nothing more is asked (the cost of a pass that puts back is one read of
    each, as before)."""
    try:
        verification = check()
    except Exception:
        if _is_gone(connector, rid):
            return dict(GONE)
        raise
    unsure = verification.get("verified") is None or bool(verification.get("nics_unread"))
    if unsure and verification.get("method") != "dry_run" and _is_gone(connector, rid):
        return dict(GONE)
    return verification


def say_vm_gone(vm: str, rid: str, report: list[dict], ip: str = "") -> None:
    """The VM of a recorded isolation (or, with `ip`, block) no longer exists: one card while it is
    recorded — not at every pass, not again once the operator closed it —, closed at the lift
    (`gone_released`). Its card « non vérifiée » closes: this one says why. Nothing is written."""
    from glorfindel import escalations
    from glorfindel.reassert_cards import _history, _record, _resolve, _unverified_id, same_sid
    from glorfindel.vm_command import group_and_name
    sid = _gone_id(vm, rid, ip)
    for e in escalations.pending():
        if same_sid(e.get("signal_id"), _unverified_id(vm, rid, ip)):
            _resolve(e["id"], note="The VM no longer exists: a card says it.")
    last = next((e for e in reversed(_history()) if same_sid(e.get("signal_id"), sid)), None)
    if last is not None and (last.get("status") == "pending" or not last.get("resolution")):
        return                                  # said: pending, or closed by the operator
    target = group_and_name(rid)
    if ip:
        what, lift = (f"the block of {ip}", f"glorfindel unblock {ip} {target} --yes")
        tail = "Lift it: `" + lift + "`; the card closes at the unblock."
    else:
        from glorfindel.human_lift import GONE_SAID, recreated_said
        what, lift = ("its isolation", f"glorfindel release {target} --yes")
        # ISO23b: the lift reads the deletion again — still proven, it opens no probation; ISO23c: a VM created
        # again under the id starts without one only when no suspended probation stays on it
        tail = ("Lift it: `" + lift + f"`; the card closes at the release. {GONE_SAID}: the lift reads the "
                f"deletion again, and {recreated_said(rid)}.")
    reason = (f"{vm} no longer exists on Azure (VM deleted): {what}, which Glorfindel's local state still "
              f"holds, can no longer be checked nor put back — nothing is written. {tail}")
    _record(signal_id=sid, resource_id=rid, action=_GONE_ACTION, escalation_type=GONE_TYPE, reason=reason,
            severity="medium", suggested_steps=[f"Check that the deletion of {vm} is wanted.", f"Lift: {lift}"],
            action_params={"ip": ip} if ip else None)
    log.warning("reassert: %s", reason)
    report.append({"kind": "block" if ip else "isolation", "vm": vm, **({"ip": ip} if ip else {}),
                   "outcome": "escalated", "detail": reason})


def gone_released() -> None:
    """A card of a VM gone whose isolation or block is no longer recorded (lifted) closes — not while a
    state can't be read: what it holds is unknown (SEC4b), as the card « non vérifiée »."""
    from glorfindel.actions import active_blocks, active_isolations, unreadable_states
    from glorfindel.reassert_cards import _history, _resolve
    if unreadable_states():
        return
    held = {_gone_id(e["vm_name"], e["resource_id"]) for e in active_isolations() if e.get("resource_id")}
    held |= {_gone_id(e["vm_name"], e["resource_id"], e["ip"]) for e in active_blocks()
             if e.get("resource_id") and e.get("ip")}
    for e in _history():
        sid = (e.get("signal_id") or "").lower()
        if sid.startswith(_GONE_PREFIX) and e.get("status") == "pending" and sid not in held:
            _resolve(e["id"], note=LIFTED)


def _off_reason(vm: str, ip: str, off: str, target: str, merged: bool, cause: str | None, sn: str) -> str:
    """The words of a pair off its subnet, by its cause (RSM3b), in English (ENG1a): the subnet its entry notes
    (`sn`) no longer carries its NSG — taken off, or another put there: the pair no longer holds for the VMs of
    that subnet, whatever NIC of the VM it still governs elsewhere —, or the VM left that subnet, which still
    carries it: it covers the others there still. An entry of an earlier version notes no subnet: the cause is
    not known, said as the three it may be, and the subnet's other VMs said uncovered only on the first two —
    RSM3's words, as they were."""
    own = ", which has its own block rules, read apart" if merged else ""
    tail = ("Glorfindel does not put it back, neither on that NSG nor on another without a decision. "
            f"Block again: `glorfindel block {ip} {target} --scope subnet --yes`")
    lift = f", or `--scope vm` for the VM alone; `glorfindel unblock {ip} {target} --yes` if this is wanted."
    if cause in ("removed", "replaced"):
        how = (f"its NSG {off} was taken off the subnet {sn} by the customer" if cause == "removed" else
               f"the customer put another NSG than {off} on the subnet {sn}")
        return (f"The perimeter rule of the block of {ip} ({vm}) is gone from the subnet {sn} it protects: {how}. "
                f"That NSG no longer holds it for the VMs of {sn}" + (f"; {vm}{own}" if merged else "")
                + f". Put {off} back on {sn}, or: {tail} (on the NSG {sn} carries today, if any){lift}")
    if cause == "moved":
        return (f"The perimeter rule of the block of {ip} ({vm}) is gone from {vm}{own}: the VM left the subnet "
                f"{sn}, and its NSG {off}, still on {sn}, governs none of its NICs. It still covers the other VMs "
                f"there. {tail} on its subnet of today{lift}")
    return (f"The perimeter rule of the block of {ip} ({vm}) is gone from the subnet of {vm}: its NSG {off} "
            f"governs none of the NICs of {vm} any more — taken off the subnet by the customer, replaced by another, "
            f"or the VM changed subnet. It no longer covers {vm}"
            + (own if merged else "")
            + ". Taken off or replaced, that NSG no longer holds it for the other VMs of the subnet; the VM moved, "
            "it still covers them. Glorfindel does not put it back, neither on that NSG nor on another without a "
            f"decision. Put the NSG back on the subnet, or block again: `glorfindel block {ip} {target} --scope "
            "subnet --yes` (on the NSG the subnet carries today, if any), or `--scope vm` for the VM "
            f"alone; `glorfindel unblock {ip} {target} --yes` if this is wanted.")


def say_perimeter_off(vm: str, rid: str, ip: str, b: dict, v: dict, report: list[dict], ref: str = "") -> None:
    """The entry's perimeter pair read on an NSG that governs none of the VM's NICs (`perimeter_off`): said
    once per NSG on a card of the block — the NSG taken off its subnet, the subnet no longer covered by it,
    the VM's own block (a merged entry) read apart —, never put back (E7). Read on the subnet again (a
    check that concludes, its NICs and its pair read): the card closes, the mark goes."""
    from glorfindel import escalations
    from glorfindel.actions import _update_block_entry
    from glorfindel.reassert_cards import _record, _resolve, same_sid
    from glorfindel.vm_command import group_and_name
    off, mark, sid = v.get("perimeter_off"), b.get("perimeter_off_said"), _off_id(vm, rid, ip)
    if not off:
        # Its card closes once the pair is read at home, mark or none: the block written whole again drops
        # the mark (REL068b) — closed only on the mark, a card said of a pair that holds stayed pending.
        if v.get("verified") is not None and not (v.get("nics_unread") or v.get("pair_unread")):
            note = (f"The NSG {mark} is again the one of the subnet of {vm}." if mark else
                    f"The perimeter rule of the block of {ip} is again on the NSG of the subnet of {vm}.")
            for e in escalations.pending():
                if same_sid(e.get("signal_id"), sid):
                    _resolve(e["id"], note=note)
            if mark:
                _update_block_entry(ref or vm, ip, perimeter_off_said=None)
        return
    if (mark or "").lower() == str(off).lower():
        return                                  # said for this NSG: its card, pending or acknowledged
    target = group_and_name(rid)
    reason = _off_reason(vm, ip, str(off), target, bool(b.get("placements")), v.get("perimeter_cause"),
                         str(b.get("perimeter_subnet") or "").rstrip("/").rsplit("/", 1)[-1])
    # Its own type: a drift card of the same block (`verification_failed`, its VM rules gone too) and this
    # one are two cards — one type, the store folded one into the other, its words lost (`escalations.record`).
    # Closed in the write of the new one, never before it (L1A).
    replaced = {e["id"]: "Replaced: a new card follows it." for e in escalations.pending()
                if same_sid(e.get("signal_id"), sid)}
    _record(signal_id=sid, resource_id=rid, action="block_suspicious_ip", escalation_type=OFF_TYPE,
            reason=reason, severity="high", action_params={"ip": ip}, replaces=replaced,
            suggested_steps=[f"Read the subnet of {vm}: who took {off} off (activity log), and why.",
                             f"Put {off} back on the subnet, or block again: glorfindel block {ip} {target} "
                             "--scope subnet --yes (or --scope vm).",
                             f"Or lift the block: glorfindel unblock {ip} {target} --yes."])
    _update_block_entry(ref or vm, ip, perimeter_off_said=str(off).lower())     # after its card (L1F)
    report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "escalated", "detail": reason})
