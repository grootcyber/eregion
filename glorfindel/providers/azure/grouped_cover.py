"""The promotion's proof of coverage (BLK2b4, #1822; docs/design/blocage-groupe.md §8, M2576).

Behind the switch `grouped_names.GROUPED`, off: a grouped pair exists only when a test turns it on. A promotion
(« Extend to subnet ») writes the perimeter first, then takes the address out of the VM's grouped pair — and only
once it is proven that the perimeter refuses what that pair refused:

- the addresses the proof covers: the NIC's now and the grouped pair's NIC side read back from Azure (its inbound
  destination, its outbound source) — never the placement's recorded `ips` (BLK2b4b On4: the NIC gains an address,
  a later block writes the grouped pair over it, the recorded ones are stale); a value of that side no host (`*`, a
  range): every address; the NIC unreadable: not proven;
- the perimeter's two rules read back from Azure, each a block of the address in its direction, every port, every
  one of those addresses (`_deny_blocks`);
- on the grouped pair's own NSG: no allow lies between the grouped rule and the perimeter's, in either direction —
  the grouped rule judged as an old rule the perimeter replaces (I4D, `_allows_passed_by_its_replacement`);
- on another NSG (the grouped pair on the NIC's, the perimeter on the subnet's: the traffic passes both, a deny in
  either holds): no allow of the perimeter's NSG before its deny lets the address reach the NIC
  (`_shadowing_rules`, an unknown precedence included).

No proof — a rule unreadable, missing, narrowed or turned, an allow between, the NIC unreadable —: the address stays
in the grouped pair, said; the promotion is partial (§8: « A reste dans la paire de la carte, et c'est dit »).
"""
from __future__ import annotations

import ipaddress

from glorfindel.providers.azure.grouped_lift import _host
from glorfindel.providers.azure.nsg import (
    _allows_passed_by_its_replacement,
    _deny_blocks,
    _prefixes,
    _rule_name,
    _shadowing_rules,
)
from glorfindel.response.ids import _parse_nic_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line


def _rules(network, cache: dict, rg: str, nsg: str) -> list:
    key = (rg.lower(), nsg.lower())
    if key not in cache:
        cache[key] = list(network.security_rules.list(rg, nsg))
    return cache[key]


def _a_host(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def nic_side(theirs: list, pl: dict, now: list[str]) -> list[str] | None:
    """On4: the addresses the grouped pair holds for its NIC — the NIC's now, and its NIC side as Azure holds it
    (the inbound rule's destination, the outbound rule's source). None (every address) when a value there names no
    one host (`*`, a range, a tag) or when none is known."""
    own = {_rule_name(r).lower(): r for r in theirs}
    hosts = {_host(a) for a in now if a}
    for n, side in ((pl["rule"], "destination"), (f'{pl["rule"]}-out', "source")):
        r = own.get(str(n).lower())
        for h in ({_host(v) for v in _prefixes(r, side)} if r is not None else ()):
            if not _a_host(h):
                return None
            hosts.add(h)
    return sorted(hosts) or None


def _now(network, nic: str):
    """On4: the NIC's private addresses read now, every ip-configuration — or the exception that read raised."""
    try:
        rg, name = _parse_nic_resource_id(nic)
        read = network.network_interfaces.get(rg, name)
        return [a for c in (read.ip_configurations or []) if (a := getattr(c, "private_ip_address", None))]
    except Exception as exc:
        return exc


def uncovered(network, cache: dict, perimeter: str, rule: str, ip: str, pl: dict) -> str:
    """Why the perimeter `rule` on `perimeter` (rg/name) is not proven to cover the grouped placement `pl` for `ip`
    — "" when it is. Reads only (the placement's NIC now; each NSG's list once per promotion, `cache`)."""
    p_rg, p_nsg = perimeter.split("/", 1)
    where = f'{pl.get("nsg_rg")}/{pl.get("nsg_name")}/{pl.get("rule")}'
    now = _now(network, str(pl.get("nic_id") or ""))
    if isinstance(now, Exception):
        return (f"{where} kept: its NIC's addresses unreadable now, the perimeter's coverage not proven "
                f"({_first_line(now)[:_ERR_MAX]}) — {ip} stays in the grouped pair (§8)")
    try:
        existing = _rules(network, cache, p_rg, p_nsg)
        same = (p_rg.lower(), p_nsg.lower()) == (str(pl.get("nsg_rg")).lower(), str(pl.get("nsg_name")).lower())
        theirs = existing if same else _rules(network, cache, pl["nsg_rg"], pl["nsg_name"])
    except Exception as exc:
        return f"{where} kept: an NSG unreadable, the perimeter's coverage not proven ({_first_line(exc)[:_ERR_MAX]})"
    ips = nic_side(theirs, pl, now)
    by_name = {_rule_name(r).lower(): r for r in existing}
    perim = {d: by_name.get(n.lower()) for d, n in (("inbound", rule), ("outbound", f"{rule}-out"))}
    if not all(perim[d] is not None and _deny_blocks(perim[d], d, ip, ips) for d in perim):
        return f"{where} kept: the perimeter {perimeter}/{rule} doesn't read back as a block of {ip} — not proven"
    prio = {d: perim[d].priority for d in perim}
    if same:                                  # I4D: the grouped rule judged as an old one the perimeter replaces
        own = {_rule_name(r).lower(): r for r in theirs}
        passed = [a for n in (pl["rule"], f'{pl["rule"]}-out') if (r := own.get(str(n).lower())) is not None
                  for a in _allows_passed_by_its_replacement(existing, r, prio, ips or [])]
    else:                                     # the subnet's NSG: an allow before the perimeter's deny lets it in
        passed = [f.get("rule") or f.get("name") or "?" for f in _shadowing_rules(
            existing, prio, inbound_src=[ip], inbound_dst=ips, outbound_src=ips, outbound_dst=[ip])]
    if passed:
        return (f"{where} kept: an allow lies between it and the perimeter {perimeter}/{rule} "
                f"({', '.join(sorted(set(map(str, passed))))}) — {ip} stays in the grouped pair (§8)")
    return ""
