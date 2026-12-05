"""ISO8 (#1681): a recovery_complete lifts the isolation it names, once (R-E03) — its job started after the
isolation in place, the signal marked acted on at its lift and a replay held, at the decision and at the
gesture —, on a neutralization tied to the restore (R-E10): the restoring identity's command followed by its
deallocation of the VM, none of its calls after. M302–M306, measured by tests/unit/test_recovery_lift_tie.py
and tests/unit/test_recovery_watch.py."""
PRE = "glorfindel/release_precondition.py"
WATCH = "glorfindel/recovery_watch.py"
_T = "tests/unit/test_recovery_lift_tie.py"
_W = "tests/unit/test_recovery_watch.py"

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
]

TESTS = {
    "M302": f"{_T}::test_a_job_started_before_the_isolation_in_place_lifts_nothing",
    "M303": f"{_T}::test_the_same_signal_processed_twice_lifts_once",
    "M304": f"{_T}::test_the_same_signal_processed_twice_lifts_once {_T}::test_the_legitimate_lift_still_goes",
    "M305": f"{_W}::test_the_control_plane_reads_who_ran_each_command "
            f"{_T}::test_a_later_call_of_the_identity_that_restores_is_judged_again",
    "M306": f"{_W}::test_the_control_plane_reads_who_ran_each_command "
            f"{_T}::test_a_diagnostic_of_the_identity_that_restores_is_no_neutralization",
}
