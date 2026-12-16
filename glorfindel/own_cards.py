"""FS1i (#1770, docs/design/file-actions-signee.md §2.4, §16): the register of the cards the watch wrote,
kept across its restart.

`record`'s dedup folds a detection into the card that waits for the same action on the same VM. A card
another hand wrote there (the console and the bot until FS1i, a process that writes ``~/.glorfindel``
since) took the watch's decision in, and with it the watch's signed proposal — the approval then ran
the watch's decision on a card whose text was the other hand's (§2.4, « Une nuance »). In the watch's
process, the dedup folds only into a card of this register: one another hand wrote stays as it is, and
the watch writes its own beside it.

Kept in the watch's own directory (``~/.eregion/watch-queue``, `action_queue.queue_dir`), which no other
service mounts; written by the watch alone, read back at its start. Its first start with the register
(the file absent): the cards of the store taken as its own — written before FS1i, nothing tells them
apart — and the register written, once. Off outside the watch (`start` never called): every card folds,
as before.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

NAME = "own_cards.json"
KEPT = 8192                  # the latest written; an older one evicted: its next detection makes a card anew
_IDS: dict[str, None] = {}
_ON = False
_ADOPT: list = []           # SEC-M r3: the store's reader while its cards wait to be adopted


def _file() -> Path:
    from eregion_core import action_queue
    return action_queue.queue_dir() / NAME


def _write() -> None:
    """The register written whole (0600); a failure never stops a card being written. FS1i r3 (XR): said on the
    watch's stderr, once a failure — unsaid, a card of the watch's is no longer its own after a restart, and the
    next detection writes a second card beside it."""
    try:
        from glorfindel.response.state import _atomic_write_text
        _atomic_write_text(_file(), json.dumps(list(_IDS)))
    except Exception as exc:                     # noqa: BLE001 — the card is written all the same
        print(f"⚠ own cards: the register of the watch's cards not written — {type(exc).__name__}: "
              f"{str(exc)[:200]}; after a restart, a card it wrote may be folded into no more", file=sys.stderr)


def start(store_ids) -> None:
    """The watch's start: its register read back — or, absent, `store_ids()` (the store's cards) taken as
    its own and written. An unreadable register: the store's cards again, never every card refused.
    SEC-M r2: the store itself refused (`store_ids` raises): nothing adopted, the register left unwritten — an
    empty register written now would make every card in it another hand's: a second card beside each, once
    repaired. SEC-M r3: the adoption waits — the next card the watch writes (`add`) adopts the store's cards first,
    once the store reads, and only then writes the register; else the next start does. Said on the watch's stderr."""
    global _ON
    _IDS.clear()
    _ADOPT.clear()
    try:
        raw = json.loads(_file().read_text(encoding="utf-8"))
        ids = [str(i) for i in raw if isinstance(i, str) and i] if isinstance(raw, list) else None
    except (OSError, ValueError):
        ids = None
    adopted = ids is None
    if ids is None:
        try:
            ids = [str(i) for i in store_ids() if i]
        except OSError as exc:                   # the store refused (escalations.StoreUnreadable): adopt nothing
            print(f"⚠ own cards: the cards' store cannot be read ({str(exc)[:200]}) — its cards not adopted, "
                  "the register not written: the next start adopts them", file=sys.stderr)
            ids, adopted = [], False
            _ADOPT.append(store_ids)
    for cid in ids:
        _IDS[cid] = None
    while len(_IDS) > KEPT:
        _IDS.pop(next(iter(_IDS)))
    _ON = True
    if adopted:
        _write()


def stop() -> None:
    """Outside the watch (its key withdrawn): every card folds, as before FS1i."""
    global _ON
    _ON = False
    _IDS.clear()
    _ADOPT.clear()


def owns(cid: object) -> bool:
    """The watch wrote this card — always true outside the watch."""
    return not _ON or str(cid or "") in _IDS


def add(cid: str) -> None:
    """A card the watch wrote: kept, the register written — only when it is new (a fold writes nothing)."""
    if not _ON or not cid or cid in _IDS:
        return
    _IDS[cid] = None
    if not _adopted():               # SEC-M r3: the store still refused — kept here, the register never written
        return
    while len(_IDS) > KEPT:
        _IDS.pop(next(iter(_IDS)))
    _write()


def _adopted() -> bool:
    """SEC-M r3: the store's cards a start could not read, adopted now that it reads — before this card, the
    oldest first. False while the store is still refused: the register is then never written."""
    if not _ADOPT:
        return True
    try:
        ids = [str(i) for i in _ADOPT[0]() if i]
    except OSError:
        return False
    _ADOPT.clear()
    merged = dict.fromkeys(ids)
    merged.update(_IDS)
    _IDS.clear()
    _IDS.update(merged)
    return True
