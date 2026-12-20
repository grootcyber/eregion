"""What an isolation's check leaves to say beside its verdict — one sentence each, the same on every path.

- `quarantine_unowned_said`: a NIC held by our pairs on an NSG of our quarantine's name without our tag
  (N1220a, #2104; `quarantine_unowned` of `verify_isolation`): its denies of Azure's DNS and IMDS are that
  NSG's, never judged. QUN1 (#2120): said by every reader of the check — the graph after `isolate_vm`
  (`platform_note`, its notification), the approval of an isolation (`approval.verify_approved`) and the
  action breaker's card of the action it replays (`action_breaker._executed_card`, from `verify_approved`'s check), the
  reassertion's pass before a put-back (`reassert._reassert_isolation`, once while it does not change) and its
  re-read after one (`reassert._reread_said`). A note only: neither `verified` nor an escalation changes.
- `platform_note`: what an isolation by rules left open, for its notification (sixth review, S7; moved out of
  agent.py, QUN1, to hold its ceiling — tests/unit/test_file_sizes.py).
"""
from __future__ import annotations


def quarantine_unowned_said(verification) -> str:
    """« <NIC> (<NSG>), …: on an NSG named as Glorfindel's quarantine but without its tag managed-by: glorfindel,
    its denies of Azure's DNS and IMDS not judged » — "" when the check names none, or does not hold (`verified`
    not True: its own words say why)."""
    if not isinstance(verification, dict) or verification.get("verified") is not True:
        return ""
    unowned = verification.get("quarantine_unowned") or []
    if not isinstance(unowned, (list, tuple)) or not unowned:
        return ""
    from glorfindel.providers.azure.quarantine import QUARANTINE_UNOWNED_NOTE
    return f"{', '.join(str(n) for n in unowned)}: {QUARANTINE_UNOWNED_NOTE}"


def platform_note(outcome: dict) -> str:
    """What an isolation by rules left open, for its notification (sixth review, S7) — and a
    session drain still running on Azure (DRN1): the rules hold, the cut is followed."""
    notes = []
    nics = outcome.get("platform_open") or []
    if nics:
        from glorfindel.actions import PLATFORM_OPEN_NOTE
        notes.append(f"{PLATFORM_OPEN_NOTE} — {', '.join(map(str, nics))}")
    if outcome.get("forensic_note"):                 # ISO10a (R-A10): never said held for that source
        notes.append(str(outcome["forensic_note"]))
    drain = outcome.get("drain") if isinstance(outcome.get("drain"), dict) else {}
    if drain.get("status") == "pending" and outcome.get("drain_followed") is not False:
        # Only a drain the reassertion follows reaches a notification (not followed, the cycle is
        # unverified: a card, policy.isolation_verdict).
        notes.append(str(drain.get("note") or "the sessions' cut pending on Azure, followed"))
    # The fallback's deny cuts a NIC of another VNet with the same address, or that is not known (ISO7a, R-A08).
    notes += [str(outcome["same_address_note"])] if outcome.get("same_address_note") else []
    notes += [str(outcome["quarantine_note"])] if outcome.get("quarantine_note") else []   # ISO36: not tried again
    # QUN1 (#2120): held by its pairs on an NSG of our quarantine's name without our tag — its DNS/IMDS not judged.
    notes += [unowned] if (unowned := quarantine_unowned_said(outcome)) else []
    return " ; ".join(notes)
