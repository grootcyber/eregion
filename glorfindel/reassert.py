"""Reassert active isolations and blocks whose rules disappeared from Azure.

A rule Glorfindel placed can vanish without Glorfindel: a `terraform apply` on an NSG
with inline rules deletes every rule absent from the code, and a person can remove one
in the portal. The local state then says ISOLATED / BLOCKED while nothing is enforced.

Every minute (GLORFINDEL_REASSERT_INTERVAL_S) the watch re-reads Azure for every
recorded isolation and block — Glorfindel must know the real state at time T, and only
the few isolated/blocked VMs are read. A check that holds records `verified_at`.
- rules all present → nothing to do;
- rules missing, first time → put them back once (outside `human_only`) and alert;
- rules missing again after that → alert only. Two removals look deliberate (a person,
  or a pipeline that will keep deleting them): Glorfindel does not fight it.

Only MISSING rules are put back. A bypass (an allow before the deny) is said, once per
change, never fixed (reassert_cards, V-16); an unreadable rule list, neither. A check that
raises is said on one card while it lasts, closed once it passes again (SEC13, V-16).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from glorfindel.providers.interface import provided   # a hook read so: never the interface's default (CTR5)
from glorfindel.reassert_gone import (PairUnread, _pair_not_home, checked, defer_marks, deferred_again, deferred_said,
                                      gone_released, pair_alone, refresh_deferred, refused_elsewhere,
                                      say_perimeter_off, say_vm_gone, withheld)
from glorfindel.reassert_cards import (
    drift_baseline, drift_meet, drift_over, drift_said, episode, iso_said, iso_worse, narrow_drift, new_pass, same_sid,
    say_bypass,
    say_left, say_unreadable_states, say_unverified, unrecorded, unverified_over, unverified_released,
)
from glorfindel.reassert_grouped import not_carried_words, pair_spent, pair_words, resume_placing   # BLK2b2
from glorfindel.reassert_perimeters import put_back_perimeters
from glorfindel.response.block_intent import putting_back
from glorfindel import reassert_protected   # ISO9 (R-B06): a block held, its address protected since
from glorfindel.reassert_quarantine import _report_altered_quarantines
from glorfindel.reassert_said import _block_drift, _situation, _worse, behind_a_group, still_said
from glorfindel.response.same_address import same_address_said   # R-A08 said again on the put-back (ISO28)
from glorfindel.vm_command import group_and_name   # a command to copy names its VM so (MSK3b)

log = logging.getLogger(__name__)


def _missing(verification: dict) -> bool:
    """Rules gone: the check fails on them — or holds only thanks to the quarantine while
    the block's own rules are gone (`held_missing`, A0) — or fails on a bypass while some
    are gone too (`held_missing` next to `shadowed_by`: a merged perimeter's pair, I4C)."""
    return (verification.get("verified") is False and bool(
        verification.get("uncovered_nics") or verification.get("missing_rules")
        or verification.get("held_missing"))) or bool(
        verification.get("verified") is True and verification.get("held_missing"))


def _unknown_in_place(verification: dict) -> bool:
    """Its rules read back in place under a precedence unknown (an allow by tag before them, an NSG's order
    unread: `verified: None`, the rules read present, ISO4b). The `None` is about their order, never their
    presence: read « not back », the episode stayed open, and the rules gone again were never said (L1, the
    machine). Nothing gone nor unread beside it, ever: a rule missing is never read in place. The VM's NICs not
    judged beside it (`nics_unread`, `nics_unknown`, kept by the check since ISO4c) are seen and named by its
    error on the « unverified » card, never a reason to keep the episode open: open, a later disappearance would
    go unsaid — the closure no wider, no narrower than before (said again, never silenced).
    A perimeter block alone, its own pair read in place, answers `None` too for a NIC of the VM on another subnet
    whose own perimeter is not known (`perimeter_unread`: an allow by group or by tag before it, or a read that
    failed): the doubt is about that NIC, never this pair. Its episode is over as well: kept open, the pair taken
    off again was said no more (N1228b's review)."""
    if verification.get("verified") is not None:
        return False
    doubt = verification.get("precedence_unknown") or verification.get("perimeter_unread")
    return bool(doubt) and not any(verification.get(k) for k in (
        "missing_rules", "held_missing", "uncovered_nics", "unreadable_rules", "unreadable_nics", "pair_unread"))


def _back_under_doubt(verification: dict) -> bool:
    """Its rules back, not held for sure: an allow passes them (`verified` False, nothing gone), or may."""
    return (verification.get("verified") is False and not _missing(verification)) or _unknown_in_place(verification)


def _alert_id(vm: str, rid: str, ip: str = "") -> str:
    """One card per VM (and IP), keyed by the resource id too: keyed by name, an alert
    about `web` in one group closed the card of its homonym in another, which then stayed
    "already alerted" with no card at all (A0, invariant machine). The name in lowercase:
    Azure's names are case-insensitive, and the state of a VM taken up again by its lowercase
    id (Log Analytics' `_ResourceId`) names it so — the card said under its canonical name was
    neither closed nor read « said », the disappearance said again at every pass (I3C). The
    whole id, the IP too: an IPv6 written `2001:DB8::9` is the same block (I3C, review)."""
    from glorfindel.actions import _rid_hash
    return (f"reassert-{vm}-{_rid_hash(rid)}" + (f"-{ip}" if ip else "")).lower()


def _alert(signal_id: str, refreshed: bool = False, **kwargs) -> None:
    """Record a reassert alert as a NEW card. The escalation store merges a re-fire into
    the pending card of the same action/resource/type and keeps its text: the second
    removal ("no longer isolated, not re-applied") was folded into the first card, which
    still said "re-applied once", and no notification went out (validation, 06/10).
    A card of the former name-only key is replaced too, when it is this VM's — and one said
    under another case of its name (`same_sid`, I3C).

    Replaced in the write of the new card, never before it (L1A, #480): closed first, the new
    card refused (a full disk) left none — the mark kept from before read « said », and a
    pass that could not check the block again said nothing. Refused, the old card still
    waits, and the OSError reaches the pass: the mark is not written (L1F).

    `refreshed`: the card already brought up to date in place (`reassert_gone.refresh_deferred`, RSM6) —
    nothing recorded, no new card a pass."""
    from glorfindel import escalations
    if refreshed:
        return
    rid = (kwargs.get("resource_id") or "").rstrip("/").lower()
    ip = (kwargs.get("action_params") or {}).get("ip", "")
    vm = rid.rsplit("/", 1)[-1]
    legacy = (f"reassert-{vm}" + (f"-{ip}" if ip else "")).lower()      # an IPv6 in capitals too (I3G)
    # Glorfindel's closure, with its note: never read as acknowledged (L2C, review).
    replaced = {e["id"]: "Replaced: a new reassertion alert follows it." for e in escalations.pending()
                if same_sid(e.get("signal_id"), signal_id) or (
                    (e.get("resource_id") or "").rstrip("/").lower() == rid
                    and (e.get("signal_id") or "").lower() == legacy)}
    try:
        escalations.record(signal_id=signal_id, escalation_type="verification_failed", replaces=replaced, **kwargs)
    finally:
        new_pass()


def _who_changed(connector, iso: dict) -> str:   # who wrote its NICs lately, best effort
    nics = {p.get("nic_id") for p in iso.get("placements") or [] if p.get("nic_id")}
    lines = []
    for nic in sorted(nics):
        try:
            lines += connector.recent_changes(nic) or []
        except Exception:
            pass
    return (" Writes observed on the NIC (activity log): " + "; ".join(lines) + ".") if lines else ""


def _mark_alerted(vm: str, now: str) -> None:
    from glorfindel.actions import _load_isolation_state, _save_isolation_state
    state = _load_isolation_state(vm)
    if state is not None:
        _save_isolation_state(vm, {**state, "drift_alerted_at": now})
        episode(vm, "", over=False)


def _mode(autonomy, vm_name: str, ref: str = "") -> str:
    """The EFFECTIVE mode: a VM held by its readiness (L6) gets an alert, not a re-application."""
    try:
        if autonomy is None:
            return "human_only"
        from glorfindel.readiness import effective_mode
        return effective_mode(ref or vm_name, autonomy.resolve(vm_name))[0]
    except Exception:
        return "human_only"


def _perimeters_first(blocks: list[dict]) -> list[dict]:
    """The blocks that hold a perimeter (an entry `scoped: False`, merged or not) before the
    VM blocks, each group in its own order. A perimeter put back covers every VM of its
    subnet: a VM block read before it, its rules rewritten, said « n'est plus bloquée » of
    NICs the perimeter cut off again a moment later in the same pass — a card false once
    the pass ended (L1Qr, seed 6). Read after, the VM block sees the pair as it is. The
    files' order (a directory listing) decided it before."""
    return sorted(blocks, key=lambda b: b.get("scoped") is not False)


def reassert_active(connector, autonomy=None) -> list[dict]:
    """Check every active isolation and block; re-apply missing rules once.

    Returns one record per isolation/block whose rules were missing:
    {"kind", "vm", "ip"?, "outcome": "reapplied" | "escalated" | "partial" | "failed", "detail"}.
    """
    from glorfindel import reassert_skipped as skips
    from glorfindel.actions import active_blocks, active_isolations, _vm_lock

    new_pass()
    report: list[dict] = []
    for snapshot in active_isolations():
        # Under the VM's lock, from a fresh read: a release running in the War Room or
        # the CLI finishes first, and its cleared state then says there is nothing to
        # reassert. Without it, a release seen halfway was put back (third review, T2).
        # State is read by resource id: two VMs may share a name.
        try:
            with _vm_lock(snapshot["vm_name"], timeout=_LOCK_WAIT_S):
                skips.read(snapshot["vm_name"], snapshot["resource_id"])
                _reassert_isolation(connector, autonomy, snapshot["vm_name"], report,
                                    ref=snapshot["resource_id"])
        except TimeoutError:
            # A write is running on this VM: next pass — said, a card past a few (SEC-H).
            skips.skipped(report, snapshot["vm_name"], snapshot["resource_id"])
            continue
        except OSError as exc:
            # Its state not written (a full disk): said, and the others still read — a pass
            # cut off at the first VM never saw the next one held again (L2C, review).
            report.append(unrecorded(snapshot["vm_name"], exc))
    blocks = _perimeters_first(active_blocks())
    # Two times (L1Qs): every perimeter pair to put back, first; then each entry read and finished.
    put_back = put_back_perimeters(connector, autonomy, blocks, report)
    protected = reassert_protected.Reading()     # ISO9 (R-B06): the protected addresses, read once a pass, on disk
    for snapshot in blocks:
        if not snapshot.get("resource_id"):
            continue
        try:
            with _vm_lock(snapshot["vm_name"], timeout=_LOCK_WAIT_S):
                skips.read(snapshot["vm_name"], snapshot["resource_id"], snapshot.get("ip", ""))
                _reassert_block(connector, autonomy, snapshot["vm_name"], snapshot.get("ip", ""), report,
                                ref=snapshot["resource_id"], put_back=put_back)
                # A block held whose address became protected since: said once, never lifted (ISO9, R-B06).
                protected.judge(snapshot["vm_name"], snapshot["resource_id"], snapshot.get("ip", ""), report)
        except TimeoutError:
            skips.skipped(report, snapshot["vm_name"], snapshot["resource_id"], snapshot.get("ip", ""))
            continue
        except OSError as exc:
            report.append(unrecorded(snapshot["vm_name"], exc, snapshot.get("ip", "")))
    skips.settle()                            # the cards « sautée » of what was read, or lifted (RSM6)
    _whatever_the_state(connector, autonomy, report)
    return report


def reassert_pass(connector, autonomy=None) -> list[dict]:
    """One pass of the watch's reassertion (every GLORFINDEL_REASSERT_INTERVAL_S): the
    recorded isolations and blocks when there are some — a cheap local read, no Azure
    call for them when there are none — then, whatever the local state says, our
    quarantine NSGs (I1F: the case they are read for is a state lost, and a card raised
    must close after the last release too) and the orphan rules (A3: a VM given a
    deleted VM's address is freed, or said, within the minute — discovery on or off).

    JUG2c (#788): it waits for no webhook — what it says (its cards, a cut's closure) is queued
    and a pass of the watch posts it in its own thread (glorfindel/vm_notices.py, `deferred`)."""
    from glorfindel import vm_notices
    with vm_notices.deferred():
        return _pass(connector, autonomy)


def _pass(connector, autonomy) -> list[dict]:
    """`reassert_pass`'s own work, what it says queued for the webhook (JUG2c)."""
    from glorfindel.actions import active_blocks, active_isolations
    new_pass()
    if active_isolations() or active_blocks():
        return reassert_active(connector, autonomy)
    from glorfindel.reassert_skipped import settle
    settle()                                  # nothing recorded: a card « sautée » left has nothing to read (RSM6)
    report: list[dict] = []
    _whatever_the_state(connector, autonomy, report)
    return report


def _whatever_the_state(connector, autonomy, report: list[dict]) -> None:
    """The checks of every pass, after the isolations (which may have put a quarantine
    back): one listing of the NSGs for both, read after those writes. Listing failed →
    each lists for itself, and says it can't. Last, the session drains past their first wait,
    read again on Azure (DRN1, glorfindel/drain_watch.py)."""
    from glorfindel.drain_watch import follow_drains
    from glorfindel.orphans import sweep_orphan_rules
    say_unreadable_states(report)             # what it can't read, said (SEC4b)
    unverified_released()                     # a check that raised, its VM released since (V-16)
    gone_released()                           # a VM gone, lifted since (Q6, RSM3)
    nsgs = None
    lister = provided(connector, "nsg_listing")
    if lister is not None and getattr(connector, "dry_run", False) is not True:
        try:
            nsgs = lister()
            nsgs = nsgs if isinstance(nsgs, list) else None
        except Exception as exc:
            log.warning("reassert: NSGs not listed (%s)", exc)
    _report_altered_quarantines(connector, report, nsgs)
    from glorfindel.reassert_probation import reassert_probations
    reassert_probations(connector, autonomy, report)     # LEV4 (§7.3): the probation's ports rule, as a block
    sweep_orphan_rules(connector, autonomy, report, nsgs)
    follow_drains(connector, report)          # the session drains still running on Azure (DRN1)


_LOCK_WAIT_S = 30
_STALE_MARKER_S = 1800


def _held_by_an_operation(state: dict, failed_key: str, running_key: str) -> bool:   # whoever started it
    return bool(state.get("partial") or state.get(failed_key) or state.get(running_key))


def _stale(marker: str | None) -> bool:
    """An intent marker older than 30 min: the release/unblock was cut off, nobody finishes it (Q10)."""
    if not marker:
        return False
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(marker)).total_seconds() > _STALE_MARKER_S
    except ValueError:
        return True


def _reassert_isolation(connector, autonomy, vm: str, report: list[dict], ref: str = "") -> None:
    from glorfindel.actions import _load_isolation_state, _save_isolation_state

    now = datetime.now(timezone.utc).isoformat()
    state = _load_isolation_state(ref or vm)
    if not state or not state.get("resource_id"):
        return                # released meanwhile
    iso = {**state, "vm_name": vm}
    rid = iso["resource_id"]
    if _stale(iso.get("releasing_at")) and not iso.get("stale_alerted_at"):
        reason = (f"The release of the isolation of {vm} was interrupted (started at "
                  f"{iso['releasing_at']}, never finished): some NICs may be released and "
                  f"others still isolated. Run `glorfindel release {group_and_name(rid)} --yes` again, or "
                  "isolate again if the release was not wanted.")
        _alert(_alert_id(vm, rid), resource_id=rid, action="isolate_vm", reason=reason)
        _save_isolation_state(ref or vm, {**state, "stale_alerted_at": now})
        report.append({"kind": "isolation", "vm": vm, "outcome": "escalated", "detail": reason})
        return
    if _held_by_an_operation(iso, "release_failed", "releasing_at"):
        return                # a release is running, or left NICs for the operator
    try:
        verification = checked(connector, rid, lambda: connector.verify_isolation(rid))     # its VM gone (Q6)
    except Exception as exc:                                   # API down: said once (V-16)
        say_unverified(vm, rid, exc, report)
        return
    if verification.get("vm_gone"):
        return say_vm_gone(vm, rid, report)      # its own card, nothing written (Q6, RSM3)
    if verification.get("verified") is not None:
        unverified_over(vm, rid)               # it answered: the check passes again
    elif verification.get("method") != "dry_run":     # « can't tell »: said, never « passes » (A0)
        say_unverified(vm, rid, verification.get("error") or "check inconclusive", report)
    if iso.get("drift_alerted_at") and _unknown_in_place(verification):
        episode(ref or vm, "", over=True)        # back, its precedence unknown: over all the same (ISO4b)
    if iso.get("drift_alerted_at") and verification.get("verified") is not None and not _missing(verification):
        episode(ref or vm, "", over=True)        # back: a new episode next time, whatever write fails
    say_bypass(vm, rid, verification, report, ref=ref)
    if verification.get("verified") is True:
        state = _unowned_kept(vm, _load_isolation_state(ref or vm), verification, report)     # QUN1: said once
        if state is not None:
            # Back in place: a later disappearance is a new episode, alerted again — also
            # when the mark can't be taken off, here or in say_bypass (L2C, review).
            state.pop("drift_alerted_at", None)
            _save_isolation_state(ref or vm, {**state, "verified_at": now})
        return
    if not _missing(verification):
        if _back_under_doubt(verification) and iso.get("drift_alerted_at"):
            drift_over(ref or vm)                # its rules back, an allow passes them (L2C, review)
        return
    if iso.get("drift_alerted_at") and drift_said(ref or vm, "", _alert_id(vm, rid)):
        # Already alerted for this disappearance: one alert per episode. Re-alerting
        # every minute flooded the webhook and undid every acknowledgement
        # (validation run, 2026-10-06). Unless it is worse than its card — a NIC held back
        # since, gone again (INV10): said again, as a block's (L1Q).
        if not iso_worse(ref or vm, verification):
            return
    who = _who_changed(connector, iso)
    if iso.get("reasserted_at") or _mode(autonomy, vm, ref) == "human_only":
        reason = (
            f"The isolation of {vm} is gone from Azure (rules or quarantine NSG removed)"
            + (" a second time (already put back at " + iso["reasserted_at"] + ")"
               if iso.get("reasserted_at") else "")
            + " — the VM is no longer isolated. A deliberate removal, a `terraform apply`, "
            "a Bicep/ARM redeployment of the NIC? Glorfindel does not put them back: "
            f"`glorfindel release {group_and_name(rid)} --yes` if the release is wanted, else isolate again."
            + who
        )
        _alert(_alert_id(vm, rid), resource_id=rid, action="isolate_vm", reason=reason)
        _mark_alerted(ref or vm, now)
        iso_said(ref or vm, verification)        # what this card said gone: a later worse is said (INV10)
        report.append({"kind": "isolation", "vm": vm, "outcome": "escalated", "detail": reason})
        return
    try:
        put = connector.isolate_vm(rid)
        state = _load_isolation_state(ref or vm) or {}
        # Keep the original isolation time (TTL); record the re-application — whole or not (RW2): put
        # back once, whatever it holds, as a block; Azure's write sets `isolated_at` anew.
        _save_isolation_state(ref or vm, {**state, "isolated_at": iso.get("isolated_at", state.get("isolated_at")),
                                   "reasserted_at": now})
        # I4B: what the rewrite left as it was, aimed at another VM — on the card.
        left = f" {put['left_note']}" if isinstance(put, dict) and put.get("left_note") else ""
        # ISO28 (R-A08): the VM of another VNet the deny put back cuts too — read in the state the put-back
        # just wrote (ISO7a's read, made by that write), said again on its card, once per put-back.
        left += f" {s}." if (s := same_address_said(vm, state)) else ""
        # ISO36: a quarantine refused during this isolation, read again and not tried: said so, never refused anew.
        left += f" {put['quarantine_note']}." if isinstance(put, dict) and put.get("quarantine_note") else ""
        # Said from the cloud read again, never from the write alone (RW3, #575), as a block (A0): Azure
        # confirms each deny as it writes it, never what holds once written — a rule taken off between
        # two writes, an allow placed after the plan. A read that raises is never « holds ».
        try:
            after = connector.verify_isolation(rid)
        except Exception as exc:
            after = {"verified": None, "error": f"re-read failed: {exc}"}
        reread = _reread_said(after)
        short = "; ".join(x for x in (_isolation_said(put), reread) if x)
        if short:
            # Written, but the provider or its re-read does not read it whole (RW2, RW3): never « reposée une
            # fois », nothing promised — marked said after its card, gone again it is « une deuxième fois ».
            reason = (f"The isolation of {vm} was gone from Azure; put back, it does not hold whole: {short}. "
                      "Glorfindel does not put it back again: "
                      f"`glorfindel release {group_and_name(rid)} --yes` if the release is wanted, else isolate again." + who + left)
            outcome = "partial"
        else:
            reason = (f"The isolation of {vm} was gone from Azure (a change outside "
                      "Glorfindel): put back once. If it goes again, "
                      "Glorfindel will alert without putting it back." + who + left)
            outcome = "reapplied"
    except Exception as exc:
        reason = f"The isolation of {vm} is gone from Azure; putting it back failed: {exc}" + _iso_held_partial(ref or vm)
        outcome = "failed"
    _alert(_alert_id(vm, rid), resource_id=rid, action="isolate_vm", reason=reason)
    if outcome in ("partial", "failed"):
        # No retry-and-alert every minute — marked AFTER the card exists (see blocks).
        _mark_alerted(ref or vm, now)
        iso_said(ref or vm, after if outcome == "partial" else verification)     # what it said (INV10)
    report.append({"kind": "isolation", "vm": vm, "outcome": outcome, "detail": reason})
    if outcome == "partial" and reread:
        # A bypass its re-read finds: its own card at once, as a block's (RW3) — after the put-back's card
        # and its mark, so that a write refused here (a full disk) never leaves the put-back unsaid.
        say_bypass(vm, rid, after, report, ref=ref)


def _reassert_block(connector, autonomy, vm: str, ip: str, report: list[dict], ref: str = "",
                    put_back: dict | None = None) -> None:
    from glorfindel.actions import _load_block_entries, _update_block_entry

    now = datetime.now(timezone.utc).isoformat()
    b = next((e for e in _load_block_entries(ref or vm) if e.get("ip") == ip), None)
    if not b:
        return                # unblocked meanwhile
    rid = b.get("resource_id", "")
    if not rid or not ip:
        return
    # Its pair put back by the first time (L1Qs): read by it — the same first read here (the baseline, the
    # check's card, the bypass), then finished: its VM's rules, the re-read, the card.
    pair = (put_back or {}).get((rid.rstrip("/").lower(), ip)) if b.get("scoped") is False else None
    if pair is None and b.get("scoped") is False and b.get("partial") and b.get("partial_unsaid"):
        # Its pair written partial by a first time whose second never came (its lock held, the pass
        # cut off — RW2, #555): said now, from a read of now. Held by the provider's `partial` alone,
        # no pass read it again, its card never written. Nothing more written: the mode may have
        # changed since that pass (human_only), and the card says what the read finds.
        pair = {"error": None, "partial": b["partial_unsaid"], "read": None, "later": True}
    say_left(vm, rid, ip, b, report, ref)     # what the block left, aimed at another VM (I4A)
    if _stale(b.get("unblocking_at")) and not b.get("stale_alerted_at"):
        reason = (f"The unblock of {ip} on {vm} was interrupted (started at "
                  f"{b['unblocking_at']}): rules may remain. Run "
                  f"`glorfindel unblock {ip} {group_and_name(rid)} --yes` again, or block again.")
        _alert(_alert_id(vm, rid, ip), resource_id=rid, action="block_suspicious_ip",
               reason=reason, action_params={"ip": ip})
        _update_block_entry(ref or vm, ip, stale_alerted_at=now)
        report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "escalated", "detail": reason})
        return
    # A grouped placement cut off (BLK2b2): taken up before the marks of an operation stop the pass — never over a
    # human lift that failed or runs (BLK2-Q2, « the lift waits »): finished, it blocked again what is being lifted.
    if b.get("placing_at") and not (b.get("unblock_failed") or b.get("unblocking_at")) and resume_placing(
            connector, b, vm, rid, ip, report, ref, _mode(autonomy, vm, ref) == "human_only",
            lambda r: _alert(_alert_id(vm, rid, ip), resource_id=rid, action="block_suspicious_ip", reason=r,
                             action_params={"ip": ip})):
        return
    # Its `partial` mark written by the first time's own write of its pair (RW1): finished here, said.
    if _held_by_an_operation({**b, "partial": False} if (pair or {}).get("partial") else b,
                             "unblock_failed", "unblocking_at"):
        return
    try:
        verification = (pair["read"] if pair is not None and pair["read"] is not None
                        else checked(connector, rid, lambda: connector.verify_block_ip(ip, rid)))
    except Exception as exc:                                   # said once (V-16)
        say_unverified(vm, rid, exc, report, ip=ip)
        return
    if verification.get("vm_gone"):
        return say_vm_gone(vm, rid, report, ip=ip)      # its own card, nothing written (Q6, RSM3)
    said, now_is = verification, _situation(verification)
    baseline = drift_baseline(ref or vm, ip, b.get("drift_said"))
    worse = _worse(baseline, now_is)
    never_covered = bool(verification.get("uncovered_nics") and not verification.get("missing_rules"))
    if b.get("drift_alerted_at") and _missing(verification) and not never_covered:
        # Better than its card, here, before any write of the pass: what holds is the baseline — a
        # write refused below (a full disk) left it as the card said, and the rules gone again read
        # « not worse », in silence (L1Qs, the machine). Worse on one side: what got better (L1).
        narrow_drift(ref or vm, ip, drift_meet(baseline, now_is) if worse else now_is)
    if verification.get("verified") is not None:
        unverified_over(vm, rid, ip)
    elif verification.get("method") != "dry_run":
        say_unverified(vm, rid, verification.get("error") or "check inconclusive", report, ip=ip,
                       verification=verification)      # its perimeter bypassed for sure, said on it (ISO12b)
    if b.get("drift_alerted_at") and _unknown_in_place(verification):
        episode(ref or vm, ip, over=True)        # back, its precedence unknown: over all the same (ISO4b)
    if b.get("drift_alerted_at") and verification.get("verified") is not None and not _missing(verification):
        episode(ref or vm, ip, over=True)        # back: a new episode next time, whatever write fails
    say_bypass(vm, rid, verification, report, ip=ip, ref=ref)
    # Its pair on an NSG off the subnet (E7): said before any return — a put-back's too (RW2's `partial_unsaid`).
    say_perimeter_off(vm, rid, ip, b, verification, report, ref)
    if pair is not None:
        return _rewrite_block(connector, b, vm, rid, ip, report, ref, now, verification, pair)
    if verification.get("verified") is True and not verification.get("held_missing"):
        _update_block_entry(ref or vm, ip, verified_at=now, drift_alerted_at=None, uncovered_said=None)
        return
    if verification.get("uncovered_nics") and not verification.get("missing_rules"):
        # Never covered, not gone: a perimeter block alone on a VM with a NIC on another
        # subnet. Said once per set of NICs, nothing written — putting the perimeter back
        # covers nothing more (RB1, second review). Its own mark, never `drift_alerted_at`:
        # acknowledged, the card silenced the pair's later disappearance for ever (RB1,
        # third review). The pair whole again, a drift episode before is over.
        nics = sorted(verification["uncovered_nics"])
        # Its precedence unknown beside them (ISO4c, #1607): said on the card with them, a doubt that comes or goes
        # said again — its « unverified » card closes, the check concluding on the NICs it doesn't cover. The doubt
        # sorted, as the NICs are: the same rules read in another order are the same doubt, never said again (ISO4d).
        uncovered, doubt = list(nics), sorted(str(n) for n in verification.get("precedence_unknown") or [])
        nics += [f"precedence unknown: {', '.join(doubt)}"] if doubt else []
        # A NIC beside them whose own perimeter an allow of a group precedes: not known, said with them (N1228b).
        behind = sorted(verification.get("perimeter_group") or {})
        nics += [f"behind a group: {', '.join(behind)}"] if behind else []
        if b.get("uncovered_said") != nics:
            reason = (f"The perimeter block of {ip} does not cover {', '.join(uncovered)} of {vm}: uncovered "
                      f"since the block (another subnet), the IP reaches them. Block the VM too (scope vm): "
                      f"`glorfindel block {ip} {group_and_name(rid)} --scope vm --yes`." + (
                          f" Behind it, its precedence is unknown ({', '.join(doubt)}: an allow by tag, or its "
                          "order unread): whether it holds on its own subnet is unverified." if doubt else "")
                      + behind_a_group(verification))
            _alert(_alert_id(vm, rid, ip), resource_id=rid, action="block_suspicious_ip",
                   reason=reason, action_params={"ip": ip})
            report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "escalated", "detail": reason})
        if b.get("uncovered_said") != nics or b.get("drift_alerted_at"):
            if b.get("drift_alerted_at"):
                episode(ref or vm, ip, over=True)
            _update_block_entry(ref or vm, ip, uncovered_said=nics, drift_alerted_at=None)
        return
    if not _missing(verification):
        if _back_under_doubt(verification) and b.get("drift_alerted_at"):
            drift_over(ref or vm, ip)            # its rules back, an allow passes them (L2C, review)
        return
    if still_said(b, ref or vm, ip, _alert_id(vm, rid, ip), baseline, now_is):
        # One alert per disappearance (see isolations) — but said again when it worsens: a
        # NIC held turned open or unknown, a rule more gone. Acknowledged, a card « reste
        # bloquée » silenced the perimeter's deletion that opened the VM (RB1, 4th review).
        # Better since, pending or acknowledged: what still holds is the baseline (above) — a
        # rule back, gone again, is said (L1Q). Worse on one side, better on another: what got
        # better is the baseline before the card is written — its write refused (a full disk),
        # the next return to what was said still reads worse, and is said (L1, after SEC13).
        return
    # A grouped pair's right is the pair's (BLK2b2, M2589): a mate's put-back, under its own entry, spends it for
    # all — conservative, it only ever refuses a second put-back (reassert_grouped.pair_spent).
    spent = pair_spent(ref or vm, b)
    autonomy = None if spent else autonomy        # spent: said as in human_only, never written again
    if b.get("reasserted_at") or _mode(autonomy, vm, ref) == "human_only":
        reason = (_block_drift(ip, vm, verification, again=bool(b.get("reasserted_at")))
                  + pair_words(ref or vm, b, ip, vm, spent)
                  + f" Glorfindel does not put it back: `glorfindel unblock {ip} {group_and_name(rid)} --yes` if this is wanted, "
                  "else block again.")
        _alert(_alert_id(vm, rid, ip), resource_id=rid, action="block_suspicious_ip",
               reason=reason, action_params={"ip": ip})
        _update_block_entry(ref or vm, ip, drift_alerted_at=now, drift_said=_situation(said))
        episode(ref or vm, ip, over=False)
        report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "escalated", "detail": reason})
        return
    _rewrite_block(connector, b, vm, rid, ip, report, ref, now, said)


def _rewrite_block(connector, b: dict, vm: str, rid: str, ip: str, report: list[dict], ref: str, now: str,
                   said: dict, pair: dict | None = None) -> None:
    """Write the entry's rules, read them again, say it — `said`, the read that decided it. `pair`:
    its perimeter pair written by the first time (L1Qs), the write's error if any: its VM's rules
    alone left to write."""
    from glorfindel.actions import _load_block_entries, _update_block_entry
    # A merged entry (RB1): its perimeter AND its VM's placements, each put back — the
    # perimeter alone left a VM rule turned into an allow as it was.
    scopes = (["subnet", "vm"] if b.get("placements") else ["subnet"]) if b.get("scoped") is False else ["vm"]
    errors: list[str] = []
    # Its pair on an NSG off the subnet (E7, RSM3), or where it lies unread (its NICs or their subnet, A0):
    # never put back there, nor on another without a decision.
    scopes = [s for s in scopes if s != "subnet"] if _pair_not_home(said) else scopes
    # Held back for want of a read: deferred, never spent (RSM3) — refused unread again, still (RSM6).
    deferred = withheld(b, said, pair) or deferred_again(pair)
    short: list[str] = []         # written, but the provider said it does not hold whole (RW1)
    refreshed = False             # its card brought up to date instead of a new one (RSM6)

    def failed(scope: str, exc, into: list[str] = errors) -> None:
        into.append(f"{exc}" if len(scopes) == 1 else f"{_SCOPE_WORDS[scope]}: {exc}")
    if pair is not None and pair["error"] is not None:
        failed("subnet", pair["error"])
    if pair is not None and pair.get("partial"):
        failed("subnet", pair["partial"], short)
    # A pair of an earlier pass (RW2): nothing written now, its `reasserted_at` the first time's.
    later = bool((pair or {}).get("later"))
    scopes, at = (scopes[:1], b.get("reasserted_at") or now) if later else (scopes, now)
    # A pair deferred, put back now by the first time (RSM3's third review): its alone — the VM's rules spent;
    # deferred where nothing was written (RSM6), the VM's rules with it.
    scopes, at = (scopes[:1], b.get("reasserted_at") or now) if pair_alone(pair) else (scopes, at)
    # The mark of its pair said off the subnet (`perimeter_off_said`), as it is now — `say_perimeter_off` may
    # have set it this pass, after `b` was read: the connector's write of the entry drops it (a block written
    # whole, REL068b), and this write leaves the pair where it lies — it ends no episode of it (R5). Put back
    # after the writes, as the drift marks below.
    off_said = next((e.get("perimeter_off_said") for e in _load_block_entries(ref or vm) if e.get("ip") == ip), None)
    carried_not: list[str] = []   # a grouped pair turned, put back: what its allow named, not carried over (BLK2-Q3)
    for scope in scopes[1:] if pair is not None else scopes:
        try:
            refused_elsewhere(connector, b, scope)     # never a perimeter on an NSG its entry doesn't name (RSM3)
            with putting_back():               # BLK2-Q2: a grouped pair turned, put back by the reassertion alone
                put = connector.block_suspicious_ip(ip, rid, scope=scope, threat_port=b.get("threat_port"))
        except Exception as exc:
            failed(scope, exc)
            deferred = deferred or isinstance(exc, PairUnread)
            continue
        # Read as it is answered, raised or not (RW1, #513): AWS's `failed` wrote nothing.
        status, why = _write_said(put)
        carried_not += (put.get("not_carried") or []) if isinstance(put, dict) else []     # BLK2-Q3
        if status:
            failed(scope, why, errors if status == "failed" else short)
    if off_said:
        _update_block_entry(ref or vm, ip, perimeter_off_said=off_said)
    # The end of a card whose rules are not written again: the lift — a put-back in part, or the deferred pair
    # refused unread again (RSM6: its card, brought up to date, keeps it).
    no_more = (f" Glorfindel does not rewrite them again: `glorfindel unblock {ip} {group_and_name(rid)} --yes` if "
               "this is wanted, else block again.")
    if len(errors) < len(scopes):
        # Written again: the episode ends in the write of `reasserted_at` (L1O, #507) — over first, in
        # memory, whatever that write does. Its marks kept, the card « reposé une fois » pending read
        # « already said »: gone again before the next pass, as it was read here, in silence — yet that
        # card says « s'il disparaît encore, Glorfindel alertera ». Not whole, its card opens a new one.
        episode(ref or vm, ip, over=True)
        _update_block_entry(ref or vm, ip, reasserted_at=at, drift_alerted_at=None, drift_said=None)
        _update_block_entry(ref or vm, ip, **defer_marks(b, deferred, now))     # its pair deferred: once more
        # Said from Azure read again, never from the writes alone (A0): « reposé » only
        # for a block that holds whole.
        try:
            after = connector.verify_block_ip(ip, rid)
        except Exception as exc:
            after = {"verified": None, "error": f"re-read failed: {exc}"}
        # A write that failed is never « reposé », whatever the reading says: an unreadable
        # perimeter read as whole, and the error was swallowed (RB1, review).
        reposed = False
        if after.get("verified") is True and not after.get("held_missing") and not errors:
            reposed = not short          # the provider's word: a write it said partial is never « reposé » (RW1)
        if reposed:
            reason = (f"The block of {ip} on {vm} was gone from Azure: put back once. "
                      "If it goes again, Glorfindel will alert without putting it back.")
            outcome = "reapplied"
        else:
            say_bypass(vm, rid, after, report, ip=ip, ref=ref)
            said = after
            notes = ([f"failed: {'; '.join(errors)}"] if errors else []) + (
                [f"partial per the provider: {'; '.join(short)}"] if short else [])
            reason = (f"The block of {ip} on {vm} was gone from Azure; "
                      + ("its perimeter rule rewritten at the previous pass" if later else "its rules rewritten once")
                      + (f" ({'; '.join(notes)})" if notes else "")
                      + ", it does not hold whole — " + _block_drift(ip, vm, after, said=True, partial=not errors)
                      + no_more + _held_partial(ref or vm, ip))
            reason = deferred_said(reason, deferred, pair)       # its pair deferred, or put back alone (RSM3)
            outcome = "partial"
        reason += not_carried_words(carried_not)     # written again: what it did not carry, said
    else:
        reason = (f"The block of {ip} on {vm} is gone from Azure; putting it back failed: {'; '.join(errors)}"
                  # Refused unread again (RSM6): what the pass read, and the lift — its card, brought up to date,
                  # never loses the VM's rules nor `unblock`.
                  + (f"; {_block_drift(ip, vm, said, said=True)}{no_more}" if deferred_again(pair) else "")
                  + _held_partial(ref or vm, ip))
        if deferred:
            # Nothing written, its pair deferred all the same — the card says it comes (RSM6): marked, the first
            # time puts it back once, once it reads, whatever this card says (`_to_write`). Unmarked, the next
            # pass read « already said » and kept quiet, the pair gone till a restart.
            _update_block_entry(ref or vm, ip, **defer_marks(b, deferred, now))
        reason = deferred_said(reason, deferred, pair)
        # The deferred pair refused unread again, nothing written: its card brought up to date, never a new one
        # a pass (RSM6).
        refreshed = deferred_again(pair) and refresh_deferred(_alert_id(vm, rid, ip), reason, b)
        outcome = "failed"
    _alert(_alert_id(vm, rid, ip), resource_id=rid, action="block_suspicious_ip",
           reason=reason, action_params={"ip": ip}, refreshed=refreshed)
    if outcome != "reapplied":
        # "Already alerted" is written only once the card exists. Written before it, a
        # crash in between (or a full disk on the card) left the marker without the
        # card: every later pass returned on the marker, and the block stayed gone in
        # silence (L1F, invariant machine).
        _update_block_entry(ref or vm, ip, drift_alerted_at=now, drift_said=_situation(said))
        if b.get("partial_unsaid"):
            # The first time's mark of a partial pair (RW2), off once its card is said. Not taken off
            # (a crash, a full disk), the card is said again at the next pass: one card too many,
            # never the silence.
            _update_block_entry(ref or vm, ip, partial_unsaid=None)
        episode(ref or vm, ip, over=False)
    report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": outcome, "detail": reason})


_SCOPE_WORDS = {"subnet": "perimeter rule", "vm": "VM rules"}


def _write_said(put) -> tuple[str, str]:
    """What a block's write answered without raising (RW1, #513): (`failed` | `partial` | "", why).

    AWS answers `failed` when no ACL entry can be placed, `partial` when an entry does not hold at
    its read-back — neither raises. Read as written, a `failed` made the card say « ses règles
    réécrites une fois » of rules never written, and `reasserted_at` kept it from ever being tried
    again; a `partial` left its entry marked, out of every later pass, its card unsaid or promising
    « s'il disparaît encore, Glorfindel alertera ». Azure raises instead (PartialActionError); its
    `blocked_partial` — a perimeter written, NICs of another subnet not behind it — is left to the
    re-read, which says what holds."""
    status = put.get("status") if isinstance(put, dict) else None
    if status not in ("failed", "partial"):
        return "", ""
    why = "; ".join(
        (f"{x['acl']}: {x.get('reason')}" if x.get("acl") else f"{x.get('reason')}")
        for x in put.get("bypass") or [] if isinstance(x, dict) and x.get("reason"))
    return status, why or str(put.get("error") or f"the provider answers “{status}”")


def _isolation_said(put) -> str:
    """What an isolation's write answered without raising (RW2, #555): "" when it holds, else why not.

    AWS answers `isolated` whatever its read-back found, with `verified` False (an ENI off the
    quarantine group, the group altered) or None (unreadable), and `bypass` naming them. Azure
    answers no `verified` — each deny is confirmed as it is written, a NIC left raises
    (PartialActionError) — but an allow before its deny is answered in `bypass` (`shadowed_by`):
    written, passed by. Read as written, both made the card say « reposée une fois. Si elle disparaît
    encore, Glorfindel alertera » of an isolation that does not hold, and `reasserted_at` took it out
    of every later put-back. An answer that says nothing (no dict) is read as before."""
    if not isinstance(put, dict):
        return ""
    bypass = put.get("bypass") or []
    named = ", ".join(str(x) for x in bypass) if isinstance(bypass, (list, tuple)) else str(bypass).rstrip(". ")
    verified = put.get("verified", True)
    if verified is None:
        return f"the provider could not read it back ({named or 'not checkable'})"
    if verified is not True:
        return f"the provider does not read it back whole ({named or 'not verified'})"
    return named


def _unowned_kept(vm: str, state: dict | None, verification: dict, report: list[dict]) -> dict | None:
    """`state` with the NICs a held isolation's check names on an NSG of our quarantine's name without our tag
    (`quarantine_unowned`, N1220a; QUN1, #2120) — what the pass writes for an isolation held anyway. Said in the
    pass's report (`quarantine_unowned`) once per isolation while the list does not change: never a card, nothing
    put back, `verified` kept — a note only. A new isolation writes its state anew: said again. Compared in any
    order (a listing reordered is no change); a value that is no list, in the check or the state, is none (as
    `quarantine_unowned_said`: never a string split into its characters)."""
    if state is None:
        return None                       # released meanwhile: nothing written, nothing said
    from glorfindel.isolation_note import quarantine_unowned_said
    unowned = verification.get("quarantine_unowned")
    unowned = [str(n) for n in unowned] if isinstance(unowned, (list, tuple)) else []
    kept = {k: v for k, v in state.items() if k != "quarantine_unowned"}
    if not unowned:
        return kept
    said = state.get("quarantine_unowned")
    said = sorted(str(n) for n in said) if isinstance(said, (list, tuple)) else None
    if sorted(unowned) != said:
        report.append({"kind": "isolation", "vm": vm, "outcome": "quarantine_unowned",
                       "detail": f"The isolation of {vm} holds by its rules; {quarantine_unowned_said(verification)}."})
    return {**kept, "quarantine_unowned": unowned}


def _reread_said(after: dict) -> str:
    """What the re-read of an isolation put back found (RW3, #575): "" when it holds, else why not.

    `isolate_vm` answers as it wrote — on Azure each deny confirmed at its write, never the whole read
    once written. Read again: unreadable (`verified` None, the read raised) is never « holds », as a
    block's re-read (A0). Only a put-back follows a check that read the isolation gone: a dry run, whose
    check reads nothing missing, never comes here."""
    verified = after.get("verified") if isinstance(after, dict) else None
    # Held by its pairs, on a NIC whose NSG carries our quarantine's name without our tag (N1220a, #2104): its
    # denies of Azure's DNS and IMDS are that NSG's, not judged — never « whole », never « put back once ».
    from glorfindel.isolation_note import quarantine_unowned_said       # its words, one place (QUN1)
    if unowned := quarantine_unowned_said(after):
        return f"read again, {unowned}"
    if verified is True:
        return ""
    after = after if isinstance(after, dict) else {}
    why = str(after.get("error") or after.get("reason") or "").rstrip(". ")
    if verified is not False:
        named = ", ".join(str(n) for n in (after.get("unreadable_nics") or after.get("unknown") or []))
        return f"read again, it is unreadable ({why or named or 'check inconclusive'})"
    parts = ["without isolation: " + ", ".join(str(n) for n in after["uncovered_nics"])] if after.get(
        "uncovered_nics") else []
    if why:
        parts.append(why)
    elif after.get("missing_rules"):
        parts.append("rules missing or altered: " + ", ".join(str(n) for n in after["missing_rules"]))
    return f"read again, it does not hold ({'; '.join(parts) or 'not verified'})"


def _iso_held_partial(ref: str) -> str:
    """Its isolation marked `partial` by the provider's write (PartialActionError, RW2): no pass reads it
    again (`_held_by_an_operation`) until it is isolated again whole or released — said so, as a block."""
    from glorfindel.actions import _load_isolation_state
    return (" Marked partial by the provider: the reassertion no longer reads it before a new "
            "whole isolation or a release.") if (_load_isolation_state(ref) or {}).get("partial") else ""


def _held_partial(ref: str, ip: str) -> str:
    """Its entry marked `partial` by the provider's write: no pass reads it again (`_held_by_an_operation`)
    until it is blocked again whole or unblocked — said so, never « Glorfindel alertera » (RW1)."""
    from glorfindel.actions import _load_block_entries
    b = next((e for e in _load_block_entries(ref) if e.get("ip") == ip), None) or {}
    return (" Marked partial by the provider: the reassertion no longer reads it before a new whole "
            "block or an unblock.") if b.get("partial") else ""


def ttl_alerts(ttl_h: float, now: datetime | None = None) -> list[dict]:
    """Isolations older than the TTL: ONE escalation each, never a release.

    The watch used to release every isolation older than GLORFINDEL_ISOLATION_TTL_H
    (4 h): no human, no autonomy mode, no release precondition — a ransomware VM
    waiting for its restore went back on the network (fourth review, Q1). The TTL now
    asks a human: release (`glorfindel release`) or keep it isolated."""
    from glorfindel import escalations
    from glorfindel.actions import _load_isolation_state, _save_isolation_state, _vm_lock, active_isolations

    now = now or datetime.now(timezone.utc)
    out: list[dict] = []
    for iso in active_isolations():
        rid, since = iso.get("resource_id", ""), iso.get("isolated_at", "")
        if not rid or not since or iso.get("ttl_alerted_at"):
            continue
        try:
            age_h = (now - datetime.fromisoformat(since)).total_seconds() / 3600
        except ValueError:
            continue
        if age_h < ttl_h:
            continue
        vm = iso["vm_name"]
        try:
            with _vm_lock(vm, timeout=5):
                state = _load_isolation_state(rid)
                if not state or state.get("ttl_alerted_at"):
                    continue
                escalations.record(
                    signal_id=f"ttl-{iso.get('state_key', vm)}", resource_id=rid,
                    action="review_isolation", escalation_type="ttl_exceeded",
                    reason=(f"{vm} has been isolated for {age_h:.1f} h (TTL {ttl_h:g} h). Glorfindel does not "
                            "release an isolation alone: check the VM, then "
                            f"`glorfindel release {group_and_name(rid)} --yes` if it is healthy, or keep it "
                            "isolated (a restore pending, an investigation)."),
                    suggested_steps=["Check the VM's state (restore finished? integrity?).",
                                     f"Release: glorfindel release {group_and_name(rid)} --yes",
                                     "Or keep the isolation and acknowledge this card."])
                _save_isolation_state(rid, {**state, "ttl_alerted_at": now.isoformat()})
                out.append({"vm": vm, "age_h": age_h})
        except TimeoutError:
            continue                 # a write in progress: next pass
    return out
