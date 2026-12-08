"""The grouped block's names, its numbers and its switch (BLK2b1, #1822; docs/design/blocage-groupe.md §1, §6, §14).

One deny pair per NIC on an NSG for every address the VM blocks: its inbound rule's sources the addresses, its
destinations the NIC's private addresses — the outbound rule the reverse. Named
`glorfindel-block-vm-<the VM, cut to 23>-<the NIC's mark>` (`-out` for the outbound one), its second name (I4A)
`glorfindel-block-vm-<the VM, cut to 21>-b-<the mark>`; an IPv6 list under `glorfindel-block-vm6-` (22 and 20).
After the prefix, `vm`: never a digit nor an IPv6 token — no reader of an address's name (`block_names.py`: an
IPv4 starts with a digit, a token has no `-` in its 26 characters) reads a grouped name as an address's, nor the
reverse. The mark is the NIC's (`_nic_mark`): what proves a rule the NIC's, as for every pair of ours.

The switch: `GROUPED`, off. Read from no configuration — `glorfindel-config.yaml` refuses a key it doesn't know,
`block_grouped` among them (tests/unit/test_grouped_block.py): only this lot's tests turn it on, and BLK2b2
turns it on once its guards hold (E1 to E6, §13), then takes it away. Off, a block writes today's pair per
address, and every reader reads both forms.

The numbers: from 200 to 999 by 1 (Q29's bound, §6) — a pair beyond 999 is refused and said, nothing written.
Today's step of 10 stays while the switch is off.

The perimeter of a subnet, once grouped (BLK2b3, BLK2-Q4 option 2): one list per NSG, ours —
`glorfindel-block-perimeter-<the NSG's fingerprint>` (`-out`), an IPv6 list `glorfindel-block-perimeter6-`. The
fingerprint alone, never a name of the customer's: 16 hexadecimal characters of the SHA-256 of « rg/name » in
lowercase. After the prefix, `p`: no reader of an address's name reads it as one, nor as a VM's grouped pair.
"""
from __future__ import annotations

import hashlib
import ipaddress
import re

from glorfindel.providers.azure.nsg import _nic_mark, MARK_SIZE

GROUPED = False                  # BLK2b1: off — no configuration reads it (§14)

FIRST = 200
LAST = 999                       # Q29's bound: past it, refused and said (§6)

_HEADS = {4: "glorfindel-block-vm", 6: "glorfindel-block-vm6"}
_PERIMETER = re.compile(r"^glorfindel-block-perimeter6?-[0-9a-f]{16}(?:-out)?$", re.IGNORECASE)
_NAME = re.compile(r"^glorfindel-block-vm6?-(?P<vm>.+)-(?P<mark>[0-9a-f]{%d})(?:-out)?$" % MARK_SIZE, re.IGNORECASE)


def grouped_on() -> bool:
    """The switch (BLK2b1): False everywhere but in its own tests."""
    return GROUPED


def block_step() -> int:
    """The step of a block pair's number: 1 once grouped (800 places from 200 to 999, §6), 10 as today."""
    return 1 if grouped_on() else 10


def block_numbers() -> range:
    """The numbers a block pair may take: 200 to 999 by 1 once grouped (§6), 200 to 3999 by 10 as today."""
    return range(FIRST, LAST + 1) if grouped_on() else range(FIRST, 4000, 10)


def family(ip: str) -> int:
    """4 or 6: the list an address goes in (an IPv4 written as IPv6 is that IPv4's, SEC2b)."""
    addr = ipaddress.ip_address(ip.strip())
    if addr.version == 6 and addr.ipv4_mapped is not None:
        return 4
    return addr.version


def grouped_bases(vm_name: str, nic_id: str, fam: int = 4) -> tuple[str, str]:
    """The NIC's two grouped bases on an NSG: its first, then its second (I4A, a first pair held by a rule someone
    turned). 80 characters at most with `-out`, lowercase as every name of ours."""
    head, mark = _HEADS[fam], _nic_mark(nic_id)
    room = 80 - 4 - len(head) - 2 - MARK_SIZE
    return (f"{head}-{vm_name[:room]}-{mark}".lower(), f"{head}-{vm_name[:room - 2]}-b-{mark}".lower())


def is_grouped_name(name: str) -> bool:
    """A grouped pair's rule (either name, either direction)."""
    return bool(_NAME.match(name or ""))


def grouped_mark(name: str) -> str | None:
    """The NIC's mark a grouped name ends with, None for any other name."""
    m = _NAME.match(name or "")
    return m["mark"].lower() if m else None


def perimeter_base(nsg_rg: str, nsg_name: str, fam: int = 4) -> str:
    """The inbound name of the NSG's perimeter list (BLK2b3): its fingerprint alone, `-out` for the outbound one."""
    print_ = hashlib.sha256(f"{nsg_rg}/{nsg_name}".lower().encode()).hexdigest()[:16]
    return f"glorfindel-block-perimeter{'6' if fam == 6 else ''}-{print_}"


def is_perimeter_list(name: str) -> bool:
    """A rule of an NSG's perimeter list (either direction, either family)."""
    return bool(_PERIMETER.match(name or ""))
