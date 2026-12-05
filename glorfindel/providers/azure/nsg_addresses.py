"""An NSG rule's address fields, read (out of nsg.py, ISO4b: its 500 lines, A1): what a prefix, a side, may
hold — the prudent reading, an allow's — and what it holds for sure — the strict one, a deny's —, shared by
nsg.py and probation_ports.py, one rule in one place.

Pure functions over the SDK's rule objects (read by attribute): nothing calls Azure.
"""
from __future__ import annotations

import ipaddress

_PLATFORM = ("azureloadbalancer", "azureplatform")   # 168.63.129.16, 169.254.169.254: never an attacker (ISO4)

# The shared address space (RFC 6598): Azure takes it in a VNet's address space, `ipaddress` reads it as not
# private — a card there read as on the internet, an `Internet` deny as cutting it (ISO4b).
_SHARED = ipaddress.ip_network("100.64.0.0/10")
# Azure's `Internet` tag leaves these out: an allow from them is the VNet's, never the internet's.
_NOT_INTERNET = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "fc00::/7", "fe80::/10", "::1/128")) + (_SHARED,)


def _internal(addr) -> bool:
    """An address of a private network — never the internet's, always a VNet's (ISO4b): Python's private ranges,
    and the shared space 100.64.0.0/10 it leaves out. The one reading, card side and attacker side."""
    return addr.is_private or (addr.version == 4 and addr in _SHARED)


def _prefix_covers(prefix: str, ip: str, tags: bool = True) -> bool:
    """Does one NSG address prefix (CIDR, IP, '*', service tag) include this IP?

    Approximations, chosen for the IPs Glorfindel reasons about: `VirtualNetwork` covers internal addresses (a VM's
    own IPs are always in it; `_internal`, 100.64.0.0/10 too), `Internet` covers the others. Other service tags
    (Storage, AzureCloud…) name Azure public ranges the code can't resolve: a public address may be in one, counted
    as covered when `tags` (ISO4, R-B01) — never an internal one, nor a platform tag's (`_PLATFORM`). `tags` False:
    never — a card's side, an isolation's, a deny's (ISO4b). A block's attacker side is read by `_attacker_reach`."""
    p = (prefix or "").strip()
    low = p.lower()
    if low in ("*", "any"):
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if low == "virtualnetwork":
        return _internal(addr)
    if low == "internet":
        return not _internal(addr)
    try:
        return addr in ipaddress.ip_network(p, strict=False)
    except ValueError:
        return tags and not _internal(addr) and not low.startswith(_PLATFORM)


def _side_covers(rule, side: str, ips: list[str] | None, tags: bool = False, own_vnet: bool = False) -> bool:
    """Does the rule's `side` ('source' | 'destination') include one of `ips`?

    ips=None means "any address" (a subnet-wide block has no destination scope). Application security groups can't
    be resolved here: assume they may cover (conservative — flag rather than miss a bypass). `tags`: a service tag
    may hold a public address — never read so on a card's side (ISO4b): a block's attacker side is `_attacker_reach`'s.
    `own_vnet`: `ips` are the card's own addresses — `VirtualNetwork` holds them, whatever their range (a VNet in a
    numerically public one, ISO7a R-A07: `_holds_address`, the isolation's check)."""
    if ips is None:
        return True
    if getattr(rule, f"{side}_application_security_groups", None):
        return True
    values = _values(rule, side)
    if not values:
        return True
    return any(_prefix_covers(v, ip, tags) or (own_vnet and _holds_address(v, ip)) for v in values for ip in ips)


def _side_in_subnet(rule, side: str, prefixes: list[str] | None, ips: list[str]) -> bool | None:
    """A perimeter's protected side (an allow's destination inbound, its source outbound): may it hold an address
    of the subnet the pair protects (ISO12c, R-B18)? True: it may, or covers one of the VM's `ips` there — a group,
    no value, `*`, a tag read as before; False: every value a range or an address, none meeting the subnet's
    `prefixes`; None: not established — its values not proven out of the subnet, its ranges not read. Read as
    « any », an allow toward 192.0.2.0/24 was said to bypass a pair on 10.0.0.0/24."""
    if getattr(rule, f"{side}_application_security_groups", None) or not _values(rule, side):
        return True
    nets = []
    for value in _values(rule, side):
        try:
            nets.append(ipaddress.ip_network(str(value).strip(), strict=False))
        except ValueError:
            return True                       # `*`, `any`, a tag: may hold it (the reading before ISO12c)
    if any(_prefix_covers(str(n), ip, tags=False) for n in nets for ip in ips):
        return True
    try:
        spaces = [ipaddress.ip_network(str(p).strip(), strict=False) for p in prefixes or []]
    except ValueError:
        return None
    if not spaces:
        return None
    return any(n.version == s.version and n.overlaps(s) for n in nets for s in spaces)


def _values(rule, side: str) -> list:
    single = getattr(rule, f"{side}_address_prefix", None)
    return ([single] if single else []) + list(getattr(rule, f"{side}_address_prefixes", None) or [])


def _attacker_reach(rule, side: str, ips) -> str:
    """An allow's attacker side (a block's: the source inbound, the destination outbound) — "yes" it holds one
    of `ips` for sure, "maybe" only a tag's membership is unknown, "" it never does (ISO4b). `ips` None: any
    address; "public": the readiness check, the attacker not known yet — a rule open to ANY internet source (an
    allow from a specific address, admin access, is a deliberate trust choice: not flagged). An application
    security group can't be resolved here: counted as holding it, as before."""
    if ips is None or getattr(rule, f"{side}_application_security_groups", None) or not _values(rule, side):
        return "yes"
    best = ""
    for value in _values(rule, side):
        for ip in ["public"] if ips == "public" else ips:
            reach = _attacker_value(value, ip)
            if reach == "yes":
                return "yes"
            best = best or reach
    return best


def _attacker_value(value: str, ip: str) -> str:
    """One value of an allow's attacker side, toward `ip` (`_attacker_reach`). A tag but `Internet`,
    `VirtualNetwork` and the platform's: "maybe" for a public address, the code can't read its ranges (R-B01).
    `VirtualNetwork`: an internal address is in it; a public one, unless the known address spaces say it is
    out of them (`_vnet_reach`)."""
    low = (value or "").strip().lower()
    if low in ("*", "any"):
        return "yes"
    if ip == "public":
        if low == "virtualnetwork":
            return _vnet_reach(None)
        if not _prefix_open_to_internet(value):
            return ""
        try:
            ipaddress.ip_network(low, strict=False)
            return "yes"
        except ValueError:
            return "yes" if low == "internet" else "maybe"
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ""
    if low == "virtualnetwork":
        return "yes" if _internal(addr) else _vnet_reach(addr)
    if _prefix_covers(value, ip, tags=False):
        return "yes"
    return "maybe" if _prefix_covers(value, ip) else ""


def _vnet_reach(addr) -> str:
    """`VirtualNetwork` toward a public address: Azure's tag holds the VNets' address spaces — numerically public
    ones too —, their peers', the on-premises prefixes. "yes" when the known spaces hold it (the discovery's
    snapshot, read by the block's entry guard, `policy.protection`: no new call); "" when they leave it out and
    can be trusted; "maybe" otherwise — never read, stale, or the list unreadable. `addr` None: the readiness
    check — "maybe" while the list can't be trusted. Peered VNets and on-premises prefixes the discovery doesn't
    list stay out of its reach (docs/azure.md)."""
    try:
        from glorfindel.response.policy import CLIENT, EXPOSED, protection
        held = protection("" if addr is None else str(addr))
    except Exception:
        return "maybe"
    if addr is not None and held.layer in (CLIENT, EXPOSED):
        return "yes"
    return "maybe" if held.degraded else ""


def _holds_address(value: str, ip: str) -> bool:
    """A card's side value holds `ip` for sure: `*`, `any`, `VirtualNetwork` (`ip` is the card's own address,
    always in its VNet's space), or a prefix (an address) that contains it. Never `Internet` (a card in a public
    range is still the VNet's), never another tag (moved from probation_ports.py, ISO4b)."""
    low = (value or "").strip().lower()
    if low in ("*", "any", "virtualnetwork"):
        return True
    try:
        net = ipaddress.ip_network(low, strict=False)
    except ValueError:
        return False                                  # another tag: its ranges are not read here
    try:
        return ipaddress.ip_address(ip) in net
    except ValueError:
        return False


def _holds_card(rule, side: str, ip: str) -> bool:
    """A deny's card side holds the card's address `ip` for sure — the positive rule a deny is read by (LEV4 r4,
    ISO4b), shared by nsg.py and probation_ports.py: no group, a value `_holds_address` proves."""
    if getattr(rule, f"{side}_application_security_groups", None):
        return False                                  # a group: the card may be outside it
    return any(_holds_address(v, ip) for v in _values(rule, side))


def _prefix_open_to_internet(prefix: str) -> bool:
    """`*`, `Internet`, the whole range — or a service tag but VirtualNetwork and the platform's, public ranges (ISO4)."""
    p = (prefix or "").strip().lower()
    try:
        return p in ("*", "any", "internet") or ipaddress.ip_network(p, strict=False).prefixlen == 0
    except ValueError:
        return p not in ("", "virtualnetwork") and not p.startswith(_PLATFORM)


def _names_the_address(rule, side: str, ip: str) -> bool:
    """`*`, `any`, or an explicit prefix holding `ip` on this side — a tag never counts."""
    single = getattr(rule, f"{side}_address_prefix", None)
    for value in ([single] if single else []) + list(getattr(rule, f"{side}_address_prefixes", None) or []):
        text = str(value or "").strip()
        if text.lower() in ("*", "any"):
            return True
        try:
            if ipaddress.ip_address(ip) in ipaddress.ip_network(text, strict=False):
                return True
        except ValueError:
            continue
    return False


def _takes_in(values: list, ip: str) -> bool:
    """An address field that takes `ip` in: empty, `*`, the address, a prefix holding
    it — or a tag (VirtualNetwork…) or a value that can't be read, taken as taking it in:
    the safe side when it decides whether a deny of ours stays (I4A, I5Q — the same rule
    for both). `ip` not an address (`*`, a prefix): any value takes it in."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    for v in [v for v in values if v] or ["*"]:
        if v.strip().lower() in ("*", "any"):
            return True
        try:
            if addr in ipaddress.ip_network(v.strip(), strict=False):
                return True
        except ValueError:
            return True                       # a tag, or unreadable: the safe side
    return False


def _side_is_any(rule, side: str) -> bool:
    single = getattr(rule, f"{side}_address_prefix", None)
    values = ([single] if single else []) + list(getattr(rule, f"{side}_address_prefixes", None) or [])
    return not values or any((v or "").strip().lower() in ("*", "any", "0.0.0.0/0") for v in values)


def _names_every(rule, side: str, ips: list[str] | None, family: list[str] | None = None) -> bool:
    """Our deny read strictly (ISO5): the side names each of `ips` by `*`, `any` or a prefix holding it (`ips`
    empty: `*`, `any` — `0.0.0.0/0` or `::/0` only when each of `family`, the NIC's addresses, is of that family:
    a dual-stack NIC reaches IPv6 past `0.0.0.0/0`). « May cover » (`_side_covers`) never proves it: a group
    leaves it undetermined, read as not holding; no prefix, or a tag, neither (R-D18)."""
    if getattr(rule, f"{side}_application_security_groups", None):
        return False
    if ips:
        return all(_names_the_address(rule, side, ip) for ip in ips)
    single = getattr(rule, f"{side}_address_prefix", None)
    values = ([single] if single else []) + list(getattr(rule, f"{side}_address_prefixes", None) or [])
    whole = {"*", "any"} | {u for u, v6 in (("0.0.0.0/0", False), ("::/0", True))
                            if family and all((":" in a) == v6 for a in family)}
    return any(str(v or "").strip().lower() in whole for v in values)


def _prefixes(rule, side: str) -> tuple:
    single = getattr(rule, f"{side}_address_prefix", None)
    values = ([single] if single else []) + list(getattr(rule, f"{side}_address_prefixes", None) or [])
    return tuple(sorted({(v or "").strip().lower() for v in values}))


def _whole_internet(value: str, ip: str) -> bool:
    """A deny's source the whole internet falls in, toward `ip`: `*`, `any`, `Internet` — or `0.0.0.0/0`,
    `::/0` of `ip`'s family. Read strictly, never ISO4's widening (`_prefix_open_to_internet` counts a public
    tag as open to the internet, which is right for an allow): a deny from `Storage` or `AzureCloud` closes
    that tag's ranges, never the whole internet (LEV4 r3)."""
    low = (value or "").strip().lower()
    if low in ("*", "any", "internet"):
        return True
    family = {"0.0.0.0/0": 4, "::/0": 6}.get(low)
    try:
        return family is not None and ipaddress.ip_address(ip).version == family
    except ValueError:
        return False
