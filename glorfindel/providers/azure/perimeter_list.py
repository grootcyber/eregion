"""The perimeter of a subnet as one list per NSG, ours (BLK2b3, #1822; docs/design/blocage-groupe.md §8, §16 Q4).

Behind the switch `grouped_names.GROUPED`, off: with it off, a perimeter block writes today's pair per address and
nothing here runs. On (only this lot's tests turn it on), a perimeter block of an address writes it into the NSG's
list — `glorfindel-block-perimeter-<the NSG's fingerprint>` (`-out`), one pair, one number (§6) — its inbound rule's
sources the addresses, its destinations `*`, the outbound rule the reverse.

- **Its holders** (BLK1c redone): an address is in the list while an entry of the state holds it there — a perimeter
  entry (`scoped` False) that names the list, or one whose intention does (`perimeter_on`, noted before the write: a
  promotion lies between the write and the entry). An address leaves only when all its holders let go: a lift with
  another holder left keeps it, said (`perimeter_kept`, M2592). A block file unread: its holders unknown, kept.
- **One lock per NSG** (L27): every rewrite of the list reads the NSG, the state's holders and Azure's list, chooses,
  writes and reads back under the NSG's lock (`OneNsgAtATime`, `response/locks._nsg_lock`: a thread lock and a
  `flock`, between processes). The order: the VM's lock first (the connector's), then one NSG's — never a VM's lock
  under an NSG's.
- **The journal** (L1W redone): each rewrite noted before its PUT in `perimeter_writes.jsonl` — before and after,
  the address added or removed, the holders.
- **The guards**: each member judged again by `blockable_ip` before it is written (BLK2-Q6); an address read in the
  list that no entry holds is kept and said (BLK2-Q3); a list someone turned into an allow is not written over
  (BLK2-Q2: refused at an addition, kept at a lift) but by the reassertion (`putting_back`); off the watch's host,
  an address the state doesn't know refuses (BLK2-Q5); the admission (§10) counts the list once.
"""
from __future__ import annotations

from glorfindel.providers.azure.grouped_block import PriorityRangeFull
from glorfindel.providers.azure.grouped_guards import AwayFromTheWatch, away_words, unknown_in
from glorfindel.providers.azure.grouped_lift import _host, _named, _said_into, Held, judge_foreign, listed
from glorfindel.providers.azure.grouped_limits import admit, liftable
from glorfindel.providers.azure.grouped_names import (FIRST, LAST, block_step, family, is_grouped_name,
                                                     is_perimeter_list, perimeter_base)
from glorfindel.providers.azure.nsg import (_allows_passed_by_its_replacement, _deny_blocks, _deny_slot,
                                           _pair_priorities, _prefixes, _rule_name)
from glorfindel.providers.azure.nsg_lock import OneNsgAtATime
from glorfindel.providers.azure.sdk import _enum_text
from glorfindel.response.block_intent import done_perimeter, is_putting_back, note_perimeter
from glorfindel.response.pair_journal import note_pair_write
from glorfindel.response.policy import _ERR_MAX, _as_address, _first_line, single_host_ip
from glorfindel.response.state import (_BLOCK_STATE_DIR, _load_block_entries, _update_block_entry, active_blocks,
                                       unreadable_states)


class ListTurned(RuntimeError):
    """BLK2-Q2: the NSG's perimeter list turned into an allow by someone — an addition is not written over it (the
    reassertion alone puts it back). Nothing written."""


def list_key(nsg: str, rule: str) -> tuple[str, str]:
    return (str(nsg or "").lower(), str(rule or "").lower())


def holds_in_list(entry: dict, key: tuple[str, str]) -> bool:
    """The entry holds its address in the list `key` (its NSG « rg/name », its inbound name): a perimeter entry that
    names it, or whose intention does (`perimeter_on`) — never once it let go (`perimeter_let`)."""
    if entry.get("perimeter_let"):
        return False
    on = entry.get("perimeter_on")
    if isinstance(on, dict) and list_key(on.get("nsg"), on.get("rule")) == key:
        return True
    return entry.get("scoped") is False and list_key(entry.get("nsg"), entry.get("rule")) == key


def list_holders(key: tuple[str, str]) -> dict[str, list[dict]]:
    """address → the entries (every VM's, read from the state) that hold it in the list `key`."""
    out: dict[str, list[dict]] = {}
    for e in active_blocks():
        if e.get("ip") and holds_in_list(e, key):
            out.setdefault(str(e["ip"]), []).append(e)
    return out


def blocks_unread() -> list[str]:
    """The block files that can't be read: who holds an address is then unknown (SEC3 N-06, as BLK1c)."""
    return [f for f in unreadable_states() if f.startswith(f"{_BLOCK_STATE_DIR.name}/")]


def _whose(entries: list[dict]) -> list[str]:
    return sorted({str(e.get("vm_name") or e.get("state_key") or "?") for e in entries})


def old_perimeter(prev: dict | None, rule: str) -> dict | None:
    """The pair per address a perimeter entry named before its list (`rule`): {"nsg", "rule"}, None for any other —
    or the one it already noted (`perimeter_from`), a migration not over."""
    if not prev:
        return None
    if isinstance(prev.get("perimeter_from"), dict):
        return prev["perimeter_from"]
    old = str(prev.get("rule") or "")
    if (prev.get("scoped") is not False or "/" not in str(prev.get("nsg") or "") or not old
            or old.lower() == rule.lower() or is_perimeter_list(old) or is_grouped_name(old)):
        return None
    return {"nsg": prev["nsg"], "rule": old}


def old_pair_why(pair: dict, names: tuple[str, str], ip: str, half_alone: bool = False) -> str:
    """Why an old perimeter pair is not taken over by the list — "" when each half is a whole deny of `ip` alone
    (r1 F1): a deny, every protocol, every port, `*` on its own side (`_deny_blocks`, the form included), and `ip`
    the only address it lists. One that lists more (a source added, a /24) closes what the list wouldn't: taken
    off, that opens it. `half_alone`: a half gone is the migration's (the retirement judges the one there)."""
    rules = [(pair.get(n), d) for n, d in zip(names, ("inbound", "outbound"))]
    if not half_alone and not all(r is not None for r, _ in rules):
        return "not whole and a deny on Azure"
    for r, d in rules:
        if r is not None and not (_deny_blocks(r, d, ip, None) and listed(r) == {_host(ip)}):
            return f"its form changed by someone: not a whole block of {ip} alone"
    return ""


def closes_more(existing: list, old: list, prio: dict, ours: set[str]) -> str:
    """r1 F2: the list placed before the old pair, an allow of the customer's between them in that direction —
    moved, it would close what that allow lets through: "" when none (the list after it is I4D's, at the delete)."""
    for d, r in zip(("inbound", "outbound"), old):
        g, o = prio[d], getattr(r, "priority", None)
        if isinstance(o, int) and g >= o:
            continue
        if any(_rule_name(x).lower() not in ours and _enum_text(getattr(x, "access", "")) == "allow"
               and _enum_text(getattr(x, "direction", "")) == d
               and (not isinstance(o, int) or not isinstance(x.priority, int) or g < x.priority < o)
               for x in existing):
            return "an allow lies between the list, before it, and the old pair: moved, it would close more"
    return ""


def _only_hosts(r) -> bool:
    """r4 N4: what the migration writes back as members — the attackers' side as the rule reads now (`_named`) —
    is addresses alone: never `*`, `any`, a range or a tag, never an application security group on either side
    (the PUT drops it)."""
    hosts = _named(r)
    return (bool(hosts) and all(_as_address(h) is not None for h in hosts)
            and not any(getattr(r, f"{s}_application_security_groups", None) for s in ("source", "destination")))


def _moved_after_an_allow(r, d: str, prio: dict, existing: list, ours: set) -> bool:
    """r4: the list's rule someone moved after an allow of the customer's in its direction — written again at the
    number `_pair_priorities` gives (a rewrite moves a deny up), it would close what that allow lets through."""
    g, o = prio.get(d), getattr(r, "priority", None)
    return (isinstance(g, int) and isinstance(o, int) and g < o
            and any(_rule_name(x).lower() not in ours and _enum_text(getattr(x, "access", "")) == "allow"
                    and _enum_text(getattr(x, "direction", "")) == d
                    and isinstance(x.priority, int) and g < x.priority < o for x in existing))


def list_form_why(lst: dict, base: str, existing: list, prio: dict) -> str:
    """r3 N3, r4 N4: the migration writes each rule of the list as `_put_grouped` does — its direction, a deny,
    every protocol and port, the addresses Azure holds on its attackers' side, `*` on its other side, at the number
    `_pair_priorities` gives. A rule someone changed on one of them would be put back, a flow closed or opened in
    every mode: "" when each rule there reads as the migration would write it (BLK2b4's `_kept_why`). A rule absent
    is written with the moved address alone (its old pair blocks it); one turned into an allow is refused at the
    write (BLK2-Q2). Its name is the list's; its description, no flow, is not written."""
    from glorfindel.providers.azure.grouped_migrate import _whole_form     # it imports this module
    ours = {base.lower(), f"{base}-out".lower()}
    for name, d, other in ((base, "inbound", "destination"), (f"{base}-out", "outbound", "source")):
        r, side = lst.get(name), set(_prefixes(lst.get(name), other))
        if r is None:
            continue
        if _enum_text(getattr(r, "direction", "")) != d:      # r4 N4: its other side (`*`) read as members
            return "the list's direction turned by someone: the reassertion's to judge"
        if not _whole_form(r) or not side or not side <= {"*", "any"}:
            return "the list's form changed by someone (a protocol, a port or its other side): the reassertion's to judge"
        if not _only_hosts(r):                                 # r4 N4: a wildcard is never a member
            return ("the list holds something else than addresses (a wildcard, a range, a tag or an application "
                    "security group): the reassertion's to judge")
        if _moved_after_an_allow(r, d, prio, existing, ours):
            return "the list's number moved by someone after an allow: put back before it, it would close more"
    return ""


def perimeter_movable(entry: dict) -> bool:
    """A perimeter entry the migration reads (BLK2b4's path, §7): its pair per address to move into the list, or
    taken off once the list holds it (`perimeter_from`); no lift under way."""
    if any(entry.get(k) for k in ("unblocking_at", "unblock_failed", "perimeter_on")):
        return False
    return bool(isinstance(entry.get("perimeter_from"), dict)
                or old_perimeter({**entry, "perimeter_from": None}, "") is not None)


_SAID = (("foreign", "foreign", "read in the perimeter list with no entry of the state, kept (BLK2-Q3: `glorfindel "
                                "unblock` to take it off, `glorfindel block` to adopt it)"),
         ("dropped", "members_dropped", "left out of the perimeter list by the form's guard"),
         ("abandoned", "abandoned", "no longer on Azure and refused by the guard now, not written again (BLK2-Q6)"),
         ("held_elsewhere", "held_elsewhere", "abandoned too for another VM, its entry left to its own path (BLK2-Q6)"),
         ("one_way", "one_way", "refused by the guard now, held by one rule of the list only, kept that way (ISO9)"),
         ("merged", "merged", "read on Azure with no entry of this host's state, written with it (BLK2-Q5)"),
         ("perimeter_from", "perimeter_from", "the pair per address kept beside the list"))


def said_list(out: dict, said: dict, resource_id: str, vm_name: str) -> None:
    """What the list's write kept, left out or moved, on the block's result (and the kept ones on the card)."""
    notes = []
    for k, key, words in _SAID:
        if said.get(k):
            out[key] = list(said[k])
            notes.append(f"{words}: {', '.join(map(str, said[k]))}")
    if said.get("foreign") and resource_id:
        from glorfindel.response.grouped_cards import say_foreign
        say_foreign(resource_id, vm_name, said["foreign"])
    if notes:
        out["note"] = (out.get("note", "") + " " + " ; ".join(notes) + ".").strip()


def _abandon_holders(abandoned: list, holders: dict, key: tuple, me: str, said: dict) -> None:
    """r1 F3, r2 N2: a member of the list abandoned (BLK2-Q6) is every holder's, not only the writer's — each other
    VM's entry said (`held_elsewhere`, its card), never written from here: its state is written under its own VM's
    lock alone, by its own path (its next write of the list abandons it, ISO9's pass says it). Nothing writes the
    member again while the guard refuses it: every write judges it again (`_rejudge`), every block too."""
    from glorfindel.response.grouped_cards import say_abandoned
    me = str(me).rstrip("/").lower()
    for m in abandoned:
        for e in (e for ip, es in holders.items() if _host(ip) == _host(m) for e in es):
            rid, vm = str(e.get("resource_id") or ""), str(e.get("vm_name") or "")
            if rid.rstrip("/").lower() != me and vm.lower() != me:
                said.setdefault("held_elsewhere", []).append(f"{m} ({vm or rid})")
                say_abandoned(rid, vm, str(e["ip"]), f"{key[0]}/{key[1]}/{key[2]}", closed=False)


class PerimeterListMixin:
    """The perimeter list of an NSG (part of AzureConnector)."""

    def _perimeter_list_write(self, nsg_rg: str, nsg_name: str, fam: int, add: str = "", lift: str = "",
                              vm_name: str = "", resource_id: str = "", said: dict | None = None,
                              form_only: bool = False) -> dict:
        """The list written again from its holders, `add` joining, `lift` leaving — under the NSG's lock, the
        caller's. Read first: Azure's list (both rules), the state's holders. Nothing left: the list deleted, never
        written empty. `form_only` (the migration's, r2 N1): what Azure holds in the list now, half by half, plus
        `add` — never the state's members (one Azure lost is the reassertion's to judge, by the VM's mode).
        Returns {"rule", "priority", "members", "existing"}; raises before any write when refused."""
        said = said if said is not None else {"foreign": [], "dropped": []}
        base = perimeter_base(nsg_rg, nsg_name, fam)
        names = (base, f"{base}-out")
        where = f"{nsg_rg}/{nsg_name}"
        existing = list(self._network.security_rules.list(nsg_rg, nsg_name))
        pair, err = self._read_pair(nsg_rg, nsg_name, names)
        if err:
            raise RuntimeError(err)
        turned = [n for n, r in pair.items() if r is not None and _enum_text(getattr(r, "access", "")) != "deny"]
        if turned and not is_putting_back():
            raise ListTurned(f"{where}/{turned[0]}: the perimeter list turned into an allow by someone — "
                             f"{add or lift} is not written over it (BLK2-Q2), nothing is written")
        on_azure = Held(listed(pair[base]), listed(pair[names[1]]))
        holders = list_holders(list_key(where, base))
        if self.grouped_host:                                           # BLK2-Q5: the watch is the authority
            known = {_host(str(e.get("ip") or "")) for e in active_blocks()}
            unknown = set(on_azure) - known - {_host(add), _host(lift), "*", "any", ""}
            if add:
                self._away_said(where, add, unknown, said)
            elif unknown and self.grouped_host == "away":
                raise AwayFromTheWatch(away_words(lift, where, unknown))
        prio = _pair_priorities(existing, base, names[1], FIRST, block_step())
        if form_only:                     # r2 N1: Azure's halves as they are, `add` moved in — never a flow
            if why := list_form_why(pair, base, existing, prio):     # BLK2b4b: judged on the read written from
                raise RuntimeError(f"{where}/{base}: {why}, since it was judged — nothing is written")
            inbound, outbound = (sorted(on_azure.halves[d] | {_host(add)}) for d in ("in", "out"))
            members = sorted(set(inbound) | set(outbound))
        else:
            members = self._list_members(holders, on_azure, add, lift, (nsg_rg.lower(), nsg_name.lower(), base),
                                         vm_name, resource_id, said)
            inbound, outbound = on_azure.side(members, "in"), on_azure.side(members, "out")
        if members and any(n > LAST for n in prio.values()):
            raise PriorityRangeFull(f"priority_range_full: NSG {where}, no free number from {FIRST} to {LAST} for "
                                    f"its perimeter list — nothing is written")
        admit(existing, names, inbound, outbound, [], where,
              liftable([e for es in holders.values() for e in es], members, add))   # §10: the list counted once
        note_pair_write(where, base, before=sorted(on_azure), after=members, added=add or None,
                        removed=lift or None, holders={ip: _whose(es) for ip, es in sorted(holders.items())})
        said["written"] = True
        for name, direction, rows in ((base, "Inbound", inbound), (names[1], "Outbound", outbound)):
            if not rows:
                if pair.get(name) is not None and (e := self._delete_rule(nsg_rg, nsg_name, name)):
                    raise RuntimeError(e)
                continue
            srcs, dsts = (rows, ["*"]) if direction == "Inbound" else (["*"], rows)
            self._put_grouped(nsg_rg, nsg_name, name, direction, prio[direction.lower()], srcs, dsts)
        return {"rule": base, "priority": prio, "members": members, "existing": existing}

    def _list_members(self, holders: dict, on_azure: Held, add: str, lift: str, key: tuple, vm_name: str,
                      resource_id: str, said: dict) -> list[str]:
        """The members a write of the list holds: its holders' addresses but `lift`, `add`, each judged again
        (BLK2-Q6), the ones read on Azure with no entry kept when the guards leave them (BLK2-Q3)."""
        members: list[str] = []
        for ip in sorted(set(holders) - {lift}):
            try:
                members.append(single_host_ip(ip))                      # the form only (§9)
            except ValueError as exc:
                said["dropped"].append(f"{ip} ({_first_line(exc)[:_ERR_MAX]})")
        if add and add not in members:
            members.append(add)
        gone = len(said.get("abandoned") or [])
        members = self._rejudge(members, on_azure, add or lift, key, vm_name, resource_id,
                                said)                                   # BLK2-Q6: judged again before written
        _abandon_holders((said.get("abandoned") or [])[gone:], holders, key, resource_id or vm_name, said)
        kept, refused = judge_foreign(set(on_azure) - {_host(m) for m in members} - {_host(lift)}, [])
        _said_into(said, kept, refused)                                 # BLK2-Q3: kept and said
        return sorted(set(members) | set(kept))

    def _perimeter_list_put(self, ip: str, resource_id: str, vm_name: str, nsg_rg: str, nsg_name: str,
                            held: OneNsgAtATime, threat_port: int | None = None, exposed: dict | None = None,
                            said: dict | None = None) -> dict:
        """`ip` written into the NSG's list: its intention noted first (`perimeter_on`), under the NSG's lock — the
        lock kept by the caller until its entry is saved (`_block_ip_subnet`). Refused before any write: the
        intention taken off (an entry it made with it)."""
        held.take(nsg_rg, nsg_name)
        base = perimeter_base(nsg_rg, nsg_name, family(ip))
        note_perimeter(vm_name, ip, resource_id, f"{nsg_rg}/{nsg_name}", base, threat_port, exposed)
        said = said if said is not None else {"foreign": [], "dropped": []}
        try:
            return self._perimeter_list_write(nsg_rg, nsg_name, family(ip), add=ip, vm_name=vm_name,
                                              resource_id=resource_id, said=said)
        except Exception:
            if not said.get("written"):
                done_perimeter(vm_name, ip, resource_id, written=False)
            raise                       # written in part: the intention stays, the address held (a card more)

    def _lift_perimeter_list(self, entry: dict, ip: str, resource_id: str, vm_name: str, deleted: list,
                             failed: list, said: dict) -> str:
        """`ip` out of the list its entry holds it in, once no other entry holds it (M2592): "lifted", "kept"
        (another holder, said in `said["perimeter_kept"]`), or "failed" (said in `failed`). Under the NSG's lock,
        the holders read there."""
        on = entry.get("perimeter_on") if isinstance(entry.get("perimeter_on"), dict) else None
        nsg, rule = (on["nsg"], on["rule"]) if on else (entry.get("nsg", ""), entry.get("rule", ""))
        if "/" not in str(nsg) or not rule:
            return "lifted"
        nsg_rg, nsg_name = str(nsg).split("/", 1)
        key = list_key(nsg, rule)
        me = str(entry.get("resource_id") or resource_id).rstrip("/").lower()
        with OneNsgAtATime() as held:
            try:
                held.take(nsg_rg, nsg_name)
            except TimeoutError as exc:
                failed.append(f"{nsg}/{rule}: {_first_line(exc)[:_ERR_MAX]}")
                return "failed"
            others = [e for e in list_holders(key).get(ip, [])
                      if str(e.get("resource_id") or "").rstrip("/").lower() != me]
            unread = blocks_unread()
            if others or unread:
                why = (f"held by {', '.join(_whose(others))}" if others else
                       f"a block file can't be read ({unread[0]}): its holders unknown")
                said.setdefault("perimeter_kept", []).append(f"{nsg}/{rule}: {ip} kept in the list, {why}")
                return "kept"
            try:
                self._perimeter_list_write(nsg_rg, nsg_name, family(ip), lift=ip, vm_name=vm_name,
                                           resource_id=resource_id, said=said)
            except Exception as exc:
                failed.append(f"{nsg}/{rule}: {_first_line(exc)[:_ERR_MAX]} — {ip} stays in the list")
                return "failed"
            _update_block_entry(resource_id or vm_name, ip, perimeter_let=True)   # let go, under the lock
        deleted.append(rule)
        return "lifted"

    def _lift_perimeter(self, entry: dict, ip: str, resource_id: str, vm_name: str, deleted: list, failed: list,
                        said: dict) -> tuple[set, tuple[str, str, str] | None]:
        """An unblock's step for the lists (BLK2b3): `ip` lifted from the list its entry holds it in (or its
        intention names); the pairs done that way ((rg, NSG, rule)); the pair per address it took over
        (`perimeter_from`) to take off by its name — None while another entry names it (said, kept)."""
        done: set = set()
        on = entry.get("perimeter_on")
        if is_perimeter_list(str(entry.get("rule") or "")) or isinstance(on, dict):
            self._lift_perimeter_list(entry, ip, resource_id, vm_name, deleted, failed, said)
            if "/" in str(entry.get("nsg") or "") and is_perimeter_list(str(entry.get("rule") or "")):
                done.add((*str(entry["nsg"]).split("/", 1), str(entry["rule"])))
        old = entry.get("perimeter_from")
        if not isinstance(old, dict) or "/" not in str(old.get("nsg") or "") or not old.get("rule"):
            return done, None
        me = str(entry.get("resource_id") or resource_id).rstrip("/").lower()
        others = [x for x in active_blocks() if x.get("ip") == ip and x.get("scoped") is False
                  and str(x.get("resource_id") or "").rstrip("/").lower() != me
                  and list_key(x.get("nsg"), x.get("rule")) == list_key(old["nsg"], old["rule"])]
        if others:
            said.setdefault("perimeter_kept", []).append(
                f'{old["nsg"]}/{old["rule"]}: kept, named by {", ".join(_whose(others))}')
            return done, None
        return done, (*str(old["nsg"]).split("/", 1), str(old["rule"]))

    def _perimeter_list_saved(self, prev: dict | None, ip: str, resource_id: str, vm_name: str, nsg: str, rule: str,
                              held: OneNsgAtATime, said: dict) -> None:
        """The entry saved under the list's lock: a pair per address it named before noted (`perimeter_from`), its
        intention off; then, the lock let go, that pair taken off once proven (`_retire_old_perimeter`)."""
        old = old_perimeter(prev, rule)
        if old:
            _update_block_entry(resource_id or vm_name, ip, perimeter_from=old)   # persisted before any removal
        done_perimeter(vm_name, ip, resource_id)
        held.release()
        if not old:
            return
        try:
            why = self._retire_old_perimeter(ip, resource_id, vm_name)
        except Exception as exc:              # the block stands: the old pair stays, the next pass takes it off
            why = f'{old["nsg"]}/{old["rule"]} kept: {_first_line(exc)[:_ERR_MAX]}'
        if why:
            said.setdefault("perimeter_from", []).append(why)

    def _retire_old_perimeter(self, ip: str, resource_id: str, vm_name: str) -> str:
        """The pair per address the entry's `perimeter_from` names, taken off now that the list holds `ip` — I4D
        judged against the list's numbers, never while another entry names it, a rule someone turned left (I4B),
        nor one that covers more than `ip` (r1 F1), nor, away from the watch, one holding an address this host's
        state doesn't know (r1 F4). "" once off (the mark off with it); else why it stays, said."""
        e = next((x for x in _load_block_entries(resource_id or vm_name) if x.get("ip") == ip), None) or {}
        old = e.get("perimeter_from")
        if not isinstance(old, dict) or "/" not in str(old.get("nsg") or "") or not old.get("rule"):
            return ""
        rg, nsg = str(old["nsg"]).split("/", 1)
        names = (str(old["rule"]), f'{old["rule"]}-out')
        where = f'{old["nsg"]}/{names[0]}'
        me = str(resource_id).rstrip("/").lower()
        with OneNsgAtATime() as held:
            held.take(rg, nsg)
            others = [x for x in active_blocks() if x.get("ip") == ip and x.get("scoped") is False
                      and str(x.get("resource_id") or "").rstrip("/").lower() != me
                      and list_key(x.get("nsg"), x.get("rule")) == list_key(old["nsg"], names[0])]
            if others or blocks_unread():
                return (f"{where} kept: still named by {', '.join(_whose(others))} — its own migration takes it over"
                        if others else f"{where} kept: a block file can't be read, its holders unknown")
            pair, err = self._read_pair(rg, nsg, names)
            if err:
                return f"{where} kept: {err}"
            if any(r is not None and _enum_text(getattr(r, "access", "")) != "deny" for r in pair.values()):
                return f"{where} kept: turned into an allow by someone (I4B)"
            unknown = unknown_in([r for r in pair.values() if r is not None], names,
                                 {_host(str(x.get("ip") or "")) for x in active_blocks()}, ip)
            if unknown and self.grouped_host == "away":                 # r1 F4: BLK2-Q5, as at any removal
                return f"{where} kept: {away_words(ip, old['nsg'], unknown)}"
            if why := old_pair_why(pair, names, ip, half_alone=True):  # r1 F1: never one that covers more
                return f"{where} kept: {why}"
            if any(r is not None for r in pair.values()):
                existing = list(self._network.security_rules.list(rg, nsg))
                by_name = {_rule_name(r).lower(): r for r in existing}
                base = str(e.get("rule") or "")
                lst = {d: by_name.get(n.lower()) for d, n in (("inbound", base), ("outbound", f"{base}-out"))}
                if (list_key(e.get("nsg"), "") != list_key(old["nsg"], "")
                        or not all(lst[d] is not None and _deny_blocks(lst[d], d, ip, None) for d in lst)):
                    return f"{where} kept: the list on its NSG doesn't read back as a block of {ip}"
                prio = {d: _deny_slot(lst[d], d) for d in lst}
                passed = sorted({a for r in pair.values() if r is not None
                                 for a in _allows_passed_by_its_replacement(existing, r, prio, [])})
                if passed:
                    return f"{where} kept: an allow lies between it and the list ({', '.join(passed)}, I4D)"
                if errs := [x for n in names if (x := self._delete_rule(rg, nsg, n))]:
                    return f"{where} kept: {errs[0]}"
            _update_block_entry(resource_id or vm_name, ip, perimeter_from=None)
        return ""

    def _migrate_perimeter(self, e: dict, vm_name: str, resource_id: str, out: dict) -> None:
        """BLK2-Q1 for a perimeter: its pair per address moved into the NSG's list — the old pair read whole, a
        deny of `ip` alone (r1 F1), no allow of the customer's between the list's number and it (r1 F2), the list
        written and read back, the entry persisted naming the list (`perimeter_from` the old pair),
        and only then the old pair taken off (`_retire_old_perimeter`). The form only: no address added nor lifted."""
        ip, said = e["ip"], {"foreign": [], "dropped": []}
        old = old_perimeter({**e, "perimeter_from": None}, "") if not isinstance(e.get("perimeter_from"), dict) else None
        if old:
            rg, nsg = str(old["nsg"]).split("/", 1)
            names = (str(old["rule"]), f'{old["rule"]}-out')
            with OneNsgAtATime() as held:
                held.take(rg, nsg)
                pair, err = self._read_pair(rg, nsg, names)
                if err:
                    raise RuntimeError(err)
                base = perimeter_base(rg, nsg, family(ip))
                existing = list(self._network.security_rules.list(rg, nsg))
                prio = _pair_priorities(existing, base, f"{base}-out", FIRST, block_step())
                why = old_pair_why(pair, names, ip) or closes_more(       # r1 F1, F2: the form only, never more
                    existing, [pair[n] for n in names], prio, {n.lower() for n in (*names, base, f"{base}-out")})
                if not why:              # r3 N3, r4 N4: the list read too — the migration never puts it back
                    lst, err = self._read_pair(rg, nsg, (base, f"{base}-out"))
                    if err:
                        raise RuntimeError(err)
                    why = list_form_why(lst, base, existing, prio)
                if why:
                    out["kept"].append(f"{ip} {old['nsg']}/{names[0]}: {why} — left as it is, nothing written")
                    return
                note_perimeter(vm_name, ip, resource_id, old["nsg"], base)
                try:
                    self._perimeter_list_write(rg, nsg, family(ip), add=ip, vm_name=vm_name,
                                               resource_id=resource_id, said=said, form_only=True)   # r2 N1
                except Exception:
                    if not said.get("written"):          # written in part: the intention holds the address
                        done_perimeter(vm_name, ip, resource_id, written=False)
                    raise
                _update_block_entry(resource_id or vm_name, ip, rule=base, perimeter_from=old)
                done_perimeter(vm_name, ip, resource_id)
        why = self._retire_old_perimeter(ip, resource_id, vm_name)
        (out["kept"] if why else out["migrated"]).append(why or f"{ip} {e.get('nsg')}: into the perimeter list")
