"""CIJ1 (#1923, Jonathan, 09/12): Azure's invariant machine in a job of its own, « invariants (py…) »,
beside « lint + tests » and required as it is (the rule of main, Imladris's CD, the night's guard): on
09/12 the suite took 22:50 on Python 3.12 and the machine, its last step, was cut by their shared 30 min.
M8642–M8647, with Jonathan's patch of ci.yml (docs/patches/CIJ1-invariants-job.patch, applied, then removed
from the tree: the App of the sessions has no Workflows right); measured by tests/unit/test_workflows.py. The CD's and the guard's
mutants, M8638–M8641, are in scripts/mutants/CIJ1.py.
"""
CI = ".github/workflows/ci.yml"
_W = "tests/unit/test_workflows.py::"
_ALONE = _W + "test_cij1_azure_s_machine_runs_alone_in_its_own_job_at_the_push_budget"
_REPLAYS = _W + "test_a_push_replays_the_failures_the_night_kept_on_both_machines"
_NIGHT = _W + "test_the_night_of_ci_yml_is_macos_s_alone"
_BOUNDED = _W + "test_the_jobs_that_run_the_invariants_are_bounded"
_REQUIRED = _W + "test_the_required_checks_run_on_every_pull_request_and_macos_is_not_one"

_RESTORE = ("      # The failing sequences the nightly run found are replayed first, until fixed. Restore\n"
            "      # only: the nightly run owns them.\n"
            "      - uses: actions/cache/restore@v5\n"
            "        with:\n"
            "          path: .hypothesis-invariants\n"
            "          key: invariants-db-\n"
            "          restore-keys: invariants-db-\n\n")
_SCHEDULE = ("    # The night is macOS's, and invariants.yml's 10 000 sequences: as « lint + tests ».\n"
             "    if: ${{ github.event_name != 'schedule' }}\n")
_BOUND = ("    # twice that, and a hang writes its stack at 8 min (faulthandler, below), before the bound.\n"
          "    timeout-minutes: 20\n")
_TESTS_RUN = ("        run: python -m pytest tests/ -q -n 4 --dist load --ignore=tests/unit/test_invariants.py "
              "-o faulthandler_timeout=480\n")
_BACK = ("\n      - name: Azure's invariant machine (alone, after the rest)\n"
         "        env:\n"
         "          GLORFINDEL_INVARIANT_EXAMPLES: ${{ github.event_name == 'pull_request' && '200' || '500' }}\n"
         "          GLORFINDEL_INVARIANT_DB: .hypothesis-invariants\n"
         "        run: python -m pytest tests/unit/test_invariants.py -q -o faulthandler_timeout=480\n")
_NAME = "    name: invariants (py${{ matrix.python-version }})\n"

MUTANTS = [
    ("M8642", "the machine's job without the night's database: the failures it kept are never replayed "
     "(CIJ1)", CI, _RESTORE, ""),
    ("M8643", "the machine's job runs at night too, beside invariants.yml's 10 000 sequences: a red on "
     "main's commit for nothing (CIJ1)", CI, _SCHEDULE, _SCHEDULE.split("\n", 1)[0] + "\n"),
    ("M8644", "the machine's job without a bound: a hang runs six hours (CIJ1, U3F)", CI,
     _BOUND, _BOUND.split("\n", 1)[0] + "\n"),
    ("M8645", "the machine still a step of « lint + tests » too: run twice, and their 30 min shared again "
     "(CIJ1)", CI, _TESTS_RUN, _TESTS_RUN + _BACK),
    ("M8646", "the machine's job renamed: the check the rule of main and the CD wait for never comes "
     "(CIJ1)", CI, _NAME, "    name: invariants (${{ matrix.python-version }})\n"),
    ("M8647", "the machine's job bounded under its 8 min: a hang is cut before it says where it waits "
     "(CIJ1)", CI, _BOUND, _BOUND.replace("timeout-minutes: 20", "timeout-minutes: 5")),
]
TESTS = {
    "M8642": f"{_ALONE} {_REPLAYS}",
    "M8643": f"{_ALONE} {_NIGHT}",
    "M8644": f"{_ALONE} {_BOUNDED}",
    "M8645": f"{_ALONE} {_REPLAYS}",
    "M8646": f"{_ALONE} {_REQUIRED}",
    "M8647": _ALONE,
}
