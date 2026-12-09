"""The grouped pair's guards and its reprises (BLK2b2, #1822) — behind the switch `grouped_names.GROUPED`, off.

Jonathan's decisions of 07/12, docs/design/blocage-groupe.md §16:
- BLK2-Q2 (option 1): a grouped pair someone turned into an allow is never written back by an addition — the
  address goes under the pair's second name (I4A), alone, its shadow judged, and that is said (`turned`). The
  reassertion alone puts the pair back to a deny (`block_intent.putting_back`); its lift waits (`kept`, ISO26).
- BLK2-Q5 (option 1): the watch is the authority. On a host with no live watch (`grouped_host` "away", set by the
  CLI), both rules of both names are read before any write: an address no entry of this host's state names
  refuses the grouped gesture — said, with the watch's own command and `--merge-azure-list` (`AwayFromTheWatch`).
  With that flag (`grouped_host` "merge") the union is written, and said (`merged`).
- BLK2-Q6 (option 1): a member whose deny is not on Azure is judged again (`blockable_ip`) before it is written:
  refused, it is left out, its entry's placement on that pair taken off (the entry closed when none is left),
  its `protected_block` card written, and said (`abandoned`). A refusal still in force on Azure stays (ISO9).
- §16, reset and the lift of a deleted VM (M2590): a grouped pair whose NIC now belongs to another VM is never
  written — its addresses protect that VM.
"""
from __future__ import annotations

from glorfindel.providers.azure.grouped_lift import _host, _named, listed
from glorfindel.providers.azure.grouped_names import family, grouped_bases
from glorfindel.providers.azure.nsg import _rule_name
from glorfindel.providers.azure.sdk import _enum_text, _is_not_found
from glorfindel.providers.azure.unblock import _placement_key
from glorfindel.response.block_intent import _key, is_putting_back
from glorfindel.response.ids import _parse_nic_resource_id, _same_id
from glorfindel.response.policy import _ERR_MAX, _first_line, blockable_ip
from glorfindel.response.state import _clear_block_state, _load_block_entries, _update_block_entry


class AwayFromTheWatch(RuntimeError):
    """BLK2-Q5: a grouped gesture refused on a host with no live watch — the pair holds addresses this host's
    state doesn't know (the watch's, elsewhere). Nothing written."""


def away_words(ip: str, where: str, unknown) -> str:
    """The refusal's text: the addresses, the watch's own command, the flag that writes the union."""
    return (f"{where}: the grouped pair holds {', '.join(sorted(unknown))}, which no entry of this host's state "
            f"names — the watch that runs elsewhere placed them, and it is the authority (BLK2-Q5). Nothing is "
            f"written. Run the gesture in the watch's container (`docker exec -it eregion-watch glorfindel …`), or "
            f"again with `--merge-azure-list` to write the union of this host's state and what Azure holds.")


def _known(resource_id: str, vm_name: str) -> set[str]:
    return {_host(str(e.get("ip") or "")) for e in _load_block_entries(resource_id or vm_name)}


def unknown_in(rules, names, known: set[str], ip: str) -> set[str]:
    """The addresses the denies named `names` list (both directions) that `known` doesn't hold, `ip` aside."""
    wanted = {n.lower() for n in names}
    read = set().union(*(listed(r) for r in rules if _rule_name(r).lower() in wanted))
    return read - known - {_host(ip), "*", "any", ""}


class GroupedGuardsMixin:
    """The grouped pair's guards (part of AzureConnector)."""

    grouped_host: str = ""          # "": the watch's host, the authority; "away": refused; "merge": the union said

    # ── BLK2-Q2: a pair turned by someone, at an addition ───────────────────────────────────────────────────
    @staticmethod
    def _turned_half(plan: dict) -> list:
        """The rules of the pair the plan writes (`own`) read on Azure with an access other than deny."""
        own = {n.lower() for n in plan["own"]}
        return [r for r in plan["existing"] if _rule_name(r).lower() in own
                and _enum_text(getattr(r, "access", "")) != "deny"]

    @staticmethod
    def _put_back_here(plan: dict, ip: str, resource_id: str, nsg_rg: str, nsg_name: str) -> bool:
        """The reassertion's rewrite of `ip`, on a pair its own entry places: the only write back to a deny."""
        if not is_putting_back():
            return False
        k = (nsg_rg.lower(), nsg_name.lower(), plan["own"][0].lower())
        return any(_placement_key(p) == k for e in _load_block_entries(resource_id) if e.get("ip") == ip
                   for p in e.get("placements") or [] if isinstance(p, dict))

    def _grouped_plan_turned(self, t: dict, ip: str, nsg_rg: str, nsg_name: str, ip_scoped: bool, assigned: dict,
                             threat_port: int | None, pairs: list, holders: dict, shared: bool, said: dict,
                             resource_id: str) -> dict:
        """`_grouped_plan`, a pair turned into an allow passed over for the next name (BLK2-Q2), said."""
        pairs = list(pairs)
        while True:
            plan = self._grouped_plan(t, ip, nsg_rg, nsg_name, ip_scoped, assigned, threat_port, pairs, holders,
                                      shared)
            turned = self._turned_half(plan)
            if not turned or self._put_back_here(plan, ip, resource_id, nsg_rg, nsg_name):
                return plan
            let = sorted(set().union(*(_named(r) for r in turned)))
            said.setdefault("turned", []).append({"nsg": f"{nsg_rg}/{nsg_name}", "rule": plan["own"][0],
                                                  "addresses": let})
            pairs = [p for p in pairs if p != plan["own"]]
            if not pairs:
                raise RuntimeError(
                    f"NSG {nsg_rg}/{nsg_name}: both grouped pairs of {t['nic_short']} turned into an allow by "
                    f"someone — {ip} is not written over them (BLK2-Q2), nothing is written")

    # ── The readers: a grouped pair's own number ────────────────────────────────────────────────────────────
    def _grouped_number(self, rules, t: dict) -> int | None:
        """The number of the NIC's grouped pair already written (its first inbound deny, the next address goes
        in it): the readiness judges the allows before it there, never at a free number (BLK2b2). None: none."""
        if not t.get("nic_id"):
            return None
        own = [r.priority for r in rules if isinstance(r.priority, int) and isinstance(_rule_name(r), str)
               and self._grouped_of(t, _rule_name(r))
               and _enum_text(getattr(r, "direction", "")) == "inbound"
               and _enum_text(getattr(r, "access", "")) == "deny"]
        return min(own) if own else None

    # ── BLK2-Q5: two writers ────────────────────────────────────────────────────────────────────────────────
    def _away_check(self, targets: list[dict], ip: str, vm_name: str, resource_id: str, said: dict) -> None:
        """Before any write of an addition, on a host with no live watch: each target's NSG (and its other one)
        read, both rules of both grouped names. An address unknown here refuses (`away`), or is said (`merge`)."""
        if not self.grouped_host:
            return
        known = _known(resource_id, vm_name)
        for t in targets:
            names = [n for b in grouped_bases(vm_name, t["nic_id"], family(ip)) for n in (b, f"{b}-out")]
            for rg, nsg in {(t["nsg_rg"], t["nsg_name"]), *(((a["nsg_rg"], a["nsg_name"]),)
                                                            if (a := t.get("alt_nsg")) else ())}:
                unknown = unknown_in(self._network.security_rules.list(rg, nsg), names, known, ip)
                self._away_said(f"{rg}/{nsg}", ip, unknown, said)

    def _away_said(self, where: str, ip: str, unknown: set, said: dict | None) -> None:
        if not unknown:
            return
        if self.grouped_host != "merge":
            raise AwayFromTheWatch(away_words(ip, where, unknown))
        if said is not None:
            said.setdefault("merged", []).extend(a for a in sorted(unknown) if a not in said["merged"])

    def _away_refusal(self, rg: str, nsg: str, rules, names, ip: str, resource_id: str) -> str:
        """The same, at a removal (a lift, the sweep, the reset): the refusal said, "" to go on."""
        if self.grouped_host != "away":
            return ""
        unknown = unknown_in([r for r in rules if r is not None], names, _known(resource_id, ""), ip)
        return away_words(ip, f"{rg}/{nsg}", unknown) if unknown else ""

    # ── BLK2-Q6: judged again before it is written ──────────────────────────────────────────────────────────
    def _rejudge(self, members: list[str], on_azure: set[str], ip: str, key: tuple, vm_name: str,
                 resource_id: str, said: dict) -> list[str]:
        """The members to write: each one whose deny Azure does not hold judged again by the guard at the write —
        refused, it is abandoned (BLK2-Q6). `ip`, judged already, and one Azure holds (ISO9) stay. Direction by
        direction (C3, BLK2b4): a refused member one half alone still holds stays on that half only — noted in
        `on_azure.one_way` (a `Held`), said, its entry kept while that half holds it."""
        halves = getattr(on_azure, "halves", None) or {"in": set(on_azure), "out": set(on_azure)}
        out: list[str] = []
        for m in members:
            h = _host(m)
            if m == ip or (h in halves["in"] and h in halves["out"]):
                out.append(m)
                continue
            try:
                blockable_ip(m)
            except ValueError:
                if held := [d for d in ("in", "out") if h in halves[d]]:     # C3: the refusal in force stays
                    on_azure.one_way[m] = held[0]
                    said.setdefault("one_way", []).append(f"{m} ({'inbound' if held[0] == 'in' else 'outbound'})")
                    out.append(m)
                    continue
                self._abandon(vm_name, resource_id, m, key)
                said.setdefault("abandoned", []).append(m)
                continue
            out.append(m)
        return out

    @staticmethod
    def _abandon(vm_name: str, resource_id: str, ip: str, key: tuple) -> None:
        """`ip`'s placement on the pair `key` taken off its entry; the entry closed when none is left. Its card."""
        from glorfindel.response.grouped_cards import say_abandoned
        ref = resource_id or vm_name
        e = next((x for x in _load_block_entries(ref) if x.get("ip") == ip), None)
        if e is None:
            return
        left = [p for p in e.get("placements") or [] if not (isinstance(p, dict) and _placement_key(p) == key)]
        placing = [p for p in e.get("placing_on") or [] if not (isinstance(p, dict) and _key(p) == key)]
        if left or placing:
            _update_block_entry(ref, ip, placements=left, placing_on=placing)
        else:
            _clear_block_state(ref, ip)
        say_abandoned(resource_id, vm_name, ip, f"{key[0]}/{key[1]}/{key[2]}")

    # ── M2590: a NIC that now belongs to another VM ─────────────────────────────────────────────────────────
    def _nic_elsewhere(self, nic_id: str, resource_id: str, where: str) -> str:
        """Why a grouped pair of this NIC is not written, "" to go on: the NIC attached to another VM (its
        addresses protect that VM), or unreadable. Gone (a 404) or detached: nothing to protect."""
        if not nic_id or not resource_id:
            return ""
        try:
            nic = self._network.network_interfaces.get(*_parse_nic_resource_id(nic_id))
        except Exception as exc:
            if _is_not_found(exc):
                return ""
            return f"{where}: its NIC unreadable, nothing is rewritten ({_first_line(exc)[:_ERR_MAX]})"
        holder = (getattr(getattr(nic, "virtual_machine", None), "id", None) or "").rstrip("/")
        if not holder or _same_id(holder, resource_id):
            return ""
        return (f"{where}: its NIC is now attached to {holder.rsplit('/', 1)[-1]} — the grouped pair protects that "
                f"VM, nothing is rewritten nor deleted, to examine")

