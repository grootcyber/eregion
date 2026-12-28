"""block_suspicious_ip: one deny pair per NIC (scope vm), or a perimeter rule on the
subnet NSG (scope subnet) (moved from actions.py, A1).
"""
from __future__ import annotations

from glorfindel.providers.azure.nsg import (
    _allows_passed_by_its_replacement,
    _describe_left,
    _describe_shadowing,
    _ip_scoped,
    _pair_priorities, _rewrite_holds,
    _prefixes,
    _bypass_certain, _bypass_unsure, _report_block_shadowing,
    _rule_name,
    _scope_to_nic,
    _shadowing_rules,
)
from glorfindel.providers.azure.block_names import block_rule_prefix
from glorfindel.providers.azure.grouped_names import block_step, grouped_on
from glorfindel.providers.azure.landed import named_already, put_counted
from glorfindel.providers.azure.nsg_lock import holding_one_nsg, OneNsgAtATime
from glorfindel.providers.azure.perimeter_list import said_list
from glorfindel.exposed_zone import mark as exposed_mark
from glorfindel.response.ids import _parse_vm_resource_id
from glorfindel.response.policy import _first_line, PartialActionError, blockable_ip
from glorfindel.response.pair_journal import note_pair_write
from glorfindel.response.state import _clear_block_state, _load_block_entries, _save_block_state


class BlockMixin:
    """IP blocks (part of AzureConnector)."""

    def block_suspicious_ip(
        self, ip: str, resource_id: str, scope: str = "vm", replace: bool = False,
        threat_port: int | None = None,
    ) -> dict:
        """Block a suspicious IP.

        scope="vm" (default, autonomous): the rule only affects THIS VM — on a shared
          subnet NSG it is addressed to the VM's private IP; on a NIC NSG it's any/any
          (the NSG already covers only this VM).
        scope="subnet" (deliberate, operator opt-in): one perimeter rule on the SUBNET
          NSG, attacker→any → blocks the IP for EVERY VM on the subnet (incl. future
          ones). scoped=False → War Room shows the ⚠ subnet-wide chip.
        replace=True (promote VM→subnet): apply the subnet rule FIRST, then drop the
          now-redundant VM-scoped rule for this IP. Create-then-delete → no protection
          gap (if the subnet rule fails to apply, the VM rule is left intact).
        threat_port: the port the attack targets, when known (22 for SSH brute force).
          An ALLOW before the deny only defeats the block if it opens that port; other
          ports left reachable are reported as exposure, not as a bypass.
        """
        if self.dry_run:
            return {"status": "dry_run", "action": "block_ip", "ip": ip, "scope": scope}
        if not ip:
            raise ValueError("block_suspicious_ip: no IP address provided")
        # `*`, a CIDR or a service tag would cut far more; a never-block address, never (SEC2).
        ip = blockable_ip(ip)       # SEC2b: the address it judged, an IPv4 written as IPv6 as that IPv4

        self._guard_write("block_suspicious_ip")
        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        # SEC2c: one host of the exposed zone — its block expires at 24 h, or once another VM holds it.
        exposed = exposed_mark(ip)

        if scope == "subnet":
            return self._block_ip_subnet(ip, resource_id, rg, vm_name, replace, threat_port, exposed)
        if grouped_on():                       # BLK2b1: off — the grouped pair, behind its switch (§14)
            return self._block_ip_grouped(ip, resource_id, rg, vm_name, threat_port, exposed)
        return self._block_ip_vm(ip, resource_id, rg, vm_name, threat_port, exposed)

    def _plan_block(self, t: dict, ip: str, nsg_rg: str, nsg_name: str, ip_scoped: bool,
                    assigned: dict, threat_port: int | None, pairs: list[tuple[str, str]],
                    holders: dict, shared: bool, step: int = 10, keep_others: bool = False) -> dict:
        """Priorities a block deny pair would take on this NSG (`own`: its two names — a
        rewrite keeps their place or moves them up, see _pair_priorities), and the allows
        before it. The pair is the first of `pairs` none of whose rules aims at another
        VM (_left_on_others, I4A); `left`: those rules, kept as they are; `drop`: the other
        pairs' rules present, taken off once the deny is written — but a deny of theirs before
        an allow the new one comes after, kept and said (`before_allow`, I4D: taken off, the
        attacker went through that allow). `shared`: the NSG governs
        other NICs (a subnet's, or a NIC's NSG another NIC joined). `step`: 1 for a grouped pair (BLK2b1,
        §6), 10 as today; `keep_others`: a grouped pair's other one is never dropped (its own list)."""
        nsg_key = f"{nsg_rg}/{nsg_name}"
        existing = list(self._network.security_rules.list(nsg_rg, nsg_name))
        by_name = {_rule_name(r).lower(): r for r in existing}
        left: list[dict] = []
        own = None
        for pair in pairs:
            kept = [x for n in pair if n.lower() in by_name
                    for x in self._left_on_others(by_name[n.lower()], t, shared, nsg_key, holders, pairs)]
            if not kept:
                own = own or pair
            left += kept
        if own is None:
            raise RuntimeError(
                f"NIC {t['nic_short']} : les noms de son blocage sur {nsg_name} sont pris par des règles "
                "qui visent d'autres VM — rien n'est écrit par-dessus. "
                + _describe_left(left))
        taken = {x["rule"].lower() for x in left}
        drop = [n for pair in pairs if pair != own and not keep_others for n in pair
                if n.lower() in by_name and n.lower() not in taken]
        drop_to = {n: [a for d in ("destination", "source") for a in _prefixes(by_name[n.lower()], d)
                       if a not in ("*", ip.lower())] for n in drop}
        priority = _pair_priorities(existing, *own, 200, step, assigned.get(nsg_key, set()))
        # I4D: a deny of the other pair before an allow its replacement comes after stays — or one holding
        # another NIC's address of the VM, which the replacement, scoped to this NIC's, never holds (INV11).
        for n in list(drop):
            if passed := _allows_passed_by_its_replacement(existing, by_name[n.lower()], priority,
                                                           list(holders.get("vm_nics") or {}),
                                                           (t["private_ips"] or []) if ip_scoped else None):
                drop.remove(n)
                left.append({"nsg": nsg_key, "rule": n, "to": ", ".join(drop_to.pop(n)) or "?",
                             "on": ", ".join(passed), "kind": "before_allow",
                             **({"also": also} if (also := self._also_cuts(
                                 by_name[n.lower()], t, holders, holders.get("vm_nics") or {})) else {})})
        vm_ips = t["private_ips"] or None
        shadowed = _shadowing_rules(existing, priority, inbound_src=[ip], inbound_dst=vm_ips,
                                    outbound_src=vm_ips, outbound_dst=[ip], port=threat_port)
        return {"nsg_key": nsg_key, "priority": priority, "ip_scoped": ip_scoped,
                "holds": _rewrite_holds(by_name, own, t["private_ips"] or [], list(holders.get("vm_nics") or {})),
                "shadowed": shadowed, "certain": _bypass_certain(shadowed), "own": own, "left": left, "drop": drop,
                "drop_to": drop_to, "bypassed": [x for x in shadowed if x.get("threat_port_open", True)],
                "existing": existing}

    def _block_ip_vm(self, ip: str, resource_id: str, rg: str, vm_name: str,
                     threat_port: int | None = None, exposed: dict | None = None) -> dict:
        """VM-scoped block (autonomous default) — deny the attacker IP on EVERY NIC so a
        secondary NIC doesn't leave the attacker a path. One rule pair per NIC:
        any↔attacker on an NSG that governs this VM alone, attacker↔(all the NIC's IPs)
        on an NSG shared with other NICs (subnet NSG or shared NIC-level NSG).

        Partial failure: rules already placed stay and are recorded (`partial: true`),
        then PartialActionError is raised — same contract as isolate_vm."""
        prefix = self._block_rule_prefix(ip)
        targets = self._get_vm_nic_targets(rg, vm_name)
        placements: list[dict] = []
        assigned: dict[str, set] = {}
        # I4D's second review: every NIC's addresses, the VM's own (see isolate_vm).
        holders: dict = {"vm_nics": {a.lower(): x["nic_short"] for x in targets for a in x.get("private_ips") or []}}
        for t in targets:
            nsg_rg, nsg_name, scope_t = t["nsg_rg"], t["nsg_name"], t["scope"]
            nsg_key = f"{nsg_rg}/{nsg_name}"
            pairs = [(b, f"{b}-out") for b in self._placement_rule_bases(prefix, vm_name, t["nic_short"], t["nic_id"])]
            base = pairs[0][0]
            placement = {
                "nic_id": t["nic_id"], "nsg_rg": nsg_rg, "nsg_name": nsg_name, "scope": scope_t,
                "shared_nsg": bool(t.get("shared_nsg", False)),
                "ips": t["private_ips"], "rule": base,
            }
            applied: list[str] = []
            held = OneNsgAtATime()     # ISO17 (R-A13): as the isolation's, one NSG's lock at a time
            try:
                # Same placement rule as the isolation: no customer rule moved; when an
                # allow before the deny lets the THREAT through on this NSG, the NIC's
                # other NSG (its subnet's) holds the deny instead.
                held.take(nsg_rg, nsg_name)
                plan = self._plan_block(t, ip, nsg_rg, nsg_name, _scope_to_nic(t), assigned, threat_port,
                                        pairs, holders, _ip_scoped(t))
                alt = t.get("alt_nsg")
                if plan["bypassed"] and alt:
                    held.take(alt["nsg_rg"], alt["nsg_name"])
                    alt_plan = self._plan_block(t, ip, alt["nsg_rg"], alt["nsg_name"], True,
                                                assigned, threat_port, pairs, holders, True)
                    if not alt_plan["certain"] and (plan["certain"] or not alt_plan["bypassed"]):  # better (ISO4b)
                        placement.update({
                            "nsg_rg": alt["nsg_rg"], "nsg_name": alt["nsg_name"],
                            "scope": "subnet", "shared_nsg": False,
                            "moved_from": {"nsg": nsg_key, "because": plan["bypassed"]},
                        })
                        nsg_rg, nsg_name, nsg_key = alt["nsg_rg"], alt["nsg_name"], alt_plan["nsg_key"]
                        plan = alt_plan
                    else:              # back to the first NSG, read again under its lock (ISO17)
                        held.take(nsg_rg, nsg_name)
                        plan = self._plan_block(t, ip, nsg_rg, nsg_name, _scope_to_nic(t), assigned, threat_port,
                                                pairs, holders, _ip_scoped(t))
                priority = plan["priority"]
                in_name, out_name = plan["own"]
                placement["rule"] = in_name
                if plan["ip_scoped"]:
                    ips = t["private_ips"]
                    if not ips:
                        # Same guard as isolate_vm: an empty destination list would make
                        # a rule that matches nothing (or is rejected) — never "blocked".
                        raise RuntimeError(
                            f"NIC {t['nic_short']} has no private IP — cannot scope the "
                            "block on its shared NSG"
                        )
                    # PRB2: counted once written — or, raised, read on the NSG (landed.py): its entry names it.
                    put_counted(self, applied, plan["existing"], nsg_rg, nsg_name, in_name, "Inbound", priority["inbound"],
                                src=ip, dsts=plan["holds"]["inbound"])      # INV13: what it held of the VM, kept
                    put_counted(self, applied, plan["existing"], nsg_rg, nsg_name, out_name, "Outbound", priority["outbound"],
                                srcs=plan["holds"]["outbound"], dst=ip)
                else:
                    put_counted(self, applied, plan["existing"], nsg_rg, nsg_name, in_name, "Inbound", priority["inbound"],
                                src=ip, dst="*")
                    put_counted(self, applied, plan["existing"], nsg_rg, nsg_name, out_name, "Outbound", priority["outbound"],
                                src="*", dst=ip)
                unsure = _bypass_unsure(plan["shadowed"])     # a tag's membership unknown: never « bypassed » (ISO4b)
                placement.update({"shadowed_by": [x for x in plan["shadowed"] if x not in unsure]},
                                 **({"maybe_shadowed_by": unsure} if unsure else {}))
                if plan["left"]:
                    placement["left"] = plan["left"]
                # The other pair's rules: ours, aimed at no other VM — the deny now holds.
                for nm in plan["drop"]:
                    if err := self._delete_rule(nsg_rg, nsg_name, nm):
                        # Said, never silent: a deny left on the old address cuts its new owner off.
                        placement.setdefault("left", []).append({
                            "nsg": plan["nsg_key"], "rule": nm, "to": ", ".join(plan["drop_to"].get(nm, [])) or "?",
                            "on": err, "kind": "drop_failed"})
            except Exception as exc:
                kept = placements + ([placement] if applied else [])
                prev = next((e for e in _load_block_entries(resource_id or vm_name) if e.get("ip") == ip), {})
                if not kept or not placements and named_already(applied, prev.get("placements"), nsg_rg, nsg_name):
                    raise              # nothing landed, or only what its entry names already (PRB2's review)
                first = kept[0]
                _save_block_state(
                    vm_name, ip, resource_id,
                    nsg=f'{first["nsg_rg"]}/{first["nsg_name"]}', nsg_scope=first["scope"],
                    rule=first["rule"], scoped=True, placements=kept, partial=True,
                    threat_port=threat_port, exposed=exposed,
                )
                failed_nic = t["nic_short"]
                raise PartialActionError(
                    f"Blocage partiel de {ip} sur {vm_name} : {len(placements)}/{len(targets)} "
                    f"NIC(s) couverte(s), échec sur {failed_nic} ({_first_line(exc)}). "
                    "Les règles déjà posées restent en place et sont enregistrées — "
                    f"`glorfindel unblock {ip} <resource_id>` pour les retirer.",
                    cause=exc, covered=[p["rule"] for p in placements], failed_nic=failed_nic,
                ) from exc
            finally:
                held.release()
            assigned.setdefault(nsg_key, set()).update(priority.values())
            placements.append(placement)

        first = placements[0]
        _save_block_state(
            vm_name, ip, resource_id,
            nsg=f'{first["nsg_rg"]}/{first["nsg_name"]}', nsg_scope=first["scope"],
            rule=first["rule"], scoped=True, placements=placements, threat_port=threat_port,
            alive=self._placement_alive(), exposed=exposed,
        )
        out = {
            "status": "blocked", "ip": ip, "scoped": True, "resource_id": resource_id,
            "nics_covered": len(placements),
            "nsg": f'{first["nsg_rg"]}/{first["nsg_name"]}',
            "nsg_scope": first["scope"], "rule": first["rule"],
            "placements": [
                {"nsg": f'{p["nsg_rg"]}/{p["nsg_name"]}', "scope": p["scope"],
                 **({"moved_from": p["moved_from"]["nsg"]} if p.get("moved_from") else {})}
                for p in placements
            ],
        }
        if any(_ip_scoped(p) or p["shared_nsg"] for p in placements):
            out["note"] = (
                "shared NSG involved (subnet or several NICs) — block scoped to this VM's "
                "private IP(s) (attacker still reaches other VMs until they detect it)."
            )
        moved = [p for p in placements if p.get("moved_from")]
        if moved:
            out["note"] = (
                "deny placed on the subnet NSG, scoped to this VM's IP(s): on "
                + ", ".join(p["moved_from"]["nsg"] for p in moved)
                + " an allow is evaluated before it ("
                + _describe_shadowing([s for p in moved for s in p["moved_from"]["because"]])
                + ")."
            )
        left = [x for p in placements for x in p.get("left", [])]
        if left:
            out["left_rules"] = left
            if failed := [x for x in left if x.get("kind") == "drop_failed"]:
                out["drop_failed"] = failed
            out["note"] = (out.get("note", "") + " " + _describe_left(left)).strip()
        _report_block_shadowing(out, ip, [s for p in placements for k in ("shadowed_by", "maybe_shadowed_by")
                                          for s in p.get(k, [])])
        return out

    @holding_one_nsg
    def _block_ip_subnet(
        self, ip: str, resource_id: str, rg: str, vm_name: str, replace: bool,
        threat_port: int | None = None, exposed: dict | None = None, held: OneNsgAtATime | None = None,
    ) -> dict:
        """Perimeter block — one any rule on the SUBNET NSG (covers all VMs on the
        subnet + future). replace=True promotes a prior VM-scoped block: create the
        subnet rule first, then drop the prior per-NIC rules (no protection gap) — of the
        NICs behind it only. It lies on the primary NIC's subnet: a NIC on another subnet
        keeps its own block, and one nothing blocks is named (`uncovered_nics`, status
        `blocked_partial`) — it was `blocked` while that NIC stayed open, and a promotion
        took its block off (RB1, review). One the verification couldn't read is named unread
        (`nics_unread`), never uncovered: both can be said of one block (I3Q, #771)."""
        nic_id = self._get_primary_nic_id(rg, vm_name)
        home: dict = {}                       # the subnet it protects, noted with it (RSM3b): the primary's
        nsg_rg, nsg_name = self._get_subnet_nsg(nic_id, into=home)
        rule_name = self._block_rule_name(ip, vm_name, scope="vm")  # shared (no VM suffix)
        try:
            off = self._off_perimeter(rg, vm_name, nsg_rg, nsg_name)
            off_ids, unread = {t["nic_id"].rstrip("/").lower() for t in off}, ""
        except Exception as exc:              # unknown: no NIC's own block taken off
            off, off_ids, unread = [], None, _first_line(exc)

        listed: dict = {"foreign": [], "dropped": []}   # BLK2-Q3, Q6: what the list holds that no entry names
        if grouped_on():                      # BLK2b3: the NSG's list, its intention first (perimeter_list.py)
            put = self._perimeter_list_put(ip, resource_id, vm_name, nsg_rg, nsg_name, held, threat_port, exposed,
                                           listed)
            rule_name, existing, priority = put["rule"], put["existing"], put["priority"]
        else:
            existing, priority = self._perimeter_pair_put(ip, nsg_rg, nsg_name, rule_name, held)
        prev = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), None)
        promoted_from, kept, guarded = None, [], []
        if replace:
            # Subnet rule now in place → drop the prior VM-scoped rules of the NICs behind it,
            # each asked about first (I4P, _promote). Never under the list's lock: it takes its own.
            held.release()
            dropped, kept, guarded = self._promote(prev, off_ids, nic_id, f"{nsg_rg}/{nsg_name}", rule_name,
                                                   resource_id)
            promoted_from = dropped or None
        if grouped_on():                      # BLK2b3: the entry saved under the list's lock — a holder never absent
            held.take(nsg_rg, nsg_name)
        if replace and prev:
            _clear_block_state(resource_id, ip)

        _save_block_state(
            vm_name, ip, resource_id,
            nsg=f"{nsg_rg}/{nsg_name}", nsg_scope="subnet", rule=rule_name, scoped=False,
            placements=kept if replace else None, threat_port=threat_port, alive=self._placement_alive(),
            exposed=exposed, subnet=home.get("subnet"))
        if grouped_on():
            self._perimeter_list_saved(prev, ip, resource_id, vm_name, f"{nsg_rg}/{nsg_name}", rule_name, held,
                                       listed)
        # A NIC off the perimeter's subnet is blocked only by its own block — as Azure reads
        # it, never as the state remembers it (a partial one, rules gone since).
        uncovered = [t["nic_short"] for t in off]
        unread_nics, check = [], {}
        if uncovered:
            try:
                check = self.verify_block_ip(ip, resource_id)
            except Exception as exc:
                check = {"verified": None, "error": _first_line(exc)}
            if check.get("verified") is True:
                uncovered = []
            elif check.get("verified") is False:
                # Off the list only on a proof that it holds (I3P, review): read as « not open »,
                # a NIC whose rules couldn't be read was said covered.
                held = {*(check.get("blocked_nics") or []), *(check.get("held_by_perimeter") or [])}
                uncovered = [n for n in uncovered if n not in held]
                # « Still reaches » only on a proof that it is open; the others were said reached,
                # read of none: unread, with why (I3Q, #771; verify_block._sort_off_perimeter).
                uncovered, unread_nics, said = self._sort_off_perimeter(
                    check, [t for t in off if t["nic_short"] in uncovered], ip, threat_port, resource_id)
                unread = said or unread
            else:
                # Not concluded (a read answered 429): no NIC proven open, none proven held —
                # neither « uncovered, the IP still reaches it » (another VM's perimeter may cut
                # it off: I3N, #746) nor covered (I3P): unread, the status partial.
                # The NICs read, one behind a perimeter an allow of a group precedes: each named with why,
                # never « NICs unreadable » (N1228b's review).
                uncovered, unread_nics, said = self._sort_off_perimeter(
                    check, off, ip, threat_port, resource_id) if check.get("perimeter_group") else ([], [], "")
                unread = said or unread or check.get("error") or "illisible"
        # Same precedence report as the VM-scoped block (verify fails on it as well).
        shadowed = _shadowing_rules(
            existing, priority, inbound_src=[ip], inbound_dst=None,
            outbound_src=None, outbound_dst=[ip], port=threat_port)
        out = {
            "status": "blocked", "ip": ip, "nsg": f"{nsg_rg}/{nsg_name}",
            "nsg_scope": "subnet", "scoped": False, "rule": rule_name,
            "resource_id": resource_id,
            "note": (f"NSG {nsg_rg}/{nsg_name} — perimeter block: " + (     # never « ALL » on an unknown (ISO4b)
                "this IP is denied for ALL VMs on the subnet (and future ones)." if not _bypass_unsure(shadowed) else
                "its precedence unknown (an allow by tag before it, see `precedence`): whether this IP still "
                "reaches the VMs on the subnet is unverified.")),
        }
        self._say_gone(out, check, vm_name)     # what its check read gone: its pair in every branch (I3W)
        if promoted_from:
            out["promoted_from"] = promoted_from
        if guarded:
            # I4P: said as the unblock says it (I4B), the status the VM's: the perimeter cuts
            # the attacker off it whatever the rule kept behind it lets through elsewhere.
            out["kept_rules"] = guarded
            if foreign := [g.address for g in guarded if getattr(g, "address", "")]:
                out["foreign"] = foreign          # BLK2-Q3: said as the grouped block says it, on its card
                from glorfindel.response.grouped_cards import say_foreign
                say_foreign(resource_id, vm_name, foreign)
            out["note"] += (" Kept by the promotion, its placement left in the state for the unblock: "
                            + " ; ".join(guarded) + ".")
        # Each said when it is, both on one block (I3Q, #771): one key, the unread went unsaid.
        if uncovered or unread:
            out["status"] = "blocked_partial"
        if uncovered:
            out["uncovered_nics"] = uncovered
            out["note"] += (f" Not behind it, on another subnet: {', '.join(uncovered)} — {ip} still reaches "
                            "them; block the VM too (scope vm) to cut them off.")
        if unread:
            out["nics_unread"] = unread
            group = set(unread_nics) & set(check.get("perimeter_group") or {})
            kind = "unread" if set(unread_nics) - group else "not verified"
            too = "; block the VM too (scope vm), which holds on a NIC with an NSG of its own" if group else ""
            out["note"] += (f" Not behind it, on another subnet, {kind}: {unread} — whether {ip} reaches them "
                            f"is unverified{too}." if unread_nics else
                            f" {vm_name}'s NICs unreadable ({unread}): what the perimeter covers of it is unverified.")
        if grouped_on():
            said_list(out, listed, resource_id, vm_name)
        _report_block_shadowing(out, ip, shadowed)
        return out

    def _perimeter_pair_put(self, ip: str, nsg_rg: str, nsg_name: str, rule_name: str,
                            held: OneNsgAtATime) -> tuple[list, dict]:
        """Today's perimeter pair of `ip` (the switch off): its rules read, its priority chosen, written."""
        held.take(nsg_rg, nsg_name)           # ISO17 (R-A13): let go once its pair is written, or at the end
        existing = list(self._network.security_rules.list(nsg_rg, nsg_name))
        # Put back by the reassertion, it keeps its place (see _pair_priorities).
        priority = _pair_priorities(existing, rule_name, f"{rule_name}-out", 200, block_step())
        # Noted before it is written (L1W, #492): the pair every entry of this IP and subnet names —
        # another VM's acknowledged drift is over once it is written again, even gone again before a pass.
        note_pair_write(f"{nsg_rg}/{nsg_name}", rule_name)
        self._put_deny_rule(nsg_rg, nsg_name, rule_name, "Inbound", priority["inbound"], src=ip, dst="*")
        self._put_deny_rule(nsg_rg, nsg_name, f"{rule_name}-out", "Outbound", priority["outbound"],
                            src="*", dst=ip)
        held.release()
        return existing, priority

    def _placement_alive(self):
        """For a whole block on an entry an unblock marked (U7D's review): is a recorded
        placement's rule still on its NSG? Read once per NSG, at the save; an unreadable listing
        keeps it (A0: never « gone » on a guess)."""
        cache: dict = {}

        def alive(p: dict) -> bool:
            rules = self._list_rules(cache, p.get("nsg_rg", ""), p.get("nsg_name", ""))
            mine = {str(p.get("rule", "")).lower(), f'{p.get("rule", "")}-out'.lower()}
            return rules is None or bool(mine & {_rule_name(r).lower() for r in rules})
        return alive

    _block_rule_prefix = staticmethod(block_rule_prefix)        # an IPv6's, its token (ISO19)
