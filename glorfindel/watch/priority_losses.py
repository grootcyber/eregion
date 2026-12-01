"""PRI2c (#1232): report an essential level lost between readings of the on-disk configuration."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from glorfindel import config_history, escalations, vm_notices
from glorfindel.config import ESSENTIAL, VALID_PRIORITIES, AutonomyConfig, AutonomyRule
from glorfindel.config_edit import digest
from glorfindel.response.state_files import _atomic_write_text

def state_path() -> Path:
    return escalations._STORE.with_name("asset_priorities.json")


def _timestamp(value: str) -> datetime:
    at = datetime.fromisoformat(value)
    if at.tzinfo is None:
        raise ValueError("timezone required")
    return at


def _valid_digest(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", value) is not None


def _read(path: Path, say) -> dict | None:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if type(state["v"]) is not int or state["v"] != 1 or not _valid_digest(state["digest"]):
            raise ValueError("invalid state header")
        _timestamp(state["at"])
        if any(not match or match != match.lower() or (level is not None and level not in VALID_PRIORITIES)
               for match, level in state["levels"].items()):
            raise ValueError("invalid levels")
        return state
    except FileNotFoundError:
        problem = "absent"
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        problem = "unreadable"
    say(f"Asset priority state is {problem} — taking a new baseline.")
    return None


def _levels(autonomy: AutonomyConfig) -> dict:
    # Resolve duplicate legacy exact entries by the same rule as the running watch.
    matches = {r.match.lower() for r in autonomy.assets}
    explicit = {r.match.lower() for r in autonomy.assets if r.priority is not None}
    return {match: autonomy.level_of(match) if match in explicit else None for match in matches}


def _queue_wrote(prior, file_digest, lines, queue_write) -> bool:
    # Match the entire transition. A queue write after an intervening outside edit cannot account for it.
    if queue_write == (prior["digest"], file_digest):
        return True
    entry = config_history.accounted(prior["digest"], file_digest, lines)
    if not entry or not entry.get("request"):
        return False
    author = entry.get("by")
    if not isinstance(author, dict) or author.get("via") != "console-token":
        return False
    try:
        return _timestamp(entry["at"]) >= _timestamp(prior["at"])
    except (KeyError, TypeError, ValueError):
        return False


def _report(prior: dict, autonomy: AutonomyConfig, levels: dict, file_digest: str, say) -> None:
    before = AutonomyConfig(assets=[AutonomyRule(match=k, priority=v) for k, v in prior["levels"].items()])
    for match in sorted(prior["levels"].keys() | levels.keys()):
        old, new = before.level_of(match), autonomy.level_of(match)
        if old != ESSENTIAL or new == ESSENTIAL:
            continue
        reason = (f"Essential priority lost outside the queue for {match!r}: {old} → {new}. "
                  "At the lower level, its grave detections lose the graves' reserve.")
        say(reason)
        event = digest(json.dumps([prior["at"], prior["digest"], file_digest, match]))
        with vm_notices.deferred():
            escalations.record(signal_id=f"essential-loss-{event}", resource_id="", action="",
                               escalation_type=escalations.ESSENTIAL_LOSS_TYPE, reason=reason,
                               suggested_steps=["Review the priority in glorfindel-config.yaml. "
                                                "Restore essential if the change was unintended."])


def observe(autonomy: AutonomyConfig, file_digest: str, lines: list[dict], now: datetime, say,
            queue_write: tuple[str, str] | None = None) -> None:
    """Compare successive valid reads. Called under the configuration pass's lock (CFG5): it only says, so
    nothing it meets ever stops that pass — a fault of its own is said, and the pass goes on."""
    try:
        _observe(autonomy, file_digest, lines, now, say, queue_write)
    except Exception as exc:  # noqa: BLE001 — a report never breaks the configuration pass
        say(f"Asset priority watch failed ({type(exc).__name__}); the configuration pass goes on.")


def _observe(autonomy: AutonomyConfig, file_digest: str, lines: list[dict], now: datetime, say,
             queue_write: tuple[str, str] | None) -> None:
    path = state_path()
    prior = _read(path, say)
    if prior is not None and prior["digest"] == file_digest:
        return
    levels = _levels(autonomy)
    try:
        if prior is not None and not _queue_wrote(prior, file_digest, lines, queue_write):
            _report(prior, autonomy, levels, file_digest, say)
        _atomic_write_text(path, json.dumps(
            {"v": 1, "at": now.isoformat(), "digest": file_digest, "levels": levels}, sort_keys=True))
    except OSError as exc:
        say(f"Asset priority watch could not save the report or baseline ({type(exc).__name__}).")
