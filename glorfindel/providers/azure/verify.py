"""verify_isolation and verify_release: read by content, and the precedence of every
allow before our deny (moved from actions.py, A1).
"""
from __future__ import annotations

from glorfindel.providers.azure.fallback_reach import fallback_gaps
from glorfindel.providers.azure.nsg import (_deny_applies, _deny_isolates, _deny_slot, _describe_shadowing,
                                            _rule_name, _shadowing_rules)
from glorfindel.providers.azure.quarantine import _is_quarantine_nsg, PLATFORM_OPEN_NOTE
from glorfindel.response.ids import _parse_vm_resource_id
from glorfindel.response.legacy_state import _older_record
from glorfindel.response.policy import _ERR_MAX, _first_line
from glorfindel.response.state import _held_in_quarantine, _load_isolation_state, _UNKNOWN, StateUnreadable


def _quarantine_view(t0: dict) -> set[tuple[str, str]]:
    """The NSG of our quarantine the NIC carries, as (rg, name) in lowercase — none: an empty set."""
    q = t0.get("quarantine") or {}
    return {(q["nsg_rg"].lower(), q["nsg_name"].lower())} if q.get("nsg_rg") and q.get("nsg_name") else set()


class VerifyMixin:
    """The isolation's verifications (part of AzureConnector)."""

    def verify_isolation(self, resource_id: str) -> dict:
        if self.dry_run:
            return {"verified": True, "method": "dry_run"}

        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)

        # Isolation holds only if EVERY NIC carries a deny pair — a single uncovered NIC
        # is the multi-NIC gap (looks ISOLATED but traffic still flows on the other NIC).
        uncovered: list[str] = []
        unreadable: list[str] = []
        altered: list[str] = []          # our quarantine NSG changed (Q6)
        held: set[str] = set()           # NICs our quarantine NSG holds — nothing to compare
        found: dict[str, list[tuple]] = {}     # nic_id → [(nsg_rg, nsg_name, inbound deny name)]
        halves: list[dict] = []          # half pairs of ours an allow passes, on uncovered NICs
        bare: list[dict] = []            # the NICs no pair of ours covers, read whole (INV17)
        cache: dict = {}
        for t0 in targets:
            unknown = bool(t0.get("subnet_unreadable"))
            hits: list[tuple] = []
            # Glorfindel's quarantine NSG on the NIC (L4): holds if its rules are exactly
            # ours — read by content (Q6). Nothing customer runs before them.
            q = t0.get("quarantine")
            if q:
                st, diff = self._quarantine_state(q, cache)
                if st == "ok":
                    held.add(t0["nic_id"])
                    found[t0["nic_id"]] = []
                    continue
                if st == "altered":
                    altered.append(f'{t0["nic_short"]} ({q["nsg_name"]} : {", ".join(diff)})')
                unknown = unknown or st == "unknown"
            # The deny may sit on the NIC's own NSG and/or on its subnet's (placed there
            # when an ALLOW preceded it on the first): traffic crosses both, one deny that
            # isn't bypassed holds — every one is kept for the precedence check below (the
            # first found used to decide alone, a bypassed leftover over a sound one: L24).
            # Read from the NSG's listing, by content: a homonym's rule of the same name,
            # scoped to its own addresses, isolates nothing here.
            half: list[dict] = []
            for t in self._nic_nsg_views(t0):
                rules = self._list_rules(cache, t["nsg_rg"], t["nsg_name"])
                if rules is None:
                    unknown = True
                    continue
                hit = self._isolating_pair(vm_name, t, rules)
                if hit:
                    hits.append((t["nsg_rg"], t["nsg_name"], hit))
                else:
                    half += self._half_shadowed(vm_name, t, rules)
            if hits:
                found[t0["nic_id"]] = hits
            elif q and t0["nic_short"] in {a.split(" ", 1)[0] for a in altered}:
                # Our quarantine NSG tampered with: put back by the reassertion, which
                # re-applies an isolation that is "missing". What its state records gone is read too (N1220c).
                uncovered.append(t0["nic_short"])
                bare += [] if unknown else [t0]
            else:
                # Not found: missing for sure, or only unreadable (no claim either way).
                (unreadable if unknown else uncovered).append(t0["nic_short"])
                halves += [f for f in half if f not in halves] if not unknown else []
                bare += [] if unknown else [t0]

        if uncovered:
            # The NICs a pair of ours covers, their precedence read all the same (INV15, #2083): an allow
            # before the whole pair of one NIC was never read while another NIC was uncovered (our
            # quarantine NSG read altered, a pair gone) — the drift said, the bypass never.
            covered = [t for t in targets if t["nic_id"] in found]
            halves += [f for f in self._held_precedence(covered, found, cache)[0] if f not in halves]
            # The rules its state records, absent from an NSG that governs an uncovered NIC (INV17, #2088): a
            # NIC uncovered by a deny of ours turned (its source a group), then its pair taken off, read the
            # same — said for the first, the second « not worse » than its card, the VM open again unsaid (L1).
            gone = self._recorded_gone(resource_id, vm_name, bare, cache)
            return {"verified": False, "method": "nsg_check", "uncovered_nics": uncovered,
                    **({"missing_rules": gone} if gone else {}),
                    # What is left of a pair, an allow before it (L1C, #369): said with
                    # what is gone — the bypass was never read while the pair was half gone.
                    **({"shadowed_by": halves} if halves else {}),
                    **({"quarantine_altered": altered,
                        "error": "NSG de quarantaine modifié : " + " ; ".join(altered)} if altered else {}),
                    **({"unreadable_nics": unreadable} if unreadable else {})}
        if unreadable:
            return {"verified": None, "method": "nsg_check", "unreadable_nics": unreadable,
                    "error": "isolation non vérifiable : règles illisibles sur "
                             + ", ".join(unreadable)}

        # Present is not effective: an ALLOW evaluated before the deny still passes its
        # traffic (the bench's allow-ssh at 100 kept SSH open on every "isolated" VM).
        # Every NSG is checked now — a deny no longer forces priority 100 by moving the
        # customer's rules. The check uses the name actually found (a legacy-named
        # isolation used to pass it by finding nothing to compare), on the listing the
        # deny was read from.
        shadowed, unknown, bypassed, gaps = self._held_precedence(targets, found, cache)
        if shadowed:
            # What is gone goes with the bypass (L1B, as I4C for a block): an older pair
            # bypassed on the NIC's NSG, the rules the state records gone from the subnet's
            # — « contournée » alone dropped them, and the reassertion, finding nothing
            # missing, neither put them back nor said so (L1). Only the bypassed NICs answer:
            # one that holds is not gone, whatever stale placement it keeps (review).
            gone = self._recorded_gone(resource_id, vm_name, bypassed, cache)
            return {
                "verified": False, "method": "nsg_check", "shadowed_by": shadowed,
                **({"missing_rules": gone} if gone else {}),
                "error": "isolation contournée : " + _describe_shadowing(shadowed)
                         + " passe avant le deny de Glorfindel"
                         + (f" ; règles disparues : {', '.join(gone)}" if gone else ""),
            }
        if unknown:
            return self._precedence_unknown(unknown, nics_covered=len(targets))
        if gaps:
            # Held in part: nothing gone (no rewrite), no allow to name — its own verdict (ISO7a).
            return {"verified": False, "method": "nsg_check", "fallback_gaps": gaps, "nics_covered": len(targets),
                    "error": "isolation partial: " + " ; ".join(f'{g["nic"]}: {", ".join(g["why"])}' for g in gaps)}
        # Isolated by rules (the quarantine was refused): said, not hidden (Q15).
        platform_open = [t["nic_short"] for t in targets if t["nic_id"] not in held]
        # On a NSG of our quarantine's name read without our tag (N1220a, #2104): its own denies of DNS and IMDS, from
        # `*`, are what closes them there — a homonym's, or ours untagged and altered, never judged: named, so that
        # the put-back it follows is never « whole » (`_reread_said`). An NSG of ours, tagged, is `held` or not here.
        unowned = [f'{t["nic_short"]} ({t["nsg_name"]})' for t in targets
                   if t["nic_id"] not in held and t.get("own_nsg_id") and _is_quarantine_nsg(t["own_nsg_id"])]
        return {"verified": True, "method": "nsg_check", "nics_covered": len(targets),
                **({"platform_open": platform_open, "note": PLATFORM_OPEN_NOTE} if platform_open else {}),
                **({"quarantine_unowned": unowned} if unowned else {})}

    def _held_precedence(self, targets: list[dict], found: dict, cache: dict) -> tuple[list, list, list, list]:
        """The precedence of the denies of ours found on each NIC of `targets` (`found`, by NIC id): one that
        holds for the NIC whole ends it; else its allows before them (`shadowed`, and the NIC in `bypassed`),
        the NSGs whose order is unread (`unknown`), or what the fallback leaves (`gaps`, ISO7a). Read for every
        NIC covered, whatever another NIC reads (INV15)."""
        shadowed: list[dict] = []
        unknown: list[str] = []
        bypassed: list[dict] = []           # the NICs no deny of ours holds (L1B)
        gaps: list[dict] = []               # held, but not whole: the fallback's reach (ISO7a)
        for t in targets:
            # The card's side: `VirtualNetwork` holds its own addresses, whatever their range (ISO7a, R-A07).
            scope = {"inbound_src": None, "inbound_dst": t["private_ips"] or None,
                     "outbound_src": t["private_ips"] or None, "outbound_dst": None, "own_vnet": True}
            nic_shadowed: list[dict] = []
            nic_unknown: list[str] = []
            nic_gaps: list[str] = []
            for nsg_rg, nsg_name, rule in found[t["nic_id"]]:
                res = self._shadowed_deny(cache, nsg_rg, nsg_name, rule, **scope)
                if res == []:
                    # It holds — for the NIC's own addresses, on the ip-configurations its NSG governs: what it
                    # forwards, another subnet's ip-configuration, said (R-A09, R-A12), never « verified ».
                    why = fallback_gaps(t, nsg_rg, nsg_name, rule, self._list_rules(cache, nsg_rg, nsg_name))
                    if not why:
                        break                          # one deny holds for this NIC, whole
                    nic_gaps += [w for w in why if w not in nic_gaps]
                elif res is None:
                    nic_unknown.append(f"{nsg_rg}/{nsg_name}")
                else:
                    nic_shadowed += res
            else:
                if nic_gaps:
                    gaps.append({"nic": t["nic_short"], "why": nic_gaps})
                elif nic_unknown:
                    unknown += [u for u in nic_unknown if u not in unknown]
                else:
                    shadowed += nic_shadowed
                    bypassed += [t] if nic_shadowed else []
        return shadowed, unknown, bypassed, gaps

    def _recorded_gone(self, resource_id: str, vm_name: str, targets: list[dict], cache: dict) -> list[str]:
        """The rules the state's placements record, absent from the listing of an NSG that
        governs their NIC now — `targets`, the bypassed NICs (one our quarantine holds is
        never bypassed: nothing of ours to compare, I1F). An unreadable state or listing
        claims nothing: what can't be read is never said gone. A placement whose NSG carries
        another name of the NIC (its first or second, I4B) as a refusal — its pair, both
        denies (L1C) — was superseded there — a rewrite took it off and the merge kept its
        record: never said gone (L1B, review)."""
        state = _load_isolation_state(resource_id) or {}
        views = {t0["nic_id"].rstrip("/").lower(): {(v["nsg_rg"].lower(), v["nsg_name"].lower())
                                                    for v in self._nic_nsg_views(t0)} | _quarantine_view(t0)
                 for t0 in targets}
        # Our quarantine NSG on the NIC, read altered, governs it too (N1220c, #2106): a pair of ours written there
        # while it was read as the NIC's own (its tag taken off, N1220a) held the VM; taken off once the card was
        # acknowledged, it read the same — the NIC uncovered, nothing more — and the VM open again went unsaid (L1).
        quarantines = {t0["nic_id"].rstrip("/").lower(): _quarantine_view(t0) for t0 in targets}
        gone: list[str] = []
        for p in state.get("placements") or []:
            names = [n for n in (p.get("rule_in"), p.get("rule_out")) if n]
            where = (str(p.get("nsg_rg") or "").lower(), str(p.get("nsg_name") or "").lower())
            nic = (p.get("nic_id") or "").rstrip("/").lower()
            if p.get("kind") == "quarantine" and where in quarantines.get(nic, ()):
                continue        # the quarantine's own denies, not a pair: read by content (`quarantine_altered`, Q6)
            if not names or where not in views.get((p.get("nic_id") or "").rstrip("/").lower(), set()):
                continue
            rules = self._list_rules(cache, p["nsg_rg"], p["nsg_name"])
            by_name = {_rule_name(r).lower(): r for r in rules or []}
            present = set(by_name)
            t0 = next(t for t in targets if t["nic_id"].rstrip("/").lower() == p["nic_id"].rstrip("/").lower())
            ips = t0.get("private_ips") or None
            # Superseded only by a refusal (L1C, #369): a pair of the NIC's names there, both
            # denies that cut it. A name merely present — turned into an allow — replaced
            # nothing: the second name's pair gone beside it was left unsaid, or the card
            # named the wrong rule. Its own pair, whole, has nothing gone; in part, no refusal.
            if any(_deny_isolates(by_name.get(b.lower()), "inbound", ips)
                   and _deny_isolates(by_name.get(f"{b}-out".lower()), "outbound", ips)
                   for b in self._placement_rule_bases("glorfindel-iso", vm_name, t0["nic_short"], t0["nic_id"])):
                continue                                   # superseded on this NSG
            gone += [n for n in names if rules is not None and n.lower() not in present and n not in gone]
        return gone

    def _half_shadowed(self, vm_name: str, t: dict, rules: list) -> list[dict]:
        """A pair of this NIC's on this NSG gone or altered: each of its denies still there —
        one that cuts the NIC, or altered — passed by an allow before it (L1C, #369). Only a
        pair with one deny intact was read: both altered (the `-out` turned into an allow,
        the inbound narrowed to a port), the allow before the inbound was never read (L1R,
        #378). The caller found no pair of the NIC's that cuts it here: none is whole.
        « Whatever it covers » only for a name with the NIC's hash (only Glorfindel writes it):
        an older name, or the VM-suffixed one, is shared by homonyms — a deny of another VM's,
        aimed at its own addresses, read as ours gave a false bypass card (L24; L1R, review).
        Such a name counts only as a deny that applies to the NIC (`_deny_applies`)."""
        by_name = {_rule_name(r).lower(): r for r in rules}
        ips = t.get("private_ips") or None
        hashed = {n.lower() for b in self._placement_rule_bases("glorfindel-iso", vm_name, t["nic_short"], t["nic_id"])
                  for n in (b, f"{b}-out")}
        found: list[dict] = []
        for pair in self._isolation_pairs(vm_name, t):
            slots = {d: _deny_slot(r, d) if n.lower() in hashed or _deny_applies(r, ips) else None
                     for d, n in zip(("inbound", "outbound"), pair) for r in [by_name.get(n.lower())]}
            prio = {d: s for d, s in slots.items() if s is not None}
            if prio:
                found += [{**f, "nsg": f'{t["nsg_rg"]}/{t["nsg_name"]}'} for f in _shadowing_rules(
                    rules, prio, inbound_src=None, inbound_dst=ips, outbound_src=ips, outbound_dst=None, own_vnet=True)]
        return [f for i, f in enumerate(found) if f not in found[:i]]     # once each (two names' halves)

    def _shadowed_deny(
        self, cache: dict, nsg_rg: str, nsg_name: str, rule_name: str, **scope,
    ) -> list[dict] | None:
        """ALLOW rules evaluated before OUR deny `rule_name` on this NSG (see
        _shadowing_rules). None when that can't be established: the NSG's rules are
        unreadable, or our rule (present per `get`) is missing from the listing."""
        rules = self._list_rules(cache, nsg_rg, nsg_name)
        if rules is None:
            return None
        by_name = {_rule_name(r).lower(): r for r in rules}
        prio = getattr(by_name.get(rule_name.lower()), "priority", None)
        if not isinstance(prio, int):
            return None
        # Each direction against its own deny: the outbound one moved behind a customer
        # allow (priority 4000, by hand) read as holding — the inbound one's priority
        # was used for both (A0).
        out = getattr(by_name.get(f"{rule_name}-out".lower()), "priority", None)
        found = _shadowing_rules(rules, {"inbound": prio, "outbound": out if isinstance(out, int) else prio},
                                 **scope)
        return [{**f, "nsg": f"{nsg_rg}/{nsg_name}"} for f in found]

    def _precedence(self, checks: list[tuple], cache: dict | None = None) -> tuple[list[dict], list[str]]:
        """Run _shadowed_deny over (nsg_rg, nsg_name, rule_name, scope) checks.
        Returns (shadowing allows, NSGs whose precedence could not be established). `cache`: the
        listings the denies were judged on — their precedence read on the same ones (ISO5: a second
        listing gave the number of a deny narrowed since the first said it whole)."""
        cache = {} if cache is None else cache
        shadowed: list[dict] = []
        unknown: list[str] = []
        for nsg_rg, nsg_name, rule_name, scope in checks:
            found = self._shadowed_deny(cache, nsg_rg, nsg_name, rule_name, **scope)
            if found is None:
                if f"{nsg_rg}/{nsg_name}" not in unknown:
                    unknown.append(f"{nsg_rg}/{nsg_name}")
            else:
                shadowed += found
        return shadowed, unknown

    @staticmethod
    def _precedence_unknown(unknown: list[str], maybe=(), **extra) -> dict:
        """Rules present but their precedence unreadable — or an allow by tag before them on the threat port,
        its membership unknown (`maybe`, named, ISO4b): no claim either way."""
        return {
            "verified": None, "method": "nsg_check", "precedence_unknown": unknown, **extra,
            **({"maybe_shadowed_by": list(maybe)} if maybe else {}),
            "error": (f"precedence unknown ({_describe_shadowing(list(maybe))} may pass before, a service tag whose "
                      "membership is not read, on " + ", ".join(unknown) + "): the rules are in place, nothing "
                      "proves no allow passes before them") if maybe else (
                      "préséance non vérifiable (règles illisibles sur " + ", ".join(unknown)
                      + ") : les règles sont posées, rien ne garantit qu'aucune allow ne passe avant"),
        }

    def verify_release(self, resource_id: str) -> dict:
        """Confirm that NO NIC still carries an isolation rule of this VM.

        The previous check was `not verify_isolation()`, i.e. "at least one NIC is
        uncovered". A release that failed on one NIC (or on one direction of a single
        NIC) therefore passed as verified while that NIC stayed cut off. A rule whose
        presence can't be read counts as still there: no success claim on an unknown.

        Verified, it also says (`older_left`, read only, on the NSGs read here, never in the log: a gesture's to say)
        what a release would leave and say — an older name of another NIC of the VM on an NSG that no longer governs
        that NIC (ISO30, R-C06; `mates_left`): never judged, never a reason not to verify.
        """
        if self.dry_run:
            return {"verified": True, "method": "dry_run"}

        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        still: list[str] = []
        unknown: list[str] = []
        untraced: list[str] = []         # bare, held in our quarantine, its original unknown
        targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
        still += [f'{t0["nic_short"]}:{t0["quarantine"]["nsg_name"]} (NSG de quarantaine attaché)'
                  for t0 in targets if t0.get("quarantine")]
        # A NIC taken off our NSG and left with none is not released: its own NSG — in
        # the state, or still in our tag — is not back (seventh review, U2).
        state = _load_isolation_state(resource_id) or {}
        # Its own state unreadable: a quarantine NSG it left rules on, placements — unknown,
        # never verified; `glorfindel release` read "verified" and cleared the file (I3U).
        unknown += self._unread(resource_id, "levée non vérifiée")
        recorded = {(p.get("nic_id") or "").rstrip("/").lower(): p
                    for p in state.get("placements") or []
                    if p.get("kind") == "quarantine"}
        from glorfindel.providers.azure.older_names import mates_left, recorded_names
        from glorfindel.response.state import _load_block_entries
        placed = recorded_names(state, _load_block_entries(resource_id), resource_id)
        for t0 in targets:
            if t0.get("quarantine") or t0.get("own_nsg_id"):
                continue
            p = recorded.get(t0["nic_id"].rstrip("/").lower())
            original = p["original_nsg_id"] if p and "original_nsg_id" in p else _UNKNOWN
            # The state's "none" too: our tag may name the NSG the NIC got since —
            # another host's isolation (I8S).
            if original is _UNKNOWN or original is None:
                try:
                    tagged = self._bare_nic_original(t0, rg, unknown)[0]     # the config unreadable: said (RET1)
                except Exception as exc:
                    unknown.append(f'{t0["nic_short"]} : tag d\'origine illisible ({_first_line(exc)[:_ERR_MAX]})')
                    continue
                if original is _UNKNOWN or tagged is not _UNKNOWN:
                    original = tagged
            try:
                held = original is _UNKNOWN and _held_in_quarantine(t0["nic_id"])
            except StateUnreadable as exc:
                # A state that can't be read may hold it in quarantine: read as bare by
                # design, it said released on an unknown (SEC4b).
                unknown.append(f'{t0["nic_short"]} : sans NSG, {_first_line(exc)[:_ERR_MAX]}')
                continue
            if held:
                # In quarantine for our state, its original unknown there (state and
                # tags lost before a re-isolation, Q7) and no tag: someone left it bare.
                # Bare is not its design for all we know — read as released, an old
                # isolation stayed on its own NSG while this said verified (I3F, #287).
                untraced.append(f'{t0["nic_short"]} : sans NSG, NSG d\'origine inconnu '
                                "(ni l'état local ni le tag ne le disent)")
                continue
            if original and original is not _UNKNOWN:
                still.append(f'{t0["nic_short"]} : sans NSG, '
                             f'{original.rstrip("/").rsplit("/", 1)[-1]} non remis')
        cache: dict = {}
        found: dict = {}
        covered = {m["nic_id"].rstrip("/").lower() for m in targets if not m.get("quarantine") and not m.get("own_nsg_id")}
        unknown += [f'{t0["nic_short"]}:NSG du subnet' for t0 in targets if t0.get("subnet_unreadable")]
        for t0, t in ((t0, v) for t0 in targets for v in self._nic_nsg_views(t0)):
            rules = self._list_rules(cache, t["nsg_rg"], t["nsg_name"])
            if rules is None:
                unknown.append(f'{t["nic_short"]}:{t["nsg_name"]}')
                continue
            unproven: list = []
            still += [f'{t["nic_short"]}:{_rule_name(r)}'
                      for r in self._iso_rules_on(vm_name, t, rules, placed, unproven)]
            # Another NIC's pair of the VM on this NSG, which no longer governs that NIC (INV1): the release
            # takes it off there (_mates_iso_rules) — left by a partial one, it is no release verified.
            still += [f'{m["nic_short"]}:{_rule_name(r)} (on {t["nsg_name"]}, read for {t["nic_short"]})'
                      for r, m in self._mates_iso_rules(vm_name, t, t0, targets, rules)]
            mates_left(self._mates_iso_rules(vm_name, t, t0, targets, rules, covered), t, found)
            # An earlier version's name not proven the NIC's (SEC-H): left by the release, never read gone.
            unknown += [f'{t["nic_short"]}:{_rule_name(r)} (nom d\'une version antérieure, sur {t["nsg_name"]}, '
                        "que rien ne prouve être le sien : à retirer à la main si c'est le cas)" for r in unproven]
            unknown += self._unattributable_fixed(t, rules)
        # Where the release looks besides, that the NICs no longer carry — the quarantine NSG a
        # partial release left (I3R), a placement's NSG: out of the views above — « verified »,
        # and `glorfindel release` cleared the state, the pair left there (I3V, #450).
        away_still, away_unknown = self._out_of_sight_seen(vm_name, targets, state, cache)
        still += away_still
        unknown += away_unknown
        # VRS1 (#2143): without state, our quarantine NSG of each NIC's region, as the release reads it (INV18,
        # QSB1) — `verified`, the state cleared, the release never called, the pair left there. One listing.
        # VRS2 (#2174): with a state that names no quarantine (by rules), the configured group's too, never listed.
        from glorfindel.providers.azure.regional_reads import regional_seen
        guard: dict = {}
        r_still, r_unknown = regional_seen(self, vm_name, targets, state, rg, guard, cache, placed, found)
        still += r_still
        unknown += [u for u in r_unknown if u not in unknown]     # the config unreadable: said once (SUI1)
        # A NIC left bare: its rules on the NSG it carried, looked for as the release does (_away_split,
        # read only — SEC-H): its state lost, the NSG it no longer carries was never read, and an earlier
        # version's pair left there by the release read « verified ».
        said, off = self._away_split(vm_name, targets, guard, [t0["nic_id"] for t0 in targets],
                                     lambda k, name: False, recorded=placed)
        still += [f"{n_rg}/{n_name}/{name} (sur un NSG qu'une carte nue ne porte plus)" for n_rg, n_name, name in off]
        unknown += said
        # An older version's single-NSG record names its rules — its state, or kept by a
        # later isolation (I4E): there, whatever the NSG's sharing now (its fixed names only
        # count on a dedicated NSG) — the release deletes them by that record, the
        # verification must look for them too (A0).
        older = _older_record(state)
        if older and not _is_quarantine_nsg(older["nsg_name"]):
            l_rg, l_name = older["nsg_rg"] or rg, older["nsg_name"]
            rules = self._list_rules(cache, l_rg, l_name)
            names = {n.lower() for n in older["rule_names"]}
            if rules is None:
                unknown.append(f"{l_name} (état ancien)")
            else:
                still += [f"{l_name}:{_rule_name(r)} (état ancien)" for r in rules
                          if _rule_name(r).lower() in names and f"{l_name}:{_rule_name(r)}" not in still]
        if still or unknown or untraced:
            detail = ", ".join(still + untraced + [f"{u} (lecture impossible)" for u in unknown])
            return {"verified": False, "method": "nsg_check",
                    "still_isolated": still, "unreadable": unknown,
                    **({"original_unknown": untraced} if untraced else {}),
                    "error": f"isolation toujours présente : {detail}"}
        return {"verified": True, "method": "nsg_check", **({"older_left": list(found.values())} if found else {})}
