"""ISO3 (#1532, R-E02): when the incident on a VM began, written once in its isolation state.

`isolated_at` is rewritten at each `isolate_vm`, whole or partial (a re-isolation, a card approved
later): read as the start of the incident, it moved that start forward to the last isolation, and a
recovery point taken after the detection passed the restore's guard. Now the state carries
`incident_started_at` (and `incident_started_from`, what dated it): the earliest of the VM's first
isolation and the first detection of its card — the card being approved is still pending while its
action runs (the console, the queue, the bot), so it counts, approved or not. `_save_isolation_state`
merges it at every write (`merged`), whoever writes: a re-isolation, partial included, never moves it
forward; an older detection found later (a card still pending at a re-isolation) only moves it back; a
writer that forgets it (one that rebuilds the state) never drops it.

It goes with the state: a release that lifts it all, a reset, the sweep of a released VM, the move into
probation clear the state, and a new incident on the VM starts from a new start. A state written before
ISO3 has none: kept so (a re-isolation adds none — the first isolation is lost, a start guessed would be
said recorded), the readers keep the rule of the isolation and say it (`restore_plan.incident_record`).
"""
from __future__ import annotations

from datetime import datetime, timezone

KEY = "incident_started_at"
FROM = "incident_started_from"
FROM_ISOLATION = "isolation"


def epoch(text) -> float | None:
    """An ISO 8601 moment WITH its time zone, as an epoch — None for anything else (RTZ1: a time
    without a zone is never read as UTC)."""
    try:
        dt = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
        return dt.timestamp() if dt.tzinfo is not None else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, tz=timezone.utc).isoformat()


def first_detection(resource_id: str) -> tuple[float, str] | None:
    """(epoch, "card <id>") of the first detection of the VM's first-detected pending card — the one
    `restore_plan.card_of` answers, the card being approved among them —, or None: no card, or one
    whose time carries no zone (RTZ1: never guessed; the readers ask for the moment while it waits)."""
    from glorfindel import restore_plan
    esc = restore_plan.card_of(resource_id)
    if not esc:
        return None
    at = restore_plan._first_seen(esc)
    if at in (float("inf"), float("-inf")):
        return None
    return at, f"card {str(esc.get('id') or '')[:8]}".strip()


def merged(resource_id: str, previous: dict | None, state: dict, isolating: bool) -> dict:
    """`state` as it is written: its incident start kept from `previous` — the earliest of the two —,
    and, for an isolation (`isolating`), of a fresh incident or one already dated, the earliest with
    this isolation and the first detection of the VM's pending card. A previous start that can't be
    read is kept as it is (the readers say it); a state before ISO3 stays without one."""
    previous = previous or {}
    for s in (previous, state):
        if s.get(KEY) and epoch(s[KEY]) is None:      # never replaced by a start that can be read
            return {**state, KEY: s[KEY], FROM: str(s.get(FROM) or "")}
    found = [(epoch(s[KEY]), str(s.get(FROM) or "")) for s in (previous, state) if s.get(KEY)]
    if isolating and (not previous or previous.get(KEY)):
        at = epoch(state.get("isolated_at"))
        found += [(at, FROM_ISOLATION)] if at is not None else []
        card = first_detection(resource_id)
        found += [card] if card else []
    if not found:
        return {k: v for k, v in state.items() if k not in (KEY, FROM)}
    at, why = min(found, key=lambda f: f[0])
    return {**state, KEY: _iso(at), FROM: why}
