"""The intention of a grouped block, persisted before its first write (BLK2b1, E2; docs/design/blocage-groupe.md §2).

A grouped pair holds every address the VM blocks on that NSG: its list is written from the state, under the VM's
lock. An address being added is in no placement until its pair is read back — a crash between the write and the
state, and the next rewrite (another address's lift, another's addition) wrote the list without it: lifted in
silence. Its intention goes first, in one atomic write: `placing_at` and `placing_on` (the pairs it is being
written to), on its entry — a new entry `partial` until the read-back confirms. Every list of that pair counts an
address placing on it; the confirmation (`_save_block_state`) then takes the marks off (`done_placing`).

`putting_back()` (BLK2b2, BLK2-Q2): the reassertion's rewrite of a block it read gone — the only writer that puts
a grouped pair someone turned into an allow back to a deny; any other addition goes under the second name.
"""
from __future__ import annotations

import contextlib
import contextvars
from datetime import datetime, timezone

from glorfindel.response.state import (
    _BLOCK_STATE_DIR,
    _load_block_entries,
    _note_written,
    _set_aside_unreadable,
    _write_state,
)


def note_placing(vm_name: str, ip: str, resource_id: str, on: list[dict], threat_port: int | None = None,
                 exposed: dict | None = None) -> None:
    """`ip`'s intention to be placed on the pairs `on` ({nsg_rg, nsg_name, rule}), written before any PUT."""
    _set_aside_unreadable(resource_id or vm_name, _BLOCK_STATE_DIR)
    entries = _load_block_entries(resource_id or vm_name)
    now = datetime.now(timezone.utc).isoformat()
    entry = next((e for e in entries if e.get("ip") == ip), None)
    if entry is None:
        entry = {"ip": ip, "resource_id": resource_id, "blocked_at": now, "nsg": "", "nsg_scope": "", "rule": "",
                 "scoped": True, "placements": [], "partial": True, "threat_port": threat_port,
                 **({"exposed": exposed} if exposed else {})}
        entries.append(entry)
    seen = {_key(p) for p in entry.get("placing_on") or [] if isinstance(p, dict)}
    entry["placing_on"] = [*(entry.get("placing_on") or []), *(p for p in on if _key(p) not in seen)]
    entry["placing_at"] = now
    _note_written("blocks", entries)
    _write_state(_BLOCK_STATE_DIR, vm_name, resource_id, entries)


def done_placing(vm_name: str, ip: str, resource_id: str) -> None:
    """The intention confirmed (or the entry gone): its marks taken off, nothing else changed."""
    entries = _load_block_entries(resource_id or vm_name)
    entry = next((e for e in entries if e.get("ip") == ip), None)
    if entry is None or "placing_at" not in entry and "placing_on" not in entry:
        return
    entry.pop("placing_at", None)
    entry.pop("placing_on", None)
    _note_written("blocks", entries)
    _write_state(_BLOCK_STATE_DIR, vm_name, resource_id, entries)


def placing_names(entry: dict) -> set[tuple[str, str, str]]:
    """The pairs an entry is being placed on: (resource group, NSG, rule), lower-cased."""
    return {_key(p) for p in entry.get("placing_on") or [] if isinstance(p, dict)}


def _key(p: dict) -> tuple[str, str, str]:
    return (str(p.get("nsg_rg", "")).lower(), str(p.get("nsg_name", "")).lower(), str(p.get("rule", "")).lower())


_PUTTING_BACK: contextvars.ContextVar[bool] = contextvars.ContextVar("glorfindel_putting_back", default=False)


@contextlib.contextmanager
def putting_back():
    """The reassertion's rewrite of a block (BLK2-Q2): within it, a grouped pair the entry already places, turned
    into an allow by someone, is written back to a deny — the reassertion alone does that."""
    token = _PUTTING_BACK.set(True)
    try:
        yield
    finally:
        _PUTTING_BACK.reset(token)


def is_putting_back() -> bool:
    return _PUTTING_BACK.get()


def note_migrating(vm_name: str, ip: str, resource_id: str, on: list[dict], old: dict) -> bool:
    """BLK2b4 (§7, E2): `ip`'s migration from its pair per address `old` to the grouped pair `on`, written before
    any PUT — `placing_on` (every list of that pair counts it) and `migrating_from`, never `placing_at`: the
    reassertion resumes `placing_at` as an addition, and a migration adds nothing. False: no entry (nothing)."""
    _set_aside_unreadable(resource_id or vm_name, _BLOCK_STATE_DIR)
    entries = _load_block_entries(resource_id or vm_name)
    entry = next((e for e in entries if e.get("ip") == ip), None)
    if entry is None:
        return False
    seen = {_key(p) for p in entry.get("placing_on") or [] if isinstance(p, dict)}
    entry["placing_on"] = [*(entry.get("placing_on") or []), *(p for p in on if _key(p) not in seen)]
    entry["migrating_from"] = {"nsg_rg": old.get("nsg_rg", ""), "nsg_name": old.get("nsg_name", ""),
                               "rule": old.get("rule", ""), "at": datetime.now(timezone.utc).isoformat()}
    _note_written("blocks", entries)
    _write_state(_BLOCK_STATE_DIR, vm_name, resource_id, entries)
    return True


def done_migrating(vm_name: str, ip: str, resource_id: str, placements: list[dict], **mirror) -> None:
    """The migration's last step: the entry's placements as they stand once the old pair is off, its mirror moved
    when that pair was it (`mirror`), the marks taken off — in one write."""
    entries = _load_block_entries(resource_id or vm_name)
    entry = next((e for e in entries if e.get("ip") == ip), None)
    if entry is None:
        return
    entry.update(placements=placements, **mirror)
    entry.pop("migrating_from", None)
    entry.pop("placing_on", None)
    _note_written("blocks", entries)
    _write_state(_BLOCK_STATE_DIR, vm_name, resource_id, entries)


def note_perimeter(vm_name: str, ip: str, resource_id: str, nsg: str, rule: str, threat_port: int | None = None,
                   exposed: dict | None = None) -> None:
    """BLK2b3: `ip`'s intention to be written into the perimeter list `rule` of `nsg` (« rg/name »), noted before its
    PUT (`perimeter_on`): from then on, it holds the address in the list for every other VM's lift — the moment
    between its write and its entry (a promotion lies between) never reads as no holder. A new entry is `partial`
    and `perimeter_new` (taken off with the intention when nothing was written)."""
    _set_aside_unreadable(resource_id or vm_name, _BLOCK_STATE_DIR)
    entries = _load_block_entries(resource_id or vm_name)
    entry = next((e for e in entries if e.get("ip") == ip), None)
    now = datetime.now(timezone.utc).isoformat()
    if entry is None:
        entry = {"ip": ip, "resource_id": resource_id, "blocked_at": now, "nsg": "", "nsg_scope": "", "rule": "",
                 "scoped": True, "placements": [], "partial": True, "threat_port": threat_port,
                 "perimeter_new": True, **({"exposed": exposed} if exposed else {})}
        entries.append(entry)
    entry["perimeter_on"] = {"nsg": nsg, "rule": rule, "at": now}
    entry.pop("perimeter_let", None)
    _note_written("blocks", entries)
    _write_state(_BLOCK_STATE_DIR, vm_name, resource_id, entries)


def done_perimeter(vm_name: str, ip: str, resource_id: str, written: bool = True) -> None:
    """The intention ended: its marks taken off once the entry is saved (`written`); nothing written, an entry it
    made taken off with them."""
    entries = _load_block_entries(resource_id or vm_name)
    entry = next((e for e in entries if e.get("ip") == ip), None)
    if entry is None or "perimeter_on" not in entry and "perimeter_new" not in entry:
        return
    if not written and entry.get("perimeter_new"):
        entries.remove(entry)
    else:
        entry.pop("perimeter_on", None)
        entry.pop("perimeter_new", None)
    _note_written("blocks", entries)
    _write_state(_BLOCK_STATE_DIR, vm_name, resource_id, entries)
