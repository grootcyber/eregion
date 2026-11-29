"""NGT1 (#1310; Jonathan's decision of 29/11: « Oui, dans la 0.7 »): a counterexample of the nightly invariants
opens its issue, one per invariant and class, a later night commenting the open one; the week's reds counted
by class, a cut apart from a counterexample; nothing written in a dry run, nothing of the log's free text
written (scripts/nightly_invariants.py). M8402–M8405, measured by tests/unit/test_nightly_invariants.py.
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

TESTS = {
    "M8402": f"{_T}test_a_later_night_comments_the_open_issue_and_opens_none",
    "M8403": f"{_T}test_the_week_counts_the_nights_reds_by_class",
    "M8404": f"{_T}test_a_dry_run_reads_github_and_writes_nothing_there",
    "M8405": f"{_T}test_a_text_that_is_not_neutral_is_never_written",
}
