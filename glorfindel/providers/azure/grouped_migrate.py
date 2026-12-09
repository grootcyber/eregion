"""The migration of a VM's pairs per address into its grouped pair (BLK2b4, #1822; docs/design/blocage-groupe.md §7).

Behind the switch `grouped_names.GROUPED`, off: nothing here runs unless a test turns it on (§14). Jonathan's
decision of 07/12, BLK2-Q1 « Watch partout »: the watch moves the blocks per address it finds into the grouped pair,
in every mode — `human_only` included. A named exception to I5 and to the `human_only` contract: the form only,
never a block — an address goes into the grouped pair only from its own pair per address that Azure holds, whole
and a deny; none is added, none lifted. Said in the log and on the VM's card (`say_migrated`).

- under the VM's lock (`_one_writer`, connector.py), one NSG's lock at a time (ISO17);
- write before remove (E2): the intention first (`placing_on` and `migrating_from`, response/block_intent.py —
  never `placing_at`, which the reassertion resumes as an addition), then the grouped pair written and read back
  (its admission, §10), then its placement persisted beside the old one, and only then the old pair taken off —
  I4A and I4D judged per old pair, on both its names: an old pair an allow separates from the grouped pair stays,
  said (`kept`);
- resumable: a step cut off leaves its mark on the entry; the same path run again is the reprise (the grouped
  pair rewritten as it is, the old one taken off, the marks off);
- what it doesn't move stays as it is, said: an old pair gone (the reassertion's), a half alone, a pair someone
  turned (I4B), an earlier version's name, an NSG that is no longer the NIC's nor its subnet's.
"""
from __future__ import annotations

import logging

from glorfindel.providers.azure.grouped_block import PriorityRangeFull
from glorfindel.providers.azure.grouped_lift import _host, Held, listed
from glorfindel.providers.azure.grouped_limits import admit, liftable
from glorfindel.providers.azure.grouped_names import FIRST, family, grouped_bases, grouped_on, is_grouped_name, LAST
from glorfindel.providers.azure.nsg import (_covers_all_ports, _deny_blocks, _every_source_port, _ip_scoped, _prefixes,
                                           _rule_name, _scope_to_nic)
from glorfindel.providers.azure.nsg_lock import OneNsgAtATime
from glorfindel.providers.azure.perimeter_list import perimeter_movable
from glorfindel.providers.azure.sdk import _enum_text
from glorfindel.providers.azure.unblock import _placement_key
from glorfindel.response.block_intent import done_migrating, note_migrating
from glorfindel.response.ids import _parse_vm_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line, blockable_ip
from glorfindel.response.state import _load_block_entries, _update_block_entry

logger = logging.getLogger("glorfindel.grouped_migrate")


def migratable(entry: dict) -> bool:
    """An entry the migration reads: a block of the VM (`scoped`), no lift nor addition under way."""
    return bool(entry.get("scoped", True)) and not any(entry.get(k) for k in ("unblocking_at", "unblock_failed",
                                                                              "placing_at"))


def old_placements(entry: dict) -> list[dict]:
    """The entry's placements on a pair per address — but one a grouped placement of the entry keeps (`left`: an
    allow between, I4A, a delete refused), never selected again at each pass (F2)."""
    kept = {(str(x.get("nsg") or "").lower(), _pair_base(str(x.get("rule") or "")))
            for g in entry.get("placements") or [] if isinstance(g, dict) and g.get("grouped")
            for x in g.get("left") or [] if isinstance(x, dict)}
    return [p for p in entry.get("placements") or [] if isinstance(p, dict) and p.get("nic_id") and p.get("rule")
            and not p.get("grouped") and not is_grouped_name(str(p["rule"]))
            and (f'{p.get("nsg_rg")}/{p.get("nsg_name")}'.lower(), _pair_base(str(p["rule"]))) not in kept]


def _pair_base(rule: str) -> str:
    rule = rule.lower()
    return rule[:-4] if rule.endswith("-out") else rule


def _same(a: str, b: str) -> bool:
    return str(a or "").rstrip("/").lower() == str(b or "").rstrip("/").lower()


def _pin(plan: dict, own: list) -> None:
    """The grouped pair's numbers as Azure holds them, each half that is there: a migration never moves it (F1) —
    moved up, it would close what an allow before its number lets through."""
    for d, r in zip(("inbound", "outbound"), own):
        if r is not None and isinstance(getattr(r, "priority", None), int) \
                and _enum_text(getattr(r, "direction", "")) == d:
            plan["priority"][d] = r.priority


def _old_half_why(r, d: str, ip: str, nic: list) -> str:
    """Why a half of the old pair is not taken over by the grouped pair — "" when it is a whole deny of `ip` alone
    (BLK2b4 r1) whose NIC side (its destination inbound, its source outbound) holds only addresses of the NIC now
    (BLK2b4b On1): one that names a former address of the NIC, another VM's since on a shared NSG, or `*`, or a
    range, blocks `ip` for more than the grouped pair will — taken off, it opens that flow."""
    if not _deny_blocks(r, d, ip, nic or None) or listed(r) != {_host(ip)}:
        return "its form changed by someone: not a whole block of the address alone"
    side = {_host(v) for v in _prefixes(r, "destination" if d == "inbound" else "source")}
    if nic and not side <= {_host(a) for a in nic}:
        return (f"its NIC side ({', '.join(sorted(side))}) spills past the NIC's addresses now "
                f"({', '.join(sorted(nic))}): moved, it would open what it blocks for another")
    return ""


def _whole_form(r) -> bool:
    """Every protocol, every destination and source port: the form part of `_deny_blocks` (r2 N2)."""
    return (_enum_text(getattr(r, "protocol", "*")) in ("*", "any", "")
            and _covers_all_ports(r) and _every_source_port(r))


class GroupedMigrateMixin:
    """The migration into the grouped pair (part of AzureConnector)."""

    def migrate_grouped(self, resource_id: str) -> dict:
        """BLK2-Q1: the VM's pairs per address moved into its grouped pair, in every mode — the form only."""
        out = {"status": "off", "resource_id": resource_id, "migrated": [], "kept": [], "failed": []}
        if not grouped_on():
            return out
        if self.dry_run:
            return {**out, "status": "dry_run"}
        self._guard_write("migrate_grouped")
        todo = [(e, p) for e in _load_block_entries(resource_id) if migratable(e) for p in old_placements(e)]
        perimeters = [e for e in _load_block_entries(resource_id) if perimeter_movable(e)]   # BLK2b3: into the list
        if not todo and not perimeters:
            return {**out, "status": "nothing"}
        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        for e in perimeters:
            try:
                self._migrate_perimeter(e, vm_name, resource_id, out)
            except Exception as exc:
                out["failed"].append(f'{e["ip"]} {e.get("nsg")}/{e.get("rule")}: {_first_line(exc)[:_ERR_MAX]} — '
                                     "left as it is, tried again")
        targets = self._get_vm_nic_targets(rg, vm_name) if todo else []
        holders = {"vm_nics": {a.lower(): x["nic_short"] for x in targets for a in x.get("private_ips") or []}}
        notes: dict = {"wrote": False, "protected": []}
        for e, p in todo:
            where = f'{e["ip"]} {p.get("nsg_rg")}/{p.get("nsg_name")}/{p["rule"]}'
            try:
                self._migrate_one(e["ip"], p, targets, holders, vm_name, resource_id, where, out, notes)
            except Exception as exc:
                out["failed"].append(f"{where}: {_first_line(exc)[:_ERR_MAX]} — left as it is, tried again")
        if out["migrated"] or notes["wrote"]:     # F2: a pass that moved nothing and wrote nothing says nothing
            from glorfindel.response.grouped_cards import say_migrated
            say_migrated(resource_id, vm_name, out["migrated"], out["kept"], notes["protected"])
        elif out["kept"]:
            logger.info("grouped pair of %s: kept as they were, nothing written: %s", vm_name, "; ".join(out["kept"]))
        out["status"] = "partial" if out["failed"] else "migrated" if out["migrated"] else "kept"
        return out

    @staticmethod
    def _migrate_target(t: dict, p: dict) -> dict | None:
        """The target of the old placement's NSG: its NIC's, or its subnet's (`alt_nsg`, ISO4b). None: neither."""
        if _same(p.get("nsg_rg"), t["nsg_rg"]) and _same(p.get("nsg_name"), t["nsg_name"]):
            return t
        alt = t.get("alt_nsg")
        if alt and _same(p.get("nsg_rg"), alt["nsg_rg"]) and _same(p.get("nsg_name"), alt["nsg_name"]):
            return {**t, "nsg_rg": alt["nsg_rg"], "nsg_name": alt["nsg_name"], "scope": "subnet",
                    "shared_nsg": True, "ip_scoped": True}
        return None

    def _migrate_one(self, ip: str, p: dict, targets: list[dict], holders: dict, vm_name: str, resource_id: str,
                     where: str, out: dict, notes: dict) -> None:
        t = next((x for x in targets if _same(x["nic_id"], p["nic_id"])), None)
        tt = self._migrate_target(t, p) if t else None
        if tt is None:
            out["kept"].append(f"{where}: its NIC or its NSG is no longer the VM's — left as it is")
            return
        bases = {b.lower() for b in self._placement_rule_bases(self._block_rule_prefix(ip), vm_name, t["nic_short"],
                                                                t["nic_id"])}
        if str(p["rule"]).lower() not in bases:
            out["kept"].append(f"{where}: an earlier version's name — left as it is")
            return
        rg, nsg = tt["nsg_rg"], tt["nsg_name"]
        held = OneNsgAtATime()                    # ISO17: one NSG's lock at a time
        try:
            held.take(rg, nsg)
            said: dict = {"dropped": [], "foreign": []}
            plan = self._grouped_plan_turned(tt, ip, rg, nsg, _scope_to_nic(tt), {}, None,
                                             [(b, f"{b}-out") for b in grouped_bases(vm_name, t["nic_id"], family(ip))],
                                             holders, _ip_scoped(tt), said, resource_id)
            self._migrate_on(ip, p, tt, plan, holders, vm_name, resource_id, where, out, notes)
        finally:
            held.release()

    def _migrate_on(self, ip: str, p: dict, t: dict, plan: dict, holders: dict, vm_name: str, resource_id: str,
                    where: str, out: dict, notes: dict) -> None:
        rg, nsg = t["nsg_rg"], t["nsg_name"]
        existing = {_rule_name(r).lower(): r for r in plan["existing"]}
        old = [existing.get(n) for n in (str(p["rule"]).lower(), f'{p["rule"]}-out'.lower())]
        own = [existing.get(n.lower()) for n in plan["own"]]
        held = Held(listed(own[0]), listed(own[1]))       # F1: what Azure holds now, each half its own
        _pin(plan, own)
        entry = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), {})
        grouped = [x for x in entry.get("placements") or [] if isinstance(x, dict) and x.get("grouped")
                   and _same(x.get("nic_id"), p["nic_id"])]
        turned = any(r is not None and _enum_text(getattr(r, "access", "")) != "deny" for r in old)
        nic = list(t["private_ips"] or []) or None
        if not turned and grouped and _deny_blocks(own[0], "inbound", ip, nic) \
                and _deny_blocks(own[1], "outbound", ip, nic):
            # A reprise: the grouped pair already blocks `ip` both ways, whole (r2 N1: a half someone narrowed
            # falls to `_kept_why`) — nothing written, the old pair taken off once each half there is judged, on
            # this NSG and under its own name (On1, On2).
            if why := next((w for d, r in zip(("inbound", "outbound"), old)
                            if r is not None and (w := _old_half_why(r, d, ip, nic or []))), ""):
                out["kept"].append(f"{where}: {why} — left as it is, nothing written")
                return
            placement = {k: v for k, v in grouped[0].items() if k not in ("left", "_gone")}
            self._migrate_off(ip, p, t, plan, holders, vm_name, resource_id, placement, where, out)
            return
        why = self._kept_why(ip, t, plan, old, own, turned)
        if why:                                   # BLK2-Q1: the form only — never a block written here
            out["kept"].append(f"{where}: {why} — left as it is, nothing written")
            return
        in_name, out_name = plan["own"]
        placement = {"nic_id": t["nic_id"], "nsg_rg": rg, "nsg_name": nsg, "scope": t["scope"],
                     "shared_nsg": bool(t.get("shared_nsg", False)), "ips": t["private_ips"], "grouped": True}
        inbound, outbound, nic_side = self._migrate_lists(t, ip, resource_id, rg, nsg, plan, held)   # F1
        note_migrating(vm_name, ip, resource_id, [{"nsg_rg": rg, "nsg_name": nsg, "rule": in_name}], p)   # E2
        notes["wrote"] = True
        self._put_grouped(rg, nsg, in_name, "Inbound", plan["priority"]["inbound"], inbound, nic_side)
        self._put_grouped(rg, nsg, out_name, "Outbound", plan["priority"]["outbound"], nic_side, outbound)
        placement["rule"] = in_name               # read back on both sides: placed (E2)
        self._grouped_shadow(t, ip, plan, placement, entry.get("threat_port"))
        try:                                      # F5: kept on Azure as it was (ISO9), said when refused now
            blockable_ip(ip)
        except ValueError as exc:
            notes["protected"].append(f"{ip}: {_first_line(exc)[:_ERR_MAX]}")
        others = [x for x in entry.get("placements") or [] if not (isinstance(x, dict) and x.get("grouped")
                                                                    and _placement_key(x) == _placement_key(placement))]
        _update_block_entry(resource_id, ip, placements=[*others, placement])   # persisted, the old one kept (M2588)
        self._migrate_off(ip, p, t, plan, holders, vm_name, resource_id, placement, where, out)

    def _migrate_off(self, ip: str, p: dict, t: dict, plan: dict, holders: dict, vm_name: str, resource_id: str,
                     placement: dict, where: str, out: dict) -> None:
        """The old pair taken off (I4A, I4D judged), the entry written once: migrated only when it went (F2). Only
        the names judged (On2): the placement's and its `-out`, never the NIC's other name."""
        left = self._drop_per_address(t, ip, vm_name, t["nsg_rg"], t["nsg_name"], plan, holders, placement,
                                      only=(str(p["rule"]), f'{p["rule"]}-out'))
        if left:
            placement["left"] = left
            out["kept"].extend(f"{where}: {x.get('kind', 'kept')} ({x.get('on', '')})" for x in left)
        if self._migrate_done(ip, p, placement, vm_name, resource_id):
            out["migrated"].append(where)

    @staticmethod
    def _kept_why(ip: str, t: dict, plan: dict, old: list, own: list, turned: bool) -> str:
        """Why the old pair stays as it is, nothing written — "" when the migration moves it (BLK2-Q1)."""
        if turned:
            return "turned into an allow by someone (I4B)"
        if not any(old):
            return "not on Azure, the reassertion's to judge"
        if not all(old):
            return "a half alone, the reassertion's to judge"
        nic = list(t["private_ips"] or [])
        for d, r in zip(("inbound", "outbound"), old):
            if why := _old_half_why(r, d, ip, nic):
                return why
        side = {s.lower() for s in nic or ["*"]}
        for d, r, nic_at in zip(("inbound", "outbound"), own, ("destination", "source")):
            if r is not None and (_enum_text(getattr(r, "direction", "")) != d or set(_prefixes(r, nic_at)) != side):
                return "its grouped pair holds another side of the NIC than the one the migration would write"
            if r is not None and not _whole_form(r):
                return "its grouped pair's form changed by someone (a protocol or a port): the reassertion's to judge"
        names = {_rule_name(r).lower() for r in [*old, *own] if r is not None}
        for d, r in zip(("inbound", "outbound"), old):
            g, o = plan["priority"][d], getattr(r, "priority", None)
            if isinstance(o, int) and g >= o:
                continue                          # after the old pair: I4D's, judged at the delete
            if any(_rule_name(x).lower() not in names and _enum_text(getattr(x, "access", "")) == "allow"
                   and _enum_text(getattr(x, "direction", "")) == d
                   and (not isinstance(o, int) or not isinstance(x.priority, int) or g < x.priority < o)
                   for x in plan["existing"]):
                return "an allow lies between the grouped pair, before it, and the old pair: moved, it would close more"
        return ""

    def _migrate_lists(self, t: dict, ip: str, resource_id: str, nsg_rg: str, nsg_name: str, plan: dict,
                       held: Held) -> tuple[list[str], list[str], list[str]]:
        """F1: what Azure holds in the grouped pair now, half by half, plus `ip` from its old pair — never the
        state's members (one Azure no longer holds is the reassertion's), a foreign address on its half alone
        (F4). Admitted (§10). Raised before any write."""
        if any(n > LAST for n in plan["priority"].values()):
            raise PriorityRangeFull(
                f"priority_range_full: NSG {nsg_rg}/{nsg_name}, no free number from {FIRST} to {LAST} for the "
                f"grouped pair of {t['nic_short']} — nothing is written")
        ips = list(t["private_ips"] or [])
        if not ips and plan["ip_scoped"]:
            raise RuntimeError(f"NIC {t['nic_short']} has no private IP — cannot scope the block on its shared NSG")
        nic_side = ips or ["*"]
        h = _host(ip)
        inbound, outbound = sorted(held.halves["in"] | {h}), sorted(held.halves["out"] | {h})
        admit(plan["existing"], plan["own"], inbound, outbound, nic_side, f"{nsg_rg}/{nsg_name}",
              liftable(_load_block_entries(resource_id), set(inbound) | set(outbound), ip))
        return inbound, outbound, nic_side

    @staticmethod
    def _migrate_done(ip: str, p: dict, placement: dict, vm_name: str, resource_id: str) -> bool:
        """The last step: the old placement out of the entry once its pair is off Azure (`_gone`), kept when it
        stays (an allow between, a delete refused: `left`); the grouped placement as it ended; the mirror moved to
        the grouped pair when it was the old one; the marks off — one write. True: the old placement went."""
        entry = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), {})
        gone = set(placement.get("_gone", []))
        if "_gone" not in placement and not placement.get("left"):
            gone.add(_placement_key(p))           # a reprise: the old pair already off Azure
        final = {k: v for k, v in placement.items() if k != "_gone"}
        placements = [final if isinstance(x, dict) and x.get("grouped") and _placement_key(x) == _placement_key(final)
                      else x for x in entry.get("placements") or []
                      if not (isinstance(x, dict) and _placement_key(x) in gone)]
        mirror = (*str(entry.get("nsg") or "/").lower().split("/", 1), str(entry.get("rule") or "").lower())
        moved = {} if mirror not in gone else {"nsg": f'{final["nsg_rg"]}/{final["nsg_name"]}',
                                               "nsg_scope": final["scope"], "rule": final["rule"]}
        done_migrating(vm_name, ip, resource_id, placements, **moved)
        return _placement_key(p) in gone
