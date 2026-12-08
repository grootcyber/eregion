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

from glorfindel.providers.azure.grouped_names import family, grouped_bases, grouped_on, is_grouped_name
from glorfindel.providers.azure.nsg import _ip_scoped, _rule_name, _scope_to_nic
from glorfindel.providers.azure.nsg_lock import OneNsgAtATime
from glorfindel.providers.azure.sdk import _enum_text
from glorfindel.providers.azure.unblock import _placement_key
from glorfindel.response.block_intent import done_migrating, note_migrating
from glorfindel.response.ids import _parse_vm_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line
from glorfindel.response.state import _load_block_entries, _update_block_entry

logger = logging.getLogger("glorfindel.grouped_migrate")


def migratable(entry: dict) -> bool:
    """An entry the migration reads: a block of the VM (`scoped`), no lift nor addition under way."""
    return bool(entry.get("scoped", True)) and not any(entry.get(k) for k in ("unblocking_at", "unblock_failed",
                                                                              "placing_at"))


def old_placements(entry: dict) -> list[dict]:
    """The entry's placements on a pair per address."""
    return [p for p in entry.get("placements") or [] if isinstance(p, dict) and p.get("nic_id") and p.get("rule")
            and not p.get("grouped") and not is_grouped_name(str(p["rule"]))]


def _same(a: str, b: str) -> bool:
    return str(a or "").rstrip("/").lower() == str(b or "").rstrip("/").lower()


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
        if not todo:
            return {**out, "status": "nothing"}
        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        targets = self._get_vm_nic_targets(rg, vm_name)
        holders = {"vm_nics": {a.lower(): x["nic_short"] for x in targets for a in x.get("private_ips") or []}}
        for e, p in todo:
            where = f'{e["ip"]} {p.get("nsg_rg")}/{p.get("nsg_name")}/{p["rule"]}'
            try:
                self._migrate_one(e["ip"], p, targets, holders, vm_name, resource_id, where, out)
            except Exception as exc:
                out["failed"].append(f"{where}: {_first_line(exc)[:_ERR_MAX]} — left as it is, tried again")
        from glorfindel.response.grouped_cards import say_migrated
        say_migrated(resource_id, vm_name, out["migrated"], out["kept"])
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
                     where: str, out: dict) -> None:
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
            self._migrate_on(ip, p, tt, plan, holders, vm_name, resource_id, where, out)
        finally:
            held.release()

    def _migrate_on(self, ip: str, p: dict, t: dict, plan: dict, holders: dict, vm_name: str, resource_id: str,
                    where: str, out: dict) -> None:
        rg, nsg = t["nsg_rg"], t["nsg_name"]
        existing = {_rule_name(r).lower(): r for r in plan["existing"]}
        old = [existing.get(n) for n in (str(p["rule"]).lower(), f'{p["rule"]}-out'.lower())]
        entry = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), {})
        grouped = [x for x in entry.get("placements") or [] if isinstance(x, dict) and x.get("grouped")
                   and _same(x.get("nic_id"), p["nic_id"])]
        whole = all(r is not None and _enum_text(getattr(r, "access", "")) == "deny" for r in old)
        if not whole:
            if not any(old) and grouped:          # a reprise: the old pair already off, its placement left
                self._migrate_done(ip, p, grouped[0], vm_name, resource_id)
                out["migrated"].append(where)
            else:                                 # BLK2-Q1: the form only — never a block written here
                why = ("not on Azure, the reassertion's to judge" if not any(old)
                       else "a half alone, or turned into an allow by someone (I4B)")
                out["kept"].append(f"{where}: {why} — left as it is, nothing written")
            return
        in_name, out_name = plan["own"]
        note_migrating(vm_name, ip, resource_id, [{"nsg_rg": rg, "nsg_name": nsg, "rule": in_name}], p)   # E2
        placement = {"nic_id": t["nic_id"], "nsg_rg": rg, "nsg_name": nsg, "scope": t["scope"],
                     "shared_nsg": bool(t.get("shared_nsg", False)), "ips": t["private_ips"], "grouped": True}
        said: dict = {"dropped": [], "foreign": []}
        inbound, outbound, nic_side = self._grouped_lists(t, ip, vm_name, resource_id, rg, nsg, plan, said)
        self._put_grouped(rg, nsg, in_name, "Inbound", plan["priority"]["inbound"], inbound, nic_side)
        self._put_grouped(rg, nsg, out_name, "Outbound", plan["priority"]["outbound"], nic_side, outbound)
        placement["rule"] = in_name               # read back on both sides: placed (E2)
        self._grouped_shadow(t, ip, plan, placement, entry.get("threat_port"))
        others = [x for x in entry.get("placements") or [] if not (isinstance(x, dict) and x.get("grouped")
                                                                    and _placement_key(x) == _placement_key(placement))]
        _update_block_entry(resource_id, ip, placements=[*others, placement])   # persisted, the old one kept (M2588)
        left = self._drop_per_address(t, ip, vm_name, rg, nsg, plan, holders, placement)
        if left:
            placement["left"] = left
            out["kept"].extend(f"{where}: {x.get('kind', 'kept')} ({x.get('on', '')})" for x in left)
        self._migrate_done(ip, p, placement, vm_name, resource_id)
        out["migrated"].append(where)

    @staticmethod
    def _migrate_done(ip: str, p: dict, placement: dict, vm_name: str, resource_id: str) -> None:
        """The last step: the old placement out of the entry once its pair is off Azure (`_gone`), kept when it
        stays (an allow between, a delete refused: `left`); the grouped placement as it ended; the mirror moved to
        the grouped pair when it was the old one; the marks off — one write."""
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
