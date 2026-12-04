"""The probation's ports rule, planned (LEV4, #690; docs/design/levee-probation.md §7): where a deny of the
administration ports from Internet goes in an NSG, read by content — pure functions over the SDK's rule
objects, nothing calls Azure.

The rule: inbound, Deny, source `Internet`, destination the NIC's private addresses, TCP 22, 3389, 5985,
5986. Placed only where the VM is exposed (an allow open to the internet reaches one of those ports), at the
first free priority after every narrow allow of the customer that reaches them (at most a /24 in IPv4, a /64
in IPv6, Q10 — never cut) and before the first wide allow (else it closes nothing). A wide allow before a
narrow one: no such priority — the lift is held (case 7), never a rule that cuts what the customer opened on
purpose. Two NSGs (the subnet's, the NIC's): a source one of them admits narrowly passes the other by whatever
allow lets it through there, wide or not — the deny comes after that one too, or that NSG is set aside; none
left: held. Glorfindel never writes an allow. A deny of the customer closes a port to the whole internet only
when each of its fields is certain (`_closes_for_all`, LEV4 r4): any other deny lets the reading go on.
"""
from __future__ import annotations

import ipaddress

from glorfindel.providers.azure.nsg import _prefix_open_to_internet, _rule_covers_port, _rule_name, _side_covers
from glorfindel.providers.azure.sdk import _enum_text

PREFIX = "glorfindel-probation"
ADMIN_PORTS = (22, 3389, 5985, 5986)
NARROW_V4, NARROW_V6 = 24, 64               # Q10: at most a /24, a /64
PRIORITY_MIN, PRIORITY_MAX = 100, 4096
# Azure's `Internet` tag leaves these out: an allow from them is the VNet's, never the internet's.
_NOT_INTERNET = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "fc00::/7", "fe80::/10", "::1/128"))
# Ours that the lift takes off, or that a run of this rule left: never read as the customer's.
_OURS = ("glorfindel-iso-", f"{PREFIX}-")


def _net(value: str):
    try:
        return ipaddress.ip_network(str(value or "").strip(), strict=False)
    except ValueError:
        return None


def _internet(net) -> bool:
    return not any(net.version == n.version and net.subnet_of(n) for n in _NOT_INTERNET)


def _narrow(net) -> bool:
    return net.prefixlen >= (NARROW_V4 if net.version == 4 else NARROW_V6)


def _sources(rule) -> list[str]:
    single = getattr(rule, "source_address_prefix", None)
    return [v for v in ([single] if single else []) + list(getattr(rule, "source_address_prefixes", None) or []) if v]


def source_kind(rule) -> tuple[str, list]:
    """("wide", []) — open to the internet: `*`, `Internet`, a public tag, a public prefix wider than a /24
    (/64); ("narrow", [networks]) — public prefixes within Q10's bound, the customer's chosen addresses;
    ("inside", []) — the VNet's, an application group, private ranges: never the internet."""
    if getattr(rule, "source_application_security_groups", None):
        return "inside", []
    values = _sources(rule) or ["*"]
    narrow = []
    for v in values:
        net = _net(v)
        if net is None:
            if _prefix_open_to_internet(v):
                return "wide", []
            continue                                  # VirtualNetwork, the platform's tags
        if not _internet(net):
            continue
        if not _narrow(net):
            return "wide", []
        narrow.append(net)
    return ("narrow", narrow) if narrow else ("inside", [])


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


def _tcp(rule) -> bool:
    return _enum_text(getattr(rule, "protocol", "") or "*") in ("*", "any", "tcp")


def _inbound(rules, ignore: frozenset[str]) -> list:
    """The NSG's inbound TCP rules by priority, ours left out (`_OURS`, `ignore`)."""
    out = []
    for r in rules or []:
        name = (_rule_name(r) or "").lower()
        if name.startswith(_OURS) or name in ignore:
            continue
        if _enum_text(getattr(r, "direction", "")) != "inbound" or not _tcp(r):
            continue
        if isinstance(getattr(r, "priority", None), int):
            out.append(r)
    return sorted(out, key=lambda r: r.priority)


def _reaches(rule, port: int, ip: str) -> bool:
    """The rule may apply to `ip` on `port` (a group, a tag may hold it): an allow read the prudent way. A deny
    stops a reading only by `_certain`, `_closes_for_all`."""
    return _rule_covers_port(rule, port) and _side_covers(rule, "destination", [ip], tags=True)


def _ranges(rule, side: str) -> list[str]:
    single = getattr(rule, f"{side}_port_range", None)
    values = ([single] if single is not None else []) + list(getattr(rule, f"{side}_port_ranges", None) or [])
    return [str(v).strip().lower() for v in values if str(v).strip()]


def _range_holds(value: str, port: int | None) -> bool:
    """One port range holds `port` for sure — every port when `port` is None; unreadable: never."""
    if value in ("*", "any"):
        return True
    lo, _, hi = value.partition("-")
    try:
        lo, hi = int(lo), int(hi or lo)
    except ValueError:
        return False
    return (lo, hi) == (0, 65535) if port is None else lo <= port <= hi


def _holds_address(value: str, ip: str) -> bool:
    """A destination value holds `ip` for sure: `*`, `any`, `VirtualNetwork` (`ip` is the card's private
    address, always in its VNet's space), or a prefix (an address) that contains it."""
    low = (value or "").strip().lower()
    if low in ("*", "any", "virtualnetwork"):
        return True
    net = _net(low)
    if net is None:
        return False                                  # another tag: its ranges are not read here
    try:
        return ipaddress.ip_address(ip) in net
    except ValueError:
        return False


def _to_card(rule, ip: str) -> bool:
    """The rule's destination holds `ip` for sure."""
    if getattr(rule, "destination_application_security_groups", None):
        return False                                  # a group: the card may be outside it
    single = getattr(rule, "destination_address_prefix", None)
    values = ([single] if single else []) + list(getattr(rule, "destination_address_prefixes", None) or [])
    return any(_holds_address(v, ip) for v in values)


def _certain(rule, ip: str, port: int) -> bool:
    """Every field but the source holds the flow to `ip` on `port` for sure: TCP (or any), every source port,
    the destination port, the card's address (`*`, `any`, `VirtualNetwork`, a prefix that contains it — never a
    group, never another tag). A field unread, unreadable or partial: not for sure (LEV4 r4, r5)."""
    if not _tcp(rule) or not _to_card(rule, ip):
        return False
    if not any(_range_holds(v, None) for v in _ranges(rule, "source")):
        return False                                  # from some source ports only: the others get through
    return any(_range_holds(v, port) for v in _ranges(rule, "destination"))


def _closes_for_all(rule, ip: str, port: int) -> bool:
    """A deny closes `port` of `ip` to the whole internet only when each of its fields is certain: `_certain`,
    and its source the whole internet (`_whole_internet`), never a group. Any other deny closes a part of it, or
    can't tell: the reading goes on — at worst a rule more, never a port left open in silence (LEV4 r4)."""
    if not _certain(rule, ip, port):
        return False
    if getattr(rule, "source_application_security_groups", None):
        return False                                  # its members only, never the whole internet
    return any(_whole_internet(v, ip) for v in _sources(rule))


def exposure(rules, ips: list[str], ignore: frozenset[str] = frozenset()) -> dict:
    """Per administration port, the priority of the first wide allow that reaches one of `ips` from the
    internet before any deny closes it — {port: priority}; a port absent is closed in this NSG. And the
    narrow sources each port admits (`narrow`, {port: [networks]}), read up to that deny — after a wide
    allow too."""
    wide: dict[int, int] = {}
    narrow: dict[int, list] = {}
    rows = _inbound(rules, ignore)
    for port in ADMIN_PORTS:
        for ip in ips:
            for r in rows:
                if not _reaches(r, port, ip):
                    continue
                access = _enum_text(getattr(r, "access", ""))
                kind, nets = source_kind(r)
                if access == "deny":
                    if _closes_for_all(r, ip, port):
                        break                         # closed to the whole internet here, each field certain
                    continue                          # a part of it, or can't tell: the rest may reach it
                if access != "allow":
                    continue
                if kind == "wide":
                    # The first one opens the port; read on: a narrow allow after it is the customer's
                    # all the same, and a deny before it would cut it (§7.2, « allow large avant étroite »).
                    wide.setdefault(port, r.priority)
                    continue
                seen = narrow.setdefault(port, [])
                seen += [n for n in nets if n not in seen]
    return {"wide": wide, "narrow": narrow}


def admitted(reads) -> dict[int, list]:
    """The narrow sources the chain admits, per port: the union of each NSG's `exposure(...)["narrow"]`."""
    out: dict[int, list] = {}
    for e in reads:
        for port, nets in (e.get("narrow") or {}).items():
            seen = out.setdefault(int(port), [])
            seen += [n for n in nets if n not in seen]
    return out


def open_ports(reads) -> list[int]:
    """The administration ports the internet reaches through the whole chain: open (a wide allow first) in
    each NSG's `exposure(...)`."""
    return [p for p in ADMIN_PORTS if all(p in e["wide"] for e in reads)]


def kept(narrow: dict) -> dict[str, list[str]]:
    """`admitted(...)` as the state keeps it (JSON): {"22": ["203.0.113.0/24"], …}."""
    return {str(p): [str(n) for n in nets] for p, nets in sorted(narrow.items()) if nets}


def read_kept(stored) -> dict[int, list]:
    """`kept(...)` read back. A list (no port said): admitted on every port — the prudent way."""
    if isinstance(stored, list):
        nets = [n for n in (_net(x) for x in stored) if n is not None]
        return {p: list(nets) for p in ADMIN_PORTS} if nets else {}
    out: dict[int, list] = {}
    for port, values in (stored.items() if isinstance(stored, dict) else ()):
        try:
            out[int(port)] = [n for n in (_net(x) for x in values or ()) if n is not None]
        except (TypeError, ValueError):
            continue
    return out


def _covers_net(rule, net) -> str:
    """'all' — the rule's source holds the whole `net`; 'part' — some of it, or can't tell (a tag); ''."""
    if getattr(rule, "source_application_security_groups", None):
        return ""
    best = ""
    for v in _sources(rule) or ["*"]:
        low = v.strip().lower()
        if low in ("*", "any", "internet"):
            return "all"
        other = _net(v)
        if other is None:
            if _prefix_open_to_internet(v):
                best = best or "part"                 # a public tag: may hold it
            continue
        if other.version != net.version:
            continue
        if net.subnet_of(other):
            return "all"
        if other.overlaps(net):
            best = "part"
    return best


def floor(rules, ips: list[str], narrow: dict, ignore: frozenset[str] = frozenset()) -> int:
    """The priority our deny must come after: the last allow this NSG passes a narrow source on — `narrow`,
    {port: [networks]}, the sources the NIC's chain admits narrowly on each port (`admitted`). Under it, the
    deny would cut what the customer opened on purpose (Q10). On a port the chain admits the source on, any
    allow that passes it here counts, a wide one too: the customer named it in an NSG of the chain, and here
    that allow is its way through (two NSGs: LEV4 r1). On a port the chain never admits it on, a wide allow
    that passes it is the internet's: closing it is the rule's purpose, never a cut — read on past it."""
    return _floor(rules, ips, narrow, ignore)[0]


def _floor(rules, ips: list[str], narrow: dict, ignore: frozenset[str] = frozenset()) -> tuple[int, int | None]:
    """`floor(...)`, and the first allow that passes a narrow source here but can't be read for certain on the
    card (`_certain`: a group, another tag, a field partial) — the reading went on past it; None: no such allow.
    What `plan_nic` says when the lift is held (LEV4 r5)."""
    lo, unsure = 0, None
    rows = _inbound(rules, ignore)
    nets: list = []
    for values in narrow.values():
        nets += [n for n in values if n not in nets]
    for net in nets:
        for port in ADMIN_PORTS:
            named = net in narrow.get(port, ())
            for ip in ips:
                for r in rows:
                    if not _reaches(r, port, ip):
                        continue
                    cover = _covers_net(r, net)
                    if not cover:
                        continue
                    access = _enum_text(getattr(r, "access", ""))
                    if access == "allow" and not named and source_kind(r)[0] == "wide":
                        continue                      # the internet's: read on, a narrow one may follow
                    certain = _certain(r, ip, port)
                    if access == "allow":
                        lo = max(lo, r.priority)
                        if not certain:
                            unsure = r.priority if unsure is None else min(unsure, r.priority)
                    if cover == "all" and certain:
                        break                         # the whole net, every other field certain
    return lo, unsure


def free_priority(rules, lo: int, hi: int, keep: frozenset[str] = frozenset(), taken=()) -> int | None:
    """The first priority above `lo` and under `hi` no inbound rule holds (but `keep`, ours to rewrite)."""
    used = {r.priority for r in rules or [] if _enum_text(getattr(r, "direction", "")) == "inbound"
            and (_rule_name(r) or "").lower() not in keep and isinstance(getattr(r, "priority", None), int)}
    used |= set(taken)
    for p in range(max(lo + 1, PRIORITY_MIN), min(hi, PRIORITY_MAX + 1)):
        if p not in used:
            return p
    return None


def plan_nic(chain: list[tuple[str, list]], ips: list[str], name: str, taken: dict | None = None) -> dict:
    """Where this NIC's rule goes. `chain`: [(nsg key, its rules)] in the order Azure evaluates them inbound
    (the subnet's, then the NIC's own); `taken`: {nsg key: priorities this plan already holds there}.
    {"needed": False} — no administration port reaches it from the internet (an NSG of its chain closes them
    all); {"needed": True, "nsg": key, "priority": p, "ports": [...]}; or {"needed": True, "why": …} — no
    place: the lift is held (case 7)."""
    taken = taken or {}
    keep = frozenset({name.lower()})
    if not chain:
        return {"needed": True, "ports": list(ADMIN_PORTS),
                "why": "no network group carries the NIC once out of quarantine: nowhere to put the rule"}
    reads = [(k, rules, exposure(rules, ips, keep)) for k, rules in chain]
    ports = open_ports([e for _, _, e in reads])
    if not ports:
        return {"needed": False, "ports": []}
    narrow = admitted([e for _, _, e in reads])
    whys = []
    for k, rules, e in reversed(reads):               # the NIC's own first, then its subnet's
        hi = min(e["wide"][p] for p in ports)
        lo, unsure = _floor(rules, ips, narrow, keep)
        if lo == hi and unsure is not None and unsure < hi:
            whys.append(f"{k}: the allow at {unsure} lets through a source the chain admits narrowly but can't be "
                        f"read for certain on the NIC (a group, a tag, a partial field), and the wide allow at {hi} "
                        "lets that source through too: a deny before it may cut it")
            continue
        if lo >= hi:
            whys.append(f"{k}: a wide allow at {hi} comes before a narrow one" + (
                f" at {lo}" if lo > hi else " (it lets through a source the chain admits narrowly: a deny "
                                            "before it cuts it)"))
            continue
        p = free_priority(rules, lo, hi, keep, taken.get(k, ()))
        if p is None:
            whys.append(f"{k}: no free priority between {lo} and {hi}")
            continue
        return {"needed": True, "nsg": k, "priority": p, "ports": ports, "lo": lo, "hi": hi, "narrow": narrow}
    return {"needed": True, "ports": ports, "why": "; ".join(whys)}


def holds(rules, ips: list[str], name: str, priority: int, narrow: dict, ports=ADMIN_PORTS) -> str:
    """The rule read back: '' when it is there as written, after every allow a narrow source of the chain
    passes (`narrow`, as `floor` reads it) and before every wide one on `ports` — the ones the chain leaves
    open (`open_ports`): a wide allow on a port another NSG of the chain closes reaches nothing (LEV4 r2) —;
    else what is wrong."""
    mine = next((r for r in rules or [] if (_rule_name(r) or "").lower() == name.lower()), None)
    if mine is None:
        return "the rule is not there"
    if (_enum_text(getattr(mine, "access", "")) != "deny" or _enum_text(getattr(mine, "direction", "")) != "inbound"
            or mine.priority != priority
            or [v.strip().lower() for v in _sources(mine)] != ["internet"]
            or not all(_certain(mine, ip, p) for ip in ips for p in ADMIN_PORTS)):
        return "the rule read back is not the one written"
    keep = frozenset({name.lower()})
    wide = {p: at for p, at in exposure(rules, ips, keep)["wide"].items() if p in ports}
    if wide and priority >= min(wide.values()):
        return f"a wide allow at {min(wide.values())} comes before it"
    lo = floor(rules, ips, narrow, keep)
    if priority <= lo:
        return f"a narrow allow at {lo} comes after it"
    return ""
