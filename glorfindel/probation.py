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


def _write(resource_id: str, state: dict) -> None:
    from glorfindel.response.state import _atomic_write_text
    PROBATION_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    _atomic_write_text(_file(resource_id), json.dumps(state, indent=1, sort_keys=True))
    os.chmod(_file(resource_id), 0o600)


def prepare(resource_id: str, *, verdict: dict, incident: dict, disks=(), by: str = "watch",
            now: datetime | None = None) -> dict:
    """The probation written BEFORE the lift's first network gesture (relecture 1, Codex 3): ``status``
    « pending », tied to the isolation it follows (``incident.isolated_at``) and to the verdict. Raises
    OSError: the caller then keeps the VM in quarantine — never a lift without its probation written. A
    lift cut midway leaves it pending: read as in probation (``load``), confirmed by the next lift."""
    now = now or datetime.now(timezone.utc)
    state = {"resource_id": resource_id, "status": "pending", "prepared_at": now.isoformat(),
             "started_at": now.isoformat(), "ends_at": (now + timedelta(hours=hours())).isoformat(), "by": by,
             "verdict": verdict, "incident": incident, "original_disks": list(disks), "reisolations": 0,
             "ports_rule": "not placed: LEV4 (the probation is a state only)"}
    _write(resource_id, state)
    return state


def confirm(resource_id: str, now: datetime | None = None) -> dict:
    """The lift done: the probation prepared becomes active, its 24 h counted from now. Raises OSError, or
    ValueError when none was prepared (the caller says it; the pending state stays, read as a probation)."""
    state = load(resource_id)
    if not state or state.get("status") == UNREADABLE:
        raise ValueError("no probation prepared for this VM")
    now = now or datetime.now(timezone.utc)
    state = {**state, "status": "active", "started_at": now.isoformat(),
             "ends_at": (now + timedelta(hours=hours())).isoformat()}
    _write(resource_id, state)
    return state


def start(resource_id: str, *, verdict: dict, incident: dict, disks=(), by: str = "watch",
          now: datetime | None = None) -> dict:
    """Prepared and confirmed at once (raises OSError)."""
    prepare(resource_id, verdict=verdict, incident=incident, disks=disks, by=by, now=now)
    return confirm(resource_id, now=now)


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
    pending = " (prepared, the lift not confirmed)" if state.get("status") == "pending" else ""
    return (f"PROBATION · until {end[11:16]} UTC ({end[:10]}){pending}" if len(end) >= 16 else "PROBATION" + pending)
