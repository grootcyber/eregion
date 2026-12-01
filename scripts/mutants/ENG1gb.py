"""ENG1gb (#1449): a link refusal given in French or English counts as the same diagnostic."""

MUTANTS = [
    ("M9023", "a link refusal is logged twice when its wording changes language",
     "eregion_console/runs_reader.py",
     "    reason = channel_reader.SYMLINK_REFUSAL if why == _LEGACY_LINK else why\n",
     "    reason = why\n"),
]

TESTS = {
    "M9023": "tests/unit/test_console_exercises.py::test_console_deduplicates_link_refusals_in_either_language",
}
