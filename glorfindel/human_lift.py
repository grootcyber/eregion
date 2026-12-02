"""A human's lift of a quarantine, through the one rule (LEV3, #690; docs/design/levee-probation.md §3.4):
`glorfindel release`, `glorfindel reset` (with or without the local state), the console (its synchronous
route runs those commands; its queued one, the watch's ``_do_release_isolation`` and ``_do_reset``), and so
the bot's buttons, which call the console.

A human lift READS THE RESTORE ITSELF on the cloud (``observed_restore``, as the watch does): it never
waits for the watch's verdict. Then:

  - a restore of the VM finished since its isolation, read: the rule's verdict (glorfindel/lift_facts.py)
    — a proven exercise lifts without probation; anything else lifts INTO PROBATION, and a door not
    proven closed, or a detection after the restore, is said before the gesture (the human lifts in
    knowing it: a human's lift is never refused here). Before the log's margin, the door is read for
    what it is worth, said, and an exercise is never proven: into probation;
  - anything that can't be read whole — the isolation's moment, the vault's answer, a job without a name,
    a job not ended well, a restore noted on another vault (``note_vault``) that can't be read: into
    probation, its bound the isolation's moment (relecture 1);
  - the PROVEN absence of a restore (every vault the VM's restores went to read, no job since the
    isolation): no probation — a false positive lifted by a human.

The probation is PREPARED before the first network gesture (``prepare``: written « pending »; it can't be
written, the lift does not run) and confirmed after it (``after``). A state only (glorfindel/probation.py):
no ports rule, no reisolation yet (LEV4).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

VAULTS_FILE = Path.home() / ".glorfindel" / "restore_vaults.json"


class NotPrepared(RuntimeError):
    """The probation could not be written before the lift: the VM stays in quarantine."""


def _epoch(text) -> float | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()


def note_vault(resource_id: str, vault: str, vault_rg: str) -> None:
    """The vault a restore of this VM was sent to, from this host (`glorfindel restore`, `--vault` or the
    config): a human's lift reads it too, never concludes « no restore » on the config's vault alone
    (relecture 1, Codex 4). Never raises: a note lost is said, and the lift then reads the config's."""
    from glorfindel.response.state import _atomic_write_text
    try:
        try:
            data = json.loads(VAULTS_FILE.read_text())
        except FileNotFoundError:
            data = {}
        data = data if isinstance(data, dict) else {}
        key = str(resource_id or "").rstrip("/").lower()
        rows = [r for r in data.get(key) or [] if isinstance(r, dict)]
        rows.append({"vault": vault, "vault_rg": vault_rg, "at": datetime.now(timezone.utc).isoformat()})
        data[key] = rows[-10:]
        VAULTS_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        _atomic_write_text(VAULTS_FILE, json.dumps(data, sort_keys=True))
    except (OSError, ValueError) as exc:
        import logging
        logging.getLogger(__name__).warning("the restore's vault not noted for the lift: %s", exc)


def _vaults(resource_id: str, since: float) -> tuple[list[tuple[str, str]], str]:
    """(every vault a restore of the VM may have gone to: the config's, and those noted since the isolation;
    why unreadable or "")."""
    from glorfindel.config import resolve_backup_vault
    vault, vault_rg, _ = resolve_backup_vault(None)
    out = [(vault, vault_rg)] if vault else []
    try:
        data = json.loads(VAULTS_FILE.read_text())
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as exc:
        return out, f"the vaults of the VM's restores unreadable ({str(exc)[:120]})"
    rows = (data if isinstance(data, dict) else {}).get(str(resource_id or "").rstrip("/").lower()) or []
    for r in rows:
        if isinstance(r, dict) and (_epoch(r.get("at")) or 0) >= since - 3600 and r.get("vault"):
            pair = (str(r["vault"]), str(r.get("vault_rg") or ""))
            if pair not in out:
                out.append(pair)
    return out, ""


def _unread(why: str, incident: dict, disks: list) -> dict:
    return {"restore": "unreadable", "probation": True, "verdict": None, "warn": True, "incident": incident,
            "disks": disks, "said": [f"{why}: into probation, its bound the isolation's moment"]}


def plan(connector, resource_id: str, now: float | None = None) -> dict:
    """What a human's lift of this VM will be, before the gesture: {"restore": "read" | "none" |
    "unreadable", "probation": bool, "verdict": dict | None, "said": [lines], "warn": bool, "incident",
    "disks"}. Never raises: what can't be read is said, and the lift goes into probation."""
    from glorfindel.actions import _load_isolation_state
    now = time.time() if now is None else now
    try:
        iso = _load_isolation_state(resource_id) or {}
    except Exception as exc:
        return _unread(f"the isolation's state unreadable ({str(exc)[:120]})", {}, [])
    disks = list(((iso.get("disks_at_isolation") or {}).get("ids")) or [])
    incident = {"isolated_at": iso.get("isolated_at", "")}
    since = _epoch(iso.get("isolated_at"))
    if since is None:
        return _unread("the isolation's moment can't be read: no restore can be told absent", incident, disks)
    vaults, why = _vaults(resource_id, since)
    if why or not vaults:
        return _unread(why or "no backup vault configured: the restore can't be read", incident, disks)
    found = None
    for vault, vault_rg in vaults:
        try:
            obs = connector.observed_restore(resource_id, iso["isolated_at"], vault=vault, vault_rg=vault_rg)
        except Exception as exc:
            return _unread(f"the restore can't be read on the cloud ({str(exc)[:160]})", incident, disks)
        if not isinstance(obs, dict) or "job" not in obs or obs.get("dry_run"):
            return _unread("the vault's answer is not one that says « no restore »", incident, disks)
        job = obs.get("job")
        if job is not None and not (isinstance(job, dict) and job.get("name")):
            return _unread("a restore job without a name", incident, disks)
        if job and (found is None or (_epoch(job.get("start")) or 0) > (_epoch(found[0].get("start")) or 0)):
            found = (job, obs)
    if found is None:
        return {"restore": "none", "probation": False, "verdict": None, "warn": False, "incident": incident,
                "disks": disks, "said": ["no restore of this VM since its isolation (every vault of its restores "
                                         "read): lifted without probation"]}
    job, obs = found
    end = _epoch(job.get("end"))
    incident.update(job=job["name"], job_end=job.get("end", ""),
                    point=str((obs.get("point") or {}).get("time") or ""))
    if str(job.get("status") or "").lower() != "completed" or end is None:
        out = _unread(f"a restore job {job['name']} since the isolation, {job.get('status') or '?'}", incident, disks)
        return {**out, "restore": "read"}
    return _judged(connector, iso, job, end, incident, disks, now)


def _judged(connector, iso: dict, job: dict, end: float, incident: dict, disks: list, now: float) -> dict:
    """A restore read, ended well: the rule. Before the log's margin, the door is read for what it is worth
    (said), and never an exercise (relecture 1, Codex 8)."""
    from glorfindel import lift_facts
    early = now < end + lift_facts.log_settle_s(lift_facts.config()[0])
    try:
        verdict, _ = lift_facts.judge(connector, iso, now=now, job_start=_epoch(job.get("start")), job_end=end,
                                      point_time=incident["point"], margin=0.0 if early else None)
    except Exception as exc:                    # the rule unreadable: the prudent way, said
        out = _unread(f"the lift's rule could not be read ({str(exc)[:160]})", incident, disks)
        return {**out, "restore": "read"}
    v = {**verdict.as_dict(), "disks": list(verdict.disks) or disks}
    if verdict.kind == "exercise" and not early:
        return {"restore": "read", "probation": False, "verdict": v, "warn": False, "incident": incident,
                "disks": disks, "said": [f"proven exercise: lifted without probation — {verdict.reason}"]}
    said = [f"a restore of this VM read ({job['name']}): lifted into probation"]
    if early:
        said.append("the activity log's margin (lift.log_settle_s) is not past: a gesture of just before may "
                    "not be read yet, and an exercise is never proven now")
    if verdict.kind == "hold":
        said.append(f"the rule would hold this lift (case {verdict.case}): {verdict.reason}")
    return {"restore": "read", "probation": True, "verdict": v, "warn": verdict.kind == "hold" or early,
            "incident": incident, "disks": disks, "said": said}


def prepare(resource_id: str, lift: dict, by: str) -> None:
    """Before the first network gesture (relecture 1, Codex 3): the probation written « pending » when the
    lift goes into probation. Raises NotPrepared: the caller does not lift."""
    if not lift.get("probation"):
        return
    from glorfindel import probation
    v = lift.get("verdict") or {"kind": "probation", "case": 0, "reason": "; ".join(lift.get("said") or [])[:400]}
    try:
        probation.prepare(resource_id, verdict={**{k: x for k, x in v.items() if k != "incident"},
                                                "kind": "probation"},
                          incident=lift.get("incident") or {}, disks=v.get("disks") or lift.get("disks") or (), by=by)
    except Exception as exc:
        raise NotPrepared(f"the probation can't be written before the lift ({str(exc)[:160]}): the VM stays in "
                          "quarantine") from None


def after(resource_id: str, lift: dict, result: dict, by: str) -> str:
    """After the release: the probation prepared becomes active (``prepare`` before it; none prepared, it is
    written now). What it says, in a line ("" when nothing). Never raises: the release stands, said."""
    if not isinstance(result, dict) or result.get("status") != "released" or not lift.get("probation"):
        return ""
    from glorfindel import probation
    try:
        state = probation.load(resource_id)
        if not state or state.get("status") == probation.UNREADABLE:
            prepare(resource_id, lift, by)
        state = probation.confirm(resource_id)
    except Exception as exc:
        return f"the probation could not be confirmed ({str(exc)[:160]}): it stays prepared, read as a probation"
    return probation.said(state) + " — a state only: no ports rule, no reisolation yet (LEV4)"


def hold_note(resource_id: str) -> str:
    """A lift hold that stays on the VM after a human's lift: said (a human clears it, by its own gesture)."""
    from glorfindel import lift_holds
    h = lift_holds.held(resource_id)
    if not h:
        return ""
    return (f"a lift hold stays on this VM ({h.get('by') or '?'}, {h.get('at') or '?'}): clear it by "
            "`glorfindel lift-hold clear <vm> --yes` when it is no longer wanted")
