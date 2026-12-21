"""The release precondition (agent.py's ``decide``), and what follows a release on a recovery_complete —
out of glorfindel/agent.py (LEV3, #690), which may not grow (WCH1).

LEV3 (docs/design/levee-probation.md §3.3): a release the model proposes on a ``recovery_complete``
passes only when the watch NOTED a verdict beside that signal (glorfindel/recovery_watch.py,
``noted_verdict``) and that verdict lifts — ``exercise`` or ``probation``. Absent (a signal written by
`glorfindel restore --wait` before LEV3, by `glorfindel respond` from recovery_signals/, by anything
else), unreadable, or a hold: no release, a human decides. The verdict never travels in the signal: the
model's message is the same, byte for byte, with or without it.

ISO8 (#1681, R-E03): the verdict ties the signal to ONE isolation — its `isolated_at` the isolation in
place, its job started after it — and the signal lifts once: marked consumed under the VM's lock at its
lift (``recovery_watch.consume``), a replay of it (the queue, a file of recovery_signals/ carrying its id)
is held and said. A refusal lifts nothing, writes a card (the escalation), takes none away.

ISO8b (#1702): a read of the watch's record that fails (its lock busy, its `.lock` or its file unreadable) is
never « no verdict »: the card and the log say the record cannot be read, the lift held, and the watch judges
the job again at its next pass (Q17). A vouched recovery_complete held because its neutralization is not
proven carries the verdict's own reason. A lift done closes only the holds it answers (Q18, r1 3: ``close_held``,
``_answered``): of the same isolation, on another recovery_complete Glorfindel emitted, never folded, held for
a replay, a record that could not be read or the watch's case 1 — « Lifted by <signal> ». Any other card stays.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def _apply_release_precondition(d: dict, signal: dict) -> None:
    """An autonomous release_isolation only answers a completed restore.

    Releasing un-contains a VM. The signal guardrail can't cover it: a recovery_complete
    signal carries no threat indicator, so putting release under that guardrail would
    hold the legitimate post-restore release (and break the restore → release flow).
    The rule is structural instead: `recovery_complete` — emitted by Glorfindel itself
    after a completed restore — is the only event that justifies releasing without a
    human. On any other signal, a model choosing release is held, whatever its
    confidence.
    """
    if d["escalate"] or d["action"] != "release_isolation":
        return
    from glorfindel.signal_origin import vouched
    if signal.get("event") == "recovery_complete" and not vouched(signal):
        # Not built by `glorfindel restore` in this process, nor read from where only the
        # defender writes it (SEC3, #274): who wrote it is unknown — a human decides.
        d["escalate"] = True
        d["held_by"] = "release_precondition"
        d["escalation_reason"] = (
            "Levée d'isolation proposée sur un recovery_complete que Glorfindel n'a pas émis "
            "(ni `glorfindel restore` sur cet hôte, ni ~/.glorfindel/recovery_signals/) — "
            "retenue pour revue humaine : vérifier que la restauration a eu lieu avant de lever "
            "l'isolation."
        )
        return
    neutralized = (signal.get("raw_signal") or {}).get("run_command_neutralized")
    # `is True`, not `is not False`: an absent flag (a restore that didn't neutralize,
    # a recovery_complete written by anything else) is an unknown, not a success.
    if signal.get("event") == "recovery_complete" and neutralized is True:
        return _apply_noted_verdict(d, signal)        # LEV3: and only on the watch's own verdict
    if signal.get("event") == "recovery_complete":
        # The restored disk may have replayed the attacker's last Run Command at boot
        # (seen 2026-10-05: the ransomware ran again, then the VM was released).
        d["escalate"] = True
        d["held_by"] = "release_precondition"
        vectors = [str(v) for v in (signal.get("raw_signal") or {}).get("replay_vectors") or []]
        if vectors:
            # Run Command v1 neutralized; what holds is another script the disk can run
            # again at boot (A3): say which, not "the last command".
            d["escalation_reason"] = (
                "Restauration terminée, mais la VM porte ce qu'un disque restauré peut rejouer au "
                "démarrage et que Glorfindel ne peut pas garantir : " + ", ".join(vectors) + ". "
                "Vérifier ces extensions (ou les retirer) et l'intégrité de la VM avant de lever "
                "l'isolation.")
            return
        if neutralized is False and (signal.get("raw_signal") or {}).get("run_command_refused") is True:
            # SEC17: the VM is restored, outside the VMs the restore defends — say why.
            d["escalation_reason"] = (
                "Restauration terminée, mais la dernière commande Run Command n'a pas été "
                "neutralisée avant : Run Command refusé sur cette VM, le rôle « Eregion Glorfindel "
                "Restore Neutralize » n'y est pas (il se donne VM par VM, aux VM que le restore "
                "défend : restore_vms). Le disque restauré a pu la rejouer au démarrage. Vérifier "
                "l'intégrité de la VM avant de lever l'isolation ; l'ajouter à restore_vms si le "
                "restore la défend.")
            return
        noted, why = _noted_hold(signal)
        if why:          # ISO8c (P1, Q17): the record that can't be read — said, the job judged again; r1 (4):
            # beside it, what the neutralization was (failed, or not confirmed) — never said less than main
            return _record_unreadable(d, signal, why, also=(
                ("the last Run Command could not be neutralized before the restore" if neutralized is False else
                 "the neutralization of the last Run Command is not confirmed")
                + ": the restored disk may have replayed it at boot. Check the VM's integrity before lifting "
                "the isolation."))
        if noted:        # ISO8b (P2): the watch's own verdict says why (case 1: « neutralization not proven: … »)
            d["escalation_reason"] = noted
            return
        d["escalation_reason"] = (
            ("Restauration terminée, mais la dernière commande Run Command n'a pas pu être "
             "neutralisée avant : " if neutralized is False else
             "Restauration terminée, mais la neutralisation de la dernière commande Run "
             "Command n'est pas confirmée (restore lancé hors `glorfindel restore --wait`) : ")
            + "le disque restauré a pu la rejouer au démarrage. "
            "Vérifier l'intégrité de la VM avant de lever l'isolation."
        )
        return
    d["escalate"] = True
    d["held_by"] = "release_precondition"
    d["escalation_reason"] = (
        f"Levée d'isolation proposée sur un événement '{signal.get('event', '?')}' — "
        "retenue pour revue humaine (garde-fou déterministe : seule une restauration "
        "terminée justifie une levée autonome)."
    )


def _apply_noted_verdict(d: dict, signal: dict) -> None:
    """LEV3 (§3.3): the verdict the watch noted beside this recovery_complete, read back — the only way a
    release on it passes. None, unreadable, or not one that lifts: held, said."""
    try:
        from glorfindel.recovery_watch import noted_verdict
        verdict = noted_verdict(str(signal.get("signal_id") or ""))
    except Exception as exc:
        from glorfindel.recovery_watch import unreadable
        return _record_unreadable(d, signal, unreadable(exc))
    if isinstance(verdict, dict) and verdict.get("kind") in ("exercise", "probation"):
        stale = recheck(signal, verdict)
        if not stale:
            return
        # r1 (1): the mark « acted on » that can't be read — the same path; ISO8c r1 (2): by the head
        # ``unreadable`` writes, never a mark inside a field it interpolates (a rule's label)
        if stale.startswith(RECORD_UNREADABLE):
            return _record_unreadable(d, signal, stale)
        log.warning("lift of %s held at the decision: %s", signal.get("resource_id") or "?", stale)
        d["escalate"] = True
        d["held_by"] = "release_precondition"
        d["escalation_reason"] = f"Restore completed, lift held: {stale}"
        return
    d["escalate"] = True
    d["held_by"] = "release_precondition"
    if not isinstance(verdict, dict):
        d["escalation_reason"] = (
            "Restore completed, but no verdict of the lift's rule was noted for this signal (LEV3): only the "
            "watch that holds the isolation lifts after a restore, on its own verdict. Lift held for human "
            "review: `glorfindel release` reads the restore and the door, and lifts into probation.")
        return
    d["escalation_reason"] = _held_by_rule(verdict)


def _held_by_rule(verdict: dict) -> str:
    return (f"Restore completed, lift held by the rule (case {verdict.get('case')}): "
            f"{str(verdict.get('reason') or '?')[:400]}")


def _record_unreadable(d: dict, signal: dict, why: str, also: str = "") -> None:
    """ISO8b (P1, Q17): the watch's record that can't be read at the decision — its verdict, or its mark « acted
    on » (``recheck``, r1 1) — never « no verdict »: the lift held, said on the card and in the log, and the job
    judged again by the watch at its next pass (it lifts then if the proof is there; ``rejudge`` kept to try
    again when the record still can't be written). The decision knows no dry run: it rejudges in one too.
    ``also``: what else the card says, after the head ``ANSWERED`` reads (ISO8c r1 4: the neutralization)."""
    from glorfindel.recovery_watch import rejudge
    log.warning("lift of %s held at the decision: %s", signal.get("resource_id") or "?", why)
    rejudge(str(signal.get("signal_id") or ""))
    d["escalate"] = True
    d["held_by"] = "release_precondition"
    d["escalation_reason"] = f"Restore completed, {why}; {REJUDGED}" + (f" — {also}" if also else "")


def _noted_hold(signal: dict) -> tuple[str, str]:
    """ISO8b (P2): the hold the watch noted beside this vouched recovery_complete — its case and reason, as
    the card of a verdict that holds says them (case 1: « neutralization not proven: … ») —, "" when none is
    noted. (that hold, why the record can't be read): ISO8c (P1, Q17) — a record that can't be read is never
    « no hold noted »: its reason (``unreadable``) takes ``_record_unreadable``'s path, said and judged again;
    the texts without a verdict (SEC17's, the generic one) only for a record read with no hold noted."""
    from glorfindel.recovery_watch import noted_verdict, unreadable
    try:
        verdict = noted_verdict(str(signal.get("signal_id") or ""))
    except Exception as exc:
        return "", unreadable(exc)
    if not isinstance(verdict, dict) or verdict.get("kind") != "hold" or not verdict.get("reason"):
        return "", ""
    return _held_by_rule(verdict), ""


class LiftHeld(RuntimeError):
    """The lift no longer allowed at the moment of its gesture: why. ``door``: the door read again at the
    gesture is no longer closed (tour 4, Codex T3-6: its wait starts over)."""

    def __init__(self, why: str, door: bool = False):
        super().__init__(why)
        self.door = door


def recheck(signal: dict, verdict: dict | None = None) -> str:
    """Relecture 1 (Opus 2, Codex 1): what may have changed since the watch noted its verdict, read again —
    "" when the verdict still holds, else why not. The verdict is tied to the VM, to the isolation it judged
    (its `isolated_at`, a generation) and to the job — started after that isolation (ISO8, R-E03) —, and the
    signal never acted on before (a replay); then the local guards the watch read before it: a lift hold,
    the VM marked `lift_human` (or the config unreadable), a detection on the VM after the end of the job.
    Local reads only; anything unreadable holds."""
    from glorfindel import lift_facts, lift_holds, lift_signals
    from glorfindel.actions import _load_isolation_state
    from glorfindel.config_lift import lift_human
    from glorfindel.recovery_watch import consumed, noted_verdict, unreadable
    rid = str(signal.get("resource_id") or "")
    try:
        try:
            verdict = verdict if verdict is not None else noted_verdict(str(signal.get("signal_id") or ""))
        except (OSError, ValueError) as exc:          # ISO8b (P1): never « no verdict »
            return unreadable(exc)
        if not isinstance(verdict, dict) or verdict.get("kind") not in ("exercise", "probation"):
            return "no verdict of the lift's rule noted for this signal"
        if str(verdict.get("resource_id") or "").rstrip("/").lower() != rid.rstrip("/").lower():
            return "the verdict noted is not this VM's"
        incident = verdict.get("incident") or {}
        state = _load_isolation_state(rid)
        if not state or not incident.get("isolated_at") or state.get("isolated_at") != incident.get("isolated_at"):
            return "the VM's isolation changed since the verdict (released, or isolated again): the watch judges anew"
        # ISO8 (R-E03): the job of the isolation in place — one started before it restores another incident.
        started, isolated = lift_facts._epoch(incident.get("job_start")), lift_facts._epoch(incident.get("isolated_at"))
        if started is None or isolated is None:
            return "the verdict's job start or isolation cannot be read: the restore is tied to no isolation"
        if started <= isolated:
            return ("the verdict's restore job started before the isolation in place: it restores another "
                    "incident, never this one")
        try:
            acted = consumed(str(signal.get("signal_id") or ""))
        except (OSError, ValueError) as exc:          # ISO8b (P1): never « never acted on »
            return unreadable(exc)
        if acted:
            return f"this recovery_complete was already acted on ({acted[:40]}): a replay lifts nothing"
        hold = lift_holds.held(rid)
        if hold:
            return f"a lift hold was set since the verdict ({hold.get('by') or '?'}, {hold.get('at') or '?'})"
        _, patterns, cfg_why = lift_facts.config()
        if cfg_why or lift_human(patterns, rid.rsplit("/", 1)[-1]):
            return cfg_why or "the VM is marked 'human lift after restore' (lift_human)"
        end = lift_facts._epoch(incident.get("job_end"))
        if end is None:
            return "the job's end of the verdict cannot be read"
        after = lift_signals.after(rid, end)
        if after:
            return (f"a detection on the VM after the restore since the verdict ({after[0].get('rule') or '?'}, "
                    f"{after[0].get('at') or '?'}): only a human lifts it")
    except Exception as exc:                  # anything unreadable holds
        return f"the guards of the lift cannot be read again ({str(exc)[:160]})"
    return ""


def gesture(signal: dict, resource_id: str, connector, *, dry_run: bool = False) -> tuple[dict, dict | None]:
    """The release of execute_action (tour 3, Codex B2): on a recovery_complete, under the VM's lock — the
    lock every write of the VM takes, isolations included —, the verdict read ONCE, its guards and the door
    read again (``before_release``), then the release in the same hold of the lock: an isolation finished
    while this gesture waited for the lock is read, never lifted. (the outcome, the verdict acted on).
    Raises LiftHeld; the watch then judges the job anew at its next pass (``rejudge``)."""
    if signal.get("event") != "recovery_complete":
        return connector.release_isolation(resource_id), None
    import contextlib
    from glorfindel.recovery_watch import rejudge
    from glorfindel.response.locks import _vm_lock, writer_wait_s
    dry_run = dry_run or getattr(connector, "dry_run", False) is True    # a dry connector writes nothing
    sid = str(signal.get("signal_id") or "")
    if dry_run:
        verdict = before_release(signal, resource_id, dry_run=True)
        return connector.release_isolation(resource_id), verdict
    with contextlib.ExitStack() as stack:
        try:      # tour 4 (Opus): the timeout of the lock's acquisition alone — never one of the release
            stack.enter_context(_vm_lock(resource_id.rstrip("/").rsplit("/", 1)[-1], timeout=writer_wait_s()))
        except TimeoutError:
            rejudge(sid)
            raise LiftHeld("Lift held: another write holds the VM; the watch judges it again at its next "
                           "pass") from None
        try:
            verdict = before_release(signal, resource_id, connector=connector)
        except LiftHeld as held:
            rejudge(sid, door_reopened=held.door)
            raise
        return connector.release_isolation(resource_id), verdict


ACTED_ON = "was already acted on"
RECORD_UNREADABLE = "the recoveries' record cannot be read"          # recovery_watch.RECORD_UNREADABLE
REJUDGED = "the watch judges the restore job again at its next pass (a new recovery_complete, its own lift)"
_ACTED = "this recovery_complete " + ACTED_ON + " ("
# ISO8c r1 (2): the holds at the gesture the watch judges again, by the HEAD of the reason the code writes
# (``recheck``, ``consume``, ``unreadable``) — never a mark inside a field it interpolates (a rule's label).
AT_THE_GESTURE = (f"Lift held at the gesture: {_ACTED}", f"Lift held at the gesture: {RECORD_UNREADABLE} (")


def before_release(signal: dict, resource_id: str, *, connector=None, dry_run: bool = False) -> dict | None:
    """``_before_release``, its hold said in the log (ISO8): the card says it too (agent.execute_action). A
    replay held at the real gesture says what follows (r1, 5): ``gesture`` has the watch judge the job again."""
    try:
        return _before_release(signal, resource_id, connector=connector, dry_run=dry_run)
    except LiftHeld as held:
        if not dry_run and str(held).startswith(AT_THE_GESTURE):   # the gesture rejudges (ISO8c r1 2: the head)
            held = LiftHeld(f"{held}; {REJUDGED}", door=held.door)
        log.warning("lift of %s held at the gesture: %s", resource_id, held)
        raise held from None


def _before_release(signal: dict, resource_id: str, *, connector=None, dry_run: bool = False) -> dict | None:
    """At the gesture, on a recovery_complete: the verdict read ONCE and validated (tour 3, Codex B1), its
    guards read again (``recheck``), the door read again by the same rule (``door_again``, Codex B3), then
    the probation PREPARED from that same verdict before the first network gesture — any of them failing
    raises LiftHeld: the VM stays in quarantine, said. The verdict acted on is returned, for the confirmation."""
    if signal.get("event") != "recovery_complete":
        return None
    from glorfindel import probation
    from glorfindel.recovery_watch import noted_verdict, unreadable
    try:
        verdict = noted_verdict(str(signal.get("signal_id") or "")) or {}
    except Exception as exc:              # ISO8b (P1): never « no verdict »; ``gesture`` has the watch rejudge
        raise LiftHeld(f"Lift held at the gesture: {unreadable(exc)}") from None
    why = recheck(signal, verdict)
    if why:
        raise LiftHeld(f"Lift held at the gesture: {why}")
    if connector is not None and not dry_run:
        why = door_again(connector, resource_id, verdict)
        if why:
            raise LiftHeld(f"Lift held at the gesture: {why}", door=why.startswith("the door"))
        # Tour 4 (Codex T3-1, Opus): the local guards read once more AFTER the cloud's reads, right before the
        # probation and the network — a hold written while the door was read is seen (its writes take this
        # VM's lock too: lift_holds.set_hold), a detection dispatched meanwhile too.
        why = recheck(signal, verdict)
        if why:
            raise LiftHeld(f"Lift held at the gesture: {why}")
    if not dry_run:
        # ISO8 (R-E03): marked acted on before anything is written, under the VM's lock — a replay of this
        # signal is held (``recheck``); unmarked, nothing lifts.
        from glorfindel.recovery_watch import consume
        why = consume(str(signal.get("signal_id") or ""))
        if why:
            raise LiftHeld(f"Lift held at the gesture: {why}")
    if verdict.get("kind") != "probation" or dry_run:
        return verdict
    try:
        probation.prepare(resource_id, verdict={k: v for k, v in verdict.items() if k != "incident"},
                          incident=verdict.get("incident") or {}, disks=verdict.get("disks") or ())
    except Exception as exc:
        raise LiftHeld(f"Lift held: the probation cannot be written before the lift ({str(exc)[:160]})") \
            from None
    # LEV4 (§7.5): the ports rule placed and read back BEFORE the quarantine goes — or the lift held (case 7).
    why = probation.place_ports(connector, resource_id) if connector is not None else \
        "no connector to place the probation's ports rule"
    if why:
        probation.abandon(resource_id)
        raise LiftHeld(f"Lift held at the gesture: {why}")
    return verdict


def door_again(connector, resource_id: str, verdict: dict) -> str:
    """Tour 3 (Codex B3; Jonathan's decision of 10/11: the quarantine stays while the door is proven still
    open): the rule (``judge``) read again at the gesture — the rights, the activity since, the zone, the
    window. A verdict other than the one noted, or anything unreadable: why, the lift held. Its cost: one
    read of the door, about 10 to 40 GETs of ARM (an exact read per resource of the VM, one per group, the
    VM's and its NICs' and NSGs', the rights of each third party at each scope), once per lift."""
    import time
    from glorfindel import lift_facts
    from glorfindel.actions import _load_isolation_state
    why = restore_again(connector, resource_id, verdict)        # tour 4 (Codex T3-4): the job and REC1b first
    if why:
        return why
    try:
        iso = _load_isolation_state(resource_id) or {}
        incident = verdict.get("incident") or {}
        # never before the verdict was noted: the gesture follows it
        now = max(time.time(), lift_facts._epoch(verdict.get("noted_at")) or 0.0)
        again, _ = lift_facts.judge(connector, iso, now=now, job_start=lift_facts._epoch(incident.get("job_start")),
                                    job_end=lift_facts._epoch(incident.get("job_end")),
                                    point_time=str(incident.get("point") or ""), margin=0.0)
    except Exception as exc:
        return f"the door cannot be read again at the gesture ({str(exc)[:160]})"
    if again.kind != verdict.get("kind"):
        return (f"the door read again at the gesture gives '{again.kind}' (case {again.case}), not the "
                f"verdict's '{verdict.get('kind')}': {again.reason[:300]}")
    return ""


def restore_again(connector, resource_id: str, verdict: dict) -> str:
    """Tour 4 (Codex T3-4): the restore read again at the gesture — the latest job of the vault for this
    isolation is still the verdict's (another started, or one the vault can't date: held), still Completed,
    and the neutralization still proven by the control plane (REC1b: a Run Command of another since, the
    guest's word contrary, a script a disk may replay: held). "" when it all holds."""
    from glorfindel.actions import _load_isolation_state
    from glorfindel.config import resolve_backup_vault
    from glorfindel.recovery_watch import _epoch, neutralized_by_the_control_plane, restore_principals
    incident = verdict.get("incident") or {}
    try:
        iso = _load_isolation_state(resource_id) or {}
        vault, vault_rg, _ = resolve_backup_vault(None)
        obs = connector.observed_restore(resource_id, iso.get("isolated_at", ""), vault=vault, vault_rg=vault_rg)
    except Exception as exc:
        return f"the restore cannot be read again at the gesture ({str(exc)[:160]})"
    job = obs.get("job") if isinstance(obs, dict) else None
    if not isinstance(obs, dict) or obs.get("ambiguous") or not isinstance(job, dict):
        return "the restore read again at the gesture is ambiguous or absent"
    if job.get("name") != incident.get("job"):
        return f"another restore job of the VM since the verdict ({str(job.get('name') or '?')[:80]}): the watch judges it"
    if str(job.get("status") or "").lower() != "completed":
        return f"the verdict's restore job reads {job.get('status') or '?'} at the gesture"
    start = _epoch(job.get("start")) or _epoch(job.get("end"))
    cp, why = neutralized_by_the_control_plane(obs, start if start is not None else 0.0, restore_principals())
    if cp is not True or (obs.get("run_command") or {}).get("neutralized") is False or obs.get("replay_vectors"):
        return f"the neutralization is no longer proven at the gesture ({why or 'the guest, or a script to replay'})"
    return ""


def after_release(signal: dict, action: str, outcome: dict, resource_id: str, incidents, say,
                  verdict: dict | None = None) -> None:
    """After an executed release on a recovery_complete: SEC-E (#846) — what the VM's incidents confirmed
    for B3a is forgotten, as after a human's release (glorfindel/gestures.py); never a release the model
    chose on a detection: a compromise's facts stay. LEV3: the verdict noted « probation » writes the
    probation (glorfindel/probation.py; its ports rule placed before the gesture, LEV4). ISO8b (P3,
    Q18): the cards that held a lift of this isolation on another recovery_complete closed (``close_held``).
    Never raises: the release stands, said."""
    if action != "release_isolation" or outcome.get("status") != "released" \
            or signal.get("event") != "recovery_complete":
        return
    try:
        incidents.forget_facts(resource_id)
    except Exception as exc:          # said; the release stands
        say(f"B3a's facts not forgotten after the release — {exc}")
    try:
        from glorfindel.recovery_watch import noted_verdict
        # The verdict acted on (tour 3, Codex B1), never read again: a probation prepared is confirmed.
        verdict = verdict if isinstance(verdict, dict) else (noted_verdict(str(signal.get("signal_id") or "")) or {})
    except Exception as exc:
        verdict = {}
        say(f"the verdict acted on cannot be read after the release — {exc}")
    settle(resource_id, verdict, signal, "watch", say, outcome=outcome)


def settle(resource_id: str, verdict: dict, signal: dict, by: str, say, now=None, outcome: dict | None = None,
           why: str = "") -> dict | None:
    """What a lift done finishes, the watch's (``after_release``) or a resume's (``lift_resume.finish``): the cards
    that held it closed (``close_held``), and the probation prepared before it confirmed — on the verdict
    « probation », or found ``pending`` (REP1, #2136, Jonathan's decision of 21/12: a lift cut midway, then lifted
    again on a verdict that prepares none; said on ``outcome``, ``resumed``). Its 24 h counted from ``now``. The
    probation's state, None when none was confirmed. Never raises: the release stands, said."""
    try:
        close_held(signal, resource_id, verdict, why)
    except Exception as exc:          # said; the cards stay, the release stands
        say(f"the cards that held this lift not closed after it — {exc}")
    from glorfindel import lift_resume, probation
    resumed = verdict.get("kind") != "probation" and lift_resume.pending(resource_id) is not None
    if verdict.get("kind") != "probation" and not resumed:
        return None
    try:
        from glorfindel.probation_view import started
        # prepared before the gesture (before_release), confirmed; LEV5: its card probation_started
        state = probation.confirm(resource_id, now=now)
        started(resource_id, state, by)
    except Exception as exc:
        say(f"probation not confirmed after the release (it stays prepared, read as a probation) — {exc}")
        return None
    if resumed and isinstance(outcome, dict):
        outcome.update(resumed=lift_resume.RESUMED, probation=probation.said(state))
    return state


CASE_1 = "lift held by the rule (case 1)"                # _held_by_rule, the watch's case 1 noted
# r1 (3, Q18): the holds a lift on the watch's verdict answers — a replay, a record that could not be read, the
# watch's case 1 (an earlier job's neutralization not proven). Any other hold stays for a human. ISO8c (P10):
# each read by the HEAD of the reason the code writes itself, at the decision (``_apply_noted_verdict``,
# ``_record_unreadable``, ``_held_by_rule``) and at the gesture (``before_release``) — never a mark found inside
# a field it interpolates (a rule's label, an exception's text).
ANSWERED = (f"Restore completed, lift held: {_ACTED}", f"Restore completed, {RECORD_UNREADABLE} (",
            *AT_THE_GESTURE, f"Restore completed, {CASE_1}: ")


def _answered(e: dict) -> bool:
    """r1 (3): a card closed by the lift — of a recovery_complete vouched for (Glorfindel emitted it: a card of
    one it did not emit is a clue, never closed), never folded (what folded into it is not known: another
    signal's hold, perhaps one not vouched for), each of its reasons a hold the lift answers."""
    from glorfindel.signal_origin import vouched
    if not vouched({"signal_id": e.get("signal_id")}):
        return False
    if int(e.get("occurrences") or 1) != 1:
        return False
    reasons = [str(e.get(k)) for k in ("reason", "first_reason") if e.get(k)]
    return bool(reasons) and all(r.startswith(ANSWERED) for r in reasons)


def close_held(signal: dict, resource_id: str, verdict: dict, why: str = "") -> list[str]:
    """ISO8b (P3, Q18): the lift done on the watch's verdict, the cards that held a lift of THIS isolation on
    another recovery_complete close themselves, « Lifted by <signal> » — only the holds it answers (r1 3:
    ``_answered``): a replay held, a record that could not be read, an earlier job's neutralization not proven,
    on a signal vouched for. Their trace stays in the log and in the card's history (resolved, never removed).
    A card of an earlier isolation (seen before the verdict's `isolated_at`), of a detection, of the watch's
    own reading of the job, of a recovery_complete Glorfindel did not emit, of another hold: untouched. The ids
    closed. ``why``: the note's reason, a resume's (REP1); by default the watch's verdict."""
    from glorfindel import escalations
    from glorfindel.recovery_watch import _epoch
    sid = str(signal.get("signal_id") or "")
    since = _epoch(((verdict or {}).get("incident") or {}).get("isolated_at"))
    if not sid or since is None:
        return []
    rid = resource_id.rstrip("/").lower()
    closed = []
    for e in escalations.pending():
        other = str(e.get("signal_id") or "")
        seen = max((t for t in (_epoch(e.get("timestamp")), _epoch(e.get("last_seen"))) if t is not None),
                   default=None)
        if str(e.get("resource_id") or "").rstrip("/").lower() != rid or e.get("escalation_type") != "release_hold" \
                or e.get("action") not in ("release_isolation", "review_recovery") \
                or not other.endswith("_recovery_complete") or other == sid or seen is None or seen < since:
            continue
        if not _answered(e):
            continue
        escalations.resolve(e["id"], f"Lifted by {sid}: " + (why or "the watch's verdict on the restore of this "
                                                             "isolation lifted it; this card's hold no longer applies."))
        closed.append(e["id"])
    return closed
