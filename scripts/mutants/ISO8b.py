"""ISO8b (#1702): the lift after a restore, said true — a record of the watch's verdicts that can't be read is
never « no verdict » (M335) and the watch judges the job anew at its next pass (M341), its mark « acted on »
that can't be read at the decision too (M548, r1 1); a vouched signal held by the watch carries the watch's own
reason (M336); the lift done closes the cards that held it (M337), only those it answers (r1 3): of a signal
vouched for (M551), a replay, a record unreadable, the watch's case 1 (M552), never a card folded (M553); a
deallocation ties the command to the restore only as the bench measured it — a Succeeded (M338), no Failed
whatever its case (M339), its first event at or after the command's success (M340), an event of the identity
itself within the window (M549, r1 2), no other caller in its operation (M550, r1 2). M339 is taken by the
text of the reason alone: a « FAILED » not folded still reads as a status not measured (MEASURED_DEALLOCATION),
which ties nothing — the folding is redundant for the safety, it says the true reason. Measured by
tests/unit/test_recovery_lift_tie.py."""
PRE = "glorfindel/release_precondition.py"
WATCH = "glorfindel/recovery_watch.py"
_T = "tests/unit/test_recovery_lift_tie.py"

MUTANTS = [
    ("M335", "the record that can't be read at the decision back to « no verdict … was noted »: the card says "
     "nothing of the failure, the watch never judges the job again (ISO8b, P1)", PRE,
     "        return _record_unreadable(d, signal, unreadable(exc))\n", "        verdict = None\n"),
    ("M336", "a vouched recovery_complete held by the watch's own verdict says the generic text « restore "
     "launched outside `glorfindel restore --wait` », not the verdict's reason (ISO8b, P2)", PRE,
     "        noted, why = _noted_hold(signal)\n", '        noted, why = "", _noted_hold(signal)[1]\n'),
    ("M337", "the lift done no longer closes the cards that held a lift of the same isolation: a replay's "
     "card stays pending on a VM released (ISO8b, P3)", PRE,
     "        close_held(signal, resource_id, verdict)\n", "        pass\n"),
    ("M338", "a deallocation without a Succeeded ties the command again: an Accepted or a Started alone, a "
     "deallocation never proven done, stands for the restore's (ISO8b, Q19)", WATCH,
     '        elif "Succeeded" not in statuses:\n', "        elif False:\n"),
    ("M339", "a Failed read with its case: « FAILED » no longer seen as a failed deallocation — said as a status "
     "not measured, still tied to nothing (ISO8b, Q19)",
     WATCH, '    return " ".join(str(status or "").split()).lower()\n',
     '    return " ".join(str(status or "").split())\n'),
    ("M340", "the deallocation's LAST event compared with the command's success: one begun before the "
     "command, done after it, ties it (ISO8b, Q19)", WATCH,
     "        elif None in times or min(times) < neutralized_at or max(times) >= job_start:\n",
     "        elif None in times or max(times) < neutralized_at or max(times) >= job_start:\n"),
    ("M341", "the rejudges that could not be written no longer tried again at the next pass: a job left "
     "emitted, nothing to lift it once the record reads again (ISO8b, P1)", WATCH,
     "    _rejudge_later()                           # ISO8b (P1): a local write, before any read of Azure\n",
     "    pass\n"),
    ("M548", "the mark « acted on » that can't be read at the decision no longer rejudged: the card says the "
     "record cannot be read, the watch never judges the job again (ISO8b r1, 1)", PRE,
     "        if RECORD_UNREADABLE in stale:      # r1 (1): the mark « acted on » that can't be read — the same path\n",
     "        if False:\n"),
    ("M549", "the window of the deallocation read on any caller's event: another's Started, or one without a "
     "caller, 12 s after the command opens it for the identity's Succeeded 400 s after (ISO8b r1, 2)", WATCH,
     "        elif not any(neutralized_at <= t <= neutralized_at + DEALLOCATE_AFTER_S for t in own):\n",
     "        elif not any(neutralized_at <= t <= neutralized_at + DEALLOCATE_AFTER_S for t in times):\n"),
    ("M550", "an operation that names another caller beside the identity that restores ties the command: a "
     "form ARM does not write stands for the restore's deallocation (ISO8b r1, 2)", WATCH,
     "        elif others:\n", "        elif False:\n"),
    ("M551", "the lift closes the card of a recovery_complete Glorfindel did not emit: a clue erased (ISO8b r1, "
     "3)", PRE, '    if not vouched({"signal_id": e.get("signal_id")}):\n', "    if False:\n"),
    ("M552", "the lift closes any hold of the isolation, one it does not answer (a detection after the "
     "restore) too (ISO8b r1, 3)", PRE,
     "    return bool(reasons) and all(r.startswith(ANSWERED) for r in reasons)\n",
     "    return True\n"),
    ("M553", "the lift closes a card into which another hold folded: what folded, never known, closed with it "
     "(ISO8b r1, 3)", PRE, '    if int(e.get("occurrences") or 1) != 1:\n', "    if False:\n"),
]

TESTS = {
    "M335": f"{_T}::test_a_record_that_cannot_be_read_at_the_decision_is_said_and_judged_again",
    "M336": f"{_T}::test_a_vouched_signal_held_by_the_watch_says_the_watch_s_reason",
    "M337": f"{_T}::test_the_lift_closes_the_card_of_a_replay_held "
            f"{_T}::test_a_record_that_cannot_be_read_at_the_decision_is_said_and_judged_again",
    "M338": f"{_T}::test_a_deallocation_ties_only_as_the_bench_measured_it",
    "M339": f"{_T}::test_a_deallocation_ties_only_as_the_bench_measured_it",
    "M340": f"{_T}::test_a_deallocation_ties_only_as_the_bench_measured_it",
    "M341": f"{_T}::test_a_record_that_cannot_be_read_at_the_decision_is_said_and_judged_again "
            f"{_T}::test_a_record_that_cannot_be_read_at_the_gesture_is_said_and_judged_again",
    "M548": f"{_T}::test_a_consumed_mark_that_cannot_be_read_at_the_decision_is_judged_again",
    "M549": f"{_T}::test_a_deallocation_ties_only_by_the_identity_s_own_event_and_alone",
    "M550": f"{_T}::test_a_deallocation_ties_only_by_the_identity_s_own_event_and_alone",
    "M551": f"{_T}::test_the_lift_closes_only_the_holds_it_answers "
            f"{_T}::test_the_lift_never_closes_the_card_of_a_signal_glorfindel_did_not_emit",
    "M552": f"{_T}::test_the_lift_closes_only_the_holds_it_answers",
    "M553": f"{_T}::test_the_lift_closes_only_the_holds_it_answers",
}
