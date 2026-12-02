"""The probation, a STATE only for now (LEV3, #690; docs/design/levee-probation.md §6.4): written at a lift
after the restore of a real incident, read, said — no ports rule, no reisolation yet (LEV4).

~/.glorfindel/probation/<vm>-<hash>.json, 0600, written whole: the resource, ``started_at``, ``ends_at``
(24 h by default, GLORFINDEL_PROBATION_HOURS, Q3), the incident (the isolation, the job, the point), the
verdict, the original disks. It lives apart from the isolation and block states: neither
``_load_isolation_state`` nor ``_load_block_entries`` reads it, so nothing of it reaches the model's
« État actuel de la VM » (§6.3). An unreadable state is never « no probation » (SEC3): said as such.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROBATION_DIR = Path.home() / ".glorfindel" / "probation"
DEFAULT_HOURS = 24.0
UNREADABLE = "unreadable"


def hours() -> float:
    """GLORFINDEL_PROBATION_HOURS (24, Q3)."""
    try:
        value = float(os.environ.get("GLORFINDEL_PROBATION_HOURS", "") or DEFAULT_HOURS)
    except ValueError:
        return DEFAULT_HOURS
    return value if value > 0 else DEFAULT_HOURS


def _file(resource_id: str) -> Path:
    rid = str(resource_id or "").rstrip("/").lower()
    name = "".join(c if c.isalnum() or c in "-_." else "_" for c in rid.rsplit("/", 1)[-1])[:64]
    return PROBATION_DIR / f"{name}-{hashlib.sha256(rid.encode()).hexdigest()[:8]}.json"


def start(resource_id: str, *, verdict: dict, incident: dict, disks=(), by: str = "watch",
          now: datetime | None = None) -> dict:
    """The probation written, whole (raises OSError: the caller says it — the lift stands)."""
    from glorfindel.response.state import _atomic_write_text
    now = now or datetime.now(timezone.utc)
    state = {"resource_id": resource_id, "started_at": now.isoformat(),
             "ends_at": (now + timedelta(hours=hours())).isoformat(), "by": by,
             "verdict": verdict, "incident": incident, "original_disks": list(disks), "reisolations": 0,
             "ports_rule": "not placed: LEV4 (the probation is a state only)"}
    PROBATION_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    _atomic_write_text(_file(resource_id), json.dumps(state, indent=1, sort_keys=True))
    os.chmod(_file(resource_id), 0o600)
    return state


def load(resource_id: str) -> dict | None:
    """This VM's probation, None when there is none; ``{"status": "unreadable"}`` when its file can't be
    read (never « none »)."""
    f = _file(resource_id)
    try:
        data = json.loads(f.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {"resource_id": resource_id, "status": UNREADABLE}
    if not isinstance(data, dict) or str(data.get("resource_id") or "").rstrip("/").lower() \
            != str(resource_id or "").rstrip("/").lower():
        return {"resource_id": resource_id, "status": UNREADABLE}
    return data


def said(state: dict | None) -> str:
    """One line for a human: « PROBATION · until HH:MM UTC », or what can't be read."""
    if not state:
        return ""
    if state.get("status") == UNREADABLE:
        return "PROBATION · state unreadable (held as in probation)"
    end = str(state.get("ends_at") or "")
    return f"PROBATION · until {end[11:16]} UTC ({end[:10]})" if len(end) >= 16 else "PROBATION"
