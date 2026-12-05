"""HDT1 (#1654): what git fetch leaves running never holds deploy.sh's lock — the fetch gets no copy of its
descriptor, the script holds the lock throughout. M9925-M9926, measured by tests/unit/test_host_deploy.py.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
DEPLOY = "infra/glorfindel-host/deploy.sh"
_D = "tests/unit/test_host_deploy.py::"

MUTANTS = [
    ("M9925", "git fetch inherits the lock's descriptor again: its maintenance left running detached holds the "
     "lock after deploy.sh exits, the next deployment refused « in progress » with none running (HDT1)", DEPLOY,
     "  if ! git fetch -q --tags --force origin 9>&-; then\n",
     "  if ! git fetch -q --tags --force origin; then\n"),
    ("M9926", "the lock let go before the fetch instead of withheld from it: a second deployment runs alongside "
     "from the fetch on (HDT1)", DEPLOY,
     "  if ! git fetch -q --tags --force origin 9>&-; then\n",
     "  exec 9>&-\n  if ! git fetch -q --tags --force origin; then\n"),
]
TESTS = {
    "M9925": _D + "test_what_the_fetch_leaves_running_never_holds_the_lock",
    "M9926": _D + "test_what_the_fetch_leaves_running_never_holds_the_lock",
}
