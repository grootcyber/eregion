"""MTN2 (#2091): the harness counted a run that measured nothing as a catch — pytest's exit 5 (a `-k`
that selects no test, one renamed) or 4 (a path or node not found). At the release gate, whose
`--skip-machine-baseline` leaves out the unmutated run of a machine's file, a mutant whose `-k` no
longer selects anything was counted caught. M1325 counts exit 5 a catch again, M1326 exit 4; M1327
cuts a node on `::` before taking off its parameter's id (scripts/mutant_anchors.py: an id that holds
`::` cuts the name); M1328 says an unmutated run that selected nothing as one that « fails ».
Measured by tests/unit/test_mutant_timeout.py and tests/unit/test_mutant_anchors.py."""
_MT = "tests/unit/test_mutant_timeout.py::"
_MA = "tests/unit/test_mutant_anchors.py::"
_MC = "scripts/mutation_check.py"
MUTANTS = [
    ("M1325", "a run that selected no test (pytest exit 5, a -k that matches none) counted a catch (MTN2)",
     _MC,
     '    5: "no test selected — a -k that matches none, a file without a test (pytest exit 5)",\n',
     ""),
    ("M1326", "a run whose test path or node was not found (pytest exit 4) counted a catch (MTN2)",
     _MC,
     '    4: "a test path or node not found, or an option pytest refused (pytest exit 4)",\n',
     ""),
    ("M1327", "a node cut on `::` before its parameter's id is taken off: an id holding `::` cuts the name (MTN2)",
     "scripts/mutant_anchors.py",
     '    *classes, name = rest.partition("[")[0].split("::")\n',
     '    *classes, name = rest.split("::")\n    name = name.split("[")[0]\n'),
    ("M1328", "an unmutated run that selected no test said as one that fails, its reason lost (MTN2)",
     _MC,
     "            elif isinstance(ran[run][0], str):\n"
     '                print(f"{ran[run][0]} on the UNMUTATED code — fix that first: this shard measured nothing")\n',
     ""),
]
TESTS = {
    "M1325": f"{_MT}test_a_run_that_selected_no_test_is_refused_never_a_catch "
             f"{_MT}test_at_the_gate_a_k_that_selects_nothing_on_a_machine_stops_the_pass",
    "M1326": f"{_MT}test_a_run_that_found_no_target_is_refused_never_a_catch",
    "M1327": f"{_MA}test_a_parameter_s_id_that_holds_a_double_colon_never_cuts_the_name",
    "M1328": f"{_MT}test_an_unmutated_run_that_selected_nothing_says_so_and_stops_the_shard",
}
