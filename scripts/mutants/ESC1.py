"""ESC1 (#1550): the reader of the console's escaping follows one value at most STEP_BUDGET steps,
then counts it raw: M9387 the budget never enforced (a value followed over and over, the time and the
memory exponential: the release gate's machine killed on 02/12 by M1088), M9388 a value given up on
counted clean (a silence instead of a finding)."""
_E = "scripts/console_escaping.py"
_T = "tests/unit/test_console_escaping.py::"

MUTANTS = [
    ("M9387", "the reader's step budget never enforced: a value followed over and over (ESC1)", _E,
     "        if self._steps > STEP_BUDGET:\n            raise _GaveUp\n",
     "        if False:\n            raise _GaveUp\n"),
    ("M9388", "a value the reader gave up on counted clean: a silence, never a finding (ESC1)", _E,
     '                raws = [(expr, f"more than {STEP_BUDGET} steps to follow it: followed no further, counted raw")]\n',
     "                raws = []\n"),
]

TESTS = {
    "M9387": f"{_T}test_a_value_too_long_to_follow_is_counted_raw_never_silent",
    "M9388": f"{_T}test_a_value_too_long_to_follow_is_counted_raw_never_silent",
}
