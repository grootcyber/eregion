"""The lift holds (LEV3, #690; docs/design/levee-probation.md §3.4, Q12, Q15): ~/.glorfindel/lift_holds.json.

A hold keeps a VM in quarantine after its restore: the watch reads it at case 3 of the rule
(glorfindel/response/lift.py) and never lifts while it is there. It ONLY ADDS A GUARD: forged, it keeps a
VM in quarantine, never lifts one (a denial of service on a VM already cut off, said on its card).

  - set     the console's « Keep in quarantine » — the verb ``hold_lift`` of the signed queue (FS1), the
            watch writing it; while the queue is off, the console's route writes it itself (FS1c, the
            synchronous path): ``glorfindel lift-hold set <vm> --yes``;
  - clear   a human's gesture alone, traced in the operator's journal: the console's « Release hold »
            (``clear_lift_hold``, the console only) or ``glorfindel lift-hold clear <vm> --yes`` on
            Imladris. The watch NEVER clears a hold, the bot never does, and a hold never expires.

A file that can't be read holds every VM it might name: read as a hold, never as none (said).
"""
from __future__ import annotations

import contextlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

HOLDS_FILE = Path.home() / ".glorfindel" / "lift_holds.json"
_LOCK = threading.Lock()
UNREADABLE = "lift_holds.json unreadable: read as a hold on every VM"


def _key(resource_id: str) -> str:
    return str(resource_id or "").rstrip("/").lower()


def _load() -> dict:
    """{key: hold}. Raises ValueError when the file is there but not a table of holds."""
    try:
        text = HOLDS_FILE.read_text()
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    data = json.loads(text)
    # Relecture 1 (Codex 10): each hold a record that says its VM — an entry `{}`, or of another shape, is
    # no hold read « none »: the file is unreadable, every VM held.
    if not isinstance(data, dict) or not all(isinstance(v, dict) and isinstance(v.get("resource_id"), str)
                                             and v.get("resource_id") for v in data.values()):
        raise ValueError("not a table of holds")
    return data


@contextlib.contextmanager
def _file_lock():
    """Between processes (relecture 1, Opus 4): the console's synchronous route, the CLI and the watch's
    queue write the file each from its own process — `flock` on a file beside it, as `_vm_lock` does."""
    import fcntl
    HOLDS_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(HOLDS_FILE.with_name(HOLDS_FILE.name + ".lock"), "a") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def held(resource_id: str) -> dict | None:
    """This VM's hold ({"resource_id", "at", "by", "why"}), or None. The file unreadable: a hold."""
    with _LOCK:
        try:
            return _load().get(_key(resource_id))
        except ValueError:
            return {"resource_id": resource_id, "at": "", "by": "?", "why": UNREADABLE}


def all_holds() -> list[dict]:
    with _LOCK:
        try:
            return list(_load().values())
        except ValueError:
            return [{"resource_id": "", "at": "", "by": "?", "why": UNREADABLE}]


def set_hold(resource_id: str, by: str, why: str = "") -> dict:
    """Hold this VM's lift. Raises OSError (not written) or ValueError (a file there, unreadable: never
    written over — a human reads it first)."""
    from glorfindel.response.state import _atomic_write_text
    rec = {"resource_id": resource_id, "at": datetime.now(timezone.utc).isoformat(),
           "by": str(by or "?")[:80], "why": str(why or "")[:200]}
    from glorfindel.response.locks import _vm_lock, writer_wait_s
    # Tour 4 (Codex T3-1): the VM's lock first — the one a lift's gesture holds from its last reading of the
    # guards to its network write: a hold is written before that gesture, or after it, never in between.
    # The order is always the VM's lock, then this file's. A lock not had in time: not written (OSError).
    try:
        with _vm_lock(str(resource_id or "").rstrip("/").rsplit("/", 1)[-1], timeout=writer_wait_s()):
            with _LOCK, _file_lock():
                data = _load()
                data[_key(resource_id)] = rec
                _atomic_write_text(HOLDS_FILE, json.dumps(data, indent=1, sort_keys=True))
    except TimeoutError as exc:
        raise OSError(f"the VM is held by another write: the hold not written ({exc})") from None
    return rec


def clear_hold(resource_id: str) -> dict | None:
    """A HUMAN's gesture (module docstring): the hold removed, returned (None: there was none). The caller
    traces it. Raises OSError or ValueError as ``set_hold``."""
    from glorfindel.response.state import _atomic_write_text
    with _LOCK, _file_lock():
        data = _load()
        rec = data.pop(_key(resource_id), None)
        if rec is not None:
            _atomic_write_text(HOLDS_FILE, json.dumps(data, indent=1, sort_keys=True))
    return rec
