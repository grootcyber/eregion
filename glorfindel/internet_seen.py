"""The last detection of each Internet address (BLK1, #1479; decision of Jonathan, 02/12):
~/.glorfindel/internet_seen.json, `{"since": moment, "seen": {address: moment}}`.

A block of an Internet address expires 7 days after the last detection of that address
(glorfindel/internet_blocks.py); each new detection renews it. The watch notes here, for each detection
it dispatches (the RulePoller's, a search's, before its decision), the Internet addresses the detection
names — the columns a block reads its address from (`action_target.IP_COLUMNS`, the row detected and the
first row of the query, and the context's `suspicious_ip`) — each at the moment of the row that carries it
(its `TimeGenerated`, the latest of its rows; BLK1c: never another row's, nor the signal's), now when no
row dated carries it, never a moment older; one in the future noted as now. Every address the detection
names is noted, written as the policy reads it (`policy._as_address`): which is of the Internet is judged
at the lift, by the policy's layers (glorfindel/internet_blocks.py) — a private address noted renews
nothing, no block of the Internet holds it.

**An address absent from the store was not seen since its floor, `since`** — never "never seen": the
store notes nothing before it exists. `since` is written when the file is absent (at the first note or
the first pass: a first deployment, a file deleted) and raised to the latest moment an eviction forgets
(`MAX_ADDRESSES`, the latest kept); an address forgotten for being older than the expiry never raises
it (its block is due anyway). A store of the former shape (`{address: moment}`, no floor) is read as one
whose floor is now, written so at its first write, bounded as every write (`_kept`): the safe way, 7 days
late. So a block placed before the store, or whose address left it, expires 7 days after the floor at the
earliest. **The floor bounds every moment read** (BLK1c): a moment older than it — migrated, written by
another hand, a detection replayed after its eviction — reads as the floor, never a lift sooner.

**One writer at a time, between processes too** (BLK1c): each read-modify-write of the file under the lock
of a stable file (`flock`, as `_vm_lock`: ~/.glorfindel/locks/internet-seen.lock). A lift holds its
address's lock (`address_lock`: its stripe, one of 256, the address it lifts written next to it) from
reading the last detection again to the deletion of its rules (glorfindel/internet_lift.py); a note reads,
under the file's lock, whether a lift of one of **its own** addresses holds a stripe, writes at once the
addresses that no lift holds (review r2), and waits only for the others (`_NOTE_WAIT_S` at most, then noted
all the same, said) — never for the lift of another address of
the stripe: the RulePoller's thread, which notes each detection, is never held by a lift that is not of its
addresses (BLK1c, review r1). A note written before the lift's reading renews the block; one published
meanwhile waits for the deletion, never slips between the reading and it.

Per address, never per VM: an address blocked on a VM no longer reaches it, the detection that renews
its block is the one seen elsewhere. Nothing here goes to the model, and nothing here blocks or lifts.

**A file that can't be read is never written over** (its floor unreadable included, a byte that is no
UTF-8 too): read, it lifts nothing by its expiry (`Unreadable`; glorfindel/internet_blocks.py holds every
lift by expiry while it lasts, said) — never a block lifted on a fact nobody can read.

**It lives in ~/.glorfindel**, which the console and the bot mount writable
(docs/design/modele-de-menace.md): a writer of theirs could renew a block (kept longer — at most the
cap of its NSG, glorfindel/internet_blocks.py) or lower the floor and forget its address (the block
lifted sooner, what an unblock of theirs already does); an older moment alone lifts nothing sooner.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger("glorfindel.internet_seen")

SEEN_FILE = Path.home() / ".glorfindel" / "internet_seen.json"
# 7 days: the expiry of a block of an Internet address after its last detection (decision of 02/12).
EXPIRY_S = 7 * 24 * 3600
MAX_ADDRESSES = 20000
# How long a note waits for the lift of its address (its rules being deleted): past it, noted all the same, said.
_NOTE_WAIT_S = 120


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


def _moments(signal: dict, now: datetime) -> dict[str, datetime]:
    """Each address the detection names, at the moment of the row that carries it — the latest of its rows
    dated (the row detected, the query's first) —, now when no row dated carries it (the context's
    `suspicious_ip` alone, a row without `TimeGenerated`): never another row's moment, nor the signal's
    (BLK1c: a search's row a minute old, its first row six days old, renewed the block six days back). One
    in the future noted as now (a clock ahead never keeps a block past 7 days from its note)."""
    from glorfindel.action_target import IP_COLUMNS
    raw = signal.get("raw_signal") if isinstance(signal.get("raw_signal"), dict) else {}
    ctx = signal.get("context") if isinstance(signal.get("context"), dict) else {}
    found, dated = {address(ctx.get("suspicious_ip"))}, {}
    for row in (raw.get("detected_data"), raw.get("first_result_row")):
        if isinstance(row, dict):
            named = {address(row.get(key)) for key in IP_COLUMNS} - {""}
            found |= named
            at = _when(row.get("TimeGenerated"))
            for ip in named if at is not None else ():
                dated[ip] = max(dated.get(ip, at), at)
    return {ip: min(dated.get(ip, now), now) for ip in found - {""}}


def _lock_dir() -> Path:
    """Next to the store (~/.glorfindel/locks), as the VMs' locks."""
    return SEEN_FILE.parent / "locks"


def _stripe(ip) -> str:
    return hashlib.sha1(address(ip).encode()).hexdigest()[:2]


def _stripe_lock(stripe: str, timeout: float | None = None):
    from glorfindel.response.locks import _file_lock
    return _file_lock(_lock_dir() / f"internet-{stripe}.lock", timeout=timeout)


def _store_lock():
    from glorfindel.response.locks import _file_lock
    return _file_lock(_lock_dir() / "internet-seen.lock")


def _lifting_file(stripe: str) -> Path:
    return _lock_dir() / f"internet-{stripe}.lifting"


def _lifting(stripe: str) -> str:
    """The address whose lift holds this stripe — "" none; "?" unreadable: waited for, the safe way."""
    try:
        return _lifting_file(stripe).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeDecodeError):
        return "?"


@contextlib.contextmanager
def address_lock(ip, timeout: float | None = None):
    """The lock of `ip`'s lift (its stripe, one of 256, shared between processes), the address written next
    to it while held: a lift holds it from reading the last detection again to the deletion of its rules; a
    note of `ip` waits for it, a note of another address never (BLK1c, r1). Raises TimeoutError past
    `timeout`; OSError when the address can't be written (the lift then held: a note could slip by)."""
    from glorfindel.response.state import _atomic_write_text
    stripe = _stripe(ip)
    with _stripe_lock(stripe, timeout):
        _atomic_write_text(_lifting_file(stripe), address(ip))
        try:
            yield
        finally:
            try:
                _lifting_file(stripe).unlink(missing_ok=True)
            except OSError as exc:      # left: the next note of it finds the stripe free, and clears it
                logger.warning("lift of %s: its mark not cleared (%s)", address(ip), exc)


def _lift_over(ip: str, deadline: float) -> bool:
    """Waits while a lift of `ip` holds its stripe: True once it is over, False past `deadline`. A mark left
    by a lift cut short (its stripe free) is cleared, under the stripe."""
    stripe = _stripe(ip)
    while _lifting(stripe) in (ip, "?"):
        try:
            with _stripe_lock(stripe, timeout=0):
                _lifting_file(stripe).unlink(missing_ok=True)
            return True
        except TimeoutError:
            pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def _load() -> dict:
    """`{"since": the floor or None (no file, or the former shape), "seen": {address: moment}}`."""
    try:
        text = SEEN_FILE.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return {"since": None, "seen": {}}
    except OSError as exc:
        raise Unreadable(str(exc)) from exc
    except UnicodeDecodeError as exc:              # BLK1c: a byte that is no UTF-8 — unreadable, never a crash
        raise Unreadable(f"not UTF-8 (byte {exc.start})") from exc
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
    """The addresses this detection names, noted at their moment (a later one kept): the addresses noted.
    Under the file's lock, each address after the lift of that address — never another's (BLK1c, r1): the
    addresses not being lifted written at once, the others waited for, then written (r2). The RulePoller's
    thread notes here. Never raises: a note lost is said in the log
    (the block then expires on its previous detection, and the next one blocks it again)."""
    try:
        if not isinstance(signal, dict) or signal.get("event") in ("recovery_complete", "detection_timeout"):
            return []
        now = now or datetime.now(timezone.utc)
        found = _moments(signal, now)
        if not found:
            return []
        deadline, noted = time.monotonic() + _NOTE_WAIT_S, set()
        while True:
            with _store_lock():                # a lift reads the store under it too: before it, or after it
                lifting = [ip for ip in found if _lifting(_stripe(ip)) in (ip, "?")]
                if lifting and time.monotonic() >= deadline:
                    logger.warning("detection of %s noted without waiting longer for the lift of its block",
                                   ", ".join(sorted(lifting)))
                    lifting = []
                ready = {ip: at for ip, at in found.items() if ip not in lifting}
                if ready:                      # each address not being lifted written at once (review r2, 2)
                    noted.update(_noted(ready, now))
                found = {ip: found[ip] for ip in lifting}
                if not found:
                    return sorted(noted)
            for ip in lifting:                 # a lift of one of its own addresses: waited for, outside
                _lift_over(ip, deadline)
    except Exception as exc:                 # never a detection lost for a note
        logger.warning("detection not noted for the blocks' expiry: %s", exc)
        return []


def _noted(found: dict, now: datetime) -> list[str]:
    """`found` written in the store — under its lock, held by the caller."""
    try:
        data = _load()
    except Unreadable as exc:
        logger.warning("internet_seen.json unreadable (%s): detection of %s not noted, no lift by expiry while "
                       "it lasts", exc, ", ".join(sorted(found)))
        return []
    seen = data["seen"]
    for ip, at in found.items():
        before = _when(seen.get(ip))
        if before is None or at > before:
            seen[ip] = at.isoformat()
    _write(_kept(seen, _when(data["since"]) or now, now))
    return sorted(found)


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
    shape) gets one, now, written — bounded as every write (`_kept`: the latest `MAX_ADDRESSES` within the
    expiry) — and `born` (never written): the pass that wrote it lifts nothing (glorfindel/internet_blocks.py).
    Written or not, the pass reads it so. Raises `Unreadable`."""
    now = now or datetime.now(timezone.utc)
    with _store_lock():
        data = _load()
        if data["since"] is None:
            data = _kept(data["seen"], now, now)
            try:
                _write(data)
            except OSError as exc:
                logger.warning("internet_seen.json not written (%s): its floor read as now", exc)
            return {**data, "born": True}
        return data


def last_seen(ip: str, data: dict, now: datetime) -> tuple[datetime | None, str]:
    """(the last moment `ip` may have been detected, "") — its noted detection, else the store's floor
    (`since`: not seen since, never "never seen"; a table with no floor reads as now); (None, why) when its
    value can't be read: its block is then never lifted by its expiry. A moment older than the floor reads
    as the floor (BLK1c: migrated, written by another hand, replayed after its eviction — never a lift
    sooner). A moment after now reads as now: `note` never writes one, and one written by another hand
    keeps its block while it stays ahead — the safe way."""
    seen = data.get("seen") or {}
    floor = _when(data.get("since")) or now
    if ip not in seen:
        return min(floor, now), ""
    at = _when(seen.get(ip))
    if at is None:
        return None, f"its last detection unreadable ({str(seen.get(ip))[:40]!r})"
    return min(max(at, floor), now), ""
