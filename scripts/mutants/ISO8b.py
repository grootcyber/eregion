"""ISO8b (#1702): the lift after a restore, said true — a record of the watch's verdicts that can't be read is
never « no verdict » (M335) and the watch judges the job anew at its next pass (M341); a vouched signal held
by the watch carries the watch's own reason (M336); the lift done closes the cards that held it (M337); a
deallocation ties the command to the restore only as the bench measured it — a Succeeded (M338), no Failed
whatever its case (M339), its first event at or after the command's success (M340). Measured by
tests/unit/test_recovery_lift_tie.py."""
PRE = "glorfindel/release_precondition.py"
WATCH = "glorfindel/recovery_watch.py"
_T = "tests/unit/test_recovery_lift_tie.py"

MUTANTS = [
    ("M335", "the record that can't be read at the decision back to « no verdict … was noted »: the card says "
     "nothing of the failure, the watch never judges the job again (ISO8b, P1)", PRE,
     "        return _record_unreadable(d, signal, exc)\n", "        verdict = None\n"),
    ("M336", "a vouched recovery_complete held by the watch's own verdict says the generic text « restore "
     "launched outside `glorfindel restore --wait` », not the verdict's reason (ISO8b, P2)", PRE,
     "        noted = _noted_hold(signal)\n", '        noted = ""\n'),
    ("M337", "the lift done no longer closes the cards that held a lift of the same isolation: a replay's "
     "card stays pending on a VM released (ISO8b, P3)", PRE,
     "        close_held(signal, resource_id, verdict)\n", "        pass\n"),
    ("M338", "a deallocation without a Succeeded ties the command again: an Accepted or a Started alone, a "
     "deallocation never proven done, stands for the restore's (ISO8b, Q19)", WATCH,
     '        elif "Succeeded" not in statuses:\n', "        elif False:\n"),
    ("M339", "a Failed read with its case: « FAILED » no longer seen as a failed deallocation (ISO8b, Q19)",
     WATCH, '    return " ".join(str(status or "").split()).lower()\n',
     '    return " ".join(str(status or "").split())\n'),
    ("M340", "the deallocation's LAST event compared with the command's success: one begun before the "
     "command, done after it, ties it (ISO8b, Q19)", WATCH,
     "        elif None in times or not (neutralized_at <= min(times) <= neutralized_at + DEALLOCATE_AFTER_S) \\\n",
     "        elif None in times or not (neutralized_at <= max(times) <= neutralized_at + DEALLOCATE_AFTER_S) \\\n"),
    ("M341", "the rejudges that could not be written no longer tried again at the next pass: a job left "
     "emitted, nothing to lift it once the record reads again (ISO8b, P1)", WATCH,
     "    _rejudge_later()                           # ISO8b (P1): a local write, before any read of Azure\n",
     "    pass\n"),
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
}
