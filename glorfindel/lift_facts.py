"""The facts of the lift after a restore, gathered for the rule (LEV3, #690; docs/design/levee-probation.md
§3.3): the same gathering for every path — the watch (glorfindel/recovery_watch.py), and a human's lift
(`glorfindel release`, the console, a request of the queue: glorfindel/human_lift.py).

``judge`` reads in the rule's order: the margin, then the watch's own files (the detections after the
restore, the holds, ``lift_human``) — no call to the cloud —, then the door (who acted on the VM by the control
plane, and their rights, read through the adapter) and the proof of an exercise (its window, its zone). Every
read that fails is unreadable, never empty: the rule then holds (case 5), and an exercise is never proven.
LEV5c (#1826, Q5 of 07/12): a hold of cases 1 to 3 keeps its verdict (it says who lifts: a human), and the door
is read past it all the same (it says whether that human lifts in one click) — the configuration unreadable
alone reads no door (LEV5b: the gesture says it unreadable).
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from glorfindel.response.lift import (
    DEFAULT_LOG_SETTLE_S, DEFAULT_LOOKBACK_DAYS, DEFAULT_SETTLE_S, EXERCISE_ZONES, HOLD, WAIT, LiftFacts, Verdict,
    door_verdict, exercise_proof, injector_principals, lift_verdict, prudent_zone)

# Rights read for at most this many third parties in one judgment (the reads are shared; the rest unreadable).
MAX_ACTORS = 8


def _epoch(text) -> float | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def config():
    """(the lift's section, the lift_human patterns, why unreadable or ""). A config the watch can't read:
    every VM held as « human lift », said (the mode's own rule: an unreadable config is human_only)."""
    from glorfindel.config import load_glorfindel_config
    from glorfindel.config_lift import LiftConfig
    try:
        cfg = load_glorfindel_config()
    except Exception as exc:
        return LiftConfig(), ["*"], f"glorfindel-config.yaml unreadable ({str(exc)[:120]}): every lift is human"
    return (cfg.lift or LiftConfig()), list(cfg.autonomy.lift_human), ""


def _env_or(name: str, value: float) -> float:
    """The environment's number, else ``value`` — a value that is no finite number at least 0 (``nan``,
    ``inf``, a negative one) is never taken: ``value`` (relecture 1)."""
    import math
    try:
        raw = os.environ.get(name, "")
        got = float(raw) if raw else float(value)
    except (TypeError, ValueError):
        return value
    return got if math.isfinite(got) and got >= 0 else value


def log_settle_s(lift_cfg) -> float:
    """The margin before any verdict: GLORFINDEL_LIFT_LOG_SETTLE_S, else ``lift.log_settle_s`` (900 s);
    never shorter than REC1's own delay, which it takes inside (GLORFINDEL_RECOVERY_GRACE_S)."""
    from glorfindel.recovery_watch import grace_s
    return max(_env_or("GLORFINDEL_LIFT_LOG_SETTLE_S", getattr(lift_cfg, "log_settle_s", DEFAULT_LOG_SETTLE_S)),
               grace_s())


def settle_s(lift_cfg) -> float:
    """§4.6: the rights read absent, the wait before the lift (GLORFINDEL_LIFT_SETTLE_S, ``lift.settle_s``)."""
    return _env_or("GLORFINDEL_LIFT_SETTLE_S", getattr(lift_cfg, "settle_s", DEFAULT_SETTLE_S))


def _windows(resource_id: str) -> list[dict]:
    """The exercise windows that name this VM, from the WATCH's own directory — those pulled from Orodruin's
    channel (§5.1: a local window never proves an exercise on Imladris). GLORFINDEL_LIFT_LOCAL_WINDOWS=1
    admits the injectors' own directories too, for a workstation's development only."""
    from eregion_core import exercise
    try:
        if os.environ.get("GLORFINDEL_LIFT_LOCAL_WINDOWS") == "1":
            ws = exercise.load_windows(pull=False)
        else:
            ws = exercise.load_windows(exercise.exercises_dir(), pull=False)
    except Exception:
        return []
    rid = resource_id.rstrip("/").lower()
    return [w for w in ws if isinstance(w, dict) and rid in [str(t).lower() for t in w.get("targets") or []]
            and not exercise.window_refusal(w)]


def _spans(windows: list[dict]) -> list[tuple[float, float]]:
    from eregion_core import exercise
    out = []
    for w in windows:
        start, last = _epoch(w.get("start")), exercise.last_moment(w)
        if start is not None and last is not None:
            out.append((start, last.timestamp()))
    return out


def read_door(connector, iso: dict, *, since: float, now: float, job_start, job_end, windows, expected) -> dict:
    """The door's read (§4): the actors since ``since``, their gestures excused by the adapter (``windows``: the
    spans, epochs, where Orodruin's identity is excused — none outside a proven exercise's zone), the rights of
    each third party. Unreadable, never empty, when anything fails."""
    from glorfindel.response.lift import third_parties
    rid = str(iso.get("resource_id") or "")
    try:
        read = connector.observed_actors(
            rid, _iso(since), until=_iso(now), disks=((iso.get("disks_at_isolation") or {}).get("ids") or ()),
            rules_at_isolation=iso.get("nsg_rules_at_isolation") or None)
    except Exception as exc:
        return {"verdict": "unreadable", "actors": [], "unreadable": [f"actors unreadable: {str(exc)[:160]}"]}
    if not isinstance(read, dict):
        return {"verdict": "unreadable", "actors": [], "unreadable": ["actors unreadable: no answer"]}
    excuse = getattr(connector, "door_excused", None)
    if excuse is not None:
        try:
            read = excuse(read, iso=iso, job_start=job_start, job_end=job_end, windows=list(windows),
                          expected=expected)
        except Exception as exc:                # unexcused: every actor is a third party — the prudent way
            read.setdefault("notes", []).append(f"excuses not read: {str(exc)[:120]}")
    reading: dict = {}
    notes: list[str] = []
    for i, a in enumerate(third_parties(read.get("actors"))):
        if i >= MAX_ACTORS:
            a["rights"] = {"verdict": "unreadable", "unreadable": [f"more than {MAX_ACTORS} third parties"]}
            continue
        try:
            a["rights"] = connector.observed_rights(a.get("ids") or [], rid, scopes=read.get("scopes") or (),
                                                    reading=reading)
        except Exception as exc:
            a["rights"] = {"verdict": "unreadable", "unreadable": [f"rights unreadable: {str(exc)[:160]}"]}
        notes += list(a["rights"].get("notes") or [])
    read["rights_notes"] = list(dict.fromkeys(notes))
    return read


def judge(connector, iso: dict, *, now: float, job_start: float | None, job_end: float | None,
          point_time: str = "", recovery_why: str = "", margin: float | None = None,
          cfg: tuple | None = None) -> tuple[Verdict, dict]:
    """The verdict of the rule on this VM's lift, and what was read (for the card and the journal):
    {"door", "exercise", "settle_s"} — the door read past a hold of cases 1 to 3 too, the hold kept (LEV5c).
    `margin`: a human's lift reads the door before the log's margin is past (it says so, and never proves an
    exercise then: glorfindel/human_lift.py). `cfg`: ``config()`` as the caller read it (LEV5b: a human's lift
    reads the configuration once, and the rule judges with that read)."""
    from eregion_core.exercise import zone_of
    from glorfindel import lift_holds, lift_signals
    from glorfindel.config_lift import lift_human
    from glorfindel.response.lift import lookback_days
    rid = str(iso.get("resource_id") or "")
    lift_cfg, patterns, cfg_why = config() if cfg is None else cfg
    margin = log_settle_s(lift_cfg) if margin is None else margin
    disks = tuple(((iso.get("disks_at_isolation") or {}).get("ids")) or ())
    human = lift_human(patterns, rid.rsplit("/", 1)[-1])
    base = dict(now=now, job_end=job_end, settle_s=margin, recovery_why=recovery_why, disks=disks,
                signals_after=tuple(lift_signals.after(rid, job_end)) if job_end is not None else (),
                hold=lift_holds.held(rid) or ({"by": "config", "at": "", "why": cfg_why} if cfg_why else None))
    first = lift_verdict(LiftFacts(**base), lift_human=human)
    seen: dict = {"settle_s": margin}
    held = first.kind == HOLD and first.case <= 3
    if first.kind == WAIT or (held and cfg_why):
        return first, seen
    point = _epoch(point_time) or _epoch(iso.get("isolated_at")) or now
    days = _env_or("GLORFINDEL_LIFT_LOOKBACK_DAYS", getattr(lift_cfg, "lookback_days", DEFAULT_LOOKBACK_DAYS))
    since = point - min(days if days > 0 else lookback_days(), 90.0) * 86400
    window = _incident_window(_windows(rid), rid, iso)
    zone_now = zone_of(rid)
    # Relecture 1 (§4.2, §5.1): Orodruin's identity is excused only for its gestures inside THE window that
    # covers the incident, and only in zone bench or twin (the most prudent of the two reads) — anywhere
    # else it is a third party, its rights read like any other's.
    zone = prudent_zone(str(iso.get("zone_at_isolation") or ""), zone_now)
    span = _spans([window]) if window and zone in EXERCISE_ZONES and injector_principals() else []
    read = read_door(connector, iso, since=since, now=now, job_start=job_start, job_end=job_end,
                     windows=span, expected=getattr(lift_cfg, "expected_callers", {}) or {})
    ex = exercise_proof(window=window, read=read, injectors_known=bool(injector_principals()),
                        zone_at_isolation=str(iso.get("zone_at_isolation") or ""), zone_now=zone_now,
                        span=span[0] if span else None)
    door = door_verdict(read)
    seen.update(door=door, exercise=ex)
    if held:         # LEV5c: the hold stays — who lifts; the door read past it says whether in one click
        return first, seen
    closed = door.get("verdict") == "closed"
    ports = ports_plan(connector, rid) if closed else None       # LEV4, case 7: read live, read only
    seen.update(ports=ports)
    final = lift_verdict(LiftFacts(**base, exercise=ex, as_real=ex.get("as_real", False), door=door,
                                   reinfected=reinfected(rid), ports=ports), lift_human=human)
    return final, seen


def reinfected(resource_id: str) -> bool:
    """LEV4 (§6.5, case 6): the VM was reisolated during its probation — the next lift is a human's. Its
    probation state unreadable: True (SEC3, never « no reinfection »). Read on a VM in quarantine: a probation
    still active or ending there was reisolated by a path that did not say it — a reinfection too."""
    from glorfindel import probation
    try:
        state = probation.load(resource_id)
    except Exception:                         # noqa: BLE001
        return True
    if not state:
        return False
    return state.get("status") in (probation.UNREADABLE, "suspended", "active", "ending") \
        or int(state.get("reisolations") or 0) > 0


def ports_plan(connector, resource_id: str) -> dict:
    """LEV4 (§7, case 7): where the probation's ports rule would go, read now — {"needed", "placed" (it
    can be placed), "why"}. Anything unreadable, or an answer of another shape: needed and not placed."""
    try:
        plan = connector.plan_probation_rule(resource_id)
    except Exception as exc:                  # noqa: BLE001
        return {"needed": True, "placed": False, "why": f"the ports rule's plan cannot be read ({str(exc)[:160]})"}
    if not isinstance(plan, dict) or not isinstance(plan.get("needed"), bool):
        return {"needed": True, "placed": False, "why": "the ports rule's plan answered nothing readable"}
    return {"needed": plan["needed"], "placed": plan.get("placed") is True and not plan.get("why"),
            "why": str(plan.get("why") or ""), "ports": list(plan.get("ports") or [])}


def _incident_window(windows: list[dict], resource_id: str, iso: dict) -> dict | None:
    """The window that covers the first detection of the incident (§5.1) — the isolation's, or its card's
    first moment when earlier (restore_plan.incident_start). A start unknown or unreadable chooses no window
    (ISO3): falling back on `isolated_at` is kept for a state written before ISO3 (no start recorded).
    The right to that fallback is read from the VM's ACTIVE state, the one the start is read from — never
    from the lift's own copy, older (xr2, E); the copy only when no state is left, never when the state
    can't be read, nor when it's there and empty (xr3: `{}` is a state)."""
    from eregion_core import exercise
    from glorfindel import actions
    from glorfindel.response import incident
    from glorfindel.restore_plan import _isolation_state, incident_start
    first, _ = incident_start(resource_id)
    try:
        present = actions._state_file(actions._ISOLATION_STATE_DIR, resource_id) is not None
    except Exception:                         # noqa: BLE001 — xr4: a lookup refused is no confirmed absence
        present = True                        # read as a state there and unreadable: never the copy
    state = _isolation_state(resource_id) if present else iso
    if first is None and state and incident.KEY not in state:
        first = _epoch(state.get("isolated_at"))
    if first is None:
        return None
    at = datetime.fromtimestamp(first, tz=timezone.utc)
    return next((w for w in windows if exercise.live(w, at)), None)
