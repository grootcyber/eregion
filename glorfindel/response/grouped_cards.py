"""The cards of the grouped pair (BLK2b2, #1822; docs/design/blocage-groupe.md §16) — behind its switch, off.

- BLK2-Q3 (option 1): an address read in a grouped pair that no entry of the state names is kept when the guards
  leave it — never adopted — and said on one card per set of such addresses, which carries both gestures: the
  unblock that takes it off, the block that adopts it. Once per set: a pending card with the same set is not
  written again.
- BLK2-Q6 (option 1): a member abandoned because the guard at the write refuses it now — its entry closed, its
  deny not written again — said on its block's `protected_block` card (glorfindel/reassert_protected.py).
A card that can't be written is said in the log; the write it follows stands.
"""
from __future__ import annotations

import hashlib
import logging

logger = logging.getLogger("glorfindel.grouped_cards")

FOREIGN_TYPE = "rule_left"
FOREIGN_PREFIX = "grouped-foreign-"


def foreign_id(rid: str, addresses) -> str:
    from glorfindel.response.state_files import _rid_hash
    digest = hashlib.sha1(",".join(sorted(addresses)).encode()).hexdigest()[:8]
    return f"{FOREIGN_PREFIX}{_rid_hash(rid)}-{digest}"


def say_foreign(rid: str, vm: str, addresses) -> None:
    """BLK2-Q3: the addresses kept in a grouped pair with no entry of the state, said once per set."""
    addresses = sorted(set(addresses))
    if not addresses or not rid:
        return
    try:
        from glorfindel import escalations
        from glorfindel.vm_command import group_and_name
        sid = foreign_id(rid, addresses)
        if any(e.get("signal_id") == sid for e in escalations.pending()):
            return
        steps = [s for a in addresses for s in (f"Take it off: glorfindel unblock {a} {group_and_name(rid)} --yes",
                                                f"Adopt it: glorfindel block {a} {group_and_name(rid)} --yes")]
        escalations.record(
            signal_id=sid, resource_id=rid, action="none", escalation_type=FOREIGN_TYPE, severity="medium",
            source="real", action_params={"ips": addresses}, suggested_steps=steps,
            reason=(f"The grouped block of {vm} holds {', '.join(addresses)}, which no entry of Glorfindel's state "
                    "names (written by hand, or a state lost): kept as it is, never adopted (BLK2-Q3). Take each "
                    "off with `glorfindel unblock`, or adopt it with `glorfindel block`."))
    except Exception as exc:                    # a card of information fails alone
        logger.warning("grouped pair: the card of addresses with no entry not written (%s)", exc)


def say_abandoned(rid: str, vm: str, ip: str, pair: str, closed: bool = True) -> None:
    """BLK2-Q6: `ip` left out of the grouped pair `pair` — the guard at the write refuses it now, its deny was
    no longer on Azure: not written again, its entry closed there. Said on its `protected_block` card.
    `closed` False (BLK2b3 r2 N2): another VM's write left it out of a perimeter list — this VM's entry is not
    written from there (its own lock), it stays until this VM's own path, said so."""
    try:
        from glorfindel import escalations
        from glorfindel.reassert_protected import CARD_TYPE, card_id
        sid = card_id(rid or vm, ip)
        replaced = {e["id"]: "Replaced: its block was abandoned." for e in escalations.pending()
                    if e.get("signal_id") == sid and e.get("escalation_type") == CARD_TYPE}
        escalations.record(
            signal_id=sid, resource_id=rid or vm, action="none", escalation_type=CARD_TYPE, severity="high",
            source="real", action_params={"ip": ip}, replaces=replaced or None,
            suggested_steps=["Nothing to lift: the address is no longer blocked there",
                             "If its protection is wrong: correct glorfindel-config.yaml, then block it again"],
            reason=(f"The block of {ip} on {vm} was no longer on Azure, and {ip} is now a protected address — "
                    f"the guard at the write refuses it: it is not written again in the grouped pair {pair}, its "
                    + ("entry there is closed (BLK2-Q6)." if closed else
                       "entry stays until this VM's own write of it or its unblock: never written again while "
                       "the guard refuses it (BLK2-Q6).")))
    except Exception as exc:
        logger.warning("grouped pair: the card of %s abandoned not written (%s)", ip, exc)


MIGRATED_TYPE = "grouped_migrated"
MIGRATED_PREFIX = "grouped-migrated-"


def say_migrated(rid: str, vm: str, moved: list[str], kept: list[str], protected=()) -> None:
    """BLK2-Q1 « Watch partout » (BLK2b4): the VM's pairs per address moved into its grouped pair, in every mode —
    `human_only` included, a named exception to I5 and to its contract: the form only, never a block. Said in the
    log and on the VM's card, once per set (what stayed as it was, and why, with it). `protected`: an address the
    guard refuses now (`blockable_ip`), moved anyway — held on Azure, the refusal in force stays (ISO9, F5)."""
    if not moved and not kept or not rid:
        return
    protected = list(protected)
    logger.info("grouped pair of %s: per-address pairs moved into it (BLK2-Q1, the form only): %s%s", vm,
                ", ".join(moved) or "-", f" — kept as they were: {'; '.join(kept)}" if kept else "")
    try:
        from glorfindel import escalations
        from glorfindel.response.state_files import _rid_hash
        said = "|".join([*moved, *kept, *protected])
        sid = f"{MIGRATED_PREFIX}{_rid_hash(rid)}-{hashlib.sha1(said.encode()).hexdigest()[:8]}"
        if any(e.get("signal_id") == sid for e in escalations.pending()):
            return
        escalations.record(
            signal_id=sid, resource_id=rid, action="none", escalation_type=MIGRATED_TYPE, severity="low",
            source="real", action_params={"moved": moved, "kept": kept, "protected": protected},
            suggested_steps=["Nothing to do: the same addresses stay blocked, in one pair per NIC",
                             "What stayed as it was is named below, with why"],
            reason=(f"BLK2-Q1, a named exception to the mode of {vm} (human_only included) and to I5: its blocks per "
                    "address were moved into its grouped pair — the form only, never a block: no address added, "
                    "none lifted. Moved: " + (", ".join(moved) or "-")
                    + (f". Kept as they were: {'; '.join(kept)}" if kept else "")
                    + (f". Refused by the guard now, moved anyway — still held on Azure, the refusal in force stays "
                       f"(ISO9): {'; '.join(protected)}" if protected else "") + "."))
    except Exception as exc:
        logger.warning("grouped pair: the card of the migration not written (%s)", exc)
