"""The grouped pair's list, its lift, its sweep and its reset (BLK2b1, #1822 — its first review and Codex's).

docs/design/blocage-groupe.md, §2, §14, §16 (BLK2-Q2, BLK2-Q3). Every removal of ours on a grouped pair reads
both its rules first, whole, before any write — never a half alone:
- a rule someone turned into an allow keeps the pair whole, said as a rule kept on purpose (`kept`, I4B,
  BLK2-Q2), on the lift's every path — the last address out included;
- the list written again is the state's members, plus each address read on Azure in the pair that no entry
  names and that the guards leave (one host, never one of the NIC's own, never a protected one: SEC2) — kept
  and said (`foreign`, BLK2-Q3); one the guards refuse is not written again, said. Nothing left: the pair
  deleted, never written empty;
- a rule unreadable: nothing written, `unblock_partial`;
- the sweep (the unblock's step 3, rules no entry knows) judges the pair the address is read in: I4B on both
  rules first, the addresses read as hosts (`A/32` is A), a half missing — nothing written, `unblock_partial`,
  never `unblocked`;
- the reset keeps a pair that aims past the VM's own addresses (another NIC may hold them now), or that
  another VM's entry places — never the mark alone as the proof.
"""
from __future__ import annotations

import ipaddress

from glorfindel.providers.azure.nsg import _prefixes, _rule_name
from glorfindel.providers.azure.sdk import _enum_text, _is_not_found
from glorfindel.providers.azure.turned import _held_by_turned, _side_values
from glorfindel.providers.azure.unblock import _placement_key
from glorfindel.response.block_intent import placing_names
from glorfindel.response.policy import _ERR_MAX, _as_address, _first_line, blockable_ip, single_host_ip
from glorfindel.response.state import _load_block_entries, active_blocks

_TURNED = "turned into an allow by someone"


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
            dropped.append(f"{ip} (an address of the NIC)")
            continue
        out.append(addr)
    if add and add not in out:
        out.append(add)
    return sorted(set(out)), dropped


def _host(value: str) -> str:
    """An address read in a rule as the host it names: `A/32` and `A/128` are A, an IPv4 written as IPv6 that
    IPv4; anything else as it is, lowercase."""
    v = (value or "").strip().lower()
    if "/" in v:
        try:
            net = ipaddress.ip_network(v, strict=False)
        except ValueError:
            return v
        if net.num_addresses != 1:
            return v
        v = str(net.network_address)
    addr = _as_address(v)
    return str(addr) if addr is not None else v


def _inbound_half(rule) -> bool:
    return _enum_text(getattr(rule, "direction", "")) == "inbound"


def listed(rule) -> set[str]:
    """The addresses a deny of the pair lists — its source inbound, its destination outbound —, as hosts. An
    allow (turned by someone) lists none: its addresses are let through, never taken in."""
    if rule is None or _enum_text(getattr(rule, "access", "")) != "deny":
        return set()
    return _named(rule)


class Held(set):
    """What Azure holds in a grouped pair: the union of its denies, as one set, each direction kept (C3, BLK2b4).
    `_rejudge` notes in `one_way` a member refused by the guard now that one half alone still holds: written
    again on that half only (`side`), its entry kept (ISO9) — never extended to the other direction."""

    def __init__(self, inbound=(), outbound=()):
        super().__init__(set(inbound) | set(outbound))
        self.halves = {"in": set(inbound), "out": set(outbound)}
        self.one_way: dict[str, str] = {}

    def side(self, members, direction: str) -> list[str]:
        """The members a rule of `direction` ("in", "out") lists: each but the ones held the other way only."""
        return [m for m in members if self.one_way.get(m, direction) == direction]


def _named(rule) -> set[str]:
    """The addresses a rule of the pair names on its attackers' side, whatever its access, as hosts."""
    return {_host(v) for v in _prefixes(rule, "source" if _inbound_half(rule) else "destination")}


def judge_foreign(hosts, nic_ips) -> tuple[list[str], list[str]]:
    """BLK2-Q3, option 1: the addresses read in a grouped pair that no entry of the state names — kept when the
    guards leave them (one host, never one of the NIC's own, never a protected one: SEC2), else not written
    again. (kept, refused — each with why)."""
    mine = {_host(a) for a in nic_ips or []}
    kept: list[str] = []
    refused: list[str] = []
    for h in sorted(set(hosts) - {"*", "any", ""}):
        try:
            addr = blockable_ip(h)                 # ProtectedAddressError is a ValueError
        except ValueError as exc:
            refused.append(f"{h} ({_first_line(exc)[:_ERR_MAX]})")
            continue
        if addr.lower() in mine:
            refused.append(f"{h} (an address of the NIC)")
            continue
        kept.append(addr)
    return sorted(set(kept)), refused


class ForeignLine(str):
    """A line of the promotion's `kept_rules` that says an address kept with no entry (BLK2-Q3): `address`."""
    address: str = ""


def foreign_line(address: str) -> ForeignLine:
    line = ForeignLine(f"{address}: kept in the grouped list, with no state entry (BLK2-Q3)")
    line.address = address
    return line


def _base(name: str) -> str:
    return name[:-4] if name.lower().endswith("-out") else name


def _said_into(said: dict | None, kept: list[str], refused: list[str]) -> None:
    if said is not None:
        said.setdefault("foreign", []).extend(k for k in kept if k not in said["foreign"])
        said.setdefault("dropped", []).extend(r for r in refused if r not in said["dropped"])


def _port_set(rule, side: str) -> set:
    single = getattr(rule, f"{side}_port_range", None)
    return {str(v).strip() for v in ([single] if single else []) + list(getattr(rule, f"{side}_port_ranges", None)
                                                                         or [])}


def _form(rule) -> dict | None:
    """A rule's form as Azure holds it — its protocol, its source and destination ports —, None when whole (`*`,
    every port). A rewrite that only takes an address out keeps it (BLK2b4c): written whole, the pair someone
    narrowed to a port would close the other addresses' other ports, which their own pair per address keeps."""
    proto = str(getattr(getattr(rule, "protocol", None), "value", getattr(rule, "protocol", None)) or "")
    ports = {side: _port_set(rule, side) for side in ("source", "destination")}
    if proto == "*" and all(v == {"*"} for v in ports.values()):
        return None
    return {"protocol": proto, **{(f"{side}_port_range" if len(v) == 1 else f"{side}_port_ranges"):
                                  (next(iter(v)) if len(v) == 1 else sorted(v)) for side, v in ports.items()}}


class GroupedLiftMixin:
    """The grouped pair's removals (part of AzureConnector)."""

    @staticmethod
    def _turned_kept(guard, rg: str, nsg: str, name: str, ip: str) -> str:
        """A rule of the pair someone turned into an allow: the pair kept whole (BLK2-Q2), said as a rule kept on
        purpose — noted in the unblock's guard (`_KeptGuard`), it shows in `kept`, never as a failure."""
        reason = f"{_TURNED} — the list is not rewritten without {ip} (BLK2-Q2)"
        if hasattr(guard, "noted"):
            guard.noted.append((f"{rg}/{nsg}", name, reason))
        return f"{rg}/{nsg}/{name} kept: {reason}"

    def _read_pair(self, rg: str, nsg: str, names) -> tuple[dict, str]:
        """Both rules of a grouped pair read before any write: name → rule, None when gone (a 404); the failure
        said, "" when both read."""
        out: dict = {}
        for n in names:
            try:
                out[n] = self._network.security_rules.get(rg, nsg, n)
            except Exception as exc:
                if not _is_not_found(exc):
                    return out, f"{rg}/{nsg}/{n}: unreadable, nothing is rewritten ({_first_line(exc)[:_ERR_MAX]})"
                out[n] = None
        return out, ""

    def _lift_grouped(self, p: dict, ip: str, resource_id: str, guard, mates, failed: list, done: list,
                      said: dict | None = None) -> bool:
        """`ip` out of the grouped pair `p` (a placement of its entry, or its mirror's name): both rules read
        first; the list written again without it — the state's members and what Azure holds that the guards
        leave (`foreign`) —, each rule at its number, its NIC's side as it stands. Nothing left: the pair
        deleted, never written empty (§2). A rule someone turned: the pair kept, said (`kept`). True: `ip` out."""
        rg, nsg = p["nsg_rg"], p["nsg_name"]
        base = _base(p["rule"])
        names = (base, f"{base}-out")
        if elsewhere := self._nic_elsewhere(p.get("nic_id", ""), resource_id, f"{rg}/{nsg}/{base}"):
            failed.extend([elsewhere] if elsewhere not in failed else [])     # M2590: another VM's NIC now
            return False
        held = [w for n in names if (w := _held_by_turned(self._network, guard, rg, nsg, n, p.get("nic_id", ""),
                                                          mates))]
        if held:
            failed.extend(w for w in held if w not in failed)
            return False
        rules, err = self._read_pair(rg, nsg, names)
        if err:
            failed.extend([err] if err not in failed else [])
            return False
        turned = [self._turned_kept(guard, rg, nsg, n, ip) for n in names
                  if rules[n] is not None and _enum_text(getattr(rules[n], "access", "")) != "deny"]
        if turned:
            failed.extend(w for w in turned if w not in failed)
            return False
        if sum(rules[n] is None for n in names) == 1:   # a half alone: nothing rewritten, as the sweep (BLK2b2)
            alone = next(n for n in names if rules[n] is not None)
            if listed(rules[alone]) <= {_host(ip)}:     # `ip` all of it (a crash between the halves): deleted
                err = self._delete_rule(rg, nsg, alone)
                (failed if err else done).append(err or alone)
                return not err
            gone = next(n for n in names if rules[n] is None)
            failed.append(f"{rg}/{nsg}/{gone}: missing, the other half of its grouped pair holds {ip} — nothing is "
                          "rewritten, to examine")
            return False
        if away := self._away_refusal(rg, nsg, rules.values(), names, ip, resource_id):
            failed.append(away)                   # BLK2-Q5: a host with no live watch
            return False
        inb = rules[names[0]]
        nic_ips = p["ips"] if "ips" in p else [a for a in (_prefixes(inb, "destination") if inb else ()) if a != "*"]
        key = (rg.lower(), nsg.lower(), base.lower())
        members, _ = grouped_members(_load_block_entries(resource_id), key, nic_ips, lift=ip)
        read = Held(listed(rules[names[0]]), listed(rules[names[1]]))   # C3: each direction judged on its own
        # BLK2-Q6, as a placement: a member whose deny Azure no longer holds judged again before it is written —
        # refused, abandoned (its entry's placement off, its card), said; one Azure holds stays (ISO9).
        members = self._rejudge(members, read, ip, key, resource_id.rstrip("/").rsplit("/", 1)[-1], resource_id,
                                said if said is not None else {})
        kept, refused = judge_foreign(read - set(members) - {_host(ip)}, nic_ips)
        _said_into(said, kept, refused)
        written = sorted(set(members) | set(kept))
        ok = True                                 # the last address out of a side, or of both: the half goes
        for n, direction in ((names[0], "Inbound"), (names[1], "Outbound")):
            r = rules[n]
            if r is None:
                continue                          # gone already: nothing of `ip` left there
            its = read.side(written, "in" if direction == "Inbound" else "out")
            if not its:                           # the last address out: the half goes, never an empty list (C3)
                err = self._delete_rule(rg, nsg, n)
                (failed if err else done).append(err or n)
                ok = ok and not err
                continue
            side = _prefixes(r, "destination" if direction == "Inbound" else "source") or ("*",)
            try:
                self._put_grouped(rg, nsg, n, direction, r.priority,
                                  *((its, side) if direction == "Inbound" else (side, its)), _form(r))
                done.append(n)
            except Exception as exc:
                failed.append(f"{rg}/{nsg}/{n}: rewrite without {ip} refused ({_first_line(exc)[:_ERR_MAX]})")
                ok = False
        return ok

    def _sweep_grouped(self, t: dict, t0: dict, rules, ip: str, guard, mates) -> tuple[list[str], list[str]]:
        """The unblock's sweep on the NIC's grouped pairs (`_grouped_of`) in `rules` — written by a block whose
        state was lost: each pair whose content holds `ip` (read as a host), judged whole. I4B on both rules
        first, a turned one kept (`kept`); a half missing, nothing written and said; else each rule written
        again from its own content without `ip`, deleted if `ip` was all of it. (taken off or rewritten,
        failures)."""
        rg, nsg = t["nsg_rg"], t["nsg_name"]
        pairs: dict[str, dict] = {}
        for r in rules:
            name = _rule_name(r)
            if self._grouped_of(t0, name):
                pairs.setdefault(_base(name).lower(), {})["Inbound" if _inbound_half(r) else "Outbound"] = r
        host = _host(ip)
        deleted: list[str] = []
        failed: list[str] = []
        for halves in pairs.values():
            if not any(host in _named(r) for r in halves.values()):
                continue
            names = [_rule_name(r) for r in halves.values()]
            held = [w for n in names if (w := _held_by_turned(self._network, guard, rg, nsg, n, t0["nic_id"], mates))]
            held += [self._turned_kept(guard, rg, nsg, _rule_name(r), ip) for r in halves.values()
                     if _enum_text(getattr(r, "access", "")) != "deny"]
            if held:
                failed += [w for w in held if w not in failed]
                continue
            if away := self._away_refusal(rg, nsg, halves.values(), names, ip, t0.get("resource_id", "")):
                failed.append(away)
                continue
            if hold := self._sweep_hold(t0, rg, nsg, names[0]):
                failed.append(hold)               # C4: before any PUT or DELETE, a half alone included
                continue
            if len(halves) < 2 and set().union(*map(listed, halves.values())) <= {host}:
                err = self._delete_rule(rg, nsg, names[0])   # `ip` all of the half alone: deleted, as the lift
                (failed if err else deleted).append(err or names[0])
                continue
            if len(halves) < 2:
                failed.append(f"{rg}/{nsg}/{names[0]}: the only half of its grouped pair, which holds {ip} — nothing "
                              f"is rewritten, to examine")
                continue
            for direction, r in ((d, halves[d]) for d in ("Inbound", "Outbound")):
                name, rest = _rule_name(r), sorted(listed(r) - {host})
                if not rest:
                    err = self._delete_rule(rg, nsg, name)
                    (failed if err else deleted).append(err or name)
                    continue
                side = _prefixes(r, "destination" if direction == "Inbound" else "source") or ("*",)
                try:
                    self._put_grouped(rg, nsg, name, direction, r.priority,
                                      *((rest, side) if direction == "Inbound" else (side, rest)), _form(r))
                    deleted.append(name)
                except Exception as exc:
                    failed.append(f"{rg}/{nsg}/{name}: rewrite without {ip} refused ({_first_line(exc)})")
        return deleted, failed

    def _sweep_hold(self, t0: dict, rg: str, nsg: str, name: str) -> str:
        """Why the unblock's sweep keeps a grouped pair of the NIC's mark, "" to go on (C4, BLK2b4): its NIC is
        another VM's now (M2590, read again before any write) — the pair is that VM's: never rewritten nor
        deleted, said. A rule of it aiming past the VM's current addresses is not held here: our deny is never
        one (I4C, I7), taken off it only gives back what it cut, unless a turned allow waits behind it (judged
        before); holding it would change that oracle, left to BLK2b5 (`docs/design/blocage-groupe.md` §14)."""
        return self._nic_elsewhere(t0.get("nic_id", ""), t0.get("resource_id", ""), f"{rg}/{nsg}/{name}")

    def _grouped_reset_hold(self, t: dict, rules, name: str, own_ips, resource_id: str) -> str:
        """Why the reset keeps a grouped pair of the NIC's mark, "" to take it off: one of its rules aims past the
        VM's own addresses (another live NIC may hold them now: the deny is its), or another VM's entry places
        it. The mark alone proves only whose NIC the pair was written for."""
        base = _base(name).lower()
        halves = [r for r in rules if _rule_name(r).lower() in (base, f"{base}-out")]
        own = {_host(a) for a in own_ips or []}
        away = sorted({_host(v) for r in halves for v in _side_values(r)} - own - {"*", "any"})
        where = f'{t["nsg_rg"]}/{t["nsg_name"]}/{name}'
        if elsewhere := self._nic_elsewhere(t.get("nic_id", ""), resource_id, where):
            return elsewhere                      # M2590: the NIC is another VM's now
        if self.grouped_host == "away":           # BLK2-Q5: what this host's state doesn't know is the watch's
            from glorfindel.providers.azure.grouped_guards import _known, unknown_in
            if unknown := unknown_in(halves, (base, f"{base}-out"), _known(resource_id, ""), "*"):
                return (f"{where} kept: {', '.join(sorted(unknown))}, which no entry of this host's state names — "
                        "no live watch on this host, the watch is the authority (BLK2-Q5)")
        if away:
            return (f"{where} kept: the grouped pair aims at {', '.join(away)}, outside the VM's NICs — another "
                    f"NIC may depend on it, to examine")
        key = (t["nsg_rg"].lower(), t["nsg_name"].lower(), base)
        rid = (resource_id or "").rstrip("/").lower()
        other = next((e for e in active_blocks() if (e.get("resource_id") or "").rstrip("/").lower() != rid
                      and any(isinstance(p, dict) and _placement_key(p) == key for p in e.get("placements") or [])),
                     None)
        if other:
            return f"{where} kept: the entry of {other.get('vm_name')} places it too — to examine"
        return ""
