"""NGL1 (#2071): the night's guard reads each CI job's log through GitHub's API (`gh run view --log` gave
0 byte, code 0, on the night's host), cuts it into its steps on the API's marks, and says an empty log
(scripts/night_guard.py; docs/sessions.md, « La garde »). M2313–M2316, measured by
tests/unit/test_night_guard.py; M2317 after the review (a log without a step's mark refused).
"""
GUARD = "scripts/night_guard.py"
_T = "tests/unit/test_night_guard.py::"
_PATH = _T + "test_a_job_s_log_is_read_through_the_api_at_its_path_without_repo"
_REAL = _T + "test_the_api_s_format_measured_on_a_real_log_is_read"
_EMPTY = _T + "test_an_empty_log_or_a_call_that_fails_is_a_refusal_that_says_so"
_MARK = _T + "test_a_step_mark_a_test_prints_never_puts_its_count_in_place"
_OWN = _T + "test_a_summary_line_a_test_prints_in_its_step_is_never_the_one_read"
_UNMARKED = _T + "test_a_log_without_a_step_s_mark_is_a_refusal_that_says_so"

MUTANTS = [
    ("M2313", "the API's call given --repo, which gh api refuses: no job's log ever read (NGL1)", GUARD,
     '            log = api(["api", f"repos/{slug}/actions/jobs/{j[\'databaseId\']}/logs"])\n',
     '            log = gh(["api", f"repos/{slug}/actions/jobs/{j[\'databaseId\']}/logs"])\n'),
    ("M2314", "the log asked of the run, not of the job: every job reads the same (NGL1)", GUARD,
     '            log = api(["api", f"repos/{slug}/actions/jobs/{j[\'databaseId\']}/logs"])\n',
     '            log = api(["api", f"repos/{slug}/actions/runs/{run_id}/logs"])\n'),
    ("M2315", "a job's log never cut into its steps: one summary line read for the whole job (NGL1)", GUARD,
     "        if STEP_START.match(line):\n",
     "        if False:\n"),
    ("M2316", "an empty log kept: refused as a summary line not read, never said empty (NGL1)", GUARD,
     "        if not log.removeprefix(BOM).strip():\n",
     "        if False:\n"),
    ("M2317", "a log without any step's mark compared as one step: the API's marks gone, unheard (NGL1)", GUARD,
     "        if len(job_steps(log)) < 2:",
     "        if False:"),
]

TESTS = {
    "M2313": f"{_PATH} {_EMPTY}",
    "M2314": f"{_PATH} {_REAL}",
    "M2315": f"{_REAL} {_MARK} {_OWN}",
    "M2316": _EMPTY,
    "M2317": _UNMARKED,
}
