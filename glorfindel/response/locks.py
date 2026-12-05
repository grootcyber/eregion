"""One writer at a time: per VM, per quarantine NSG, and per NSG a free priority is chosen on — a
thread lock plus an flock shared with the War Room and the CLI (moved from actions.py, A1; ISO17).
"""
from __future__ import annotations

import contextlib
import threading

from glorfindel.response.ids import _parse_nsg_resource_id
from glorfindel.response.state import _ISOLATION_STATE_DIR


_QUARANTINE_LOCKS: dict[str, threading.Lock] = {}
_QUARANTINE_LOCKS_GUARD = threading.Lock()
_NSG_LOCKS: dict[str, threading.Lock] = {}


@contextlib.contextmanager
def _quarantine_lock(nsg_id: str, timeout: float | None = None):
    """One writer at a time on a quarantine NSG (its creation, its tags): a thread lock
    (workers of one watch) plus an flock (the War Room and the CLI are other processes).
    Keyed `<rg>/<name>`, whether given an id or that pair. `timeout`: give up with
    TimeoutError after that many seconds (as _vm_lock)."""
    with _keyed_nsg_lock("_QUARANTINE_LOCKS", "quarantine", "quarantine NSG", nsg_id, timeout):
        yield


@contextlib.contextmanager
def _nsg_lock(nsg_id: str, timeout: float | None = None):
    """One writer at a time choosing a free priority on an NSG (ISO17, R-A13): the read of its rules, the
    priority chosen on it, the pair written — two VMs behind one subnet's NSG isolated at the same moment took
    the same priority, and Azure refused the second write. A thread lock plus an flock, keyed `<rg>/<name>` in
    lowercase as `_quarantine_lock`, in a registry of its own: the two are never the same lock.

    The order, everywhere: the VM's lock (`_vm_lock`, taken by the connector around the whole write) first, then
    this one — one NSG at a time, let go once its pair is written, before the next NSG is taken
    (`glorfindel.providers.azure.nsg_lock.OneNsgAtATime`). No one holding an NSG's lock waits for a VM's, nor for
    another NSG's: no deadlock. Not re-entrant: nothing under it takes it again. `timeout`: TimeoutError naming
    the NSG, before anything is written on it."""
    with _keyed_nsg_lock("_NSG_LOCKS", "nsg", "NSG", nsg_id, timeout):
        yield


@contextlib.contextmanager
def _keyed_nsg_lock(registry: str, prefix: str, label: str, nsg_id: str, timeout: float | None):
    """The lock of an NSG in `registry` (read at the call: a test's own registry reaches it), its flock
    `<prefix>-<hash>.lock` beside the VMs'."""
    import hashlib
    ref = nsg_id.rstrip("/")
    key = ("/".join(_parse_nsg_resource_id(ref)) if "/providers/" in ref.lower() else ref).lower()
    with _QUARANTINE_LOCKS_GUARD:
        lock = globals()[registry].setdefault(key, threading.Lock())
    if not lock.acquire(timeout=-1 if timeout is None else timeout):
        raise TimeoutError(f"{label} {key} busy")
    try:
        lock_dir = _ISOLATION_STATE_DIR.parent / "locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
        with open(lock_dir / f"{prefix}-{hashlib.sha1(key.encode()).hexdigest()[:12]}.lock", "a") as fh:
            try:
                import fcntl
                import time as _time
                if timeout is None:
                    fcntl.flock(fh, fcntl.LOCK_EX)
                else:
                    deadline = _time.monotonic() + timeout
                    while True:
                        try:
                            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            break
                        except BlockingIOError:
                            if _time.monotonic() >= deadline:
                                raise TimeoutError(f"{label} {key} busy (another process)")
                            _time.sleep(0.2)
            except ImportError:
                pass
            yield
    finally:
        lock.release()


_VM_LOCKS: dict[str, threading.RLock] = {}
_VM_LOCK_DEPTH = threading.local()


@contextlib.contextmanager
def _vm_lock(vm_name: str, timeout: float | None = None):
    """One writer at a time per VM (third review, T2): isolate, release, block, unblock
    and the reassertion. A thread lock (watch workers, reassert loop) plus an flock
    (the War Room and the CLI are other processes). Re-entrant within a thread — the
    reassertion re-isolates while holding it.

    `timeout` (background tasks): give up after that many seconds with TimeoutError
    instead of waiting behind a write that can last minutes (a session cut through Run
    Command) — fourth review, Q10/Q12. Writers keep waiting: they must serialise."""
    import hashlib
    key = (vm_name or "").lower()
    with _QUARANTINE_LOCKS_GUARD:
        lock = _VM_LOCKS.setdefault(key, threading.RLock())
    depth = getattr(_VM_LOCK_DEPTH, "d", None)
    if depth is None:
        depth = _VM_LOCK_DEPTH.d = {}
    if not lock.acquire(timeout=-1 if timeout is None else timeout):
        raise TimeoutError(f"VM {vm_name} busy (another write in progress)")
    try:
        if depth.get(key):
            depth[key] += 1
            try:
                yield
            finally:
                depth[key] -= 1
            return
        lock_dir = _ISOLATION_STATE_DIR.parent / "locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
        with open(lock_dir / f"vm-{hashlib.sha1(key.encode()).hexdigest()[:12]}.lock", "a") as fh:
            try:
                import fcntl
                import time as _time
                if timeout is None:
                    fcntl.flock(fh, fcntl.LOCK_EX)
                else:
                    deadline = _time.monotonic() + timeout
                    while True:
                        try:
                            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            break
                        except BlockingIOError:
                            if _time.monotonic() >= deadline:
                                raise TimeoutError(f"VM {vm_name} busy (another process is writing)")
                            _time.sleep(0.2)
            except ImportError:
                pass
            depth[key] = 1
            try:
                yield
            finally:
                depth[key] = 0
    finally:
        lock.release()


def writer_wait_s() -> float:
    """How long a writer waits for a VM's lock (GLORFINDEL_VM_LOCK_WAIT_S, 900 s; SEC-H): past it,
    TimeoutError — the write refused and said, never a worker frozen behind another one. Each ARM
    write under the lock is bounded too (`_finished`, GLORFINDEL_ARM_WRITE_TIMEOUT_S)."""
    import os
    try:
        value = float(os.environ.get("GLORFINDEL_VM_LOCK_WAIT_S") or 900)
    except ValueError:
        return 900.0
    return value if value > 0 else 900.0


def holds_vm_lock() -> bool:
    """This thread holds the lock of a VM (`_vm_lock`, its flock taken): what a webhook must never
    wait under — the notice is queued for the watch's pass instead (JUG2c, glorfindel/vm_notices.py)."""
    depth = getattr(_VM_LOCK_DEPTH, "d", None) or {}
    return any(d > 0 for d in depth.values())


_FILE_LOCKS: dict[str, threading.RLock] = {}
_FILE_LOCK_DEPTH = threading.local()


@contextlib.contextmanager
def _file_lock(lock_file, timeout: float | None = None):
    """One read-modify-write at a time of a file the watch, the console, the bot and the
    CLI all write (the escalations store — SEC3, V-10): a thread lock plus an flock on
    `lock_file`, as _vm_lock. Re-entrant within a thread. Writers wait: they must
    serialise, and each holds it for one rewrite of a local file.

    `timeout`: give up after that many seconds with TimeoutError, as _vm_lock — what the
    invariant machine's scheduler needs to try it without blocking (I3F, #292)."""
    from pathlib import Path
    path = Path(lock_file)
    key = str(path)
    with _QUARANTINE_LOCKS_GUARD:
        lock = _FILE_LOCKS.setdefault(key, threading.RLock())
    depth = getattr(_FILE_LOCK_DEPTH, "d", None)
    if depth is None:
        depth = _FILE_LOCK_DEPTH.d = {}
    if not lock.acquire(timeout=-1 if timeout is None else timeout):
        raise TimeoutError(f"{path.name} busy (another write in progress)")
    try:
        if depth.get(key):
            depth[key] += 1
            try:
                yield
            finally:
                depth[key] -= 1
            return
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(path, "a") as fh:
            try:
                import fcntl
                import time as _time
                if timeout is None:
                    fcntl.flock(fh, fcntl.LOCK_EX)
                else:
                    deadline = _time.monotonic() + timeout
                    while True:
                        try:
                            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            break
                        except BlockingIOError:
                            if _time.monotonic() >= deadline:
                                raise TimeoutError(f"{path.name} busy (another process is writing)")
                            _time.sleep(0.2)
            except ImportError:
                pass
            depth[key] = 1
            try:
                yield
            finally:
                depth[key] = 0
    finally:
        lock.release()
