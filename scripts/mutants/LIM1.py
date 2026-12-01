"""LIM1 (#1426; the 0.7.1 on Imladris: the console said « limit unknown » until the watch's first call): the model
budget's count written at the watch's start, with the bounds in force — only a count read well or a first start,
never one that does not read (the breaker never reopened by a start), never in dry-run. Each mutant takes a piece
back: nothing written at the start (M8973), a count that does not read written all the same (M8974). M8973–M8974,
measured by tests/unit/test_model_budget.py."""
MB = "glorfindel/model_budget.py"
_T = "tests/unit/test_model_budget.py::"

MUTANTS = [
    ("M8973", "the count of a watch of before written again only at its first call: « limit unknown » meanwhile (LIM1)", MB,
     "        if self._read_well and not self.dry_run:\n", "        if False:\n"),
    ("M8974", "a count that does not read written at the start: from zero, the breaker reopened (LIM1)", MB,
     "        self._read_well = not lost              # LIM1: read as it was written, or a day of before\n",
     "        self._read_well = True\n"),
]
TESTS = {
    "M8973": f"{_T}test_a_count_without_its_bounds_is_written_with_them_at_the_start",
    "M8974": f"{_T}test_a_count_that_does_not_read_is_never_written_at_the_start",
}
