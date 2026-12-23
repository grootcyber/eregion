"""ING2 (#2195): when a signal's lines were written, and how late they came (docs/design/mesure-en-retard.md, §3.5).

One line per signal of the data plane, in `~/.glorfindel/signal_timing.jsonl` — beside the signal, never in it: the
model, the routing and the detection's identity read none of it. An aggregated row gives its query's `Ing*` columns
when it returns them; a log line gives its own hour. Kept `KEEP_DAYS`, whatever the pollers' memory of what was sent.

A write that fails never holds a signal: `record` returns the fault, and the poller says it.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import threading
import time
from datetime import datetime, timezone

from glorfindel.arrival import COLUMNS
from glorfindel.correlation import instant

KEEP_DAYS = 30
PRUNE_EVERY_S = 86400.0
_TEXT_MAX = 300
_LOCK = threading.RLock()
_PRUNED: dict[str, float] = {}         # path → when this process last pruned it


def path():
    from glorfindel import actions     # beside the isolation state: a test's home redirects it
    return actions._ISOLATION_STATE_DIR.parent / "signal_timing.jsonl"


@contextlib.contextmanager
def _locked():
    """The watch's threads, then every process that writes the file."""
    from glorfindel.response.locks import _file_lock
    with _LOCK, _file_lock(path().with_name(path().name + ".lock")):
        yield


def _hour(value) -> str | None:
    at = instant(value) if value else None
    return at.astimezone(timezone.utc).isoformat() if at else None


def line_of(signal: dict, rule: str, row: dict, times: dict) -> dict:
    """What is kept of one signal, `row` the one it carries. An hour or a delay that cannot be read is left out, never guessed."""
    context = signal.get("context") or {}
    out = {"signal_id": str(signal.get("signal_id") or "")[:_TEXT_MAX],
           "at": datetime.now(timezone.utc).isoformat(), "rule": str(rule)[:_TEXT_MAX],
           "vm": str(signal.get("resource_id") or "")[:_TEXT_MAX] if context.get("attribution") == "asset" else ""}
    if hour := _hour(row.get("TimeGenerated")):
        return {**out, "TimeGenerated": hour}              # an event: its own hour says it all
    for name in COLUMNS[:2]:
        if hour := _hour(times.get(name)):
            out[name] = hour
    delay = times.get(COLUMNS[2])
    if type(delay) in (int, float) and math.isfinite(delay):
        out[COLUMNS[2]] = delay
    return out


def record(signal: dict, rule: str, row: dict, times: dict) -> str:
    """One line for this signal; the fault in words when it could not be written, else ''. Never raises."""
    try:
        line = json.dumps(line_of(signal, rule, row, times), ensure_ascii=True).encode("ascii") + b"\n"
        with _locked():
            target = path()
            _append(target, line)
            _prune(target)
        return ""
    except Exception as exc:           # noqa: BLE001 — a measure lost, said; never a signal held
        return f"signal_timing: {type(exc).__name__}: {exc}"


def _append(target, line: bytes) -> None:
    fd = os.open(target, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.fchmod(fd, 0o600)
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":      # a line cut short by a crash: it stays alone
            line = b"\n" + line
        if os.write(fd, line) != len(line):
            raise OSError("written short")
    finally:
        os.close(fd)


def _prune(target) -> None:
    """The lines older than `KEEP_DAYS` leave, at most once a day; what cannot be read leaves with them."""
    now = time.time()
    if now - _PRUNED.get(str(target), 0.0) < PRUNE_EVERY_S:
        return
    from glorfindel.response.state import _atomic_write_text
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
    kept = [one for one in lines if _age_s(one, now) <= KEEP_DAYS * 86400]
    if len(kept) != len(lines):
        _atomic_write_text(target, "".join(kept))
    _PRUNED[str(target)] = now


def _age_s(line: str, now: float) -> float:
    try:
        return now - instant(json.loads(line)["at"]).timestamp()
    except (ValueError, KeyError, TypeError, AttributeError):
        return math.inf


def entries() -> list[dict]:
    """The lines as they stand, the unreadable ones left out — the measure and the tests read them here."""
    try:
        with _locked():
            lines = path().read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return []
    out = []
    for one in lines:
        with contextlib.suppress(ValueError):
            if isinstance(read := json.loads(one), dict):
                out.append(read)
    return out
