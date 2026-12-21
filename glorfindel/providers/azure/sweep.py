"""`glorfindel reset`'s sweep of a VM's rules, and the orphan rules no NIC owns any
more (moved from actions.py, A1) — found, and taken off when they cut a live VM (A3).
The NSG listing the watch's pass shares, and one quarantine NSG read by its id (I1S).
"""
from __future__ import annotations

from glorfindel.providers.azure.away import entry_placements
from glorfindel.providers.azure.block_names import vm_block_prefix
from glorfindel.providers.azure.grouped_names import is_grouped_name
from glorfindel.providers.azure.fallback_reach import unlisted_behind
from glorfindel.providers.azure.narrow import _freed, _narrow_rule, _narrowed
from glorfindel.providers.azure import own_removal
from glorfindel.providers.azure.older_names import (
    mates_left, mates_said, older_judge, older_left, recorded_names as _recorded_names,
)
from glorfindel.providers.azure.nsg import _is_mark, _nic_hash, _nic_mark, _nic_owns, _rule_name
from glorfindel.providers.azure.regional_reads import looked_at, regional_views
from glorfindel.providers.azure.probation_rule import OURS_PREFIXES, PROBATION_PREFIX, probation_entries
from glorfindel.providers.azure.turned import (
    _aims_elsewhere, _chain, _governed_by, _held_by_turned, _turned_allows, _turned_behind, _turned_still,
    _turned_text,
)
from glorfindel.providers.azure.sdk import _enum_text, _is_not_found
from glorfindel.response.ids import _parse_nsg_resource_id, _parse_vm_resource_id, _same_id, _subscription_of
from glorfindel.response.legacy_state import _older_record
from glorfindel.response.policy import _ERR_MAX, WrongSubscriptionError, _first_line
from glorfindel.response.state import (
    _clear_block_state, _clear_isolation_state, _load_block_entries, _load_isolation_state, _save_isolation_state,
    _update_block_entry, unreadable_states,
)


class SweepMixin:
    """Reset and orphan rules (part of AzureConnector)."""

    def sweep_vm_rules(self, resource_id: str, dry_run: bool = False) -> dict:
        """Azure as the source of truth: remove every glorfindel-* rule that belongs to
        THIS VM on the NSGs of its NICs, with or without local state.

        Ownership comes from the deterministic rule names: the per-(VM, NIC) isolation
        and block names (readable or hashed form) and the legacy VM-suffixed ones; the
        legacy fixed isolation names only on an NSG governing this VM alone. The IP
        segment of a block name anchors the match, so `web` never matches `app-web`.
        Kept: perimeter (subnet-wide) blocks — an operator decision covering every VM —
        and every non-glorfindel rule. Customer rules bumped by an isolation can't be
        put back without state: reported, not guessed.
        """
        if not dry_run:
            self._guard_write("reset")
            # Intent first, as release_isolation and unblock_ip do: a reset cut off midway
            # (a crash, a timeout) is a release under way, not an isolation "removed
            # outside Glorfindel" for the reassertion to put back (A0, I9).
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc).isoformat()
            state = _load_isolation_state(resource_id)
            if state:
                _save_isolation_state(resource_id, {**state, "releasing_at": now})
            for e in _load_block_entries(resource_id):
                if e.get("ip"):
                    _update_block_entry(resource_id, e["ip"], unblocking_at=now)
        self._ensure_clients()
        import hashlib
        rg, vm_name = _parse_vm_resource_id(resource_id)
        to_delete: list[tuple[str, str, str]] = []
        kept: list[str] = []
        unreadable: list[str] = []
        seen: set = set()
        targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
        own_state = _load_isolation_state(resource_id) or {}
        legacy_named: dict[tuple, set] = {}
        if older := _older_record(own_state):              # its state, or kept by a later isolation (I4E)
            legacy_named[((older["nsg_rg"] or rg).lower(), older["nsg_name"].lower())] = {
                n.lower() for n in older["rule_names"]}
        quarantined = [t0 for t0 in targets if t0.get("quarantine")]
        unreadable += [f'{t0["nic_short"]}: NSG du subnet illisible' for t0 in targets if t0.get("subnet_unreadable")]
        originals: dict[str, str | None] = {}
        views = [v for t0 in targets for v in self._nic_nsg_views(t0)]
        # Where the release looks that a NIC no longer carries — the quarantine NSG a partial release
        # left (I3R), a placement's NSG: `swept`, the pair left there, the state that named it cleared (I3V).
        views += self._out_of_sight_views(targets, own_state)
        # And the NSG a block entry's placement names that the NIC no longer carries — the customer took it
        # off the subnet, or put another in its place (REL068): the unblock goes there (its placements first),
        # and the reset clears that entry once done. Without this view, `swept` with nothing taken off, the
        # entry cleared, the pair left on that NSG with nothing to trace it any more.
        placed = entry_placements(_load_block_entries(resource_id), targets)     # a perimeter's NSG too (N1219a)
        if placed:
            looked = {(v["nsg_rg"].lower(), v["nsg_name"].lower(), v["nic_id"].rstrip("/").lower()) for v in views}
            views += [v for v in self._out_of_sight_views(targets, {"placements": placed})
                      if (v["nsg_rg"].lower(), v["nsg_name"].lower(), v["nic_id"].rstrip("/").lower()) not in looked]
        failed_early: list[str] = []
        # Each quarantined NIC's original (state, then our tag), its NSG's view, and our quarantine NSG it
        # leaves — its rules there taken off once it is out of it (ISO24, #392, away.py).
        originals = self._reset_originals(quarantined, views, unreadable)
        bare = self._reset_bare_nics(targets, rg, views, failed_early)
        # I4B: a rule of ours aimed elsewhere than the VM's addresses asks the guard before it
        # goes (_held_by_turned): one turned into an allow that opens the VM given an old
        # address, or a deny that holds back such a rule, stays — said, `swept_partial`.
        guard: dict = {}
        own_ips = [a for t0 in targets for a in t0.get("private_ips") or []]
        mates = [t0["nic_id"] for t0 in targets]
        recorded = _recorded_names(own_state, _load_block_entries(resource_id), resource_id)
        live_probation = self._probation_kept(resource_id)       # LEV4: a live probation's rule stays
        leaving: dict[str, list] = {}
        found: dict = {}          # ISO30: another NIC's older names, never taken; a bare NIC's (or lifted to none) judged away
        covered = {t0["nic_id"].rstrip("/").lower() for t0 in targets if (originals.get(t0["nic_id"], "") is None
                   if t0.get("quarantine") else not t0.get("own_nsg_id"))}
        views += regional_views(self, targets, own_state, rg, guard, failed_early, found, looked_at(views))  # VRS1
        for t in views:
            nsg_key, start = (t["nsg_rg"].lower(), t["nsg_name"].lower()), len(to_delete)
            h = hashlib.sha1(t["nic_id"].encode()).hexdigest()[:8]
            iso_names = {n.lower() for n in self._isolation_names_for_target(vm_name, t)}
            iso_bases = self._placement_rule_bases("glorfindel-iso", vm_name, t["nic_short"], t["nic_id"])
            rules = self._list_rules({}, t["nsg_rg"], t["nsg_name"])
            if rules is None:
                # Unreadable: nothing found is not nothing there — keep the local state.
                unreadable.append(f'{t["nsg_rg"]}/{t["nsg_name"]}: règles illisibles')
                continue
            # An older version's state names its rules (as the release reads them); an
            # unowned one of its fixed names can't be attributed — not "swept" (A0).
            unreadable += [u for u in self._unattributable_fixed(t, rules) if u not in unreadable]
            for r in rules:
                name = _rule_name(r)
                if not name.startswith("glorfindel-") or (nsg_key, name.lower()) in seen:
                    continue
                if name.lower().startswith(PROBATION_PREFIX):     # LEV4 (§7.3): by its name, this NIC's
                    if live_probation is not None and name.lower() not in live_probation and name.lower() == \
                            self._placement_rule_base("glorfindel-probation", vm_name, t["nic_short"], t["nic_id"]).lower():
                        seen.add((nsg_key, name.lower()))
                        to_delete.append((t["nsg_rg"], t["nsg_name"], name))
                    continue
                if name.lower() in legacy_named.get(nsg_key, set()):
                    seen.add((nsg_key, name.lower()))
                    if why := _held_by_turned(self._network, guard, t["nsg_rg"], t["nsg_name"], name, "", mates):
                        unreadable.append(why)       # its deny-all holds back a turned rule (I4C)
                    else:
                        to_delete.append((t["nsg_rg"], t["nsg_name"], name))
                    continue
                prefix = vm_block_prefix(name)          # a block's on a NIC: its address's part (block_names.py)
                if prefix:
                    hashed = {n for b in self._placement_rule_bases(prefix, vm_name, t["nic_short"], t["nic_id"])
                              for n in (b, f"{b}-out")}
                    owned = {f"{prefix}-{x}".lower() for x in (
                        vm_name, f"{vm_name}-{t['nic_short']}", f"{vm_name[:40]}-{h}")}
                    owned |= set(self._older_rule_bases(prefix, vm_name, t["nic_short"], t["nic_id"]))
                    owned = {n for b in owned for n in (b, f"{b}-out")}
                else:
                    hashed, owned = {n for b in iso_bases for n in (b, f"{b}-out")}, iso_names
                # Named for this VM is not enough: a homonym behind the same NSG has the
                # same legacy names — only a rule that applies to THIS NIC goes (L24),
                # unless its name carries this NIC's hash (_nic_owns). A rule of the VM's
                # other NIC waits for that NIC's pass (it used to be marked seen here,
                # and skipped there).
                older = {n.lower() for b in self._older_rule_bases(
                    prefix or "glorfindel-iso", vm_name, t["nic_short"], t["nic_id"])
                    for n in (b, f"{b}-out")} - hashed
                # An earlier version's names (SEC-H): taken only when proven — its state records it
                # there, at addresses it recorded or the NIC holds now (L26); else left, said.
                judge = older_judge(t["nsg_rg"], t["nsg_name"], t["nic_id"], t.get("private_ips"), recorded)
                mine = _nic_owns(r, hashed, owned, t.get("private_ips") or None, older, judge) or \
                    self._grouped_of(t, name)            # BLK2b1: a grouped pair, the NIC's by its mark
                if not mine and name.lower() in older:
                    seen.add((nsg_key, name.lower()))
                    unreadable.append(older_left(t["nsg_rg"], t["nsg_name"], r, t["nic_short"], "reset non vérifié",
                                                  recorded))
                    continue
                if mine and self._listed_unproven(t, r, hashed, seen, unreadable):
                    continue                             # QSB1: our quarantine the listing found, its hash alone
                if mine:
                    seen.add((nsg_key, name.lower()))
                    why = self._grouped_of(t, name) and self._grouped_reset_hold(t, rules, name, own_ips, resource_id)
                    if why:                              # BLK2b1: its mark alone is no proof (Codex, X4)
                        unreadable += [why]
                        continue
                    if _aims_elsewhere(r, own_ips) and (why := _held_by_turned(
                            self._network, guard, t["nsg_rg"], t["nsg_name"], name, t["nic_id"], mates)):
                        unreadable.append(why)
                        continue
                    to_delete.append((t["nsg_rg"], t["nsg_name"], name))
                elif prefix is None and name.startswith("glorfindel-block-") and not is_grouped_name(name):
                    # A grouped pair of another NIC is no perimeter block: left unseen for its NIC's pass (BLK2b2)
                    seen.add((nsg_key, name.lower()))
                    kept.append(f'{t["nsg_rg"]}/{t["nsg_name"]}/{name}')   # perimeter block
            if t.get("leaving"):   # ISO24: its NIC's own, only once it is out of it
                leaving[t["nic_id"]] = to_delete[start:]
                del to_delete[start:]
            # INV2 (#1466): the pairs of the VM's other NICs on this NSG, which no longer governs them, as the release —
            # never one's still in it, our quarantine included (_mates_iso_rules, ISO24).
            take, held_mates = self._mates_swept(vm_name, t, targets, rules, seen, guard, own_ips, mates)
            to_delete += take
            unreadable += held_mates
            mates_left(self._mates_iso_rules(vm_name, t, t, targets, rules, covered), t, found)
        deleted, failed = [], unreadable + self._unread(resource_id, "reset non vérifié", unreadable + failed_early)
        lifted: list[dict] = []
        for t0 in quarantined:
            q = t0["quarantine"]
            if t0["nic_id"] not in originals:
                continue                       # original unreadable: the NIC stays in quarantine
            original = originals[t0["nic_id"]]
            label = (f'{t0["nic_short"]}: retirer {q["nsg_name"]}'
                     + (f' (remettre {original.rstrip("/").split("/")[-1]})' if original else ""))
            try:
                if not dry_run:
                    self._unquarantine(t0["nic_id"], q, original)
                deleted.append(label)
                lifted.append(t0)
            except Exception as exc:
                failed.append(f"{label} : {_first_line(exc)[:_ERR_MAX]}")
        to_delete += [x for t0 in lifted for x in leaving.get(t0["nic_id"], ())]
        # A bare NIC's rules looked for away from it (D80) — one the reset itself lifts to « none » too (ISO24, #392).
        held, gone = self._away_split(vm_name, targets, guard, mates, lambda k, n: (k, n.lower()) in seen,
                                      recorded=recorded, originals=originals,   # INV14: one left unknown
                                      lifted=[t0 for t0 in lifted if originals[t0["nic_id"]] is None],
                                      blocks=True, unverified="reset non vérifié")   # a bare NIC's (D80)
        failed += held + failed_early
        to_delete += gone
        self._reset_put_back_bare(targets, bare, dry_run, deleted, failed)
        for nsg_rg, nsg_name, name in to_delete:
            if dry_run:
                deleted.append(f"{nsg_rg}/{nsg_name}/{name}")
                continue
            err = self._delete_rule(nsg_rg, nsg_name, name)
            (failed if err else deleted).append(err or f"{nsg_rg}/{nsg_name}/{name}")
        if not dry_run and not failed:
            _clear_isolation_state(resource_id)
            for entry in _load_block_entries(resource_id):
                _clear_block_state(resource_id, entry.get("ip", ""))
        elif not dry_run:
            # Part of it is gone from Azure, part is unknown: the state is kept, marked as
            # a failed release / unblock — the reassertion leaves that to the operator. Left
            # unmarked, it read "removed outside Glorfindel" and put back what the operator
            # had just asked to remove (L27).
            state = _load_isolation_state(resource_id)
            if state:
                _save_isolation_state(resource_id, {**state, "release_failed": failed})
            for entry in _load_block_entries(resource_id):
                _update_block_entry(resource_id, entry.get("ip", ""), unblock_failed=failed)
        said = mates_said(found, not dry_run, {(*k, n) for k, n in seen})        # once, the verdict unchanged
        return {
            "status": "dry_run" if dry_run else ("swept_partial" if failed else "swept"),
            "deleted": deleted, "failed": failed, "kept_perimeter": kept,
            # LEV3 (tour 3, Codex B4): what lifts a quarantine, typed by where it comes from — a block's rule
            # by its name's form; every other rule, a quarantine taken off, a NIC put back: a lift.
            "lifts": [d for d in deleted
                      if d not in {f"{a}/{b}/{c}" for a, b, c in to_delete
                                   if vm_block_prefix(c) or c.lower().startswith(PROBATION_PREFIX)}],
            "note": "Règles client décalées par une isolation : non restaurées sans état local.",
            **({"older_left": said} if said else {}),
        }

    def nsg_listing(self) -> list:
        """Every NSG of the subscription, read once: the watch's pass hands it to the
        quarantine check and the orphan sweep (A3), one listing for both. Raises if they
        can't be listed."""
        if self.dry_run:
            return []
        self._ensure_clients()
        return list(self._network.network_security_groups.list_all())

    def outside_subscription(self, resource_id: str) -> str | None:
        """The subscription of `resource_id` when it isn't the one the clients run in
        ("?" when the id names none), None when it is: the reassertion asks before reading
        a card's NSG again, and says such a card once, not at every pass (ISU, #264). Never
        raises: clients that can't be built leave it to `read_quarantine`, which says so."""
        try:
            if not self.dry_run:
                self._ensure_clients()
        except Exception:
            return None
        target = _subscription_of(resource_id)
        return None if target and target.lower() == (self._subscription_id or "").lower() else (target or "?")

    def read_quarantine(self, nsg_id: str) -> dict | None:
        """One quarantine NSG read by its id (I1S, #231), for a card the listing no longer
        shows: as `find_altered_quarantines` reads it, its tag or not — the card was raised
        on our NSG, and someone taking our tag off as well as our rules is the same hand.
        None: gone (404). Raises on anything else — refused (403: a listing may leave out,
        without an error, an NSG the identity can no longer read — a hypothesis, to measure
        on the bench), throttled, unread — and on an NSG of another subscription: the
        clients run in this one, and its homonym here is not it."""
        if self.dry_run:
            raise RuntimeError("dry-run: no quarantine NSG read")
        self._ensure_clients()
        target = _subscription_of(nsg_id)
        if not target or target.lower() != (self._subscription_id or "").lower():
            raise WrongSubscriptionError(f"{nsg_id.rstrip('/').rsplit('/', 1)[-1]} est dans l'abonnement "
                                         f"{target or '?'}, Glorfindel lit {self._subscription_id}")
        q_rg, q_name = _parse_nsg_resource_id(nsg_id)
        try:
            nsg = self._network.network_security_groups.get(q_rg, q_name)
        except Exception as exc:
            if _is_not_found(exc):
                return None
            raise
        return self._quarantine_as_read(nsg)

    def find_orphan_rules(self, nsgs: list | None = None) -> list[dict]:
        """Glorfindel denies left by a NIC that no longer exists (seventh review, U1).

        A release can't find the rules of a deleted VM without its state: nothing says
        which NSGs to look at. On a shared NSG they stay, aimed at an IP Azure hands to
        the next NIC — which is then cut off. Our names end with the hash of the NIC's id:
        a rule whose hash matches no NIC of the subscription is an orphan. Each one comes
        with the NIC (and VM) that now holds an address it targets, if any. Older names
        (before the hash) end with a NIC's or a VM's name, or a hash of the id as Azure
        wrote it: those of a live NIC are not orphans. Raises if the NICs or NSGs can't
        be listed — no orphan is not the same as unknown.

        Each orphan also says whether the sweep may take it off (A3): `removable`, with
        `cut` — the live NICs it cuts off now, behind this NSG — or `kept`, why not.
        A rule aimed at a VM Glorfindel isolates or blocks now is kept: its NIC recreated
        (a `terraform apply`: a new id, the same address), the old NIC's rule still holds
        the isolation the state wants — a NIC hash nobody has is no proof it's nobody's.
        `nsgs`: the NSGs already listed (the watch's pass), else listed here."""
        if self.dry_run:
            return []
        self._ensure_clients()
        import hashlib
        marks: set[str] = set()
        live_names: set[str] = set()
        listed: set[str] = set()
        holders: dict[str, tuple[str, str]] = {}
        nic_nsg: dict[str, str] = {}
        nic_subnets: dict[str, set[str]] = {}
        for nic in self._network.network_interfaces.list_all():
            nid = nic.id.rstrip("/").lower()
            listed.add(nid)
            marks |= {_nic_mark(nid), _nic_hash(nid, 6), _nic_hash(nid, 8),
                      hashlib.sha1(nic.id.rstrip("/").encode()).hexdigest()[:8]}
            vm_id = getattr(getattr(nic, "virtual_machine", None), "id", None) or ""
            live_names |= {ref.rstrip("/").rsplit("/", 1)[-1].rsplit("-", 1)[-1].lower()
                           for ref in (nic.id, vm_id) if ref}
            nic_nsg[nid] = (getattr(getattr(nic, "network_security_group", None), "id", None) or "").rstrip("/").lower()
            for cfg in (nic.ip_configurations or []):
                ip = getattr(cfg, "private_ip_address", None)
                if ip:
                    holders[ip] = (nic.id, vm_id)
                subnet = getattr(getattr(cfg, "subnet", None), "id", None)
                if subnet:
                    nic_subnets.setdefault(nid, set()).add(subnet.rstrip("/").lower())
        state_nics = self._state_nic_marks()
        held_by = {False: self._held_vms(probation=False), True: self._held_vms(probation=True)}   # U1: its rule
        # A state file unreadable: what it holds is unknown — any rule may be the
        # isolation or the block it records (SEC3, N-06). Nothing is removable then.
        unread = self._unreadable_reason()
        gone: dict[str, str | None] = {}      # mark of a NIC in our state → None (gone) or why kept
        orphans: list[dict] = []
        listing = list(self._network.network_security_groups.list_all() if nsgs is None else nsgs)
        turned = _turned_allows(listing)      # our rules someone turned into an allow (I5Q)
        unlisted = unlisted_behind(self._network, listed)   # R-C02: a subnet's NICs, read once each
        for nsg in listing:
            nsg_key = nsg.id.rstrip("/").lower()
            subnets = {s.id.rstrip("/").lower() for s in (getattr(nsg, "subnets", None) or []) if getattr(s, "id", None)}
            attached = {n.id.rstrip("/").lower() for n in (getattr(nsg, "network_interfaces", None) or [])
                        if getattr(n, "id", None)}
            for r in (nsg.security_rules or []):
                name = _rule_name(r).lower()
                if (not name.startswith(OURS_PREFIXES)
                        or _enum_text(getattr(r, "access", "")) != "deny"):
                    continue
                mark = (name[:-4] if name.endswith("-out") else name).rsplit("-", 1)[-1]
                if (not _is_mark(mark)
                        or mark in marks or mark in live_names):
                    continue
                if mark in state_nics:
                    if mark not in gone:
                        gone[mark] = self._state_nic_gone(state_nics[mark])
                    if gone[mark] == "alive":
                        continue          # a NIC of our state, missing from the listing: not an orphan
                side = "destination" if _enum_text(getattr(r, "direction", "")) == "inbound" else "source"
                single = getattr(r, f"{side}_address_prefix", None)
                ips = [v for v in ([single] if single else []) + list(getattr(r, f"{side}_address_prefixes", None) or [])
                       if v and v != "*"]
                now_on = [{"ip": ip, "nic_id": holders[ip][0], "vm_id": holders[ip][1]}
                          for ip in ips if ip in holders]
                cut = [h for h in now_on if nic_nsg.get(h["nic_id"].rstrip("/").lower()) == nsg_key
                       or nic_subnets.get(h["nic_id"].rstrip("/").lower(), set()) & subnets]
                _governed_by(cut, nic_nsg, nic_subnets, listing)
                kept, t, narrow = "", None, None
                # U1G: a VM Glorfindel holds keeps the rule for its own addresses only; the
                # live VMs it cuts at another address, held for nothing, are freed — the rule
                # narrowed to the others (narrow.py), or kept whole when it can't be.
                why_held = self._held_reason(cut, held := held_by[name.startswith(PROBATION_PREFIX)])
                free = [h for h in cut if not self._held_reason([h], held)] if why_held else cut
                if why_held and free:
                    narrow = _narrowed(r, side, free)
                if not cut:
                    kept = "ne coupe aucune carte vivante derrière ce NSG"
                elif unread:
                    kept = unread
                elif why_held and narrow is None:
                    kept = why_held
                elif t := _turned_behind(free, side, turned, _chain(nic_nsg, nic_subnets)):
                    kept = _turned_text(t)
                elif attached - listed:
                    kept = "une carte attachée à ce NSG manque à la liste des cartes (droits de lecture ?)"
                elif mark in state_nics and gone.get(mark):
                    kept = gone[mark]
                elif subnets and (why := unlisted(subnets)):
                    kept = why             # behind a subnet's NSG too, the listing partial (ISO7a, R-C02)
                elif _subscription_of(nsg.id).lower() != (self._subscription_id or "").lower():
                    kept = "NSG d'un autre abonnement"
                orphans.append({"nsg_id": nsg.id, "rule": _rule_name(r), "ips": ips, "now_on": now_on,
                                "cut": cut, "removable": not kept, "kept": kept, "side": side,
                                "turned": {"nsg_id": t[0], "rule": t[1]} if t else None,
                                **({"narrow": narrow, "held": why_held} if narrow and not kept else {})})
        return orphans

    @staticmethod
    def _held_vms(probation: bool = False) -> list[str]:
        """The VMs Glorfindel isolates or blocks now, by their local state; in probation, for its own rule (U1)."""
        from glorfindel.response.state import active_blocks, active_isolations
        return [e["resource_id"] for e in active_isolations() + active_blocks() + probation_entries() * probation
                if e.get("resource_id")]

    @staticmethod
    def _unreadable_reason() -> str:
        """Why nothing is removable while a state file can't be read, else ""."""
        unread = unreadable_states() + probation_entries(unreadable=True)
        if not unread:
            return ""
        more = f" (+{len(unread) - 3})" if len(unread) > 3 else ""
        return (f"état local illisible ({', '.join(unread[:3])}{more}) : ce qu'il tient est inconnu "
                "— le réparer ou le retirer à la main ; la watch juge alors la règle à nouveau")

    @staticmethod
    def _held_reason(cut: list[dict], held: list[str]) -> str:
        """Why a rule cutting these NICs off stays: a VM Glorfindel holds (A3), by its id whatever its case (L24)."""
        for h in cut:
            if any(_same_id(h.get("vm_id") or "", rid) for rid in held):
                vm = (h.get("vm_id") or "").rstrip("/").rsplit("/", 1)[-1]
                return f"la VM visée ({vm}) est isolée ou bloquée par Glorfindel"
        return ""

    @staticmethod
    def _state_nic_marks() -> dict[str, str]:
        """The hash marks of every NIC our local state names (isolations, blocks)."""
        from glorfindel.response.state import active_blocks, active_isolations
        out: dict[str, str] = {}
        for entry in active_isolations() + active_blocks() + probation_entries():
            for p in entry.get("placements") or []:
                nid = (p.get("nic_id") or "").rstrip("/")
                if nid:
                    for mark in (_nic_mark(nid), _nic_hash(nid, 6), _nic_hash(nid, 8)):
                        out.setdefault(mark, nid)
        return out

    def _state_nic_gone(self, nic_id: str) -> str | None:
        """A NIC our state names, that the listing doesn't have: None if Azure says it
        is gone; "alive" if it is there (the listing missed it); else why it's unknown."""
        from glorfindel.providers.azure.sdk import _is_not_found
        from glorfindel.response.ids import _parse_nic_resource_id
        try:
            self._network.network_interfaces.get(*_parse_nic_resource_id(nic_id))
            return "alive"
        except Exception as exc:
            if _is_not_found(exc):
                return None
            return f"carte {nic_id.rsplit('/', 1)[-1]} de l'état illisible ({_first_line(exc)[:_ERR_MAX]})"

    def remove_orphan_rule(self, orphan: dict) -> dict:
        """Take off one rule find_orphan_rules found removable (U1, A3): a deny of a NIC
        that no longer exists, aimed at an address a live NIC holds now, on an NSG that
        governs it — that VM is cut off by a rule no one owns. Only that one rule, by
        its name; anything else is said, never guessed. {"removed": bool, "why": str}."""
        if self.dry_run:
            return {"removed": False, "why": "dry_run"}
        if not orphan.get("removable"):
            return {"removed": False, "why": orphan.get("kept") or "non retirable"}
        self._guard_write("remove_orphan_rule")
        self._ensure_clients()
        # Read again just before the write: an isolation or a block recorded since the
        # listing (the watch, the console, the CLI) names this NIC or this VM now (A3).
        unread = self._unreadable_reason()
        if unread:
            return {"removed": False, "why": unread}
        name = orphan["rule"].lower()
        mark = (name[:-4] if name.endswith("-out") else name).rsplit("-", 1)[-1]
        state_nics = self._state_nic_marks()
        if mark in state_nics:
            why = self._state_nic_gone(state_nics[mark])
            if why is not None:
                return {"removed": False, "why": ("une isolation ou un blocage enregistré depuis nomme sa carte"
                                                  if why == "alive" else why)}
        # Narrowed (U1G): only the NICs it frees are asked about — the held VM keeps its part.
        narrow = orphan.get("narrow")
        free = _freed(orphan.get("cut") or [], narrow)
        why = self._held_reason(free, self._held_vms(True)) if name.startswith(PROBATION_PREFIX) else ""   # U1
        if not why:
            why = self._held_reason(free, self._held_vms()) or _turned_still(self._network, {**orphan, "cut": free})
        if why:
            return {"removed": False, "why": why}       # I5Q: a rule turned since the listing too
        nsg_rg, nsg_name = _parse_nsg_resource_id(orphan["nsg_id"])
        if narrow:
            err = _narrow_rule(self._network, nsg_rg, nsg_name, orphan["rule"], orphan.get("side") or "destination",
                               orphan.get("ips"), narrow)
            return {"removed": False, "narrowed": err is None, "why": err or ""}
        own_removal.note(orphan["nsg_id"], orphan["rule"])     # ISO20: its own delete, noted before the call
        err = self._delete_rule(nsg_rg, nsg_name, orphan["rule"])
        return {"removed": err is None, "why": err or ""}
