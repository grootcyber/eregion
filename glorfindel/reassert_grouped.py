"""The reassertion of a grouped pair (BLK2b2, #1822; docs/design/blocage-groupe.md §4, §16) — behind its switch, off.

A grouped pair holds every address the VM blocks on that NSG: putting it back for one address puts it back for
all. So:
- **its right is the pair's** (M2589): an address of the pair already put back once by the reassertion
  (`reasserted_at`) has spent the pair's right — another address's disappearance is said, the pair's addresses
  named, never rewritten (they stay open until a human, §4). `human_only` the same, as for any block;
- **a placement cut off** (`placing_at`: the intention written, its read-back never came — a crash) is taken up
  before the marks of an operation stop the pass: the address judged again by the guard at the write
  (`blockable_ip`) — refused, it is abandoned, its entry taken off, its `protected_block` card written; in
  `human_only`, or the pair's right spent, said once (`placing_said`); else written by the reassertion
  (`putting_back`: a pair someone turned is put back to a deny by it alone, BLK2-Q2).
"""
from __future__ import annotations

from datetime import datetime, timezone


def _keys(entry: dict) -> set[tuple[str, str, str]]:
    from glorfindel.response.block_intent import _key
    return {_key(p) for p in entry.get("placements") or [] if isinstance(p, dict) and p.get("grouped")} | {
        _key(p) for p in entry.get("placing_on") or [] if isinstance(p, dict)}


def mates(ref: str, entry: dict) -> list[dict]:
    """The other entries of the VM on a grouped pair this entry names."""
    from glorfindel.response.state import _load_block_entries
    keys = _keys(entry)
    if not keys:
        return []
    return [e for e in _load_block_entries(ref) if e.get("ip") != entry.get("ip") and _keys(e) & keys]


def pair_spent(ref: str, entry: dict) -> list[str]:
    """The addresses of the grouped pair when another of them was put back already (M2589), else [].

    Counted for the whole pair, on purpose: a mate's `reasserted_at` is written on its own entry (another state
    key), yet the put-back rewrote the one list both hold. Conservative: it can only refuse a second put-back
    (said, the addresses named), never allow one the per-address rule would refuse."""
    others = mates(ref, entry)
    if not any(e.get("reasserted_at") for e in others):
        return []
    return sorted({str(entry.get("ip"))} | {str(e.get("ip")) for e in others})


def spent_words(ip: str, vm: str, addresses: list[str]) -> str:
    return (f" Its grouped pair holds {', '.join(addresses)}: put back once already for another of them, it is "
            f"not rewritten again — {', '.join(a for a in addresses if a != ip) or ip} stay open with it until a "
            "human acts (BLK2b2).")


def pair_words(ref: str, entry: dict, ip: str, vm: str, spent: list[str]) -> str:
    """What the card of a grouped address says of its pair (§4): the addresses it holds — its right spent, said."""
    if spent:
        return spent_words(ip, vm, spent)
    others = mates(ref, entry)
    if not others:
        return ""
    held = sorted({ip} | {str(e.get("ip")) for e in others})
    return f" Its grouped pair holds {', '.join(held)}: what is done to the pair reaches each of them (§4)."


def not_carried_words(addresses) -> str:
    """One line of the card of a put-back (BLK2-Q3, « kept and said »): a grouped pair someone turned into an allow,
    put back to a deny — what the allow named past the state's list is not carried over, said by its addresses."""
    if not addresses:
        return ""
    return (f" Not carried into the grouped deny put back: {', '.join(sorted(set(addresses)))}, named by the allow it "
            "had been turned into, with no entry here (BLK2-Q3) — `glorfindel block` adopts one.")


def resume_placing(connector, b: dict, vm: str, rid: str, ip: str, report: list[dict], ref: str,
                   human_only: bool, alert) -> bool:
    """A placement cut off, taken up (see the module). True when handled: the pass goes no further for it."""
    from glorfindel.response.block_intent import putting_back
    from glorfindel.response.grouped_cards import say_abandoned
    from glorfindel.response.policy import blockable_ip
    from glorfindel.response.state import _clear_block_state, _update_block_entry
    from glorfindel.vm_command import group_and_name
    if not b.get("placing_at"):
        return False
    try:
        blockable_ip(ip)
    except ValueError:
        _clear_block_state(ref or vm, ip)
        say_abandoned(rid, vm, ip, "its placement cut off")
        report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "abandoned",
                       "detail": f"{ip}: its placement cut off, refused now by the guard at the write (BLK2-Q6)"})
        return True
    spent = pair_spent(ref or vm, b)
    if human_only or spent or b.get("reasserted_at"):
        if b.get("placing_said") != b.get("placing_at"):
            reason = (f"The block of {ip} on {vm} was cut off while its grouped pair was written (at "
                      f"{b['placing_at']}): Glorfindel does not finish it — `glorfindel block {ip} "
                      f"{group_and_name(rid)} --yes` to finish it, `glorfindel unblock` to drop it."
                      + (spent_words(ip, vm, spent) if spent else ""))
            alert(reason)
            _update_block_entry(ref or vm, ip, placing_said=b["placing_at"])
            report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "escalated", "detail": reason})
        return True
    try:
        with putting_back():
            put = connector.block_suspicious_ip(ip, rid, scope="vm", threat_port=b.get("threat_port"))
    except Exception as exc:
        report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "failed",
                       "detail": f"{ip}: its placement cut off, not finished ({' '.join(str(exc).split())[:200]})"})
        return True
    _update_block_entry(ref or vm, ip, reasserted_at=datetime.now(timezone.utc).isoformat())
    report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "reapplied",
                   "detail": f"The block of {ip} on {vm}, cut off while its grouped pair was written: finished once."
                   + not_carried_words(put.get("not_carried") if isinstance(put, dict) else None)})
    return True
