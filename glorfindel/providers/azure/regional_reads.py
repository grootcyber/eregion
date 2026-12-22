"""VRS1 (#2143): `verify_release` and `reset --from-azure`, without state, look for our quarantine NSG of each NIC's
region where the release looks (INV18, QSB1 — the maintainer's decisions of 20/12, « the release always reads our
quarantine », and 21/12, « search the whole subscription »).

The case: a NIC taken out of our quarantine by a redeploy or by hand, its NSG back, its state lost, a pair of its
isolation left on our quarantine NSG of its region — in the configured group, or in another after
`isolation.quarantine_rg` changed. The release finds it there (`_regional_quarantines`); but `glorfindel release` and
the queue ask `verify_release` first (`gestures.release_needed`): it read only the NSGs the NIC carries, said
`verified: True`, the state was cleared, « nothing to release » said, the release never called — the pair stayed.
`reset --from-azure` had the same blind spot: `swept`, the pair left.

So, without state — no placement, no older version's record, as the release reads it —, both read the same NSGs the
release reads, through the same reads (`_regional_quarantines`: the configured group's by name, then the
subscription's listing, once per gesture, shared with D80's search through `guard`): a pair the NIC's hash proves is
still there for the verification, taken off by the reset; an older name nothing proves, or on a quarantine NSG the
listing found outside the configured group a name without the hash (`Listed`), said with its command, never written.
A read that fails is said: never `verified: True`, never `swept`. An NSG of that name without our tag is never read
(Q6), said beside the verdict (RET1's `Note`). Where to look is never read from a block entry: the region of each NIC
and our tag say it.

VRS2 (#2174, the maintainer's decision of 22/12, « read as the release »): with a state, they read what the release
reads by that state — our quarantine NSG of the configured group, by name, for each NIC whose quarantine the state does
not name (`_quarantines_left`), never the subscription's listing (QSB1: the release without state alone lists it). The
case: a re-isolation by rules (`GLORFINDEL_QUARANTINE_NSG=0`, `isolation.quarantine_nsg: false`, our quarantine refused
by a policy) after a first one in our quarantine whose state was lost, the NICs put back on their NSGs: a state that
names no quarantine, the first isolation's pairs left on ours — the reset said `swept` and left them, the verification
never saw them, while the release took them off (N1222a's limit). A state that names our quarantine of the configured
group reads nothing more: its placements say where the release put its rules.
"""
from __future__ import annotations

from glorfindel.providers.azure.nsg import _rule_name
from glorfindel.providers.azure.older_names import listed_left, older_left
from glorfindel.providers.azure.quarantine_origin import Listed, Note
from glorfindel.response.legacy_state import _older_record

REGIONAL_WHY = "our quarantine NSG of its region, which no state names"


def regional_stateless(state: dict) -> bool:
    """A gesture without state, as the release reads it (QSB1): no placement, no older version's record — it alone
    lists the subscription for our quarantine of the region; with a state, each gesture reads the configured group's
    alone, unless the state names its quarantine there (VRS2). The release asks it too (`release.py`, SUI4): one
    expression for the three gestures, never two that drift apart."""
    return "placements" not in state and not _older_record(state)


def looked_at(views: list[dict]) -> list[tuple]:
    """(group, name, NIC id), lowercase, of each view: those `regional_views` does not hand twice."""
    return [(v["nsg_rg"].lower(), v["nsg_name"].lower(), v["nic_id"].rstrip("/").lower()) for v in views]


def regional_views(conn, targets: list[dict], state: dict, vm_rg: str, guard: dict, said: list, notes: dict,
                   looked=(), cache: dict | None = None) -> list[dict]:
    """Each NIC seen from our quarantine NSG of its region that the release by this state would search — the
    configured group's, unless the state names its quarantine there, and without state each group's the subscription's
    listing finds (`listed`: the NIC's hash alone proves a rule there) —, as an NSG shared with other VMs, out of the
    NIC's sight (VRS1, VRS2). What failed into `said` (each line
    once), RET1's notes into `notes` (keyed as the release keys them). `looked`: (group, name, NIC id) lowercase,
    the views the caller reads already; `cache`, the rules those reads found, keyed as `_list_rules` keys them."""
    stateless = regional_stateless(state)          # VRS2: a state read as the release reads it, its listing alone
    regional, failed = conn._regional_quarantines(targets, vm_rg, conn._quarantines_left(state),
                                                  {} if cache is None else cache, guard,
                                                  listing=stateless)
    notes.update({("q6", str(s)): str(s) for s in failed if isinstance(s, Note)})
    said += [s for s in dict.fromkeys(failed) if not isinstance(s, Note) and s not in said]
    seen = {tuple(x) for x in looked}
    views: list[dict] = []
    for t0 in targets:
        nid = t0["nic_id"].rstrip("/").lower()
        for q in regional.get(nid, ()):
            k = (q[0].lower(), q[1].lower(), nid)
            if k in seen:
                continue
            seen.add(k)
            views.append({**t0, "nsg_rg": q[0], "nsg_name": q[1], "scope": "nic", "shared_nsg": True,
                          "ip_scoped": True, "out_of_sight": REGIONAL_WHY,
                          **({"listed": True} if isinstance(q, Listed) else {})})     # its hash alone (QSB1)
    return views


def regional_seen(conn, vm_name: str, targets: list[dict], state: dict, vm_rg: str, guard: dict, cache: dict,
                  placed: dict, notes: dict) -> tuple[list[str], list[str]]:
    """verify_release's: the rules of each NIC on our quarantine NSG of its region, found as the release finds them,
    nothing taken off. (still there, unknown): a pair the hash proves (or, in the configured group, an older name the
    state proves) is still there; an older name nothing proves, a name without the hash on the listing's, a read that
    fails — unknown, each with what to do. Never `verified: True` on any of them."""
    unknown: list[str] = []
    looked = looked_at(conn._out_of_sight_views(targets, state))
    still: list[str] = []
    for view in regional_views(conn, targets, state, vm_rg, guard, unknown, notes, looked, cache):
        q_rg, q_name, nic = view["nsg_rg"], view["nsg_name"], view["nic_short"]
        rules = conn._list_rules(cache, q_rg, q_name)
        if rules is None:
            unknown.append(f"{nic}: {q_rg}/{q_name}, {REGIONAL_WHY}: rules unreadable, release not verified")
            continue
        unproven: list = []
        own = conn._iso_rules_on(vm_name, view, rules, placed, unproven)
        unhashed = conn._unhashed(vm_name, view, own, bool(view.get("listed")))    # the listing's: the hash alone
        still += [f"{nic}:{_rule_name(r)} (on {q_rg}/{q_name}, {REGIONAL_WHY})" for r in own if r not in unhashed]
        unknown += [older_left(q_rg, q_name, r, nic, "release not verified", placed) for r in unproven]
        unknown += [listed_left(q_rg, q_name, r, nic) for r in unhashed]
    return still, unknown
