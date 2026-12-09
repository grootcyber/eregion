"""DRL2e (#1916): the drill's arming and disarming, hardened (docs/design/drill-rythme.md, « DRL2e »).
M7691–M7695.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
OPS = "infra/orodruin/drill_ops.py"
T = "tests/unit/test_drill_ops.py::"

MUTANTS = [
    ("M7691", "the disarming reads TARGETS again: a TARGETS=all left on the command keeps the drill armed, "
     "the safety lever refused for a variable it never uses (DRL2e)", OPS,
     '        raw = env.get("EREGION_DRILL_TARGETS", "") if cmd != "disarm" else ""\n',
     '        raw = env.get("EREGION_DRILL_TARGETS", "")\n'),
    ("M7692", "an arming that fails once its file is written leaves the timer running: a 403 on the permit, "
     "and the previous arming's timer still starts occurrences on a partial arming (DRL2e)", OPS,
     "            if i:\n                say(_stop_timer(oro))\n",
     "            if False:\n                say(_stop_timer(oro))\n"),
    ("M7693", "RETENTION= back ahead of Terraform's output: a value typed too high arms a permit the "
     "channel deletes before the next slot (DRL2e)", OPS,
     "    if retention == UNREADABLE:\n        if not given:\n",
     "    if given or retention == UNREADABLE:\n        if not given:\n"),
    ("M7694", "a digit out of ASCII taken for one: RETENTION=² passes isdigit, and int() raises — an "
     "exception, never the refusal of RETENTION=0 (DRL2e)", OPS,
     "    return int(value) if value.isascii() and value.isdigit() and",
     "    return int(value) if value.isdigit() and"),
    ("M7695", "weekDays declared String in the scheduled start's template: ARM refuses the array of days "
     "the module hands it, and the Logic App is never deployed (DRL2e)", "infra/orodruin/drill_autostart.json",
     '"weekDays": {\n      "type": "Array",',
     '"weekDays": {\n      "type": "String",'),
]
TESTS = {
    "M7691": T + "test_the_disarming_by_its_command_reads_neither_drill_nor_targets_and_disarms_whole",
    "M7692": T + "test_a_re_arming_that_fails_after_its_file_stops_the_timer_and_says_it",
    "M7693": T + "test_an_arming_with_the_output_at_7_days_and_retention_far_above_is_refused",
    "M7694": T + "test_a_retention_in_digits_out_of_ascii_is_refused_as_zero_never_an_exception",
    "M7695": "tests/unit/test_drill_autostart.py::test_the_template_is_written_as_azure_keeps_it",
}
