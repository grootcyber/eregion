"""CI12 (#899): ci.yml runs Azure's invariant machine alone, apart from the rest of the suite, at the
same budget and with the same database — among four processes it outlasted 8 min on Python 3.12, and
the stack faulthandler wrote then killed its worker (docs/operations.md, « La CI au bon endroit »).
M6236–M6243, with Jonathan's patch of the workflow (the App of the sessions has no Workflows right);
measured by tests/unit/test_workflows.py. M1441, M3588 and M4191 follow the lines they mutate.

CIJ1 (#1923, Jonathan, 09/12): the machine left « lint + tests » for a job of its own, « invariants »
(scripts/mutants/CIJ1-workflow.py). Its step lost its `if` (no step before it in the job may skip it):
M6237–M6239, M6242, M6243 follow the step; M6240 (the machine skipped when the rest is red) is now the
job made to wait for « lint + tests »; M6241 (run after a red lint) had nothing left to mutate — no lint
in the job — and now holds the job's other way to hide a verdict, fail-fast.
"""
CI = ".github/workflows/ci.yml"
_W = "tests/unit/test_workflows.py::"
_ALONE = _W + "test_cij1_azure_s_machine_runs_alone_in_its_own_job_at_the_push_budget"
_REPLAYS = _W + "test_a_push_replays_the_failures_the_night_kept_on_both_machines"
_HANG = _W + "test_a_hang_of_the_ci_tests_says_where_it_waits"
_FOUR = _W + "test_ci10b_the_suite_runs_in_four_processes_from_the_dev_lock"

_NAME = "      - name: Azure's invariant machine (alone, its own job)\n"
_BUDGET = "          GLORFINDEL_INVARIANT_EXAMPLES: ${{ github.event_name == 'pull_request' && '200' || '500' }}\n"
_DB = "          GLORFINDEL_INVARIANT_DB: .hypothesis-invariants\n"
_RUN = "        run: python -m pytest tests/unit/test_invariants.py -q -o faulthandler_timeout=480\n"
_STEP = _NAME + "        env:\n" + _BUDGET + _DB + _RUN
_JOB = "  invariants:\n    name: invariants (py${{ matrix.python-version }})\n"
_BOUND = "    timeout-minutes: 20\n    strategy:\n      fail-fast: false\n"
_BOUND_SAID = "    # twice that, and a hang writes its stack at 8 min (faulthandler, below), before the bound.\n"

MUTANTS = [
    ("M6236", "the suite in four processes runs Azure's machine again: past 8 min on 3.12, the stack written "
     "kills its worker (CI12)", CI,
     "--dist load --ignore=tests/unit/test_invariants.py -o faulthandler_timeout=480\n",
     "--dist load -o faulthandler_timeout=480\n"),
    ("M6237", "Azure's machine left out of the suite and run by no step: a push proves it nowhere (CI12)", CI,
     _STEP, ""),
    ("M6238", "Azure's machine at 500 sequences on each push of a pull request (CI12)", CI,
     _BUDGET + _DB + _RUN, '          GLORFINDEL_INVARIANT_EXAMPLES: "500"\n' + _DB + _RUN),
    ("M6239", "Azure's machine without the night's database: the failures it kept are never replayed on a "
     "push (CI12)", CI, _BUDGET + _DB + _RUN, _BUDGET + _RUN),
    ("M6240", "Azure's machine waits for « lint + tests »: one red test hides the machine's verdict (CI12, "
     "CIJ1)", CI, _JOB, _JOB + "    needs: test\n"),
    ("M6241", "the machine's job fails fast: one Python red cancels the other's verdict (CI12, CIJ1)", CI,
     _BOUND_SAID + _BOUND, _BOUND_SAID + _BOUND.replace("fail-fast: false", "fail-fast: true")),
    ("M6242", "Azure's machine back among four processes, in its own step: its 8 min outlasted again (CI12)",
     CI, _RUN, "        run: python -m pytest tests/unit/test_invariants.py -q -n 4 --dist load "
     "-o faulthandler_timeout=480\n"),
    ("M6243", "Azure's machine hangs without saying where: no stack before the job's bound (CI12)", CI,
     _RUN, "        run: python -m pytest tests/unit/test_invariants.py -q\n"),
]
TESTS = {
    "M6236": f"{_ALONE} {_REPLAYS} {_FOUR}",
    "M6237": f"{_ALONE} {_REPLAYS}",
    "M6238": f"{_ALONE} {_REPLAYS}",
    "M6239": f"{_ALONE} {_REPLAYS}",
    "M6240": _ALONE,
    "M6241": _ALONE,
    "M6242": _ALONE,
    "M6243": f"{_ALONE} {_HANG}",
}
