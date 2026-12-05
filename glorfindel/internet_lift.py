"""The lift of a block of the Internet by Glorfindel alone (BLK1, #1479; BLK1c, #1623): judged again under
its VM's lock, held in doubt, said.

glorfindel/internet_blocks.py judges which blocks of the Internet are due — their expiry, 7 days after the
last detection of the address, or their NSG's cap of guard — and hands them here, one lift at a time
(`lift_all`). Each lift:

- **under its VM's lock** (`_vm_lock`, as every write of the VM) **and its address's**
  (`internet_seen.address_lock`: a detection of the address noted meanwhile waits for the deletion, never
  slips between the reading and it), **its entry read again and judged again**: the same block (its
  `blocked_at`), still without a mark of the exposed zone, never placed by hand (`placed_by`: never lifted
  by Glorfindel alone), glorfindel-config.yaml and the client's network read again (an address put in
  `never_block` while the lift waited is kept), for an expiry still due (a detection noted since renews it),
  for the cap its NSG still past it (counted again: another lift may have brought it back); **every other
  entry naming one of its pairs** (a perimeter's, shared by a subnet's VMs) read again — placed by hand, of
  the exposed zone or not of the Internet, or (for the expiry) not yet due: the lift `kept`, the pair left to
  its other holder (review r1, 1; that holder's VM lock is not held); a block file that can't be read, one set
  aside included: the lift `held`, the holders of its pairs unknown (review r2, 1);
- **nothing deleted on what can't be read** (`connector.lift_unreadable`): the VM, a NIC's subnet NSG, the
  original NSG of a NIC in quarantine, the rules of any NSG the block lies on — one of them unreadable, the
  lift is held, every rule kept (the unblock deletes the entry's rules by name before it reads the rest);
- then the connector's own unblock (`unblock_ip`: the rules its entry names, its sweep of the NICs' NSGs —
  of the subscription's when a NIC isn't placed or the VM is gone, read there only: a partial lift then,
  said and tried again —, the guards of I4B kept). For the cap, a unit (the blocks sharing a pair) stops at
  its first member not lifted: the rest `kept`, said (review r1, 5).

**Said, whatever comes after**: each lift or failure traced at once in ~/.glorfindel/internet_lifts.jsonl
(`TRACE_FILE`, the latest `TRACE_KEPT`), then said in the VM's thread (one notice per VM and per pass for
the lifts, one per block for a failure, a hold or a block kept) and in the watch's log — a lift that
raises, a store that turns unreadable after a lift, never hide the lifts before it. A lift held or kept is
said once per block and per reason (the thread, the log, the trace), tried again at each pass. What reaches the log from outside (an
Azure error) is written with its control characters shown, never obeyed.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("glorfindel.internet_lift")

LIFTED_KIND = "internet_block_lifted"
FAILED_KIND = "internet_block_lift_failed"
HELD_KIND = "internet_block_lift_held"
TRACE_FILE = Path.home() / ".glorfindel" / "internet_lifts.jsonl"
TRACE_KEPT = 5000
_LOCK_WAIT_S = 30
_SAID_MAX = 20                      # the addresses a notice names; the rest in the log and the trace
_held_said: dict = {}               # (VM, address, blocked_at) → the reason of its hold, said once until it changes


def lift(connector, entry: dict, why: str, kind: str, now: datetime, nsg: str = "") -> dict:
    """One block lifted, judged again under its VM's and its address's locks (`kind`: expiry or cap — the
    cap's `nsg`): `{vm, ip, why, kind, resource_id, blocked_at, outcome, detail}`, `outcome` lifted, failed,
    held (nothing deleted, tried again), kept (placed by hand, no longer of the Internet, the cap back),
    renewed, gone or busy."""
    import glorfindel.actions as actions
    from glorfindel import internet_seen
    from glorfindel.response.policy import _first_line
    vm, ip, rid = entry["vm_name"], entry.get("ip", ""), entry["resource_id"]
    base = {"vm": vm, "ip": ip, "why": why, "kind": kind, "resource_id": rid, "blocked_at": entry.get("blocked_at")}
    try:
        with actions._vm_lock(vm, timeout=_LOCK_WAIT_S), internet_seen.address_lock(ip, timeout=_LOCK_WAIT_S):
            judged = _judged_again(connector, entry, kind, now, nsg)
            if judged:
                return {**base, "outcome": judged[0], "detail": judged[1]}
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


def _judged_again(connector, entry: dict, kind: str, now: datetime, nsg: str) -> tuple[str, str] | None:
    """(outcome, why) when the block is not lifted now — None: lift it. Under its VM's and address's locks."""
    from glorfindel import internet_blocks
    from glorfindel.actions import _load_block_entries, active_blocks
    from glorfindel.client_network import load
    from glorfindel.config import load_glorfindel_config
    from glorfindel.internet_seen import Unreadable, table
    ip, rid = entry.get("ip", ""), entry["resource_id"]
    cur = next((e for e in _load_block_entries(rid) if e.get("ip") == ip), None)
    if cur is None:
        return "gone", "lifted meanwhile"
    if "exposed" in cur:
        return "renewed", "of the exposed zone since"
    if cur.get("blocked_at") != entry.get("blocked_at"):
        return "renewed", "a new block since"
    if cur.get("placed_by") == internet_blocks.BY_HAND:
        return "kept", "placed by hand"
    try:                                       # the policy read again: what changed while the lift waited
        cfg, snap = load_glorfindel_config(), load(now)
        if not internet_blocks.of_internet(cur, cfg, snap):
            return "kept", "no longer of the Internet"
    except Exception as exc:
        return "held", f"glorfindel-config.yaml unreadable ({type(exc).__name__})"
    seen = None
    if kind == "expiry":
        try:
            seen = table(now)
            if not internet_blocks.due(cur, seen, now):
                return "renewed", "a detection of the address since"
        except Unreadable as exc:
            return "held", f"internet_seen.json unreadable ({exc})"
    elif kind == "cap":
        placed = {p for b in active_blocks() if b.get("resource_id")
                  for p in internet_blocks._pairs(b) if p[0] == nsg}
        if len(placed) <= internet_blocks.CAP_PER_NSG:
            return "kept", f"its NSG back within its cap ({len(placed)} placed)"
    if _blocks_unread():                       # SEC3 N-06: a holder unread is no holder absent (review r2, 1)
        return "held", "a block file can't be read: the holders of its pairs unknown"
    shared = _shared_with(cur, cfg, snap, seen, now)
    if shared:
        return "kept", shared
    try:
        why = connector.lift_unreadable(ip, rid)
    except Exception as exc:                   # an adapter that raises: held as one that can't read
        why = f"{type(exc).__name__}: {exc}"
    return ("held", f"nothing deleted on what can't be read: {why}") if why else None


def _blocks_unread() -> list[str]:
    """The block files that can't be read, those set aside included (`unreadable_states`): while one is
    listed, who else holds a pair is unknown — a block placed by hand may be it (BLK1c, review r2)."""
    from glorfindel.response.state import _BLOCK_STATE_DIR, unreadable_states
    return [f for f in unreadable_states() if f.startswith(f"{_BLOCK_STATE_DIR.name}/")]


def _shared_with(cur: dict, cfg, snap, seen: dict | None, now: datetime) -> str:
    """Why another block naming one of `cur`'s pairs (a perimeter's, on the NSG of a subnet: one pair for the
    VMs of the subnet) keeps it — that block placed by hand, of the exposed zone, no longer of the Internet,
    or, for an expiry (`seen`), not yet due: `cur`'s lift would take its rules off (BLK1c, review r1). ""
    when every other holder may go with it. Read under `cur`'s locks, not the other VM's."""
    from glorfindel import internet_blocks as ib
    from glorfindel.actions import active_blocks
    mine, me = ib._pairs(cur), (str(cur.get("resource_id")).lower(), cur.get("ip"))
    for other in active_blocks():
        if (str(other.get("resource_id")).lower(), other.get("ip")) == me or not ib._pairs(other) & mine:
            continue
        whose = f"the block of {other.get('ip')} on {str(other.get('resource_id')).rstrip('/').rsplit('/', 1)[-1]}"
        if other.get("placed_by") == ib.BY_HAND:
            return f"its rules shared with {whose}, placed by hand"
        if not ib.of_internet(other, cfg, snap):
            return f"its rules shared with {whose}, of the exposed zone or not of the Internet"
        if seen is not None and not ib.due(other, seen, now):
            return f"its rules shared with {whose}, not yet due"
    return ""


def _row(entry: dict, why: str, kind: str, outcome: str, detail: str) -> dict:
    return {"vm": entry.get("vm_name", ""), "ip": entry.get("ip", ""), "why": why, "kind": kind,
            "resource_id": entry.get("resource_id", ""), "blocked_at": entry.get("blocked_at"),
            "outcome": outcome, "detail": detail[:600]}


def lift_all(connector, plan: list[tuple], now: datetime) -> list[dict]:
    """Each `(entry, why, kind, nsg)` lifted in turn, each lift or failure traced as soon as it is done, all
    said at the end — whatever raises in between (a lift that raises: held, the next ones still tried). For
    the cap, a block sharing a pair with one of its unit not lifted is kept, said: its pair stays whole
    (BLK1c, review r1)."""
    from glorfindel.internet_blocks import _pairs
    rows: list[dict] = []
    stuck: set = set()                  # the pairs of a cap's unit one of whose members was not lifted
    try:
        for entry, why, kind, nsg in plan:
            pairs = _pairs(entry) if kind == "cap" else set()
            if pairs & stuck:
                r = _row(entry, why, kind, "kept", "its rules shared with a block of its unit not lifted")
            else:
                try:
                    r = lift(connector, entry, why, kind, now, nsg)
                except Exception as exc:
                    r = _row(entry, why, kind, "held", f"lift cut ({type(exc).__name__}: {exc})")
            if r["outcome"] != "lifted":
                stuck |= pairs
            rows.append(r)
            if r["outcome"] in ("lifted", "failed"):
                _traced([r], now)
    finally:
        _said(rows, now)
    return rows


def _logged(value) -> str:
    """Text from outside, for the log: its control characters shown (`\\x1b`), its line breaks too."""
    from glorfindel.terminal import literal
    return literal(value).replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def _traced(rows: list[dict], now: datetime) -> None:
    try:
        _trace(rows, now)
    except OSError as exc:
        logger.warning("lifts of Internet blocks not traced (%s)", exc)


def _said(rows: list[dict], now: datetime) -> None:
    """The lifts, failures, holds and blocks kept logged and said in their VM's thread; a hold or a block kept
    traced and said once per block and per reason. Never raises: a notice that can't be written is logged —
    the lift is done."""
    held = []
    for r in rows:
        key = (r["resource_id"], r["ip"], r.get("blocked_at"))
        if r["outcome"] in ("held", "kept") and _held_said.get(key) != r["detail"]:
            _held_said[key] = r["detail"]
            r["new"] = True
            held.append(r)
        elif r["outcome"] in ("lifted", "gone"):
            _held_said.pop(key, None)
    done = [r for r in rows if r["outcome"] in ("lifted", "failed")]
    for r in [*done, *held]:
        what = {"lifted": "lifted by Glorfindel alone", "failed": "not lifted, its lift failed",
                "held": "not lifted, its lift held", "kept": "not lifted, kept"}[r["outcome"]]
        logger.warning("block of %s on %s %s (%s): %s", _logged(r["ip"]), _logged(r["vm"]), what,
                       _logged(r["why"]), _logged(r["detail"]))
    _traced(held, now)
    by_vm: dict[str, list[dict]] = {}
    for r in [*done, *held]:
        by_vm.setdefault(r["resource_id"], []).append(r)
    for rid, mine in by_vm.items():
        try:
            _notice(rid, [r for r in mine if r["outcome"] == "lifted"], now)
            for r in mine:
                if r["outcome"] == "failed":
                    _notice_failed(rid, r)
                elif r["outcome"] in ("held", "kept"):
                    _notice_held(rid, r)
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
    kept += [json.dumps({"at": now.isoformat(), **{k: v for k, v in r.items() if k != "new"}}, default=str)
             for r in rows]
    TRACE_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _atomic_write_text(TRACE_FILE, "\n".join(kept[-TRACE_KEPT:]) + "\n")


def _key(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).lower().encode()).hexdigest()[:16]


def _notice(rid: str, rows: list[dict], now: datetime) -> None:
    """One notice per VM and per pass: the blocks of the Internet it lifted, each with why."""
    if not rows:
        return
    from glorfindel import vm_notices
    from glorfindel.internet_blocks import CAP_PER_NSG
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


def _notice_held(rid: str, r: dict) -> None:
    """A lift held in doubt, or a block kept (BLK1c, r1: its rules shared with a block that stays), said once
    per block and per reason: every rule kept, judged again at each pass."""
    from glorfindel import vm_notices
    from glorfindel.vm_command import group_and_name
    text = (f"Lift of the block of {r['ip']} on {r['vm']} {r['outcome']} ({r['why']}): {r['detail']}. Nothing "
            "deleted: its rules keep blocking the address; Glorfindel judges it again at each pass (about every "
            f"minute). Lift it by hand if it is no longer wanted: glorfindel unblock {r['ip']} "
            f"{group_and_name(rid)} --yes")
    vm_notices.say(rid, f"internet-lift-held-{_key(rid, r['ip'], r.get('blocked_at'), r['detail'])}", HELD_KIND,
                   f"Internet block: lift {r['outcome']}", text, level="unknown",
                   detail={"ip": r["ip"], "kind": r["kind"], r["outcome"]: r["detail"]})
