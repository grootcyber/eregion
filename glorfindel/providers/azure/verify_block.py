"""verify_block_ip: a block read on Azure by content, NIC by NIC, behind the quarantine
and the perimeter too (split out of unblock.py, I4B: moved without change).
"""
from __future__ import annotations

from glorfindel.providers.azure.block_pair import BlockPairMixin
from glorfindel.providers.azure.nsg import (_block_bypassed, _bypass_certain, _bypass_unsure, _describe_shadowing,
                                            _threat_open)
from glorfindel.providers.azure.perimeter import off_note
from glorfindel.providers.azure.unblock import _entry_ip
from glorfindel.response.ids import _parse_vm_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line
from glorfindel.response.state import _load_block_entries


def _ways(names: list[str]) -> str:
    """The way a perimeter pair no longer denies, by the names of its rules gone (I3W's review):
    « inbound » (its rule alone), « outbound » (its `-out` alone), both: "" — never half the pair
    said as the whole."""
    out = {str(n).lower().endswith("-out") for n in names}
    return "" if out == {True, False} else " outbound" if out == {True} else " inbound"


_Q_UNREAD = "quarantaine illisible"   # why a NIC behind a quarantine unread is not judged (L1Nd, INV5b)


class VerifyBlockMixin(BlockPairMixin):
    """Verifying IP blocks (part of AzureConnector)."""

    def verify_block_ip(self, ip: str, resource_id: str) -> dict:
        """Confirm the block is in place: the inbound AND the outbound rule of every
        placement. Checking only the inbound one let a missing `-out` rule (egress /
        C2 / exfil path still open) pass as verified."""
        if self.dry_run:
            return {"verified": True, "method": "dry_run"}
        if not ip:
            return {"verified": False, "method": "nsg_check", "error": "no IP provided"}

        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        # The address as the block wrote it (ISO19, as the unblock reads it): `::ffff:a.b.c.d` its IPv4's.
        ip = _entry_ip(_load_block_entries(resource_id), ip)
        entry = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), None)

        # Multi-NIC VM block: every NIC must be blocked — by ONE of its placements, both
        # rules present and the threat not let through. A re-block can leave an earlier,
        # bypassed placement next to a sound one: all of them used to have to hold, and
        # the sound block read as bypassed (L24, blocks in the invariant machine).
        # Against the NICs as they are NOW: a NIC whose IP changed since the block was
        # checked against the old one and read as blocked — the new address open (L26).
        if entry and entry.get("placements"):
            port = entry.get("threat_port")
            # Unreadable NICs: a missing rule still fails the check; a block that looks
            # whole can't be confirmed against addresses that weren't read.
            current: dict | None = None
            targets: dict = {}
            nics_unread = ""
            try:
                targets = {t0["nic_id"].rstrip("/").lower(): t0
                           for t0 in self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)}
                current = {n: t0.get("private_ips") or [] for n, t0 in targets.items()}
            except Exception as exc:
                nics_unread = _first_line(exc)[:_ERR_MAX]
            groups: dict = {}
            for p in entry["placements"]:
                nic = (p.get("nic_id") or "").rstrip("/").lower()
                if current is not None and nic and nic not in current:
                    continue                         # no longer one of the VM's NICs
                groups.setdefault(nic or tuple(p.get("ips") or []), []).append(p)
            missing, unread, bypass, exposure, unknown, maybe = [], [], [], [], [], []
            held_missing: list[str] = []
            cache: dict = {}
            # A perimeter block (RB1) — in the same entry, or another VM's on the subnet: a
            # NIC whose own rules are gone is still blocked where it covers it — "no longer
            # blocked" was said of an IP it still cut off. `open_nics`: what nothing of ours
            # blocks any more.
            perimeter = self._merged_perimeter(entry)
            held_by, open_nics, unsure = [], [], []
            by_group: dict = {}             # why each of `unsure` that was read is not known, by name (N1228b)
            # NICs not judged (rules or precedence unread), and those proven blocked: a bypass or a
            # rule gone elsewhere dropped them — the perimeter block took an unread NIC for covered,
            # the card left it out (I3P, review).
            undecided, proven = [], []
            unknown_why: dict = {}          # why each NIC is not judged, said by the perimeter block (I3Q)
            q_unknown: set[str] = set()     # NICs behind a quarantine whose verdict is unknown (INV5b)

            def _stand(t0) -> bool:
                # Where a NIC stands once its own block no longer holds: cut off by a
                # perimeter (True), unknown, or open — each NIC said where it is (I3P, #366).
                short = t0["nic_short"] if t0 else ""
                holds = self._perimeter_holds(cache, t0, ip, port)
                if holds == "holds":
                    held_by.append(short)
                    return True
                if short in q_unknown and holds in ("no", "group"):
                    # Its pair on a governing NSG gone or bypassed, the quarantine unread (INV5b): it may cut the IP
                    # off — unknown, never « plus bloquée » (as L26/L1Nd say it where no placement governs it).
                    undecided.append(short)
                    unknown_why[short] = _Q_UNREAD
                    return False
                if short:
                    (unsure if holds in ("unknown", "group") else open_nics).append(short)
                    by_group.update({short: self._group_words(cache, t0)} if holds == "group" else {})
                return False

            def _lost(t0, names: list[str]) -> None:
                (held_missing if _stand(t0) else missing).extend(names)
            added: list[str] = []      # a NIC's name in `missing`, never a rule's (I3W): `missing_nics`
            if current is not None and any(p.get("nic_id") for p in entry["placements"]):
                for n in [n for n in current if n not in groups]:       # a NIC added since
                    if not self._left_to_perimeter(cache, perimeter, targets.get(n), ip, port):
                        t1 = targets.get(n)
                        if perimeter and t1 and self._perimeter_holds(cache, t1, ip, port) == "unknown":
                            # Its perimeter unread (the pair's listing a 429): unknown, never « no rule of this
                            # block on it » nor put back on a guess — the pair may hold it (A0; I3W's review, 2).
                            unread.append(f'{t1["nic_short"]}: périmètre illisible')
                            undecided.append(t1["nic_short"])
                            unknown_why[t1["nic_short"]] = "périmètre illisible"
                            continue
                        added.append(n.rsplit("/", 1)[-1])
                        _lost(t1, added[-1:])
            for nic, ps in groups.items():
                # Only an NSG that governs the NIC NOW blocks anything: in quarantine, the
                # NIC's own NSG — where the block lies — is off it until the release. The
                # quarantine then blocks everything, as long as it is intact; emptied, the
                # attacker went through while the block's rules read as present (L26).
                t0 = targets.get(nic) if isinstance(nic, str) else None
                off_gone: list[str] = []         # its rules off the NIC, read gone behind an unknown quarantine
                if t0 is not None:
                    governing = {(v["nsg_rg"].lower(), v["nsg_name"].lower()) for v in self._nic_nsg_views(t0)}
                    off = [p for p in ps if (p["nsg_rg"].lower(), p["nsg_name"].lower()) not in governing]
                    ps = [p for p in ps if p not in off]
                    if t0.get("quarantine"):
                        q = self._quarantine_blocks(t0["quarantine"], ip, cache, t0, resource_id)
                        if q == "blocks":
                            # Blocked now, by the quarantine. The block's own rules may
                            # be gone (a `terraform apply`): said, so the reassertion puts
                            # them back or alerts BEFORE the release opens the NIC (A0).
                            own_ips = (current or {}).get(nic) or None
                            for p in ps + off:
                                st, names = self._block_pair_state(cache, p["nsg_rg"], p["nsg_name"],
                                                                   p["rule"], ip, own_ips or p.get("ips") or None)
                                if st in ("absent", "altered"):
                                    held_missing += names
                            proven.append(t0["nic_short"])
                            continue
                        if q == "unknown":
                            # Unknown whether the quarantine cuts the IP off (the config unread: its
                            # forensic access unknown) — but the block's own rules, off the NIC, are
                            # read all the same (L1Nd, #795): gone (their NSG deleted, a `terraform
                            # apply`), they are said gone — the NIC left unknown, never « plus
                            # bloquée » —, as where a perimeter is unread (`_lost`, I3P). Said
                            # unknown alone, the pass wrote an « unverified » card and the
                            # disappearance went unsaid while the config stayed unread. Unreadable
                            # (a 429), they stay unknown, never read absent (A0). Read too when another
                            # placement lies on an NSG that governs the NIC (INV5): only that one was
                            # judged, and a rule narrowed on the NIC's own NSG, the one the release
                            # puts back, went unsaid.
                            own_ips = (current or {}).get(nic) or None
                            for placement in off:
                                st, names = self._block_pair_state(
                                    cache, placement["nsg_rg"], placement["nsg_name"], placement["rule"], ip,
                                    own_ips or placement.get("ips") or None)
                                if st in ("absent", "altered"):
                                    off_gone += names
                        q_unknown.update([t0["nic_short"]] if q == "unknown" else [])
                        if q == "unknown" and not ps:
                            missing += off_gone
                            unread.append(f'{t0["nic_short"]}: {t0["quarantine"]["nsg_name"]}')
                            undecided.append(t0["nic_short"])
                            unknown_why[t0["nic_short"]] = _Q_UNREAD
                            continue
                    # Its subnet's NSG unread (a 429): a placement off its views may lie there —
                    # never « ne gouverne plus », its rules put back on a guess and the NIC said
                    # open behind a perimeter that cut it off (I3N, #746). Unknown, unless another
                    # placement proves it blocked.
                    off_unsure = [f'{p["rule"]} ({p["nsg_name"]})' for p in off] if t0.get("subnet_unreadable") else []
                    if not ps and off_unsure:
                        unread.append(f'{t0["nic_short"]}: NSG du subnet illisible')
                        undecided.append(t0["nic_short"])
                        unknown_why[t0["nic_short"]] = "NSG du subnet illisible"
                        continue
                    if not ps:
                        # Said gone, its NSG off the NIC — and read there all the same (L1N, #795): a card
                        # acknowledged while its rules lay on that NSG, deleted since (a `terraform apply`),
                        # read « no worse » by the names alone, and the release put the NSG back without
                        # them in silence. Read for `rules_seen` only (L1G): unreadable, left out, as before.
                        for p in off:
                            self._list_rules(cache, p["nsg_rg"], p["nsg_name"])
                        _lost(t0, [f'{p["rule"]} ({p["nsg_name"]} ne gouverne plus {t0["nic_short"]})' for p in off])
                        continue
                else:
                    off_unsure = []
                now = current.get(nic) if current is not None and isinstance(nic, str) else None
                ips_of = {id(p): now if now is not None else (p.get("ips") or None) for p in ps}
                nic_missing, nic_unread, nic_bypass, nic_unknown, nic_half = [], list(off_unsure), [], [], []
                for p in ps:
                    st, names = self._block_pair_state(cache, p["nsg_rg"], p["nsg_name"], p["rule"],
                                                       ip, ips_of[id(p)] or None)
                    if st in ("absent", "altered"):          # altered: put back like missing
                        nic_missing += names
                        # What is left of the pair, an allow before it (L1C, #369): gone AND
                        # bypassed, both said — the bypass was never read, never carded.
                        half = self._half_bypassed(cache, p, ip, ips_of[id(p)] or None, port)
                        nic_bypass += [f for f in half if f not in nic_bypass]
                        nic_half += names if half else []
                        continue
                    if st == "unknown":
                        nic_unread += names
                        continue
                    found = self._shadowed_deny(
                        cache, p["nsg_rg"], p["nsg_name"], p["rule"],
                        inbound_src=[ip], inbound_dst=ips_of[id(p)] or None,
                        outbound_src=ips_of[id(p)] or None, outbound_dst=[ip], port=port)
                    if found is None or self._threat_open(found) and not _bypass_certain(found):
                        # An allow by tag on the threat port, its membership unknown (ISO4b): never `True`, nor
                        # « bypassed » — the precedence unknown, the rule named.
                        nic_unknown.append(f'{p["nsg_rg"]}/{p["nsg_name"]}')
                        maybe += [f for f in _bypass_unsure(found or []) if f not in maybe]
                    elif self._threat_open(found):
                        nic_bypass += [f for f in found if f not in nic_bypass]
                    else:
                        exposure += found
                        proven += [t0["nic_short"]] if t0 else []
                        held_missing += off_gone    # blocked here, its rules off it gone: said (INV5)
                        break                       # this NIC is blocked
                else:
                    missing += off_gone
                    if nic_bypass:
                        bypass += [f for f in nic_bypass if f not in bypass]
                        if nic_half:
                            # Everything gone on the NIC, not only the half pair's: another
                            # placement wholly gone was dropped — the card said less (review).
                            _lost(t0, nic_missing)
                        else:
                            # Its own block passed: still cut off where a perimeter holds —
                            # « n'est plus bloquée » was said of a NIC it still cut off (I3P).
                            _stand(t0)
                    elif nic_unread or nic_unknown:
                        undecided += [t0["nic_short"]] if t0 else []
                        unknown_why.update({t0["nic_short"]: "règles illisibles" if nic_unread else
                                            "préséance illisible"} if t0 else {})
                        unread += nic_unread
                        unknown += [u for u in nic_unknown if u not in unknown]
                    else:
                        _lost(t0, nic_missing)
            pair: dict = self._pair_off(cache, perimeter, targets, unread, ip, entry.get("perimeter_subnet"))  # RSM3(b)
            if perimeter and not pair:      # its own pair: gone, put back like the VM's rules
                st, names = self._block_pair_state(cache, *perimeter, ip, None)
                if st in ("absent", "altered"):
                    (missing if missing else held_missing).extend(names)
                    # Said apart too, in every branch (I3W, #778): the VM held by its own block, the
                    # pair fell in `held_missing`, the check `True` — and the perimeter block said
                    # `blocked`, « denied for ALL VMs on the subnet », the other VMs reached. Read by
                    # the block alone: the drift card and the reassertion read what they read.
                    pair = {"perimeter_gone": names, "perimeter_nsg": perimeter[1]}
                elif st == "unknown":            # never read as there (RB1, review)
                    unread += [f"{n} ({perimeter[1]})" for n in names]
                    # Unread: never « gone » (A0), nor « denied for ALL VMs » (I3W's review) — by name.
                    pair = {"pair_unread": names, "perimeter_nsg": perimeter[1]}
                else:                            # whole: its precedence too, said apart from the VM's (ISO12)
                    pair = self._pair_precedence_said(cache, perimeter, ip, entry, list(targets.values()))
            # NICs unread: no perimeter checked for them — not known, never « plus bloquée » (I3P).
            said = {**({"held_by_perimeter": held_by, "perimeter_rule": self._block_rule_prefix(ip)} if held_by else {}),
                    **({"perimeter_unread": unsure} if unsure else {}),
                    **({"perimeter_group": by_group} if by_group else {}),
                    **({"nics_unread": nics_unread} if nics_unread else {}),
                    **({"nics_unknown": undecided, "nics_unknown_why": unknown_why} if undecided else {}),
                    **({"blocked_nics": proven} if proven else {}), **pair}
            if missing:
                # A bypass goes with what is gone (L1C, #369): dropped, no bypass card was
                # ever written while a rule of the VM was missing (L1).
                nics = [n for n in added if n in missing]
                return {"verified": False, "method": "nsg_check", "missing_rules": missing,
                        "open_nics": open_nics, **said, **({"shadowed_by": bypass} if bypass else {}),
                        **({"missing_nics": nics} if nics else {}), **self._rules_seen(cache, entry),
                        "error": f"rules missing: {', '.join(missing)}"
                                 + (f" ; contourné : {_describe_shadowing(bypass)}" if bypass else "")}
            if bypass:
                # What is gone goes with the bypass (I4C): the merged perimeter's pair lifted
                # by another VM's unblock, the VM's own rules there but bypassed — the bypass
                # alone was said, the pair's disappearance dropped, and the reassertion,
                # finding nothing missing, neither put it back nor said so (L1).
                # Where each NIC stands goes with it too (I3P, #366): dropped, a card naming no
                # NIC said the IP no longer blocked where a perimeter still cut it off.
                return {**self._block_bypassed(ip, bypass), **({"held_missing": held_missing} if held_missing else {}),
                        "open_nics": open_nics, **said, **self._rules_seen(cache, entry)}
            if unread:
                return {"verified": None, "method": "nsg_check", "unreadable_rules": unread, **pair,
                        "error": "blocage non vérifiable : règles illisibles (" + ", ".join(unread) + ")"}
            if unknown:
                said_unknown = self._precedence_unknown(unknown, nics_covered=len(groups), maybe=maybe)
                if held_missing:
                    # Its perimeter pair gone beside it (ISO4b): said gone, as the bypass says it — under the
                    # unknown alone the pair went unsaid, never put back (L1, the machine).
                    return {**said_unknown, "verified": False, "held_missing": held_missing, **said,
                            **self._rules_seen(cache, entry),
                            "error": f"rules missing: {', '.join(held_missing)}; {said_unknown['error']}"}
                # The NICs not judged beside it kept (ISO4c, #1607): their listing unread (`nics_unread`, named in its
                # error too), each NIC's why (`nics_unknown`) — dropped, the card named none. Its rules read in place
                # close their episode all the same (`_unknown_in_place`: said again, never silenced).
                return {**said_unknown, **said, **({"error": f"the VM's NICs unreadable ({nics_unread}); "
                                                             f"{said_unknown['error']}"} if nics_unread else {})}
            if nics_unread:
                return {"verified": None, "method": "nsg_check", **pair,
                        "error": f"blocage non vérifiable : cartes illisibles ({nics_unread})"}
            # Threat port blocked; other ports the attacker still reaches are reported.
            return {"verified": True, "method": "nsg_check", "nics_covered": len(groups),
                    **({"exposure": exposure} if exposure else {}),
                    **({"held_missing": held_missing} if held_missing else {}), **said,
                    **self._rules_seen(cache, entry)}

        # Perimeter (subnet) block, or legacy single-rule entry: check the recorded pair.
        if entry and entry.get("nsg") and entry.get("rule"):
            nsg_rg, nsg_name = entry["nsg"].split("/", 1)
            pair_cache: dict = {}
            st, names = self._block_pair_state(pair_cache, nsg_rg, nsg_name, entry["rule"], ip, None)
            missing = names if st in ("absent", "altered") else []
            if st == "unknown":
                return {"verified": None, "method": "nsg_check", "unreadable_rules": names,
                        **({"pair_unread": names, "perimeter_nsg": nsg_name} if entry.get("scoped") is False else {}),
                        "error": "blocage non vérifiable : règles illisibles"}
            reach: dict = {"off": []}        # its NSG off the VM's subnet: gone there, never bypassed (RSM3, #1057)
            if entry.get("scoped") is False and (stop := self._pair_at_home(rg, vm_name, nsg_rg, nsg_name, reach,
                                                                            entry.get("perimeter_subnet"))):
                return stop
            if not missing:
                # A perimeter block has no destination scope: any VM behind the NSG (the merged entry's reading, ISO12),
                # of the subnet it protects (ISO12c: the NICs read by `_pair_at_home`; a legacy entry, as before).
                shadowed, unknown = self._pair_precedence(pair_cache, nsg_rg, nsg_name, entry["rule"], ip, entry,
                                                          reach.get("seen"))
                if _bypass_certain(shadowed):
                    return self._block_bypassed(ip, shadowed)
                # Its precedence unknown (an allow by tag before it, its order unread, ISO4b): the NICs off its subnet
                # read all the same — one it doesn't cover said with the doubt, never left unsaid (ISO4c, #1607).
                doubt = (self._block_bypassed(ip, shadowed) if self._threat_open(shadowed) else
                         self._precedence_unknown(unknown, rule=entry["rule"]) if unknown else {})
                held: list[str] = []
                if entry.get("scoped") is False:     # the VM's NICs it doesn't cover (RB1, review)
                    targets = reach["off"]          # read once, before its precedence (RSM3)
                    # Off it, a NIC another perimeter block cuts off on its own subnet (another VM's
                    # entry) is blocked: « l'IP les atteint » was said of it (L1Qs, #424).
                    stand = {t["nic_short"]: self._perimeter_holds(pair_cache, t, ip, entry.get("threat_port"))
                             for t in targets}
                    held = [n for n, s in stand.items() if s == "holds"]
                    off = [n for n, s in stand.items() if s == "no"]
                    unsure = [n for n, s in stand.items() if s in ("unknown", "group")]
                    said = {**({"held_by_perimeter": held, "perimeter_rule": entry["rule"]} if held else {}),
                            **({"perimeter_unread": unsure} if unsure else {})}
                    # Read, but behind an allow of a group: why, by name, never « illisible » (N1228b's review).
                    group = {t["nic_short"]: self._group_words(pair_cache, t) for t in targets
                             if stand[t["nic_short"]] == "group"}
                    said |= {"perimeter_group": group} if group else {}
                    also = "".join([f"; on {n}, {why}" for n, why in group.items()]
                                   + ([f"; {doubt['error']}"] if doubt else []))
                    if off:
                        return {**doubt, "verified": False, "method": "nsg_check", "uncovered_nics": off,
                                "open_nics": off, **said,
                                "error": f"le périmètre ne couvre pas {', '.join(off)} (autre subnet)" + also}
                    if unsure:
                        blind = [n for n in unsure if n not in group]
                        return {**doubt, "verified": None, "method": "nsg_check", **said,
                                "error": f"blocage non vérifiable : périmètre de {', '.join(blind)} illisible" + also
                                if blind else f"block not verifiable: {also[2:]}"}
                if doubt:
                    return {**doubt, **({"held_by_perimeter": held, "perimeter_rule": entry["rule"]} if held else {})}
                return {"verified": True, "method": "nsg_check", "rule": entry["rule"],
                        **({"held_by_perimeter": held} if held else {}),
                        **({"exposure": shadowed} if shadowed else {})}
            # What is left of the pair, an allow before it (L1R): said with what is gone, as
            # for a VM's block (L1C) — this path read the pair « missing » alone.
            half = self._half_bypassed(pair_cache, {"nsg_rg": nsg_rg, "nsg_name": nsg_name, "rule": entry["rule"]},
                                       ip, None, entry.get("threat_port"))
            return {"verified": False, "method": "nsg_check", "missing_rules": missing,
                    **({"perimeter_gone": missing, "perimeter_nsg": nsg_name} if entry.get("scoped") is False else {}),
                    **({"shadowed_by": half} if half else {}), **self._rules_seen(pair_cache, entry),
                    "error": f"rules missing: {', '.join(missing)}"
                             + (f" ; contourné : {_describe_shadowing(half)}" if half else "")}

        # No state — recompute per-NIC names (multi-NIC) and check coverage.
        prefix = self._block_rule_prefix(ip)
        targets = self._get_vm_nic_targets(rg, vm_name)
        uncovered, unread = [], []
        found: dict[str, tuple] = {}
        pair_cache: dict = {}
        for t0 in targets:
            bases = (*self._placement_rule_bases(prefix, vm_name, t0["nic_short"], t0["nic_id"]),
                     *self._older_rule_bases(prefix, vm_name, t0["nic_short"], t0["nic_id"]),
                     self._legacy_rule_base(prefix, vm_name, t0["nic_short"], t0["nic_id"]))
            present = [(t, base) for t in self._nic_nsg_views(t0) for base in bases
                       if self._rules_present(t["nsg_rg"], t["nsg_name"], [base, f"{base}-out"])]
            # Only a pair proven by its content blocks the NIC as it is now (I4A; ISO5: the first present, altered —
            # narrowed to some source ports — was kept and said verified); one unread proves nothing either way.
            states = [self._block_pair_state(pair_cache, h[0]["nsg_rg"], h[0]["nsg_name"], h[1], ip,
                                             t0["private_ips"] or None)[0] for h in present]
            hit = next((h for h, st in zip(present, states) if st == "present"), None)
            if hit:
                found[t0["nic_id"]] = (hit[0]["nsg_rg"], hit[0]["nsg_name"], hit[1])
            else:
                (unread if "unknown" in states else uncovered).append(t0["nic_short"])
        if uncovered:
            return {"verified": False, "method": "nsg_check", "uncovered_nics": uncovered,
                    "error": f"NIC(s) not covered: {', '.join(uncovered)}"}
        if unread:
            return {"verified": None, "method": "nsg_check", "unreadable_nics": unread,
                    "error": f"block not verifiable: rules unreadable ({', '.join(unread)})"}
        shadowed, unknown = self._precedence([     # on the listings the pairs were read from (ISO5)
            (*found[t["nic_id"]], {"inbound_src": [ip], "inbound_dst": t["private_ips"] or None,
                                   "outbound_src": t["private_ips"] or None, "outbound_dst": [ip]})
            for t in targets], pair_cache)
        if shadowed:
            return self._block_bypassed(ip, shadowed)
        if unknown:
            return self._precedence_unknown(unknown, nics_covered=len(targets))
        return {"verified": True, "method": "nsg_check", "nics_covered": len(targets)}

    def _sort_off_perimeter(self, check: dict, off: list[dict], ip: str, port, resource_id: str
                            ) -> tuple[list[str], list[str], str]:
        """A perimeter block's NICs off its subnet, as its verification read them when it concluded
        `False` (I3Q, #771): (proven open, unread, the unread said with why). Proven held (its own
        block read whole, `blocked_nics`, or a perimeter, `held_by_perimeter`): in neither (I3P).
        « The IP still reaches them » only on a proof (`open_nics`); never of a NIC read of none,
        that its verification couldn't read: unread, with why.
        The perimeter alone (no placement of the VM): a pair bypassed or gone stops the
        verification before the NICs off it (`_block_bypassed`, « rules missing »). Each is asked
        here, as that verification would have: held, unknown, or open — open, nothing else of ours
        blocks it (I3Q's review: a NIC the IP reached was said « unverified »). One that holds a
        block of its own is never read open on its perimeter alone: unread. Its perimeter read, an allow of a
        group before it: why, by name (`perimeter_group`, noted on `check`), never « illisible » (N1228b)."""
        held = {*(check.get("blocked_nics") or []), *(check.get("held_by_perimeter") or [])}
        opened, unsure = set(check.get("open_nics") or []), set(check.get("perimeter_unread") or [])
        known = dict(check.get("nics_unknown_why") or {})
        why = {n: known.get(n, "illisible") for n in check.get("nics_unknown") or []}
        entry = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), {})
        own = {(p.get("nic_id") or "").rstrip("/").lower() for p in entry.get("placements") or []}
        cache: dict = {}
        group = check["perimeter_group"] = dict(check.get("perimeter_group") or {})
        for t in off:
            n = t["nic_short"]
            if n in held | opened | unsure or n in why or t["nic_id"].rstrip("/").lower() in own:
                continue
            stand = self._perimeter_holds(cache, t, ip, port)
            (held if stand == "holds" else opened if stand == "no" else unsure).add(n)
            group.update({n: self._group_words(cache, t)} if stand == "group" else {})
        names = [t["nic_short"] for t in off if t["nic_short"] not in held]
        unread = [n for n in names if n not in opened]
        other = "cartes illisibles" if check.get("nics_unread") else "non lue"
        said = ", ".join(f"{n} ({group.get(n, 'périmètre illisible') if n in unsure else why.get(n, other)})"
                         for n in unread)
        return [n for n in names if n in opened], unread, said

    @staticmethod
    def _say_gone(out: dict, check: dict, vm_name: str) -> None:
        """What a perimeter block's check read gone, said by the block (I3W, #778): its own pair
        (`perimeter_gone`, in every branch of the check — `True` too, the VM held by its own block),
        the rules of the VM its `False` read gone (`missing_rules`), and the NICs without a rule
        of the block (`missing_nics`), each in its own key and sentence — « Rules of this block
        missing » named a NIC as a rule (I3Q's review). The pair gone: never « denied for ALL VMs
        on the subnet », the status partial — it was `blocked`, the subnet's other VMs reached.
        On the block's fresh answer, its note the head alone.
        Half the pair gone, the way it no longer denies said, never both (I3W's review); the pair
        unread (`pair_unread`), never « denied for ALL VMs » nor « gone » (A0): unverified."""
        pair = [str(n) for n in check.get("perimeter_gone") or []]
        unread = [str(n) for n in check.get("pair_unread") or []]
        nics = [str(n) for n in check.get("missing_nics") or []]
        lost = (check.get("missing_rules") or []) if check.get("verified") is False else []
        rules = [str(n) for n in lost if str(n) not in nics and str(n) not in pair]
        if off := check.get("perimeter_off"):    # its pair's NSG off the VM's subnet (RSM3): never `blocked`
            out.update(status="blocked_partial", perimeter_off=off,
                       note=off_note(out["nsg"], off, vm_name, check.get("perimeter_cause")))
        if not (pair or unread or rules or nics):
            return
        out["status"] = "blocked_partial"
        if pair or rules:
            out["missing_rules"] = pair + rules
        if pair:
            out["note"] = (f"NSG {out['nsg']} — perimeter block written, then read missing or altered on Azure "
                           f"at its check ({', '.join(pair)}): {out['ip']} is no longer denied{_ways(pair)} by it "
                           "for the VMs on the subnet until it is put back.")
        elif unread:
            out["pair_unread"] = unread
            out["note"] = (f"NSG {out['nsg']} — perimeter block written, its rules unread at its check "
                           f"({', '.join(unread)}): whether it holds for the VMs on the subnet is unverified.")
        if rules:
            out["note"] += f" Rules of this block missing on Azure: {', '.join(rules)}."
        if nics:
            out["missing_nics"] = nics
            out["note"] += f" {vm_name}'s NICs with no rule of this block on them: {', '.join(nics)}."

    _threat_open = staticmethod(_threat_open)

    _block_bypassed = staticmethod(_block_bypassed)
