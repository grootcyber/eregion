"""The expiry of a block of an Internet address (BLK1, #1479; decision of Jonathan, 02/12): lifted by the
watch, said in the VM's thread, traced.

On the bench, 51 blocks of Internet addresses sat on bree for 19 days, never lifted: a block of the
Internet had no end, the rules of an NSG pile up (Azure holds 1000 per NSG), and an address of the
Internet changes hands. Now:

- **7 days after the last detection of the address** (`EXPIRY_S`), its block is lifted: the last
  detection is the latest of the block's own moment (`blocked_at`) and of the address's noted detection
  (glorfindel/internet_seen.py) — or, the address absent from the store, of the store's floor (`since`:
  an absence says "not seen since the store notes", never "never seen") — **each new detection renews
  it**, wherever it is seen. A first deployment lifts nothing at its first pass: the blocks already placed
  fall 7 days after it;
- **a cap of guard, `CAP_PER_NSG` blocks per NSG** (200, 400 rules): past it, the oldest blocks of the
  Internet on that NSG (the last detection the furthest) are lifted, and said, until it holds 200 —
  counted as the pairs of rules every recorded block places there (`active_blocks()`), the exposed zone's
  included, whatever their address; a perimeter's pair, shared by the VMs of a subnet, counted once. Only
  the blocks of the Internet are lifted for the cap; an NSG past it with none left is said in the log,
  once until it changes.

A limit, said: a perimeter's block shared by two VMs (one pair, named by both entries) — the expiry of
one entry takes the pair off, which the other still names; the reassertion places it again, with a card of
drift.

A block of the Internet is a block whose entry (~/.glorfindel/blocks/<vm>.json) carries no mark of the
exposed zone (SEC2c, glorfindel/exposed_blocks.py: 24 h, unchanged), on Azure, of an address the layers
of the policy leave to the Internet (`policy.protection`: no platform, `never_block` — the private ranges
shipped —, expected origin, exposed zone nor client's network): never an internal address. A list of the
client's network that can't be trusted holds no lift: a block placed as one of the Internet is lifted as
one. The groups of addresses (CIDR) come after the 1.0.

Each pass of the watch's housekeeping (about every minute, `expiry_pass`), in a thread of its own: each
block due is lifted under its VM's lock, its entry read again and judged again there (the same block —
its `blocked_at` —, still of the Internet, and for an expiry still due: a detection noted since keeps it),
by the connector's own unblock (`unblock_ip`: only the rules its entry names, the guards of I4B kept —
never a rule that is not Glorfindel's). Said in the VM's thread (glorfindel/vm_notices.py: one notice
per VM and per pass for the lifts, one per block for a failure), in the watch's log, and traced, one line
per lift or failure, in ~/.glorfindel/internet_lifts.jsonl (`TRACE_FILE`, the latest `TRACE_KEPT`).

**What it can't read, it never lifts by expiry**: the last-detection store unreadable (its floor
included: every lift by expiry held, said), an address's moment unreadable, the block's own moment
(`blocked_at`) unreadable whatever the store notes, glorfindel-config.yaml unreadable (the pass lifts
nothing, said). The cap still holds an NSG past 200: there, a block whose age can't be read goes first.
**A lift that fails** (Azure refuses, a rule held back, the watch read-only) keeps the entry — its rules
keep blocking — is said once per block, and tried again at each pass until it passes or a human lifts it.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glorfindel.internet_seen import EXPIRY_S, address

logger = logging.getLogger("glorfindel.internet_blocks")

CAP_PER_NSG = 200
LIFTED_KIND = "internet_block_lifted"
FAILED_KIND = "internet_block_lift_failed"
TRACE_FILE = Path.home() / ".glorfindel" / "internet_lifts.jsonl"
TRACE_KEPT = 5000
_LOCK_WAIT_S = 30
_SAID_MAX = 20                      # the addresses a notice names; the rest in the log and the trace
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _when(text) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def recorded() -> list[dict]:
    """The recorded blocks with no mark of the exposed zone (a cheap local read: no Azure call, no thread,
    when there are none)."""
    from glorfindel.actions import active_blocks
    return [b for b in active_blocks() if "exposed" not in b and b.get("resource_id")]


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
    return f"7 days without a detection of the address (the last {last.isoformat()[:16].replace('T', ' ')} UTC)"


def _pairs(entry: dict) -> set[tuple[str, str]]:
    """The pairs of rules the entry places: (its NSG, the pair's inbound name), lower-cased."""
    out = {(f"{p.get('nsg_rg')}/{p.get('nsg_name')}".lower(), str(p.get("rule")).lower())
           for p in entry.get("placements") or [] if isinstance(p, dict) and p.get("nsg_name") and p.get("rule")}
    if entry.get("nsg") and entry.get("rule"):
        out.add((str(entry["nsg"]).lower(), str(entry["rule"]).lower()))
    return out


def _age(entry: dict, seen: dict | None, now: datetime) -> datetime:
    """The cap's order: its last detection (the store unreadable: its own moment) — one that can't be read
    first."""
    if seen is None:
        return _when(entry.get("blocked_at")) or _EPOCH
    return last_detection(entry, seen, now)[0] or _EPOCH


def over_cap(entries: list[dict], internet_entries: list[dict], taken: set[int], seen: dict | None,
             now: datetime) -> tuple[list[tuple[dict, str]], list[str]]:
    """(the blocks of the Internet to lift so that no NSG holds more than `CAP_PER_NSG` pairs — the oldest
    first —, the NSGs left past the cap with no block of the Internet to lift): every recorded block's
    pairs counted (`entries`), the blocks already taken (`taken`, by `id`) counted as gone."""
    holders: dict[str, dict[tuple, set[int]]] = {}
    for e in entries:
        if id(e) not in taken:
            for nsg, rule in _pairs(e):
                holders.setdefault(nsg, {}).setdefault((nsg, rule), set()).add(id(e))
    order = sorted((e for e in internet_entries if id(e) not in taken), key=lambda e: _age(e, seen, now))
    out: list[tuple[dict, str]] = []
    stuck: list[str] = []
    for nsg in sorted(holders):
        while len(holders[nsg]) > CAP_PER_NSG:
            victim = next((e for e in order if id(e) not in taken and any(n == nsg for n, _ in _pairs(e))), None)
            if victim is None:
                stuck.append(f"{nsg} ({len(holders[nsg])})")
                break
            out.append((victim, f"cap of {CAP_PER_NSG} blocks on NSG {nsg} passed ({len(holders[nsg])} placed): "
                                "the oldest lifted"))
            taken.add(id(victim))
            for pair in _pairs(victim):
                held = holders.get(pair[0], {}).get(pair)
                if held is not None:
                    held.discard(id(victim))
                    if not held:
                        del holders[pair[0]][pair]
    return out, stuck


_stuck_said = ""                    # the NSGs past the cap with nothing to lift, said once until it changes


def _say_stuck(stuck: list[str]) -> None:
    global _stuck_said
    said = ", ".join(stuck)
    if said and said != _stuck_said:
        logger.warning("NSG over the cap of %d blocks, none of the Internet's left to lift: %s", CAP_PER_NSG, said)
    _stuck_said = said


def expiry_pass(connector, now: datetime | None = None) -> list[dict]:
    """Each block of the Internet due — expired, or past its NSG's cap — lifted and said:
    `[{vm, ip, why, kind, outcome, detail}]` (`kind`: expiry, cap, or held: nothing lifted, why in
    `why`). Never raises for one entry: the others are still read."""
    from glorfindel.actions import active_blocks
    from glorfindel.client_network import load
    from glorfindel.config import load_glorfindel_config
    from glorfindel.internet_seen import Unreadable, table
    every = [b for b in active_blocks() if b.get("resource_id")]       # the cap counts them all
    entries = [b for b in every if "exposed" not in b]
    if not entries:
        return []
    now = now or datetime.now(timezone.utc)
    try:
        cfg, snap = load_glorfindel_config(), load(now)
        ours = [e for e in entries if of_internet(e, cfg, snap)]
    except Exception as exc:
        return [_held(f"glorfindel-config.yaml unreadable ({type(exc).__name__}): no block of the Internet judged")]
    report, plan = [], []
    try:
        seen = table(now)
    except Unreadable as exc:
        seen = None
        report.append(_held(f"internet_seen.json unreadable ({exc}): no lift by expiry"))
    if seen is not None:
        plan = [(e, why, "expiry") for e in ours if (why := due(e, seen, now))]
    taken = {id(e) for e, _, _ in plan}
    capped, stuck = over_cap(every, ours, taken, seen, now)
    _say_stuck(stuck)
    plan += [(e, why, "cap") for e, why in capped]
    lifts = [_lift(connector, e, why, kind, now) for e, why, kind in plan]
    _said(lifts, now)
    return report + lifts


def _held(why: str) -> dict:
    return {"vm": "", "ip": "", "why": why, "kind": "held", "outcome": "held", "detail": ""}


def _lift(connector, entry: dict, why: str, kind: str, now: datetime) -> dict:
    """Under the VM's lock, the entry read again and judged again: lifted only when the block it holds now
    is the one judged — still without a mark of the exposed zone, the same `blocked_at`, and for an expiry
    still due (a detection noted since renews it)."""
    from glorfindel.actions import _load_block_entries, _vm_lock
    from glorfindel.internet_seen import Unreadable, table
    from glorfindel.response.policy import _first_line
    vm, ip, rid = entry["vm_name"], entry.get("ip", ""), entry["resource_id"]
    base = {"vm": vm, "ip": ip, "why": why, "kind": kind, "resource_id": rid, "blocked_at": entry.get("blocked_at")}
    try:
        with _vm_lock(vm, timeout=_LOCK_WAIT_S):
            cur = next((e for e in _load_block_entries(rid) if e.get("ip") == ip), None)
            if cur is None:
                return {**base, "outcome": "gone", "detail": "lifted meanwhile"}
            if "exposed" in cur:
                return {**base, "outcome": "renewed", "detail": "of the exposed zone since"}
            if cur.get("blocked_at") != entry.get("blocked_at"):
                return {**base, "outcome": "renewed", "detail": "a new block since"}
            if kind == "expiry":
                try:
                    if not due(cur, table(now), now):
                        return {**base, "outcome": "renewed", "detail": "a detection of the address since"}
                except Unreadable as exc:
                    return {**base, "outcome": "held", "detail": f"internet_seen.json unreadable ({exc})"}
            try:
                out = connector.unblock_ip(ip, rid)
            except Exception as exc:
                out = {"status": "error", "failed": [f"{type(exc).__name__}: {_first_line(exc)}"]}
    except TimeoutError:
        return {**base, "outcome": "busy", "detail": "VM busy: next pass"}
    if out.get("status") in ("unblocked", "not_found"):
        return {**base, "outcome": "lifted", "detail": str(out.get("status"))}
    failed = "; ".join(str(f) for f in out.get("failed") or []) or str(out.get("status") or "?")
    return {**base, "outcome": "failed", "detail": failed[:600]}


def _said(lifts: list[dict], now: datetime) -> None:
    """The lifts and the failures traced, logged, and said in their VM's thread. Never raises: a trace or
    a notice that can't be written is logged — the lift is done, its rules gone from Azure."""
    done = [r for r in lifts if r["outcome"] in ("lifted", "failed")]
    for r in done:
        logger.warning("block of %s on %s %s (%s): %s", r["ip"], r["vm"],
                       "lifted by Glorfindel alone" if r["outcome"] == "lifted" else "not lifted, its lift failed",
                       r["why"], r["detail"])
    try:
        _trace(done, now)
    except OSError as exc:
        logger.warning("lifts of Internet blocks not traced (%s)", exc)
    by_vm: dict[str, list[dict]] = {}
    for r in done:
        by_vm.setdefault(r["resource_id"], []).append(r)
    for rid, rows in by_vm.items():
        try:
            _notice(rid, [r for r in rows if r["outcome"] == "lifted"], now)
            for r in (r for r in rows if r["outcome"] == "failed"):
                _notice_failed(rid, r)
        except OSError as exc:
            logger.warning("lift of Internet blocks on %s not said (%s)", rid.rsplit("/", 1)[-1], exc)


def _trace(rows: list[dict], now: datetime) -> None:
    if not rows:
        return
    from glorfindel.response.state import _atomic_write_text
    try:
        kept = TRACE_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        kept = []
    kept += [json.dumps({"at": now.isoformat(), **r}, default=str) for r in rows]
    TRACE_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _atomic_write_text(TRACE_FILE, "\n".join(kept[-TRACE_KEPT:]) + "\n")


def _key(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).lower().encode()).hexdigest()[:16]


def _notice(rid: str, rows: list[dict], now: datetime) -> None:
    """One notice per VM and per pass: the blocks of the Internet it lifted, each with why."""
    if not rows:
        return
    from glorfindel import vm_notices
    vm = rid.rstrip("/").rsplit("/", 1)[-1]
    named = "; ".join(f"{r['ip']} ({r['why']})" for r in rows[:_SAID_MAX])
    more = f"; and {len(rows) - _SAID_MAX} more (the watch's log)" if len(rows) > _SAID_MAX else ""
    text = (f"Glorfindel lifted alone {len(rows)} block(s) of Internet addresses on {vm}: {named}{more}. "
            "A block of an Internet address expires 7 days after the last detection of the address, and an "
            f"NSG holds at most {CAP_PER_NSG} blocks; the next detection blocks the address again.")
    vm_notices.say(rid, f"internet-lift-{_key(rid, now.isoformat())}", LIFTED_KIND, "Internet blocks lifted",
                   text, level="ok", detail={"lifted": [{k: r[k] for k in ("ip", "kind", "why")} for r in rows]})


def _notice_failed(rid: str, r: dict) -> None:
    """A lift that failed, said once per block (its `blocked_at`): tried again at each pass, silently."""
    from glorfindel import vm_notices
    from glorfindel.vm_command import group_and_name
    text = (f"Lift of the block of {r['ip']} on {r['vm']} failed ({r['why']}): {r['detail']}. The rules still "
            "placed keep blocking the address; Glorfindel tries again at each pass (about every minute). "
            f"Lift it by hand: glorfindel unblock {r['ip']} {group_and_name(rid)} --yes")
    vm_notices.say(rid, f"internet-lift-failed-{_key(rid, r['ip'], r.get('blocked_at'))}", FAILED_KIND,
                   "Internet block: lift failed", text, level="failed",
                   detail={"ip": r["ip"], "kind": r["kind"], "failed": r["detail"]})
