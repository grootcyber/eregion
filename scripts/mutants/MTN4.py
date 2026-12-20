"""MTN4 (#2109): the follow-ups of MTN2 and MTN3 in the mutation harness. races() read a node's name
cut on `::` before its parameter's id was taken off: `test_p[a::b]` read `b]`, a racing test taken
for one that never races (one round). An unmutated run that measured nothing said « — no measure,
never a catch », a mutant's words: it says pytest's motif alone. stdout and stderr were read glued:
a « not found » on stderr, after a stdout without a last line's end, was no longer read at its
line's start. M4855 cuts on `::` first again; M4856 gives the motif back its tail everywhere (narrow,
the shard, the night); M4857 gives it back to the shard's unmutated run; M4858 glues stdout and
stderr again. Measured by tests/unit/test_mutation_shards.py, tests/unit/test_mutant_timeout.py and
tests/unit/test_mutation_night.py."""
_MT = "tests/unit/test_mutant_timeout.py::"
_MS = "tests/unit/test_mutation_shards.py::"
_MN = "tests/unit/test_mutation_night.py::"
_MC = "scripts/mutation_check.py"
MUTANTS = [
    ("M4855", "a node cut on `::` before its parameter's id is taken off: a racing test read as one that never races (MTN4)",
     _MC,
     '        name = rest.partition("[")[0].split("::")[-1]\n',
     '        name = rest.split("::")[-1].split("[")[0] if rest else ""\n'),
    ("M4856", "what an unmutated run that measured nothing found said with a mutant's « never a catch » (MTN4)",
     _MC,
     '    return f"{target}: {why}"\n',
     '    return f"{target}: {why} — no measure, never a catch"\n'),
    ("M4857", "the shard's unmutated run that measured nothing said with the mutant's words, not its motif (MTN4)",
     _MC,
     "                failed = refused.why ",
     "                failed = str(refused).splitlines()[0] "),
    ("M4858", "stdout and stderr glued: a « not found » on stderr no longer read at its line's start (MTN4)",
     _MC,
     "    return f\"{proc.stdout or ''}\\n{proc.stderr or ''}\"\n",
     "    return f\"{proc.stdout or ''}{proc.stderr or ''}\"\n"),
]
TESTS = {
    "M4855": f"{_MS}test_a_parameter_s_id_that_holds_a_double_colon_never_cuts_the_racing_test_s_name",
    "M4856": f"{_MT}test_an_unmutated_run_that_selected_nothing_says_so_and_stops_the_shard "
             f"{_MT}test_narrow_says_what_pytest_found_on_the_unmutated_code "
             f"{_MN}test_a_part_that_collects_no_test_is_no_catch",
    "M4857": f"{_MT}test_an_unmutated_run_that_selected_nothing_says_so_and_stops_the_shard",
    "M4858": f"{_MT}test_stdout_and_stderr_are_read_each_on_its_own_lines",
}
