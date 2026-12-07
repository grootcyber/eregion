"""Who a block's rule aims at besides its NIC (I4A, I4D): the rules of a pair that rewritten would change
another VM's flows, the allows turned behind our deny, who holds an address now (moved from blocks.py, BLK2b1:
blocks.py at its cap of 500 lines). The isolation reads `_also_cuts` too.
"""
from __future__ import annotations

from glorfindel.providers.azure.nsg import _prefixes, _rule_name, _takes_in
from glorfindel.providers.azure.sdk import _enum_text
from glorfindel.providers.azure.turned import _waits_for
from glorfindel.response.policy import _first_line


class BlockHoldersMixin:
    """The holders of a block's addresses (part of AzureConnector)."""

    def _left_on_others(self, rule, t: dict, shared: bool, nsg_key: str, holders: dict,
                        pairs: list[tuple[str, str]]) -> list[dict]:
        """A rule of this NIC's block that rewritten (or taken off) would change another
        VM's flows (I4A), aimed at an address that is no longer the NIC's — another VM's
        now, or nobody knows (A0) — or at any address, on an NSG others share:
        - one someone turned into an allow: rewritten, that VM was cut off (seed 8675, the
          old address handed to a new VM);
        - our deny, while a rule of this NIC's turned into an allow waits behind it for
          that address, on an NSG of the NIC (_turned_behind): lifted, it let that allow
          open that VM (seed 42 at 2 000). Otherwise our deny is never one: rewritten, it
          only gives back what it cut.
        Nobody's address: rewritten as before."""
        deny = _enum_text(getattr(rule, "access", "")) == "deny"
        direction = _enum_text(getattr(rule, "direction", ""))
        side = "destination" if direction == "inbound" else "source"
        mine = {a.lower() for a in t["private_ips"] or []}
        out = []
        for addr in _prefixes(rule, side) or ("*",):
            if addr in mine or (deny and not self._turned_behind(t, direction, addr, holders, pairs)):
                continue
            if addr in ("*", "any", "0.0.0.0/0"):
                on = "toutes les cartes derrière ce NSG" if shared else None
            else:
                on = self._address_holder(addr, t["nic_id"], holders)
            if on:
                out.append({"nsg": nsg_key, "rule": _rule_name(rule), "to": addr, "on": on,
                            "kind": "deny" if deny else "turned"})
        return out

    def _turned_behind(self, t: dict, direction: str, addr: str, holders: dict,
                       pairs: list[tuple[str, str]]) -> bool:
        """A rule of this NIC's block (by its names), on an NSG of the NIC, turned into an
        allow that takes `addr` in, in this direction: the address, any, a prefix holding
        it, or a tag (`_takes_in`: a tag or an unreadable value counts as yes). The NSGs
        unreadable: unknown, read as yes — keeping our deny never opens anything (A0).
        Listed once per NIC. Or any of our rules turned, on an NSG that governs the NIC
        holding the address now (_waits_for, I4B: the unblock's and the release's guard)."""
        key = ("turned", t["nic_id"])
        if key not in holders:
            names = {n.lower() for pair in pairs for n in pair}
            found: list | None = []
            try:
                for v in self._nic_nsg_views(t):
                    for r in self._network.security_rules.list(v["nsg_rg"], v["nsg_name"]):
                        if _rule_name(r).lower() in names and _enum_text(getattr(r, "access", "")) != "deny":
                            d = _enum_text(getattr(r, "direction", ""))
                            found.append((d, list(_prefixes(r, "destination" if d == "inbound" else "source"))))
            except Exception:
                found = None
            holders[key] = found
        found = holders[key]
        if found is None:
            return True
        return (any(d == direction and _takes_in(values, addr) for d, values in found)
                or _waits_for(self._network, holders.setdefault("world", {}),
                              "destination" if direction == "inbound" else "source", addr, t["nic_id"]))

    def _address_holder(self, addr: str, nic_id: str, holders: dict) -> str | None:
        """Who holds this address now, this NIC aside: VM names; None for nobody; an
        unknown said as such, never as nobody (A0). The NICs listed once per block."""
        if "map" not in holders:
            try:
                found: dict[str, set] = {}
                for nic in self._network.network_interfaces.list_all():
                    if nic.id.rstrip("/").lower() == nic_id.rstrip("/").lower():
                        continue
                    vm = getattr(getattr(nic, "virtual_machine", None), "id", None) or nic.id
                    for c in nic.ip_configurations or []:
                        if a := getattr(c, "private_ip_address", None):
                            found.setdefault(a.lower(), set()).add(vm.rstrip("/").rsplit("/", 1)[-1])
                holders["map"] = found
            except Exception as exc:
                holders["map"], holders["error"] = None, _first_line(exc)
        if holders["map"] is None:
            return f"inconnu (cartes illisibles : {holders['error']})"
        if "/" in addr or not addr[:1].isdigit():
            return "inconnu (une plage ou une étiquette, pas une adresse)"
        return ", ".join(sorted(holders["map"].get(addr, ()))) or None

    def _also_cuts(self, rule, t: dict, holders: dict, vm_nics: dict) -> str:
        """I4D's review: what a deny of ours, kept, covers on its NIC side that is no longer
        the NIC's address, and who holds it now — the VM it cuts off, said (as `drop_failed`
        says it); another NIC of the same VM (`vm_nics`: address → NIC), said as such. The
        isolation's as the block's."""
        side = "destination" if _enum_text(getattr(rule, "direction", "")) == "inbound" else "source"
        mine = {a.lower() for a in t["private_ips"] or []}
        said = []
        for addr in _prefixes(rule, side) or ("*",):
            if addr in mine:
                continue
            if addr in vm_nics:
                said.append(f"{addr}, à {vm_nics[addr]} de la même VM")
                continue
            on = ("toutes les cartes derrière ce NSG" if addr in ("*", "any", "0.0.0.0/0")
                  else self._address_holder(addr, t["nic_id"], holders))
            said.append(f"{addr}, à {on}, qu'il coupe" if on else f"{addr}, à personne")
        return " ; ".join(said)
