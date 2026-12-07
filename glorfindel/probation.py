"""The probation (LEV3, LEV4, #690; docs/design/levee-probation.md §6, §7): written at a lift after the restore
of a real incident, with the ports rule placed BEFORE the quarantine goes (§7.5), a reisolation by the code
at the first signal in the guest (glorfindel/probation_decision.py), its end at ``ends_at``.

~/.glorfindel/probation/<vm>-<hash>.json, 0600, written whole: the resource, ``started_at``, ``ends_at``
(24 h by default, GLORFINDEL_PROBATION_HOURS, Q3), the incident (the isolation, the job, the point), the
verdict, the original disks, the reisolations, and ``ports_rule`` — its status and its placements (NSG, name,
priority, NIC, addresses, ports), written BEFORE the rule is (§7.3: AL1 reads them as Glorfindel's own). It
lives apart from the isolation and block states: neither ``_load_isolation_state`` nor ``_load_block_entries``
reads it, so nothing of it reaches the model's « État actuel de la VM » (§6.3). An unreadable state is never
« no probation » (SEC3): said as such, and read as a probation.

Statuses: ``pending`` (prepared, the lift not confirmed), ``active``, ``suspended`` (reisolated during it,
§6.5: the VM in quarantine again, the rule left), ``ending`` (its end begun: the rule being taken off),
``abandoned`` (a lift held whose rule was written then taken off again: no probation, its placements kept
under ``cancelled`` until AL1's window has passed, so its own writes are never a card).
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glorfindel.vm_command import group_and_name   # a command to copy names its VM so (MSK3b)

PROBATION_DIR = Path.home() / ".glorfindel" / "probation"
DEFAULT_HOURS = 24.0
MAX_HOURS = 24.0 * 30
UNREADABLE = "unreadable"
LIVE = ("pending", "active", "ending", UNREADABLE)     # a VM in probation: its signals decided by the code


def hours() -> float:
    """GLORFINDEL_PROBATION_HOURS (24, Q3)."""
    try:
        value = float(os.environ.get("GLORFINDEL_PROBATION_HOURS", "") or DEFAULT_HOURS)
    except ValueError:
        return DEFAULT_HOURS
    return value if 0 < value <= MAX_HOURS else DEFAULT_HOURS


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def _file(resource_id: str) -> Path:
    rid = str(resource_id or "").rstrip("/").lower()
    name = "".join(c if c.isalnum() or c in "-_." else "_" for c in rid.rsplit("/", 1)[-1])[:64]
    return PROBATION_DIR / f"{name}-{hashlib.sha256(rid.encode()).hexdigest()[:8]}.json"


def _write(resource_id: str, state: dict) -> None:
    """Written whole, 0600 — noted first for AL1 (OWN2: a write of the rule landed before a pass reads this
    file is still read as Glorfindel's)."""
    from glorfindel.response.state import _atomic_write_text, _note_written
    _note_written("probation", {"resource_id": resource_id, "placements": owned(state)})
    PROBATION_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    _atomic_write_text(_file(resource_id), json.dumps(state, indent=1, sort_keys=True))
    os.chmod(_file(resource_id), 0o600)


def _clear(resource_id: str) -> None:
    try:
        _file(resource_id).unlink()
    except FileNotFoundError:
        pass


def placements(state: dict | None) -> list[dict]:
    """The ports rule's placements a state names (none: [])."""
    rule = (state or {}).get("ports_rule")
    return [p for p in (rule.get("placements") or []) if isinstance(p, dict)] if isinstance(rule, dict) else []


def _keep_s() -> float:
    from glorfindel.response.state import WRITTEN_KEEP_S
    return WRITTEN_KEEP_S


def cancelled(state: dict | None, now: datetime | None = None) -> list[dict]:
    """The placements a rollback took off again less than AL1's window ago (WRITTEN_KEEP_S): their rows,
    landed minutes later under Glorfindel's identity, are still its own — another process (the CLI) wrote
    them, the watch's memory never saw them (LEV4 r1)."""
    rows = (state or {}).get("cancelled")
    rows = rows if isinstance(rows, list) else []
    now = _now(now)
    return [p for p in rows if isinstance(p, dict) and (at := _parse(p.get("cancelled_at"))) is not None
            and (now - at).total_seconds() < _keep_s()]


def owned(state: dict | None, now: datetime | None = None) -> list[dict]:
    """What AL1 reads as Glorfindel's in this state: its placements and those cancelled recently."""
    return placements(state) + cancelled(state, now)


def prepare(resource_id: str, *, verdict: dict, incident: dict, disks=(), by: str = "watch",
            now: datetime | None = None) -> dict:
    """The probation written BEFORE the lift's first network gesture (relecture 1, Codex 3): ``status``
    « pending », tied to the isolation it follows (``incident.isolated_at``) and to the verdict. Raises
    OSError: the caller then keeps the VM in quarantine — never a lift without its probation written. A
    lift cut midway leaves it pending: read as in probation (``load``), confirmed by the next lift. A
    probation already there (suspended, §6.5) keeps its rule's placements and its reisolations."""
    now = _now(now)
    before = load(resource_id) or {}
    if before.get("status") == UNREADABLE:
        before = {}
    state = {"resource_id": resource_id, "status": "pending", "prepared_at": now.isoformat(),
             "started_at": now.isoformat(), "ends_at": (now + timedelta(hours=hours())).isoformat(), "by": by,
             "verdict": verdict, "incident": before.get("incident") or _with_start(resource_id, incident),
             "original_disks": list(dict.fromkeys([*(before.get("original_disks") or []), *disks])),
             "reisolations": int(before.get("reisolations") or 0),
             "ports_rule": {"status": "not_placed", "placements": placements(before)},
             **({"cancelled": gone} if (gone := cancelled(before, now)) else {})}
    _write(resource_id, state)
    return state


def _with_start(resource_id: str, incident: dict) -> dict:
    """The incident with its start (``started``), as the VM's isolation state records it before the lift
    (ISO3) — kept for the next restore of a reinfection (§6.5). Unread: the incident as given."""
    if (incident or {}).get("started"):
        return dict(incident)
    try:
        from glorfindel.restore_plan import incident_record
        at, _ = incident_record(resource_id)
    except Exception:                                        # noqa: BLE001 — the isolation's moment stays
        at = None
    return {**(incident or {}), **({"started": datetime.fromtimestamp(at, tz=timezone.utc).isoformat()}
                                   if at is not None else {})}


def incident_origin(resource_id: str) -> tuple[float | None, str]:
    """The start of the ORIGINAL incident when the VM is in probation or was reisolated during one (§6.5):
    the restore after a reinfection goes back before it, never only before the reisolation. The earliest of
    its recorded start and its first isolation. (None, "") when no probation, or nothing dated."""
    try:
        state = load(resource_id)
    except Exception:                                        # noqa: BLE001 — no probation read, nothing added
        return None, ""
    if not state or state.get("status") == UNREADABLE:
        return None, ""
    inc = state.get("incident") or {}
    found = [(at.timestamp(), f"the original incident of the probation ({key} {inc.get(key)})")
             for key in ("started", "isolated_at") if (at := _parse(inc.get(key))) is not None]
    return min(found) if found else (None, "")


def note_placements(resource_id: str, where: list[dict], now: datetime | None = None) -> None:
    """The rule's placements written in the state BEFORE the rule is (§7.3, §7.5). Raises OSError (the
    rule then is not written)."""
    state = load(resource_id)
    if not state or state.get("status") == UNREADABLE:
        raise OSError("no probation state to note the ports rule in")
    known = {(p.get("nsg_rg", "").lower(), p.get("nsg_name", "").lower(), tuple(p.get("names") or ()))
             for p in where}
    kept = [p for p in placements(state) if (p.get("nsg_rg", "").lower(), p.get("nsg_name", "").lower(),
                                             tuple(p.get("names") or ())) not in known]
    state["ports_rule"] = {"status": "placing", "placements": kept + list(where), "at": _now(now).isoformat()}
    _write(resource_id, state)


def place_ports(connector, resource_id: str, *, accept_open: str = "", now: datetime | None = None) -> str:
    """The ports rule placed and read back (§7.5), before the quarantine is taken off: "" when it holds (or
    nothing is exposed, or a dry run); else why — the lift is held (case 7), the quarantine stays.
    ``accept_open``: who lifts ports open in knowing it (a human, §7.2) — then "" and the state says it."""
    prior = placements(load(resource_id))          # a suspended probation's rule, still on the cloud (§6.5)
    try:
        out = connector.place_probation_rule(resource_id,
                                             before_write=lambda where: note_placements(resource_id, where, now))
    except Exception as exc:                                 # noqa: BLE001 — the state or the cloud refused
        out = {"status": "held", "why": f"the ports rule cannot be placed ({str(exc)[:160]})"}
    if not isinstance(out, dict):
        out = {"status": "held", "why": "the ports rule's placement answered nothing readable"}
    status = out.get("status")
    if status == "dry_run":
        return ""
    state = load(resource_id)
    if not state or state.get("status") == UNREADABLE:
        return "the probation state cannot be read back after the ports rule"
    at = _now(now).isoformat()
    if status == "placed":
        state["ports_rule"] = {"status": "placed", "placements": placements(state) or list(out.get("placements") or []),
                               "ports": out.get("ports") or [], "verified_at": at}
    elif status == "not_needed":
        state["ports_rule"] = {"status": "not_needed", "placements": prior,
                               "why": "no administration port exposed from the Internet", "at": at}
    else:
        why = str(out.get("why") or "?")[:400]
        left = placements(state) if out.get("left") else prior     # a rule the rollback left stays named
        gone = [{**p, "cancelled_at": at} for p in placements(state) if p not in left]
        if gone:                                           # taken off again: still Glorfindel's for AL1's window
            state["cancelled"] = cancelled(state, now) + gone
        state["ports_rule"] = {"status": "open_accepted" if accept_open else "held", "placements": left,
                               "ports": out.get("ports") or [], "why": why, "at": at,
                               **({"accepted_by": accept_open} if accept_open else {})}
        _write(resource_id, state)
        return "" if accept_open else f"administration ports exposed, the probation's rule not placed: {why}"
    _write(resource_id, state)
    return ""


def abandon(resource_id: str, now: datetime | None = None) -> None:
    """A lift held after its probation was prepared — the VM stays in quarantine, so its state is never
    left pending (read as live, its signals the probation's): one that names a rule still on the cloud, or
    follows a reisolation, goes back to ``suspended`` (its rule recognised, kept for the next lift); one whose
    rule a rollback took off a moment ago is ``abandoned`` until AL1's window has passed (`forget`); else it
    goes. Never raises."""
    try:
        state = load(resource_id)
        if not state or state.get("status") != "pending":
            return
        if placements(state) or state.get("reisolations"):
            _write(resource_id, {**state, "status": "suspended", "suspended_at": _now(now).isoformat(),
                                 "suspended_why": "the lift was held: the VM stays in quarantine"})
        elif cancelled(state, now):
            _write(resource_id, {**state, "status": "abandoned", "abandoned_at": _now(now).isoformat()})
        else:
            _clear(resource_id)
    except Exception:                                        # noqa: BLE001 — a state left is read as a probation
        pass


def forget(resource_id: str, now: datetime | None = None) -> bool:
    """An ``abandoned`` state cleared once AL1's window has passed over what it cancelled (the reassertion's
    pass, under the VM's lock). True when cleared."""
    state = load(resource_id)
    if not state or state.get("status") != "abandoned" or cancelled(state, now):
        return False
    _clear(resource_id)
    return True


def confirm(resource_id: str, now: datetime | None = None) -> dict:
    """The lift done: the probation prepared becomes active, its 24 h counted from now. Raises OSError, or
    ValueError when none was prepared (the caller says it; the pending state stays, read as a probation)."""
    state = load(resource_id)
    if not state or state.get("status") == UNREADABLE:
        raise ValueError("no probation prepared for this VM")
    now = _now(now)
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


def in_probation(resource_id: str) -> dict | None:
    """The state when the VM's signals are the probation's (§6.3): pending, active, ending, or unreadable
    (SEC3) — never suspended (the VM is in quarantine: the ordinary decision of an isolated VM)."""
    try:
        state = load(resource_id)
    except Exception:                                        # noqa: BLE001 — unreadable is a probation
        return {"resource_id": resource_id, "status": UNREADABLE}
    if not state or state.get("status") not in LIVE:
        return None
    return None if reisolated(resource_id, state) else state


def reisolated(resource_id: str, state: dict) -> bool:
    """The VM isolated again after its probation began (an isolation by a path that did not suspend it, §6.5):
    read as suspended — its signals the ordinary decision of an isolated VM."""
    if state.get("status") not in ("active", "ending"):
        return False
    try:
        from glorfindel.response.state import _load_isolation_state
        iso = _load_isolation_state(resource_id) or {}
    except Exception:                                        # noqa: BLE001 — unread: the probation holds
        return False
    at, began = _parse(iso.get("isolated_at")), _parse(state.get("started_at"))
    return at is not None and began is not None and at > began


def recorded() -> tuple[list[dict], bool]:
    """Every probation state on disk, and whether one could not be read (then no rule of the probation is
    an orphan: its owner can't be told)."""
    states, unreadable = [], False
    try:
        files = sorted(PROBATION_DIR.glob("*.json"))
    except OSError:
        return [], True
    for f in files:
        try:
            data = json.loads(f.read_text())
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            unreadable = True
            continue
        if isinstance(data, dict) and data.get("resource_id"):
            states.append(data)
        else:
            unreadable = True
    return states, unreadable


def suspend(resource_id: str, why: str, now: datetime | None = None) -> dict | None:
    """A reisolation during the probation (§6.5): ``suspended``, one reisolation more; the rule stays (the
    quarantine covers it). Raises OSError. None: no probation to suspend."""
    state = load(resource_id)
    if not state or state.get("status") == UNREADABLE:
        return None
    state = {**state, "status": "suspended", "reisolations": int(state.get("reisolations") or 0) + 1,
             "suspended_at": _now(now).isoformat(), "suspended_why": str(why)[:400]}
    _write(resource_id, state)
    return state


def extend(resource_id: str, more_hours: float, now: datetime | None = None) -> dict:
    """``ends_at`` moved later by ``more_hours`` (from now when already past). Raises ValueError, OSError."""
    if not 0 < more_hours <= MAX_HOURS:
        raise ValueError(f"--hours must be between 0 and {MAX_HOURS:g}")
    state = load(resource_id)
    if not state or state.get("status") == UNREADABLE:
        raise ValueError("no readable probation for this VM")
    base = max(_now(now), _parse(state.get("ends_at")) or _now(now))
    state = {**state, "ends_at": (base + timedelta(hours=more_hours)).isoformat()}
    _write(resource_id, state)
    return state


def due(now: datetime | None = None) -> list[dict]:
    """The active probations whose ``ends_at`` is past, and those whose end was begun (``ending``). A VM
    isolated again since its probation began is suspended (§6.5): never ended by its clock."""
    now = _now(now)
    states, _ = recorded()
    return [s for s in states if s.get("status") == "ending"
            or (s.get("status") == "active" and (_parse(s.get("ends_at")) or now) <= now
                and not reisolated(str(s.get("resource_id") or ""), s))]


def end(connector, resource_id: str, *, by: str = "watch", now: datetime | None = None) -> dict:
    """The end (§6.4, §7.5): the intent noted first (``ending``), then the rule taken off each placement
    and read gone, then the state cleared. {"status": "ended" | "partial" | "none" | "unreadable",
    "removed", "failed"}. A removal failed keeps the state (``ending``): the next pass tries again."""
    state = load(resource_id)
    if not state:
        return {"status": "none", "removed": [], "failed": []}
    if state.get("status") == UNREADABLE:
        return {"status": UNREADABLE, "removed": [], "failed": ["the probation state cannot be read"]}
    where = placements(state)
    if getattr(connector, "dry_run", False) is True:         # a dry run writes nothing, its state neither
        out = connector.remove_probation_rule(resource_id, where) if where else {}
        return {"status": "dry_run", "removed": list((out or {}).get("removed") or []), "failed": []}
    state = {**state, "status": "ending", "ending_at": _now(now).isoformat(), "ending_by": by}
    _write(resource_id, state)
    out = connector.remove_probation_rule(resource_id, where) if where else {"removed": [], "failed": []}
    if not isinstance(out, dict):
        out = {"removed": [], "failed": ["the rule's removal answered nothing readable"]}
    if out.get("dry_run"):
        return {"status": "dry_run", "removed": list(out.get("removed") or []), "failed": []}
    failed = list(out.get("failed") or [])
    if failed:
        return {"status": "partial", "removed": list(out.get("removed") or []), "failed": failed}
    _clear(resource_id)
    return {"status": "ended", "removed": list(out.get("removed") or []), "failed": [],
            "original_disks": list(state.get("original_disks") or [])}


def _parse(text) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def left_said(resource_id: str) -> str:
    """After a reset: a suspended probation left behind never ends by its clock — said, with the gesture that
    ends it (LEV4 r1). "" when none."""
    try:
        state = load(resource_id)
    except Exception:                                        # noqa: BLE001 — nothing said
        return ""
    if not state or state.get("status") != "suspended":
        return ""
    vm = str(resource_id).rstrip("/").rsplit("/", 1)[-1]
    return (f"The probation of {vm} is suspended ({_suspended_why(state)}): it never ends by its clock, and its "
            f"ports rule stays on the NSG — `glorfindel probation end {group_and_name(resource_id)}` takes it off.")


def _suspended_why(state: dict) -> str:
    """Why a probation is suspended, as it happened (LEV4 r2): a reisolation during it, or a lift held whose
    rule stayed on the cloud — never « reisolated » for the second."""
    if int(state.get("reisolations") or 0) > 0:
        return "reisolated during it"
    return "its lift was held, the VM stays in quarantine"


def said(state: dict | None) -> str:
    """One line for a human: « PROBATION · until HH:MM UTC », its ports rule, or what can't be read."""
    if not state:
        return ""
    if state.get("status") == UNREADABLE:
        return "PROBATION · state unreadable (held as in probation)"
    if state.get("status") == "abandoned":                   # LEV4 r2: no clock, never « until »
        return ("PROBATION · abandoned (its lift was held, the VM stays in quarantine; the rule taken off, the "
                "state kept for AL1's window)")
    end_at = str(state.get("ends_at") or "")
    extra = {"pending": " (prepared, the lift not confirmed)", "suspended": f" (suspended: {_suspended_why(state)})",
             "ending": " (ending: its rule being taken off)"}.get(str(state.get("status")), "")
    head = f"PROBATION · until {end_at[11:16]} UTC ({end_at[:10]}){extra}" if len(end_at) >= 16 else "PROBATION" + extra
    return f"{head} · {ports_said(state)}"


def ports_said(state: dict | None) -> str:
    """The ports rule in a few words: placed, not needed, not placed and why. Said displaced by the
    reassertion: never « closed » — where it stayed instead (INV6b, glorfindel/probation_displaced.py)."""
    rule = (state or {}).get("ports_rule")
    if not isinstance(rule, dict):
        return "ports rule: not placed"
    status = rule.get("status")
    if status == "placed":
        where = ", ".join(f"{p.get('nsg_name')}@{p.get('priority')}" for p in placements(state))
        if rule.get("displaced_at"):
            from glorfindel.probation_displaced import ports_said as displaced_said
            return displaced_said(rule, where)
        return f"admin ports closed from the Internet ({where})"
    if status == "not_needed":
        return "no administration port exposed from the Internet"
    if status == "open_accepted":
        return f"admin ports left open, accepted by {rule.get('accepted_by')}: {str(rule.get('why') or '')[:160]}"
    return f"ports rule: {status or 'not placed'}" + (f" — {str(rule.get('why'))[:160]}" if rule.get("why") else "")
