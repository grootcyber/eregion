"""ISO8 (#1681): a recovery_complete lifts the isolation it names, once (R-E03) — its job started after the
isolation in place, the signal marked acted on at its lift and a replay held, at the decision and at the
gesture —, on a neutralization tied to the restore (R-E10): the restoring identity's command followed by its
deallocation of the VM, none of its calls after. M302–M306, measured by tests/unit/test_recovery_lift_tie.py
and tests/unit/test_recovery_watch.py. The relecture r1: a deallocation that failed ties nothing (M213), the
record under an flock between processes (M214), the deallocation the restorer's own (M215). ISO8b
(#1702) groups the deallocations by operation (recovery_watch._deallocation_tied): M213 and M215 anchored
there. Since ISO8b r1, M215 is taken by the text of the reason alone: another principal's operation, no longer
skipped, still ties nothing — no event of the identity in its window (M549), another caller named (M550) —, it
is said as one of the identity's."""
PRE = "glorfindel/release_precondition.py"
WATCH = "glorfindel/recovery_watch.py"
_T = "tests/unit/test_recovery_lift_tie.py"
_W = "tests/unit/test_recovery_watch.py"
_L = "tests/unit/test_locks.py"

MUTANTS = [
    ("M302", "the job's start no longer compared with the isolation in place: a restore of another incident, "
     "started before this isolation, lifts it (ISO8, R-E03)", PRE,
     "        if started <= isolated:\n", "        if False:\n"),
    ("M303", "a replay no longer read at the decision: the same recovery_complete processed again reaches the "
     "gesture (ISO8, R-E03)", PRE, "        if acted:\n", "        if False:\n"),
    ("M304", "the recovery_complete never marked acted on at its lift: the same signal, processed again after a "
     "release that left the VM isolated, lifts twice (ISO8, R-E03)", PRE,
     '        why = consume(str(signal.get("signal_id") or ""))\n', '        why = ""\n'),
    ("M305", "a Run Command of the restoring identity after the neutralization taken as attested: a call that "
     "left its settings in the VM model, never judged again (ISO8, R-E10)", WATCH,
     "    if again is not None:", "    if False:"),
    ("M306", "the neutralization back to « any Run Command of the identity that restores »: a diagnostic, not "
     "followed by the restore's deallocation, stands in for it (ISO8, R-E10)", WATCH,
     "    if not tied:\n", "    if False:\n"),
    ("M213", "a Failed beside a Succeeded in the same deallocation operation no longer seen: an operation that "
     "failed ties the command (ISO8, r1 3; since ISO8b a Started and its Failed alone stay untied, no "
     "Succeeded)", WATCH,
     '        elif "failed" in {_fold_status(s) for s in statuses}:\n', "        elif False:\n"),
    ("M214", "the recoveries' record back to a lock of its process alone: the gesture's mark « acted on », "
     "written in another process, lost under the watch's note — a replay lifts twice (ISO8, r1 4)", WATCH,
     '    return _file_lock(RECOVERIES_FILE.with_name(RECOVERIES_FILE.name + ".lock"), timeout=_LOCK_WAIT_S)\n',
     '    return __import__("contextlib").nullcontext()\n'),
    ("M215", "the deallocation of anyone ties the command: another principal's (Imladris's cut, an attacker) "
     "stands for the restore's (ISO8, R-E10)", WATCH,
     '        if not any(set(e.get("callers") or []) & who for e in events):\n', "        if False:\n"),
]

TESTS = {
    "M302": f"{_T}::test_a_job_started_before_the_isolation_in_place_lifts_nothing",
    "M303": f"{_T}::test_the_same_signal_processed_twice_lifts_once",
    "M304": f"{_T}::test_the_same_signal_processed_twice_lifts_once {_T}::test_the_legitimate_lift_still_goes",
    "M305": f"{_W}::test_the_control_plane_reads_who_ran_each_command "
            f"{_T}::test_a_later_call_of_the_identity_that_restores_is_judged_again",
    "M306": f"{_W}::test_the_control_plane_reads_who_ran_each_command "
            f"{_T}::test_a_diagnostic_of_the_identity_that_restores_is_no_neutralization",
    "M213": f"{_W}::test_a_deallocation_that_failed_ties_nothing_its_operation_whole "
            f"{_W}::test_a_failed_deallocation_read_on_azure_ties_nothing",
    "M214": f"{_L}::test_a_recoveries_lock_that_cannot_be_taken_holds_the_lift "
            f"{_L}::test_a_mark_acted_on_is_never_lost_under_the_watch_s_note",
    "M215": f"{_W}::test_the_control_plane_reads_who_ran_each_command",
}
