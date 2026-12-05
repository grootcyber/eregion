"""CFG5 (#1319): the history of glorfindel-config.yaml — one line per change, in the watch's own directory
(docs/design/configuration-console.md §3.4, §4.3).

``runs/glorfindel/config/history.jsonl``: written by the watch, and by the CLI that runs in its container
(the same directory) — never by the console, which mounts ``runs/glorfindel`` read-only, nor by the bot,
which mounts ``runs/glorfindel/config`` read-only. A console taken can neither forge an author, a reason nor
a date there, nor hide a change it made.

A line (``line``):

- ``at``, ``by`` (``via``: ``console-token`` with its session, ``cli``, ``outside`` for an edit the watch saw
  and no writer noted, ``watch`` for what the watch did itself: the first reading, the configuration lost),
  ``request`` (the queue's id, or ""), ``kind`` (``change``, ``confirm``, ``first``, ``lost``);
- ``op`` and ``args`` — **they are what counts**: ``previous`` the entry aimed at as it was before; ``diff``
  serves the display only, **it is never applied**;
- ``class``, ``latent``, ``reasons`` (glorfindel/config_class.py, from the two texts alone), ``loud``;
- ``before`` and ``after``, the digests of the file (glorfindel/config_edit.py, ``digest``);
- ``backends_removed``: the detection backends a change takes away (CFG3b, Jonathan 24/11: a removal is a
  change, not a state — the view « Relaxed » has no line of it; this history has, classed « relax »).

The journal is bounded: past MAX_BYTES, it is renamed ``history.1.jsonl`` (one generation kept) and begun
again — by the writer that holds the lock on the file ``history.jsonl`` names, never on one another writer
turned between its opening and its lock (HST1, #1631: that one renamed the new journal over the generation
it held, lost). Appended under an exclusive lock, each line written whole or raised (ATW2, #1624: a write that took
fewer bytes is taken again from where it stopped, one that takes none raises, what it left truncated off:
raised means not written); a line begins with a line break when the file does not end with one, so a line
cut and left (the truncation refused too, a crash) never takes the next with it.

Read without a lock, the two generations together (HST2, #1646): a reader never holds a writer back, never
creates the journal, and never reads it alone in the instant a rotation leaves no ``history.jsonl`` (``[]``
before, the lines just turned into ``history.1.jsonl`` unread). Both files opened, the names are looked at
again: a rotation meanwhile, the read is taken again — at most REREAD_MAX times, then OSError, never ``[]``
in silence.
"""
from __future__ import annotations

import difflib
import errno
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from eregion_core import runs_layout

log = logging.getLogger(__name__)
STORE_PARTS = ("config",)
NAME = "history.jsonl"
OLD_NAME = "history.1.jsonl"   # the one generation kept
MAX_BYTES = 2 * 1024 * 1024
DIFF_MAX = 8 * 1024
READ_MAX = 1024 * 1024        # the tail read back (the console, the watch's confirmations)
REOPEN_MAX = 8                # the journal turned by another between our opening and our lock: opened again (HST1)
REREAD_MAX = 8                # the journal turned by a writer while it was read: read again (HST2)
KINDS = ("change", "confirm", "first", "lost")
CLI = {"via": "cli", "user": "", "name": "", "session": ""}


def default_dir() -> Path:
    """runs/glorfindel/config/, from the working directory as every reader of runs/ — the watch's own directory,
    never ~/.glorfindel, which the console writes."""
    return runs_layout.dir_of(runs_layout.GLORFINDEL).joinpath(*STORE_PARTS)


_DIR = default_dir()                 # the tests point it at tmp


def store_dir() -> Path:
    """runs/glorfindel/config/ — the watch's own directory of the configuration (SEC18)."""
    return _DIR


def history_path() -> Path:
    return _DIR / NAME


def now_iso(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")


def diff(before: str, after: str, name: str = "glorfindel-config.yaml") -> str:
    """The unified diff shown beside a line — bounded, never applied."""
    text = "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), name, name, n=1))
    return text if len(text) <= DIFF_MAX else text[:DIFF_MAX] + "\n… (cut)\n"


def by_of(by) -> dict:
    """``by`` as a line holds it: ``"cli"`` → the CLI's; a service's own words kept, as strings."""
    if by == "cli":
        return dict(CLI)
    if isinstance(by, dict):
        return {k: str(by.get(k, ""))[:80] for k in ("via", "user", "name", "session")}
    return {"via": str(by or "outside")[:40], "user": "", "name": "", "session": ""}


def backends_removed(before: dict, after: dict) -> list[str]:
    """The names of the monitoring backends ``before`` holds and ``after`` does not (CFG3b)."""
    def names(raw) -> set:
        items = raw.get("monitoring_backends") if isinstance(raw, dict) else None
        return {str(b.get("name")) for b in items or [] if isinstance(b, dict) and b.get("name")}
    return sorted(names(before) - names(after))


def previous(data: dict, op: dict):
    """The entry an operation aims at, as the file held it before (§3.4) — None when there was none."""
    from glorfindel.config_edit import _canon, _exact, form_paths
    name, args = op.get("op"), op.get("args") or {}
    data = data or {}
    sec, lst, dflt = form_paths(data)
    if name in ("set_mode", "unset_mode"):
        entries = (data.get(sec) or {}).get(lst) or []
        found = [entries[i] for i in _exact(entries, "match", str(args.get("vm", "")))]
        return found or None
    if name == "set_default_mode":
        return (data.get(sec) or {}).get(dflt)
    if name in ("exclude", "unexclude"):
        entries = data.get("exceptions") or []
        found = [entries[i] for i in _exact(entries, "asset_pattern", str(args.get("vm", "")))]
        return found or None
    if name in ("never_block_add", "never_block_remove"):
        want = _canon(args.get("address", ""))
        found = [x for x in data.get("never_block") or [] if _canon(x) == want]
        return found or None
    return None


def line(*, by, before_text: str, after_text: str, op: dict | None = None, request: str = "", said: dict | None = None,
         kind: str = "change", loud: str | None = None, now: datetime | None = None, **extra) -> dict:
    """One line of the history (module docstring) from the two texts: their digests, the diff shown, the
    entry aimed at before, the backends taken away."""
    import yaml
    from glorfindel.config_edit import digest
    if kind not in KINDS:
        raise ValueError(f"not a kind of the history: {kind!r}")

    def raw(text: str) -> dict:
        try:
            data = yaml.safe_load(text) if text.strip() else {}
        except yaml.YAMLError:
            return {}
        return data if isinstance(data, dict) else {}
    rb, ra = raw(before_text), raw(after_text)
    said = said or {}
    return {
        "at": now_iso(now), "kind": kind, "by": by_of(by), "request": str(request or ""),
        "op": (op or {}).get("op", ""), "args": dict((op or {}).get("args") or {}),
        "previous": previous(rb, op) if op else None,
        "class": said.get("class", "unknown"), "latent": bool(said.get("latent")),
        "reasons": [str(r)[:300] for r in said.get("reasons") or []][:40],
        "loud": loud if loud is not None else said.get("loud_said"),
        "before": digest(before_text), "after": digest(after_text),
        "backends_removed": backends_removed(rb, ra),
        "diff": diff(before_text, after_text) if before_text != after_text else "",
        **extra,
    }


_APPEND = os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC   # read: its last byte


def _write_all(fd: int, data: bytes) -> None:
    """Every byte of ``data``, or OSError (ATW2): a short write taken again, one that takes none raised."""
    view, total = memoryview(data), len(data)
    while view:
        n = os.write(fd, view)
        if n <= 0:
            raise OSError(errno.ENOSPC, f"short write: {total - len(view)} of {total} bytes written")
        view = view[n:]


def _same_file(fd: int, path: Path) -> bool:
    """The file ``fd`` holds is the one ``path`` names now — False when ``path`` is gone or names another."""
    try:
        now = os.stat(path, follow_symlinks=False)
    except FileNotFoundError:
        return False
    held = os.fstat(fd)
    return (held.st_ino, held.st_dev) == (now.st_ino, now.st_dev)


def _open_locked(path: Path) -> int:
    """``path`` opened and locked exclusively — the file it names once the lock is held (HST1, #1631). Another
    writer may turn the journal between our opening and our lock: the file we then hold is
    ``history.1.jsonl``, and a rotation of ours would rename the new journal over it, a generation lost.
    So, the lock held, the file held is compared to the one ``path`` names (inode, device); another, or
    none, it is closed and opened again — at most REOPEN_MAX times, then OSError (raised: not written)."""
    import fcntl
    for _ in range(REOPEN_MAX):
        fd = os.open(path, _APPEND, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            if _same_file(fd, path):
                return fd
        except BaseException:
            os.close(fd)
            raise
        os.close(fd)
    raise OSError(errno.EAGAIN, f"{path}: turned by another writer each of {REOPEN_MAX} times it was opened")


def append(entry: dict, path: Path | None = None) -> None:
    """One line appended whole, under an exclusive lock — the journal renamed once past MAX_BYTES. Raises
    OSError when it cannot be written, whole or at all (the writer says it: ``history_error`` for a change,
    the watch's words for its own lines and an edit from outside). Raised means not written: the bytes a cut
    write left are truncated off under the same lock (ATW2's review — else the next line's break would make
    a line said unwritten readable, a ``confirm`` applied); should that fail too, it is logged and the error
    raised: a line cut short is skipped by ``read`` (never the next), one cut at its break alone may read."""
    path = path or history_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(entry, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")
    fd = _open_locked(path)
    try:
        size = os.fstat(fd).st_size
        if size and size + len(data) > MAX_BYTES:          # never an empty journal over history.1 (HST2)
            os.replace(path, path.with_name(OLD_NAME))
            old, fd = fd, -1                               # closed once, raise or not: never a number reused
            os.close(old)
            fd = _open_locked(path)                        # checked again: another may have turned it since
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":     # a line cut before: this one begins on its own
            data = b"\n" + data
        try:
            _write_all(fd, data)
        except BaseException:
            try:                                           # raised means nothing written: the cut part off
                os.ftruncate(fd, size)
            except OSError as exc:
                log.warning("history %s: a cut line could not be taken off (%s)", path, exc.strerror or exc)
            raise
    finally:
        if fd >= 0:
            os.close(fd)


def _open_or_none(path: Path) -> int | None:
    """A descriptor on ``path`` read only, never created, never through a link — None when it is gone."""
    from eregion_core import channel_reader
    try:
        return channel_reader.open_regular(path)
    except FileNotFoundError:
        return None


def _names(path: Path, fd: int | None) -> bool:
    """``path`` names now the file ``fd`` holds — or, ``fd`` None, names nothing."""
    if fd is not None:
        return _same_file(fd, path)
    try:
        os.stat(path, follow_symlinks=False)
    except FileNotFoundError:
        return True
    return False


def _tail(fd: int | None, budget: int) -> tuple[bytes, bool]:
    """(the last ``budget`` bytes the file holds, from the start of a line — a line cut by the bound skipped;
    cut: the file was not read from its start)."""
    if fd is None or budget <= 0:
        return b"", False
    size = os.fstat(fd).st_size
    start = max(0, size - budget)
    raw, at = [], start
    while at < size:
        chunk = os.pread(fd, size - at, at)
        if not chunk:
            break
        raw.append(chunk)
        at += len(chunk)
    data = b"".join(raw)
    if start:
        data = data.split(b"\n", 1)[1] if b"\n" in data else b""
    return data, start > 0


def _generations(path: Path) -> tuple[bytes, bytes] | None:
    """(history.1's tail, history.jsonl's tail), READ_MAX bytes in all from the end, never a gap — history.1 read
    only when history.jsonl was read whole (a line cut by the bound there: none of history.1, older than it).
    As they stood together at one instant: both opened, then both names looked at again; a rotation meanwhile,
    None (read again). The descriptors held keep each inode from being given again, and nobody renames
    history.1 back: no ABA."""
    cur = prev = None
    try:
        cur = _open_or_none(path)
        prev = _open_or_none(path.with_name(OLD_NAME))
        if not (_names(path, cur) and _names(path.with_name(OLD_NAME), prev)):
            return None
        now, cut = _tail(cur, READ_MAX)
        return _tail(prev, 0 if cut else READ_MAX - len(now))[0], now
    finally:
        for fd in (cur, prev):
            if fd is not None:
                os.close(fd)


def _lines(raw: bytes) -> list[dict]:
    out = []
    for text in raw.decode("utf-8", "replace").splitlines():
        try:
            item = json.loads(text)
        except ValueError:
            continue
        if isinstance(item, dict) and isinstance(item.get("after"), str):
            out.append(item)
    return out


def read(limit: int | None = None, path: Path | None = None) -> list[dict]:
    """The last lines (``limit`` at most), oldest first — history.1's then history.jsonl's, at most READ_MAX
    bytes in all from the end, never a gap; a line that is not one skipped. Absent or unreadable: []. A rotation by a writer during
    each of REREAD_MAX reads: OSError (HST2) — never a generation half read, never [] in silence."""
    path = path or history_path()
    for _ in range(REREAD_MAX):
        try:
            got = _generations(path)
        except OSError as exc:
            log.warning("history %s: unreadable (%s)", path, exc.strerror or exc)
            return []
        if got is not None:
            out = _lines(got[0]) + _lines(got[1])
            return out[-limit:] if limit else out
    raise OSError(errno.EAGAIN, f"{path}: turned by a writer each of {REREAD_MAX} times it was read")


def unreadable_why(exc: OSError) -> str:
    """Why `read` raised, as a fixed text — never the journal's path the error carries: what the console and a
    request's receipt show (HST2)."""
    if exc.errno == errno.EAGAIN:
        return "turned by a writer at each read"
    return os.strerror(exc.errno) if exc.errno else type(exc).__name__


def accounted(before: str, after: str, lines: list[dict]) -> dict | None:
    """The line that accounts for the file going from the digest ``before`` to ``after`` — written by the
    one who made the change (the watch for the queue, the CLI) — or None: no writer noted it, an edit from
    outside."""
    for item in reversed(lines):
        if item.get("kind") == "change" and item.get("after") == after and item.get("before") == before:
            return item
    return None


def record(text_before: str, text_after: str, *, by, op: dict | None = None, request: str = "",
           said: dict | None = None, path: Path | None = None) -> dict:
    """The line of a change a writer made (edit_config, under the file's lock): written, and returned."""
    # A queue write may follow the priority baseline in the same second (PRI2c).
    timing = {"at": datetime.now(timezone.utc).isoformat()} if request else {}
    entry = line(by=by, before_text=text_before, after_text=text_after, op=op, request=request, said=said, **timing)
    append(entry, path)
    return entry
