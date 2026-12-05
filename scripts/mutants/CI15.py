"""CI15 (#1732): allow terminal escapes when fetching logs and strip them before judging."""
SCRIPT = "scripts/nightly_invariants.py"
_T = "tests/unit/test_nightly_invariants.py::"

MUTANTS = [
    ("M410", "request the log without allowing terminal escape sequences (CI15)", SCRIPT,
     '        log = gh(["api", path, flag])\n',
     '        log = gh(["api", path])\n'),
    ("M411", "judge the log with its terminal controls still present (CI15)", SCRIPT,
     "    return _strip_terminal(log)\n",
     "    return log\n"),
]

TESTS = {
    "M410": f"{_T}test_runner_requires_the_escape_sequences_flag",
    "M411": f"{_T}test_colored_log_matches_plain_reds_and_writes_neutral_text",
}
