"""The rules of a NIC on an NSG it no longer carries — left bare (D80, #380), looked for by
the release's sweep and by `reset --from-azure`, which see only the NSGs that govern a NIC now;
or out of our quarantine NSG with the release (I3R, #431).
"""
from __future__ import annotations

from glorfindel.providers.azure.block_names import vm_block_prefix
from glorfindel.providers.azure.nsg import _rule_name
from glorfindel.providers.azure.older_names import listed_left, older_left, older_taken, recorded_names
from glorfindel.providers.azure.turned import _aims_elsewhere, _held_by_turned, _turned_guard
from glorfindel.providers.azure.quarantine import QUARANTINE_NSG_PREFIX
from glorfindel.providers.azure.quarantine_origin import Listed
from glorfindel.response.ids import _parse_nsg_resource_id, _parse_vm_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line
from glorfindel.response.state import _recorded_original, _UNKNOWN
from glorfindel.response.unread import _own_unread


def _pair(x) -> bool:
    """An NSG as a partial release writes it: [its group, its name], two non-empty strings."""
    return isinstance(x, (list, tuple)) and len(x) == 2 and all(isinstance(y, str) and y for y in x)


def _pairs_of(kept) -> dict:
    """NIC id (lowercase) → {(group, name), lowercase}: the pairs of a state's key of `nsgs_left`'s shape."""
    return {k.rstrip("/").lower(): {(x[0].lower(), x[1].lower()) for x in v if _pair(x)}
            for k, v in (kept.items() if isinstance(kept, dict) else ()) if isinstance(k, str) and isinstance(v, list)}


def _kept(q) -> list | Listed:
    """An NSG kept for the retry (`keep_away`): the listing's stays `Listed`, its mark written with it (listed_marks)."""
    return q if isinstance(q, Listed) else list(q)


def listed_marks(keep_away: dict) -> dict:
    """The partial state's `nsgs_listed`, beside `nsgs_left` (ISO16): those of its NSGs the subscription's listing
    found outside the configured group (QSB1, the review r2, 1 and 2). The mark is what every later reader goes by:
    the retry (_left_nsgs), even once this release has taken the NIC out of our quarantine, and `reset --from-azure`
    (_out_of_sight_views, `listed`) judge a rule there by the NIC's hash alone, a name without it said, never
    written. An older state, without the mark, reads as it always did. Written with each `nsgs_left`, empty when
    none of it is the listing's: an earlier pass's mark never outlives the `nsgs_left` it marked."""
    listed = {k: [list(p) for p in v if isinstance(p, Listed)] for k, v in (keep_away or {}).items()}
    return {"nsgs_listed": {k: v for k, v in listed.items() if v}} if keep_away else {}


def entry_placements(entries: list[dict], targets: list[dict]) -> list[dict]:
    """Where the block entries place the VM's NICs, for the NSGs out of their sight (REL068, INV1): each
    placement — and each NIC on the NSG of a perimeter entry (`scoped` False, `nsg`), its subnet's when it was
    laid. The perimeter pair is taken off there by its name; a rule of a NIC under its own name there (a VM
    block before the promotion, an earlier version's whose entry the state lost) went unseen once the customer
    put another NSG on the subnet: `unblocked` said, the rule left (N1219a, #2099). Read as an NSG shared with
    other VMs, as every view of `_out_of_sight_views`: its hash taken, an older name only when proven."""
    placed = [p for e in entries for p in e.get("placements") or [] if isinstance(p, dict)]
    for e in entries:
        nsg = str(e.get("nsg") or "")
        if e.get("scoped") is False and "/" in nsg:
            rg, name = nsg.split("/", 1)
            placed += [{"nic_id": t0["nic_id"], "nsg_rg": rg, "nsg_name": name} for t0 in targets]
    return placed


class AwayRulesMixin:
    """_away_rules, _away_split, _left_quarantine_rules, _reset_originals (part of AzureConnector)."""

    def _reset_originals(self, quarantined: list[dict], views: list[dict], unreadable: list[str]) -> dict:
        """`reset --from-azure`'s NICs in our quarantine: NIC id → its original (None: it had no NSG), from the
        local state first, then our tag — as the release (L27); the state's « none » yields to our tag when it
        names an NSG (I8S). One that can't be read is said in `unreadable` and left out: it stays in quarantine.
        Added to `views`: its original's (rules an earlier fallback left there, L24), and our quarantine NSG it
        leaves (`leaving`: its rules there written while that NSG had lost our tag, I3R — out of the reset's
        sight, `swept` said with the pair left; taken off only once the NIC is out of it, ISO24, #392)."""
        originals: dict[str, str | None] = {}
        for t0 in quarantined:
            try:
                original = _recorded_original(t0["nic_id"])
                if original is _UNKNOWN:
                    original = self._original_from_tags(t0["quarantine"], t0["nic_id"])
                elif original is None:
                    original = self._tag_over_none(t0["quarantine"], t0["nic_id"])
                else:
                    original = self._never_a_quarantine(original, t0["quarantine"], t0["nic_id"])     # N1224a
                # Recorded once known: kept as « none » before an unreadable tag, the NIC was put back bare
                # and the tag deleted (I8S, review).
                originals[t0["nic_id"]] = original
            except Exception as exc:
                unreadable.append(f'{t0["nic_short"]}: NSG d\'origine illisible ({_first_line(exc)[:_ERR_MAX]})')
                continue
            if original:
                views.append(self._original_view(t0, original))
            q = t0["quarantine"]
            views.append({**t0, "nsg_rg": q["nsg_rg"], "nsg_name": q["nsg_name"], "scope": "nic", "shared_nsg": True,
                          "ip_scoped": True, "leaving": True})
        return originals

    def _unread(self, resource_id: str, unverified: str, said=()) -> list[str]:
        """_own_unread (I3U): this VM's isolation state unreadable, said — with where to look
        before removing it, our quarantine NSG of its region (_quarantine_hint)."""
        return _own_unread(resource_id, unverified, said, lambda: self._quarantine_hint(resource_id))

    def _quarantine_hint(self, resource_id: str) -> str:
        """Where a partial release may have left a NIC's rules, its state unreadable since (I3U,
        review): our quarantine NSG of the VM's region (`nsg-glorfindel-quarantine-<région>`), in
        the configured group, else the VM's — the NSGs its NICs carry now are not it. Read only
        then; a region that can't be read is said as such."""
        rg, vm_name = _parse_vm_resource_id(resource_id)
        try:
            regions = sorted({(t0.get("location") or "").lower() for t0 in
                              self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)} - {""})
        except Exception:
            regions = []
        try:
            q_rg = self._quarantine_settings()[1] or rg
        except Exception:
            q_rg = f"{rg}, ou celui de la configuration"
        names = " ou ".join(f"{QUARANTINE_NSG_PREFIX}-{r}" for r in regions) or f"{QUARANTINE_NSG_PREFIX}-<région>"
        return f"{names} (groupe {q_rg})"

    @staticmethod
    def _quarantines_left(state: dict) -> dict:
        """NIC id (lowercase) → (rg, name) of the quarantine NSG it leaves with this release (or
        left before, a redeploy): the one a quarantine placement of the state isolated it by,
        and those a partial release left unswept (`quarantines_left`: its placement undone
        meanwhile, or no state at all — the retry looks there again, I3R's review)."""
        kept = state.get("quarantines_left") if isinstance(state, dict) else None
        left = {k.rstrip("/").lower(): (v[0], v[1]) for k, v in (kept.items() if isinstance(kept, dict) else ())
                if isinstance(k, str) and isinstance(v, (list, tuple)) and len(v) == 2
                and all(isinstance(x, str) and x for x in v)}
        placements = state.get("placements") if isinstance(state, dict) else None
        left.update({p["nic_id"].rstrip("/").lower(): (p["nsg_rg"], p["nsg_name"])
                     for p in (placements if isinstance(placements, list) else ()) if isinstance(p, dict)
                     and p.get("kind") == "quarantine" and p.get("nic_id") and p.get("nsg_rg") and p.get("nsg_name")})
        return left

    @staticmethod
    def _nsgs_left(state: dict, placements: bool = True) -> dict:
        """NIC id (lowercase) → [(rg, name)]: the NSGs the state's placements by rules name (a
        re-isolation keeps the earlier ones, _merge_isolation_placements), and those a partial
        release kept unswept (`nsgs_left`: its placement undone meanwhile, the retry looks there
        again) — `placements` False: those alone. Each NSG once per NIC (ISO16, R-C04). One the state marks found
        by the subscription's listing (`nsgs_listed`, QSB1's review r2) comes back `Listed`, whoever reads it."""
        out: dict[str, list] = {}
        marked = _pairs_of(state.get("nsgs_listed") if isinstance(state, dict) else None)

        def add(nid: str, rg: str, name: str) -> None:
            row = out.setdefault(nid.rstrip("/").lower(), [])
            if (rg.lower(), name.lower()) not in {(a.lower(), b.lower()) for a, b in row}:
                listed = (rg.lower(), name.lower()) in marked.get(nid.rstrip("/").lower(), ())
                row.append(Listed((rg, name)) if listed else (rg, name))
        kept = state.get("nsgs_left") if isinstance(state, dict) else None
        for k, v in (kept.items() if isinstance(kept, dict) else ()):
            for x in (v if isinstance(k, str) and k and isinstance(v, list) else ()):
                if _pair(x):
                    add(k, *x)
        rows = state.get("placements") if isinstance(state, dict) and placements else None
        for p in (rows if isinstance(rows, list) else ()):
            if isinstance(p, dict) and p.get("kind") != "quarantine" and all(
                    isinstance(p.get(f), str) and p.get(f) for f in ("nic_id", "nsg_rg", "nsg_name")):
                add(p["nic_id"], p["nsg_rg"], p["nsg_name"])
        return out

    def _left_nsgs(self, targets: list[dict], left: dict, away: dict, keep: dict, keep_away: dict,
                   regional: dict | None = None, listing: bool = False):
        """_left_quarantine_rules's: (NIC, an NSG it left, where its search goes if it fails or keeps
        a rule). The quarantine NSG (`left`, into `keep`); then the NSGs the state's placements by
        rules name (`away`, _nsgs_left, into `keep_away`) — not one that governs a NIC of the VM (the
        sweep read it, its other NICs' pairs too, INV1), nor its quarantine NSG again. A NIC still in
        our quarantine (its undo failed) has not left its NSGs: they come back with it, kept for the
        retry without a read (ISO16).

        QSB1 (the review r1, 1 and 2): in a release without state (`listing`), a NIC whose quarantine nothing names
        has its region's quarantines kept in `keep_away` — `quarantines_left` would name its quarantine to the retry,
        which then lists the subscription no more. An NSG a partial release kept that the listing found comes back
        `Listed` by its mark in the state (_nsgs_left, the review r2, 2), never by what this pass knows: the NIC out
        of our quarantine by this very release, its quarantine named, it is still the listing's — the hash alone."""
        governs = {(t["nsg_rg"].lower(), t["nsg_name"].lower()) for m in targets for t in self._nic_nsg_views(m)}
        for t0 in targets:
            nid = t0["nic_id"].rstrip("/").lower()
            q = left.get(nid)
            if q is not None:
                yield t0, q, keep
            # Our quarantine of its region, the state silent (INV18): the configured group's, then each group's (QSB1)
            scan = q is None and listing                  # no state names it: the retry lists again (QSB1)
            seen: set = set()
            for r in (regional or {}).get(nid, ()):
                if q is not None and (r[0].lower(), r[1].lower()) == (q[0].lower(), q[1].lower()):
                    continue
                seen.add((r[0].lower(), r[1].lower()))
                yield t0, r, keep_away if scan else keep
            for a in away.get(nid, ()):
                if (a[0].lower(), a[1].lower()) in governs | seen or (q and (a[0].lower(), a[1].lower())
                                                                       == (q[0].lower(), q[1].lower())):
                    continue
                if t0.get("quarantine"):
                    keep_away.setdefault(t0["nic_id"].rstrip("/"), []).append(_kept(a))
                    continue
                yield t0, a, keep_away

    def _left_quarantine_rules(self, vm_name: str, targets: list[dict], left: dict, guard: dict,
                               mates: list, own_ips: list, cache: dict, stuck: set, keep: dict,
                               placed: dict | None = None, away: dict | None = None,
                               keep_away: dict | None = None, found: dict | None = None,
                               regional: dict | None = None, listing: bool = False) -> list[str]:
        """The release's (_sweep_isolation): a NIC that left our quarantine NSG (`left`, NIC →
        the NSG) may have rules of its own there — an isolation written while that NSG had lost
        our tag, placed on it as on any NSG the NIC carried; or written while the NIC sat in it,
        its state lost, then the quarantine taken off the NIC: found bare, its NSG put back from
        that NSG's tag (N1220b). Off it, the NIC no longer sees it:
        the release put its NSG back and said `released`, the rules left (I3R, #431). Looked
        for there as on an NSG that governs the NIC — its hash, or an older name proven its
        (older_names, else said), the guard asked for one aimed elsewhere. A NIC still in it is skipped (its
        undo failed: they may be all that cuts it off), and a bare one (_away_rules looks
        for its rules on every NSG, this one included: said once). A NIC whose search there
        fails or keeps a rule goes into `keep` (NIC → the NSG), for the partial state: off the
        quarantine NSG now, its retry would no longer know to look there. `stuck`: the
        placements whose undo just failed — not tried, nor said, twice.

        The same for an NSG a placement by rules names that the NIC left (`away`, _nsgs_left:
        another NSG put on the NIC, or on its subnet, in its place): the sweep read only the
        NSGs that govern the NIC now, a pair of its isolation no placement names (a crash before
        the state's write, I4B's other pair) stayed there, `released` said, and that NSG put
        back cut the VM off (ISO16, R-C04). Said in English, the NSG named; kept in `keep_away`
        (NIC → [the NSGs]), the partial state's `nsgs_left`. A 404: nothing there. Each rule judged here is
        None in `found` (ISO30, review r1): said here, never « left in place » besides (mates_left). On our
        quarantine NSG the subscription's listing found (`Listed`, QSB1): a rule under a name without the NIC's
        hash is never taken, said with its command (`listed_left`) — D80's proof, the hash alone."""
        failed: list[str] = []
        placed = placed or {}                   # the VM's state's placements (older_names, SEC-H)
        keep_away = {} if keep_away is None else keep_away
        for t0, q, into in self._left_nsgs(targets, left, away or {}, keep, keep_away, regional, listing):
            if q is None or not (t0.get("own_nsg_id") or t0.get("quarantine")):
                continue
            now = [(t["nsg_rg"], t["nsg_name"]) for t in self._nic_nsg_views(t0)] + (
                [(t0["quarantine"]["nsg_rg"], t0["quarantine"]["nsg_name"])] if t0.get("quarantine") else [])
            if (q[0].lower(), q[1].lower()) in {(a.lower(), b.lower()) for a, b in now}:
                continue
            before = len(failed)
            gone = "" if into is keep else f'{t0["nic_short"]}: on {q[0]}/{q[1]}, an NSG it no longer carries: '
            rules = self._list_rules(cache, *q)
            if rules is None:
                failed.append(f"{q[0]}/{q[1]} : règles illisibles, levée non vérifiée" if not gone else
                              f"{gone}rules unreadable, release not verified")
                rules = []
            view = {**t0, "nsg_rg": q[0], "nsg_name": q[1], "scope": "nic", "shared_nsg": True, "ip_scoped": True}
            unproven: list = []
            own = self._iso_rules_on(vm_name, view, rules, placed, unproven)
            unhashed = self._unhashed(vm_name, t0, own, isinstance(q, Listed))
            own = [r for r in own if r not in unhashed]      # the listing's: the NIC's hash alone (QSB1, review r1, 2)
            if found is not None:
                found.update(dict.fromkeys((q[0].lower(), q[1].lower(), _rule_name(r).lower())
                                           for r in own + unproven + unhashed))
            failed += [gone + older_left(q[0], q[1], r, t0["nic_short"], "levée non vérifiée", placed) for r in unproven]
            failed += [gone + listed_left(q[0], q[1], r, t0["nic_short"]) for r in unhashed]
            for r in own:
                name = _rule_name(r)
                if (q[0].lower(), q[1].lower(), name.lower()) in stuck:
                    continue
                err = (_aims_elsewhere(r, own_ips) and _held_by_turned(
                    self._network, guard, q[0], q[1], name, t0["nic_id"], mates) or self._delete_rule(q[0], q[1], name))
                if err:
                    failed.append(gone + err)
            if len(failed) > before and into is keep:      # the first kept: the state's, then the region's
                # Another quarantine of ours after the first (another group's, QSB1): kept too, in `nsgs_left` —
                # the retry, `quarantines_left` naming the first, reads the subscription's listing no more.
                (keep_away.setdefault(t0["nic_id"].rstrip("/"), []).append(_kept(q))
                 if t0["nic_id"].rstrip("/") in keep else None)
                keep.setdefault(t0["nic_id"].rstrip("/"), list(q))
            elif len(failed) > before:
                keep_away.setdefault(t0["nic_id"].rstrip("/"), []).append(_kept(q))   # the listing's mark kept (QSB1)
        return failed

    def _unhashed(self, vm_name: str, t0: dict, own: list, listed: bool) -> list:
        """Of `own`, on our quarantine NSG the subscription's listing found outside the configured group (`listed`,
        QSB1, the review r1, 2), the rules under a name without the NIC's hash — another host's VM of that name may
        hold that address: said with their command, never written. The release's, and its verification's (VRS1)."""
        if not listed:
            return []
        marks = {n.lower() for b in self._placement_rule_bases("glorfindel-iso", vm_name, t0["nic_short"],
                                                               t0["nic_id"]) for n in (b, f"{b}-out")}
        return [r for r in own if _rule_name(r).lower() not in marks]

    def _out_of_sight_seen(self, vm_name: str, targets: list[dict], state: dict,
                           cache: dict) -> tuple[list[str], list[str]]:
        """verify_release's: the rules of a NIC on an NSG the release still looks at but the NIC
        no longer carries (_out_of_sight_views), found as the release finds them — a bare NIC's
        too, nothing is taken off here. After a partial release, `glorfindel release` read
        « verified », cleared the state and said « state cleared », the pair left on the
        quarantine NSG and the only file that said where to look gone (I3V, #450). Returns
        (still there, unreadable)."""
        still: list[str] = []
        unknown: list[str] = []
        placed = recorded_names(state if isinstance(state, dict) else {}, [])
        for view in self._out_of_sight_views(targets, state):
            where = f'{view["nsg_name"]}, groupe {view["nsg_rg"]} : {view["out_of_sight"]}'
            rules = self._list_rules(cache, view["nsg_rg"], view["nsg_name"])
            if rules is None:
                unknown.append(f'{view["nic_short"]}:{where}')
                continue
            unproven: list = []
            still += [f'{view["nic_short"]}:{_rule_name(r)} (sur {where})'
                      for r in self._iso_rules_on(vm_name, view, rules, placed, unproven)]
            unknown += [f'{view["nic_short"]}:{_rule_name(r)} (nom d\'une version antérieure, sur {where}, que '
                        "rien ne prouve être le sien)" for r in unproven]
        return still, unknown

    def _out_of_sight_views(self, targets: list[dict], state: dict) -> list[dict]:
        """Each NIC seen from an NSG the release looks at that the NIC no longer carries — the
        quarantine NSG it left (_quarantines_left: a partial release's `quarantines_left`, a
        quarantine placement of the state), or the NSG a placement by rules of the state names
        (the isolation written on the quarantine NSG while it had lost our tag, seed 67's) —,
        as an NSG shared with other VMs (its older names count only aimed at its addresses),
        for verify_release and `reset --from-azure` (I3V). Not one that still governs it: in it
        still (said as such), or among the NSGs it carries (looked at with them)."""
        left = self._quarantines_left(state)
        kept = self._nsgs_left(state, placements=False)          # a partial release's (ISO16)
        rows = state.get("placements") if isinstance(state, dict) else None
        placed = [p for p in (rows if isinstance(rows, list) else ()) if isinstance(p, dict)
                  and p.get("kind") != "quarantine" and p.get("nic_id") and p.get("nsg_rg") and p.get("nsg_name")]
        views: list[dict] = []
        for t0 in targets:
            nid = t0["nic_id"].rstrip("/").lower()
            seen = {(t["nsg_rg"].lower(), t["nsg_name"].lower()) for t in self._nic_nsg_views(t0)} | (
                {(t0["quarantine"]["nsg_rg"].lower(), t0["quarantine"]["nsg_name"].lower())}
                if t0.get("quarantine") else set())
            wanted = ([(*left[nid], "NSG de quarantaine quitté")] if nid in left else []) + [
                (p["nsg_rg"], p["nsg_name"], "NSG d'un placement de l'état, que la carte ne porte plus")
                for p in placed if p["nic_id"].rstrip("/").lower() == nid]
            wanted += [(q_rg, q_name, "NSG the NIC left, its search there kept by a partial release")
                       for q_rg, q_name in kept.get(nid, ())]
            listed = {(p[0].lower(), p[1].lower()) for p in kept.get(nid, ()) if isinstance(p, Listed)}
            for q_rg, q_name, why in wanted:
                if (q_rg.lower(), q_name.lower()) not in seen:
                    seen.add((q_rg.lower(), q_name.lower()))
                    views.append({**t0, "nsg_rg": q_rg, "nsg_name": q_name, "scope": "nic", "shared_nsg": True,
                                  "ip_scoped": True, "out_of_sight": why,     # the listing's: its hash alone (QSB1)
                                  **({"listed": True} if (q_rg.lower(), q_name.lower()) in listed else {})})
        return views

    def _listed_unproven(self, t: dict, rule, hashed: set, seen: set, said: list) -> bool:
        """`reset --from-azure`'s (QSB1, the review r2, 1): on our quarantine NSG a release found by the subscription's
        listing (`listed`, its mark in the state), a rule the sweep would take on its name and address — an older
        version's name, `glorfindel-iso-<vm>-<nic>`, maybe another host's VM of that name at that address — is said
        with its command (listed_left), never taken: only the NIC's hash (or its grouped pair's mark) proves it."""
        name = _rule_name(rule)
        if not t.get("listed") or name.lower() in hashed or self._grouped_of(t, name):
            return False
        seen.add(((t["nsg_rg"].lower(), t["nsg_name"].lower()), name.lower()))
        said.append(listed_left(t["nsg_rg"], t["nsg_name"], rule, t["nic_short"]))
        return True

    def _away_rules(self, vm_name: str, targets: list[dict], stuck: set, guard: dict, mates: list,
                    recorded: dict | None = None) -> list[str]:
        """The release's (_sweep_isolation): what _away_split keeps, said; the rest taken
        off — `stuck`, the placements whose undo just failed, not tried twice."""
        said, off = self._away_split(vm_name, targets, guard, mates,
                                     lambda k, name: (*k, name.lower()) in stuck, recorded=recorded)
        return said + [err for err in (self._delete_rule(*x) for x in off) if err]

    def _away_split(self, vm_name: str, targets: list[dict], guard: dict, mates: list, skip,
                    blocks: bool = False, unverified: str = "levée non vérifiée",
                    recorded: dict | None = None, lifted: list[dict] = (),
                    originals: dict | None = None) -> tuple[list[str], list[tuple]]:
        """A NIC of the VM with no NSG of its own (taken off by someone, its quarantine
        lifted to « none »): the NSG it carried is out of the sweep's sight, and a rule of
        its isolation kept there by an earlier release (I4C: a rule someone turned into an
        allow for another VM) was forgotten with the state — a later release said
        `released`, a reset `swept_partial` without naming it (#380). Its rules, by the NIC's
        hash (no other NIC's, _nic_owns), are looked for on every NSG of the subscription,
        as for a gone VM (I7S); its blocks' too with `blocks` (the reset). Returns what the
        guard keeps, said « gardée », and the (rg, NSG, rule) to take off. Skipped: the NSGs
        that govern the NIC (swept for it already), and what `skip(nsg_key, name)` says.
        A listing that fails is said: nothing found is not nothing there (A0). `lifted`: the NICs the reset
        takes out of our quarantine to « none » — bare once it has written, read before (ISO24, #392).

        INV14 (#2012): `originals`, the reset's (_reset_originals) — a NIC it leaves in our quarantine, its original
        unreadable, is in none of them. Its block lies on the NSG it carried, unknown: another NIC's of the VM even,
        read there for that NIC's names alone, the pair stayed unnamed, a turned one kept unsaid. Its blocks are
        looked for by its hash too, as the unblock does (INV12, _unplaced_blocks) — its blocks alone: it stays in
        our quarantine, and so do its isolation's rules (ISO24)."""
        bare = [t0 for t0 in targets if not t0.get("quarantine") and not t0.get("own_nsg_id")] + list(lifted)
        unplaced = [t0 for t0 in targets if blocks and originals is not None and t0.get("quarantine")
                    and t0["nic_id"] not in originals]
        if not bare and not unplaced:
            return [], []
        views = {t0["nic_id"]: {(t["nsg_rg"].lower(), t["nsg_name"].lower()) for t in self._nic_nsg_views(t0)}
                 for t0 in bare + unplaced}
        names: dict[str, dict] = {}
        # An earlier version's names (6 or 8 hex, SEC-H): shared by NICs whose hash met, so a rule under
        # one is taken off only when proven this NIC's (older_names.older_taken); any other is said,
        # left — never a release « verified » with the pair still on the NSG the NIC comes back to.
        older: dict[str, dict] = {}
        for t0 in bare:
            for b in self._placement_rule_bases("glorfindel-iso", vm_name, t0["nic_short"], t0["nic_id"]):
                names.update({n.lower(): t0 for n in (b, f"{b}-out")})
            for b in self._older_rule_bases("glorfindel-iso", vm_name, t0["nic_short"], t0["nic_id"]):
                older.update({n.lower(): t0 for n in (b, f"{b}-out")})
        try:
            nsgs = (list(guard["nsgs"].values()) if "nsgs" in guard
                    else list(self._network.network_security_groups.list_all()))
        except Exception as exc:
            err, unlooked = _first_line(exc)[:_ERR_MAX], []
            if bare:
                nics = ", ".join(t0["nic_short"] for t0 in bare)
                unlooked.append(f"{nics} : carte sans NSG, ses règles non cherchées sur les NSG de l'abonnement "
                                f"(liste illisible : {err}), {unverified}")
            if unplaced:   # INV14: the product's output in English (CONTRIBUTING.md)
                nics = ", ".join(t0["nic_short"] for t0 in unplaced)
                unlooked.append(f"{nics}: original NSG unreadable, its block not looked for on the subscription's "
                                f"NSGs (list unreadable: {err}), {unverified}")
            return unlooked, []
        said: list[str] = []
        off: list[tuple] = []
        for nsg in nsgs:
            n_rg, n_name = _parse_nsg_resource_id(nsg.id)
            k = (n_rg.lower(), n_name.lower())
            for r in (getattr(nsg, "security_rules", None) or []):
                name = _rule_name(r)
                t0 = names.get(name.lower())
                # A block's name: its address's part, then its NIC's (block_names.py, sweep.py reads it alike).
                if t0 is None and blocks and (prefix := vm_block_prefix(name)):
                    t0 = next((t for t in bare + unplaced if name.lower() in {
                        n for b in self._placement_rule_bases(prefix, vm_name, t["nic_short"],
                                                              t["nic_id"]) for n in (b, f"{b}-out")}), None)
                if t0 is None:
                    t0 = older.get(name.lower())
                    if t0 is None and blocks and (prefix := vm_block_prefix(name)):
                        t0 = next((t for t in bare + unplaced if name.lower() in {
                            n for b in self._older_rule_bases(prefix, vm_name, t["nic_short"],
                                                              t["nic_id"]) for n in (b, f"{b}-out")}), None)
                    if t0 is None or k in views[t0["nic_id"]] or skip(k, name):
                        continue
                    if not older_taken(r, n_rg, n_name, t0["nic_id"], t0.get("private_ips"), recorded or {}):
                        said.append(older_left(n_rg, n_name, r, t0["nic_short"], unverified, recorded))
                        continue
                elif k in views[t0["nic_id"]] or skip(k, name):
                    continue
                if "why" not in guard:
                    # The guard reads the listing just made, not a second one (D80's review).
                    # A failure here is left to it: it lists again and says what it can't read.
                    try:
                        why = _turned_guard(self._network, nsgs)
                        guard["nsgs"] = {tuple(x.lower() for x in _parse_nsg_resource_id(n.id)): n for n in nsgs}
                        guard["why"] = why
                    except Exception:
                        pass
                why = _held_by_turned(self._network, guard, n_rg, n_name, name, t0["nic_id"], mates)
                (said.append(why) if why else off.append((n_rg, n_name, name)))
        return said, off
