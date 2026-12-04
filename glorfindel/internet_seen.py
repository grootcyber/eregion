"""The last detection of each Internet address (BLK1, #1479; decision of Jonathan, 02/12):
~/.glorfindel/internet_seen.json, `{"since": moment, "seen": {address: moment}}`.

A block of an Internet address expires 7 days after the last detection of that address
(glorfindel/internet_blocks.py); each new detection renews it. The watch notes here, for each detection
it dispatches (the RulePoller's, a search's, before its decision), the Internet addresses the detection
names — the columns a block reads its address from (`action_target.IP_COLUMNS`, the row detected and the
first row of the query, and the context's `suspicious_ip`) — with the detection's own moment (its row's
`TimeGenerated`, else the signal's; a moment in the future noted as now). Every address the detection
names is noted, written as the policy reads it (`policy._as_address`): which is of the Internet is judged
at the lift, by the policy's layers (glorfindel/internet_blocks.py) — a private address noted renews
nothing, no block of the Internet holds it.

**An address absent from the store was not seen since its floor, `since`** — never "never seen": the
store notes nothing before it exists. `since` is written when the file is absent (at the first note or
the first pass: a first deployment, a file deleted) and raised to the latest moment an eviction forgets
(`MAX_ADDRESSES`, the latest kept); an address forgotten for being older than the expiry never raises
it (its block is due anyway). A store of the former shape (`{address: moment}`, no floor) is read as one
whose floor is now, written so at its first write: the safe way, 7 days late. So a block placed before
the store, or whose address left it, expires 7 days after the floor at the earliest.

Per address, never per VM: an address blocked on a VM no longer reaches it, the detection that renews
its block is the one seen elsewhere. Nothing here goes to the model, and nothing here blocks or lifts.

**A file that can't be read is never written over** (its floor unreadable included): read, it lifts
nothing by its expiry (`Unreadable`; glorfindel/internet_blocks.py holds every lift by expiry while it
lasts, said) — never a block lifted on a fact nobody can read.

**It lives in ~/.glorfindel**, which the console and the bot mount writable
(docs/design/modele-de-menace.md): a writer of theirs could renew a block (kept longer — at most the
cap of its NSG, glorfindel/internet_blocks.py) or lower the floor and forget its address (the block
lifted sooner, what an unblock of theirs already does).
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger("glorfindel.internet_seen")

SEEN_FILE = Path.home() / ".glorfindel" / "internet_seen.json"
# 7 days: the expiry of a block of an Internet address after its last detection (decision of 02/12).
EXPIRY_S = 7 * 24 * 3600
MAX_ADDRESSES = 20000
_LOCK = threading.Lock()


class Unreadable(ValueError):
    """The file can't be read: no lift by expiry while it lasts."""



def _when(text) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def address(ip) -> str:
    """`ip` as the store writes it (an IPv4 written as IPv6 is that IPv4) — "" for what is no address."""
    from glorfindel.response.policy import _as_address
    addr = _as_address(str(ip or ""))
    return str(addr) if addr is not None else ""


def _addresses(signal: dict) -> set[str]:
    from glorfindel.action_target import IP_COLUMNS
    raw = signal.get("raw_signal") if isinstance(signal.get("raw_signal"), dict) else {}
    ctx = signal.get("context") if isinstance(signal.get("context"), dict) else {}
    found = {address(ctx.get("suspicious_ip"))}
    for row in (raw.get("detected_data"), raw.get("first_result_row")):
        if isinstance(row, dict):
            found |= {address(row.get(key)) for key in IP_COLUMNS}
    return found - {""}


def _moment(signal: dict, now: datetime) -> datetime:
    """The detection's own moment: its row's, else the signal's, else now — one in the future noted as now
    (a clock ahead never keeps a block past 7 days from its note)."""
    raw = signal.get("raw_signal") if isinstance(signal.get("raw_signal"), dict) else {}
    row = raw.get("first_result_row") if isinstance(raw.get("first_result_row"), dict) else {}
    at = _when(row.get("TimeGenerated")) or _when(signal.get("timestamp")) or now
    return min(at, now)


def _load() -> dict:
    """`{"since": the floor or None (no file, or the former shape), "seen": {address: moment}}`."""
    try:
        text = SEEN_FILE.read_text()
    except FileNotFoundError:
        return {"since": None, "seen": {}}
    except OSError as exc:
        raise Unreadable(str(exc)) from exc
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise Unreadable(f"not JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise Unreadable("not a table of addresses")
    if "seen" not in data and "since" not in data:
        return {"since": None, "seen": data}            # the former shape: `{address: moment}`, no floor
    if not isinstance(data.get("seen"), dict):
        raise Unreadable("its addresses not a table")
    if _when(data.get("since")) is None:
        raise Unreadable(f"its floor unreadable ({str(data.get('since'))[:40]!r})")
    return {"since": data["since"], "seen": data["seen"]}


def note(signal: dict, now: datetime | None = None) -> list[str]:
    """The addresses this detection names, noted at its moment (a later one kept): the
    addresses noted. Never raises: a note lost is said in the log (the block then expires on its
    previous detection, and the next one blocks it again)."""
    try:
        if not isinstance(signal, dict) or signal.get("event") in ("recovery_complete", "detection_timeout"):
            return []
        found = _addresses(signal)
        if not found:
            return []
        now = now or datetime.now(timezone.utc)
        at = _moment(signal, now)
        with _LOCK:
            try:
                data = _load()
            except Unreadable as exc:
                logger.warning("internet_seen.json unreadable (%s): detection of %s not noted, no lift "
                               "by expiry while it lasts", exc, ", ".join(sorted(found)))
                return []
            seen = data["seen"]
            for ip in found:
                before = _when(seen.get(ip))
                if before is None or at > before:
                    seen[ip] = at.isoformat()
            _write(_kept(seen, _when(data["since"]) or now, now))
        return sorted(found)
    except Exception as exc:                 # never a detection lost for a note
        logger.warning("detection not noted for the blocks' expiry: %s", exc)
        return []


def _kept(seen: dict, since: datetime, now: datetime) -> dict:
    """The store to write: the addresses seen within the expiry, the latest `MAX_ADDRESSES` (a value that
    can't be read is kept as it is: it holds its block's lift, `last_seen`); the floor raised to the latest
    moment an eviction forgets (one that can't be read: now), never by the forgetting at the expiry."""
    horizon = now - timedelta(seconds=EXPIRY_S)
    rows = [(k, v, _when(v)) for k, v in seen.items()]
    fresh = [(k, v, at) for k, v, at in rows if at is None or at >= horizon]
    fresh.sort(key=lambda r: r[2] or now, reverse=True)
    evicted = [at or now for _, _, at in fresh[MAX_ADDRESSES:]]
    since = max([since, *evicted])
    return {"since": since.isoformat(), "seen": {k: v for k, v, _ in fresh[:MAX_ADDRESSES]}}


def _write(data: dict) -> None:
    from glorfindel.response.state import _atomic_write_text
    SEEN_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _atomic_write_text(SEEN_FILE, json.dumps(data, sort_keys=True))


def table(now: datetime | None = None) -> dict:
    """The store, read once for a pass: `{"since", "seen"}`. A store with no floor (no file, the former
    shape) gets one, now, written; written or not, the pass reads it so. Raises `Unreadable`."""
    now = now or datetime.now(timezone.utc)
    with _LOCK:
        data = _load()
        if data["since"] is None:
            data = {"since": now.isoformat(), "seen": data["seen"]}
            try:
                _write(data)
            except OSError as exc:
                logger.warning("internet_seen.json not written (%s): its floor read as now", exc)
        return data


def last_seen(ip: str, data: dict, now: datetime) -> tuple[datetime | None, str]:
    """(the last moment `ip` may have been detected, "") — its noted detection, else the store's floor
    (`since`: not seen since, never "never seen"; a table with no floor reads as now); (None, why) when its
    value can't be read: its block is then never lifted by its expiry. A moment after now reads as now:
    `note` never writes one, and one written by another hand keeps its block while it stays ahead —
    the safe way."""
    seen = data.get("seen") or {}
    if ip not in seen:
        floor = _when(data.get("since")) or now
        return min(floor, now), ""
    at = _when(seen.get(ip))
    if at is None:
        return None, f"its last detection unreadable ({str(seen.get(ip))[:40]!r})"
    return min(at, now), ""
