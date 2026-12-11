"""What the channel's pulls keep on this host beyond the windows (SEC-L, #1985, V-08).

The campaigns (``pull_campaigns``), the reports of the runs launched alone (``pull_runs``) and
Orodruin's word (``pull_orodruin``) are held like the windows (SEC-A1b, #642):

- **a ceiling**: where a pull writes, at most ``MAX_PULLED_FILES`` files and ``MAX_PULLED_BYTES``
  in all (``eregion_core/exercise_channel.py``, said once for every pull). Past either, nothing
  new is pulled there — a file here pulled again still is —, said once while it lasts (``Room``).
  Counted by lstat, never through a link, and the count itself stops at the ceiling;
- **a purge**: what the channel no longer lists, ``KEEP_S`` after it came, is removed — only after
  a listing seen whole (cut short by the pull's budget or at ``MAX_BLOBS`` names, it purges
  nothing), never through a link, and never a file this host wrote itself: a campaign without its
  ``PULLED`` marker, a run report without its mark in ``PULLED_RUNS``, Orodruin's contract or the
  drill's files are never touched.

``KEEP_S`` is 120 days (Jonathan, 11/12): they cover what the coverage reads. Its evolution
(eregion_console/coverage.py, ``evolution``) draws 12 weekly points, the oldest 77 days back, and
each reads the 30 days before it (``WINDOW_DAYS``): 107 days in all. A proof past its 30 days
stays ``stale``, its age said, until 120 days; past them its runs are purged and its line reads
``never``. The channel itself drops a blob 9 days after its last write (infra/orodruin,
``channel_retention_days``). The ceiling holds the disk; the purge
keeps the ceiling from being reached by the months.
"""
from __future__ import annotations

import contextlib
import itertools
import os
import shutil
import stat
import time
from pathlib import Path

from eregion_core.exercise_channel import (MAX_PULLED_BYTES, MAX_PULLED_FILES, PULLED, _full_dirs,
                                           safe_part)
from eregion_core.terminal import literal

KEEP_S = 120 * 24 * 3600
# A purge that failed on a path: said once, not at every pull.
_unpurged: set[str] = set()


def held(directory: Path, *, cap: int = MAX_PULLED_FILES) -> tuple[int, int]:
    """(entries, bytes) below ``directory`` — every entry counts, a directory too; by lstat, never
    through a link; the count stops at ``cap`` entries (the directory is full by then)."""
    entries = size = 0
    stack = [str(directory)]
    while stack and entries < cap:
        try:
            with os.scandir(stack.pop()) as found:
                for entry in found:
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:          # gone since it was listed
                        continue
                    entries += 1
                    size += st.st_size
                    if stat.S_ISDIR(st.st_mode):
                        stack.append(entry.path)
                    if entries >= cap:
                        break
        except OSError:
            continue
    return entries, size


def held_runs(directory: Path, marks: Path, *, cap: int = MAX_PULLED_FILES) -> tuple[int, int]:
    """(reports, bytes) the run reports pulled hold — one per mark in ``marks``, its report's size by
    lstat; the watch's own files beside them are not the pull's."""
    reports = size = 0
    for entry in _names(marks, cap):
        reports += 1
        with contextlib.suppress(OSError):    # no report: its mark counts alone
            st = os.lstat(Path(directory) / f"{entry.name}.json")
            if stat.S_ISREG(st.st_mode):
                size += st.st_size
    return reports, size


class Room:
    """What a pull may still add under ``directory`` — counted once, at its first new file, then
    kept up to date by the pull (``took``)."""

    def __init__(self, directory: Path, what: str, say=print, count=None):
        self.directory, self.what, self.say = Path(directory), what, say
        self._count = count or (lambda: held(self.directory))
        self.held: list[int] | None = None

    def admits(self) -> bool:
        """Whether one more new file may be written there; past the ceiling, said once while it
        lasts — again only after a pull found room there, then found it full again."""
        if self.held is None:
            self.held = list(self._count())
        key = str(self.directory)
        if self.held[0] >= MAX_PULLED_FILES or self.held[1] >= MAX_PULLED_BYTES:
            if key not in _full_dirs:
                _full_dirs.add(key)
                self.say(literal(
                    f"[exercise-channel] {self.what} hold {self.held[0]} files, {self.held[1]} bytes "
                    f"(MAX_PULLED_FILES {MAX_PULLED_FILES}, MAX_PULLED_BYTES {MAX_PULLED_BYTES}): "
                    f"nothing new pulled there until they are purged — said once while it lasts"))
            return False
        _full_dirs.discard(key)
        return True

    def took(self, size: int, files: int = 1) -> None:
        if self.held is not None:
            self.held[0] += files
            self.held[1] += size


def purge_campaigns(root: Path, listed: set[str], *, now: float | None = None, say=print) -> int:
    """Remove each campaign pulled — its ``PULLED`` marker here — that the listing no longer holds,
    its marker last touched (its last pull, or the last listing that held it up to date) more than
    ``KEEP_S`` ago: the whole directory, its report with it. How many were removed."""
    cutoff = (time.time() if now is None else now) - KEEP_S
    gone = 0
    for entry in _names(root):
        if entry.name in listed or not entry.is_dir(follow_symlinks=False):
            continue
        if not _old(Path(entry.path) / PULLED, cutoff):
            continue        # one of this host's own, or one listed lately
        if _remove(Path(entry.path), shutil.rmtree, say):
            gone += 1
    return _said(gone, "campaign(s)", say)


def purge_runs(directory: Path, marks: Path, listed: set[str], *, now: float | None = None,
               say=print) -> int:
    """Remove each run report pulled — its mark in ``marks`` — that the listing no longer holds, its
    mark (its last write) more than ``KEEP_S`` old: the report, then its mark. A report that is not a
    regular file is left, with its mark. How many were removed."""
    cutoff = (time.time() if now is None else now) - KEEP_S
    gone = 0
    for entry in _names(marks):
        rid = entry.name
        if rid in listed or not safe_part(rid) or not _old(Path(entry.path), cutoff):
            continue
        report = Path(directory) / f"{rid}.json"
        if os.path.lexists(report) and not _regular(report):
            continue
        if (not os.path.lexists(report) or _remove(report, os.unlink, say)) \
                and _remove(Path(entry.path), os.unlink, say):
            gone += 1
    return _said(gone, "run report(s)", say)


def purge_orodruin(directory: Path, listed: set[str], *, now: float | None = None,
                   say=print) -> int:
    """Remove each request's status (``requests/<id>.json``) the listing no longer holds, written
    more than ``KEEP_S`` ago — never Orodruin's contract nor the drill's files. How many."""
    cutoff = (time.time() if now is None else now) - KEEP_S
    requests = Path(directory) / "requests"
    if not _real_dir(requests):
        return 0
    gone = 0
    for entry in _names(requests):
        if not entry.name.endswith(".json") or f"requests/{entry.name}" in listed:
            continue
        if _old(Path(entry.path), cutoff) and _remove(Path(entry.path), os.unlink, say):
            gone += 1
    return _said(gone, "request status(es) of Orodruin", say)


def _names(directory: Path, cap: int = MAX_PULLED_FILES) -> list[os.DirEntry]:
    """The entries of ``directory``, at most ``cap`` — none when it is absent or not a real
    directory (a link is never crossed)."""
    if not _real_dir(directory):
        return []
    try:
        with os.scandir(directory) as found:
            return list(itertools.islice(found, cap))
    except OSError:
        return []


def _real_dir(path: Path) -> bool:
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False


def _regular(path: Path) -> bool:
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _old(path: Path, cutoff: float) -> bool:
    """A regular file, by lstat, last written before ``cutoff``."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and st.st_mtime < cutoff


def _remove(path: Path, how, say) -> bool:
    try:
        how(path)
    except OSError as e:
        if str(path) not in _unpurged:
            _unpurged.add(str(path))
            say(literal(f"[exercise-channel] {path} not purged: {e} — said once"))
        return False
    _unpurged.discard(str(path))
    return True


def _said(gone: int, what: str, say) -> int:
    if gone:
        say(literal(f"[exercise-channel] {gone} {what} the channel no longer lists, pulled more than "
                    f"{KEEP_S // 86400} days ago, purged"))
    return gone

