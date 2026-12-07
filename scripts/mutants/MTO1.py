"""MTO1 (#1790): a mutant that hangs no longer cuts a whole shard of the gate — each test run of a copy
bounded, killed whole past it (M1867, M1868); and no line the harness prints holds `##[`, which the
GitHub runner reads anywhere in a line (M1869); a HUNG mutant red in the total that holds a shard's
--json (M1870). Seen by tests/unit/test_mutant_timeout.py.
"""
HARNESS = "scripts/mutation_check.py"
_T = "tests/unit/test_mutant_timeout.py::"

MUTANTS = [
    ("M1867", "a test run of a mutant without its bound: a hang waits for the shard's job to be cancelled (MTO1)",
     HARNESS,
     "        out, err = proc.communicate(timeout=timeout)\n",
     "        out, err = proc.communicate()\n"),
    ("M1868", "past the bound, pytest alone killed: a process it started outlives the run (MTO1)", HARNESS,
     "        os.killpg(proc.pid, sig)\n",
     "        os.kill(proc.pid, sig)\n"),
    ("M1869", "a line printed as is: a title holding a runner command swallowed by the runner (MTO1, M3510's)",
     HARNESS,
     "    return text.replace(RUNNER_COMMAND, RUNNER_COMMAND_SAID)\n",
     "    return text\n"),
    ("M1870", "a HUNG mutant no problem of the total: a shard's hang, written and exiting 0, passes the gate (MTO1)",
     HARNESS,
     "    problems += hung(mutant_rows, examples, rounds, seed_of)          # MTO1: neither caught nor survived\n",
     "    hung(mutant_rows, examples, rounds, seed_of)          # MTO1: neither caught nor survived\n"),
]
TESTS = {
    "M1867": f"{_T}test_a_run_past_its_bound_is_killed_whole_and_leaves_no_process",
    "M1868": f"{_T}test_a_run_past_its_bound_is_killed_whole_and_leaves_no_process",
    "M1869": f"{_T}test_no_line_printed_holds_a_runner_command {_T}test_neutral_breaks_each_runner_command",
    "M1870": f"{_T}test_a_shard_writes_hung_and_its_total_is_red",
}
