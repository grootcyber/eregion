"""Whether a rule under an earlier version's name is this NIC's to take off (SEC-H).

An earlier version ended our names with 6 or 8 hex of SHA-1: NICs named alike in VMs named alike meet
there, two VMs of two VNets often hold the same private address, and the NICs Azure lists are not all
of them (a scale set's are not listed): nothing read on Azure proves whose such a rule is. Only what is
proven is taken off (Jonathan's decision, 19/11) — a rule under an older name goes only when the THREE
hold, and no local state is unreadable (what one holds is unknown: SEC3, as the orphan sweep):
  - the VM's own state records that rule, on that NSG, for that NIC (a placement);
  - the NIC's side of the rule (its destination inbound, its source outbound) names only addresses
    that placement recorded (`ips`, the address it had then: L26) or that the NIC holds now — each an
    address, never `*`, a range or a tag;
  - no other VM's state records that rule on that NSG: under one name, two VMs' placements meet
    (their hash met), and the rule there is either's.
Anything else is left, and said with the command that takes it off by hand: on every path — the
release (`release_partial`), the undo of a placement by its name, the reset, the unblock, the
verifications (unknown, never verified), the NSG a bare NIC left, a deleted VM. Nothing here reads Azure
but `older_undo_refusal`, which reads the one rule a placement names. The new names (128 bits) are not
concerned: only Glorfindel writes them, for one NIC.

A rule under an older name of ANOTHER NIC of the VM, on an NSG the sweep reads for one NIC and that no longer
governs the other one (INV1 takes there the other NIC's 128-bit names only), is never judged: it stays, said once by
the gesture — the release, `reset --from-azure` —, in its result and its log, its verdict unchanged (ISO30, R-C06:
`mate_left`, `mates_left`, `mates_said`); a release with nothing else to lift says it too (`verify_release` returns
it read only, `release_needed` says it). A rule a view of the same gesture takes off or judges is never said.
"""
from __future__ import annotations

import ipaddress
import logging

from glorfindel.providers.azure.nsg import _rule_name
from glorfindel.providers.azure.sdk import _enum_text


_log = logging.getLogger(__name__)
_OTHERS = ("others",)
_UNREAD = ("unread",)


def recorded_names(state: dict, blocks: list, resource_id: str = "") -> dict:
    """What this VM's own state records, by (NSG, NIC): for each placement (its isolation's by rules,
    its blocks'), the rule names it wrote and the addresses it addressed them to. The state is the
    VM's — found by its full id (SEC-H). Under `_OTHERS`: the (NSG, name) every OTHER VM's state
    records (`resource_id`, else the state's own)."""
    out: dict = {}
    rid = (resource_id or (state or {}).get("resource_id") or next(
        (e.get("resource_id") for e in blocks or [] if isinstance(e, dict) and e.get("resource_id")), "") or "")
    out[_OTHERS] = _claimed_by_others(str(rid))
    from glorfindel.response.state import unreadable_states
    out[_UNREAD] = tuple(unreadable_states())  # another VM's state unread: what it records is unknown
    placements = [p for p in (state or {}).get("placements") or [] if isinstance(p, dict)]
    placements += [p for e in blocks or [] if isinstance(e, dict) for p in e.get("placements") or []
                   if isinstance(p, dict)]
    for p in placements:
        if p.get("kind") == "quarantine" or not p.get("nic_id") or not p.get("nsg_name"):
            continue
        names = {str(n).lower() for n in (p.get("rule_in"), p.get("rule_out"), p.get("rule")) if n}
        names |= {f"{n}-out" for n in names if not n.endswith("-out")}
        ips = {_address(ip) for ip in p.get("ips") or [] if isinstance(ip, str)} - {""}
        k = ((str(p.get("nsg_rg") or "").lower(), str(p["nsg_name"]).lower()), str(p["nic_id"]).rstrip("/").lower())
        out.setdefault(k, []).append((names, ips))
    return out


def _claimed_by_others(resource_id: str) -> set[tuple]:
    """(NSG, rule name) that the local state of another VM than `resource_id` records."""
    from glorfindel.response.state import active_blocks, active_isolations
    mine = resource_id.rstrip("/").lower()
    out: set[tuple] = set()
    for e in active_isolations() + active_blocks():
        if not mine or str(e.get("resource_id") or "").rstrip("/").lower() == mine:
            continue
        for p in e.get("placements") or []:
            if not isinstance(p, dict) or p.get("kind") == "quarantine" or not p.get("nsg_name"):
                continue
            k = (str(p.get("nsg_rg") or "").lower(), str(p["nsg_name"]).lower())
            for n in (p.get("rule_in"), p.get("rule_out"), p.get("rule")):
                if n:
                    out |= {(k, str(n).lower()), (k, f"{str(n).lower().removesuffix('-out')}-out")}
    return out


def is_older_name(name: str) -> bool:
    """A name an earlier version wrote: ended (before `-out`) by 6 or 8 hex of SHA-1."""
    mark = str(name or "").lower().removesuffix("-out").rsplit("-", 1)[-1]
    return len(mark) in (6, 8) and all(c in "0123456789abcdef" for c in mark)


def _address(value: str) -> str:
    """One host address, normalized ("" for anything else: `*`, a range, a tag)."""
    text = str(value or "").strip()
    if "/" in text:
        try:
            net = ipaddress.ip_network(text, strict=False)
        except ValueError:
            return ""
        return str(net.network_address) if net.num_addresses == 1 else ""
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return ""


def _own_side(rule) -> list[str]:
    side = "destination" if _enum_text(getattr(rule, "direction", "")) == "inbound" else "source"
    single = getattr(rule, f"{side}_address_prefix", None)
    return ([single] if single else []) + list(getattr(rule, f"{side}_address_prefixes", None) or [])


def older_taken(rule, nsg_rg: str, nsg_name: str, nic_id: str, current_ips, placed: dict) -> bool:
    """The rule (under an older name of this NIC) is the NIC's to take off: its state records it on
    this NSG for this NIC, and its side of it names only addresses that placement recorded or the NIC
    holds now. See the module."""
    k = ((nsg_rg.lower(), nsg_name.lower()), nic_id.rstrip("/").lower())
    name = _rule_name(rule).lower()
    values = [_address(v) for v in _own_side(rule)]
    if not values:
        return False                       # no address on its side: every address
    if placed.get(_UNREAD):
        return False                       # a state that can't be read may record it (SEC3)
    if (k[0], name) in placed.get(_OTHERS, set()):
        return False                       # another VM's state records it there too
    now = {_address(ip) for ip in current_ips or []} - {""}
    return any(name in names and set(values) <= (ips | now) for names, ips in placed.get(k, []))


def older_judge(nsg_rg: str, nsg_name: str, nic_id: str, current_ips, placed: dict):
    """`older_taken` for one NIC's view of one NSG: `judge(rule) -> bool`."""
    return lambda rule: older_taken(rule, nsg_rg, nsg_name, nic_id, current_ips, placed)


def older_left(nsg_rg: str, nsg_name: str, rule, nic_short: str, unverified: str, placed: dict | None = None) -> str:
    """What a rule under an older name left in place says: why, and how to take it off by hand."""
    name = _rule_name(rule)
    unread = (placed or {}).get(_UNREAD) or ()
    if unread:
        more = f" (+{len(unread) - 3})" if len(unread) > 3 else ""
        why = (f"état local illisible ({', '.join(unread[:3])}{more}) : ce qu'il enregistre est inconnu, peut-être "
               "cette règle — le réparer ou le retirer à la main, puis relancer")
    else:
        why = (f"que l'état de la VM n'enregistre pas pour {nic_short} à ces adresses — rien ne prouve qu'elle "
               "est la sienne")
    return (f"{nsg_rg}/{nsg_name}/{name} laissée : nom d'une version antérieure (partagé par les cartes dont le "
            f"hash s'est rencontré), {why}. Si elle l'est : {_by_hand(nsg_rg, nsg_name, name)} ; {unverified}")


def listed_left(nsg_rg: str, nsg_name: str, rule, nic_short: str) -> str:
    """What a rule under a name without the NIC's hash says, on our quarantine NSG the subscription's listing found
    outside the configured group (QSB1, the review r1, 2): another host's VM of that name may hold that address
    there — never taken on its name and address, said with the command that takes it off by hand."""
    name = _rule_name(rule)
    return (f"{nsg_rg}/{nsg_name}/{name} left: a name without {nic_short}'s hash, on our quarantine NSG of a group "
            f"other than the configured one — another host's VM of that name may hold that address, nothing proves "
            f"it is {nic_short}'s. If it is: {_by_hand(nsg_rg, nsg_name, name)}; release not verified")


def _by_hand(nsg_rg: str, nsg_name: str, name: str) -> str:
    """The command that takes a rule left in place off by hand — one text for every rule an older name leaves."""
    return f"az network nsg rule delete -g {nsg_rg} --nsg-name {nsg_name} -n {name}"


def mate_left(nsg_rg: str, nsg_name: str, rule, mate_short: str) -> str:
    """What a rule under an older name of another NIC of the VM says, left on an NSG that no longer governs that
    NIC (ISO30, R-C06): the NSG, the rule, the NIC it is named for, why it stays, how to take it off by hand."""
    name = _rule_name(rule)
    return (f"{nsg_rg}/{nsg_name}/{name} left in place: an older name of the VM's NIC {mate_short}, on an NSG that "
            f"no longer governs it — not proven to be this VM's. If it is: {_by_hand(nsg_rg, nsg_name, name)}")


def mates_left(pairs, t: dict, into: dict, skip=frozenset()) -> None:
    """Each (rule, other NIC) of `pairs` — read on `t`'s NSG (`_mates_iso_rules`, `older_covered`) — into `into`,
    keyed (NSG rg, NSG name, rule name) in lowercase: an NSG read for two NICs says its rule once. `skip`: the keys
    the gesture judges elsewhere (the placements whose undo just failed, said there)."""
    for r, m in pairs:
        k = (t["nsg_rg"].lower(), t["nsg_name"].lower(), _rule_name(r).lower())
        if k not in skip:
            into.setdefault(k, mate_left(t["nsg_rg"], t["nsg_name"], r, m["nic_short"]))


def mates_seen(pairs, t: dict, found: dict, stuck, judged) -> None:
    """One view of the release (ISO30, review r1): `pairs` into `found` (mates_left), then each rule of `judged` —
    what that view takes off or judges: its NIC's, another NIC's under its mark, the unproven — None there: a rule
    one view takes off is never said « left in place » from another's reading (two NICs of one short name)."""
    mates_left(pairs, t, found, stuck)
    found.update(dict.fromkeys((t["nsg_rg"].lower(), t["nsg_name"].lower(), _rule_name(r).lower()) for r in judged))


def mate_older(conn, vm_name: str, t: dict, m: dict, hashed: set, covered: set) -> set[str]:
    """The OLDER names (lowercase) of the VM's other NIC `m` on `t`'s NSG (`_mates_iso_rules`, ISO30, R-C06): before
    SEC-H — unless `m` is in `covered` (lowercase ids: bare, judged by its search away from it, D80) — and before
    L24; never one under its 128-bit mark (`hashed`, INV1 takes those), nor one of `t`'s own names."""
    older = [] if m["nic_id"].rstrip("/").lower() in covered else [*conn._older_rule_bases(
        "glorfindel-iso", vm_name, m["nic_short"], m["nic_id"])]
    older.append(conn._legacy_rule_base("glorfindel-iso", vm_name, m["nic_short"], m["nic_id"]))
    return ({n.lower() for b in older for n in (b, f"{b}-out")} - hashed
            - {n.lower() for n in conn._isolation_names_for_target(vm_name, t)})


def mates_said(found: dict, gesture: bool, judged=frozenset()) -> list[str]:
    """What `found` (mates_left) says, but a rule another view of the gesture judged since (`judged`, keys as
    `found`'s: a NIC's own reading of that NSG out of its sight); in the log once, at a gesture — never a dry run's
    preview. The verdict is not the caller's to change for it: a rule said here is no failure (ISO30). A key whose
    sentence is None was judged by a view of the gesture (taken, kept, said there): never said here (review r1)."""
    said = [s for k, s in found.items() if s and k not in judged]
    for line in said if gesture else ():
        _log.warning("%s", line)
    return said


def older_undo_refusal(network, nsg_rg: str, nsg_name: str, name: str, nic_id: str, nic_short: str,
                       placed: dict, unverified: str) -> str:
    """Before a placement's rule is taken off by its name: "" to go on; else why it stays (said). Only
    for an older name — the rule under it read and judged (`older_taken`): written over since by a
    homonym whose hash met, it is no longer the placement's. Gone (404): nothing to take off."""
    if not is_older_name(name):
        return ""
    from glorfindel.providers.azure.sdk import _is_not_found
    try:
        rule = network.security_rules.get(nsg_rg, nsg_name, name)
    except Exception as exc:
        if _is_not_found(exc):
            return ""
        return f"{nsg_rg}/{nsg_name}/{name} : règle d'un nom d'une version antérieure illisible ({str(exc)[:120]}), {unverified}"
    if older_taken(rule, nsg_rg, nsg_name, nic_id, (), placed):
        return ""
    return older_left(nsg_rg, nsg_name, rule, nic_short, unverified, placed)
