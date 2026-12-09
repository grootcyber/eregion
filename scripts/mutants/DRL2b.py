"""DRL2b (#1910): the arming takes its rhythm (DAYS= AT=), the scheduled start its days
(docs/design/drill-rythme.md §12, Q-R1 to Q-R5). M6147–M6151, M6157 (r1).

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
OPS = "infra/orodruin/drill_ops.py"
T = "tests/unit/test_drill_ops.py::"

MUTANTS = [
    ("M6147", "the scheduled start expected on the first armed day only: an arming at tue,fri takes a Logic App "
     "that never wakes Orodruin on Friday (DRL2b)", OPS,
     "for w in schedule.weekdays]\n",
     "for w in schedule.weekdays[:1]]\n"),
    ("M6148", "DAYS= without AT= (or AT= alone) silently dropped: the drill armed at the file's rhythm, not "
     "the one typed (DRL2b)", OPS,
     "    if not days and not at:\n",
     "    if not days or not at:\n"),
    ("M6149", "the check never hands the rhythm to the image: its next occurrence said at the file's "
     "rhythm, not the armed one (DRL2b)", OPS,
     "    if rhythm:\n        args += f\" --days ",
     "    if False:\n        args += f\" --days "),
    ("M6150", "the retention guard without its day of margin: a weekly permit kept 7 days expires before a "
     "slot played late rewrites it (DRL2b)", OPS,
     "    if gap + 1 > days:\n",
     "    if gap > days:\n"),
    ("M6151", "DAYS= taken from the environment: a variable left in a shell arms a rhythm nobody typed "
     "(DRL2b)", "Makefile",
     "$(origin DRILL) $(origin TARGETS) $(origin DAYS) $(origin AT)",
     "$(origin DRILL) $(origin TARGETS) $(origin AT)"),
    ("M6157", "the disarming back on the arming's wider guard: an AT exported in the shell keeps the drill "
     "armed, the safety lever refused for a variable it never reads (DRL2b r1)", "Makefile",
     # DRL2e: the disarming has no guard of origin left — the mutant gives it the arming's back.
     "orodruin-drill-disarm:\n\t@if [ -z \"$(ORO_IP)\" ]",
     "orodruin-drill-disarm:\n\t@$(ORO_DRILL_ORIGIN)\n\t@if [ -z \"$(ORO_IP)\" ]"),
]
TESTS = {
    "M6147": T + "test_an_arming_whose_start_misses_an_armed_day_says_the_value_to_apply_and_writes_nothing",
    "M6148": T + "test_days_without_at_or_at_without_days_is_refused_before_anything",
    "M6149": T + "test_the_check_hands_the_arming_s_rhythm_to_the_image_and_says_it",
    "M6150": T + "test_the_retention_guard_refuses_a_rhythm_whose_permit_would_expire",
    "M6151": T + "test_days_at_and_retention_from_the_environment_do_nothing",
    "M6157": T + "test_days_at_or_retention_in_the_environment_never_stop_the_disarming",
}
