"""The grouped block: one deny pair per NIC on an NSG, every address the VM blocks in it (BLK2b1, #1822).

Behind the switch `grouped_names.GROUPED`, off: nothing here runs unless a test turns it on (§14). Its rules, from
docs/design/blocage-groupe.md:
- the list written comes from the state, under the VM's lock (`_one_writer`, connector.py) — never from the rule
  read on Azure alone (§2): one the state places is never lost; an address read in the pair that no entry names
  is kept if the guards leave it, never adopted, and said (`foreign`, BLK2-Q3) — grouped_lift.py;
- an address being added, or whose lift did not end (`unblocking_at`, `unblock_failed`), stays in the list: only
  the address lifted leaves it (§2);
- every member passes the form's guard, in both directions: one host (`single_host_ip`), never one of the NIC's
  own addresses — a member that fails it is left out and said (§9). The protection layer judges only the address
  added (SEC2): one protected since stays in the list, never lifted alone (ISO9);
- the intention first (`placing_at`, `placing_on`, response/block_intent.py), then the PUT, then the read-back of
  the exact content of both rules — after a raise too (E4) —, and only then the placement (E2);
- the numbers from 200 to 999 by 1; a pair past 999 refused and said, nothing written (§6). Each direction keeps
  its own number: a rewrite never moves a deny down (I5R, `_pair_priorities`);
- the shadow judged for the address added, at the number written (§5); the address's own pair per address on
  that NSG taken off once the grouped pair holds it, unless an allow lies between (I4D);
- the NIC's side its private addresses; the joker only for a NIC without one, on an NSG it doesn't share (L24).
The lift, the unblock's sweep and the reset on a grouped pair: grouped_lift.py.
"""
from __future__ import annotations

from glorfindel.providers.azure.grouped_names import block_numbers, family, FIRST, grouped_bases, grouped_mark, LAST
from glorfindel.providers.azure.nsg import (
    _allows_passed_by_its_replacement,
    _bypass_unsure,
    _describe_left,
    _ip_scoped,
    _nic_mark,
    _prefixes,
    _report_block_shadowing,
    _rule_name,
    _scope_to_nic,
    _shadowing_rules,
)
from glorfindel.providers.azure.nsg_lock import OneNsgAtATime
from glorfindel.providers.azure.grouped_limits import admit, liftable
from glorfindel.providers.azure.grouped_lift import _form, _named, grouped_members, Held, judge_foreign, listed
from glorfindel.providers.azure.sdk import _enum_text, _finished
from glorfindel.providers.azure.unblock import _placement_key
from glorfindel.response.block_intent import done_placing, note_placing
from glorfindel.response.policy import _first_line, blockable_ip, PartialActionError
from glorfindel.response.state import _load_block_entries, _save_block_state, _update_block_entry


class PriorityRangeFull(RuntimeError):
    """No number left from 200 to 999 for a grouped pair on an NSG (§6): refused, nothing written."""


def _one_or_list(which: str, values) -> dict:
    values = list(values)
    return {which: "*"} if values == ["*"] else {f"{which}s": values}


class GroupedBlockMixin:
    """The grouped pair (part of AzureConnector)."""

    _block_numbers = staticmethod(block_numbers)

    @staticmethod
    def _grouped_of(t: dict, name: str) -> bool:
        """A grouped pair's rule of this NIC: its name ends with the NIC's mark (§1)."""
        return grouped_mark(name) == _nic_mark(t["nic_id"])

    def _block_ip_grouped(self, ip: str, resource_id: str, rg: str, vm_name: str,
                          threat_port: int | None = None, exposed: dict | None = None) -> dict:
        """`block_suspicious_ip`'s scope vm with the switch on: `ip` added to the grouped pair of every NIC."""
        ip = blockable_ip(ip)                     # whoever calls: the protection layer on the address added (SEC2)
        targets = self._get_vm_nic_targets(rg, vm_name)
        holders: dict = {"vm_nics": {a.lower(): x["nic_short"] for x in targets for a in x.get("private_ips") or []}}
        placements: list[dict] = []
        assigned: dict[str, set] = {}
        said: dict[str, list] = {"dropped": [], "foreign": []}
        self._away_check(targets, ip, vm_name, resource_id, said)     # BLK2-Q5: before any write
        for t in targets:
            try:
                placement = self._grouped_on_nic(t, ip, vm_name, resource_id, holders, assigned, threat_port,
                                                 exposed, said)
            except Exception as exc:
                if not placements:
                    raise
                first = placements[0]
                _save_block_state(vm_name, ip, resource_id, nsg=f'{first["nsg_rg"]}/{first["nsg_name"]}',
                                  nsg_scope=first["scope"], rule=first["rule"], scoped=True,
                                  placements=self._without_gone(placements), partial=True, threat_port=threat_port,
                                  exposed=exposed)
                raise PartialActionError(
                    f"Partial block of {ip} on {vm_name}: {len(placements)}/{len(targets)} NIC(s) covered, "
                    f"failed on {t['nic_short']} ({_first_line(exc)}). The pairs already written stay and are "
                    f"recorded — `glorfindel unblock {ip} <resource_id>` to take them off.",
                    cause=exc, covered=[p["rule"] for p in placements], failed_nic=t["nic_short"]) from exc
            placements.append(placement)
        first = placements[0]
        gone = {g for p in placements for g in p.get("_gone", [])}
        _save_block_state(vm_name, ip, resource_id, nsg=f'{first["nsg_rg"]}/{first["nsg_name"]}',
                          nsg_scope=first["scope"], rule=first["rule"], scoped=True,
                          placements=self._without_gone(placements), threat_port=threat_port,
                          alive=self._placement_alive(), exposed=exposed)
        # Its pairs per address taken off: no longer its placements. And the mirror of a new entry, its intention's
        # (`note_placing` names none: a crash before the read-back, the unblock would delete the list by its name).
        now = next((e for e in _load_block_entries(resource_id or vm_name) if e.get("ip") == ip), {})
        mirror = (*str(now.get("nsg") or "/").lower().split("/", 1), str(now.get("rule") or "").lower())
        _update_block_entry(resource_id or vm_name, ip, **({} if now.get("rule") and mirror not in gone else {
            "nsg": f'{first["nsg_rg"]}/{first["nsg_name"]}', "nsg_scope": first["scope"], "rule": first["rule"]}),
            placements=[p for p in now.get("placements") or [] if _placement_key(p) not in gone])
        done_placing(vm_name, ip, resource_id)
        if said["foreign"]:                       # BLK2-Q3: said on its card, once per set
            from glorfindel.response.grouped_cards import say_foreign
            say_foreign(resource_id, vm_name, said["foreign"])
        return self._grouped_said(ip, resource_id, placements, said)

    @staticmethod
    def _without_gone(placements: list[dict]) -> list[dict]:
        return [{k: v for k, v in p.items() if k != "_gone"} for p in placements]

    def _grouped_plan(self, t: dict, ip: str, nsg_rg: str, nsg_name: str, ip_scoped: bool, assigned: dict,
                      threat_port: int | None, pairs: list, holders: dict, shared: bool) -> dict:
        """`_plan_block` for a grouped pair: by 1 (§6), its other pair never dropped (its own list)."""
        return self._plan_block(t, ip, nsg_rg, nsg_name, ip_scoped, assigned, threat_port, pairs, holders, shared,
                                step=1, keep_others=True)

    def _grouped_on_nic(self, t: dict, ip: str, vm_name: str, resource_id: str, holders: dict, assigned: dict,
                        threat_port: int | None, exposed: dict | None, said: dict) -> dict:
        """`ip` added to the NIC's grouped pair: its placement, once read back."""
        nsg_rg, nsg_name = t["nsg_rg"], t["nsg_name"]
        pairs = [(b, f"{b}-out") for b in grouped_bases(vm_name, t["nic_id"], family(ip))]
        placement = {"nic_id": t["nic_id"], "nsg_rg": nsg_rg, "nsg_name": nsg_name, "scope": t["scope"],
                     "shared_nsg": bool(t.get("shared_nsg", False)), "ips": t["private_ips"], "grouped": True}
        held = OneNsgAtATime()                    # ISO17: one NSG's lock at a time, as the block per address
        try:
            held.take(nsg_rg, nsg_name)
            plan = self._grouped_plan_turned(t, ip, nsg_rg, nsg_name, _scope_to_nic(t), assigned, threat_port,
                                             pairs, holders, _ip_scoped(t), said, resource_id)
            alt = t.get("alt_nsg")
            if plan["bypassed"] and alt:
                held.take(alt["nsg_rg"], alt["nsg_name"])
                alt_plan = self._grouped_plan_turned(t, ip, alt["nsg_rg"], alt["nsg_name"], True, assigned,
                                                     threat_port, pairs, holders, True, said, resource_id)
                if not alt_plan["certain"] and (plan["certain"] or not alt_plan["bypassed"]):   # ISO4b
                    placement.update({"nsg_rg": alt["nsg_rg"], "nsg_name": alt["nsg_name"], "scope": "subnet",
                                      "shared_nsg": False, "moved_from": {"nsg": plan["nsg_key"],
                                                                          "because": plan["bypassed"]}})
                    nsg_rg, nsg_name, plan = alt["nsg_rg"], alt["nsg_name"], alt_plan
                else:
                    held.take(nsg_rg, nsg_name)
                    plan = self._grouped_plan_turned(t, ip, nsg_rg, nsg_name, _scope_to_nic(t), assigned,
                                                 threat_port, pairs, holders, _ip_scoped(t), said, resource_id)
            self._write_grouped(t, ip, vm_name, resource_id, nsg_rg, nsg_name, plan, placement, holders,
                                threat_port, exposed, said)
        finally:
            held.release()
        assigned.setdefault(plan["nsg_key"], set()).update(plan["priority"].values())
        return placement

    def _write_grouped(self, t: dict, ip: str, vm_name: str, resource_id: str, nsg_rg: str, nsg_name: str,
                       plan: dict, placement: dict, holders: dict, threat_port: int | None,
                       exposed: dict | None, said: dict) -> None:
        """The pair written from the state, read back, the address's old pair per address taken off (I4D)."""
        in_name, out_name = plan["own"]
        prio = plan["priority"]
        inbound, outbound, nic_side = self._grouped_lists(t, ip, vm_name, resource_id, nsg_rg, nsg_name, plan, said)
        note_placing(vm_name, ip, resource_id, [{"nsg_rg": nsg_rg, "nsg_name": nsg_name, "rule": in_name}],
                     threat_port, exposed)           # E2: before the first PUT
        self._put_grouped(nsg_rg, nsg_name, in_name, "Inbound", prio["inbound"], inbound, nic_side)
        self._put_grouped(nsg_rg, nsg_name, out_name, "Outbound", prio["outbound"], nic_side, outbound)
        placement["rule"] = in_name               # read back on both sides: placed (E2)
        self._grouped_shadow(t, ip, plan, placement, threat_port)
        left = list(plan["left"]) + self._drop_per_address(t, ip, vm_name, nsg_rg, nsg_name, plan, holders,
                                                           placement)
        if left:
            placement["left"] = left

    @staticmethod
    def _grouped_shadow(t: dict, ip: str, plan: dict, placement: dict, threat_port: int | None) -> None:
        """The shadow judged for the address added, at the number written (§5)."""
        prio = plan["priority"]
        vm_ips = list(t["private_ips"] or []) or None
        shadowed = _shadowing_rules(plan["existing"], prio, inbound_src=[ip], inbound_dst=vm_ips,
                                    outbound_src=vm_ips, outbound_dst=[ip], port=threat_port)
        unsure = _bypass_unsure(shadowed)
        placement.update({"shadowed_by": [x for x in shadowed if x not in unsure]},
                         **({"maybe_shadowed_by": unsure} if unsure else {}))

    def _grouped_lists(self, t: dict, ip: str, vm_name: str, resource_id: str, nsg_rg: str, nsg_name: str,
                       plan: dict, said: dict) -> tuple[list[str], list[str], list[str]]:
        """(the inbound rule's sources, the outbound rule's destinations, the NIC's side) of the pair `plan`
        writes: the state's members, judged again direction by direction (BLK2-Q6, C3), what Azure holds that the
        guards leave (BLK2-Q3) — then admitted (§10, grouped_limits.py). Raised before any write."""
        in_name, out_name = plan["own"]
        prio = plan["priority"]
        if any(n > LAST for n in prio.values()):
            raise PriorityRangeFull(
                f"priority_range_full: NSG {nsg_rg}/{nsg_name}, no free number from {FIRST} to {LAST} for the "
                f"grouped pair of {t['nic_short']} — nothing is written")
        ips = list(t["private_ips"] or [])
        if not ips and plan["ip_scoped"]:
            raise RuntimeError(f"NIC {t['nic_short']} has no private IP — cannot scope the block on its shared NSG")
        nic_side = ips or ["*"]                  # the joker only without an address, on an NSG not shared (L24)
        key = (nsg_rg.lower(), nsg_name.lower(), in_name.lower())
        entries = _load_block_entries(resource_id or vm_name)
        members, dropped = grouped_members(entries, key, ips, add=ip)
        said["dropped"] += [d for d in dropped if d not in said["dropped"]]
        existing = {_rule_name(r).lower(): r for r in plan["existing"]}
        on_azure = Held(listed(existing.get(in_name.lower())), listed(existing.get(out_name.lower())))
        members = self._rejudge(members, on_azure, ip, key, vm_name, resource_id, said)   # BLK2-Q6
        kept, refused = judge_foreign(on_azure - set(members), ips)     # BLK2-Q3: kept and said, if the guards
        said["foreign"] += [k for k in kept if k not in said["foreign"]]     # leave it; else not written again
        said["dropped"] += [r for r in refused if r not in said["dropped"]]
        members = sorted(set(members) | set(kept))
        # BLK2-Q3, a pair someone turned put back to a deny by the reassertion alone (BLK2-Q2): what its allow names
        # past the list written is not carried over — an allow lets through, it never takes in —, said.
        if past := sorted(set().union(*map(_named, self._turned_half(plan))) - set(members) - {ip, "*", "any", ""}):
            said["not_carried"] = sorted({*said.get("not_carried", []), *past})
        inbound, outbound = on_azure.side(members, "in"), on_azure.side(members, "out")
        admit(plan["existing"], plan["own"], inbound, outbound, nic_side, f"{nsg_rg}/{nsg_name}",
              liftable(entries, members, ip))     # §10: by NSG and direction, BLK1's room counted first (E5)
        return inbound, outbound, nic_side

    def _drop_per_address(self, t: dict, ip: str, vm_name: str, nsg_rg: str, nsg_name: str, plan: dict,
                          holders: dict, placement: dict, only: tuple[str, ...] = ()) -> list[dict]:
        """The address's pair per address on this NSG: taken off once the grouped pair holds it — unless a rule
        of it aims at another VM (I4A), or an allow lies between it and the grouped pair (I4D, each direction).
        What stays, said; what went, noted (`_gone`: no longer a placement of the entry). `only`: the names the
        caller judged (the migration's, BLK2b4b On2) — no other deleted; empty, both names, as a block does."""
        judged = {n.lower() for n in only}
        existing = {_rule_name(r).lower(): r for r in plan["existing"]}
        pairs = [(b, f"{b}-out") for b in self._placement_rule_bases(self._block_rule_prefix(ip), vm_name,
                                                                     t["nic_short"], t["nic_id"])]
        left: list[dict] = []
        for pair in pairs:
            present = [n for n in pair if n.lower() in existing and (not judged or n.lower() in judged)]
            if not present:
                continue
            kept = []
            for n in present:
                rule = existing[n.lower()]
                if aimed := self._left_on_others(rule, t, _ip_scoped(t), plan["nsg_key"], holders, pairs):
                    kept += aimed
                elif passed := _allows_passed_by_its_replacement(plan["existing"], rule, plan["priority"],
                                                                 list(holders.get("vm_nics") or {})):
                    kept.append({"nsg": plan["nsg_key"], "rule": n, "to": ip, "on": ", ".join(passed),
                                 "kind": "before_allow"})
            if kept:                              # the pair stays whole: half taken off reads as a disappearance
                left += kept
                continue
            errs = [e for n in present if (e := self._delete_rule(nsg_rg, nsg_name, n))]
            left += [{"nsg": plan["nsg_key"], "rule": pair[0], "to": ip, "on": e, "kind": "drop_failed"}
                     for e in errs]
            if not errs:
                placement.setdefault("_gone", []).append((nsg_rg.lower(), nsg_name.lower(), pair[0].lower()))
        return left

    def _put_grouped(self, nsg_rg: str, nsg_name: str, name: str, direction: str, priority: int,
                     srcs, dsts, form: dict | None = None) -> None:
        """One rule of the pair written, then read back: its exact content, or raised (E4) — after a raise too
        (a 429 whose write landed is confirmed by what Azure holds, never by its name). `form`: the protocol and
        ports a rewrite keeps (`_form`), None for the whole form."""
        raised = None
        try:
            if form:
                self._put_formed(nsg_rg, nsg_name, name, direction, priority, srcs, dsts, form)
            else:
                self._put_deny_rule(nsg_rg, nsg_name, name, direction, priority, **_one_or_list("src", srcs),
                                    **_one_or_list("dst", dsts))
        except Exception as exc:
            raised = exc
        if not self._grouped_reads_back(nsg_rg, nsg_name, name, direction, srcs, dsts, form):
            raise raised or RuntimeError(
                f"{nsg_name}/{name} read back: its content is not the one written — grouped pair not confirmed")

    def _put_formed(self, nsg_rg: str, nsg_name: str, name: str, direction: str, priority: int, srcs, dsts,
                    form: dict) -> None:
        """The rule written in the form it is read in (`_form`), its addresses changed only (BLK2b4c)."""
        from azure.mgmt.network.models import SecurityRule
        sides = {f"{side}_address_prefix{'es' * (v != ['*'])}": v if v != ["*"] else "*"
                 for side, v in (("source", list(srcs)), ("destination", list(dsts)))}
        _finished(self._network.security_rules.begin_create_or_update(nsg_rg, nsg_name, name, SecurityRule(
            name=name, access="Deny", priority=priority, direction=direction, **form, **sides)), f"règle {name}")

    def _grouped_reads_back(self, nsg_rg: str, nsg_name: str, name: str, direction: str, srcs, dsts,
                            form: dict | None = None) -> bool:
        """The rule on Azure is exactly the one written: a deny, its direction, its protocol and ports (every one
        unless `form` names them), its sources and destinations the same sets (E4). Unreadable: not confirmed."""
        try:
            r = self._network.security_rules.get(nsg_rg, nsg_name, name)
        except Exception:
            return False
        return (_enum_text(getattr(r, "access", "")) == "deny"
                and _enum_text(getattr(r, "direction", "")) == direction.lower()
                and _form(r) == form
                and set(_prefixes(r, "source")) == {s.lower() for s in srcs}
                and set(_prefixes(r, "destination")) == {d.lower() for d in dsts})

    def _grouped_said(self, ip: str, resource_id: str, placements: list[dict], said: dict) -> dict:
        first = placements[0]
        out = {"status": "blocked", "ip": ip, "scoped": True, "resource_id": resource_id, "grouped": True,
               "nics_covered": len(placements), "nsg": f'{first["nsg_rg"]}/{first["nsg_name"]}',
               "nsg_scope": first["scope"], "rule": first["rule"],
               "placements": [{"nsg": f'{p["nsg_rg"]}/{p["nsg_name"]}', "scope": p["scope"], "rule": p["rule"],
                               **({"moved_from": p["moved_from"]["nsg"]} if p.get("moved_from") else {})}
                              for p in placements]}
        notes = []
        if said["dropped"]:
            out["members_dropped"] = said["dropped"]
            notes.append("left out of the grouped list by the form's guard: " + ", ".join(said["dropped"]))
        if said["foreign"]:
            out["foreign"] = said["foreign"]
            notes.append("read on Azure in the grouped list with no entry of the state, kept (BLK2-Q3: "
                         "`glorfindel unblock` to take it off, `glorfindel block` to adopt it): "
                         + ", ".join(said["foreign"]))
        for k, words in (("turned", "a grouped pair turned into an allow by someone, its addresses let through: "
                                    f"{ip} written under its second name, alone — only the reassertion puts the "
                                    "pair back to a deny (BLK2-Q2): "),
                         ("merged", "read on Azure with no entry of this host's state, written with it "
                                    "(--merge-azure-list, BLK2-Q5): "),
                         ("abandoned", "no longer on Azure and refused by the guard at the write now, not written "
                                       "again, its entry closed there (BLK2-Q6): "),
                         ("one_way", "refused by the guard at the write now and held by one rule of the pair only: "
                                     "kept in that direction alone, its entry kept (ISO9, BLK2-Q6): "),
                         ("not_carried", "named by the allow someone turned the grouped pair into, not carried into "
                                         "the deny put back (BLK2-Q3, `glorfindel block` to adopt it): ")):
            if said.get(k):
                out[k] = said[k]
                notes.append(words + ", ".join(x if isinstance(x, str) else f'{x["nsg"]}/{x["rule"]} '
                                               f'({", ".join(x["addresses"]) or "-"})' for x in said[k]))
        left = [x for p in placements for x in p.get("left", [])]
        if left:
            out["left_rules"] = left
            notes.append(_describe_left(left))
        if notes:
            out["note"] = " ; ".join(notes)
        _report_block_shadowing(out, ip, [s for p in placements for k in ("shadowed_by", "maybe_shadowed_by")
                                          for s in p.get(k, [])])
        return out
