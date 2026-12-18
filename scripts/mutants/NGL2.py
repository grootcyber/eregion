"""NGL2 (#2073): the night's guard compares each step of the PR's CI with the same step of main's, never a
total — a step that runs pytest without xdist can print a summary of its own and leave in 0, and its gain no
longer covers another step's loss (scripts/night_guard.py; docs/sessions.md, « La garde »). M2324–M2329,
measured by tests/unit/test_night_guard.py.
"""
GUARD = "scripts/night_guard.py"
_T = "tests/unit/test_night_guard.py::"
_GAINS = _T + "test_a_step_that_gains_never_covers_a_step_that_loses"
_MARKED = _T + "test_a_summary_and_a_step_s_mark_printed_never_move_the_suite_s_count_elsewhere"
_ADDED = _T + "test_a_test_added_by_name_shows_in_each_step_that_collects_its_file"
_PAIRED = _T + "test_a_step_that_cannot_be_paired_is_refused"
_CUT = _T + "test_main_s_run_cut_short_is_never_compared"
_ENV = _T + "test_a_step_s_env_never_parts_it_from_main_s"
_HEADERS = _T + "test_a_step_s_command_is_its_script_as_measured_never_its_env"
_UNREAD = _T + "test_a_test_added_where_its_step_s_command_is_not_read_is_refused"
_NOWHERE = _T + "test_a_test_added_in_a_file_no_step_runs_is_refused"

MUTANTS = [
    ("M2324", "a step that names its test files may rise past them: a summary printed in « Provider boundary » "
              "unseen (NGL2)", GUARD,
     '    elif exact and head["collected"] - base["collected"] > added:\n',
     "    elif False:\n"),
    ("M2325", "every step owes every test the diff adds: a test added in the suite's files refuses « Provider "
              "boundary » (NGL2)", GUARD,
     "            added, exact = added_tests(changes, files.collects), files.exact\n",
     "            added, exact = added_tests(changes), files.exact\n"),
    ("M2326", "a step one side alone holds let through: a command changed, or a step whose summary went, never "
              "compared (NGL2)", GUARD,
     '            out.append(f"{said}: a step read on',
     '            continue\n            out.append(f"{said}: a step read on'),
    ("M2327", "a step's command read with its env: a pull request and a push never pair a step, every PR "
              "refused (NGL2)", GUARD,
     "        if found := STEP_SCRIPT.fullmatch(line):\n",
     '        if found := re.fullmatch(r"\\S+ (.*)", line):\n'),
    ("M2328", "a test added where its step's command is not read let through: never tied to the step that runs "
              "it (NGL2)", GUARD,
     "            if added_any:\n                out.append(f\"{said}: its command is not read",
     "            if False:\n                out.append(f\"{said}: its command is not read"),
    ("M2329", "a test added in a file no step runs let through (NGL2)", GUARD,
     "        if nowhere:\n",
     "        if False:\n"),
]

TESTS = {
    "M2324": f"{_GAINS} {_MARKED} {_ADDED}",
    "M2325": _ADDED,
    "M2326": f"{_PAIRED} {_CUT}",
    "M2327": f"{_ENV} {_HEADERS}",
    "M2328": _UNREAD,
    "M2329": _NOWHERE,
}
