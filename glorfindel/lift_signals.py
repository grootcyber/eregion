"""The detections the watch saw on each VM, by their moment (LEV3, #690; docs/design/levee-probation.md
§3.1, case 2): ~/.glorfindel/lift_signals.json.

A detection on the VM dated after the end of its restore holds the lift: the restored VM booted under
the quarantine, and what it did at boot counts — only a human lifts it then. The watch notes each
detection it dispatches (the RulePoller's, a search's), its rule and its moment, before its decision;
nothing here goes to the model. At most MAX_PER_VM per VM (the latest), and a VM no longer isolated is
forgotten at the next recovery pass. A file that can't be read is read as a detection (the hold of
case 2, said): a fact that can't be read makes a card, never a lift.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

SIGNALS_FILE = Path.home() / ".glorfindel" / "lift_signals.json"
_LOCK = threading.Lock()
MAX_PER_VM = 50
UNREADABLE = "lift_signals.json unreadable"
# What is no detection on the VM: the watch's own signals.
_NOT_DETECTIONS = frozenset({"recovery_complete", "attack_started", "detection_timeout"})


def _key(resource_id: str) -> str:
    return str(resource_id or "").rstrip("/").lower()


def _epoch(text) -> float | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()


def _load() -> dict:
    try:
        text = SIGNALS_FILE.read_text()
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    data = json.loads(text)
    if not isinstance(data, dict) or not all(isinstance(v, list) for v in data.values()):
        raise ValueError("not a table of detections")
    return data


def _write(data: dict) -> None:
    from glorfindel.response.state import _atomic_write_text
    SIGNALS_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _atomic_write_text(SIGNALS_FILE, json.dumps(data, sort_keys=True))


def note(signal: dict) -> None:
    """A detection the watch dispatches, noted with its rule and its moment (the signal's own time, never
    the moment it arrived). Never raises: a note lost is said in the log."""
    try:
        if not isinstance(signal, dict) or signal.get("event") in _NOT_DETECTIONS:
            return
        rid = str(signal.get("resource_id") or "")
        raw = signal.get("raw_signal") if isinstance(signal.get("raw_signal"), dict) else {}
        row = raw.get("first_result_row") if isinstance(raw.get("first_result_row"), dict) else {}
        # The event's own moment (its row's TimeGenerated), else the signal's: a late row of the
        # incident, dated before the restore, never reads as after it.
        at = str(row.get("TimeGenerated") or signal.get("timestamp") or "")
        if "/" not in rid or _epoch(at) is None:
            return
        ctx = signal.get("context") if isinstance(signal.get("context"), dict) else {}
        rule = str(ctx.get("rule_name") or signal.get("ttp") or signal.get("event") or "?")[:120]
        with _LOCK:
            try:
                data = _load()
            except ValueError:
                return                         # unreadable: never written over (read as a detection)
            rows = [r for r in data.get(_key(rid), []) if isinstance(r, dict)]
            rows.append({"rule": rule, "at": at, "signal_id": str(signal.get("signal_id") or "")[:120]})
            data[_key(rid)] = sorted(rows, key=lambda r: _epoch(r.get("at")) or 0)[-MAX_PER_VM:]
            _write(data)
    except Exception as exc:                   # never a detection lost for a note
        import logging
        logging.getLogger(__name__).warning("detection not noted for the lift: %s", exc)


def after(resource_id: str, moment: float) -> list[dict]:
    """The detections on this VM dated after ``moment`` (epoch). The file unreadable: one, that says it."""
    with _LOCK:
        try:
            rows = _load().get(_key(resource_id), [])
        except ValueError:
            return [{"rule": UNREADABLE, "at": ""}]
    return [r for r in rows if isinstance(r, dict) and (_epoch(r.get("at")) or 0) > moment]


def forget_others(isolated: set[str]) -> None:
    """The VMs no longer isolated forgotten (their detections were before a new isolation). Never raises."""
    try:
        with _LOCK:
            data = _load()
            kept = {k: v for k, v in data.items() if k in isolated}
            if kept != data:
                _write(kept)
    except (OSError, ValueError):
        pass
