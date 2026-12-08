"""The admission of a grouped pair, by NSG and by direction (BLK2b4, #1822; docs/design/blocage-groupe.md §10, E5).

Behind the switch `grouped_names.GROUPED`, off. Before the PUTs of a grouped pair, on the reading of its NSG taken
under that NSG's lock (`OneNsgAtATime`, ISO17), the NSG as it will be once written is counted again — the
customer's rules, the isolation's, the perimeters' and the old pairs per address included (a migration writes
before it takes them off, §7) — and refused past a limit, said, nothing written:

- **rules per NSG**: 2,000 — « NSG rules per NSG | 2,000 », Azure subscription and service limits, read on
  07/12/2026; not measured (M3). The former figure, 1000, was never measured either;
- **addresses per side**: 6,000 on the sources of all the NSG's rules, 6,000 on their destinations — « IP addresses
  and ranges specified for source or destination in a security group (The limit applies separately to source and
  destination) | 6,000 », same page; not measured (M2). `*` and a service tag are not counted;
- **addresses per pair**: 200 — a bound of the product, provisional, taken from BLK1's cap per NSG; no capacity of
  Azure attested (M1). The members BLK1 may lift for its cap (§3, E5: an address of the Internet not placed by
  hand) are not held against it: the admission never refuses before BLK1 made room — the pair is written, BLK1's
  next pass lifts the oldest, said.

Every figure here is a HYPOTHESIS, to measure on the bench (M1–M5, §12): BLK2b5 replaces them the day of the
measure.
"""
from __future__ import annotations

import ipaddress

from glorfindel.providers.azure.nsg import _prefixes, _rule_name

RULES_PER_NSG = 2000          # HYPOTHESIS (the limits page, read 07/12/2026), to measure on the bench (M3)
ADDRESSES_PER_SIDE = 6000     # HYPOTHESIS (same page), to measure on the bench (M2)
MEMBERS_PER_PAIR = 200        # a bound of the product, provisional — no capacity of Azure (M1)


class NsgFull(RuntimeError):
    """A grouped pair refused by the admission (§10): the NSG, once written, past a limit. Nothing written."""


def _counted(values) -> int:
    """The IP addresses and ranges among a side's values: `*`, `any` and a service tag are not."""
    n = 0
    for v in values:
        try:
            ipaddress.ip_network(str(v).strip(), strict=False)
        except ValueError:
            continue
        n += 1
    return n


def liftable(entries: list[dict], members, ip: str) -> int:
    """The members BLK1 may lift for its cap (E5): an entry not of the exposed zone, not placed by hand — never
    the address being written. Counted from the state: the policy's layers are BLK1's to read at its pass."""
    from glorfindel.internet_blocks import BY_HAND
    wanted = set(members) - {ip}
    return sum(1 for e in entries if e.get("ip") in wanted and "exposed" not in e and e.get("placed_by") != BY_HAND)


def admit(existing, own: tuple[str, str], inbound: list[str], outbound: list[str], nic_side: list[str],
          where: str, room: int = 0) -> None:
    """Raises NsgFull when the NSG read (`existing`), its pair `own` written with `inbound` (the inbound rule's
    sources), `outbound` (the outbound rule's destinations) and `nic_side`, passes a limit. `room`: the members
    BLK1 may lift (`liftable`)."""
    names = {n.lower() for n in own}
    others = [r for r in existing if _rule_name(r).lower() not in names]
    rules = len(others) + 2
    if rules > RULES_PER_NSG:
        raise NsgFull(f"nsg_full: {where} would hold {rules} rules, past {RULES_PER_NSG} (a hypothesis, to measure "
                      f"on the bench) — the grouped pair is not written, its addresses stay as they are")
    src = sum(_counted(_prefixes(r, "source")) for r in others) + _counted(inbound) + _counted(nic_side)
    dst = sum(_counted(_prefixes(r, "destination")) for r in others) + _counted(nic_side) + _counted(outbound)
    for side, n in (("source", src), ("destination", dst)):
        if n > ADDRESSES_PER_SIDE:
            raise NsgFull(f"nsg_full: {where} would hold {n} addresses on its rules' {side}s, past "
                          f"{ADDRESSES_PER_SIDE} (a hypothesis, to measure on the bench) — the grouped pair is not "
                          "written, its addresses stay as they are")
    widest = max(len(set(inbound)), len(set(outbound)))
    if widest - room > MEMBERS_PER_PAIR:
        raise NsgFull(f"pair_full: {where}, the grouped pair would hold {widest} addresses, past {MEMBERS_PER_PAIR} "
                      "(a bound of the product until measured) and BLK1 can't make room — the grouped pair is not "
                      "written, its addresses stay as they are")
