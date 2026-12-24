"""release_isolation: undo every placement, then sweep each NIC for what the state doesn't know (A1)."""
from __future__ import annotations

from glorfindel.providers.azure.away import listed_marks
from glorfindel.providers.azure.gone_left import gone_left
from glorfindel.providers.azure.nsg import _deny_isolates, _ip_scoped, _nic_owns, _rule_name
from glorfindel.providers.azure.older_names import mate_older, mates_said, mates_seen, older_left, older_undo_refusal, recorded_names
from glorfindel.providers.azure.quarantine import OriginalUnknown, _is_quarantine_nsg
from glorfindel.providers.azure.quarantine_origin import Note
from glorfindel.providers.azure.regional_reads import regional_stateless
from glorfindel.providers.azure.turned import _aims_elsewhere, _held_by_turned
from glorfindel.providers.azure.sdk import _is_not_found
from glorfindel.response.ids import _parse_vm_resource_id, _same_id
from glorfindel.response.legacy_state import _older_record
from glorfindel.response.policy import _ERR_MAX, _first_line
from glorfindel.response.state import (
    _clear_isolation_state,
    _held_in_quarantine,
    _isolation_unreadable,
    _load_isolation_state,
    _recorded_original,
    _save_isolation_state,
    _UNKNOWN,
)


class ReleaseMixin:
    """release_isolation and the isolation names it looks for (part of AzureConnector)."""

    def _isolation_pairs(self, vm_name: str, t: dict) -> list[tuple[str, str]]:
        """Every (inbound, outbound) rule-name pair an isolation of this VM can have left
        on this NIC's NSG: the per-NIC names (current, its second — I4B —, then before the NIC hash), the
        legacy VM-suffixed names, and the legacy FIXED names on an NSG that governs this
        VM alone — on a shared NSG they could belong to another VM's isolation. A name
        is never proof on its own: see _isolating_pair / _iso_rules_on."""
        bases = [*self._placement_rule_bases("glorfindel-iso", vm_name, t["nic_short"], t["nic_id"]),
                 *self._older_rule_bases("glorfindel-iso", vm_name, t["nic_short"], t["nic_id"]),
                 self._legacy_rule_base("glorfindel-iso", vm_name, t["nic_short"], t["nic_id"]),
                 f"{self.ISOLATION_RULE_NAME}-{vm_name}"]
        if not _ip_scoped(t):
            bases.append(self.ISOLATION_RULE_NAME)
        return [(b, f"{b}-out") for b in bases]

    def _isolation_names_for_target(self, vm_name: str, t: dict) -> list[str]:
        return [n for pair in self._isolation_pairs(vm_name, t) for n in pair]

    def _isolating_pair(self, vm_name: str, t: dict, rules: list) -> str | None:
        """The inbound rule name of an isolation of this NIC found in `rules` (the NSG's
        listing): both directions present, each a deny that cuts all of the NIC's
        traffic. None if no pair holds."""
        by_name = {_rule_name(r).lower(): r for r in rules}
        ips = t.get("private_ips") or []
        for in_name, out_name in self._isolation_pairs(vm_name, t):
            r_in, r_out = by_name.get(in_name.lower()), by_name.get(out_name.lower())
            if (r_in is not None and r_out is not None
                    and _deny_isolates(r_in, "inbound", ips) and _deny_isolates(r_out, "outbound", ips)):
                return _rule_name(r_in)
        return None

    def _iso_rules_on(self, vm_name: str, t: dict, rules: list, recorded: dict | None = None,
                      left: list | None = None) -> list:
        """The isolation rules of THIS NIC in `rules` (the NSG's listing): see _nic_owns.
        Names compare without case — Azure's do. An earlier version's names: taken only when
        proven (older_names.older_taken, `recorded`: the VM's state); the others go to `left`."""
        from glorfindel.providers.azure.older_names import older_judge
        names = {n.lower() for n in self._isolation_names_for_target(vm_name, t)}
        hashed = {n for b in self._placement_rule_bases("glorfindel-iso", vm_name, t["nic_short"], t["nic_id"])
                  for n in (b, f"{b}-out")}
        older = {n.lower() for b in self._older_rule_bases("glorfindel-iso", vm_name, t["nic_short"], t["nic_id"])
                 for n in (b, f"{b}-out")} - hashed
        judge = older_judge(t["nsg_rg"], t["nsg_name"], t["nic_id"], t.get("private_ips"), recorded or {})
        ips = t.get("private_ips") or None
        own = [r for r in rules if _nic_owns(r, hashed, names, ips, older, judge)]
        if left is not None:
            left += [r for r in rules if _rule_name(r).lower() in older and r not in own]
        return own

    def _mates_iso_rules(self, vm_name: str, t: dict, t0: dict, targets: list[dict], rules: list,
                         older_covered: set | None = None) -> list[tuple]:
        """INV1 (#1459): on an NSG the sweep lists for one NIC (`t0`, seen from `t`), the isolation rules
        of the VM's OTHER NICs, by their hash — no other NIC's name, whatever addresses it covers (_nic_owns)
        —, when that NSG no longer governs them. The customer took the subnet's NSG off one NIC's subnet,
        it still governs another NIC of the VM (a second subnet sharing it), the state lost: each NIC's
        pass looked only at its own views, the first NIC's pair stayed on an NSG the release had just
        read, and `released` was said (the CI of #1455, 01/12). An NSG that governs the other NIC
        is left to that NIC's own pass — our quarantine it is in too: its rules there may be all that cuts
        it off (ISO24, #392). (rule, the NIC it is named for). With `older_covered` (ISO30, R-C06): their OLDER
        names there instead, never taken, to be said (older_names.mate_older)."""
        here = (t["nsg_rg"].lower(), t["nsg_name"].lower())
        out: list[tuple] = []
        for m in targets:
            if m["nic_id"].rstrip("/").lower() == t0["nic_id"].rstrip("/").lower():
                continue
            if here in {(v["nsg_rg"].lower(), v["nsg_name"].lower()) for v in self._nic_nsg_views(m)}:
                continue
            if (q := m.get("quarantine")) and here == (q["nsg_rg"].lower(), q["nsg_name"].lower()):
                continue
            hashed = {n.lower() for b in self._placement_rule_bases("glorfindel-iso", vm_name, m["nic_short"],
                                                                    m["nic_id"]) for n in (b, f"{b}-out")}
            if older_covered is not None:
                older = mate_older(self, vm_name, t, m, hashed, older_covered)
                out += [(r, m) for r in rules if _rule_name(r).lower() in older]
                continue
            out += [(r, m) for r in rules if _rule_name(r).lower() in hashed]
        return out

    def _mates_swept(self, vm_name: str, t: dict, targets: list[dict], rules: list, seen: set, guard: dict,
                     own_ips: list, mates: list) -> tuple[list[tuple], list[str]]:
        """INV2 (#1466): `reset --from-azure`'s share of _mates_iso_rules on the NSG it reads for `t`'s NIC — the
        pairs of the VM's other NICs that this NSG no longer governs, taken off as the release takes them; the guard
        of turned rules asked of one aimed elsewhere than the VM's addresses (I4B). Each rule judged once (`seen`,
        updated). (to delete: (NSG rg, NSG name, rule), held: why each one stays — said)."""
        here = (t["nsg_rg"].lower(), t["nsg_name"].lower())
        take: list[tuple] = []
        held: list[str] = []
        for r, mate in self._mates_iso_rules(vm_name, t, t, targets, rules):
            name = _rule_name(r)
            if (here, name.lower()) in seen:
                continue
            seen.add((here, name.lower()))
            if _aims_elsewhere(r, own_ips) and (why := _held_by_turned(
                    self._network, guard, t["nsg_rg"], t["nsg_name"], name, mate["nic_id"], mates)):
                held.append(why)
            else:
                take.append((t["nsg_rg"], t["nsg_name"], name))
        return take, held

    def release_isolation(self, resource_id: str) -> dict:
        """Remove every isolation rule of the VM and restore bumped customer rules.

        Failures are no longer swallowed: a rule that could not be deleted keeps the VM cut off, so the
        state is kept for those placements, and the status says `release_partial` with the failing rules.
        `released` means every delete succeeded (or the rule was already gone). A forensic source withheld
        from this isolation is given back last, once the rest is released (ISO10b).

        The recorded placements are undone first, then every current NIC is swept for
        what the state doesn't know (_sweep_isolation) — with no state at all (lost,
        corrupt, never written) that sweep is the whole release.
        """
        if self.dry_run:
            return {"status": "dry_run", "action": "release_isolation", "resource_id": resource_id}

        self._guard_write("release_isolation")
        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        state = _load_isolation_state(resource_id) or {}
        if state:
            # The intent is recorded before Azure is touched: a release cut off midway
            # (War Room timeout, crash) leaves NICs half released — the reassertion
            # must not read that as "removed outside Glorfindel" and isolate again.
            from datetime import datetime, timezone
            _save_isolation_state(resource_id, {**state, "releasing_at": datetime.now(timezone.utc).isoformat()})

        failed: list[str] = []
        older_failed: list[str] = []         # the older version's record's (I4E)
        remaining: list[dict] = []
        turned: dict = {}                    # the I5Q guard, the NSGs listed once if a rule is to go
        if state.get("placements"):
            from glorfindel.response.state import _load_block_entries
            placed = recorded_names(state, _load_block_entries(resource_id), resource_id)   # SEC-H
            # Its other NICs are no other VM (I4D's review, seed 9001): the live ones, not the placements'
            mates = self._own_nics(rg, vm_name)
            # Multi-NIC: undo each placement on its own NSG. Delete our denies first —
            # a customer rule can only go back to priority 100 once ours is gone.
            for p in state["placements"]:
                if p.get("kind") == "quarantine":
                    # Put the NIC's own NSG back (or none) — only if it still carries
                    # OURS; our NSG keeps its deny rules for the next VM.
                    # The state's original wins (None = the NIC had no NSG); the tag
                    # is read only when the state doesn't say. Unknown original, or
                    # an original that didn't come back → the NIC stays in quarantine.
                    bare = False
                    try:
                        now = self._nic_nsg_id(p["nic_id"])
                        if now and not _same_id(now, p["nsg_id"]):
                            # Another NSG is on the NIC (a redeploy put the customer's
                            # back): nothing to restore, the original is not needed.
                            # Asked first, an unknown original failed this release
                            # forever (L26).
                            self._forget_original(p, p["nic_id"])
                            continue
                        bare = now is None
                        try:
                            original = self._planned_origin(p)       # the plan the door reads too (LEV3)
                        except OriginalUnknown as exc:
                            if p.get("original_conflict"):
                                # Why it is unknown, as the isolation met it (SEC-H): another group's
                                # quarantine NSG names an original, never followed.
                                raise RuntimeError(f"{p['original_conflict']} ({_first_line(exc)})")
                            if not bare:
                                raise
                            # Left bare by someone, its original unknown: it is not "in
                            # quarantine", as the error said — the operator has to know
                            # it carries no NSG at all (I3F, #287).
                            tag = self._orig_tag(p["nic_id"])
                            raise RuntimeError(
                                f"NSG d'origine inconnu : ni l'état local ni le tag {tag} de "
                                f"{p['nsg_name']} ne le disent. Poser sur la carte le NSG qu'elle "
                                f"doit porter, ou le tag ({tag}=<id du NSG> ou "
                                f"{tag}={self._NO_ORIGINAL}), puis relancer la levée")
                        if now is None:
                            # Detached from our NSG and left with none: the release
                            # moved on, deleted the tag, and the NIC kept no NSG while
                            # verify_release agreed (seventh review, U2). Put the
                            # original back; the tag goes only once it is on. Only while it
                            # is still bare (R-C16): an NSG not ours put on it since is kept,
                            # as at the branch above; ours back is said (_put_back_bare).
                            if original:
                                try:
                                    put = self._put_back_bare(p["nic_id"], original)
                                except Exception as exc:
                                    raise self._original_gone(p, p["nic_id"], original, exc)
                                back = self._nic_nsg_id(p["nic_id"]) if put else original
                                if not _same_id(back or "", original):
                                    raise RuntimeError(
                                        f"NSG d'origine non remis sur {p['nic_id'].rsplit('/', 1)[-1]} "
                                        f"(carte sans NSG, détachée de la quarantaine hors de Glorfindel)")
                            self._forget_original(p, p["nic_id"])
                            continue
                        self._unquarantine(p["nic_id"], p, original)
                    except Exception as exc:
                        if not self._nic_gone(p["nic_id"]):
                            what = ("carte sans NSG, NSG d'origine non remis" if bare
                                    else "NSG de quarantaine non détaché")
                            failed.append(f'{p["nic_id"].split("/")[-1]}: {what} : '
                                          f"{_first_line(exc)[:_ERR_MAX]}")
                            remaining.append(p)
                    continue
                p_rg, p_name = p["nsg_rg"], p["nsg_name"]
                short = (p.get("nic_id") or "").rstrip("/").rsplit("/", 1)[-1]
                # An older name (SEC-H): undone by its name only when the rule under it is still the
                # placement's (older_names.older_undo_refusal) — else left, said.
                said = {name: why for name in (p.get("rule_in"), p.get("rule_out")) if name
                        and (why := older_undo_refusal(self._network, p_rg, p_name, name, p.get("nic_id", ""),
                                                       short, placed, "levée non vérifiée"))}
                p_failed = list(said.values()) + [
                    err for err in (
                        _held_by_turned(self._network, turned, p_rg, p_name, name, p.get("nic_id", ""), mates)
                        or self._delete_rule(p_rg, p_name, name)
                        for name in (p.get("rule_in"), p.get("rule_out")) if name and name not in said
                    ) if err
                ]
                left = self._restore_bumped(p_rg, p_name, p.get("bumped", []))
                p_failed += [f"{p_rg}/{p_name}/{b['name']} (priorité non restaurée) : {b['error']}"
                             for b in left]
                if p_failed:
                    failed += p_failed
                    # Keep the placement for a retry: its rule names (deleting an absent
                    # rule is a no-op) and only the bumps still to put back.
                    remaining.append({**p, "bumped": left})
        # An older version's record: its state (written before placements existed), or kept
        # by a later isolation beside its placements (`legacy`, I4E) — both undone. Never the
        # flat fields of a partial release (`placements: []`), which name the FIRST
        # placement: read as an older state, the shared quarantine NSG lost its deny rules,
        # every VM in quarantine in the region open again (L26, invariant machine).
        older = _older_record(state)
        if older and not _is_quarantine_nsg(older["nsg_name"]):
            older_failed = self._undo_older(older, rg, vm_name, turned)
            failed += older_failed

        # Then what the state doesn't know, state or not: a crash between Azure and the
        # state file, an answer lost after Azure applied a write, a placement replaced
        # by a re-isolation. `released` used to mean "what the state listed is undone"
        # while a NIC stayed cut off (L24).
        known = self._known_nics(resource_id, state)
        keep: dict = {}                      # the quarantine NSGs left unswept, for the retry (I3R)
        keep_away: dict = {}                 # and the others the NICs left (ISO16)
        found: dict = {}                     # another NIC's older names, on an NSG that no longer governs it (ISO30)
        told: dict = {}                      # a deleted VM's rules no record names: taken off, or said (ISO22b)
        stateless = regional_stateless(state)      # it alone lists the subscription (QSB1), as VRS1 reads it (SUI4)
        failed += self._sweep_isolation(rg, vm_name, remaining, known, resource_id, found=found, told=told,
                                        left=self._quarantines_left(state), listing=stateless,
                                        keep=keep, away=self._nsgs_left(state), keep_away=keep_away)
        said = {**told,                                                              # said, the verdict unchanged
                **({"older_left": s} if (s := mates_said(found, gesture=True)) else {})}

        failed += [] if failed else self.put_back_withheld(state)      # ISO10b: its denies, kept for a retry
        if _isolation_unreadable(resource_id):
            # Its state kept as it is, never `released` (I3U, #440): cleared, the quarantine NSG
            # a partial release left rules on (I3R) was known from nowhere; written over, the
            # next release read our tag in its place (SEC4b).
            return {"status": "release_partial", "resource_id": resource_id, **said,
                    "failed": failed + self._unread(resource_id, "levée non vérifiée", failed)}
        if failed:
            from datetime import datetime, timezone
            _save_isolation_state(resource_id, {
                # The older version's record kept by a later isolation goes with its rules (I4E).
                **{k: v for k, v in state.items() if k != "legacy" or older_failed},
                "resource_id": state.get("resource_id") or resource_id,
                "isolated_at": state.get("isolated_at") or datetime.now(timezone.utc).isoformat(),
                # An older version's state stays one (I4C, review): `placements: []` made the
                # next release skip its path, and its deny-all read « VM inconnue » for ever.
                **({"placements": remaining if state.get("placements") else state["placements"]}
                   if "placements" in state else {}),
                "release_failed": failed,
                # The NICs it named, kept for the retry: a deleted VM's are known from
                # nowhere else once its placements are undone (I7S).
                **({"known_nics": known} if known else {}),
                **({"quarantines_left": keep} if keep else {}),
                **({"nsgs_left": keep_away} if keep_away else {}),
                **listed_marks(keep_away),          # those the listing found, marked: their hash alone (QSB1)
            })
            return {"status": "release_partial", "resource_id": resource_id, "failed": failed, **said}

        _clear_isolation_state(resource_id)
        return {"status": "released", "resource_id": resource_id, **said}

    def _sweep_isolation(self, rg: str, vm_name: str, remaining: list[dict],
                         known_nics: list[str] = (), resource_id: str = "", guard: dict | None = None,
                         left: dict | None = None, keep: dict | None = None, away: dict | None = None,
                         keep_away: dict | None = None, found: dict | None = None,
                         told: dict | None = None, listing: bool = False) -> list[str]:
        """Remove every isolation of this VM still on Azure: our quarantine NSG on its
        NICs (original from the state, else from our tag), and on each NSG that governs
        a NIC, the rules of THAT NIC — named for it and applying to its addresses, so a
        homonym's rules on the same NSG stay. `remaining`: placements whose undo just
        failed (not tried twice). `known_nics`: the NICs the local records name, looked
        for everywhere once the VM is gone. Returns the failures; an unreadable NIC or
        rule list is one — nothing found is not nothing there. A rule aimed elsewhere than
        the VM's addresses asks the guard first (I4B, `guard`: its cache). `found`: another NIC's older names on an
        NSG read that no longer governs it, never taken, the rules a view judges None there (ISO30, mates_seen).
        `told`: the VM gone, the rules its mark proves for NICs no record names — `taken_off`, or `left` (ISO22b).
        `listing`: a release without state (no placement, no older version's record) — it alone lists the
        subscription's NSGs for our quarantines of a NIC's region in other groups (QSB1)."""
        found = {} if found is None else found
        stuck = {(p["nsg_rg"].lower(), p["nsg_name"].lower(), n.lower())
                 for p in remaining if p.get("kind") != "quarantine"
                 for n in (p.get("rule_in"), p.get("rule_out")) if n}
        try:
            targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
        except Exception as exc:
            if _is_not_found(exc):
                # The VM is gone, and its NICs with it: their NSGs can't be asked for.
                if told is not None:         # ISO22 (R-C07), ISO22b: the rules of NICs no record names, taken off —
                    told.update(gone_left(self, resource_id, vm_name, list(known_nics),    # or said, a state unread
                                          take=not self._gone_vm_unknown(resource_id or vm_name, vm_name)))
                return (self._gone_vm_unknown(resource_id or vm_name, vm_name)
                        + self._gone_vm_rules(resource_id, vm_name, list(known_nics), stuck))
            return [f"cartes de {vm_name} illisibles, levée non vérifiée : {_first_line(exc)[:_ERR_MAX]}"]
        held = {p["nic_id"].rstrip("/").lower() for p in remaining if p.get("kind") == "quarantine"}
        left = dict(left or {})      # the quarantine NSGs the NICs leave (I3R)
        failed: list[str] = []
        cache: dict = {}
        restored = False
        for t0 in targets:
            q = t0.get("quarantine")
            if q and t0["nic_id"].rstrip("/").lower() not in held:
                try:
                    original = _recorded_original(t0["nic_id"])
                    if original is _UNKNOWN:
                        original = self._original_from_tags(q, t0["nic_id"])
                    elif original is None:
                        original = self._tag_over_none(q, t0["nic_id"])
                    else:
                        original = self._never_a_quarantine(original, q, t0["nic_id"])     # N1224a
                    self._unquarantine(t0["nic_id"], q, original)
                    left[t0["nic_id"].rstrip("/").lower()] = (q["nsg_rg"], q["nsg_name"])
                    restored = True
                except Exception as exc:
                    failed.append(f'{t0["nic_short"]}: NSG de quarantaine non retiré : '
                                  f"{_first_line(exc)[:_ERR_MAX]}")
            elif not q and not t0.get("own_nsg_id") and t0["nic_id"].rstrip("/").lower() not in held:
                # Bare: off our NSG, left with none, the state lost; our tag says what it carried (U2).
                q_bare = None
                try:
                    original, q_bare = self._bare_nic_original(t0, rg, failed)   # the config unreadable: said (SUI1)
                    if q_bare is None:
                        # Bare by design, or in our quarantine for a state that can't be
                        # read: unknown, never released on a guess (SEC4b).
                        _held_in_quarantine(t0["nic_id"])
                    if q_bare is not None:
                        if original:
                            # Only while still bare (R-C16); an NSG not ours put on it since is kept.
                            try:
                                put = self._put_back_bare(t0["nic_id"], original)
                            except Exception as exc:
                                raise self._original_gone(q_bare, t0["nic_id"], original, exc)
                            if put and not _same_id(self._nic_nsg_id(t0["nic_id"]) or "", original):
                                raise RuntimeError("NSG d'origine non remis (carte sans NSG)")
                            restored = True            # either NSG is now in sight: read again
                        self._forget_original(q_bare, t0["nic_id"])
                        # The quarantine it left (I3R): its pair written there, once no longer bare (N1220b)
                        left[t0["nic_id"].rstrip("/").lower()] = (q_bare["nsg_rg"], q_bare["nsg_name"])
                except Exception as exc:
                    failed.append(f'{t0["nic_short"]}: carte sans NSG, NSG d\'origine non remis : '
                                  f"{_first_line(exc)[:_ERR_MAX]}")
                    if q_bare is not None and keep is not None:    # its pair there: the retry looks (N1220b)
                        keep[t0["nic_id"].rstrip("/")] = [q_bare["nsg_rg"], q_bare["nsg_name"]]
        if restored:
            # A NIC in quarantine doesn't show its own NSG: the rules an earlier fallback
            # left there were out of sight until it came back (L24).
            try:
                targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
            except Exception as exc:
                return failed + [f"cartes de {vm_name} illisibles, levée non vérifiée : "
                                 f"{_first_line(exc)[:_ERR_MAX]}"]
        guard = {} if guard is None else guard
        own_ips = [a for t0 in targets for a in t0.get("private_ips") or []]
        mates = [t0["nic_id"] for t0 in targets]
        covered = {m["nic_id"].rstrip("/").lower() for m in targets if not m.get("quarantine") and not m.get("own_nsg_id")}
        from glorfindel.response.state import _load_block_entries
        recorded = recorded_names(_load_isolation_state(resource_id) or {}, _load_block_entries(resource_id),
                                  resource_id) if resource_id else {}
        for t0 in targets:
            if t0.get("subnet_unreadable"):
                failed.append(f'{t0["nic_short"]} : NSG du subnet illisible, levée non vérifiée')
            for t in self._nic_nsg_views(t0):
                rules = self._list_rules(cache, t["nsg_rg"], t["nsg_name"])
                if rules is None:
                    failed.append(f'{t["nsg_rg"]}/{t["nsg_name"]} : règles illisibles, levée non vérifiée')
                    continue
                unproven: list = []
                own = [(r, t0) for r in self._iso_rules_on(vm_name, t, rules, recorded, unproven)]
                failed += [older_left(t["nsg_rg"], t["nsg_name"], r, t["nic_short"], "levée non vérifiée", recorded)
                           for r in unproven]
                own += self._mates_iso_rules(vm_name, t, t0, targets, rules)
                mates_seen(self._mates_iso_rules(vm_name, t, t0, targets, rules, covered), t, found, stuck,
                           [r for r, _ in own] + unproven)
                for r, owner in own:
                    if (t["nsg_rg"].lower(), t["nsg_name"].lower(), _rule_name(r).lower()) in stuck:
                        continue
                    err = (_aims_elsewhere(r, own_ips) and _held_by_turned(
                        self._network, guard, t["nsg_rg"], t["nsg_name"], _rule_name(r), owner["nic_id"], mates)
                           or self._delete_rule(t["nsg_rg"], t["nsg_name"], _rule_name(r)))
                    if err:
                        failed.append(err)
                failed += [f"{u} : laissée" for u in self._unattributable_fixed(t, rules)]
        # Our quarantine of each NIC's region, where no state names its quarantine: a pair left there (INV18)
        regional, r_failed = self._regional_quarantines(targets, rg, left, cache, guard, listing)   # QSB1
        found.update({("q6", str(s)): str(s) for s in r_failed if isinstance(s, Note)})   # RET1: said, never failed
        r_failed = [s for s in r_failed if not isinstance(s, Note)]
        # Each line of the search by region once, whatever it says: one the sweep said already is not said again
        # (SUI1). The search's own lines — the config unreadable, the configured group's read of each region, the
        # subscription's listing of QSB1, once per region — are each said once within it already
        # (`_regional_quarantines`, `_subscription_quarantines`); what this joins against is the sweep's: today the
        # config unreadable alone, which a bare NIC's read says too (SUI3).
        failed += [s for s in r_failed if s not in failed]
        failed += self._left_quarantine_rules(vm_name, targets, left, guard, mates, own_ips, cache, stuck,
                                              {} if keep is None else keep, recorded, away, keep_away, found,
                                              regional, listing)
        return failed + self._away_rules(vm_name, targets, stuck, guard, mates, recorded)   # a bare NIC's (D80)
