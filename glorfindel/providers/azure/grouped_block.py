"""The grouped block: one deny pair per NIC on an NSG, every address the VM blocks in it (BLK2b1, #1822).

Behind the switch `grouped_names.GROUPED`, off: nothing here runs unless a test turns it on (§14). Its rules, from
docs/design/blocage-groupe.md:
- the list written comes from the state, under the VM's lock (`_one_writer`, connector.py) — never from the rule
  read on Azure (§2): an address a third party added is not taken in (said, `foreign`; BLK2-Q3 is BLK2b2's), one
  the state places is never lost;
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
A lift rewrites the list without the address, from the state — never an empty list: the last address out, the
pair is deleted (§2); a pair someone turned stays, said (I4B), as every removal of ours.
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
from glorfindel.providers.azure.sdk import _enum_text, _is_not_found
from glorfindel.providers.azure.turned import _held_by_turned
from glorfindel.providers.azure.unblock import _placement_key
from glorfindel.response.block_intent import done_placing, note_placing, placing_names
from glorfindel.response.policy import _ERR_MAX, _first_line, blockable_ip, PartialActionError, single_host_ip
from glorfindel.response.state import _load_block_entries, _save_block_state, _update_block_entry


class PriorityRangeFull(RuntimeError):
    """No number left from 200 to 999 for a grouped pair on an NSG (§6): refused, nothing written."""


def grouped_members(entries: list[dict], key: tuple[str, str, str], nic_ips, add: str | None = None,
                    lift: str | None = None) -> tuple[list[str], list[str]]:
    """(the addresses a grouped pair `key` — its resource group, NSG and inbound name — holds, from the state;
    the members left out by the form's guard, said). An entry is a member when a placement names the pair, or
    its intention does (`placing_on`); `lift` leaves, `add` joins. An entry marked by a lift that did not end
    stays (§2): only the address lifted leaves."""
    mine = {str(a).lower() for a in nic_ips or []}
    out: list[str] = []
    dropped: list[str] = []
    for e in entries:
        ip = e.get("ip")
        if ip == lift:
            continue
        named = any(_placement_key(p) == key for p in e.get("placements") or [] if isinstance(p, dict))
        if not (named or key in placing_names(e)):
            continue
        try:
            addr = single_host_ip(str(ip))         # the form only (§9): the protection never lifts (ISO9)
        except ValueError as exc:
            dropped.append(f"{ip} ({_first_line(exc)})")
            continue
        if addr.lower() in mine:
            dropped.append(f"{ip} (une adresse de la carte)")
            continue
        out.append(addr)
    if add and add not in out:
        out.append(add)
    return sorted(set(out)), dropped


def _one_or_list(which: str, values) -> dict:
    values = list(values)
    return {which: "*"} if values == ["*"] else {f"{which}s": values}


def _port_set(rule, side: str) -> set:
    single = getattr(rule, f"{side}_port_range", None)
    return {str(v).strip() for v in ([single] if single else []) + list(getattr(rule, f"{side}_port_ranges", None)
                                                                         or [])}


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
                    f"Blocage partiel de {ip} sur {vm_name} : {len(placements)}/{len(targets)} NIC(s) couverte(s), "
                    f"échec sur {t['nic_short']} ({_first_line(exc)}). Les paires déjà posées restent et sont "
                    f"enregistrées — `glorfindel unblock {ip} <resource_id>` pour les retirer.",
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
            plan = self._grouped_plan(t, ip, nsg_rg, nsg_name, _scope_to_nic(t), assigned, threat_port, pairs,
                                      holders, _ip_scoped(t))
            alt = t.get("alt_nsg")
            if plan["bypassed"] and alt:
                held.take(alt["nsg_rg"], alt["nsg_name"])
                alt_plan = self._grouped_plan(t, ip, alt["nsg_rg"], alt["nsg_name"], True, assigned, threat_port,
                                              pairs, holders, True)
                if not alt_plan["certain"] and (plan["certain"] or not alt_plan["bypassed"]):   # ISO4b
                    placement.update({"nsg_rg": alt["nsg_rg"], "nsg_name": alt["nsg_name"], "scope": "subnet",
                                      "shared_nsg": False, "moved_from": {"nsg": plan["nsg_key"],
                                                                          "because": plan["bypassed"]}})
                    nsg_rg, nsg_name, plan = alt["nsg_rg"], alt["nsg_name"], alt_plan
                else:
                    held.take(nsg_rg, nsg_name)
                    plan = self._grouped_plan(t, ip, nsg_rg, nsg_name, _scope_to_nic(t), assigned, threat_port,
                                              pairs, holders, _ip_scoped(t))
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
        if any(n > LAST for n in prio.values()):
            raise PriorityRangeFull(
                f"priority_range_full : NSG {nsg_rg}/{nsg_name}, aucun numéro libre de {FIRST} à {LAST} pour la "
                f"paire groupée de {t['nic_short']} — rien n'est écrit")
        ips = list(t["private_ips"] or [])
        if not ips and plan["ip_scoped"]:
            raise RuntimeError(f"NIC {t['nic_short']} has no private IP — cannot scope the block on its shared NSG")
        nic_side = ips or ["*"]                  # the joker only without an address, on an NSG not shared (L24)
        key = (nsg_rg.lower(), nsg_name.lower(), in_name.lower())
        members, dropped = grouped_members(_load_block_entries(resource_id or vm_name), key, ips, add=ip)
        said["dropped"] += [d for d in dropped if d not in said["dropped"]]
        existing = {_rule_name(r).lower(): r for r in plan["existing"]}
        on_azure = set(_prefixes(existing[in_name.lower()], "source")) if in_name.lower() in existing else set()
        said["foreign"] += sorted(on_azure - {m.lower() for m in members} - {"*"} - set(said["foreign"]))
        note_placing(vm_name, ip, resource_id, [{"nsg_rg": nsg_rg, "nsg_name": nsg_name, "rule": in_name}],
                     threat_port, exposed)           # E2: before the first PUT
        self._put_grouped(nsg_rg, nsg_name, in_name, "Inbound", prio["inbound"], members, nic_side)
        self._put_grouped(nsg_rg, nsg_name, out_name, "Outbound", prio["outbound"], nic_side, members)
        placement["rule"] = in_name               # read back on both sides: placed (E2)
        vm_ips = ips or None
        shadowed = _shadowing_rules(plan["existing"], prio, inbound_src=[ip], inbound_dst=vm_ips,
                                    outbound_src=vm_ips, outbound_dst=[ip], port=threat_port)
        unsure = _bypass_unsure(shadowed)
        placement.update({"shadowed_by": [x for x in shadowed if x not in unsure]},
                         **({"maybe_shadowed_by": unsure} if unsure else {}))
        left = list(plan["left"]) + self._drop_per_address(t, ip, vm_name, nsg_rg, nsg_name, plan, holders,
                                                           placement)
        if left:
            placement["left"] = left

    def _drop_per_address(self, t: dict, ip: str, vm_name: str, nsg_rg: str, nsg_name: str, plan: dict,
                          holders: dict, placement: dict) -> list[dict]:
        """The address's pair per address on this NSG: taken off once the grouped pair holds it — unless a rule
        of it aims at another VM (I4A), or an allow lies between it and the grouped pair (I4D, each direction).
        What stays, said; what went, noted (`_gone`: no longer a placement of the entry)."""
        existing = {_rule_name(r).lower(): r for r in plan["existing"]}
        pairs = [(b, f"{b}-out") for b in self._placement_rule_bases(self._block_rule_prefix(ip), vm_name,
                                                                     t["nic_short"], t["nic_id"])]
        left: list[dict] = []
        for pair in pairs:
            present = [n for n in pair if n.lower() in existing]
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
                     srcs, dsts) -> None:
        """One rule of the pair written, then read back: its exact content, or raised (E4) — after a raise too
        (a 429 whose write landed is confirmed by what Azure holds, never by its name)."""
        raised = None
        try:
            self._put_deny_rule(nsg_rg, nsg_name, name, direction, priority, **_one_or_list("src", srcs),
                                **_one_or_list("dst", dsts))
        except Exception as exc:
            raised = exc
        if not self._grouped_reads_back(nsg_rg, nsg_name, name, direction, srcs, dsts):
            raise raised or RuntimeError(
                f"{nsg_name}/{name} relue : son contenu n'est pas celui écrit — paire groupée non confirmée")

    def _grouped_reads_back(self, nsg_rg: str, nsg_name: str, name: str, direction: str, srcs, dsts) -> bool:
        """The rule on Azure is exactly the one written: a deny, its direction, every protocol and port, its
        sources and destinations the same sets (E4). Unreadable: not confirmed."""
        try:
            r = self._network.security_rules.get(nsg_rg, nsg_name, name)
        except Exception:
            return False
        return (_enum_text(getattr(r, "access", "")) == "deny"
                and _enum_text(getattr(r, "direction", "")) == direction.lower()
                and str(getattr(r, "protocol", "")) == "*"
                and _port_set(r, "source") == {"*"} and _port_set(r, "destination") == {"*"}
                and set(_prefixes(r, "source")) == {s.lower() for s in srcs}
                and set(_prefixes(r, "destination")) == {d.lower() for d in dsts})

    def _lift_grouped(self, p: dict, ip: str, resource_id: str, guard: dict, mates, failed: list,
                      done: list) -> bool:
        """`ip` out of the grouped pair `p` (a placement of its entry): the list written again from the state
        without it, each rule at its number, its NIC's side as it stands — the last address out, the pair
        deleted, never written empty (§2). A rule someone turned stays, said (I4B). True: `ip` is out."""
        rg, nsg, base = p["nsg_rg"], p["nsg_name"], p["rule"]
        names = (base, f"{base}-out")
        held = [w for n in names if (w := _held_by_turned(self._network, guard, rg, nsg, n, p.get("nic_id", ""),
                                                          mates))]
        if held:
            failed.extend(w for w in held if w not in failed)
            return False
        members, _ = grouped_members(_load_block_entries(resource_id), _placement_key(p), p.get("ips"), lift=ip)
        if not members:                           # the last address out: the pair goes, never an empty list
            errs = [e for n in names if (e := self._delete_rule(rg, nsg, n))]
            failed.extend(errs)
            done.extend(n for n in names if not errs)
            return not errs
        ok = True
        for n, direction in ((names[0], "Inbound"), (names[1], "Outbound")):
            try:
                r = self._network.security_rules.get(rg, nsg, n)
            except Exception as exc:
                if _is_not_found(exc):
                    continue                      # gone already: nothing of `ip` left there
                failed.append(f"{rg}/{nsg}/{n} : illisible, levée non vérifiée ({_first_line(exc)[:_ERR_MAX]})")
                ok = False
                continue
            if _enum_text(getattr(r, "access", "")) != "deny":    # turned by someone: kept, never rewritten a deny
                failed.append(f"{rg}/{nsg}/{n} : tournée en allow par quelqu'un, gardée — la liste n'est pas "
                              f"réécrite sans {ip} (BLK2-Q2)")
                ok = False
                continue
            nic_side = _prefixes(r, "destination" if direction == "Inbound" else "source") or ("*",)
            try:
                if direction == "Inbound":
                    self._put_grouped(rg, nsg, n, direction, r.priority, members, nic_side)
                else:
                    self._put_grouped(rg, nsg, n, direction, r.priority, nic_side, members)
                done.append(n)
            except Exception as exc:
                failed.append(f"{rg}/{nsg}/{n} : réécriture sans {ip} refusée ({_first_line(exc)[:_ERR_MAX]})")
                ok = False
        return ok

    def _sweep_grouped(self, t: dict, rule, ip: str) -> tuple[str | None, str | None]:
        """The unblock's sweep on a grouped rule of the NIC (`_grouped_of`): one whose content holds `ip` —
        written by a block whose state was lost — is rewritten without it, deleted if `ip` was all of it. Only a
        deny (a turned one, I4B's guard spoke). (the name taken off or rewritten, the failure)."""
        name = _rule_name(rule)
        inbound = _enum_text(getattr(rule, "direction", "")) == "inbound"
        listed = _prefixes(rule, "source" if inbound else "destination")
        if _enum_text(getattr(rule, "access", "")) != "deny" or ip.lower() not in listed:
            return None, None
        rest = [a for a in listed if a != ip.lower()]
        if not rest:
            err = self._delete_rule(t["nsg_rg"], t["nsg_name"], name)
            return (None, err) if err else (name, None)
        nic_side = _prefixes(rule, "destination" if inbound else "source") or ("*",)
        try:
            self._put_grouped(t["nsg_rg"], t["nsg_name"], name, "Inbound" if inbound else "Outbound",
                              rule.priority, *((rest, nic_side) if inbound else (nic_side, rest)))
        except Exception as exc:
            return None, f'{t["nsg_rg"]}/{t["nsg_name"]}/{name} : réécriture sans {ip} refusée ({_first_line(exc)})'
        return name, None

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
            notes.append("read on Azure in the grouped list with no entry of the state, not written again "
                         "(BLK2-Q3, BLK2b2): " + ", ".join(said["foreign"]))
        left = [x for p in placements for x in p.get("left", [])]
        if left:
            out["left_rules"] = left
            notes.append(_describe_left(left))
        if notes:
            out["note"] = " ; ".join(notes)
        _report_block_shadowing(out, ip, [s for p in placements for k in ("shadowed_by", "maybe_shadowed_by")
                                          for s in p.get(k, [])])
        return out
