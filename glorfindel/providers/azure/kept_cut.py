"""What a deny on every address, kept for a turned rule behind it, cuts — said (ISO22, R-C15, #390).

The guard every removal by name asks (`turned._turned_guard`, I4C, D79) keeps an isolation's deny on
every address of its side — an older version's `glorfindel-isolation-deny-all`, or ours on an NSG that
governed one VM alone — when one of our rules, turned into an allow by someone, waits behind it for a
NIC its NSG governs: taken off, that NIC was open to whatever the allow lets in. The card named the
turned rule and the address, never that the deny itself still denies the VM holding that address, on
every port of its side. Said here, from what the guard read (the rule, the NIC listing): the ports and
protocol it denies, the peers, as long as no rule before it allows (the priorities are not read here),
the VM that holds the address now (or that it could not be read), that it holds for every NIC its NSG
governs, and the gesture that takes it off. Read-only: nothing here writes, nothing is kept or freed by it.
"""
from __future__ import annotations

from glorfindel.providers.azure.sdk import _enum_text

_ANY = ("*", "any", "0.0.0.0/0")


def _cut_fields(rule, single: str, plural: str) -> list[str]:
    """A rule's values for one field, as Azure gives them: its single form and its list."""
    one = getattr(rule, single, None)
    return [str(v) for v in ([one] if one else []) + list(getattr(rule, plural, None) or []) if v]


def _ports(rule) -> str:
    """The ports it denies: « every port », or the ones it names (a deny narrowed by someone)."""
    ports = _cut_fields(rule, "destination_port_range", "destination_port_ranges")
    proto = _enum_text(getattr(rule, "protocol", "")) or "*"
    kind = "" if proto in ("*", "any") else f"{proto.upper()} "
    if not ports or any(p.strip().lower() in _ANY for p in ports):
        return f"on every {kind}port"
    return f"on {kind}port{'s' if len(ports) > 1 else ''} {', '.join(ports)}"


def _holder(nic_id: str, vm_id: str) -> str:
    """Who holds the address now, as the NIC listing gave it: its NIC's VM, or that it could not be read."""
    nic = (nic_id or "").rstrip("/").rsplit("/", 1)[-1] or "?"
    parts = (vm_id or "").rstrip("/").split("/")
    if len(parts) >= 9 and parts[-2].lower() == "virtualmachines":
        return f"held now by VM {parts[4]}/{parts[-1]} (NIC {nic})"
    return f"the VM holding it could not be read (NIC {nic})"


def cut_said(rule, ip: str, nic_id: str, vms: dict) -> str:
    """The sentence the guard's reason gets for a deny on every address kept (`_cuts_all`): it stays,
    what it denies on which ports (no rule before it allowing), the VM that holds `ip` now (`vms`: NIC id, lowercase → its VM's id, from
    the NIC listing), and the gesture that takes it off."""
    inbound = _enum_text(getattr(rule, "direction", "")) == "inbound"
    side = "source" if inbound else "destination"
    peers = _cut_fields(rule, f"{side}_address_prefix", f"{side}_address_prefixes")
    peer = ("any address" if not peers or any(p.strip().lower() in _ANY for p in peers)
            else ", ".join(peers))
    flows = f"inbound from {peer}" if inbound else f"outbound to {peer}"
    holder = _holder(nic_id, vms.get((nic_id or "").rstrip("/").lower(), ""))
    name = getattr(rule, "name", "") or "this deny"
    return (f". This deny ({name}) stays: it denies {ip} {_ports(rule)}, {flows}, as long as no rule before it "
            f"allows — {holder} — and it holds for every NIC its NSG governs, not that one alone. To take it "
            "off: deal with the turned rule as said above, then run the release (or the reset) again; it "
            "takes this deny off then")
