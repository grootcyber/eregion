"""Reading NSG security rules by content: what a rule covers, whether a deny isolates
or blocks, which allows are evaluated before it, rule names (moved from actions.py, A1).

Pure functions over the SDK's rule objects (read by attribute): nothing calls Azure.
"""
from __future__ import annotations

from glorfindel.providers.azure.nsg_addresses import (
    _attacker_reach, _holds_card, _names_every, _names_the_address, _prefixes, _side_covers, _side_is_any, _takes_in,
)
from glorfindel.providers.azure.sdk import _enum_text


def _rule_covers_port(rule, port: int) -> bool:
    """Does this rule's destination port range include `port`? (`*`, `22`, `20-30`)"""
    ranges = [getattr(rule, "destination_port_range", None)]
    ranges += list(getattr(rule, "destination_port_ranges", None) or [])
    for pr in ranges:
        pr = str(pr or "").strip()
        if not pr:
            continue
        if pr in ("*", "any", "Any"):
            return True
        try:
            if "-" in pr:
                lo, hi = (int(x) for x in pr.split("-", 1))
                if lo <= port <= hi:
                    return True
            elif int(pr) == port:
                return True
        except ValueError:
            return True       # unreadable range: assume it covers (fail closed)
    return False


def _shadowing_rules(
    rules, priority: int | dict, *, inbound_src: list[str] | None, inbound_dst: list[str] | None,
    outbound_src: list[str] | None, outbound_dst: list[str] | None, port: int | None = None, own_vnet: bool = False,
) -> list[dict]:
    """Customer ALLOW rules evaluated before a Glorfindel deny placed at `priority`.

    NSG rules run by ascending priority and the first match wins: an allow at a lower number than
    our deny lets its traffic through, deny or not. Found on the Celebrimbor bench (2026-10-05):
    `allow-ssh` (Inbound, *, port 22) sits at priority 100, so every IP-scoped isolation (deny at
    101+) left SSH open, and every IP block (200+) let an SSH brute force continue — while the
    presence-only verification said verified=True.

    For each direction, a rule shadows the deny when its source AND destination cover the deny's
    source and destination (None = any). The attacker's side only (the source inbound, the
    destination outbound) reads a service tag as possibly holding a public address (ISO4): such a
    finding says `precedence_unknown` — the tag's membership is unknown, never a certain bypass,
    and `VirtualNetwork` toward a public address the known address spaces don't rule out neither
    (`_attacker_reach`, ISO4b). The card's side, an isolation's, keeps the reading before ISO4 — and, `own_vnet`
    (the isolation's check, ISO7a R-A07), reads `VirtualNetwork` as holding the card's own addresses in any range.

    `port` (a block whose threat port is known, e.g. 22 for an SSH brute force): every shadowing
    allow is still reported, but `threat_port_open` says whether it lets the THREAT through (an
    inbound allow covering that port) or only leaves other ports reachable. Without it, a web
    server's `allow-https` declared every SSH block bypassed — the alert operators learn to
    ignore. An OUTBOUND allow before the deny always lets the threat through: the VM still
    reaches the attacker, on any port (a reverse shell, exfiltration) — it was counted as mere
    exposure (A0). Isolation passes no port: any allow before the deny defeats it.

    `priority`: one number for a deny about to be placed (both directions take it), or
    {"inbound": …, "outbound": …} for denies in place — each direction's own rule.
    """
    found: list[dict] = []
    for r in rules or []:
        name = getattr(r, "name", "") or ""
        prio = getattr(r, "priority", None)
        direction = _enum_text(getattr(r, "direction", ""))
        limit = priority.get(direction) if isinstance(priority, dict) else priority
        # Glorfindel never places an allow in a customer NSG: an allow named like ours is
        # someone else's, and lets its traffic through like any other (sixth review, S2).
        if not isinstance(prio, int) or not isinstance(limit, int) or prio >= limit:
            continue
        if _enum_text(getattr(r, "access", "")) != "allow":
            continue
        if direction == "inbound":
            far, near, attacker, card = inbound_src, inbound_dst, "source", "destination"
        elif direction == "outbound":
            far, near, attacker, card = outbound_dst, outbound_src, "destination", "source"
        else:
            continue
        reach = _attacker_reach(r, attacker, far)
        if reach and _side_covers(r, card, near, own_vnet=own_vnet):
            found.append({
                "rule": name, "priority": prio, "direction": _enum_text(getattr(r, "direction", "")),
                "ports": getattr(r, "destination_port_range", None)
                or ",".join(getattr(r, "destination_port_ranges", None) or []) or "*",
                "threat_port_open": (
                    port is None or direction == "outbound" or _rule_covers_port(r, port)),
                **({"precedence_unknown": True} if reach == "maybe" else {}),
            })
    return found


def _dropped_first(rules, allow: dict, ip: str, ips: list[str] | None) -> bool:
    """A customer's deny, before this allow (one of `_shadowing_rules`' findings), drops all
    of the attacker's traffic it would let through in its direction — every protocol and
    port, `ip` on the far side, each of the NIC's addresses (any, `ips` None) on the near
    one: the allow is never reached by it (I3P). An application security group can't be
    resolved here: such a deny counts for nothing; ours neither — the perimeter is judged
    with the customer's rules alone, an isolation or the VM's own block not counted."""
    direction, prio = allow.get("direction"), allow.get("priority")
    if direction not in ("inbound", "outbound") or not isinstance(prio, int):
        return False
    return any(
        isinstance(getattr(r, "priority", None), int) and r.priority < prio
        and not _rule_name(r).lower().startswith("glorfindel-")
        and not getattr(r, "source_application_security_groups", None)
        and not getattr(r, "destination_application_security_groups", None)
        and _drops_all_of(r, direction, ip, ips)
        for r in rules or [])


def _drops_all_of(rule, direction: str, ip: str, ips: list[str] | None) -> bool:
    """`_dropped_first`'s deny, read strictly (I3P, review): every protocol, every destination
    AND source port — the attacker picks its source port, a deny of 1024-65535 lets it through —
    the attacker's address named on its side by `*`, `any` or a prefix that holds it, never a
    service tag (`VirtualNetwork` is approximated by « private »: 203.0.113.7 is private for
    Python, outside the VNet for Azure) nor no prefix at all; each of the NIC's addresses
    (any, `ips` None) on the other side, proven the same way (`_holds_card`): never by `Internet`,
    a tag or a group — a card in a public range is the VNet's (ISO4b)."""
    if (_enum_text(getattr(rule, "access", "")) != "deny"
            or _enum_text(getattr(rule, "direction", "")) != direction
            or _enum_text(getattr(rule, "protocol", "*")) not in ("*", "any", "")
            or not _covers_all_ports(rule) or not _every_source_port(rule)):
        return False
    attacker, own = ("source", "destination") if direction == "inbound" else ("destination", "source")
    if not _names_the_address(rule, attacker, ip):
        return False
    if not ips:
        return _side_is_any(rule, own)
    return all(_holds_card(rule, own, a) for a in ips)          # each address, not one


def _every_source_port(rule) -> bool:
    one = getattr(rule, "source_port_range", None)
    values = ([one] if one else []) + list(getattr(rule, "source_port_ranges", None) or [])
    return bool(values) and all(str(v or "").strip().lower() in ("*", "any", "0-65535") for v in values)


def _report_block_shadowing(out: dict, ip: str, shadowed: list[dict]) -> None:
    """Add a block's precedence findings to its outcome: `bypass` when an allow lets
    the threat through, `precedence_unknown` (the rules named) when it may — a tag's
    membership unknown (ISO4b) —, `exposure` when other ports only stay reachable."""
    if not shadowed:
        return
    unsure = _bypass_unsure(shadowed)
    if unsure:
        out["precedence_unknown"] = [x["rule"] for x in unsure]
        out["precedence"] = _unsure_words(ip, unsure)
    shadowed = [x for x in shadowed if x not in unsure]
    if not shadowed:
        return
    out["shadowed_by"] = shadowed
    bypass = _bypass_certain(shadowed)
    exposure = [x for x in shadowed if not x.get("threat_port_open", True)]
    if bypass:
        out["bypass"] = (f"Blocage de {ip} contourné : " + _describe_shadowing(bypass)
                         + " passe avant le deny de Glorfindel.")
    if exposure:
        out["exposure"] = (f"Port de la menace bloqué ; {ip} atteint encore d'autres ports : "
                           + _describe_shadowing(exposure) + ".")


def _describe_shadowing(found: list[dict]) -> str:
    return ", ".join(
        f"'{f['rule']}' (priorité {f['priority']}, {f['direction']}, ports {f['ports']})" for f in found)


def _ip_scoped(target: dict) -> bool:
    """True when the deny must be addressed to the VM's own IPs.

    That is the case on any NSG that also governs other NICs: a subnet NSG, or a
    NIC-level NSG shared with other NICs. An any/any deny there would cut off every VM
    behind it. Older target dicts carry no `ip_scoped` key: fall back to the scope.
    """
    return target.get("ip_scoped", target.get("scope") == "subnet")


def _scope_to_nic(target: dict) -> bool:
    """A deny placed for one NIC addresses that NIC's IPs — on a dedicated NSG too.

    Any/any was used on an NSG governing this NIC alone, as read at that moment. A NIC of another VM away in
    quarantine (L4) doesn't show on its NSG: a "tier" NSG shared by two VMs read as dedicated while one was
    isolated, took an any/any, and the other VM found itself cut off when its own release put it back (L24).
    Addressed to the NIC's IPs, the deny holds the same for this VM and can't reach any other, now or later.
    Without a private IP to address, only an NSG that is not shared takes it."""
    return bool(target.get("private_ips")) or _ip_scoped(target)


def _nic_hash(nic_id: str, size: int) -> str:
    """The mark an earlier version ended its rule names with: 6 or 8 hex of SHA-1 (24 or 32 bits).
    Read only (SEC-H): two NICs that meet on it share the name — an older name, never a proof."""
    import hashlib
    return hashlib.sha1(nic_id.rstrip("/").lower().encode()).hexdigest()[:size]


MARK_SIZE = 32


def _nic_mark(nic_id: str) -> str:
    """The mark that ends our rule names: 128 bits of SHA-256 of the NIC's id, lowercase (SEC-H).
    On 24 bits, a NIC named like another (its VM, its own name) and made to meet its hash shared
    its rules: the release of one took off the other's deny. On 128, no two NICs meet."""
    import hashlib
    return hashlib.sha256(nic_id.rstrip("/").lower().encode()).hexdigest()[:MARK_SIZE]


def _is_mark(text: str) -> bool:
    """A NIC's mark at the end of a name: ours (32 hex) or an earlier version's (6 or 8)."""
    return len(text) in (6, 8, MARK_SIZE) and all(c in "0123456789abcdef" for c in text)


def _rule_name(rule) -> str:
    return getattr(rule, "name", "") or ""


def _pair_priorities(rules, in_name: str, out_name: str, start: int, step: int,
                     taken=frozenset()) -> dict:
    """Priorities for a deny pair about to be written — {"inbound": …, "outbound": …}.

    The first number free on the NSG (our two names don't count: rewriting a rule frees its own place), unless
    one of our rules already holds an earlier one in its direction: it keeps it. A rewrite moves a deny up,
    never down. Moved down, it fell behind an allow it used to precede: the reassertion put a perimeter block
    back at 220, under an allow at 210 — a block rule someone had turned around —, and the attacker reached the
    VM on every port (I5R, invariant machine). Only ours in its own direction frees its number: our `-out`
    turned Inbound by someone, below the first free, read as free — the inbound deny written there met it, Azure
    refused the pair and nothing was put back (RB1). `taken`: numbers already given by this operation on the
    same NSG."""
    own = {in_name.lower(): "inbound", out_name.lower(): "outbound"}
    used = {r.priority for r in rules or []
            if own.get(_rule_name(r).lower()) != _enum_text(getattr(r, "direction", ""))} | set(taken)
    first = next(p for p in range(start, 4000, step) if p not in used)
    out = {"inbound": first, "outbound": first}
    for r in rules or []:
        prio, direction = getattr(r, "priority", None), own.get(_rule_name(r).lower())
        # Ours only where Azure has it in the direction we write it: there, no other
        # rule can hold its number.
        if (direction and isinstance(prio, int) and prio < out[direction]
                and _enum_text(getattr(r, "direction", "")) == direction):
            out[direction] = prio
    return out


UNREAD_PRIORITY = "(numéro illisible)"


def _allows_passed_by_its_replacement(rules, rule, priority: dict, ips: list[str],
                                      covers: list[str] | None = None) -> list[str]:
    """The allows a deny of ours precedes and the deny written in its place would not: `rule`, of the NIC's other pair
    of names (I4B), at an earlier number in its direction than `priority` gives the new one. Taken off, the
    traffic those allows take in and it denied went through — seed 1618 (I4D): the isolation's inbound deny at
    100, its second name written at 102, `allow-ssh` at 101 between; the drop opened the VM on 22.
    _pair_priorities' rule for the other name: a rewrite never moves a deny down past an allow. Any allow
    between counts, whatever it covers (A0: kept, it opens nothing). Only a deny that holds a current address of
    the NIC (`ips`) on its own side — the destination inbound, the source outbound —, `*`, a tag or an
    unreadable value taken as holding it (`_takes_in`, A0): one aimed only at addresses no longer the NIC's
    closes nothing of it, and goes as before (I4D's review). A number that can't be read keeps it
    (`UNREAD_PRIORITY`).

    `covers`: the addresses the replacement holds on that side (the NIC's, on an NSG it shares; None: every
    one). A deny holding an address of `ips` the replacement doesn't — another NIC of the VM, given the NIC's
    old address — is replaced by nothing there: every allow after it counts (INV11, #2000: the block's deny
    on the subnet's NSG at 200 took that NIC's 443 from `allow-https` at 1100, its own NSG letting 443 in
    before its deny; written again under the second name, at 210 for the NIC's new address, the drop
    opened it). `beyond` takes any address of `ips` the replacement doesn't hold, without checking that this
    NSG governs the NIC that has it: a deny may then be kept, and said kept, where nothing would have opened,
    until the unblock — it opens nothing (A0). Nor does this guard see the NIC's own pair (`own` in `_plan_block`,
    `_plan_isolation`) rewritten in place, with no drop: that rewrite keeps by itself the VM's addresses its deny held
    (`_rewrite_holds`, INV13, #2009); the grouped pair, on the NIC's addresses alone, stays a known limit (INV13b)."""
    if _enum_text(getattr(rule, "access", "")) != "deny":
        return []
    direction = _enum_text(getattr(rule, "direction", ""))
    side = "destination" if direction == "inbound" else "source"
    values = [v for v in [getattr(rule, f"{side}_address_prefix", None)]
              + list(getattr(rule, f"{side}_address_prefixes", None) or []) if v]
    if ips and not any(_takes_in(values, ip) for ip in ips):
        return []
    held = {c.lower() for c in covers or []}
    beyond = covers is not None and any(ip.lower() not in held and _takes_in(values, ip) for ip in ips or [])
    low, high = getattr(rule, "priority", None), priority.get(direction)
    if beyond:                  # replaced by nothing for that address: every allow after it (INV11)
        high = 1 << 16
    if not isinstance(low, int) or not isinstance(high, int):
        return [UNREAD_PRIORITY]
    return [_rule_name(r) if isinstance(getattr(r, "priority", None), int) else UNREAD_PRIORITY
            for r in rules or []
            if _enum_text(getattr(r, "direction", "")) == direction
            and _enum_text(getattr(r, "access", "")) == "allow"
            and (not isinstance(getattr(r, "priority", None), int) or low < r.priority < high)]


def _rewrite_holds(rules: dict, own: tuple[str, str], ips: list[str], vm_ips: list[str]) -> dict:
    """What a pair written again in place on the NIC's addresses holds, by direction: the NIC's (`ips`), and every
    address of the VM (`vm_ips`, its NICs') a deny of the pair (`own`, read in `rules` by lowercase name) holds
    already on its side — the destination inbound, the source outbound; `*`, a tag or an unreadable value as
    holding it (`_takes_in`, A0). Written on the NIC's alone, the PUT took off the deny an address another NIC of
    the VM was given since — the NIC's old one —, with no rule dropped for the I4D guard to weigh: the allows
    after it opened that NIC (INV13, #2009: the block's pair on the subnet's NSG at 200 holding 10.0.0.6,
    `allow-https` at 1100 behind it; written again for the NIC's new address, 443 of the other NIC opened, by the
    block and by the isolation alike). An address no longer the VM's goes, as before: never another VM's. Like
    `beyond`, it does not check that this NSG governs the other NIC: harmless, the address kept is the VM's; nothing
    of another VM is opened, nor cut beyond what the old deny cut (R-A08: another VNet's NIC at that address)."""
    out = {"inbound": list(ips), "outbound": list(ips)}
    for name in own:
        rule = rules.get(name.lower())
        direction = _enum_text(getattr(rule, "direction", ""))
        if rule is None or _enum_text(getattr(rule, "access", "")) != "deny" or direction not in out:
            continue
        side = "destination" if direction == "inbound" else "source"
        values = [v for v in [getattr(rule, f"{side}_address_prefix", None)]
                  + list(getattr(rule, f"{side}_address_prefixes", None) or []) if v]
        out[direction] += [a for a in vm_ips if a.lower() not in {x.lower() for x in out[direction]}
                           and _takes_in(values, a)]
    return out


def _deny_applies(rule, ips: list[str] | None) -> bool:
    """A Glorfindel deny that applies to this NIC: its own side (destination inbound,
    source outbound) includes one of the NIC's addresses, or any address. A rule of the
    same name scoped to OTHER addresses belongs to another VM — a homonym behind the
    same NSG (L24) — and is neither this NIC's isolation nor ours to delete."""
    if _enum_text(getattr(rule, "access", "")) != "deny":
        return False
    side = "destination" if _enum_text(getattr(rule, "direction", "")) == "inbound" else "source"
    return _side_covers(rule, side, ips or None)


def _nic_owns(rule, hashed: set[str], names: set[str], ips: list[str] | None,
              older=frozenset(), judge=None) -> bool:
    """A deny of this NIC's, to remove. Named with the NIC's hash (`hashed`, unique to
    the NIC): its own, whatever addresses it covers now — the NIC's IP may have changed
    since, and a deny left on the old address would cut off whoever gets it next (L26).
    One of the older names (`names`, shared by homonyms): only if it applies to the
    NIC's addresses (L24)."""
    name = _rule_name(rule).lower()
    if name in hashed:
        # Only Glorfindel names a rule with a NIC's hash: whatever it has been turned
        # into (an allow, by hand), it goes with the NIC's release (A0).
        return True
    if name in older:
        # An earlier version's name (SEC-H), shared by NICs whose hash met: taken only when proven
        # (`judge`, older_names.older_taken: the state records it there, at addresses it recorded
        # or the NIC holds, no other VM's state recording it) — a deny, or one turned into an allow.
        return judge is not None and judge(rule)
    return _enum_text(getattr(rule, "access", "")) == "deny" and name in names and _deny_applies(rule, ips)


def _deny_isolates(rule, direction: str, ips: list[str] | None) -> bool:
    """This deny cuts ALL of the NIC's traffic in `direction`: every protocol, every
    destination and source port, any peer, each of the NIC's addresses. Presence by name was
    taken as proof: a homonym's rule, or ours narrowed by hand, read as an isolation (L24).
    Narrowed to some source ports, or a side read strictly (`_names_every`): not (ISO5)."""
    if (_enum_text(getattr(rule, "access", "")) != "deny"
            or _enum_text(getattr(rule, "direction", "")) != direction
            or _enum_text(getattr(rule, "protocol", "*")) not in ("*", "any", "")):
        return False
    if not _covers_all_ports(rule) or not _every_source_port(rule):
        return False
    own, peer = ("destination", "source") if direction == "inbound" else ("source", "destination")
    if not _names_every(rule, peer, None, ips):
        return False
    return _names_every(rule, own, ips)


def _rule_signature(rule) -> tuple:
    """What a security rule does, without its name: two rules of the same signature
    filter the same traffic. Checking our quarantine rules by name only let a deny
    turned into an allow, moved to priority 4000 or narrowed to one address pass
    (fourth review, Q6) — or to some source ports, or to a group (ISO5)."""
    ports = [getattr(rule, "destination_port_range", None)] + list(getattr(rule, "destination_port_ranges", None) or [])
    sources = [getattr(rule, "source_port_range", None)] + list(getattr(rule, "source_port_ranges", None) or [])
    groups = [tuple(sorted(str(getattr(g, "id", g)).lower()
                           for g in getattr(rule, f"{side}_application_security_groups", None) or []))
              for side in ("source", "destination")]
    return (_enum_text(getattr(rule, "access", "")), _enum_text(getattr(rule, "direction", "")),
            getattr(rule, "priority", None), _enum_text(getattr(rule, "protocol", "")),
            _prefixes(rule, "source"), _prefixes(rule, "destination"),
            tuple(sorted({str(p).strip().lower() for p in ports if p})),
            tuple(sorted({str(p).strip().lower() for p in sources if p})), *groups)


def _covers_all_ports(rule) -> bool:
    ports = [getattr(rule, "destination_port_range", None)] + list(getattr(rule, "destination_port_ranges", None) or [])
    return any(str(p or "").strip().lower() in ("*", "any", "0-65535") for p in ports)


def _deny_blocks(rule, direction: str, ip: str, ips: list[str] | None) -> bool:
    """This rule is a block of `ip` for these addresses in `direction`: a deny, every
    protocol, every destination and source port (the attacker picks its own), the attacker on
    its side, each of the NIC's addresses (any, for a perimeter block) on the other, read
    strictly (`_names_every`, ISO5). Checked by name only, a block turned into an allow, or
    pointed at another address, passed (sixth review, S2)."""
    if (_enum_text(getattr(rule, "access", "")) != "deny"
            or _enum_text(getattr(rule, "direction", "")) != direction
            or _enum_text(getattr(rule, "protocol", "*")) not in ("*", "any", "")
            or not (_covers_all_ports(rule) and _every_source_port(rule))):
        return False
    attacker, own = ("source", "destination") if direction == "inbound" else ("destination", "source")
    if not _names_every(rule, attacker, [ip]):
        return False
    return all(_names_every(rule, own, [a]) for a in ips) if ips else _names_every(rule, own, None)


def _deny_slot(rule, direction: str) -> int | None:
    """The priority of a deny of ours in `direction`, whatever it covers now — narrowed to
    a port, a protocol, part of its addresses, moved behind a customer rule, aimed at
    another address. An allow before it lets its traffic through, the deny put back as it
    was or not: only a deny that still cut or blocked was read, and a bypass beside a pair
    altered in both directions, or in the one the allow passes, was never said (L1R, #378,
    #381). None for a rule absent, turned into an allow, or of the other direction."""
    if (rule is None or _enum_text(getattr(rule, "access", "")) != "deny"
            or _enum_text(getattr(rule, "direction", "")) != direction):
        return None
    prio = getattr(rule, "priority", None)
    return prio if isinstance(prio, int) else None


def _threat_open(shadowed: list[dict]) -> bool:
    """An allow before the deny lets the threat itself through (not just another
    port). Entries without the flag (no known threat port) count as open (moved out of
    verify_block.py, RSM3: its 500 lines, A1)."""
    return any(x.get("threat_port_open", True) for x in shadowed)


def _bypass_certain(shadowed: list[dict]) -> list[dict]:
    """The findings that let the threat through for sure: not a tag's unknown membership (ISO4b)."""
    return [x for x in shadowed if x.get("threat_port_open", True) and not x.get("precedence_unknown")]


def _bypass_unsure(shadowed: list[dict]) -> list[dict]:
    """The findings that may let the threat through: an allow by tag on its port, the tag unresolved (ISO4b)."""
    return [x for x in shadowed if x.get("threat_port_open", True) and x.get("precedence_unknown")]


def _unsure_words(ip: str, unsure: list[dict]) -> str:
    why = ("a service tag whose membership is not read" if not any(f.get("scope_unknown") for f in unsure) else
           "its place in the subnet not read: the subnet's ranges unread (ISO12c)")
    return (f"precedence unknown: {_describe_shadowing(unsure)} passes before Glorfindel's deny and may let {ip} "
            f"through ({why})")


def _block_bypassed(ip: str, shadowed: list[dict]) -> dict:
    """A block's check read bypassed: an allow before its deny lets the threat through. Only allows that may
    (a tag, its membership unknown): its precedence unknown, the rules named — never `False` (ISO4b)."""
    bypass = _bypass_certain(shadowed)
    if not bypass:
        unsure = _bypass_unsure(shadowed)
        return {"verified": None, "method": "nsg_check", "precedence_unknown": [x["rule"] for x in unsure],
                "maybe_shadowed_by": unsure, "error": _unsure_words(ip, unsure)}
    shadowed = [x for x in shadowed if x not in _bypass_unsure(shadowed)]
    return {
        "verified": False, "method": "nsg_check", "shadowed_by": shadowed,
        "error": f"blocage de {ip} contourné : " + _describe_shadowing(bypass)
                 + " passe avant le deny de Glorfindel",
    }


def _describe_left(left: list[dict]) -> str:
    """What a block left as it was (I4A), and how to take it off."""
    return "Laissée(s) telle(s) quelle(s) : " + " ; ".join(
        f"{x['rule']} ({x['nsg']}), " + (
            f"à nous, sur {x['to']}, n'a pas pu être retirée ({x['on']}) — si elle vise l'ancienne adresse, elle "
            "coupe la VM qui l'a reçue ; " if x.get("kind") == "drop_failed" else
            f"notre deny sur {x['to']}, avant {x['on']} ; celle qui la remplace passe après — la retirer "
            "ouvrirait la VM bloquée" + (f" ; il couvre aussi {x['also']}" if x.get("also") else "") + " ; "
            if x.get("kind") == "before_allow" else
            f"notre deny sur {x['to']}, plus une adresse de la VM bloquée : {x['on']} — une règle à notre nom "
            "passée en autorisation par un tiers l'attend derrière, le retirer ouvrirait cette VM ; "
            if x.get("kind") == "deny" else
            f"règle du blocage retournée en autorisation par un tiers, vise {x['to']} — plus une adresse de la VM "
            f"bloquée : {x['on']}. La réécrire changerait les flux de cette VM ; ")
        + f"à retirer à la main si elle n'est plus voulue (az network nsg rule delete -g {x['nsg'].split('/', 1)[0]} "
        f"--nsg-name {x['nsg'].split('/', 1)[-1]} -n {x['rule']})" for x in left) + "."
