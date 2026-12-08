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
    isolation): no probation — a false positive lifted by a human;
  - the VM PROVEN deleted, read first (ISO23b, Q33 B of 07/12: its own read answers not found, ISO23's
    proof — never a NIC's 404, a 429, a read refused): no probation, « VM deleted: no probation ». A VM
    created again under the same id inherits none — unless the deleted VM's probation was suspended: that one
    stays, and applies to a VM created again under the id until `glorfindel probation end` (ISO23c).

The probation is PREPARED before the first network gesture (``prepare``: written « pending »; it can't be
written, the lift does not run), its ports rule placed and read back (LEV4, §7.5: the plan read it first —
where it can't go, the plan says so, and the human who confirms lifts with the ports open, in knowing it,
§7.2), and confirmed after it (``after``).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

VAULTS_FILE = Path.home() / ".glorfindel" / "restore_vaults.json"


# LEV5b: why the door reads unreadable when the configuration can't be read at the gesture (the rule then holds
# every lift, case 3, and never reaches the door) — its error never copied.
CONFIG_UNREAD = "the lift's configuration could not be read: the rule holds every lift, the door not read"
# LEV5b: the way out of a refusal whose door was read again at the gesture and differs from the one the console
# confirms (the watch's reading) — the confirmation reopened gives that reading again, and loops. The CLI first;
# then, the configuration unread, its repair (the watch, on the same configuration, holds before the door and never
# reads it again); else Verify only where it exists, a card lift_door_open pending (r1).
AGAIN = "confirm the door read now with glorfindel's CLI (--door {door})"
AGAIN_CONFIG = ", or repair the lift's configuration (glorfindel-config.yaml), for the rule to read the door"
AGAIN_VERIFY = ", or Verify on its card lift_door_open, if the watch's pass reaches the door to read it again"


# ISO23b: what the receipt, the card and the CLI say of a lift of a VM proven deleted.
GONE_SAID = "VM deleted: no probation"


class NotPrepared(RuntimeError):
    """The probation could not be written before the lift: the VM stays in quarantine."""


class PlanChanged(NotPrepared):
    """Tour 3 (Codex B2, B4): what the plan read changed before the gesture — nothing lifted, run it again."""


def engage(resource_id: str, lift: dict, by: str, act, check=None, again=None, connector=None):
    """A human's lift engaged under the VM's lock — the lock every write of the VM takes (tour 3, Codex B2):
    the isolation the plan read still the VM's (its generation, ``isolated_at``); tour 4 (Codex T3-3): no
    restore submitted from this host meanwhile, and ``again()`` — the plan read anew — still saying the same
    restore (none, or the same job) and the same verdict, its probation and its kind (Opus r4: a plan that
    now asks a probation never lifts without it), and the same door read (LEV5 r2); ``check()`` (raises PlanChanged) when given; the probation prepared,
    then ``act()`` — its result. A plan changed: PlanChanged, nothing lifted, a new confirmation."""
    import contextlib
    from glorfindel.actions import _load_isolation_state
    from glorfindel.response.locks import _vm_lock, writer_wait_s
    with contextlib.ExitStack() as stack:
        try:      # the timeout of the lock's acquisition alone
            stack.enter_context(_vm_lock(resource_id.rstrip("/").rsplit("/", 1)[-1], timeout=writer_wait_s()))
        except TimeoutError:
            raise PlanChanged("another write holds the VM: nothing lifted, run it again") from None
        try:
            now = str((_load_isolation_state(resource_id) or {}).get("isolated_at") or "")
        except Exception as exc:
            raise PlanChanged(f"the isolation's state unreadable at the gesture ({str(exc)[:120]})") from None
        if now != str((lift.get("incident") or {}).get("isolated_at") or ""):
            raise PlanChanged("the VM's isolation changed since the plan was read: nothing lifted, run it again")
        if again is not None:
            fresh = again()
            if bool(fresh.get("submitted")) and not lift.get("submitted"):
                raise PlanChanged("a restore of the VM was submitted since the plan: nothing lifted, run it again")
            if (fresh.get("restore"), (fresh.get("incident") or {}).get("job")) != \
                    (lift.get("restore"), (lift.get("incident") or {}).get("job")):
                raise PlanChanged("the VM's restore changed since the plan was read: nothing lifted, confirm "
                                  "the new plan")
            if (bool(fresh.get("probation")), (fresh.get("verdict") or {}).get("kind")) != \
                    (bool(lift.get("probation")), (lift.get("verdict") or {}).get("kind")):
                raise PlanChanged("the rule's verdict changed since the plan was read (its probation, or its "
                                  "kind): nothing lifted, confirm the new plan")
            if str(fresh.get("door") or "") != str(lift.get("door") or ""):      # LEV5 r2: the door confirmed
                raise PlanChanged("the door changed since the plan was read: nothing lifted, confirm the new plan")
        if check is not None:
            check()
        prepare(resource_id, lift, by, connector)
        return act()


def same_sweep(connector, resource_id: str, preview: dict, lift: dict) -> None:
    """`reset --from-azure`'s ``check`` (out of cli.py, its ceiling): run by ``engage`` under the VM's lock, after
    the plan read again — the sweep that runs is the one confirmed (LEV3 tour 3, Codex B4), PlanChanged otherwise.
    ISO23d (the cross-review of ISO23c, B1): a plan that reads the VM deleted never reaches the write. The sweep
    reads the VM — its preview did, before the confirmation, or the reset stopped there (a VM deleted: the read's
    error, nothing written) —, so such a plan is never this VM's: deleted at the plan's two reads, created again
    since, it was lifted on the plan of a deleted one, without probation. Refused, nothing lifted, before any read."""
    if lift.get("restore") == "gone":
        raise PlanChanged("the plan reads the VM deleted, the sweep reads it: nothing lifted, run it again")
    again = connector.sweep_vm_rules(resource_id, dry_run=True)
    if (sorted(again["deleted"]), sorted(again.get("lifts", again["deleted"]))) != \
            (sorted(preview["deleted"]), sorted(preview.get("lifts", preview["deleted"]))):
        raise PlanChanged("what the reset takes off changed since it was shown: nothing done, run it again")


def _epoch(text) -> float | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()


def _read_vaults() -> dict:
    """{vm key: [notes]} — raises ValueError when the file is there but of another shape (tour 3, Codex B5)."""
    try:
        data = json.loads(VAULTS_FILE.read_text())
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    if not isinstance(data, dict) or not all(isinstance(v, list) for v in data.values()):
        raise ValueError("not a table of the restores' vaults")
    return data


def note_vault(resource_id: str, vault: str, vault_rg: str) -> bool:
    """The vault a restore of this VM was sent to, from this host (`glorfindel restore`, `--vault` or the
    config): a human's lift reads it too, never concludes « no restore » on the config's vault alone
    (relecture 1, Codex 4). Tour 3 (Codex B5): written under a file lock (two restores never lose a note),
    the file's shape checked (unreadable: never written over), no note ever evicted. False: not noted —
    the caller refuses a restore sent outside the configured vault. Never raises."""
    import fcntl
    from glorfindel.response.state import _atomic_write_text
    try:
        VAULTS_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(VAULTS_FILE.with_name(VAULTS_FILE.name + ".lock"), "a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            data = _read_vaults()
            key = str(resource_id or "").rstrip("/").lower()
            rows = list(data.get(key) or [])
            rows.append({"vault": vault, "vault_rg": vault_rg, "at": datetime.now(timezone.utc).isoformat()})
            data[key] = rows
            _atomic_write_text(VAULTS_FILE, json.dumps(data, sort_keys=True))
        return True
    except (OSError, ValueError) as exc:
        import logging
        logging.getLogger(__name__).warning("the restore's vault not noted for the lift: %s", exc)
        return False


def _vaults(resource_id: str, since: float) -> tuple[list[tuple[str, str]], str]:
    """(every vault a restore of the VM may have gone to: the config's, and those noted — a note whose
    moment can't be read included —; why unreadable or "")."""
    from glorfindel.config import resolve_backup_vault
    vault, vault_rg, _ = resolve_backup_vault(None)
    out = [(vault, vault_rg)] if vault else []
    try:
        data = _read_vaults()
    except ValueError as exc:
        return out, f"the vaults of the VM's restores unreadable ({str(exc)[:120]})"
    for r in data.get(str(resource_id or "").rstrip("/").lower()) or []:
        if not isinstance(r, dict) or not r.get("vault"):
            return out, "a note of the VM's restores' vaults unreadable"
        at = _epoch(r.get("at"))
        if at is None or at >= since - 3600:
            pair = (str(r["vault"]), str(r.get("vault_rg") or ""))
            if pair not in out:
                out.append(pair)
    return out, ""


def _suspended(resource_id: str) -> str:
    """LEV4 (§6.5): a VM reisolated during its probation — a lift without restore (the signal judged wrong)
    resumes the probation, a whole duration, its ports rule read back. Unread: held as suspended. What
    happened, said as it happened (LEV4 r3: a lift only held is never « reisolated »); '' — not suspended."""
    from glorfindel import probation
    try:
        state = probation.load(resource_id)
    except Exception:                    # noqa: BLE001 — the prudent way: into probation
        return "the VM's probation state can't be read: held as suspended"
    if not state:
        return ""
    if state.get("status") == probation.UNREADABLE:
        return "the VM's probation state can't be read: held as suspended"
    if state.get("status") == "suspended":
        return ("the VM was reisolated during its probation" if int(state.get("reisolations") or 0) > 0
                else f"the VM's probation is suspended ({probation._suspended_why(state)})")
    return "the VM was reisolated during its probation" if probation.reisolated(resource_id, state) else ""


def _unread(why: str, incident: dict, disks: list) -> dict:
    said = [f"{why}: into probation, its bound the isolation's moment"]
    if disks:                            # Codex M1: the original disks, said in every fallback
        said.append(f"original disks, evidence — do not delete: {', '.join(disks)}")
    return {"restore": "unreadable", "probation": True, "verdict": None, "warn": True, "incident": incident,
            "disks": disks, "said": said}


def plan(connector, resource_id: str, now: float | None = None) -> dict:
    """``_plan``, and whether a restore of the VM is being submitted from this host as it is read
    (``submitted``: what ``engage`` compares, tour 4, Codex T3-3); a lift into probation reads where its
    ports rule goes (``ports``, LEV4): where it can't, said, and the lift leaves the ports open."""
    from glorfindel.jobs import restore_in_progress
    try:
        submitted = restore_in_progress(resource_id)
    except Exception as exc:
        submitted = f"unreadable: {str(exc)[:80]}"
    out = {**_plan(connector, resource_id, now), "submitted": submitted}
    if out.get("probation"):
        from glorfindel.lift_facts import ports_plan
        ports = ports_plan(connector, resource_id)
        out["ports"] = ports
        if ports["needed"] and not ports["placed"]:
            out["said"] = [*out["said"], "administration ports exposed from the Internet, the probation's rule "
                           f"can't be placed ({ports['why'][:240]}): lifting leaves them open"]
            out["warn"] = True
    return out


def recreated_said(resource_id: str, suspended: str | None = None) -> str:
    """ISO23c (review r1 of ISO23b, finding 3): what a VM created again under a deleted VM's id inherits —
    none, unless the deleted VM's probation was suspended (``_suspended``, read here when not given): that one
    stays on the id, and a VM created again under it takes it up at its next lift (§6.5), until it is ended."""
    from glorfindel.vm_command import group_and_name
    if not (_suspended(resource_id) if suspended is None else suspended):
        return "a VM created again under the same id starts without one"
    return ("the suspended probation applies to any VM created again under this id, until `glorfindel probation "
            f"end {group_and_name(resource_id)}`")


def _gone(resource_id: str) -> dict:
    """ISO23b (Q33, B, 07/12): the VM PROVEN deleted — its own read answers not found (ISO23's proof,
    ``reassert_gone._is_gone``): lifted without probation. Nothing is left to watch, and a VM created again
    under the same id inherits no probation (the price chosen) — unless the VM had one suspended: that one
    stays as it is, said with its way out, and applies to a VM created again under the id (ISO23c,
    ``recreated_said``). Its original disks, said as everywhere."""
    from glorfindel.actions import _load_isolation_state
    try:
        iso = _load_isolation_state(resource_id) or {}
    except Exception:                    # noqa: BLE001 — the release says the state it can't read
        iso = {}
    disks = list(((iso.get("disks_at_isolation") or {}).get("ids")) or [])
    why = _suspended(resource_id)
    said = [f"{GONE_SAID} (its own read answers not found): {recreated_said(resource_id, why)}"]
    if disks:
        said.append(f"original disks, evidence — do not delete: {', '.join(disks)}")
    if why:                              # ISO23c: its way out said once, in the line above
        said.append(f"{why}: that probation stays as it is — the gesture above takes it and its ports rule off")
    return {"restore": "gone", "probation": False, "verdict": None, "warn": False,
            "incident": {"isolated_at": iso.get("isolated_at", "")}, "disks": disks, "said": said}


def _plan(connector, resource_id: str, now: float | None = None) -> dict:
    """What a human's lift of this VM will be, before the gesture: {"restore": "read" | "none" |
    "unreadable" | "gone", "probation": bool, "verdict": dict | None, "said": [lines], "warn": bool,
    "incident", "disks"}. Never raises: what can't be read is said, and the lift goes into probation —
    the VM proven deleted only lifts without it (ISO23b, ``_gone``)."""
    from glorfindel.actions import _load_isolation_state
    from glorfindel.reassert_gone import _is_gone
    if _is_gone(connector, resource_id):
        return _gone(resource_id)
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
        if not isinstance(obs, dict) or "job" not in obs or obs.get("dry_run") or obs.get("ambiguous"):
            return _unread("the vault's answer is not one that says 'no restore'", incident, disks)
        job = obs.get("job")
        if job is not None and not (isinstance(job, dict) and job.get("name")):
            return _unread("a restore job without a name", incident, disks)
        if job and (found is None or (_epoch(job.get("start")) or 0) > (_epoch(found[0].get("start")) or 0)):
            found = (job, obs)
    if found is None and (why := _suspended(resource_id)):
        return {**_unread(f"{why} (§6.5)", incident, disks),
                "restore": "none", "warn": False}
    if found is None:
        return {"restore": "none", "probation": False, "verdict": None, "warn": False, "incident": incident,
                "disks": disks, "said": ["no restore of this VM since its isolation (every vault of its restores "
                                         "read): lifted without probation"]}
    job, obs = found
    end = _epoch(job.get("end"))
    incident.update(job=job["name"], job_end=job.get("end", ""),
                    point=str((obs.get("point") or {}).get("time") or ""),
                    os_disk_created=str(obs.get("os_disk_created") or ""))     # LEV4 (§6.3)
    if str(job.get("status") or "").lower() != "completed" or end is None:
        out = _unread(f"a restore job {job['name']} since the isolation, {job.get('status') or '?'}", incident, disks)
        return {**out, "restore": "read"}
    return _judged(connector, iso, job, end, incident, disks, now)


def _judged(connector, iso: dict, job: dict, end: float, incident: dict, disks: list, now: float) -> dict:
    """A restore read, ended well: the rule. Before the log's margin, the door is read for what it is worth
    (said), and never an exercise (relecture 1, Codex 8)."""
    from glorfindel import lift_facts
    cfg = lift_facts.config()                  # read once: the rule judges with this very read (LEV5b)
    early = now < end + lift_facts.log_settle_s(cfg[0])
    try:
        verdict, seen = lift_facts.judge(connector, iso, now=now, job_start=_epoch(job.get("start")), job_end=end,
                                         point_time=incident["point"], margin=0.0 if early else None, cfg=cfg)
    except Exception as exc:                    # the rule unreadable: the prudent way, said
        out = _unread(f"the lift's rule could not be read ({str(exc)[:160]})", incident, disks)
        # LEV5 r2: a rule that can't be read at the gesture is a door unreadable — never the server's older reading
        from glorfindel.lift_door import UNREADABLE
        return {**out, "restore": "read", "door": UNREADABLE,
                "door_why": [f"the lift's rule could not be read ({type(exc).__name__})"]}
    v = {**verdict.as_dict(), "disks": list(verdict.disks) or disks}
    door = seen.get("door") if isinstance(seen.get("door"), dict) else {}      # LEV5: the door read at the gesture
    read = {"door": str(door.get("verdict") or ""), "door_why": [str(w)[:200] for w in door.get("why") or []][:3]}
    if cfg[2]:          # LEV5b (Codex 9): a configuration unread at the gesture is a door unreadable, never the server's
        from glorfindel.lift_door import UNREADABLE
        read = {"door": UNREADABLE, "door_why": [CONFIG_UNREAD]}
    if verdict.kind == "exercise" and not early:
        return {"restore": "read", "probation": False, "verdict": v, "warn": False, "incident": incident,
                "disks": disks, "said": [f"proven exercise: lifted without probation — {verdict.reason}"], **read}
    said = [f"a restore of this VM read ({job['name']}): lifted into probation"]
    if early:
        said.append("the activity log's margin (lift.log_settle_s) is not past: a gesture of just before may "
                    "not be read yet, and an exercise is never proven now")
    if verdict.kind == "hold":
        said.append(f"the rule would hold this lift (case {verdict.case}): {verdict.reason}")
    if verdict.kind == "hold" and verdict.case <= 3 and read["door"] and not cfg[2]:
        # LEV5c (Q5 of 07/12): the hold says who lifts (a human), the door read past it whether in one click
        why = "; ".join(read["door_why"])[:300]
        said.append(f"the door, read past the hold, reads {read['door']}" + (f": {why}" if why else ""))
    return {"restore": "read", "probation": True, "verdict": v, "warn": verdict.kind == "hold" or early,
            "incident": incident, "disks": disks, "said": said, **read}


def door_of(lift: dict, resource_id: str) -> tuple[str, list, bool]:
    """LEV5 r1: the door that counts for a lift — the one its plan read at the gesture (anything but its three
    verdicts read unreadable; the rule or its configuration unread there: unreadable, LEV5 r2 and LEV5b; a hold
    of cases 1 to 3 read whole: the door read past it, LEV5c); none read there (no restore, one running or
    unread), the server's
    (``lift_door.state``: the watch's last reading, or a pending card ``lift_door_open``, else ``not_read``).
    (door, its reasons, read at the gesture)."""
    from glorfindel import lift_door
    door = str(lift.get("door") or "")
    if door:
        door = door if door in (lift_door.OPEN, lift_door.CLOSED, lift_door.UNREADABLE) else lift_door.UNREADABLE
        return door, [str(w)[:200] for w in lift.get("door_why") or []], True
    s = lift_door.state(resource_id)
    return str(s.get("door") or lift_door.UNREADABLE), [str(w)[:200] for w in s.get("why") or []], False


def door_refused(lift: dict, confirmed: str | None, resource_id: str, how: str = "") -> str:
    """LEV5 (Codex 9): a lift without a look (``--yes``, a request of the queue) whose door reads open or
    unreadable (``door_of``: at the gesture, else as the server reads it), the human not having said that very
    state (``--door``, the request's ``door``): refused, why said — nothing lifted. "" otherwise. ``how``: how
    the lift is confirmed, in the caller's words (the CLI's by default). LEV5b: a door read at the gesture that
    the confirmation did not name (the watch read ``closed``, the gesture reads ``unreadable``), or that differs from
    the server's when nothing is confirmed (the console sends no door on ``closed`` or ``not_read``, r1) —
    confirming the watch's reading again would loop: the way out said instead (``AGAIN``, and what else is true
    there)."""
    from glorfindel import lift_door
    from glorfindel.lift_door import unconfirmed
    door, why, now = door_of(lift, resource_id)
    if not unconfirmed(door, confirmed):
        return ""
    reasons = [str(w) for w in lift.get("door_why") or []] if now else []
    why = "; ".join(why)[:300] or ("read by the lift's rule" if now else "no reason noted")
    when = "now" if now else "as the watch last read it (not read by the lift's rule at this gesture)"
    server = lift_door.state(resource_id) if now else {}          # the door the console confirms (r1)
    watch = str(server.get("door") or lift_door.UNREADABLE)
    if now and (confirmed or watch != door):    # r1: the console sends no door on closed or not_read — said there too
        seen = f"the state confirmed ({confirmed})" if confirmed else f"the server's door ({watch})"
        out = AGAIN.format(door=door)
        if CONFIG_UNREAD in reasons:
            out += AGAIN_CONFIG
        elif server.get("card"):
            out += AGAIN_VERIFY
        how = f"{seen} is not the one read now: {out}"
    how = how or f"confirm it with --door {door}, or without --yes"
    return f"the door reads {door} {when} ({why}): a lift is never one click then — {how}. Nothing lifted."


def door_said(lift: dict, resource_id: str) -> str:
    """What the confirmation of a lift adds when its door reads open or unreadable (Codex 9, ``door_of``)."""
    from glorfindel.lift_door import NOT_ONE_CLICK
    door, _, now = door_of(lift, resource_id)
    said = "" if now else " as the watch last read it"
    return f" — the door reads {door}{said}, read above" if door in NOT_ONE_CLICK else ""


def prepare(resource_id: str, lift: dict, by: str, connector=None) -> None:
    """Before the first network gesture (relecture 1, Codex 3): the probation written « pending » when the
    lift goes into probation, then its ports rule placed and read back (LEV4, §7.5) — where the plan said it
    can't go, the human lifts the ports open, in knowing it (noted in the state). Raises NotPrepared: the
    caller does not lift."""
    if not lift.get("probation"):
        return
    if connector is None:
        raise NotPrepared("no connector to place the probation's ports rule: the VM stays in quarantine")
    from glorfindel import probation
    v = lift.get("verdict") or {"kind": "probation", "case": 0, "reason": "; ".join(lift.get("said") or [])[:400]}
    try:
        probation.prepare(resource_id, verdict={**{k: x for k, x in v.items() if k != "incident"},
                                                "kind": "probation"},
                          incident=lift.get("incident") or {}, disks=v.get("disks") or lift.get("disks") or (), by=by)
    except Exception as exc:
        raise NotPrepared(f"the probation can't be written before the lift ({str(exc)[:160]}): the VM stays in "
                          "quarantine") from None
    ports = lift.get("ports") or {}
    accepted = by if ports.get("needed") is True and ports.get("placed") is not True else ""
    why = probation.place_ports(connector, resource_id, accept_open=accepted)
    if why:
        probation.abandon(resource_id)
        raise NotPrepared(f"{why}: the VM stays in quarantine (the plan said the rule could be placed — run it "
                          "again to read it anew)")


def after(resource_id: str, lift: dict, result: dict, by: str) -> str:
    """After the release: the probation prepared becomes active (``prepare`` before it; none prepared, it is
    written now). What it says, in a line ("" when nothing). Never raises: the release stands, said."""
    if not isinstance(result, dict) or result.get("status") != "released" or not lift.get("probation"):
        return ""
    from glorfindel import probation
    try:
        state = probation.load(resource_id)
        late = not state or state.get("status") == probation.UNREADABLE
        if late:                         # none prepared: written now, its reisolation at least — no rule
            v = lift.get("verdict") or {"kind": "probation", "case": 0, "reason": "; ".join(lift.get("said") or [])[:400]}
            probation.prepare(resource_id, verdict={**{k: x for k, x in v.items() if k != "incident"},
                                                    "kind": "probation"},
                              incident=lift.get("incident") or {}, disks=v.get("disks") or lift.get("disks") or (),
                              by=by)
        state = probation.confirm(resource_id)
        from glorfindel.probation_view import started
        started(resource_id, state, by)          # LEV5: the card probation_started, information
        if late:
            return probation.said(state) + " — prepared after the lift: its ports rule NOT placed"
    except Exception as exc:
        return f"the probation could not be confirmed ({str(exc)[:160]}): it stays prepared, read as a probation"
    return probation.said(state)


def hold_note(resource_id: str) -> str:
    """A lift hold that stays on the VM after a human's lift: said (a human clears it, by its own gesture)."""
    from glorfindel import lift_holds
    h = lift_holds.held(resource_id)
    if not h:
        return ""
    return (f"a lift hold stays on this VM ({h.get('by') or '?'}, {h.get('at') or '?'}): clear it by "
            "`glorfindel lift-hold clear <vm> --yes` when it is no longer wanted")
