"""NGT2 (#1941): the night of the invariants in two bounded slices — a machine's time budget, its count, a seed
per slice, both slices read for the issues (docs/design/preuves.md, « NGT2 »). M6002–M6006.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
BUDGET = "tests/unit/invariant_budget.py"
SEED = "tests/unit/hypothesis_seed.py"
NIGHT = "scripts/nightly_invariants.py"
TB = "tests/unit/test_invariant_budget.py::"
TS = "tests/unit/test_hypothesis_seed.py::"
TN = "tests/unit/test_nightly_invariants.py::"

MUTANTS = [
    ("M6002", "the budget ignored: the machine plays its EXAMPLES in one run whatever the budget, and the night's "
     "step runs into its timeout-minutes, cut red, its count lost (NGT2)", BUDGET,
     "    limit = budget(env)\n    if limit is None:\n",
     "    limit = budget(env)\n    if limit is None or limit:\n"),
    ("M6003", "the stop at the budget counted as a failure: a night that played what its time allowed turns red "
     "without a counterexample (NGT2)", BUDGET,
     "                count.reached = True\n                break\n",
     "                count.reached = True\n                raise AssertionError(\"budget reached\")\n"),
    ("M6004", "the count says the sequences asked for those played: a slice stopped at 1 000 of 5 000 says "
     "5000/5000 (NGT2)", BUDGET,
     "f\"{self.where()}: {self.played}/{self.asked} sequences, \"",
     "f\"{self.where()}: {self.asked}/{self.asked} sequences, \""),
    ("M6005", "a seed given to the night plays in both slices: the two jobs play the same sequences twice, half "
     "the night lost (NGT2)", SEED,
     "            if _other_slice(env) and (env.get(DRAWN_VAR) or \"\").strip() != raw:\n                return DRAW\n",
     ""),
    ("M6006", "the issues job reads only the first slice of Linux: a counterexample of the second opens no issue "
     "(NGT2)", NIGHT,
     "(?:, slice (\\d{1,2}))?\\)\")",
     "(?:, slice (1))?\\)\")"),
]
TESTS = {
    "M6002": TB + "test_a_short_budget_stops_the_machine_green_and_says_what_it_played",
    "M6003": TB + "test_a_short_budget_stops_the_machine_green_and_says_what_it_played",
    "M6004": TB + "test_a_short_budget_stops_the_machine_green_and_says_what_it_played",
    "M6005": TS + "test_a_seed_given_to_the_night_replays_one_slice_and_the_other_draws_its_own",
    "M6006": TN + "test_both_slices_are_read_each_its_invariant_its_issue",
}
