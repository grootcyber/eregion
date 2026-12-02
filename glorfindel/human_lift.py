"""A human's lift of a quarantine, through the one rule (LEV3, #690; docs/design/levee-probation.md §3.4):
`glorfindel release`, the console (its synchronous route runs that command; its queued one, the watch's
``_do_release_isolation``), and so the bot's buttons, which call the console.

A human lift READS THE RESTORE ITSELF on the cloud (``observed_restore``, as the watch does): it never
waits for the watch's verdict. Then:

  - a restore of the VM finished since its isolation, read: the rule's verdict (glorfindel/lift_facts.py)
    — a proven exercise lifts without probation; anything else lifts INTO PROBATION, and a door not
    proven closed, or a detection after the restore, is said before the gesture (the human lifts in
    knowing it: a human's lift is never refused here);
  - a read that fails, or a job that did not end well: into probation — a read that fails proves
    nothing (§3.4), and the probation's bound is the isolation's moment, said;
  - the PROVEN absence of a restore (the vault read, no job since the isolation): no probation, as
    before — a false positive lifted by a human.

The probation is a state only (glorfindel/probation.py): no ports rule, no reisolation yet (LEV4).
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

RUNNING = frozenset({"inprogress", "cancelling", "notstarted"})


def _epoch(text) -> float | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()


def plan(connector, resource_id: str, now: float | None = None) -> dict:
    """What a human's lift of this VM will be, before the gesture: {"restore": "read" | "none" |
    "unreadable", "probation": bool, "verdict": dict | None, "said": [lines], "warn": bool, "incident"}.
    Never raises: what can't be read is said, and the lift goes into probation."""
    from glorfindel.actions import _load_isolation_state
    from glorfindel.config import resolve_backup_vault
    now = time.time() if now is None else now
    iso = _load_isolation_state(resource_id) or {}
    incident = {"isolated_at": iso.get("isolated_at", "")}
    since = iso.get("isolated_at")
    vault, vault_rg, _ = resolve_backup_vault(None)
    if not since:
        return {"restore": "unreadable", "probation": True, "verdict": None, "warn": True, "incident": incident,
                "said": ["the isolation's moment can't be read: no restore can be told absent — into probation"]}
    if not vault:
        return {"restore": "unreadable", "probation": True, "verdict": None, "warn": True, "incident": incident,
                "said": ["no backup vault configured: the restore can't be read — into probation, its bound "
                         "the isolation's moment"]}
    try:
        obs = connector.observed_restore(resource_id, since, vault=vault, vault_rg=vault_rg)
    except Exception as exc:
        return {"restore": "unreadable", "probation": True, "verdict": None, "warn": True, "incident": incident,
                "said": [f"the restore can't be read on the cloud ({str(exc)[:160]}): into probation, its bound "
                         "the isolation's moment"]}
    job = (obs or {}).get("job") if isinstance(obs, dict) else None
    if not job or not job.get("name"):
        return {"restore": "none", "probation": False, "verdict": None, "warn": False, "incident": incident,
                "said": ["no restore of this VM since its isolation (the vault read): lifted without probation"]}
    status = str(job.get("status") or "").lower()
    end = _epoch(job.get("end"))
    incident.update(job=job["name"], job_end=job.get("end", ""),
                    point=str((obs.get("point") or {}).get("time") or ""))
    if status != "completed" or end is None:
        return {"restore": "unreadable", "probation": True, "verdict": None, "warn": True, "incident": incident,
                "said": [f"a restore job {job['name']} since the isolation, {job.get('status') or '?'}: into probation"]}
    from glorfindel import lift_facts
    try:
        verdict, _ = lift_facts.judge(connector, iso, now=now, job_start=_epoch(job.get("start")), job_end=end,
                                      point_time=incident["point"])
    except Exception as exc:                    # the rule unreadable: the prudent way, said
        return {"restore": "read", "probation": True, "verdict": None, "warn": True, "incident": incident,
                "said": [f"the lift's rule could not be read ({str(exc)[:160]}): into probation"]}
    v = verdict.as_dict()
    if verdict.kind == "exercise":
        return {"restore": "read", "probation": False, "verdict": v, "warn": False, "incident": incident,
                "said": [f"proven exercise: lifted without probation — {verdict.reason}"]}
    said = [f"a restore of this VM read ({job['name']}): lifted into probation"]
    if verdict.kind == "wait":
        said.append("the activity log's margin is not past: the door and an exercise are not read yet")
    elif verdict.kind == "hold":
        said.append(f"the rule would hold this lift (case {verdict.case}): {verdict.reason}")
    return {"restore": "read", "probation": True, "verdict": v, "warn": verdict.kind == "hold",
            "incident": incident, "said": said}


def after(resource_id: str, lift: dict, result: dict, by: str) -> str:
    """After the release: the probation written when the plan says so (a state only, LEV4 places the ports
    rule). What it says, in a line ("" when nothing). Never raises: the release stands, said."""
    if not isinstance(result, dict) or result.get("status") != "released" or not lift.get("probation"):
        return ""
    from glorfindel import probation
    try:
        v = lift.get("verdict") or {"kind": "probation", "case": 0,
                                    "reason": "; ".join(lift.get("said") or [])[:400]}
        state = probation.start(resource_id, verdict={**v, "kind": "probation"}, incident=lift.get("incident") or {},
                                disks=v.get("disks") or (), by=by)
    except Exception as exc:
        return f"the probation could not be written ({str(exc)[:160]}): the VM is lifted, say it to the watch"
    return probation.said(state) + " — a state only: no ports rule, no reisolation yet (LEV4)"


def hold_note(resource_id: str) -> str:
    """A lift hold that stays on the VM after a human's lift: said (a human clears it, by its own gesture)."""
    from glorfindel import lift_holds
    h = lift_holds.held(resource_id)
    if not h:
        return ""
    return (f"a lift hold stays on this VM ({h.get('by') or '?'}, {h.get('at') or '?'}): clear it by "
            "`glorfindel lift-hold clear <vm> --yes` when it is no longer wanted")
