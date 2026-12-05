"""The fact « the same address in another VNet », kept (ISO28, #1738; R-A08, after ISO7a).

ISO7a (fallback_reach.py, `note_same_address`) reads it once, after the fallback's deny bounded to the
NIC's addresses is written on an NSG another VNet shares: `same_address` (each NIC of another VNet with
one of the same addresses — both VMs named, the other's VNet when known) or `same_address_unread` (the
read failed: « not known », never « nobody »). Here, the one source of what is kept and how it is said:
- `kept_same_address`: what the isolation state keeps of it, written by the state's existing write;
- `read_same_address`: what a reader takes back from a state — a state without the fields (written before
  ISO28) reads as before, nothing; a field of another form reads « not known », never « nobody »;
- `same_address_note`: ISO7a's sentence, the same words on every path (the outcome, the notification,
  the cards, the approval, the reassertion's put-back, the console);
- `same_address_said`: the sentence of a state, as a reader says it.

Nothing here reads nor writes Azure.
"""
from __future__ import annotations

KEYS = ("same_address", "same_address_unread")
FIELDS = ("ip", "nsg", "nic", "vm", "for")
UNREADABLE = "the isolation state's record of it is not readable"


def kept_same_address(guard: dict) -> dict:
    """What the isolation state keeps of ISO7a's findings (`guard`): the fields found, none if empty."""
    return {k: list(v) for k in KEYS if (v := (guard or {}).get(k))}


def _entry(f) -> bool:
    return (isinstance(f, dict) and all(isinstance(f.get(k), str) and f[k].strip() for k in FIELDS)
            and isinstance(f.get("vnet", ""), str))


def read_same_address(record) -> dict:
    """The fact as a state holds it. No field: {} (a state written before ISO28 reads as before). A field
    of another form — a list of something else, a string, None — reads « not known » (`UNREADABLE` in
    `same_address_unread`), never as « no other VM »."""
    if not isinstance(record, dict):
        return {}
    found, unread = [], []
    if "same_address" in record:
        v = record["same_address"]
        if isinstance(v, list) and all(_entry(f) for f in v):
            found = [{k: f[k] for k in (*FIELDS, "vnet") if f.get(k)} for f in v]
        else:
            unread.append(UNREADABLE)
    if "same_address_unread" in record:
        v = record["same_address_unread"]
        if isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v):
            unread = [*v, *unread]
        elif UNREADABLE not in unread:
            unread.append(UNREADABLE)
    return {k: v for k, v in (("same_address", found), ("same_address_unread", unread)) if v}


def same_address_note(vm_name: str, facts: dict) -> str:
    """ISO7a's sentence for `facts` (`same_address`, `same_address_unread`): both VMs named, the other's VNet
    when known; « not known » with the reason when the read failed. "" when there is nothing to say."""
    found, unread = facts.get("same_address") or [], facts.get("same_address_unread") or []
    parts = [f"the fallback's deny for {vm_name} (NIC {f['for']}) on {f['nsg']} also cuts {f['vm']} (NIC {f['nic']}), "
             f"which carries the same address {f['ip']} in another VNet" + (f" ({f['vnet']})" if f.get("vnet") else "")
             for f in found]
    if unread:
        parts.append("whether the fallback's deny for " + vm_name + " also cuts a NIC of another VNet with the "
                     "same address is not known (" + "; ".join(unread) + ")")
    return "; ".join(parts)


def same_address_said(vm_name: str, state) -> str:
    """The sentence a reader says of a VM's isolation state: "" for a state that holds nothing of it."""
    return same_address_note(vm_name, read_same_address(state))
