"""ISO3 (#1532, R-E02): when the incident on a VM began, written once in its isolation state.

`isolated_at` is rewritten at each `isolate_vm`, whole or partial (a re-isolation, a card approved
later): read as the start of the incident, it moved that start forward to the last isolation, and a
recovery point taken after the detection passed the restore's guard. Now the state carries
`incident_started_at` (and `incident_started_from`, what dated it): the earliest of the VM's first
isolation and the first detection of its pending cards — the card being approved is still pending while
its action runs (the console, the queue, the bot), so it counts, approved or not. `_save_isolation_state`
merges it at every write (`merged`), whoever writes: a re-isolation, partial included, never moves it
forward; an older detection found later (a card still pending at a re-isolation) only moves it back; a
writer that forgets it (one that rebuilds the state) never drops it.

A start that can't be dated is written UNKNOWN (`incident_started_at: "unknown"`, its `_from` says why):
a pending card whose first detection can't be read at the isolation (absent, without its zone, malformed,
ahead of now), an unreadable state set aside before a write (its start lost), a recorded start present but
unreadable (empty, null, malformed, without its zone, ahead of now, a year the conversion to UTC
refuses). Kept so at every write until the state goes: it dates nothing — the restore asks for its
moment, the recovery's guard refuses (`restore_plan.incident_record`). Only the ABSENCE of the field is
a state written before ISO3.

It goes with the state: a release that lifts it all, a reset, the sweep of a released VM, the move into
probation clear the state, and a new incident on the VM starts from a new start. A state written before
ISO3 has none: kept so (a re-isolation adds none — the first isolation is lost, a start guessed would be
said recorded), the readers keep the rule of the isolation and say it (`restore_plan.incident_record`).
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

KEY = "incident_started_at"
FROM = "incident_started_from"
FROM_ISOLATION = "isolation"
UNKNOWN = "unknown"            # the start can't be dated: written so, its `_from` says why


def epoch(text) -> float | None:
    """An ISO 8601 moment WITH its time zone, as an epoch — None for anything else (RTZ1: a time
    without a zone is never read as UTC), a year the conversion to UTC refuses included."""
    try:
        dt = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).timestamp() if dt.tzinfo is not None else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def start_epoch(text, now: float | None = None) -> float | None:
    """A recorded start, as an epoch — None when it can't date the incident: `epoch`'s refusals, or a
    moment ahead of now beyond the restore's margin (no incident starts in the future)."""
    from glorfindel.restore_plan import FUTURE_MARGIN_S
    at = epoch(text)
    if at is None or at > (time.time() if now is None else now) + FUTURE_MARGIN_S:
        return None
    return at


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, tz=timezone.utc).isoformat()


def detections(resource_id: str) -> tuple[tuple[float, str] | None, str]:
    """((epoch, "card <id>") of the earliest first detection of the VM's pending cards — the card
    being approved among them —, ""), or (None, why) when one of them can't be dated (RTZ1, a time
    absent, malformed or ahead of now: the start is then UNKNOWN), or (None, "") with no card."""
    from glorfindel import restore_plan
    found = []
    for esc in restore_plan.pending_cards(resource_id):
        at, why = restore_plan.card_time(esc)
        if why or at is None:          # xr2, B: a card without a date is one whose time can't be read
            return None, why or f"card {str(esc.get('id') or '')[:8]} has no first detection"
        found.append((at, f"card {str(esc.get('id') or '')[:8]}".strip()))
    return (min(found, key=lambda f: f[0]) if found else None), ""


def _unreadable(text: str) -> str:
    """Why a recorded start can't be read."""
    from glorfindel.restore_plan import zone_missing
    if zone_missing(text):
        return "no time zone"
    return "ahead of now" if epoch(text) is not None else "not an ISO 8601 time in UTC"


def _unknown(state: dict, why: str) -> dict:
    return {**state, KEY: UNKNOWN, FROM: why[:300]}


def merged(resource_id: str, previous: dict | None, state: dict, isolating: bool, set_aside: str = "") -> dict:
    """`state` as it is written: its incident start kept from `previous` — the earliest of the two and of
    the previous state's own isolation —,
    and, for an isolation (`isolating`), of a fresh incident or one already dated, the earliest with
    this isolation and the first detection of the VM's pending cards. UNKNOWN when it can't be dated —
    a start present but unreadable, a pending card undatable at an isolation, an unreadable state set
    aside (`set_aside`, what was moved) — and kept UNKNOWN. A state before ISO3 stays without one.
    Never raises: the gesture on the network is made, the write must pass."""
    try:
        previous = previous or {}
        if set_aside:
            return _unknown(state, f"an unreadable isolation state was set aside ({set_aside}): its start is lost")
        for s in (previous, state):
            if KEY in s and start_epoch(s[KEY]) is None:      # present, unreadable: never a date again
                was = str(s.get(KEY))
                return _unknown(state, str(s.get(FROM) or "") if was == UNKNOWN else
                                f"the recorded start {was[:60]!r} can't be read (" + _unreadable(was) + ")")
        found = [(start_epoch(s[KEY]), str(s.get(FROM) or "")) for s in (previous, state) if KEY in s]
        # xr2: a start dated after its own isolation reads as that isolation (`incident_record`): the
        # previous state's isolation kept too, never lost to a re-isolation's later time.
        before = epoch(previous.get("isolated_at")) if KEY in previous else None
        found += [(before, FROM_ISOLATION)] if before is not None else []
        if isolating and (not previous or KEY in previous):
            at = epoch(state.get("isolated_at"))
            found += [(at, FROM_ISOLATION)] if at is not None else []
            card, undatable = detections(resource_id)
            if undatable:
                return _unknown(state, undatable)
            found += [card] if card else []
        if not found:
            return {k: v for k, v in state.items() if k not in (KEY, FROM)}
        at, why = min(found, key=lambda f: f[0])
        return {**state, KEY: _iso(at), FROM: why}
    except Exception as exc:                                  # noqa: BLE001 — the write must pass
        return _unknown(state, f"the start could not be computed ({type(exc).__name__})")
