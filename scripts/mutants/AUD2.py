"""AUD2 (#1960): a launch that failed — one SYSCALL, an execve or execveat with `success=no` and an
errno, no EXECVE — is read without a card, counted and said in the watch's log (glorfindel/auditd.py,
`_failed_launch`, `said_failed`). M6083 reads a failed SYSCALL beside an EXECVE as a failed launch,
M6084 takes a SYSCALL `success=yes` with a negative exit for one, M6085 takes an exit that is no errno
(0, a positive one), M6086 takes the call on one of its two forms when the other says another call,
M6087 writes a login name that is not safe in the watch's log, M6088 leaves the line out of the log.
Measured by tests/unit/test_auditd.py (the shipped rule run by kql_subset on lines in memory)."""
_T = "tests/unit/test_auditd.py"
A = "glorfindel/auditd.py"
D = "glorfindel/detection_rules.py"

MUTANTS = [
    ("M6083", "a SYSCALL that failed beside an EXECVE read as a failed launch, no card (AUD2)", A,
     "    if not execves and (errno := _failed_launch(syscall)) is not None:\n",
     "    if (errno := _failed_launch(syscall)) is not None:\n"),
    ("M6084", "a SYSCALL success=yes with a negative exit taken for a failed launch (AUD2)", A,
     '    if success != "no" or exit_ is None or',
     "    if exit_ is None or"),
    ("M6085", "an exit that is no errno (0, a positive one) taken for a failed launch (AUD2)", A,
     're.fullmatch(r"-[1-9][0-9]{0,3}", exit_)',
     're.fullmatch(r"-?[0-9]{1,4}", exit_)'),
    ("M6086", "the call read on one of its two forms when the other says another call (AUD2)", A,
     "    if raw is False or named is False or (raw is None and named is None):\n",
     "    if not (raw or named):\n"),
    ("M6087", "a login name that is not safe written in the watch's log (AUD2)", A,
     "if _SAFE_NAME.fullmatch(name) else",
     "if name else"),
    ("M6088", "the pass's failed launches not said in the watch's log (AUD2)", D,
     "            logger.info(\"detection rule '%s': %s\", rule.name, failed)\n",
     "            logger.debug(\"detection rule '%s': %s\", rule.name, failed)\n"),
]

TESTS = {
    "M6083": f"{_T}::test_a_failed_syscall_beside_an_execve_is_a_card",
    "M6084": f"{_T}::test_what_is_not_a_failed_execve_without_execve_stays_a_card",
    "M6085": f"{_T}::test_what_is_not_a_failed_execve_without_execve_stays_a_card",
    "M6086": f"{_T}::test_what_is_not_a_failed_execve_without_execve_stays_a_card",
    "M6087": f"{_T}::test_the_watch_s_log_never_writes_a_name_that_is_not_safe",
    "M6088": f"{_T}::test_the_bench_s_failed_launch_is_read_and_makes_no_card",
}
