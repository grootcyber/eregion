"""NGT2c (#1961), with Jonathan's patch of invariants.yml: a re-run's attempt in the keys of the night's
database (a re-run keeps its run_id, a cache is immutable). M6079; the mutants of the workflow as main ran it
before, M6073-M6078, are in scripts/mutants/NGT2c.py.
"""
NIGHT = ".github/workflows/invariants.yml"
_W = "tests/unit/test_workflows.py::"
_RERUN = _W + "test_a_re_run_saves_under_its_own_attempt_and_merges_this_run_s_slices"
_MERGES = _W + "test_the_night_merges_both_slices_databases_and_loses_neither"

MUTANTS = [
    ("M6079", "a slice saves without its attempt: a re-run's save hits the first attempt's key, immutable, and "
     "its counterexamples are lost (NGT2c)", NIGHT,
     "          key: invariants-db-slice-${{ matrix.slice }}-${{ github.run_id }}-${{ github.run_attempt }}\n",
     "          key: invariants-db-slice-${{ matrix.slice }}-${{ github.run_id }}\n"),
]
TESTS = {
    "M6079": f"{_RERUN} {_MERGES}",
}
