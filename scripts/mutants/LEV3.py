"""LEV3 (#690): the one rule of the lift after a restore — its cases in order, no verdict before the end of
the job plus the log's margin, the door judged on who is excused for each gesture and on rights read
whole, the exercise proven by three facts and a zone bench or twin, the verdict noted beside the signal
and read back by the precondition, `restore --wait` that no longer lifts, the hold only a human clears,
the 400 of a tenant without PIM read as « none can exist » on that exact code (Jonathan, 02/12), the
refusal `Conflict` of a disk access counted (Jonathan, 02/12). M5946–M5960 and M9291–M9305, measured by
tests/unit/test_lift.py, tests/unit/test_invariants_lift.py (LV1, LV3), tests/unit/test_cli_masking.py. Review
round 1: M9316–M9335 — Orodruin excused only inside the window of the incident and in bench or twin, the
verdict read again at the gesture, the probation written before it, every way a reset lifts, what can't be
read whole held, the NSG the lift puts back and the public IPs in the door, the door's wait remembered."""
LIFT = "glorfindel/response/lift.py"
EXCUSE = "glorfindel/providers/azure/door_excuse.py"
FACTS = "glorfindel/lift_facts.py"
WATCH = "glorfindel/recovery_watch.py"
PRE = "glorfindel/release_precondition.py"
HUMAN = "glorfindel/human_lift.py"
RIGHTS = "glorfindel/providers/azure/door_rights.py"
RECOVERY = "glorfindel/providers/azure/recovery.py"
NOTED = "glorfindel/providers/azure/noted.py"
SIGNALS = "glorfindel/lift_signals.py"
QUEUE = "eregion_core/action_queue.py"
CLI = "glorfindel/cli.py"
AGENT = "glorfindel/agent.py"
HOLDS = "glorfindel/lift_holds.py"
DOOR = "glorfindel/providers/azure/door.py"
RULES = "glorfindel/providers/azure/door_rules.py"
SWEEP = "glorfindel/providers/azure/sweep.py"
_T = "tests/unit/test_lift.py"
_M = "tests/unit/test_invariants_lift.py"

MUTANTS = [
    ("M5946", "case 1 skipped: a neutralization not proven read as none, the lift judged on the rest (LEV3, §3.1)",
     LIFT, "    if facts.recovery_why:\n", "    if False:\n"),
    ("M5947", "case 2 skipped: a detection on the VM after the restore — a replay at boot — never holds the lift "
     "(LEV3, §3.1)", LIFT, "    if facts.signals_after:\n", "    if False:\n"),
    ("M5948", "case 3 skipped: a lift hold, a VM marked lift_human, lifted by the watch anyway (LEV3, §3.1)",
     LIFT, "    if lift_human or facts.hold:\n", "    if False:\n"),
    ("M5949", "case 4 before case 3: a proven exercise lifts a VM a human asked to keep in quarantine (LEV3, §3.1)",
     LIFT, "    if lift_human or facts.hold:\n",
     '    if (lift_human or facts.hold) and not (facts.exercise or {}).get("proven"):\n'),
    ("M5950", "case 4 without its zone: a proven exercise lifts without probation in production (LEV3, §5.1)",
     LIFT, '    if ex.get("proven") and not facts.as_real and ex.get("zone") in EXERCISE_ZONES:\n',
     '    if ex.get("proven") and not facts.as_real:\n'),
    ("M5951", "case 5 open only: a door that can't be read whole read as closed — the lift alone with a group's "
     "Owner (LEV3, Q2, Q11)", LIFT, '    if door.get("verdict") != "closed":\n', '    if door.get("verdict") == "open":\n'),
    ("M5952", "a verdict before the margin: a third party's gesture of just before the restore not yet in the "
     "log, the lift alone (LEV3, Q14)", LIFT,
     "    if facts.job_end is None or facts.now < facts.job_end + facts.settle_s:\n",
     "    if facts.job_end is None:\n"),
    ("M5953", "a read of the log that failed taken for « nobody acted »: the door closed on what was not read "
     "(LEV3, §4.3)", LIFT, '    if read.get("verdict") == "unreadable" or why:\n', "    if False:\n"),
    ("M5954", "a third party's rights that can't be read whole taken as absent (LEV3, Q2, Q11)", LIFT,
     '    unread = [t for t in out["third"] if t["rights"] not in ("held", "absent")]\n', "    unread = []\n"),
    ("M5955", "Glorfindel's identity excused for its operations on any target: a stolen credential writes a "
     "customer's rule, never a third party (LEV3, §4.2)", EXCUSE,
     '        if op in ops and owned_target({"_ResourceId": str(g.get("resource") or "")}, recorded):\n',
     "        if op in ops:\n"),
    ("M5956", "an expected caller excused for a Run Command: code in the guest as routine (LEV3, Q6)", EXCUSE,
     "    if ids & expected.get(op, set()) and not never_expected(g):\n",
     "    if ids & expected.get(op, set()):\n"),
    ("M5957", "Orodruin's identity excused outside its window: stolen, it acts as the injector (LEV3, §5.2)",
     EXCUSE, "    if ids & injector and at is not None and any(s <= at <= e for s, e in windows):\n",
     "    if ids & injector:\n"),
    ("M5958", "an exercise proven on the label alone: a window, no gesture of Orodruin's identity in the log "
     "(LEV3, §5.1, LV3)", LIFT, "    if not own:\n", "    if False:\n"),
    ("M5959", "an exercise proven in production: a window and Orodruin's gesture on a real load lift it without "
     "probation (LEV3, §5.1, LV3)", LIFT, "    if zone not in EXERCISE_ZONES:\n", "    if False:\n"),
    ("M5960", "`restore --wait` lifts again in the workstation's process (LEV3, Q5)", CLI,
     "    # LEV3 (Q5): this process no longer lifts.",
     "    from glorfindel.agent import GlorfindelAgent\n"
     "    GlorfindelAgent(dry_run=dry_run, model=model, memory_path=memory_path).respond(\n"
     "        _build_recovery_signal(resource_id, result, rto_s))\n"
     "    # LEV3 (Q5): this process no longer lifts."),
    ("M9291", "the watch clears a lift hold it reads: the human's guard gone at its next pass (LEV3, Q15)",
     FACTS, "                hold=lift_holds.held(rid) or (",
     "                hold=(lift_holds.clear_hold(rid) and None) or ("),
    ("M9292", "the bot may clear a lift hold (LEV3, Q15)", QUEUE,
     '    "bot": frozenset({"reset"}),\n', '    "bot": frozenset({"reset", "clear_lift_hold"}),\n'),
    ("M9293", "any refusal of the eligibilities read as « no PIM »: a 403, a 500, another 400 — the door read "
     "closed on what was not read (LEV3, Jonathan 02/12)", RIGHTS,
     "    return exc.status == 400 and exc.code == NO_PIM_LICENSE and exc.page == 1",
     "    return exc.status in (400, 403, 500)"),
    ("M9294", "the 400 of no PIM on a page after the first read as none (LEV3)", RIGHTS,
     "    return exc.status == 400 and exc.code == NO_PIM_LICENSE and exc.page == 1",
     "    return exc.status == 400 and exc.code == NO_PIM_LICENSE"),
    ("M9295", "the precondition releases without the watch's verdict: `restore --wait` of before LEV3, a "
     "`respond` of recovery_signals/, lift alone (LEV3, §3.3)", PRE,
     '    if isinstance(verdict, dict) and verdict.get("kind") in ("exercise", "probation"):\n'
     '        stale = recheck(signal, verdict)\n',
     "    if True:\n        return\n"),
    ("M9296", "the verdict travels in the signal: the model's message changes (LEV3, §3.3)", WATCH,
     "    signal = _signal(rid, _provider(connector), obs, neutralized, now)\n    incident =",
     "    signal = _signal(rid, _provider(connector), obs, neutralized, now)\n"
     '    signal["raw_signal"]["lift_verdict"] = verdict.kind\n    incident ='),
    ("M9297", "the zone of a second isolation written over the first: production turned bench by its tags "
     "(LEV3, §5.1)", NOTED, '        return prudent_zone(previous.get("zone_at_isolation"), zone)\n',
     "        return zone or str(previous.get(\"zone_at_isolation\") or \"\")\n"),
    ("M9298", "a detection dated by its arrival: a late row of the incident read as a replay after the restore, or "
     "the reverse (LEV3, §6.3)", SIGNALS,
     '        at = str(row.get("TimeGenerated") or signal.get("timestamp") or "")\n',
     '        at = str(signal.get("timestamp") or "")\n'),
    ("M9299", "the door read closed lifts at once: an assignment removed, not yet applied by ARM (LEV3, §4.6)",
     WATCH, "        if now - closed < lift_facts.settle_s(lift_facts.config()[0]):\n", "        if False:\n"),
    ("M9300", "a human's lift after a restore read without probation (LEV3, §3.4)", HUMAN,
     '    return {"restore": "read", "probation": True, "verdict": v, "warn": verdict.kind == "hold" or early,\n',
     '    return {"restore": "read", "probation": False, "verdict": v, "warn": verdict.kind == "hold" or early,\n'),
    ("M9301", "a restore that can't be read taken as none: a human's lift without probation (LEV3, §3.4)", HUMAN,
     '            return _unread(f"the restore can\'t be read on the cloud ({str(exc)[:160]})", incident, disks)\n',
     "            continue\n"),
    ("M9302", "a disk access refused under the code Conflict taken for a refusal of the platform (LEV3, Jonathan "
     "02/12)", RECOVERY,
     '    return _fold(status) == _REFUSED_STATUS and _error_code(props.get("statusMessage")) == _REFUSED_CODE\n',
     "    return _fold(status) == _REFUSED_STATUS\n"),
    ("M9303", "an expected caller excused for an extension of a type the event does not say (LEV3, Q6)", EXCUSE,
     "        return not kind or kind.startswith(NEVER_EXTENSIONS)\n",
     "        return bool(kind) and kind.startswith(NEVER_EXTENSIONS)\n"),
    ("M9304", "autonomy.lift_human never read: the VM a human keeps lifts alone (LEV3, §3.4)", FACTS,
     '    human = lift_human(patterns, rid.rsplit("/", 1)[-1])\n', "    human = False\n"),
    ("M9305", "a principal that restores excused for any Run Command, after the job too (LEV3, §4.2)", EXCUSE,
     '        if op == RUN_COMMAND and neutralization and str(g.get("operation_id") or "") == neutralization:\n',
     "        if op == RUN_COMMAND:\n"),
]
MUTANTS += [
    ("M9316", "Orodruin's identity excused in production: stolen, it writes its window, acts on a real load and "
     "keeps Owner — the door read closed (LEV3, review 1)", FACTS,
     "    span = _spans([window]) if window and zone in EXERCISE_ZONES and injector_principals() else []\n",
     "    span = _spans([window]) if window and injector_principals() else []\n"),
    ("M9317", "Orodruin's identity excused in any window that names the VM, another run's too (LEV3, review 1)",
     FACTS, "    span = _spans([window]) if window and zone in EXERCISE_ZONES and injector_principals() else []\n",
     "    span = _spans(_windows(rid)) if window and zone in EXERCISE_ZONES and injector_principals() else []\n"),
    ("M9318", "the proof of an exercise counts a gesture of Orodruin outside the window of the incident (LEV3, "
     "review 1)", LIFT, '           and _within(g.get("at"), span)]', "           ]"),
    ("M9319", "a hold set after the verdict, not read again: the VM a human keeps lifts at the gesture (LEV3, "
     "review 1)", PRE, "        hold = lift_holds.held(rid)\n", "        hold = None\n"),
    ("M9320", "the verdict not tied to its isolation: a verdict of before lifts the VM isolated again (LEV3, "
     "review 1)", PRE,
     '        if not state or not incident.get("isolated_at") or state.get("isolated_at") != incident.get("isolated_at"):\n',
     "        if False:\n"),
    ("M9321", "a detection after the restore, arrived after the verdict, not read again at the gesture (LEV3, "
     "review 1)", PRE, "        after = lift_signals.after(rid, end)\n", "        after = []\n"),
    ("M9322", "the gesture without its guards: execute_action lifts on a verdict gone stale, no probation "
     "prepared (LEV3, review 1)", AGENT,
     '                outcome, lift_verdict = gesture(state["signal"], resource_id, connector,\n',
     "                outcome, lift_verdict = (connector.release_isolation(resource_id), None) if True else "
     "gesture(state[\"signal\"], resource_id, connector,\n"),
    ("M9323", "`reset --from-azure` lifts a quarantine outside the rule, no probation (LEV3, review 1)", CLI,
     '    lifts = bool(preview.get("lifts", preview["deleted"]))', "    lifts = False"),
    ("M9324", "a human's lift goes on when its probation can't be written (LEV3, review 1)", HUMAN,
     "    except Exception as exc:\n        raise NotPrepared(",
     "    except Exception as exc:\n        return\n        raise NotPrepared("),
    ("M9325", "the watch's lift goes on when its probation can't be written (LEV3, review 1)", PRE,
     '    except Exception as exc:\n        raise LiftHeld(f"Levée retenue : la probation',
     '    except Exception as exc:\n        return\n        raise LiftHeld(f"Levée retenue : la probation'),
    ("M9326", "an isolation's moment that can't be read taken for the epoch: « no restore since », no "
     "probation (LEV3, review 1)", HUMAN, '    since = _epoch(iso.get("isolated_at"))\n',
     '    since = _epoch(iso.get("isolated_at")) or 0.0\n'),
    ("M9327", "an answer of the vault without its job, or a dry run's, read « no restore » (LEV3, review 1)", HUMAN,
     '        if not isinstance(obs, dict) or "job" not in obs or obs.get("dry_run") or obs.get("ambiguous"):\n',
     "        if not isinstance(obs, dict):\n"),
    ("M9328", "the vault of a restore sent elsewhere never read: « no restore » on the config's alone (LEV3, "
     "review 1)", HUMAN, "    vaults, why = _vaults(resource_id, since)\n",
     '    vaults, why = _vaults(resource_id, since)[0][:1], ""\n'),
    ("M9329", "the NSG the lift puts back out of the door: a third party's rule there, its role on it, never "
     "read (LEV3, review 1)", RULES, '        if original:\n            out["nsgs"].setdefault(str(original), None)\n',
     "        if False:\n            out[\"nsgs\"].setdefault(str(original), None)\n"),     # tour 3: the release's plan
    ("M9330", "a public IP of the VM out of the scopes of the rights (LEV3, review 1)", DOOR,
     '                         *t["public_ips"]]', "                         ]"),
    ("M9331", "a detection whose moment can't be read taken for none (LEV3, review 1)", SIGNALS,
     '            if not isinstance(r, dict) or _epoch(r.get("at")) is None or _epoch(r.get("at")) > moment]\n',
     '            if isinstance(r, dict) and (_epoch(r.get("at")) or 0) > moment]\n'),
    ("M9332", "a margin `nan` taken: the verdict before the log is read (LEV3, review 1)", FACTS,
     "    return got if math.isfinite(got) and got >= 0 else value\n", "    return got\n"),
    ("M9333", "a hold of another shape read « no hold » (LEV3, review 1)", HOLDS,
     '    if not isinstance(data, dict) or not all(isinstance(v, dict) and isinstance(v.get("resource_id"), str)\n'
     '                                             and v.get("resource_id") for v in data.values()):\n',
     "    if not isinstance(data, dict) or not all(isinstance(v, dict) for v in data.values()):\n"),
    ("M9334", "the door's wait forgotten behind another card: rights removed a moment ago, lifted at once (LEV3, "
     "review 1)", WATCH, '    if done.get("door_open"):\n', '    if str(done.get("said") or "").startswith("lift_5"):\n'),
    ("M9335", "the door's card never written again: a new third party not said (LEV3, review 1)", WATCH,
     '            kind += "-" + hashlib.sha256(verdict.reason.encode()).hexdigest()[:8]\n', '            kind += ""\n'),
]
# Tour 3 (Opus r2, Codex XR-2): M9344–M9359.
MUTANTS += [
    ("M9344", "a lift held at its gesture routed to the verification: a card « executed but verification failed » "
     "(LEV3, tour 3)", AGENT,
     '    if (state.get("outcome") or {}).get("status") in ("write_blocked", "action_failed", "release_held"):\n',
     '    if (state.get("outcome") or {}).get("status") in ("write_blocked", "action_failed"):\n'),
    ("M9345", "a lift held at its gesture on a card whose action is the release: approvable in one click (LEV3, "
     "tour 3)", AGENT, '        escalation_type, action = "release_hold", "review_recovery"\n',
     '        escalation_type = "release_hold"\n'),
    ("M9346", "a lift held at its gesture never judged again: the VM stays isolated past the hold's clearing "
     "(LEV3, tour 3)", PRE, '        except LiftHeld as held:\n            rejudge(sid, door_reopened=held.door)\n            raise\n',
     "        except LiftHeld as held:\n            raise\n"),
    ("M9347", "the verdict read again after the gesture: the registry gone, the probation never confirmed "
     "(LEV3, tour 3, Codex B1)", PRE,
     '        verdict = verdict if isinstance(verdict, dict) else (noted_verdict(str(signal.get("signal_id") or "")) or {})\n',
     '        verdict = noted_verdict(str(signal.get("signal_id") or "")) or {}\n'),
    ("M9348", "the guards read outside the VM's lock: an isolation finished while the gesture waited is lifted "
     "(LEV3, tour 3, Codex B2)", PRE,
     '            stack.enter_context(_vm_lock(resource_id.rstrip("/").rsplit("/", 1)[-1], timeout=writer_wait_s()))\n',
     "            pass\n"),
    ("M9349", "the door never read again at the gesture: a right given back after the verdict, the VM lifted "
     "(LEV3, tour 3, Codex B3)", PRE,
     "    if connector is not None and not dry_run:\n        why = door_again(connector, resource_id, verdict)\n",
     "    if False:\n        why = door_again(connector, resource_id, verdict)\n"),
    ("M9350", "the door read again at the gesture, its divergence ignored (LEV3, tour 3, Codex B3)", PRE,
     '    if again.kind != verdict.get("kind"):\n', "    if False:\n"),
    ("M9351", "the sweep says nothing lifts: a reset from Azure without the rule (LEV3, tour 3, Codex B4)", SWEEP,
     '            "lifts": [d for d in deleted\n', '            "lifts": [d for d in []\n'),
    ("M9352", "the sweep run not the one shown: a quarantine written meanwhile taken off (LEV3, tour 3, Codex B4)",
     CLI, '            raise PlanChanged("what the reset takes off changed since it was shown: nothing done, run it again")\n',
     "            pass\n"),
    ("M9353", "a human's lift engaged on another isolation than its plan's (LEV3, tour 3, Codex B2)", HUMAN,
     '        if now != str((lift.get("incident") or {}).get("isolated_at") or ""):\n', "        if False:\n"),
    ("M9354", "a restore sent outside the config, its vault not noted, run anyway: « no restore » at the lift "
     "(LEV3, tour 3, Codex B5)", CLI,
     "    if not note_vault(resource_id, vault, vault_rg) and vault != _backup_vault_from_config(None)[0]:\n",
     "    if False:\n"),
    ("M9355", "a restore job the vault can't date dropped: « no restore » (LEV3, tour 3, Codex B5)", RECOVERY,
     '            return {"ambiguous": ambiguous}\n        if best is None:\n',
     "            pass\n        if best is None:\n"),
    ("M9356", "the vaults' registry read whatever its shape (LEV3, tour 3, Codex B5)", HUMAN,
     "    if not isinstance(data, dict) or not all(isinstance(v, list) for v in data.values()):\n",
     "    if False:\n"),
    ("M9357", "the door blind to the origin the release takes from the tag (LEV3, tour 3, Codex B6)", DOOR,
     '        door_origins(resource_id, out, getattr(self, "_planned_origin", None))\n',
     "        door_origins(resource_id, out)\n"),
    ("M9358", "the door's wait counts passes a hold hid it (LEV3, tour 3, Codex C5)", WATCH,
     '        if verdict.case < 5 and done.get("door_closed_at"):\n', "        if False:\n"),
    ("M9359", "a detection whose row time can't be read dropped (LEV3, tour 3, Codex C4)", SIGNALS,
     '        if _epoch(at) is None:\n            at = ""', "        if _epoch(at) is None:\n            return"),
]
# Tour 4 (Codex XR-3, Opus r3): M9370–M9379.
MUTANTS += [
    ("M9370", "the local guards never read after the door: a hold written while the door is read again passes "
     "(LEV3, tour 4, Codex T3-1)", PRE, "        why = recheck(signal, verdict)\n", '        why = ""\n'),
    ("M9371", "a hold written outside the VM's lock: between a gesture's last reading and its network write "
     "(LEV3, tour 4, Codex T3-1)", HOLDS,
     '        with _vm_lock(str(resource_id or "").rstrip("/").rsplit("/", 1)[-1], timeout=writer_wait_s()):\n',
     "        if True:\n"),
    ("M9372", "the door seen open at the gesture forgotten: the old wait lifts at once (LEV3, tour 4, Codex T3-6)",
     WATCH, "                    if door_reopened:\n", "                    if False:\n"),
    ("M9373", "a new gesture during the wait never starts it over (LEV3, tour 4, Codex T3-6)", WATCH,
     '        if not closed or last > str(done.get("door_last_gesture") or ""):\n', "        if not closed:\n"),
    ("M9374", "another restore job since the verdict, lifted on the first (LEV3, tour 4, Codex T3-4)", PRE,
     '    if job.get("name") != incident.get("job"):\n', "    if False:\n"),
    ("M9375", "the neutralization not proven again at the gesture (LEV3, tour 4, Codex T3-4)", PRE,
     '    if cp is not True or (obs.get("run_command") or {}).get("neutralized") is False or obs.get("replay_vectors"):\n',
     "    if False:\n"),
    ("M9376", "a dated job effaces an undated candidate: the last job guessed (LEV3, tour 4, Codex T3-4)", RECOVERY,
     "        if ambiguous:          # tour 4 (Codex T3-4): never effaced by a dated job — the undated may be the last\n"
     '            return {"ambiguous": ambiguous}\n        if best is None:\n            return None\n',
     '        if best is None:\n            return {"ambiguous": ambiguous} if ambiguous else None\n'),
    ("M9377", "a human's plan engaged on a restore that changed since it was read (LEV3, tour 4, Codex T3-3)", HUMAN,
     '            if (fresh.get("restore"), (fresh.get("incident") or {}).get("job")) != \\\n',
     '            if False and (fresh.get("restore"), (fresh.get("incident") or {}).get("job")) != \\\n'),
    ("M9378", "a restore submitted from this host since the plan, ignored (LEV3, tour 4, Codex T3-3)", HUMAN,
     '            if bool(fresh.get("submitted")) and not lift.get("submitted"):\n', "            if False:\n"),
    ("M9379", "a timeout of the release itself taken for the lock's: said held, the VM maybe half released "
     "(LEV3, tour 4, Opus r3)", PRE,
     "            raise\n        return connector.release_isolation(resource_id), verdict\n",
     "            raise\n        try:\n            return connector.release_isolation(resource_id), verdict\n"
     "        except TimeoutError:\n            raise LiftHeld(\"held\") from None\n"),
    ("M9380", "a human's plan whose verdict now asks a probation lifted on the old one, without it (LEV3, Opus r4)",
     HUMAN, '            if (bool(fresh.get("probation")), (fresh.get("verdict") or {}).get("kind")) != \\\n',
     '            if False and (bool(fresh.get("probation")), (fresh.get("verdict") or {}).get("kind")) != \\\n'),
]
TESTS = {
    "M5946": f"{_T}::test_the_cases_in_order_the_first_that_applies",
    "M5947": f"{_T}::test_the_cases_in_order_the_first_that_applies "
             f"{_T}::test_a_detection_after_the_restore_holds_the_lift_for_a_human",
    "M5948": f"{_T}::test_the_cases_in_order_the_first_that_applies {_T}::test_lift_human_holds "
             f"{_T}::test_a_lift_hold_holds_and_only_a_humans_gesture_clears_it",
    "M5949": f"{_T}::test_the_cases_in_order_the_first_that_applies "
             f"{_T}::test_lift_human_is_case_three_and_cards_name_the_case",
    "M5950": f"{_T}::test_an_exercise_lifts_without_probation_only_in_bench_or_twin_and_never_as_real",
    "M5951": f"{_T}::test_the_cases_in_order_the_first_that_applies {_T}::test_rights_that_cant_be_read_whole_hold_too "
             f"{_M}::test_lv1_and_lv3_hold_on_the_machine",
    "M5952": f"{_T}::test_no_verdict_before_the_end_of_the_job_plus_the_margin "
             f"{_T}::test_no_verdict_before_fifteen_minutes_after_the_job {_M}::test_lv1_and_lv3_hold_on_the_machine",
    "M5953": f"{_T}::test_the_door_closed_open_or_unreadable",
    "M5954": f"{_T}::test_the_door_closed_open_or_unreadable {_T}::test_rights_that_cant_be_read_whole_hold_too "
             f"{_M}::test_lv1_and_lv3_hold_on_the_machine",
    "M5955": f"{_T}::test_glorfindel_is_excused_for_its_operations_on_its_targets_only",
    "M5956": f"{_T}::test_an_expected_caller_only_for_its_operations_never_for_code_or_an_access",
    "M5957": f"{_T}::test_orodruin_is_excused_inside_a_window_only {_T}::test_orodruin_outside_its_window_is_a_third_party",
    "M5958": f"{_T}::test_an_exercise_is_proven_by_three_facts_each_with_its_author "
             f"{_T}::test_a_label_without_orodruins_gesture_is_a_real_incident {_M}::test_lv1_and_lv3_hold_on_the_machine",
    "M5959": f"{_T}::test_an_exercise_is_proven_by_three_facts_each_with_its_author "
             f"{_T}::test_a_vm_in_production_follows_the_real_incidents_rule {_M}::test_lv1_and_lv3_hold_on_the_machine",
    "M5960": "tests/unit/test_cli_masking.py::test_restore_wait_no_longer_lifts_and_names_no_subscription "
             f"{_T}::test_restore_wait_never_responds",
    "M9291": f"{_T}::test_a_lift_hold_holds_and_only_a_humans_gesture_clears_it",
    "M9292": f"{_T}::test_the_bot_never_asks_a_hold_nor_its_clearing",
    "M9293": f"{_T}::test_the_400_of_a_tenant_without_pim_is_none_on_that_exact_code",
    "M9294": f"{_T}::test_the_400_of_pim_on_a_page_after_the_first_is_unreadable",
    "M9295": f"{_T}::test_the_precondition_releases_only_on_a_noted_verdict_that_lifts",
    "M9296": f"{_T}::test_a_real_incident_lifts_into_probation_and_the_verdict_is_noted_beside_the_signal",
    "M9297": f"{_T}::test_the_zone_is_noted_at_the_isolation_the_most_prudent_kept",
    "M9298": f"{_T}::test_a_detection_dated_before_the_end_of_the_job_holds_nothing",
    "M9299": f"{_T}::test_a_third_party_keeping_its_rights_holds_until_they_are_gone_and_lift_settle_s",
    "M9300": f"{_T}::test_a_humans_lift_reads_the_restore_itself",
    "M9301": f"{_T}::test_a_humans_lift_reads_the_restore_itself",
    "M9302": f"{_T}::test_a_conflict_of_a_disk_access_counts_as_a_gesture",
    "M9303": f"{_T}::test_an_expected_caller_only_for_its_operations_never_for_code_or_an_access",
    "M9304": f"{_T}::test_lift_human_holds",
    "M9305": f"{_T}::test_a_restorer_and_azure_backup_are_excused_in_their_moments_only",
    "M9316": f"{_T}::test_orodruin_keeping_its_rights_in_production_holds_the_lift {_M}::test_lv1_and_lv3_hold_on_the_machine",
    "M9317": f"{_T}::test_orodruin_in_another_runs_window_is_a_third_party",
    "M9318": f"{_T}::test_an_exercise_is_proven_by_three_facts_each_with_its_author",
    "M9319": f"{_T}::test_a_stale_verdict_holds_at_the_precondition_and_at_the_gesture "
             f"{_T}::test_the_gesture_holds_and_writes_nothing_on_the_network",
    "M9320": f"{_T}::test_a_stale_verdict_holds_at_the_precondition_and_at_the_gesture",
    "M9321": f"{_T}::test_a_stale_verdict_holds_at_the_precondition_and_at_the_gesture",
    "M9322": f"{_T}::test_the_gesture_holds_and_writes_nothing_on_the_network "
             f"{_T}::test_the_probation_is_prepared_before_the_gesture_and_a_failure_keeps_the_quarantine",
    "M9323": f"{_T}::test_reset_from_azure_lifts_through_the_rule",
    "M9324": f"{_T}::test_a_human_lift_keeps_the_quarantine_when_its_probation_cant_be_written",
    "M9325": f"{_T}::test_the_probation_is_prepared_before_the_gesture_and_a_failure_keeps_the_quarantine",
    "M9326": f"{_T}::test_an_isolation_moment_that_cant_be_read_lifts_into_probation",
    "M9327": f"{_T}::test_an_ambiguous_answer_of_the_vault_lifts_into_probation",
    "M9328": f"{_T}::test_a_restore_sent_to_another_vault_is_read_there",
    "M9329": f"{_T}::test_the_nsg_the_lift_puts_back_is_part_of_the_door",
    "M9330": f"{_T}::test_a_public_ip_is_a_scope_of_the_rights",
    "M9331": f"{_T}::test_a_detection_unreadable_or_not_noted_is_a_detection",
    "M9332": f"{_T}::test_a_margin_that_is_no_finite_number_is_never_taken",
    "M9333": f"{_T}::test_a_hold_of_another_shape_is_a_hold",
    "M9334": f"{_T}::test_the_wait_of_the_door_survives_another_card",
    "M9335": f"{_T}::test_the_door_card_is_written_again_when_the_door_changes",
    "M9344": f"{_T}::test_a_lift_held_at_its_gesture_is_a_release_hold_card_never_approvable",
    "M9345": f"{_T}::test_a_lift_held_at_its_gesture_is_a_release_hold_card_never_approvable",
    "M9346": f"{_T}::test_a_lift_held_at_its_gesture_is_judged_anew_by_the_watch",
    "M9347": f"{_T}::test_the_verdict_is_read_once_at_the_gesture",
    "M9348": f"{_T}::test_an_isolation_finished_while_the_gesture_waits_for_the_lock_is_never_lifted",
    "M9349": f"{_T}::test_the_door_read_again_at_the_gesture_holds_a_right_given_back "
             f"{_T}::test_a_zone_turned_production_after_an_exercise_verdict_holds_at_the_gesture",
    "M9350": f"{_T}::test_the_door_read_again_at_the_gesture_holds_a_right_given_back "
             f"{_T}::test_a_zone_turned_production_after_an_exercise_verdict_holds_at_the_gesture",
    "M9351": f"{_T}::test_the_sweep_types_what_lifts_never_by_a_label",
    "M9352": f"{_T}::test_reset_from_azure_lifts_by_the_typed_plan_and_stops_when_it_changed",
    "M9353": f"{_T}::test_a_human_lift_engaged_on_another_isolation_than_its_plan_lifts_nothing",
    "M9354": "tests/unit/test_cli_masking.py::test_a_restore_to_another_vault_whose_note_fails_is_refused",
    "M9355": f"{_T}::test_a_restore_job_the_vault_cant_date_is_no_proof_of_none",
    "M9356": f"{_T}::test_the_vaults_registry_is_checked_and_serialised",
    "M9357": f"{_T}::test_the_door_reads_the_origin_the_release_would_put_back_by_its_tag",
    "M9358": f"{_T}::test_the_wait_of_the_door_starts_over_after_a_hold_that_hid_it",
    "M9359": f"{_T}::test_a_detection_whose_row_time_cant_be_read_holds",
    "M9370": f"{_T}::test_a_hold_written_while_the_door_is_read_again_is_seen_before_the_network",
    "M9371": f"{_T}::test_a_hold_waits_for_the_lock_a_gesture_holds",
    "M9372": f"{_T}::test_a_door_seen_open_again_at_the_gesture_starts_its_wait_over",
    "M9373": f"{_T}::test_a_new_gesture_during_the_wait_starts_it_over",
    "M9374": f"{_T}::test_another_restore_job_since_the_verdict_holds_at_the_gesture",
    "M9375": f"{_T}::test_a_neutralization_no_longer_proven_holds_at_the_gesture",
    "M9376": f"{_T}::test_an_undated_job_beside_a_dated_one_is_ambiguous",
    "M9377": f"{_T}::test_a_human_plan_whose_restore_changed_lifts_nothing",
    "M9378": f"{_T}::test_a_human_plan_whose_restore_changed_lifts_nothing",
    "M9379": f"{_T}::test_a_timeout_of_the_release_itself_is_never_taken_for_the_locks",
    "M9380": f"{_T}::test_a_human_plan_whose_verdict_now_asks_a_probation_lifts_nothing",
}
