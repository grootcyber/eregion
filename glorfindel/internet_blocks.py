"""The expiry of a block of an Internet address (BLK1, #1479; decision of Jonathan, 02/12): judged by the
watch, lifted under its VM's lock (glorfindel/internet_lift.py), said in the VM's thread, traced.

On the bench, 51 blocks of Internet addresses sat on bree for 19 days, never lifted: a block of the
Internet had no end, the rules of an NSG pile up (Azure's limits page, read on 07/12/2026, says 2,000
per NSG — not measured, docs/design/blocage-groupe.md §10), and an address of the Internet changes hands.
Now:

- **7 days after the last detection of the address** (`EXPIRY_S`), its block is lifted: the last
  detection is the latest of the block's own moment (`blocked_at`) and of the address's noted detection
  (glorfindel/internet_seen.py) — or, the address absent from the store, of the store's floor (`since`:
  an absence says "not seen since the store notes", never "never seen"; a moment older than the floor read
  as it) — **each new detection renews it**, wherever it is seen;
- **a cap of guard, `CAP_PER_NSG` blocks per NSG** (200, 400 rules, well under Azure's 2,000): past it, the oldest blocks of the
  Internet on that NSG (the last detection the furthest) are lifted, and said, until it holds 200 —
  counted as the pairs of rules every recorded block places there (`active_blocks()`), the exposed zone's
  included, whatever their address; a perimeter's pair, shared by the VMs of a subnet, counted once and
  taken off as one (all its holders with it, BLK1c; the unit stopped at its first member not lifted at the
  re-judgement, the rest kept and said, review r1). Never one block more than the excess needs — but an
  entry that places two pairs on one NSG (several NICs) takes both off, one pair beyond the excess at most.
  Only the blocks of the Internet are lifted for the cap; an NSG past it with none left — all of the exposed
  zone, placed by hand — is said in the log, once until it changes.

**The pass that gives the store its floor lifts nothing** (a first deployment, a store deleted or of the
former shape: `table` says it `born`), **the cap included**: the blocks already placed fall 7 days after
it at the earliest, and the cap is applied from the next pass (BLK1c).

**A block placed by hand never expires alone** (BLK1c): `glorfindel block` (glorfindel/gestures.py,
`contain`) writes `placed_by: manual` on its entry at the placement, kept when the watch blocks the address
again; the expiry and the cap read it — the block counted for the cap, never lifted by Glorfindel alone. An
entry without it (placed before BLK1c, or by the watch) keeps BLK1's behaviour. **A block approved on a card
is not marked**: the watch carries out a signed human request (glorfindel/queue_watch.py) without writing
its provenance, so it expires as a block of the watch (review r1, 3; marking it waits for Jonathan's call).

**A pair shared is lifted only with all its holders** (review r1, 1): a perimeter's block named by two VMs
(one pair on the subnet's NSG) — before a lift, under its VM's lock, every other entry that names one of its
pairs is read again: one placed by hand, of the exposed zone or not of the Internet, or (for the expiry) not
yet due → the lift `kept`, said once in the VM's thread and traced; the pair falls with its last holder. A
limit: the other holder's VM lock is not held — a gesture marking it by hand between that reading and the
deletion is not seen.

A block of the Internet is a block whose entry (~/.glorfindel/blocks/<vm>.json) carries no mark of the
exposed zone (SEC2c, glorfindel/exposed_blocks.py: 24 h, unchanged), on Azure, of an address the layers
of the policy leave to the Internet (`policy.protection`: no platform, `never_block` — the private ranges
shipped —, expected origin, exposed zone nor client's network): never an internal address. A list of the
client's network that can't be trusted holds no lift: a block placed as one of the Internet is lifted as
one. The groups of addresses (CIDR) come after the 1.0.

**What a lift deletes**: the connector's own unblock (`unblock_ip`), as `glorfindel unblock` — every rule
of the address its entry names, and every block rule of the address on the NSGs of the VM's NICs (its
sweep, the guards of I4B kept) — and on **every NSG of the subscription** when a NIC has no NSG of its
own (N1224b) or isn't placed, or the VM is gone: never a rule that is not Glorfindel's, but more than the
entry names. `lift_unreadable` reads ahead the VM, its NICs' NSGs and the NSGs the entry names, not the
subscription's list: what only reads at the deletion gives a partial lift (`failed`), said, traced and tried again at the next pass — I4B removes only
on a positive read (review r1, 4). Each pass of the watch's housekeeping (about every minute,
`expiry_pass`), in a thread of its own: each block due judged again and lifted under its VM's lock
(glorfindel/internet_lift.py: the policy read again, the cap counted again, the pair's other holders read
again, nothing deleted on what can't be read), said in the VM's thread, the watch's log, and
~/.glorfindel/internet_lifts.jsonl.

**What it can't read, it never lifts by expiry**: the last-detection store unreadable (its floor
included: every lift by expiry held, said), an address's moment unreadable, the block's own moment
(`blocked_at`) unreadable whatever the store notes, glorfindel-config.yaml unreadable (the pass lifts
nothing, said), the VM or an NSG the block may lie on unreadable (the lift held, every rule kept, said once
in the VM's thread). The cap still holds an NSG past 200: there, a block whose age can't be read goes
first. **A lift that fails** (Azure refuses, the watch read-only, a list that can't be read) keeps the entry —
its rules keep blocking — is said once per block, and tried again at each pass until it passes or a human
lifts it. **A rule the unblock keeps on purpose** (I4B, I5Q: one of ours turned into an allow that another
VM's flows hang on) is no failure (ISO26): the lift `kept`, said on a card of its own with the gesture, and
it rests — tried again after 5 minutes, then less often, every hour at most (`internet_lift.resting`); while
it rests, the expiry and the cap pass over it, never waiting for it.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from glorfindel import internet_lift
from glorfindel.internet_seen import EXPIRY_S, address

logger = logging.getLogger("glorfindel.internet_blocks")

CAP_PER_NSG = 200
BY_HAND = "manual"                  # `placed_by` of a block placed by a human's gesture: never lifted alone
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _when(text) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def recorded() -> list[dict]:
    """The recorded blocks of a VM (a cheap local read: no Azure call, no thread, when there are none) —
    the exposed zone's included: they count for the cap, an NSG past it all of theirs said (BLK1c)."""
    from glorfindel.actions import active_blocks
    return [b for b in active_blocks() if b.get("resource_id")]


def of_internet(entry: dict, cfg, snap) -> bool:
    """A block of the Internet: no mark of the exposed zone, on Azure, an address the policy's layers leave
    to the Internet. Raises when glorfindel-config.yaml can't be read (nothing judged then)."""
    from glorfindel.response.policy import exposed_applies, protection
    rid, ip = str(entry.get("resource_id") or ""), str(entry.get("ip") or "")
    if "exposed" in entry or "/" not in rid or not exposed_applies(rid) or not address(ip):
        return False
    return protection(ip, cfg, snap).layer == ""


def last_detection(entry: dict, seen: dict, now: datetime) -> tuple[datetime | None, str]:
    """(the block's last detection: the latest of its own moment and of its address's noted detection —
    the store's floor when it notes none —, "") — (None, why) when either can't be read: a `blocked_at`
    unreadable holds it whatever the store notes."""
    from glorfindel.internet_seen import last_seen
    noted, why = last_seen(address(entry.get("ip")), seen, now)
    placed = _when(entry.get("blocked_at"))
    if why:
        return None, why
    if placed is None:
        return None, "its moment unreadable"
    return max(placed, noted), ""


def due(entry: dict, seen: dict, now: datetime) -> str:
    """Why this block of the Internet expires now — "" when not yet, or when its last detection can't be
    read (never lifted by expiry on what nobody can read)."""
    last, _why = last_detection(entry, seen, now)
    if last is None or now < last + timedelta(seconds=EXPIRY_S):
        return ""
    said = last.astimezone(timezone.utc).isoformat()[:16].replace("T", " ")
    return f"7 days without a detection of the address (the last {said} UTC)"


def _pairs(entry: dict) -> set[tuple[str, str]]:
    """The pairs of rules the entry places: (its NSG, the pair's inbound name), lower-cased. A grouped pair
    (BLK2b1, `grouped` on its placement) holds every address its VM blocks there: each counts as its own pair
    (§10, `@<the VM>|<the address>`) — never one for all, never lifted with the others: lifting one address
    rewrites the list without it, it takes no other address off. During a migration (BLK2b4), the old pair per
    address beside the grouped pair on the same NSG is the same address: counted once (M2595)."""
    own = f"@{entry.get('resource_id') or ''}|{entry.get('ip') or ''}".lower()
    placed = [p for p in entry.get("placements") or [] if isinstance(p, dict) and p.get("nsg_name") and p.get("rule")]
    grouped = {(f"{p.get('nsg_rg')}/{p.get('nsg_name')}".lower(), str(p["rule"]).lower())
               for p in placed if p.get("grouped")}
    pairs = {(f"{p.get('nsg_rg')}/{p.get('nsg_name')}".lower(), str(p.get("rule")).lower()) for p in placed}
    if entry.get("nsg") and entry.get("rule"):
        pairs.add((str(entry["nsg"]).lower(), str(entry["rule"]).lower()))
    lists = _perimeter_pairs(entry, pairs)
    grouped |= {(nsg, rule) for nsg, rule in pairs if any(nsg == g for g, _ in grouped)}   # BLK2b4: a coexistence
    pairs |= lists                    # BLK2b3: an address of a perimeter list, after the coexistence (never the VM's)
    return {(nsg, own) if (nsg, rule) in grouped else (nsg, rule) for nsg, rule in pairs}


def _perimeter_pairs(entry: dict, pairs: set) -> set[tuple[str, str]]:
    """BLK2b3: the NSG's perimeter list holds every address of the subnet's perimeters — each counts as its own
    pair (`<the list>|<the address>`), shared by the entries that hold that address there (BLK1c), never by the
    others; taken out of `pairs`. Its intention (`perimeter_on`) and the pair per address it took over
    (`perimeter_from`) count too, while they are noted."""
    from glorfindel.providers.azure.grouped_names import is_perimeter_list
    for x in (entry.get("perimeter_on"), entry.get("perimeter_from")):
        if isinstance(x, dict) and x.get("nsg") and x.get("rule"):
            pairs.add((str(x["nsg"]).lower(), str(x["rule"]).lower()))
    lists = {(nsg, rule) for nsg, rule in pairs if is_perimeter_list(rule)}
    pairs -= lists
    return {(nsg, f"{rule}|{str(entry.get('ip') or '').lower()}") for nsg, rule in lists}


def _age(entry: dict, seen: dict | None, now: datetime) -> datetime:
    """The cap's order: its last detection (the store unreadable: its own moment) — one that can't be read
    first."""
    if seen is None:
        return _when(entry.get("blocked_at")) or _EPOCH
    return last_detection(entry, seen, now)[0] or _EPOCH


def _unit(e: dict, holders: dict, eligible: dict, by_id: dict) -> list[dict]:
    """`e` and every block that shares a pair with it, step by step (a perimeter's pair, named by the
    entries of the VMs of a subnet): lifted together, their pairs taken off whole — [] when one of them may
    not be lifted (of the exposed zone, placed by hand, already taken): its pair stays, lifting `e` alone
    would take no pair off the NSG (BLK1c)."""
    unit, todo = {id(e): e}, [e]
    while todo:
        for pair in _pairs(todo.pop()):
            for other in holders.get(pair[0], {}).get(pair, ()):
                if other not in unit:
                    if other not in eligible:
                        return []
                    unit[other] = by_id[other]
                    todo.append(by_id[other])
    return list(unit.values())


def over_cap(entries: list[dict], internet_entries: list[dict], taken: set[int], seen: dict | None,
             now: datetime) -> tuple[list[tuple[dict, str, str]], list[str]]:
    """(the blocks of the Internet to lift so that no NSG holds more than `CAP_PER_NSG` pairs — the oldest
    first, each with every block sharing a pair with it: `(entry, why, its NSG)` —, the NSGs left past the
    cap with no block of the Internet to lift): every recorded block's pairs counted (`entries`), a pair
    shared counted once, the blocks already taken (`taken`, by `id`) counted as gone."""
    holders: dict[str, dict[tuple, set[int]]] = {}
    by_id = {id(e): e for e in entries}
    for e in entries:
        if id(e) not in taken:
            for nsg, rule in _pairs(e):
                holders.setdefault(nsg, {}).setdefault((nsg, rule), set()).add(id(e))
    eligible = {id(e) for e in internet_entries if id(e) not in taken}
    order = sorted((e for e in internet_entries if id(e) not in taken), key=lambda e: _age(e, seen, now))
    out: list[tuple[dict, str, str]] = []
    stuck: list[str] = []
    for nsg in sorted(holders):
        while len(holders[nsg]) > CAP_PER_NSG:
            unit = next((u for e in order if id(e) in eligible and any(n == nsg for n, _ in _pairs(e))
                         and (u := _unit(e, holders, eligible, by_id))), None)
            if unit is None:
                stuck.append(f"{nsg} ({len(holders[nsg])})")
                break
            why = f"cap of {CAP_PER_NSG} blocks on NSG {nsg} passed ({len(holders[nsg])} placed): the oldest lifted"
            for victim in unit:
                out.append((victim, why, nsg))
                taken.add(id(victim))
                eligible.discard(id(victim))
                for pair in _pairs(victim):
                    holders.get(pair[0], {}).pop(pair, None)
    return out, stuck


_stuck_said = ""                    # the NSGs past the cap with nothing to lift, said once until it changes


def _say_stuck(stuck: list[str]) -> None:
    global _stuck_said
    said = ", ".join(stuck)
    if said and said != _stuck_said:
        logger.warning("NSG over the cap of %d blocks, none of the Internet's left to lift: %s", CAP_PER_NSG, said)
    _stuck_said = said


def expiry_pass(connector, now: datetime | None = None) -> list[dict]:
    """Each block of the Internet due — expired, or past its NSG's cap — lifted and said
    (glorfindel/internet_lift.py): `[{vm, ip, why, kind, outcome, detail}]` (`kind`: expiry, cap, or held:
    nothing judged, why in `why`). The pass that gives the store its floor lifts nothing, the cap included.
    Never raises for one entry: the others are still read."""
    from glorfindel.client_network import load
    from glorfindel.config import load_glorfindel_config
    from glorfindel.internet_seen import Unreadable, table
    every = recorded()                                    # the cap counts them all, the exposed zone's too
    if not every:
        return []
    now = now or datetime.now(timezone.utc)
    try:
        cfg, snap = load_glorfindel_config(), load(now)
        ours = [e for e in every if e.get("placed_by") != BY_HAND and of_internet(e, cfg, snap)]
    except Exception as exc:
        return [_held(f"glorfindel-config.yaml unreadable ({type(exc).__name__}): no block of the Internet judged")]
    report, plan = [], []
    try:
        seen = table(now)
    except Unreadable as exc:
        seen = None
        report.append(_held(f"internet_seen.json unreadable ({exc}): no lift by expiry"))
    if seen is not None and seen.get("born"):
        return report                  # the floor written now: nothing lifted at this pass, not even for the cap
    waiting = internet_lift.resting(every, now)           # ISO26: a lift kept on purpose rests, counted, passed over
    ours = [e for e in ours if id(e) not in waiting]
    if seen is not None:
        plan = [(e, why, "expiry", "") for e in ours if (why := due(e, seen, now))]
    taken = {id(e) for e, *_ in plan}
    capped, stuck = over_cap(every, ours, taken, seen, now)
    resting_on = {n for e in every if id(e) in waiting for n, _ in _pairs(e)}       # ISO26: said so
    stuck = [f"{s}, a lift kept on purpose resting until its next try" if s.split(" (")[0] in resting_on else s
             for s in stuck]
    _say_stuck(stuck)
    plan += [(e, why, "cap", nsg) for e, why, nsg in capped]
    return report + internet_lift.lift_all(connector, plan, now)


def _held(why: str) -> dict:
    return {"vm": "", "ip": "", "why": why, "kind": "held", "outcome": "held", "detail": ""}
