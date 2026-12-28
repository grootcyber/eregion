"""The perimeter block an entry carries next to its VM's own block (RB1): a `block` and
a `block_perimeter` of one IP share one entry (`scoped: false`). Where it covers a NIC
whose own rules are gone, the IP is still blocked there; an entry lost, the one no other
VM's entry records may have been the gone VM's.
"""
from __future__ import annotations

from glorfindel.providers.azure.client_network import _space_prefixes
from glorfindel.providers.azure.grouped_names import family, grouped_on, is_grouped_name, perimeter_base
from glorfindel.providers.azure.nsg import _bypass_certain, _bypass_unsure, _deny_blocks, _dropped_first, _rule_name
from glorfindel.providers.azure.nsg_addresses import _side_in_subnet
from glorfindel.providers.azure.sdk import _is_not_found
from glorfindel.providers.azure.turned import _held_by_turned
from glorfindel.response.ids import _parse_nsg_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line


def _short(subnet: str | None) -> str:
    return (subnet or "").rstrip("/").rsplit("/", 1)[-1]


def off_error(nsg_name: str, vm_name: str, cause: str | None, subnet: str | None) -> str:
    """Why a perimeter pair is off its subnet, by its cause (RSM3b): its NSG taken off the subnet the block
    protects, another put there, or the VM gone from that subnet; unknown for an entry of an earlier version,
    which notes no subnet (RSM3's words, kept as they were)."""
    sn = _short(subnet)
    return {"removed": f"the perimeter rule is on {nsg_name}, taken off the subnet {sn} it protects",
            "replaced": f"the perimeter rule is on {nsg_name}, replaced by another NSG on the subnet {sn} it protects",
            "moved": f"the perimeter rule is on {nsg_name}, still on the subnet {sn}, which {vm_name} left: it "
                     "governs none of the VM's NICs"}.get(
        cause or "", f"la règle de périmètre est sur {nsg_name}, qui ne gouverne plus aucune carte de {vm_name} "
                     "(ôté de son sous-réseau, ou remplacé)")


def off_note(nsg: str, off: str, vm_name: str, cause: str | None) -> str:
    """The note of a fresh perimeter block whose check reads its pair off its subnet (RSM3, RSM3b): never
    `blocked`; by its cause, when the entry notes its subnet."""
    why = {"removed": "is no longer on the subnet it protects", "replaced": "was replaced on the subnet it protects",
           "moved": "governs none of its NICs: the VM left that subnet"}.get(
        cause or "", f"governs none of {vm_name}'s NICs")
    return f"NSG {nsg} — perimeter block written, but at its check its pair's NSG {off} {why}: not denied by it here."


def _only_for_a_group(rules: list, bypass: list[dict]) -> bool:
    """Whether each of these allows aims a side at an application security group: it passes for the group's members
    only, and who is in it isn't read (N1228b)."""
    named = {_rule_name(r).lower() for r in rules if getattr(r, "source_application_security_groups", None)
             or getattr(r, "destination_application_security_groups", None)}
    return all(x["rule"].lower() in named for x in bypass)


def _aimed_groups(rules: list, names: set[str]) -> str:
    """The application security groups these rules aim a side at, by name, sorted."""
    ids = [str(getattr(g, "id", None) or "?") for r in rules if _rule_name(r).lower() in names
           for side in ("source", "destination") for g in getattr(r, f"{side}_application_security_groups", None) or []]
    return ", ".join(sorted({i.rstrip("/").rsplit("/", 1)[-1] for i in ids}))


def _group_key(t0: dict) -> tuple:
    """Where `_perimeter_holds` notes, in its listing cache, why a NIC reads « group »: never an NSG's key."""
    return ("perimeter-group", (t0.get("nic_id") or t0.get("nic_short") or "").rstrip("/").lower(), None)


def _note_group(cache: dict, t0: dict, nsg_name: str, rules: list, passing: list[dict]) -> None:
    """Note the allows that make this NIC read « group » on this NSG, and their groups, by name (`_group_words`).
    Sorted: the same rules listed in another order are the same words, no card written again for them."""
    names = sorted({x["rule"] for x in passing})
    said = ", ".join(f"'{n}'" for n in names)
    why = (f"{said} ({nsg_name}) passes before the perimeter rule for the members of "
           f"{_aimed_groups(rules, {n.lower() for n in names})} only")
    noted = cache.setdefault(_group_key(t0), [])
    if why not in noted:
        noted.append(why)


class PerimeterMixin:
    """The merged perimeter block (part of AzureConnector)."""

    @staticmethod
    def _merged_perimeter(entry: dict) -> tuple[str, str, str] | None:
        """(rg, NSG, rule) of the perimeter block an entry carries next to its VM's
        placements — a `block` and a `block_perimeter` of one IP share one entry
        (`scoped: false`, RB1). None for any other entry."""
        if entry.get("scoped") is not False or not entry.get("nsg") or not entry.get("rule") or "/" not in entry["nsg"]:
            return None
        rg, name = entry["nsg"].split("/", 1)
        if any((p.get("nsg_rg"), p.get("nsg_name"), p.get("rule")) == (rg, name, entry["rule"])
               for p in entry.get("placements") or []):
            return None
        return rg, name, entry["rule"]

    def _perimeter_holds(self, cache: dict, t0: dict | None, ip: str, port) -> str:
        """'holds' | 'no' | 'unknown' | 'group': a perimeter block of `ip` cuts it off this NIC — the
        entry's own or another VM's of the same subnet (one rule for the whole subnet, its
        name the IP alone): on an NSG that governs the NIC now, both rules present and
        whole, no allow before them letting the threat through. One holds: it holds.
        An allow a customer's deny before it already drops for the attacker lets nothing
        through: read as passing, the card said « n'est plus bloquée » of a NIC the
        perimeter still cut off (I3P, #366).
        'group': all read, and what precedes it passes for the members of an application security group only
        (N1228b, #2206). Taken for one that covers the NIC, the card said « no longer blocked » of an IP the
        perimeter cut off: not known, and never « holds » — the NIC may be in it. Why, by name: `_group_words`."""
        if t0 is None:
            return "no"
        rule, out = self._block_rule_prefix(ip), "no"
        ips = t0.get("private_ips") or None
        for v, rule in self._perimeter_names(cache, t0, ip, rule):
            st, _ = self._block_pair_state(cache, v["nsg_rg"], v["nsg_name"], rule, ip, None)
            if st == "present":
                found = self._shadowed_deny(cache, v["nsg_rg"], v["nsg_name"], rule, inbound_src=[ip],
                                            inbound_dst=ips, outbound_src=ips, outbound_dst=[ip], port=port)
                if found is not None:
                    rules = self._list_rules(cache, v["nsg_rg"], v["nsg_name"])
                    found = [f for f in found if not _dropped_first(rules, f, ip, ips)]
                if found is not None and not self._threat_open(found):
                    return "holds"
                # An allow by tag on the threat port, its membership unknown: never « no » (ISO4b).
                st = "unknown" if found is None or not (sure := _bypass_certain(found)) else st
                if st == "present" and _only_for_a_group(rules, sure):
                    st = "group"
                    _note_group(cache, t0, v["nsg_name"], rules, sure)
            out = st if st == "unknown" or (st == "group" and out == "no") else out
        # Its subnet's NSG unread (a 429), absent from its views: a perimeter there is not
        # known — never « no », which said the IP reached a NIC it cut off (I3N, #746).
        return "unknown" if out in ("no", "group") and t0.get("subnet_unreadable") else out

    @staticmethod
    def _group_words(cache: dict, t0: dict) -> str:
        """Why `_perimeter_holds` answered « group » for this NIC on this cache: the allow, its NSG, the group. All
        was read but who is in the group: never said « unreadable », which sent the operator after a read right
        that isn't missing (N1228b's review). From the listing already read: no call."""
        return " and ".join(sorted(cache.get(_group_key(t0)) or [])) + " (application security group, its members not read)"

    def _perimeter_names(self, cache: dict, t0: dict, ip: str, rule: str):
        """(view, name) of each perimeter pair that may hold `ip` on the NIC's NSGs: the pair per address; once
        grouped (BLK2b3), the NSG's list too, where it holds `ip` on both rules (read by content) — never noted
        gone where it doesn't: the list is every VM's of the subnet."""
        for v in self._nic_nsg_views(t0):
            yield v, rule
            if not grouped_on():
                continue
            base = perimeter_base(v["nsg_rg"], v["nsg_name"], family(ip))
            by_name = {_rule_name(r).lower(): r for r in self._list_rules(cache, v["nsg_rg"], v["nsg_name"]) or []}
            if all((r := by_name.get(n)) is not None and _deny_blocks(r, d, ip, None)
                   for n, d in ((base, "inbound"), (f"{base}-out", "outbound"))):
                yield v, base

    def _left_to_perimeter(self, cache: dict, perimeter, t0: dict | None, ip: str, port) -> bool:
        """A NIC of a merged entry with no placement of its own, behind the entry's perimeter
        — on an NSG that governs it, the pair holding: covered by design, nothing missing.
        A promotion leaves it so (its own block taken off, RB1): read as a NIC added since,
        its rules gone, the next pass said a drift that wasn't, and put them back over the
        promotion (RB1, second review)."""
        if perimeter is None or t0 is None:
            return False
        governs = (perimeter[0].lower(), perimeter[1].lower()) in {
            (v["nsg_rg"].lower(), v["nsg_name"].lower()) for v in self._nic_nsg_views(t0) if v.get("nsg_rg")}
        return governs and self._perimeter_holds(cache, t0, ip, port) == "holds"

    def _pair_precedence_said(self, cache: dict, perimeter, ip: str, entry: dict, seen=None) -> dict:
        """A merged entry's perimeter pair, read whole, judged by its precedence as the perimeter block alone is
        (ISO12, R-B18) and said apart from the VM's own block: read by its content alone, an allow of the customer
        before it reopened the subnet's other VMs, the check `True` (the VM held by its own rules) and the
        reassertion silent. Bypassed for sure (`perimeter_bypassed`, the allows named); may be — an allow by tag,
        its membership unread (ISO4b) — or its order unread: `perimeter_precedence_unknown` (the rules, or its NSG).
        It holds: {} — the check as it was, byte for byte. Nothing read twice: the pair's own listing."""
        shadowed, unknown = self._pair_precedence(cache, *perimeter, ip, entry, seen)     # the perimeter alone's
        where = {"perimeter_nsg": perimeter[1]}
        if bypass := _bypass_certain(shadowed):
            return {"perimeter_bypassed": bypass, **where}
        if unsure := _bypass_unsure(shadowed):
            return {"perimeter_precedence_unknown": [x["rule"] for x in unsure], "perimeter_maybe_shadowed_by": unsure,
                    **where}
        return {"perimeter_precedence_unknown": unknown, **where} if unknown else {}

    def _pair_precedence(self, pair_cache: dict, nsg_rg: str, nsg_name: str, rule: str, ip: str, entry: dict,
                         seen=None) -> tuple[list[dict], list[str]]:
        """A perimeter pair's precedence over the whole subnet — no destination scope, any VM behind its NSG —, on
        the listing its content was read from (ISO5): (the allows before it, its NSG when that is unknown). One
        reading, the perimeter block alone's and the merged entry's (ISO12, R-B18): never a second one.
        Said as the flows go (ISO12c): an allow a customer's deny drops first in its direction is never reached
        (`_dropped_first`, as `_perimeter_holds` reads it); one toward no address of the subnet it protects passes
        nothing there (`_in_subnet`, `seen` the VM's NICs as read — None: a legacy entry, as before); the `-out`
        deny's priority unread, the inbound one's never taken for it — unknown, unless the inbound deny's own
        proves a bypass."""
        shadowed, unknown = self._precedence([      # on the listing the pair was read from (ISO5)
            (nsg_rg, nsg_name, rule, {"inbound_src": [ip], "inbound_dst": None, "outbound_src": None,
                                                       "outbound_dst": [ip], "port": entry.get("threat_port")})],
                    pair_cache)
        if unknown:
            return shadowed, unknown
        rules = self._list_rules(pair_cache, nsg_rg, nsg_name) or []
        by_name = {_rule_name(r).lower(): r for r in rules}
        shadowed = [f for f in shadowed if not _dropped_first(rules, f, ip, None)]
        shadowed = self._in_subnet(pair_cache, shadowed, by_name, (nsg_rg, nsg_name), entry.get("perimeter_subnet"),
                                   seen)
        if isinstance(getattr(by_name.get(f"{rule}-out".lower()), "priority", None), int):
            return shadowed, unknown
        inbound = [f for f in shadowed if f.get("direction") == "inbound"]
        return inbound, ([] if _bypass_certain(inbound) else [f"{nsg_rg}/{nsg_name}"])

    def _in_subnet(self, cache: dict, shadowed: list[dict], by_name: dict, nsg: tuple, subnet: str | None,
                   seen) -> list[dict]:
        """The allows before a perimeter pair whose protected side may hold an address of the subnet it protects
        (ISO12c): the subnet its entry notes, else those of the VM's NICs behind its NSG. Proven out of it: left
        out; not established (its ranges unread): said unknown (`precedence_unknown`, `scope_unknown`), never
        held. The subnet's ranges read once per check, only for an allow aimed at ranges alone."""
        if not shadowed or seen is None:
            return shadowed
        home = (nsg[0].lower(), nsg[1].lower())
        on = [t for t in seen if tuple(x.lower() for x in t.get("subnet_nsg") or ()) == home
              and (not subnet or (t.get("subnet_id") or "").lower() == subnet.lower())]
        ids = list(dict.fromkeys([subnet] if subnet else [t["subnet_id"] for t in on if t.get("subnet_id")]))
        ips = [a for t in on for a in t.get("private_ips") or []]
        prefixes: list | None = None
        out = []
        for f in shadowed:
            r = by_name.get(str(f.get("rule") or "").lower())
            side = "destination" if f.get("direction") == "inbound" else "source"
            inside = True if r is None else _side_in_subnet(r, side, [], ips)
            if inside is None:             # its ranges against the subnet's, read now
                if prefixes is None:
                    spaces = [self._subnet_space(cache, i) for i in ids]
                    prefixes = [] if not ids or None in spaces else [p for sp in spaces for p in sp]
                inside = _side_in_subnet(r, side, prefixes, ips)
            if inside is not False:
                out.append(f if inside else {**f, "precedence_unknown": True, "scope_unknown": True})
        return out

    def _subnet_space(self, cache: dict, subnet: str) -> list[str] | None:
        """A subnet's address ranges, read once per check; None when unread or none given (never « none »)."""
        from glorfindel.response.ids import _parse_subnet_resource_id
        k = ("subnet-space", subnet.lower(), None)
        if k not in cache:
            try:
                cache[k] = _space_prefixes(self._network.subnets.get(*_parse_subnet_resource_id(subnet))) or None
            except Exception:
                cache[k] = None
        return cache[k]

    def _off_perimeter(self, rg: str, vm_name: str, nsg_rg: str, nsg_name: str,
                       seen: list | None = None) -> list[dict]:
        """The VM's NICs no NSG of which is the perimeter's: on another subnet (the perimeter
        lies on the primary NIC's). A perimeter block said `blocked` while one of them stayed
        open, and its promotion took their own block off them (RB1, review). Unreadable
        NICs RAISE: never "all covered" on a guess — nor "not covered": a NIC whose subnet
        couldn't be read (a 429) has no NSG of its subnet in its views, and was named off the
        perimeter it sits behind (L1Qs, I3G's seed 9). `seen`: every NIC read, appended to it —
        all of them off, the pair's NSG governs none of them (`_pair_at_home`, RSM3)."""
        home = (nsg_rg.lower(), nsg_name.lower())
        targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
        if unread := [t["nic_short"] for t in targets if t.get("subnet_unreadable")]:
            raise RuntimeError(f"subnet of {', '.join(unread)} unreadable")
        if seen is not None:
            seen.extend(targets)
        return [t for t in targets
                if home not in {(v["nsg_rg"].lower(), v["nsg_name"].lower())
                                for v in self._nic_nsg_views(t) if v.get("nsg_rg")}]

    def _home_cause(self, nsg_rg: str, nsg_name: str, subnet: str, targets) -> str | None:
        """Whether the subnet a perimeter block protects — noted when it was laid (`perimeter_subnet`,
        RSM3b) — still carries its pair's NSG: None when it does, « removed » when it carries none,
        « replaced » when another, « unread » when that can't be read (a 429: A0, never gone nor held),
        « deleted » when it no longer exists (a 404: judged by RSM3's criterion, in RSM3's words).
        Read from the VM's NICs on that subnet as the check read them (`subnet_nsg`), else asked of the
        subnet itself (the VM's NICs all elsewhere): one NSG on two subnets of the VM, taken off one of
        them, was read « at home » by the NIC still behind it on the other — the VMs of the first
        reached, nothing said (the review of RSM3, 25/11)."""
        from glorfindel.response.ids import _parse_subnet_resource_id
        on = [t for t in targets if (t.get("subnet_id") or "").lower() == subnet.lower()]
        if any(t.get("subnet_unreadable") for t in on):
            return "unread"
        if on:
            now = on[0].get("subnet_nsg")
        else:
            try:
                got = self._network.subnets.get(*_parse_subnet_resource_id(subnet)).network_security_group
                now = _parse_nsg_resource_id(got.id) if got is not None else None
            except Exception as exc:
                # The subnet noted deleted since (a 404): a read, not an unknown — nothing left there to protect,
                # judged by RSM3's criterion (the NICs), which puts a pair gone back at home; read « unread »,
                # the check never concluded again and the pair was never put back (RSM3b's review).
                return "deleted" if _is_not_found(exc) else "unread"
        if now is None:
            return "removed"
        return None if (now[0].lower(), now[1].lower()) == (nsg_rg.lower(), nsg_name.lower()) else "replaced"

    def _pair_off(self, cache: dict, perimeter, targets: dict, unread: list, ip: str, subnet: str | None = None) -> dict:
        """A merged entry's perimeter pair (RB1) on an NSG that governs none of the VM's NICs now —
        the subnet's NSG taken off it, or another put in its place (E7; RSM2a's night n° 50, #1057):
        gone for where it lies, whatever its content (docs/design/reaffirmation.md §2.3), never put
        back there (`perimeter_off`, its NSG « rg/name »). The check read its content alone, on the
        NSG it names: the VM held by its own block, `True`, the subnet's other VMs reached, nothing
        said. Its listing read all the same, for `rules_seen` (L1N). None of the NICs governed and the
        subnet of one unread (a 429), or the NICs themselves unread (`targets` empty, `nics_unread`): not
        known (A0) — a pair there whole is unread, by name, into `unread`, never gone nor held, nor « at
        home »; one absent or altered on its NSG is gone wherever that NSG is ({}: read as before), and
        never put back while this is unread (`reassert_gone._pair_not_home`): read « at home », a pair gone
        was put back on whatever NSG the subnet carries now (the review of RSM3). Governing one: {}."""
        if perimeter is None:
            return {}
        home = (perimeter[0].lower(), perimeter[1].lower())
        # The subnet its entry notes (RSM3b) asked first: its NSG off it, the pair is gone there whatever NIC of
        # the VM it still governs elsewhere. An entry of an earlier version, without it: RSM3's criterion alone.
        cause = self._home_cause(perimeter[0], perimeter[1], subnet, list(targets.values())) if subnet else None
        if cause == "deleted":                # its subnet gone (a 404): RSM3's criterion and its three causes —
            cause = subnet = None             # « moved » said the pair still covered a subnet that is no more
        if cause is None and targets and any(home in {(v["nsg_rg"].lower(), v["nsg_name"].lower())
                                                      for v in self._nic_nsg_views(t) if v.get("nsg_rg")}
                                             for t in targets.values()):
            return {}
        names = [perimeter[2], f"{perimeter[2]}-out"]
        if cause == "unread" or (cause is None and (not targets or any(
                t.get("subnet_unreadable") for t in targets.values()))):
            if self._block_pair_state(cache, *perimeter, ip, None)[0] != "present":
                return {}                     # gone (or unread) by its content, wherever its NSG is
            unread += [f"{n} ({perimeter[1]} : son rattachement au sous-réseau illisible)" for n in names]
            return {"pair_unread": names, "perimeter_nsg": perimeter[1], "pair_whole": True}
        self._list_rules(cache, perimeter[0], perimeter[1])
        # Its cause, known once the subnet is noted: the VM's NICs all off a subnet that still carries it, moved.
        return {"perimeter_off": f"{perimeter[0]}/{perimeter[1]}", "perimeter_nsg": perimeter[1],
                **({"perimeter_cause": cause or "moved"} if subnet else {})}

    def perimeter_nsg_now(self, resource_id: str) -> str | None:
        """« rg/name » of the NSG the VM's primary NIC's subnet carries now, None when it carries none; a
        read that fails RAISES. What a put-back of the reassertion asks before it writes a perimeter pair:
        never on an NSG other than the one its entry records (RSM3's review, `reassert_gone.refused_elsewhere`)."""
        from glorfindel.response.ids import _parse_nic_resource_id, _parse_vm_resource_id
        self._ensure_clients()
        nic_id = self._get_primary_nic_id(*_parse_vm_resource_id(resource_id))
        now = self._subnet_nsg_of(self._network.network_interfaces.get(*_parse_nic_resource_id(nic_id)))
        return f"{now[0]}/{now[1]}" if now else None

    def _pair_at_home(self, rg: str, vm_name: str, nsg_rg: str, nsg_name: str, reach: dict,
                      subnet: str | None = None) -> dict:
        """A perimeter block alone (RB1): whether its pair's NSG still governs the VM's subnet, asked
        first — before its content and its precedence (RSM3, #1057, E7). The customer took that NSG
        off the subnet, an allow added there: the block was said « contourné », the pair intact on an
        NSG that governs nothing; without the allow, « ne couvre pas … (autre subnet) » — both false on
        their cause, and a pair read gone was put back on whatever NSG the subnet carries now. Every
        NIC of the VM off that NSG: gone for where it lies (`perimeter_off`), said, never put back.
        The NICs off it into `reach["off"]`, read once. Answers what stops the check here — the NICs
        unreadable (their subnet too: A0, never gone nor held), the pair's NSG off the subnet —, {}
        otherwise."""
        seen: list = reach.setdefault("seen", [])         # its NICs, the subnet's scope of its precedence (ISO12c)
        try:
            reach["off"] = self._off_perimeter(rg, vm_name, nsg_rg, nsg_name, seen=seen)
        except Exception as exc:
            return {"verified": None, "method": "nsg_check",
                    "error": f"blocage non vérifiable : cartes illisibles ({_first_line(exc)[:_ERR_MAX]})"}
        # The subnet its entry notes (RSM3b): its NSG off it, gone there, whatever NIC of the VM it governs elsewhere.
        cause = self._home_cause(nsg_rg, nsg_name, subnet, seen) if subnet else None
        if cause == "deleted":                # the subnet noted gone (a 404): as an entry that notes none (RSM3)
            cause = subnet = None
        if cause == "unread":
            return {"verified": None, "method": "nsg_check",
                    "error": f"block not verifiable: the subnet {_short(subnet)} it protects unreadable"}
        if cause is None and (not seen or len(reach["off"]) < len(seen)):
            return {}
        cause = cause or ("moved" if subnet else None)
        return {"verified": False, "method": "nsg_check", "perimeter_off": f"{nsg_rg}/{nsg_name}",
                "perimeter_nsg": nsg_name, **({"perimeter_cause": cause} if cause else {}),
                "error": off_error(nsg_name, vm_name, cause, subnet)}

    def _promote(self, prev: dict | None, off_ids: set | None, nic_id: str, nsg: str,
                 rule_name: str, resource_id: str = "") -> tuple[list[str], list[dict], list[str]]:
        """A promotion's drop of the VM block `prev` once the perimeter `rule_name` stands on
        `nsg` (rg/name): (dropped, kept, guarded). Each placement of a NIC behind it goes —
        but each of its two rules asks first the guard every removal by name asks
        (_held_by_turned, I4B; I4P, #466): one someone turned into an allow that lets the
        attacker reach another live NIC (an old address taken up, a NIC's NSG shared with a
        VM of another subnet, off the perimeter), taken off, cut that VM off where no
        perimeter reaches. One kept, the pair stays whole, on Azure and in the state
        (`kept`), for the unblock, which asks again — half taken off, the next pass read our
        own delete as a disappearance. A delete that fails stops the pair's: the first refused,
        the second is not tried, the pair stays whole; the second refused, the first is gone —
        either way the placement stays in the state and the unblock reads it again (before,
        swallowed: the rule left on Azure, unknown to the state). `guarded`: what stays, said
        (« …/rule gardée : … », or the delete's error). A NIC off the perimeter (`off_ids`),
        or unknown (None): kept as before. A legacy single-rule entry: the primary NIC's. A rule
        under an earlier version's name goes only when proven the placement's (older_names,
        SEC-H): written over since by a homonym whose hash met, the pair stays whole, said."""
        dropped: list[str] = []
        kept: list[dict] = []
        guarded: list[str] = []
        guard: dict = {}
        q3: dict = {"foreign": [], "dropped": []}       # BLK2-Q3: what a grouped pair holds that no entry names
        mates = [x.get("nic_id", "") for x in (prev or {}).get("placements", [])]

        from glorfindel.providers.azure.older_names import older_undo_refusal, recorded_names
        from glorfindel.response.state import _load_block_entries
        placed = recorded_names({}, _load_block_entries(resource_id) if resource_id else [], resource_id)

        from glorfindel.providers.azure.grouped_cover import uncovered
        cover: dict = {}

        def lifts(pl: dict, mates) -> bool:   # BLK2b4: never rewritten before the proof of coverage (§8, M2576)
            if why := uncovered(self._network, cover, nsg, rule_name, prev["ip"], pl):
                guarded.append(why)
                return False
            return self._lift_grouped(pl, prev["ip"], resource_id, guard, mates, guarded, [], q3)

        def drops(nsg_rg: str, nsg_name: str, rule: str, nic: str, mates) -> bool:
            if is_grouped_name(rule):         # BLK2b1: a grouped pair by its content, never both names
                return lifts({"nic_id": nic, "nsg_rg": nsg_rg, "nsg_name": nsg_name, "rule": rule}, mates)
            names = (rule, f"{rule}-out")
            short = nic.rstrip("/").rsplit("/", 1)[-1]
            said = [w for n in names if (w := older_undo_refusal(self._network, nsg_rg, nsg_name, n, nic, short,
                                                                 placed, "promotion non vérifiée"))]
            if said:
                guarded.extend(said)
                return False
            held = [w for n in names if (w := _held_by_turned(self._network, guard, nsg_rg, nsg_name, n, nic, mates))]
            held = held or next(([e] for n in names if (e := self._delete_rule(nsg_rg, nsg_name, n))), [])
            guarded.extend(held)
            return not held
        for pl in (prev or {}).get("placements", []):
            if off_ids is None or (pl.get("nic_id") or "").rstrip("/").lower() in off_ids:
                kept.append(pl)               # not behind the perimeter (or unknown): kept
            elif pl.get("grouped"):           # BLK2b1: the list written again without it (§8), never deleted
                (dropped.append(pl["rule"]) if lifts(pl, mates) else kept.append(pl))
            elif drops(pl["nsg_rg"], pl["nsg_name"], pl["rule"], pl.get("nic_id", ""), mates):
                dropped.append(pl["rule"])
            else:
                kept.append(pl)
        if prev and prev.get("rule") and not prev.get("placements") and prev["rule"] != rule_name and not (
                grouped_on() and prev.get("scoped") is False):   # BLK2b3: the old pair by `perimeter_from` (I4D)
            old_rg, old_name = (prev.get("nsg") or nsg).split("/", 1)
            if drops(old_rg, old_name, prev["rule"], nic_id, [nic_id]):
                dropped.append(prev["rule"])
            else:
                kept.append({"nic_id": nic_id, "nsg_rg": old_rg, "nsg_name": old_name,
                             "scope": prev.get("nsg_scope") or "nic", "shared_nsg": False, "ips": [],
                             "rule": prev["rule"]})
        kept = [{**k, "grouped": True} if is_grouped_name(k.get("rule") or "") else k for k in kept]
        from glorfindel.providers.azure.grouped_lift import foreign_line
        guarded += [foreign_line(x) for x in q3["foreign"]]      # said `foreign` by the block (BLK2b2)
        guarded += [f"{m}: no longer on Azure and refused by the guard now, not written again, its entry closed "
                    "there (BLK2-Q6)" for m in q3.get("abandoned", [])]     # BLK2b4: limit (a) of BLK2b2
        guarded += [f"{m}: refused by the guard now, held by one rule of the grouped pair only, kept that way "
                    "(ISO9, BLK2-Q6)" for m in q3.get("one_way", [])]
        return dropped, kept, guarded

    @staticmethod
    def _perimeters_recorded(ip: str, but: str) -> set[tuple[str, str]]:
        """(rg, NSG) of the perimeter blocks of `ip` another VM's entry records — theirs."""
        from glorfindel.response.state import active_blocks
        return {tuple(e["nsg"].lower().split("/", 1)) for e in active_blocks()
                if e.get("ip") == ip and e.get("scoped") is False and "/" in (e.get("nsg") or "")
                and (e.get("resource_id") or "").rstrip("/").lower() != but.rstrip("/").lower()}
