"""Local state of the response: one file per VM under ~/.glorfindel/isolation and
~/.glorfindel/blocks, written atomically, keyed by name and resource id (moved from
actions.py, A1). Tests redirect both directories (conftest), through glorfindel.actions.
"""
from __future__ import annotations

import collections
import json
import os
import threading
import time
from pathlib import Path

from glorfindel.response.ids import _same_id
from glorfindel.response.policy import _console
from glorfindel.response.state_files import (  # noqa: F401 — re-exported: the state's names, as before
    _atomic_write_text,
    _bytes_of,
    _file_rid,
    _hash_variants,
    _rid_hash,
    _release_keys_readable,
    _rid_key,
    _same_file,
    _state_file,
    _target_file,
    _vm_ref,
    _write_state,
)


_ISOLATION_STATE_DIR = Path.home() / ".glorfindel" / "isolation"

_UNKNOWN = object()


class StateUnreadable(RuntimeError):
    """An isolation state can't be read: what it holds is unknown, never "nothing" (SEC4b)."""


def _unreadable_isolations() -> list[str]:
    """The isolation state files that can't be read (`unreadable_states`, isolations only)."""
    return [f for f in unreadable_states() if f.startswith(f"{_ISOLATION_STATE_DIR.name}/")]


def _raise_if_unreadable(what: str) -> None:
    unread = _unreadable_isolations()
    if unread:
        more = f" (+{len(unread) - 3})" if len(unread) > 3 else ""
        raise StateUnreadable(
            f"état local illisible ({', '.join(unread[:3])}{more}) : {what} — le réparer ou le "
            "retirer à la main, puis relancer")


def _quarantine_placements(nic_id: str) -> list[dict]:
    """This NIC's quarantine placements in every readable isolation state."""
    return [p for iso in active_isolations() for p in iso.get("placements") or []
            if p.get("kind") == "quarantine" and _same_id(p.get("nic_id") or "", nic_id)]


def _recorded_original(nic_id: str):
    """The original NSG recorded in local state for this NIC (None = it had none), or
    _UNKNOWN when no state records it. None readable records it while a state can't be
    read: StateUnreadable — that one may, and our tag read in its place could undo the
    original it records (SEC4b)."""
    for p in _quarantine_placements(nic_id):
        if "original_nsg_id" in p:
            return p["original_nsg_id"]
    _raise_if_unreadable(f"le NSG d'origine de {nic_id.rstrip('/').rsplit('/', 1)[-1]} y est peut-être")
    return _UNKNOWN


def _held_in_quarantine(nic_id: str) -> bool:
    """A local state records this NIC in our quarantine — its original known or not.
    Not known there (lost with the tags, Q7), it is an unknown: never "none" (I8F). None
    readable records it while a state can't be read: StateUnreadable, never "no" (SEC4b)."""
    if _quarantine_placements(nic_id):
        return True
    _raise_if_unreadable(f"{nic_id.rstrip('/').rsplit('/', 1)[-1]} y est peut-être en quarantaine")
    return False


def _recorded_or_unknown(nic_id: str):
    """For an isolation: unknown while a state can't be read — it never stops one (SEC4b);
    left unwritten, the release keeps the NIC in quarantine until it is known."""
    try:
        return _recorded_original(nic_id)
    except StateUnreadable:
        return _UNKNOWN


def _held_or_unreadable(nic_id: str) -> bool:
    """For an isolation: held in quarantine by a state, or a state can't be read (SEC4b)."""
    try:
        return _held_in_quarantine(nic_id)
    except StateUnreadable:
        return True


_BLOCK_STATE_DIR = Path.home() / ".glorfindel" / "blocks"


def _owner_only(directory: Path) -> None:
    """A state directory of an earlier version, and its files, made owner-only (0700 /
    0600, SEC3 V-27). One that isn't ours to change (root's, from the old image: `make
    fix-state-ownership`) is left as it is."""
    for path, mode in [(directory, 0o700), *((f, 0o600) for f in directory.glob("*.json"))]:
        try:
            os.chmod(path, mode)
        except OSError:
            pass


def migrate_state_files() -> int:
    """At start-up: every state file under its lowercase keyed name, one per VM (the
    newest wins). A mixed-case file left by #41's version, or a plain `<name>.json`,
    would otherwise stay invisible to lowercase ids — or come back to life once the
    lowercase file is cleared (fifth review, C2). Returns the files moved or removed."""
    changed = 0
    for directory in (_ISOLATION_STATE_DIR, _BLOCK_STATE_DIR):
        if not directory.exists():
            continue
        _owner_only(directory)
        seen: set[str] = set()
        for f in sorted(directory.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
            rid = _file_rid(f)
            if not rid or rid in seen or not f.exists():
                continue
            seen.add(rid)
            name = rid.rsplit("/", 1)[-1]
            target = _target_file(directory, name, rid)
            if f.name != target.name and not _same_file(f, target):
                _atomic_write_text(target, f.read_text())
                f.unlink()
                changed += 1
            for other in _hash_variants(directory, rid) + [directory / f"{name}.json"]:
                # Only a file that IS this VM's: the plain `<name>.json` of a homonym in
                # another group was deleted here, its isolation gone from the list, the
                # reassertion, the TTL and the War Room (sixth review, S3). A legacy file
                # without a recorded id stays: whose it is can't be told.
                if (other.exists() and other.name != target.name and not _same_file(other, target)
                        and _file_rid(other) == rid):
                    other.unlink()
                    changed += 1
    return changed


# OWN2 (#1482): the states this process wrote, as written, and when — in memory only. The control plane's
# exclusion (providers/azure/activity.py, `recorded`) reads them beside the states on disk: a block or an
# isolation written and taken off between two of its passes was never seen there, and its rows, landed
# minutes later under Glorfindel's identity, read as writes on rules it never placed (four critical cards on
# Imladris, 02/12). Kept WRITTEN_KEEP_S at least (never less than the exclusion's RECORDED_TTL_S: a test says
# it), at most _WRITTEN_MAX notes, the oldest going first — a card more, never one less. The bound counts
# writes, not states: the reassertion writes each isolated VM's state again at each of its passes (its
# `verified_at`, reassert.py), and with N VMs isolated the notes span about _WRITTEN_MAX / N of its passes
# (some 20 minutes for 50 VMs at one pass a minute). A block lifted longer ago than that, before a pass read
# its state, has its rows escalate, as before OWN2. A restart forgets, as the exclusion's own memory does.
WRITTEN_KEEP_S = 7200.0
_WRITTEN_MAX = 1024
_WRITTEN: collections.deque = collections.deque(maxlen=_WRITTEN_MAX)
_WRITTEN_LOCK = threading.Lock()


def _note_written(kind: str, payload) -> None:
    """`kind`: "isolation" (a VM's state), "blocks" (its block entries), "removal" (an orphan taken off, ISO20).
    Noted before the file is written, or the call made: one refused still names what is on Azure. Never in its way."""
    try:
        text = json.dumps(payload)
    except (TypeError, ValueError):
        return
    now = time.time()
    with _WRITTEN_LOCK:
        while _WRITTEN and now - _WRITTEN[0][0] >= WRITTEN_KEEP_S:
            _WRITTEN.popleft()
        _WRITTEN.append((now, kind, text))


def written_states() -> list[tuple[float, str, object]]:
    """(when, kind, what) of each state this process wrote and still notes (`_note_written`), oldest first."""
    with _WRITTEN_LOCK:
        notes = list(_WRITTEN)
    return [(at, kind, json.loads(text)) for at, kind, text in notes]


def _save_isolation_state(vm_ref: str, state: dict, isolating: bool = False) -> None:
    """The VM's state written; its incident start kept, never moved forward (ISO3, response/incident.py)."""
    from glorfindel.response import incident
    rid = str(state.get("resource_id") or "")
    src = _state_file(_ISOLATION_STATE_DIR, rid or vm_ref)
    # xr2: copied aside, the unreadable state stays until the new one replaces it — a write that fails
    # leaves it there, its start still unknown, never a fresh one.
    aside = _set_aside_unreadable(rid or vm_ref, keep=True)
    state = incident.merged(rid or vm_ref, None if aside else _load_isolation_state(rid or vm_ref), state,
                            isolating, aside)
    _note_written("isolation", state)
    _write_state(_ISOLATION_STATE_DIR, vm_ref, rid, state, move=not aside)   # xr3: old entry kept till then
    if aside and src is not None and f"{src.parent.name}/{src.name}" in unreadable_states():
        src.unlink(missing_ok=True)           # written elsewhere: its copy is aside


ASIDE_DIR = "aside"


def _set_aside_unreadable(vm_ref: str, directory: Path | None = None, keep: bool = False) -> str:
    """This VM's unreadable state moved to `<directory>/aside/` before a new one is written
    (SEC4b; a block file too, SEC-H): never written over, never a state again (out of the
    states' `*.json`), listed by `unreadable_states` until the operator removes it.
    `directory`: the isolations' by default. Returns the file set aside, "" if none (its
    incident start is lost: the new state says so, ISO3). `keep` (an isolation's, xr2): copied,
    the file left until the new state replaces it — a copy already aside with its bytes reused."""
    directory = _ISOLATION_STATE_DIR if directory is None else directory
    if not _unreadable_in(directory, vm_ref):
        return ""
    f = _state_file(directory, vm_ref)
    (directory / ASIDE_DIR).mkdir(mode=0o700, exist_ok=True)
    data = _bytes_of(f) if keep else None    # r3: one the process can't read (rights, a directory): moved
    n, aside = 1, directory / ASIDE_DIR / f.name
    while aside.exists():
        if data is not None and _bytes_of(aside) == data:
            return aside.name
        n += 1
        aside = directory / ASIDE_DIR / f"{f.stem}-{n}.json"
    if data is not None:
        _atomic_write_text(aside, data.decode("utf-8", "surrogateescape"))
    else:
        os.replace(f, aside)
    return aside.name


def _unreadable_in(directory: Path, vm_ref: str) -> bool:
    """This VM's state file in `directory` is there and can't be read (SEC4b, SEC-H)."""
    f = _state_file(directory, vm_ref)
    return f is not None and f"{directory.name}/{f.name}" in unreadable_states()


def _load_isolation_state(vm_ref: str) -> dict | None:
    """The recorded isolation, or None if absent or unreadable.

    An unreadable file is reported, not raised: release_isolation then recomputes the
    rule names on every NIC (they are deterministic), so a corrupt file can no longer
    make an isolation impossible to lift from the CLI. A NIC in our quarantine waits for
    it: the original it may record is unknown (`_recorded_original`, SEC4b).
    """
    f = _state_file(_ISOLATION_STATE_DIR, vm_ref)
    if f is None:
        return None
    try:
        data = json.loads(f.read_text())
        if not _readable_shape(data, dict):
            raise ValueError("not the shape of an isolation state")
        return data
    except (OSError, ValueError) as e:
        _console.print(
            f"[yellow]Isolation state unreadable for {_vm_ref(vm_ref)[0]} ({e}) — rules looked for by their "
            "name on each NIC of the VM; a NIC in quarantine, or the VM deleted (its NICs "
            "unknown), waits until it is repaired or removed.[/yellow]"
        )
        return None


def _isolation_unreadable(vm_ref: str) -> bool:
    """This VM's isolation state file is there and can't be read (SEC4b)."""
    return _unreadable_in(_ISOLATION_STATE_DIR, vm_ref)


def _clear_isolation_state(vm_ref: str) -> None:
    f = _state_file(_ISOLATION_STATE_DIR, vm_ref)
    if f is not None and f.exists() and not _isolation_unreadable(vm_ref):   # kept: the operator's (I3U)
        f.unlink()


def unreadable_states() -> list[str]:
    """The isolation and block state files that can't be read: unparsable, an I/O error,
    or not the shape Glorfindel writes (an object per isolation, a list of entries per
    block file). What such a file holds is unknown — never "nothing": a reader that
    decides on the absence of a state (the orphan sweep) does nothing while one is listed
    (SEC3, N-06). `<directory>/<file>`, sorted; a directory that can't be listed, as
    `<directory>/` (SEC13, R-07: `Path.glob` read it as empty, every reader with it).
    Set aside (SEC4b): listed while it exists, readable or not — to report by hand into
    the current state, never a state of its own again."""
    out, iso, blk = [], _ISOLATION_STATE_DIR.name, _BLOCK_STATE_DIR.name
    for directory, shape, label in ((_ISOLATION_STATE_DIR, dict, iso), (_BLOCK_STATE_DIR, list, blk),
                                    (_ISOLATION_STATE_DIR / ASIDE_DIR, None, f"{iso}/{ASIDE_DIR}"),
                                    (_BLOCK_STATE_DIR / ASIDE_DIR, None, f"{blk}/{ASIDE_DIR}")):
        try:
            names = os.listdir(directory)
        except FileNotFoundError:
            continue
        except OSError:
            names, out = [], out + [f"{label}/"]
        for name in [n for n in names if shape is None or n.endswith(".json")]:
            try:
                data = json.loads((directory / name).read_text()) if shape else None
            except (OSError, ValueError):
                data = None
            if not (shape and _readable_shape(data, shape)):
                out.append(f"{label}/{name}")
    return sorted(out)


def _readable_shape(data, shape) -> bool:
    """The shape Glorfindel writes: an object per isolation whose placements, when it has
    some, are a list of objects, beside its resource id — a non-empty string, written with
    every state since placements exist (#8, 06/19); only an older single-NSG state may
    lack it (SEC4b); a partial release's keys too (ISO18). A list of objects per block file."""
    if shape is list:
        return isinstance(data, list) and all(isinstance(e, dict) for e in data)
    if not isinstance(data, dict) or not _release_keys_readable(data):
        return False
    if "placements" not in data:
        return True
    placements, rid = data["placements"], data.get("resource_id")
    return (isinstance(rid, str) and bool(rid.strip()) and isinstance(placements, list)
            and all(isinstance(p, dict) for p in placements))


def active_isolations() -> list[dict]:
    """Return all active isolation state files (VMs that Glorfindel has isolated). An
    unreadable one is left out — `unreadable_states` lists it, for the readers (SEC4b)."""
    result = []
    for f in _ISOLATION_STATE_DIR.glob("*.json"):
        try:
            state = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        rid = state.get("resource_id") if _readable_shape(state, dict) else None
        if rid and isinstance(rid, str):
            result.append({**state, "vm_name": rid.rstrip("/").rsplit("/", 1)[-1], "state_key": f.stem})
    return result


def _previous_placements(resource_id: str) -> list[dict]:
    return list((_load_isolation_state(resource_id) or {}).get("placements") or [])


def _isolation_placement_key(p: dict) -> tuple:
    if p.get("kind") == "quarantine":
        return ("quarantine", (p.get("nic_id") or "").rstrip("/").lower())
    return ("rules", (p.get("nsg_rg") or "").lower(), (p.get("nsg_name") or "").lower(),
            (p.get("rule_in") or "").lower())


def _merge_isolation_placements(old: list[dict], new: list[dict]) -> list[dict]:
    """A re-isolation's placements, plus the earlier ones it didn't redo: a deny left
    on another NSG, under an older name, or on a NIC the new attempt didn't reach is
    still on Azure — release must know it."""
    keys = {_isolation_placement_key(p) for p in new}
    return new + [p for p in old if _isolation_placement_key(p) not in keys]


def _merge_placements(old: list[dict], new: list[dict]) -> list[dict]:
    """Union of block placements, keyed by (NSG, rule) — a re-block after a partial
    failure must keep track of the rules of BOTH attempts."""
    seen = {(p.get("nsg_rg"), p.get("nsg_name"), p.get("rule")) for p in new}
    return new + [p for p in old if (p.get("nsg_rg"), p.get("nsg_name"), p.get("rule")) not in seen]


def _save_block_state(
    vm_name: str, ip: str, resource_id: str,
    nsg: str = "", nsg_scope: str = "", rule: str = "", scoped: bool = True,
    placements: list | None = None, partial: bool = False, threat_port: int | None = None, alive=None,
    exposed: dict | None = None, subnet: str | None = None,
) -> None:
    """`exposed` (SEC2c, glorfindel/exposed_zone.py `mark`): a block of the exposed zone — its zone, its
    deadline, who held the address —, kept with a new entry: a block written again (a retry, the
    reassertion's) keeps the deadline of its first write, and an Internet block stays one; written whole
    over an unblock that failed or was cut off, it is a new episode, judged anew.

    `subnet` (RSM3b): of a perimeter block (`scoped` False), the id of the subnet it protects — its primary
    NIC's when it was laid —, noted `perimeter_subnet`: its pair is gone once its NSG is no longer there,
    whatever NIC of the VM that NSG still governs elsewhere. Written again on the same NSG, the subnet first
    noted stays; on another NSG, the subnet of that write; none known, the entry is without it, judged by
    RSM3's criterion, as an earlier version's."""
    from datetime import datetime, timezone
    # A file that can't be read is set aside first (SEC-H), as an isolation's: read as no entry
    # and written over, the blocks of the other addresses it held were lost — their rules left on
    # Azure, never reasserted.
    _set_aside_unreadable(resource_id or vm_name, _BLOCK_STATE_DIR)
    entries = _load_block_entries(resource_id or vm_name)
    prev = next((e for e in entries if e.get("ip") == ip), None)
    if prev is None:
        # Record the NSG + scope so the representation matches Azure reality:
        # nsg_scope="subnet" → rule lives on a shared subnet NSG, "nic" → on the VM NIC.
        # scoped=True → rule only affects THIS VM (NIC, or subnet+VM-IP addressing);
        # False would be a subnet-wide `any` rule → War Room shows the ⚠ blast-radius chip.
        # placements[] → one rule per NIC (multi-NIC VM block); nsg/rule mirror the first
        # placement for /api/state + legacy display.
        entries.append({
            "ip": ip, "resource_id": resource_id,
            "blocked_at": datetime.now(timezone.utc).isoformat(),
            "nsg": nsg, "nsg_scope": nsg_scope, "rule": rule, "scoped": scoped,
            "placements": placements or [],
            "partial": partial,
            "threat_port": threat_port,
            **({"exposed": exposed} if exposed else {}),
            **({"perimeter_subnet": subnet} if subnet and not scoped else {}),
        })
    else:
        # The IP already recorded (a retry, another scope): merged, every rule known to unblock.
        # Written whole, it supersedes a failed or cut-off unblock: its marks go (L1B, #355).
        if not scoped:
            # The subnet already noted for this NSG stays (RSM3b's review): a pair written again there — the
            # reassertion's put-back above all — is the same perimeter, never moved to the primary NIC's subnet
            # of the moment (a world said or silent by a put-back between); nor erased by a write that couldn't
            # read it. Another NSG, another perimeter: its own subnet, or none known.
            kept = prev.get("perimeter_subnet") if (prev.get("nsg") or "").lower() == nsg.lower() else None
            prev.update(nsg=nsg, nsg_scope=nsg_scope, rule=rule, scoped=False, perimeter_subnet=kept or subnet)
            if not (kept or subnet):
                prev.pop("perimeter_subnet", None)
        # An unblock's entry (failed, or cut off before its last write): only what is still on
        # Azure (`alive`, the provider's reading) — the rest the unblock took off (U7D's review).
        old = prev.get("placements") or []
        if alive is not None and not partial and (prev.get("unblock_failed") or prev.get("unblocking_at")):
            old = [p for p in old if alive(p)]
        prev["placements"] = _merge_placements(old, placements or [])
        prev["partial"] = partial
        # SEC2c (the review): written whole over an unblock that failed or was cut off — a lift of the
        # exposed zone's, its deadline past —, a new block, a new episode: its own judgement and its own
        # deadline, never the one past (it was lifted at the next pass).
        if not partial and (prev.get("unblock_failed") or prev.get("unblocking_at")):
            prev.pop("exposed", None)
            prev.update({"exposed": exposed} if exposed else {})
        for mark in () if partial else ("unblock_failed", "unblocking_at", "stale_alerted_at"):
            prev.pop(mark, None)
        # And the disappearance said before it: a new block, a new episode — as a re-isolation
        # writes its state anew. Kept, the drift mark of a card the operator had acknowledged
        # silenced what the new entry still names and Azure no longer has (a merged perimeter
        # lifted by another VM's unblock), its rules rewritten since (L1Q, #363). And its
        # re-application: kept, the next disappearance read « une deuxième fois (déjà reposée
        # le <before the block>) » and was never put back outside human_only. And the first time's
        # mark of a pair written partial (RW2, #555): its card is about a write this one supersedes.
        for mark in () if partial else ("drift_alerted_at", "drift_said", "reasserted_at", "partial_unsaid"):
            prev.pop(mark, None)
        # And the mark of a perimeter pair said off its subnet (`perimeter_off_said`, RSM3): kept, a card
        # the operator had acknowledged silenced the pair the new entry still names, its NSG still off the
        # subnet — the VM's block written again, nothing said of the pair at any pass after (REL068b).
        if not partial:
            prev.pop("perimeter_off_said", None)
        # The port of the last block written whole, None (every port) too: an earlier 22 kept hid a bypass
        # on 443 (L1P, #478). A partial one, held by its mark, only adds a port it knows.
        if threat_port is not None or not partial:
            prev["threat_port"] = threat_port
    _note_written("blocks", entries)
    _write_state(_BLOCK_STATE_DIR, vm_name, resource_id, entries)


def _load_block_entries(vm_ref: str) -> list[dict]:
    """Return the recorded block entries for a VM (empty if none). `vm_ref`: a short
    name or a full resource id (see _state_file)."""
    f = _state_file(_BLOCK_STATE_DIR, vm_ref)
    if f is None:
        return []
    try:
        data = json.loads(f.read_text())
    except Exception:
        return []
    return data if _readable_shape(data, list) else []


def _clear_block_state(vm_ref: str, ip: str) -> None:
    """This IP's entry gone from the VM's block file — the others kept. A file that can't be read
    stays as it is (SEC-H): read as empty, it was deleted with the blocks of the other addresses,
    their rules left on Azure without a state; it is the operator's, listed by `unreadable_states`."""
    f = _state_file(_BLOCK_STATE_DIR, vm_ref)
    if f is None or _unreadable_in(_BLOCK_STATE_DIR, vm_ref):
        return
    entries = [e for e in _load_block_entries(vm_ref) if e.get("ip") != ip]
    if entries:
        _atomic_write_text(f, json.dumps(entries))
    else:
        f.unlink()


def _update_block_entry(vm_ref: str, ip: str, **fields) -> None:
    """Annotate an existing block entry (e.g. the rules an unblock could not remove). A file
    that can't be read is left as it is (SEC-H)."""
    f = _state_file(_BLOCK_STATE_DIR, vm_ref)
    if f is None or _unreadable_in(_BLOCK_STATE_DIR, vm_ref):
        return
    entries = _load_block_entries(vm_ref)
    for e in entries:
        if e.get("ip") == ip:
            e.update(fields)
    if entries:
        _atomic_write_text(f, json.dumps(entries))


def active_blocks() -> list[dict]:
    """Return all active IP blocks per VM ({vm_name, resource_id, ip, blocked_at})."""
    result = []
    if not _BLOCK_STATE_DIR.exists():
        return result
    for f in _BLOCK_STATE_DIR.glob("*.json"):
        try:
            for entry in json.loads(f.read_text()):
                vm = (entry.get("resource_id") or "").rstrip("/").rsplit("/", 1)[-1] or f.stem
                result.append({**entry, "vm_name": vm, "state_key": f.stem})
        except Exception:
            pass
    return result
