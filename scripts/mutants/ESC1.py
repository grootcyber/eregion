"""ESC1 (#1550): the reader of the console's escaping follows one value at most STEP_BUDGET steps,
then counts it raw: M9387 the budget never enforced (a value followed over and over, the time and the
memory exponential: the release gate's machine killed on 02/12 by M1088), M9388 a value given up on
counted clean (a silence instead of a finding), M9389 the steps counted over the whole page, never
again for each value (review r1)."""
_E = "scripts/console_escaping.py"
_T = "tests/unit/test_console_escaping.py::"

MUTANTS = [
    ("M9387", "the reader's step budget never enforced: a value followed over and over (ESC1)", _E,
     "        if self._steps > STEP_BUDGET:\n            raise _GaveUp\n",
     "        if False:\n            raise _GaveUp\n"),
    ("M9388", "a value the reader gave up on counted clean: a silence, never a finding (ESC1)", _E,
     '                raws = [(expr, f"more than {STEP_BUDGET} steps to follow it: followed no further, counted raw")]\n',
     "                raws = []\n"),
    ("M9389", "the reader's steps counted over the whole page, never again for each value (ESC1, review r1)", _E,
     "            self._steps = 0\n            try:\n", "            try:\n"),
]

TESTS = {
    "M9387": f"{_T}test_a_value_too_long_to_follow_is_counted_raw_never_silent",
    "M9388": f"{_T}test_a_value_too_long_to_follow_is_counted_raw_never_silent",
    "M9389": f"{_T}test_the_budget_is_per_value_never_for_the_whole_page",
}
