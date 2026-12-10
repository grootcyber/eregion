"""NGT2b (#1945): the follow-ups of NGT2's counter-review — the longest batch decides, a red job of no name
expected is unread, the harness never inherits the night's variables, Hypothesis's « Explanation » is no
exception (docs/design/preuves.md, « NGT2 »). M6007–M6011.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
BUDGET = "tests/unit/invariant_budget.py"
NIGHT = "scripts/nightly_invariants.py"
HARNESS = "scripts/mutation_check.py"
TB = "tests/unit/test_invariant_budget.py::"
TN = "tests/unit/test_nightly_invariants.py::"

MUTANTS = [
    ("M6007", "the last batch's time read for the longest: after a slow batch and a quick one, a batch starts that "
     "ends past the budget, the step runs into its bound (NGT2b)", BUDGET,
     "            longest = max(longest, clock() - at)\n",
     "            longest = clock() - at\n"),
    ("M6008", "a red job of no name expected passed over: a machine's job renamed in the workflow, red, and the "
     "night counts green (NGT2b)", NIGHT,
     "        if not JOB_NAME.fullmatch(name):\n            night.unread.append(",
     "        if False:\n            night.unread.append("),
    ("M6009", "the night's slice inherited by the harness's runs: a slice past the first draws its own seed over "
     "the round's, the round no longer replays (NGT2b)", HARNESS,
     "NIGHT_VARS = (\"GLORFINDEL_INVARIANT_SLICE\", ",
     "NIGHT_VARS = ("),
    ("M6010", "Hypothesis's « Explanation » read for an exception: a real red night opens an issue « error / "
     "Explanation » beside its counterexample (NGT2b)", NIGHT,
     "            if NAME.fullmatch(name) and name not in NOT_RAISED:\n",
     "            if NAME.fullmatch(name):\n"),
    ("M6011", "the night's budget inherited by the harness's runs: a mutated machine stops green short of its "
     "sequences, a mutant said survived (NGT2b)", HARNESS,
     "\"GLORFINDEL_INVARIANT_BUDGET_S\", \"GLORFINDEL_INVARIANT_BATCH\")",
     "\"GLORFINDEL_INVARIANT_BATCH\")"),
]
TESTS = {
    "M6007": TB + "test_the_longest_batch_seen_decides_never_the_last",
    "M6008": TN + "test_a_job_of_no_name_expected_that_did_not_succeed_is_unread_by_its_name",
    "M6009": TB + "test_the_harness_runs_its_machines_without_the_night_s_slice_budget_or_batch",
    "M6010": TN + "test_hypothesis_s_explanation_is_no_exception",
    "M6011": TB + "test_the_harness_runs_its_machines_without_the_night_s_slice_budget_or_batch",
}
