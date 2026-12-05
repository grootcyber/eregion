"""A block's rule name, and how every reader of our rules tells one (ISO19, #1717, R-B14).

An IPv4 address is named as it always was: `glorfindel-block-<the address, its dots and slashes dashed>`.
An IPv6 address kept its `:` that way, a name Azure refuses (its documented rule: letters, digits, `_`, `.`,
`-`; 80 characters at most) — its block failed. It is named by a token of 26 characters instead, the
address whole in base32hex (`0-9a-v`, 5 bits each, 130 for its 128): no `:`, no `-`, in lowercase.

- on a subnet's NSG (a perimeter, no NIC in it): `glorfindel-block-<token>` (43 characters, 47 with `-out`);
- on a NIC's: `glorfindel-block-<token>-<the NIC's mark>` (76, 80 with `-out`) — no VM name in it: the
  address and the mark fill the 80, and the mark (the NIC's hash, 32 hex) is what proves a rule the NIC's;
- its second name (I4A, a first pair held by a rule someone turned): the token of the address plus 2^128,
  the same mark — 76 too, its first character 8 to f where the first name's is 0 to 7.

Each name is the address whole: two addresses never share one (a cut, or a hash of a few characters, gave
two neighbours of an attacker's /64 one name). No IPv4 name reads as an IPv6 one, nor the reverse: the IPv4
form has a `-` within its first four characters, the token none in 26. An IPv4 address written as IPv6
(`::ffff:a.b.c.d`) is named as that IPv4 (SEC2b), whatever way it is written. The token is decoded back by
`int(token, 32)`. HYPOTHESIS: Azure's rule on a rule's name is the documented one, never measured on the bench.
"""
from __future__ import annotations

import ipaddress
import re

BLOCK_PREFIX = "glorfindel-block-"
_BASE32HEX = "0123456789abcdefghijklmnopqrstuv"         # base32hex: int(token, 32) reads it back
_TOKEN = 26
_SECOND = 1 << 128                                    # the second name's token: past every address
_V4 = r"\d{1,3}(?:-\d{1,3}){3}(?:-\d{1,2})?"

# A block's name with no VM nor NIC in it: an older version's VM block, or a perimeter's.
_PLAIN_BLOCK = re.compile(rf"^glorfindel-block-(?:{_V4}|[0-7][0-9a-v]{{{_TOKEN - 1}}})(?:-out)?$")
# A block's name on a NIC: the IPv4 form, then the VM, the NIC and its mark (any of the versions' forms) …
_VM_V4 = re.compile(rf"^glorfindel-block-{_V4}-(?P<rest>.+?)(?:-out)?$")
# … or the IPv6 form: its token (first or second name), the NIC's mark, nothing else.
_VM_V6 = re.compile(rf"^glorfindel-block-(?P<token>[0-9a-f][0-9a-v]{{{_TOKEN - 1}}})-[0-9a-f]{{32}}(?:-out)?$",
                    re.IGNORECASE)
_V6_PREFIX = re.compile(rf"^glorfindel-block-[0-7][0-9a-v]{{{_TOKEN - 1}}}$")
_V6_BASE = re.compile(rf"^(?P<head>glorfindel-block-)(?P<token>[0-7][0-9a-v]{{{_TOKEN - 1}}})-(?P<mark>[0-9a-f]{{32}})$")


def _token(n: int) -> str:
    digits = []
    for _ in range(_TOKEN):
        n, d = divmod(n, 32)
        digits.append(_BASE32HEX[d])
    return "".join(reversed(digits))


def block_rule_prefix(ip: str) -> str:
    """The name of the block of `ip` before any NIC's part: an IPv4's as ever, an IPv6's its token."""
    try:
        addr = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        addr = None
    if addr is not None and addr.version == 6:
        if addr.ipv4_mapped is None:
            return BLOCK_PREFIX + _token(int(addr))
        ip = str(addr.ipv4_mapped)
    return f"{BLOCK_PREFIX}{ip.replace('.', '-').replace('/', '-')}"


def vm_block_prefix(name: str) -> str | None:
    """The prefix of a block's name on a NIC (`block_rule_prefix` of its address — an IPv6 second name's
    read back to its first), None when `name` is no such name."""
    if m := _VM_V4.match(name):
        return name[: m.start("rest") - 1]
    if m := _VM_V6.match(name):
        return BLOCK_PREFIX + _token(int(m["token"], 32) % _SECOND)
    return None


def v6_base(prefix: str, mark: str) -> str | None:
    """An IPv6 block's name on a NIC (`prefix` its first token's): the address and the NIC's mark, nothing
    between — the 80 characters hold no VM name. None for any other prefix."""
    return f"{prefix}-{mark}" if _V6_PREFIX.match(prefix) else None


def v6_second(base: str) -> str | None:
    """An IPv6 block's second name on a NIC (I4A): its token past 2^128, the same mark. None for any other."""
    if m := _V6_BASE.match(base):
        return f"{m['head']}{_token(int(m['token'], 32) + _SECOND)}-{m['mark']}"
    return None
