"""unblock_ip, including behind the quarantine (moved from actions.py, A1;
verify_block_ip in verify_block.py since I4B).
"""
from __future__ import annotations

from glorfindel.providers.azure.away import entry_placements
from glorfindel.providers.azure.grouped_names import grouped_mark, is_grouped_name
from glorfindel.providers.azure.nsg import (
    _ip_scoped,
    _nic_mark,
    _nic_owns,
    _rule_name,
)
from glorfindel.providers.azure.older_names import older_judge, older_left, older_undo_refusal, recorded_names
from glorfindel.providers.azure.sdk import _is_not_found
from glorfindel.providers.azure.turned import _aims_elsewhere, _held_by_turned
from glorfindel.providers.azure.turned import KeptLine
from glorfindel.response.ids import _parse_nsg_resource_id, _parse_vm_resource_id
from glorfindel.response.policy import _ERR_MAX, _as_address, _first_line
from glorfindel.response.state import (
    _clear_block_state,
    _load_block_entries,
    _load_isolation_state,
    _update_block_entry,
)

# What a rule under an older name left in place adds, on every path of the unblock: one text.
_UNVERIFIED = "déblocage non vérifié"


def _entry_ip(entries: list[dict], ip: str) -> str:
    """The address an unblock works on: the entry's own text when one names the same address (an IPv4
    written as IPv6, an IPv6 in capitals), else the address as the block writes it — `ip` as it is when it
    is no address."""
    addr = _as_address(ip)
    if addr is None:
        return ip
    return next((e["ip"] for e in entries if isinstance(e.get("ip"), str) and _as_address(e["ip"]) == addr),
                str(addr))


def _placement_key(p: dict) -> tuple[str, str, str]:
    """A block placement's (resource group, NSG, rule), case-insensitive as ARM names are."""
    return (str(p.get("nsg_rg", "")).lower(), str(p.get("nsg_name", "")).lower(), str(p.get("rule", "")).lower())


def _mirror_nic(entry: dict) -> str:
    """The NIC of an entry's grouped mirror (`nsg`/`rule`): that of a placement whose NIC bears the mark the mirror's
    name ends with — an entry names no NIC of its own —, "" when none does (nothing to guard by)."""
    mark = grouped_mark(str(entry.get("rule") or ""))
    return next((str(p["nic_id"]) for p in entry.get("placements") or [] if isinstance(p, dict) and p.get("nic_id")
                 and _nic_mark(str(p["nic_id"])) == mark), "")


def _said_foreign(said: dict, resource_id: str = "", vm_name: str = "") -> dict:
    """What a grouped pair's lift kept or left out that no entry names (BLK2-Q3), said — the kept ones on their
    card too, with both gestures (BLK2b2) —, and the members it abandoned, refused now (BLK2-Q6, their card
    written by `_abandon`); nothing else adds."""
    if said["foreign"] and resource_id:
        from glorfindel.response.grouped_cards import say_foreign
        say_foreign(resource_id, vm_name, said["foreign"])
    return {**({"foreign": said["foreign"]} if said["foreign"] else {}),
            **({"members_dropped": said["dropped"]} if said["dropped"] else {}),
            **({"abandoned": said["abandoned"]} if said.get("abandoned") else {}),
            **({"perimeter_kept": said["perimeter_kept"]} if said.get("perimeter_kept") else {})}   # BLK2b3


class _KeptGuard(dict):
    """I4B's cache for one unblock (`_held_by_turned`: the subscription's NSGs listed once), noting each rule its
    guard keeps on purpose (ISO26, R-C08): its reason is given only once the NSGs and the NICs read — a list
    that can't be read keeps a rule too, but that is a failure, never noted here. Nothing else changes: the
    guard asks the same, answers the same."""

    def __init__(self):
        super().__init__()
        self.noted: list[tuple[str, str, str]] = []      # (rg/NSG, rule, the guard's reason)

    def __getitem__(self, k):
        found = super().__getitem__(k)
        if k != "why":
            return found

        def why(nsg, rule, *a, **kw):
            said = found(nsg, rule, *a, **kw)
            if said:
                rg, name = _parse_nsg_resource_id(nsg.id)
                self.noted.append((f"{rg}/{name}", getattr(rule, "name", "") or "", said))
            return said
        return why

    def kept(self, failed: list[str]) -> list[dict]:
        """Each line of `failed` that says a rule kept on purpose, once: its NSG, its name, why (the guard's
        reason before its advice: the advice is the caller's to give) and that line (`said`). The live VM's,
        noted here; a gone VM's, carried by its line (`KeptLine`, gone.py)."""
        out: dict[str, dict] = {}
        for nsg, rule, reason in self.noted:
            said = next((f for f in failed
                         if f.lower().startswith(f"{nsg}/{rule} ".lower()) and f.endswith(reason)), None)
            if said is not None:
                out.setdefault(str(said), {"nsg": nsg, "rule": rule, "why": reason.rsplit(" — ", 1)[0],
                                           "said": str(said)})
        for f in failed:
            if isinstance(f, KeptLine):
                out.setdefault(str(f), {"nsg": f.nsg, "rule": f.rule, "why": f.reason.rsplit(" — ", 1)[0],
                                        "said": str(f)})
        return list(out.values())


class UnblockMixin:
    """Lifting IP blocks (part of AzureConnector)."""

    def unblock_ip(self, ip: str, resource_id: str) -> dict:
        """Remove every rule of a block. Delete failures are reported, not swallowed: a
        rule that could not be removed still blocks the IP, so its entry stays in state
        and the status is `unblock_partial`."""
        if self.dry_run:
            return {"status": "dry_run", "action": "unblock_ip", "ip": ip}
        if not ip:
            raise ValueError("unblock_ip: no IP address provided")

        self._guard_write("unblock_ip")
        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        # SEC2c (the review of SEC2b): `::ffff:a.b.c.d` finds the entry noted under its IPv4 — the address
        # read as the block wrote it (`_as_address`), never refused as `blockable_ip` would: an unblock
        # lifts a block of an address protected since (the client's network declared after it).
        ip = _entry_ip(_load_block_entries(resource_id), ip)
        entry = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), None)
        if entry:
            # Intent first (see release_isolation): an unblock cut off midway is not a
            # block "removed outside Glorfindel" for the reassertion to put back.
            from datetime import datetime, timezone
            _update_block_entry(resource_id, ip, unblocking_at=datetime.now(timezone.utc).isoformat())
        deleted: list[str] = []
        failed: list[str] = []
        # I4B: a rule of ours that, taken off, would change another VM's flows stays, said
        # (_held_by_turned) — one turned into an allow that opens the VM given an old
        # address, a deny that holds back such a rule. The NSGs listed once; each rule it keeps
        # noted (ISO26: `kept` in the result, the lift by expiry tells it from a failure).
        guard = _KeptGuard()
        mates = [x.get("nic_id", "") for x in (entry or {}).get("placements", [])]
        gone: set = set()          # the placements whose two rules are off Azure now (U7D)

        said: dict = {"foreign": [], "dropped": []}   # BLK2-Q3: what a grouped pair holds that no entry names
        placed = recorded_names(_load_isolation_state(resource_id) or {}, _load_block_entries(resource_id),
                                resource_id)

        def _del(p_rg: str, p_name: str, rule: str, nic_id: str = "") -> bool:
            done = True
            # An older name (SEC-H): undone by its name only when still the placement's, else said.
            said = {nm: why for nm in (rule, f"{rule}-out")
                    if (why := older_undo_refusal(self._network, p_rg, p_name, nm, nic_id,
                                                  nic_id.rstrip("/").rsplit("/", 1)[-1] or vm_name, placed,
                                                  _UNVERIFIED))}
            for nm in (rule, f"{rule}-out"):
                err = (_held_by_turned(self._network, guard, p_rg, p_name, nm, nic_id, mates)
                       or self._delete_rule(p_rg, p_name, nm)) if nm not in said else said[nm]
                if err:
                    failed.extend([err] if err not in failed else [])
                    done = False
                else:
                    deleted.append(nm)
            return done

        # 1) Every per-NIC placement recorded at block time (multi-NIC VM block).
        for p in (entry or {}).get("placements", []):
            if (self._lift_grouped(p, ip, resource_id, guard, mates, failed, deleted, said) if p.get("grouped")
                    else _del(p["nsg_rg"], p["nsg_name"], p["rule"], p.get("nic_id", ""))):
                gone.add(_placement_key(p))          # BLK2b1: a grouped pair rewritten without `ip` (§2)

        # BLK2b3: the NSG's perimeter list, rewritten without `ip` once no other entry holds it (M2592) — its
        # intention alone too (`perimeter_on`); the pair per address it took over, off once no other entry names it.
        listed, old = self._lift_perimeter(entry, ip, resource_id, vm_name, deleted, failed, said) if entry else (
            set(), None)
        if old:
            _del(*old)

        # 2) The recorded single rule (perimeter / legacy entry). A VM-scoped entry also
        # mirrors its first placement in nsg/rule: skip it then (deleted in step 1 — the
        # bench run listed every rule twice).
        if entry and entry.get("nsg") and entry.get("rule"):
            r_rg, r_name = entry["nsg"].split("/", 1)
            done = {(p["nsg_rg"], p["nsg_name"], p["rule"]) for p in entry.get("placements", [])} | listed
            if is_grouped_name(entry["rule"]):   # BLK2b1: a grouped pair by its content, never by its name
                if (r_rg, r_name, entry["rule"]) not in done:
                    self._lift_grouped({"nsg_rg": r_rg, "nsg_name": r_name, "rule": entry["rule"],
                                        "nic_id": _mirror_nic(entry)}, ip, resource_id, guard, mates, failed, deleted,
                                       said)          # its NIC known: never a pair now another VM's (M2590)
                done.add((r_rg, r_name, entry["rule"]))
            if (r_rg, r_name, entry["rule"]) not in done:
                _del(r_rg, r_name, entry["rule"])

        # 3) Then every NIC, state or not: a crash between Azure and the state file left
        # rules no entry knows — and the legacy lookup (primary NIC, old names) counted
        # a delete of a rule that wasn't there as done, so `unblocked` was said while
        # the rules stayed (L24, blocks in the invariant machine).
        s_deleted, s_failed = self._sweep_block(rg, vm_name, ip, resource_id, guard, mates)
        deleted += [d for d in s_deleted if d not in deleted]
        failed += [f for f in s_failed if f not in failed]

        if failed:
            # Keep the entry: the rules that are still there keep blocking the IP, and a
            # retry of unblock / reset must still find them. Not the placements whose two
            # rules this unblock took off (U7D): kept, a block written whole since merged
            # them back in, and their absence read as a disappearance — a false card, put
            # back outside human_only.
            now = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), None) or {}
            kept = [p for p in now.get("placements") or [] if _placement_key(p) not in gone]
            _update_block_entry(resource_id, ip, unblock_failed=failed,
                                **({"placements": kept} if gone and now.get("placements") else {}))
            return {
                "status": "unblock_partial", "ip": ip,
                "deleted_rules": deleted, "failed": failed,
                # ISO26: the lines of `failed` the guard keeps on purpose (I4B, I5Q), each with its rule, its
                # NSG and why — the others are failures. Read by the lift by expiry, the queue.
                "kept": guard.kept(failed), **_said_foreign(said, resource_id, vm_name),
            }
        _clear_block_state(resource_id, ip)
        return {
            "status": "unblocked" if deleted or said.get("perimeter_kept") else "not_found",
            "ip": ip,
            "deleted_rules": deleted, **_said_foreign(said, resource_id, vm_name),
        }

    def lift_unreadable(self, ip: str, resource_id: str) -> str:
        """BLK1c (#1623): what a lift by Glorfindel alone (glorfindel/internet_lift.py) can't read before it
        deletes — the VM (its NICs), the NSG of a subnet, the original NSG of a NIC in quarantine, the rules of
        any NSG the block lies on (the entry's, the NICs' views, where the entry places a NIC off its views):
        "" when everything reads. `unblock_ip` deletes the entry's rules by name before it reads the NICs, then
        says `unblock_partial` on what it could not read — rules gone while what remains can't be seen: the
        lift by expiry asks here first and is held, its rules all kept, while anything can't be read. Read only,
        never a write; a VM gone (404) reads as gone (the unblock's `_gone_vm_blocks`)."""
        if self.dry_run:
            return ""
        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        ip = _entry_ip(_load_block_entries(resource_id), ip)
        entry = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), None) or {}
        nsgs = {(p["nsg_rg"], p["nsg_name"]) for p in entry.get("placements") or []
                if isinstance(p, dict) and p.get("nsg_rg") and p.get("nsg_name")}
        if entry.get("nsg") and "/" in str(entry["nsg"]):
            nsgs.add(tuple(str(entry["nsg"]).split("/", 1)))
        try:
            targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
        except Exception as exc:
            if not _is_not_found(exc):
                return f"VM {vm_name} unreadable ({_first_line(exc)[:_ERR_MAX]})"
            targets = []
        off_views = self._entry_nsgs_away(targets, ip, resource_id)
        for t0 in targets:
            if t0.get("subnet_unreadable"):
                return f"the NSG of {t0['nic_short']}'s subnet unreadable"
            try:
                first_nsg = self._original_away(t0, rg)
            except Exception as exc:
                return f"the original NSG of {t0['nic_short']} unknown ({_first_line(exc)[:_ERR_MAX]})"
            if first_nsg:
                nsgs.add(_parse_nsg_resource_id(first_nsg))
            nsgs |= {(v["nsg_rg"], v["nsg_name"]) for v in [*self._nic_nsg_views(t0),
                                                            *off_views.get(t0["nic_id"].rstrip("/").lower(), [])]}
        cache: dict = {}
        for n_rg, n_name in sorted({(a.lower(), b.lower()): (a, b) for a, b in nsgs}.values()):
            if self._list_rules(cache, n_rg, n_name) is None:
                return f"NSG {n_rg}/{n_name} unreadable"
        return ""

    def _block_names_for_target(self, ip: str, vm_name: str, t: dict) -> set[str]:
        """Every rule name a VM-scoped block of `ip` can have left on this NIC's NSG:
        per-NIC (current, before the NIC hash), legacy VM-suffixed, and the plain name
        only on an NSG that governs this VM alone (on a shared one it is a perimeter
        block, an operator's decision covering every VM)."""
        prefix = self._block_rule_prefix(ip)
        bases = [*self._placement_rule_bases(prefix, vm_name, t["nic_short"], t["nic_id"]),
                 *self._older_rule_bases(prefix, vm_name, t["nic_short"], t["nic_id"]),
                 self._legacy_rule_base(prefix, vm_name, t["nic_short"], t["nic_id"]),
                 self._block_rule_name(ip, vm_name, "subnet")]
        if not _ip_scoped(t):
            bases.append(prefix)
        return {n.lower() for b in bases for n in (b, f"{b}-out")}

    def _sweep_block(self, rg: str, vm_name: str, ip: str, resource_id: str = "",
                     guard: dict | None = None, named=()) -> tuple[list[str], list[str]]:
        """(deleted, failed): the block rules of `ip` still on any NSG of this VM's NICs —
        named for it and applying to the NIC's addresses. Only rules that existed are
        counted as deleted; an unreadable NIC or rule list is a failure. The VM gone:
        _gone_vm_blocks. One aimed elsewhere than the VM's addresses asks the guard first
        (I4B, `guard`: its cache). `named`: the NICs the block's entry places."""
        try:
            targets = self._get_vm_nic_targets(rg, vm_name, allow_no_nsg=True)
        except Exception as exc:
            if _is_not_found(exc):
                return self._gone_vm_blocks(resource_id, vm_name, ip)
            return [], [f"cartes de {vm_name} illisibles, déblocage non vérifié : {_first_line(exc)[:_ERR_MAX]}"]
        deleted: list[str] = []
        failed: list[str] = []
        cache: dict = {}
        guard = {} if guard is None else guard
        own_ips = [a for t0 in targets for a in t0.get("private_ips") or []]
        mates = [t0["nic_id"] for t0 in targets]
        unplaced: list[str] = []
        seen: set = set()
        known = {n.rstrip("/").lower() for n in named if n}
        recorded = recorded_names(_load_isolation_state(resource_id) or {}, _load_block_entries(resource_id),
                                  resource_id) if resource_id else {}
        away = self._entry_nsgs_away(targets, ip, resource_id)
        for t0 in targets:
            if t0.get("subnet_unreadable"):
                failed.append(f'{t0["nic_short"]} : NSG du subnet illisible, déblocage non vérifié')
            views = self._nic_nsg_views(t0)
            # RET1 (#2132): `failed` handed down — a bare NIC's tag read in the VM's group alone, the config unreadable,
            # said there once (`unblock_partial`), never an `unblocked` on a read that did not happen.
            try:
                original = self._original_away(t0, rg, failed)
            except Exception as exc:
                failed.append(f'{t0["nic_short"]} : NSG d\'origine inconnu, déblocage non vérifié '
                              f"({_first_line(exc)[:_ERR_MAX]})")
                original = None
                # INV12 (#2007): its block lies on the NSG it carried, unknown — another NIC's of the VM even, read
                # here for that NIC's names alone: the rule stayed there unsaid. Looked for by its hash, as a bare one.
                if t0["nic_id"].rstrip("/").lower() not in known:
                    unplaced.append({**t0, "resource_id": resource_id})
            else:
                # N1224b (#2198): placed by the entry or not — it says what was written since it was, not before: the
                # state lost between two blocks, the NIC's subnet given another NSG, the older pair is in no entry.
                if original is None and not t0.get("own_nsg_id"):
                    unplaced.append({**t0, "resource_id": resource_id})
            if original:
                o_rg, o_name = _parse_nsg_resource_id(original)
                views = views + [{**t0, "nsg_rg": o_rg, "nsg_name": o_name, "scope": "nic", "ip_scoped": True}]
            # Where the entry places the NIC off its views (INV1), each NSG read once: the original NSG of a NIC in
            # quarantine is both — read twice, its rule taken off twice, a 429 at the second said `unblock_partial`.
            looked = {(v["nsg_rg"].lower(), v["nsg_name"].lower()) for v in views}
            views = views + [v for v in away.get(t0["nic_id"].rstrip("/").lower(), [])
                             if (v["nsg_rg"].lower(), v["nsg_name"].lower()) not in looked]
            for t in views:
                rules = self._list_rules(cache, t["nsg_rg"], t["nsg_name"])
                if rules is None:
                    failed.append(f'{t["nsg_rg"]}/{t["nsg_name"]} : règles illisibles, déblocage non vérifié')
                    continue
                names = self._block_names_for_target(ip, vm_name, t)
                hashed = {n for b in self._placement_rule_bases(self._block_rule_prefix(ip), vm_name,
                                                                t["nic_short"], t["nic_id"]) for n in (b, f"{b}-out")}
                # An earlier version's names (SEC-H): taken only when proven (older_names.older_taken).
                older = {n.lower() for b in self._older_rule_bases(self._block_rule_prefix(ip), vm_name,
                                                                   t["nic_short"], t["nic_id"])
                         for n in (b, f"{b}-out")} - hashed
                judge = older_judge(t["nsg_rg"], t["nsg_name"], t["nic_id"], t.get("private_ips"), recorded)
                # BLK2b1: by its content, a pair whole, never a name, a half
                took, held = self._sweep_grouped(t, {**t0, "resource_id": resource_id}, rules, ip, guard, mates)
                deleted += took
                failed += [w for w in held if w not in failed]
                for r in rules:
                    name = _rule_name(r)
                    if self._grouped_of(t0, name):
                        continue
                    mine = _nic_owns(r, hashed, names, t.get("private_ips") or None, older, judge)
                    if not mine and name.lower() in older:
                        seen.add((t["nsg_rg"].lower(), t["nsg_name"].lower(), name.lower()))     # said once
                        failed.append(older_left(t["nsg_rg"], t["nsg_name"], r, t["nic_short"],
                                                 _UNVERIFIED, recorded))
                        continue
                    if mine:
                        seen.add((t["nsg_rg"].lower(), t["nsg_name"].lower(), name.lower()))
                        err = (_aims_elsewhere(r, own_ips) and _held_by_turned(
                            self._network, guard, t["nsg_rg"], t["nsg_name"], name, t0["nic_id"], mates)
                               or self._delete_rule(t["nsg_rg"], t["nsg_name"], name))
                        (failed if err else deleted).append(err or name)
                failed += self._unattributable_plain_block(ip, t, rules)
        if unplaced:
            failed += [f for f in self._unplaced_blocks(vm_name, ip, unplaced, seen, guard, mates, deleted, recorded)
                       if f not in failed]
        return deleted, failed

    def _entry_nsgs_away(self, targets: list[dict], ip: str, resource_id: str) -> dict[str, list[dict]]:
        """INV1 (#1459): each NIC seen from an NSG its block's entry places it on that it no longer carries —
        the customer took that NSG off its subnet, or put another in its place —, as `reset` looks there
        (REL068, sweep.py). The unblock went there for the entry's recorded names only (its step 1): a rule
        of the NIC's under its other name there — its first, turned into an allow by someone and kept at an
        earlier lift (I7c), the block written again under its second (I4B) — stayed, and `unblocked` was said
        (the CI of #1455, 01/12). NIC id (lowercase) → its views there, read as an NSG shared with other
        VMs: its hash, or an older name aimed at its addresses."""
        if not resource_id:
            return {}
        placed = entry_placements([e for e in _load_block_entries(resource_id) if e.get("ip") == ip], targets)
        if not placed:
            return {}
        out: dict[str, list[dict]] = {}
        for v in self._out_of_sight_views(targets, {"placements": placed}):
            out.setdefault(v["nic_id"].rstrip("/").lower(), []).append(v)
        return out
