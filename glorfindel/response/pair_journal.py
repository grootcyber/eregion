"""Glorfindel's own journal of its writes of perimeter pairs (L1W, #492):
~/.glorfindel/perimeter_writes.jsonl, beside the blocks' states.

A perimeter block writes one rule pair per IP and subnet, the pair every block entry of that IP
and subnet names. Another VM's block writes it again over a pair the first VM's card said gone;
taken off again before any pass, Azure reads as the card read, and the acknowledged card of the
first VM stayed silent on a new episode. No reading of Azure can show a write between two passes:
this journal does. Glorfindel's writes only — never the customer's, never Azure's reading.
"""
from __future__ import annotations

import errno
import json
import logging
import os
import stat
import threading
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)


def _pair_journal() -> Path:
    """Beside the blocks' states, read from `_BLOCK_STATE_DIR` at each call: wherever the states go
    (a test's tmp, through the facade), the journal goes too."""
    from glorfindel.response import state
    return state._BLOCK_STATE_DIR.parent / "perimeter_writes.jsonl"


_JOURNAL_FLAGS = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)


def _open_journal(path: Path, flags: int) -> int:
    """The journal opened without following a link (`O_NOFOLLOW`), then `fstat`: anything but a
    regular file — a link, a pipe, a device — refused, never written nor read (as
    `eregion_core/channel_reader.py`)."""
    fd = os.open(path, flags | _JOURNAL_FLAGS, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"{path} is not a regular file: refused")
    except BaseException:
        os.close(fd)
        raise
    return fd


def _write_all(fd: int, data: bytes) -> None:
    """Every byte of ``data``, or OSError (ATW2, #1624): a short write taken again from where it
    stopped, one that takes none raised — a note cut by a full disk is said, never lost in silence."""
    view, total = memoryview(data), len(data)
    while view:
        n = os.write(fd, view)
        if n <= 0:
            raise OSError(errno.ENOSPC, f"short write: {total - len(view)} of {total} bytes written")
        view = view[n:]


# The pairs written while the journal could not note them (ATW2's review): by journal (a test's tmp, a
# machine's example), the latest UNNOTED_MAX kept — read with the journal's own `since`, lost at a restart.
UNNOTED_MAX = 1024
_UNNOTED: dict[str, list[tuple[str, datetime]]] = {}
_UNNOTED_LOCK = threading.Lock()


def note_pair_write(nsg: str, rule: str, **change) -> None:
    """A perimeter pair (`nsg` « rg/name », `rule` its inbound name) about to be written by
    Glorfindel. Noted before the write — one that reached Azure and then raised (a crash, a 429
    after it) is noted too: a card more, never one less. Appended, no lock: two writers at once
    each add theirs; each begins on a line of its own, so one cut by a full disk never takes the
    next with it. Never in the way of the block, never refused in silence: logged — a note that
    could not be written whole too (ATW2), or a journal that can't be opened. Such a pair is kept in
    the memory of the process that writes it (`_UNNOTED`), which `pair_written_since` reads as the
    journal — only the watch's is ever read: a pair the watch wrote so, a card more, never one less,
    while the watch lives. A restart loses that memory (the warning stays the only trace of the
    write): an acknowledged card's pair written so, then gone, reads as the card read. One written by
    the console (its action queue off) or by `glorfindel block` stays in their memory, never read by
    the watch: a card less, as with a lost journal, the warning in their log its only trace.

    A perimeter list's rewrite (BLK2b3) notes its change too (`change`): the addresses before and after,
    the one added or removed, the holders — `pair_written_since` reads a list's write as an address's
    only where `after` holds it."""
    at = datetime.now(timezone.utc)
    line = "\n" + json.dumps({"pair": f"{nsg}/{rule}".lower(), "at": at.isoformat(), **change})
    path = _pair_journal()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = _open_journal(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
        try:
            _write_all(fd, line.encode())
        finally:
            os.close(fd)
    except OSError as exc:
        log.warning("perimeter pair %s/%s written unnoted (%s), kept in this process's memory",
                    nsg, rule, exc)
        with _UNNOTED_LOCK:
            kept = _UNNOTED.setdefault(str(path), [])
            kept.append((f"{nsg}/{rule}".lower(), at))
            del kept[:-UNNOTED_MAX]


def _unnoted_since(path: Path, pairs: set[str], floor: datetime | None) -> bool:
    """One of these pairs written unnoted by this process, at `floor` or after (None, or a time
    without its zone: ever — a card more)."""
    with _UNNOTED_LOCK:
        kept = list(_UNNOTED.get(str(path), ()))
    if floor is not None and floor.tzinfo is None:
        floor = None
    return any(p in pairs and (floor is None or at >= floor) for p, at in kept)


def pair_written_since(pairs: set[str], since: str) -> bool:
    """One of these pairs (`rg/nsg/rule`, in lowercase — `reassert_said._pair_keys`) noted at
    `since` or after (an ISO time; empty or unreadable: ever — a card more). Unread (no journal,
    an unreadable one): no — but a pair this process wrote unnoted (`_UNNOTED`): yes."""
    try:
        floor = datetime.fromisoformat(since) if since else None
    except ValueError:
        floor = None
    if _unnoted_since(_pair_journal(), pairs, floor):
        return True
    lists = {k.split("|", 1)[0] for k in pairs if "|" in k}     # BLK2b3: unnoted, any write of the list (a card more)
    if lists and _unnoted_since(_pair_journal(), lists, floor):
        return True
    try:
        fd = _open_journal(_pair_journal(), os.O_RDONLY)
    except OSError:
        return False
    try:
        with os.fdopen(fd, "rb") as f:
            raw = f.read()
    except OSError:
        return False
    # Line by line, an undecodable byte replaced: one line forged out of UTF-8 never silences the
    # others (L1W's review) — it reads as no pair of ours.
    text = raw.decode("utf-8", errors="replace")
    for line in text.splitlines():
        try:
            e = json.loads(line)
            if _names(e, pairs) and (floor is None or datetime.fromisoformat(e["at"]) >= floor):
                return True
        except (ValueError, KeyError, TypeError, AttributeError):
            continue                     # a line cut by a full disk, or not ours
    return False


def _names(e: dict, pairs: set[str]) -> bool:
    """The line notes one of `pairs`: a pair per address by its name; a perimeter list's (BLK2b3, `rg/nsg/rule|ip`)
    only where it was written holding that address (`after`) — another address's write is not this one's."""
    pair = e.get("pair")
    if pair in pairs:
        return True
    after = e.get("after")
    return isinstance(after, list) and any(f"{pair}|{str(a).lower()}" in pairs for a in after)
