"""DRL2f (#1929): the drill's minor points — the slot's result posted once settled, a missed slot in red,
the apply said by the console, the guard of an exported MAKEFLAGS (docs/design/drill-rythme.md, « DRL2f »).
M7762–M7770, M5393 (r2), M5394 and M5395 (r3).

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
DW = "glorfindel/drill_watch.py"
JS = "eregion_console/static/dagorlad.js"
MAKE = "Makefile"
SD = "eregion_core/scheduled_drill.py"
T = "tests/unit/test_drill_watch.py::"
OPS = "tests/unit/test_drill_ops.py::"

MUTANTS = [
    ("M7762", "the bot's key without the slot's state: the slot's proof under « re-arm expected » never "
     "posted (DRL2f)", DW,
     '    return "|".join(str(v.get(k) or "") for k in ("drill", "occurrence", "state", "code")) + settled \\\n',
     '    return "|".join(str(v.get(k) or "") for k in ("drill", "occurrence", "state", "code")) \\\n'),
    ("M7763", "a slot missed under a disagreement back to the re-arming's orange in the console (DRL2f)", JS,
     "  const cls = slotMissed ? 'c-bad' : Object.hasOwn(WEEKLY_CLASS, v.state) ? WEEKLY_CLASS[v.state] : '';\n",
     "  const cls = Object.hasOwn(WEEKLY_CLASS, v.state) ? WEEKLY_CLASS[v.state] : '';\n"),
    ("M7764", "the Logic App's apply left out for another rhythm: the arming refused « apply first » (DRL2f)",
     DW,
     "    return [check, *APPLY_COMMANDS, arm] if another else [check, arm]\n",
     "    return [check, arm]\n"),
    ("M7765", "the guard of an exported MAKEFLAGS back on the five public names: any other assignment "
     "goes on, DRILL_RETENTION=999 before Terraform's output (DRL2f)", MAKE,
     "grep -Eq '(^|[[:space:]])(=|[^-[:space:]][^[:space:]]*=)|[$$]'",
     "grep -Eq '(^|[[:space:]])(DRILL|TARGETS|DAYS|AT|RETENTION)[:+?!]*=|[$$]'"),
    ("M7766", "only the first bound said: a second bound missed never said (DRL2f)", SD,
     "        if bound not in said:\n",
     "        if not said:\n"),
    ("M7767", "a slot missed under a disagreement no longer said first by the bot (DRL2f)", DW,
     '    return v.get("state") == "rearm_expected" and isinstance(slot, dict) and slot.get("state") == "missed"\n',
     '    return False\n'),
    ("M7768", "the bot's key holds the slot still waiting: one message per code of the wait (DRL2f)", DW,
     "    settled = f\"|slot:{slot.get('state')}:{slot.get('code') or ''}\" if slot.get(\"state\") in "
     "OCCURRENCE_STATES else \"\"\n",
     "    settled = f\"|slot:{slot.get('state')}:{slot.get('code') or ''}\" if slot else \"\"\n"),
    ("M7769", "the same rhythm's re-arming given the apply too: an apply nobody needs (DRL2f)", DW,
     "    return [check, *APPLY_COMMANDS, arm] if another else [check, arm]\n",
     "    return [check, *APPLY_COMMANDS, arm]\n"),
    ("M7770", "the guard replaceable: ORO_DRILL_ORIGIN=: in an exported MAKEFLAGS, or typed, stands in for "
     "the whole guard (DRL2f r1)", MAKE,
     "override ORO_DRILL_ORIGIN = case ",
     "ORO_DRILL_ORIGIN = case "),
    ("M5393", "the guard blind to a name ending in an escaped blank: DRILL_RETENTION\\ =999 goes on, its "
     "words NAME\\ and =999 (DRL2f r2)", MAKE,
     "grep -Eq '(^|[[:space:]])(=|[^-[:space:]][^[:space:]]*=)|[$$]'",
     "grep -Eq '(^|[[:space:]])[^-[:space:]][^[:space:]=]*=|[$$]'"),
    ("M5394", "the guard reading MAKEFLAGS line by line: a newline, followed by a blank, hides the "
     "assignment after it from the guard, EREGION_DRILL_TARGETS=vm-b goes on (DRL2f r3)", MAKE,
     "tr '\\n\\0' ' \\n' < /proc/",
     "tr '\\0' '\\n' < /proc/"),
    ("M5395", "the guard blind to a $(...) in a name: DRILL_RETENTION$(firstword\\ \\ -)=999 goes on, the "
     "word holding its = starting with a dash (DRL2f r3)", MAKE,
     "[^[:space:]]*=)|[$$]'; }",
     "[^[:space:]]*=)'; }"),
]
TESTS = {
    "M7762": T + "test_the_bot_posts_the_slots_result_once_settled_never_one_per_waiting_code",
    "M7763": T + "test_a_missed_slot_under_a_disagreement_is_red_in_the_console",
    "M7764": T + "test_the_console_says_the_rhythm_armed_and_the_commands_to_copy",
    "M7765": OPS + "test_days_at_and_retention_in_an_exported_makeflags_do_nothing",
    "M7766": "tests/unit/test_scheduled_drill.py::test_one_line_per_bound_missed_over_the_whole_wait",
    "M7767": T + "test_a_missed_slot_under_a_disagreement_is_said_first_by_the_bot_its_mention_kept",
    "M7768": T + "test_the_bot_posts_the_slots_result_once_settled_never_one_per_waiting_code",
    "M7769": T + "test_the_console_says_the_rhythm_armed_and_the_commands_to_copy",
    "M7770": OPS + "test_days_at_and_retention_in_an_exported_makeflags_do_nothing " + OPS
    + "test_the_guard_is_not_replaced_from_the_command_line",
    "M5393": OPS + "test_days_at_and_retention_in_an_exported_makeflags_do_nothing",
    "M5394": OPS + "test_days_at_and_retention_in_an_exported_makeflags_do_nothing",
    "M5395": OPS + "test_days_at_and_retention_in_an_exported_makeflags_do_nothing",
}
