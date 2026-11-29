"""NGT1 (#1310; Jonathan's decision of 29/11: « Oui, dans la 0.7 »): a counterexample of the nightly invariants
opens its issue, one per invariant and class, a later night commenting the open one; the week's reds counted
by class, a cut apart from a counterexample; nothing written in a dry run, nothing of the log's free text
written (scripts/nightly_invariants.py). M8402–M8405; after the review of 3b8111be, M8420–M8422: an exception
beside an invariant, an answer of another shape, a call that failed. Measured by tests/unit/test_nightly_invariants.py.
"""
SCRIPT = "scripts/nightly_invariants.py"
_T = "tests/unit/test_nightly_invariants.py::"

MUTANTS = [
    ("M8402", "the open issue never found: a later night opens one more issue for the same invariant and class "
              "(NGT1)", SCRIPT,
     "        if (name, klass) in issues:\n",
     "        if False:\n"),
    ("M8403", "a step cut by its bound read as another red: the week no longer tells a cut from a crash, as the "
              "nights of 18 to 20/11 (NGT1)", SCRIPT,
     '        klass = "timeout" if cut or any(CUT.search(line) for line in lines) else "other"\n',
     '        klass = "other"\n'),
    ("M8404", "a dry run that writes: a dispatch opens and comments issues (NGT1)", SCRIPT,
     "        if dry_run:\n",
     "        if False:\n"),
    ("M8405", "a text written without its check: an address the log held reaches the issue (NGT1)", SCRIPT,
     '        bad = neutral(f"{target}\\n{text}")\n',
     "        bad = []\n"),
]

# The review of 3b8111be (« changes »).
MUTANTS += [
    ("M8420", "beside an invariant, the step's other exception lost: a group's KeyError, another test of the file "
              "that crashed, said nowhere (NGT1)", SCRIPT,
     '    reds += [Red("error", n, machine, system, seed, examples) for n in raised if n not in WRAPPERS]\n',
     ""),
    ("M8421", "an answer of GitHub that is no object read as one: a list where the run is expected crashes the "
              "script instead of saying its shape (NGT1)", SCRIPT,
     "    if not isinstance(value, dict):\n",
     "    if False:\n"),
    ("M8422", "a job's log not read said of another shape: a call to GitHub that failed exits 1, not 2 (NGT1)",
     SCRIPT,
     "            night.gh_failed = True\n",
     ""),
]

TESTS = {
    "M8402": f"{_T}test_a_later_night_comments_the_open_issue_and_opens_none",
    "M8403": f"{_T}test_the_week_counts_the_nights_reds_by_class",
    "M8404": f"{_T}test_a_dry_run_reads_github_and_writes_nothing_there",
    "M8405": f"{_T}test_a_text_that_is_not_neutral_is_never_written",
    "M8420": f"{_T}test_an_exception_beside_an_invariant_is_an_error_of_the_machine_too",
    "M8421": f"{_T}test_json_wants_an_object",
    "M8422": f"{_T}test_an_answer_of_another_shape_is_not_a_call_that_failed",
}
