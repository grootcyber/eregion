"""The release precondition (agent.py's ``decide``), and what follows a release on a recovery_complete —
out of glorfindel/agent.py (LEV3, #690), which may not grow (WCH1).

LEV3 (docs/design/levee-probation.md §3.3): a release the model proposes on a ``recovery_complete``
passes only when the watch NOTED a verdict beside that signal (glorfindel/recovery_watch.py,
``noted_verdict``) and that verdict lifts — ``exercise`` or ``probation``. Absent (a signal written by
`glorfindel restore --wait` before LEV3, by `glorfindel respond` from recovery_signals/, by anything
else), unreadable, or a hold: no release, a human decides. The verdict never travels in the signal: the
model's message is the same, byte for byte, with or without it.
"""
from __future__ import annotations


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
    except Exception:
        verdict = None
    if isinstance(verdict, dict) and verdict.get("kind") in ("exercise", "probation"):
        return
    d["escalate"] = True
    d["held_by"] = "release_precondition"
    if not isinstance(verdict, dict):
        d["escalation_reason"] = (
            "Restauration terminée, mais aucune règle de levée n'a été notée pour ce signal (LEV3) : seule la "
            "watch qui tient l'isolation lève après un restore, sur son propre verdict. Levée retenue pour "
            "revue humaine : `glorfindel release` lit le restore et la porte, et lève en probation.")
        return
    d["escalation_reason"] = (f"Restauration terminée, levée retenue par la règle (cas {verdict.get('case')}) : "
                              f"{str(verdict.get('reason') or '?')[:400]}")


def after_release(signal: dict, action: str, outcome: dict, resource_id: str, incidents, say) -> None:
    """After an executed release on a recovery_complete: SEC-E (#846) — what the VM's incidents confirmed
    for B3a is forgotten, as after a human's release (glorfindel/gestures.py); never a release the model
    chose on a detection: a compromise's facts stay. LEV3: the verdict noted « probation » writes the
    probation (glorfindel/probation.py, a state only). Never raises: the release stands, said."""
    if action != "release_isolation" or outcome.get("status") != "released" \
            or signal.get("event") != "recovery_complete":
        return
    try:
        incidents.forget_facts(resource_id)
    except Exception as exc:          # said; the release stands
        say(f"B3a's facts not forgotten after the release — {exc}")
    try:
        from glorfindel import probation
        from glorfindel.recovery_watch import noted_verdict
        verdict = noted_verdict(str(signal.get("signal_id") or "")) or {}
        if verdict.get("kind") == "probation":
            probation.start(resource_id, verdict={k: v for k, v in verdict.items() if k != "incident"},
                            incident=verdict.get("incident") or {}, disks=verdict.get("disks") or ())
    except Exception as exc:
        say(f"probation not written after the release — {exc}")
