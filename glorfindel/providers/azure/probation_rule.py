"""The probation's ports rule on Azure (LEV4, #690; docs/design/levee-probation.md §7): planned on the NSGs
the VM will be behind once out of quarantine, placed and read back BEFORE the quarantine is taken off,
taken off at the end. Its plan by content: providers/azure/probation_ports.py.

The NSGs a NIC is behind out of quarantine: its subnet's, then its own — the one the release puts back on a
quarantined NIC (`_planned_origin`, one plan with the release's). The rule lands on its own first, else on
its subnet's; nowhere it can hold without cutting a narrow allow: held (case 7), nothing written.
"""
from __future__ import annotations

import ipaddress
import logging

from glorfindel.providers.azure.probation_ports import (ADMIN_PORTS, PREFIX, admitted, exposure, holds, kept,
                                                        open_ports, plan_nic, read_kept)
from glorfindel.response.ids import _parse_nsg_resource_id, _parse_vm_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line

_probation_log = logging.getLogger(__name__)
PROBATION_PREFIX = f"{PREFIX}-"
# Our per-NIC deny rules, by their names' prefix: what the orphan sweep reads (§7.3).
OURS_PREFIXES = ("glorfindel-iso-", "glorfindel-block-", PROBATION_PREFIX)


def probation_entries(unreadable: bool = False) -> list:
    """The probation states as the sweeps read the other states: [{"resource_id", "placements"}] — or, with
    `unreadable`, the labels of those that can't be read (then nothing is an orphan: SEC3)."""
    from glorfindel import probation
    states, bad = probation.recorded()
    if unreadable:
        return [f"{probation.PROBATION_DIR.name}/"] if bad else []
    return [{"resource_id": s.get("resource_id"), "placements": probation.placements(s)} for s in states]


class ProbationRuleMixin:
    """The ports rule of a probation (part of AzureConnector)."""

    @staticmethod
    def _probation_kept(resource_id: str) -> set[str] | None:
        """The names of the VM's ports rule a probation still holds (`glorfindel reset` leaves them: the
        probation's end takes them off); None when its state can't be read (then none is taken off)."""
        from glorfindel import probation
        state = probation.load(resource_id)
        if state and state.get("status") == probation.UNREADABLE:
            return None
        return {str(n).lower() for p in probation.placements(state) for n in p.get("names") or []}

    def _probation_chain(self, t: dict) -> list[tuple[str, str]]:
        """(rg, nsg) a NIC is behind inbound once out of quarantine, in Azure's order: subnet, then NIC."""
        from glorfindel.response.state import _UNKNOWN, _recorded_original
        if t.get("subnet_unreadable"):
            raise RuntimeError(f'{t["nic_short"]}: the subnet\'s network group cannot be read')
        chain = [tuple(t["subnet_nsg"])] if t.get("subnet_nsg") else []
        own = t.get("own_nsg_id")
        if t.get("quarantine"):
            recorded = _recorded_original(t["nic_id"])
            p = {**t["quarantine"], "nic_id": t["nic_id"],
                 **({} if recorded is _UNKNOWN else {"original_nsg_id": recorded})}
            own = self._planned_origin(p)
        if own:
            rg, name = _parse_nsg_resource_id(own)
            if (rg.lower(), name.lower()) not in {(a.lower(), b.lower()) for a, b in chain}:
                chain.append((rg, name))
        return chain

    def plan_probation_rule(self, resource_id: str) -> dict:
        """Where the rule goes, read only: {"needed", "placed" (it can be placed), "why", "ports",
        "placements"}. Anything unreadable: needed and not placeable, said — never « not needed »."""
        try:
            self._ensure_clients()
            rg, vm_name = _parse_vm_resource_id(resource_id)
            targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
        except Exception as exc:
            return _ports_held(f"the VM's network cards cannot be read ({_first_line(exc)[:_ERR_MAX]})")
        cache: dict = {}
        taken: dict = {}
        placements, whys, ports = [], [], set()
        for t in targets:
            try:
                chain = self._probation_chain(t)
            except Exception as exc:
                return _ports_held(f"{t['nic_short']}: {_first_line(exc)[:_ERR_MAX]}")
            read = []
            for nsg_rg, nsg_name in chain:
                rules = self._list_rules(cache, nsg_rg, nsg_name)
                if rules is None:
                    return _ports_held(f"{nsg_rg}/{nsg_name}: its rules cannot be read")
                read.append((f"{nsg_rg}/{nsg_name}", rules))
            name = self._placement_rule_base(PREFIX, vm_name, t["nic_short"], t["nic_id"])
            ips = list(t.get("private_ips") or [])
            if not ips:
                return _ports_held(f"{t['nic_short']}: no private address read")
            plan = plan_nic(read, ips, name, taken)
            ports |= set(plan.get("ports") or ())
            if not plan["needed"]:
                continue
            if plan.get("why"):
                whys.append(f"{t['nic_short']}: {plan['why']}")
                continue
            nsg_rg, nsg_name = plan["nsg"].split("/", 1)
            taken.setdefault(plan["nsg"], []).append(plan["priority"])
            placements.append({"nic_id": t["nic_id"], "nsg_rg": nsg_rg, "nsg_name": nsg_name, "names": [name],
                               "priority": plan["priority"], "ips": ips, "ports": plan["ports"],
                               "narrow": kept(plan.get("narrow") or {})})
        if whys:
            return {**_ports_held("; ".join(whys)), "ports": sorted(ports)}
        return {"needed": bool(placements), "placed": True, "why": "", "ports": sorted(ports),
                "placements": placements}

    def place_probation_rule(self, resource_id: str, before_write=None) -> dict:
        """The rule placed where `plan_probation_rule` says, then read back. `before_write(placements)`: the
        probation's state written with them FIRST (§7.5) — raising, nothing is written. {"status": "placed" |
        "not_needed" | "held" | "dry_run", "placements", "why", "ports"}; held: what was written is taken off
        again (the quarantine still holds the VM) — except at the reassertion's put-back (PRB3, the probation
        active: the VM out of its quarantine), where every rule placed stays placed and is said left."""
        if self.dry_run:
            return {"status": "dry_run", "placements": [], "why": "", "ports": list(ADMIN_PORTS)}
        self._guard_write("start_probation")
        plan = self.plan_probation_rule(resource_id)
        if plan.get("why") or not plan.get("placed"):
            return {"status": "held", "placements": [], "why": plan.get("why") or "?", "ports": plan.get("ports")}
        placements = plan.get("placements") or []
        if not placements:
            return {"status": "not_needed", "placements": [], "why": "", "ports": []}
        if before_write is not None:
            before_write(placements)
        lifted = self._probation_lifted(resource_id)
        written: list[dict] = []
        for p in placements:
            try:
                self._put_probation_rule(p)
            except Exception as exc:
                # PRB1: a write that raised may have landed all the same (a 429 after it, its answer lost), or
                # a suspended probation's rule of the same name may stand there already (§6.5). Read not
                # absent — present, or the read failing too —, it is left on the NSG and said left: the state
                # keeps it named (the held lift's probation suspended, its end takes it off; the reassertion's
                # rule stays placed). Never taken off unread, never said « cancelled » while it stands.
                read = {n: self._rule_state(p["nsg_rg"], p["nsg_name"], n) for n in p["names"]}
                kept = [f"{p['nsg_rg']}/{p['nsg_name']}/{n}: its write answered an error, read {s}"
                        for n, s in read.items() if s != "absent"]
                return self._probation_rollback(written, f"{p['nsg_rg']}/{p['nsg_name']}: the rule cannot be "
                                                f"written ({_first_line(exc)[:_ERR_MAX]})", plan, kept, lifted)
            written.append(p)
        cache: dict = {}
        for p in placements:
            rules = self._list_rules(cache, p["nsg_rg"], p["nsg_name"])
            wrong = "its network group cannot be read again" if rules is None else holds(
                rules, p["ips"], p["names"][0], p["priority"], read_kept(p.get("narrow")),
                p.get("ports") or ADMIN_PORTS)
            if wrong:
                return self._probation_rollback(written, f"{p['nsg_rg']}/{p['nsg_name']}: {wrong}", plan, lifted=lifted)
        return {"status": "placed", "placements": placements, "why": "", "ports": plan.get("ports")}

    def _put_probation_rule(self, p: dict) -> None:
        from azure.mgmt.network.models import SecurityRule
        from glorfindel.providers.azure.sdk import _finished
        name = p["names"][0]
        rule = SecurityRule(name=name, protocol="Tcp", access="Deny", direction="Inbound", priority=p["priority"],
                            source_address_prefix="Internet", source_port_range="*",
                            destination_address_prefixes=list(p["ips"]),
                            destination_port_ranges=[str(x) for x in ADMIN_PORTS],
                            description="Eregion probation: administration ports closed from the Internet (LEV4)")
        _finished(self._network.security_rules.begin_create_or_update(p["nsg_rg"], p["nsg_name"], name, rule),
                  f"rule {name}")

    @staticmethod
    def _probation_lifted(resource_id: str) -> bool:
        """PRB3: not a lift — the VM out of its quarantine, the reassertion putting its rule back. Only a lift
        known as one (its probation read `pending`: both lifts prepare it so, just before placing, §7.5) takes
        off what it wrote; any other status — active, the state absent or unreadable — is read as a put-back:
        nothing it placed is taken off, its administration ports never opened from the Internet again by our
        own hand (the safe side when the state can't say)."""
        from glorfindel import probation
        return (probation.load(resource_id) or {}).get("status") != "pending"

    def _probation_rollback(self, written: list[dict], why: str, plan: dict, kept: list[str] | None = None,
                            lifted: bool = False) -> dict:
        """The writes that answered taken off again; `kept` (PRB1): rules left on purpose, said left. `lifted`
        (PRB3): none taken off — each stays placed, said left, the state keeping it named (§7.5)."""
        if lifted:
            left = [f"{p['nsg_rg']}/{p['nsg_name']}/{n}: placed, kept (the VM is out of its quarantine)"
                    for p in written for n in p["names"]]
        else:
            left = self.remove_probation_rule("", written).get("failed") or []
        left += list(kept or [])
        return {"status": "held", "placements": [], "why": why + (f" (left: {'; '.join(left)})" if left else ""),
                "ports": plan.get("ports"), "left": left}

    def remove_probation_rule(self, resource_id: str, placements) -> dict:
        """Each rule of `placements` taken off, and read gone: {"removed", "failed"}. A rule still read, or
        not readable, is failed — never said removed (§7.5)."""
        removed, failed = [], []
        if self.dry_run:
            return {"removed": [f"{p['nsg_rg']}/{p['nsg_name']}/{n}" for p in placements or []
                                for n in p.get("names") or []], "failed": [], "dry_run": True}
        self._guard_write("end_probation")
        self._ensure_clients()
        for p in placements or []:
            for n in p.get("names") or []:
                where = f"{p['nsg_rg']}/{p['nsg_name']}/{n}"
                err = self._delete_rule(p["nsg_rg"], p["nsg_name"], n)
                if err:
                    failed.append(err)
                elif (state := self._rule_state(p["nsg_rg"], p["nsg_name"], n)) != "absent":
                    failed.append(f"{where}: still read ({state})")
                else:
                    removed.append(where)
        return {"removed": removed, "failed": failed}

    def probation_rule_state(self, resource_id: str, placements) -> str:
        """'present' (every rule there, in its place) | 'absent' (one is gone) | 'displaced' (every rule there,
        but out of its place: a wide allow now before it, a narrow source of the chain now passed after it, the
        rule rewritten — LEV4 r1; its card's addresses changed, its NSG no longer on the card's way, a card the
        internet reaches with no rule — LEV4 r2) | 'unknown' (a read failed)."""
        self._ensure_clients()
        states = [self._rules_state(p["nsg_rg"], p["nsg_name"], list(p.get("names") or []))
                  for p in placements or []]
        if "absent" in states:
            return "absent"
        return "unknown" if "unknown" in states else self._probation_precedence(resource_id, placements)

    def _probation_precedence(self, resource_id: str, placements) -> str:
        """Each card of the VM read again as the placing read it, NOW: 'present' | 'displaced' | 'unknown'.
        A card's rules each read by `holds` with the narrow sources its chain admits now (an office opened
        since counts; one closed since no longer holds the rule back) — and first, aimed at the card's
        addresses as they are now, on an NSG still on its way (a subnet changed, an NSG swapped). A card with
        no rule (added since): displaced when the internet reaches one of its administration ports."""
        try:
            rg, vm_name = _parse_vm_resource_id(resource_id)
            targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
        except Exception:
            return "unknown"
        mine: dict[str, list] = {}
        for p in placements or []:
            mine.setdefault(str(p.get("nic_id") or "").lower(), []).append(p)
        if not set(mine) <= {str(t["nic_id"]).lower() for t in targets}:
            return "unknown"                                   # a card gone from the VM: not read as in place
        cache: dict = {}
        for t in targets:
            seen = self._card_precedence(cache, vm_name, t, mine.get(str(t["nic_id"]).lower(), []))
            if seen != "present":
                return seen
        return "present"

    def _card_precedence(self, cache: dict, vm_name: str, t: dict, placements: list) -> str:
        try:
            chain = self._probation_chain(t)
        except Exception:
            return "unknown"
        reads = [self._list_rules(cache, nsg_rg, nsg_name) for nsg_rg, nsg_name in chain]
        ips = list(t.get("private_ips") or [])
        if any(r is None for r in reads) or not ips:
            return "unknown"
        if not placements:
            name = self._placement_rule_base(PREFIX, vm_name, t["nic_short"], t["nic_id"])
            if plan_nic([(f"{a}/{b}", r) for (a, b), r in zip(chain, reads)], ips, name)["needed"]:
                return _displaced(t["nic_short"], "the internet reaches it and no rule of the probation aims at it")
            return "present"
        on_way = {(a.lower(), b.lower()) for a, b in chain}
        for p in placements:
            where = f"{p['nsg_rg']}/{p['nsg_name']}/{p['names'][0]}"
            if _addresses(p.get("ips")) != _addresses(ips):
                return _displaced(where, f"it aims at {', '.join(p.get('ips') or [])}, the card is now {', '.join(ips)}")
            if (p["nsg_rg"].lower(), p["nsg_name"].lower()) not in on_way:
                return _displaced(where, "its network group no longer carries the card")
            keep = frozenset(str(n).lower() for n in p.get("names") or [])
            rules = self._list_rules(cache, p["nsg_rg"], p["nsg_name"])
            if rules is None:
                return "unknown"
            seen = [exposure(r, p["ips"], keep) for r in reads]
            wrong = holds(rules, p["ips"], p["names"][0], p["priority"], admitted(seen), open_ports(seen))
            if wrong:
                return _displaced(where, wrong)
        return "present"


def _addresses(ips) -> set[str]:
    out = set()
    for ip in ips or []:
        try:
            out.add(str(ipaddress.ip_address(str(ip).strip())))
        except ValueError:
            out.add(str(ip).strip().lower())
    return out


def _displaced(where: str, why: str) -> str:
    _probation_log.warning("probation rule %s displaced: %s", where, why)
    return "displaced"


def _ports_held(why: str) -> dict:
    return {"needed": True, "placed": False, "why": why, "ports": list(ADMIN_PORTS), "placements": []}
