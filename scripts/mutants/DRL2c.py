"""DRL2c (#1911): Imladris and the console follow the drill's rhythm armed
(docs/design/drill-rythme.md §7.2, §12). M6152–M6156.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
DW = "glorfindel/drill_watch.py"
ARMING = "eregion_core/drill_arming.py"
T = "tests/unit/test_drill_watch.py::"

MUTANTS = [
    ("M6152", "the rhythm read in the pulse when no permit is listed: Imladris expects a slot no permit holds "
     "(DRL2c)", DW,
     "        schedule = da.schedule_of(permit, copy.schedule) if permit is not None else copy.schedule\n",
     "        schedule = da.schedule_of(permit if permit is not None else (pulse or {}).get(da.PULSE_RHYTHM)"
     " or {}, copy.schedule)\n"),
    ("M6153", "the occurrence before taken a week back: the slot armed before it (Tuesday for a Friday) "
     "skipped, two unknown in a row never mentioned (DRL2c)", DW,
     "    h = src.history.get(schedule.occurrence(o - timedelta(seconds=1)).isoformat()) or {}\n",
     "    h = src.history.get((o - timedelta(days=7)).isoformat()) or {}\n"),
    ("M6154", "Orodruin's silence left at a week whatever the rhythm: a tue,fri drill silent five days never "
     "said (DRL2c)", DW,
     "    return gap * 86400 + SILENT_MARGIN_S\n",
     "    return SILENT_AFTER_S\n"),
    ("M6155", "a DRL2 pulse (its rhythm) refused as unreadable: Imladris says « unknown » of a well-formed "
     "drill.json (DRL2c)", ARMING,
     '    _exact(doc, PULSE_FIELDS, "the drill\'s pulse", (PULSE_RHYTHM,))\n',
     '    _exact(doc, PULSE_FIELDS, "the drill\'s pulse")\n'),
    ("M6156", "the command to copy loses AT: the arming made at the file's hour, not the one shown (DRL2c)", DW,
     "    args = f\"DRILL={name} TARGETS=VM_NAME DAYS={','.join(days)} AT={at}\"\n",
     "    args = f\"DRILL={name} TARGETS=VM_NAME DAYS={','.join(days)}\"\n"),
]
TESTS = {
    "M6152": T + "test_without_a_permit_the_rhythm_is_never_the_pulses",
    "M6153": T + "test_two_unknown_in_a_row_are_tuesday_then_friday_the_slot_armed_before",
    "M6154": T + "test_orodruin_silent_follows_the_rhythm_armed_five_days_for_tue_fri",
    "M6155": T + "test_the_pull_reads_the_permit_and_the_pulse_of_drl1_and_of_drl2",
    "M6156": T + "test_the_console_says_the_rhythm_armed_and_the_commands_to_copy",
}
