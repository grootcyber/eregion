"""CIJ1 (#1923, Jonathan, 09/12): Azure's invariant machine in a job of its own, « invariants (py…) »,
required as « lint + tests » is. Imladris's CD holds a release on its two checks (REQUIRED_CHECKS); the
night's guard reads that job with the « lint + tests » of its Python, its tests summed with theirs, the
mutants' count in « lint + tests » alone. M8638–M8641; ci.yml's own, M8642–M8647, came with Jonathan's
patch (docs/patches/CIJ1-invariants-job.patch, applied, then removed from the tree;
scripts/mutants/CIJ1-workflow.py). M8640 follows the line it mutates since NGL1 (#2071), M8639 since NGL2
(#2073: the steps paired, never summed).
"""
CD = "infra/glorfindel-host/cd/eregion_cd.py"
GUARD = "scripts/night_guard.py"
_CD = "tests/unit/test_host_cd.py::"
_NG = "tests/unit/test_night_guard.py::"
_READ = _NG + "test_the_invariants_job_is_read_with_the_lint_and_tests_of_its_python"
_LOST = _NG + "test_a_test_out_of_the_invariants_job_is_refused"
_MISSING = _NG + "test_an_invariants_job_missing_or_unread_on_one_side_is_refused"
_MUTANTS = _NG + "test_the_mutants_are_counted_in_lint_and_tests_alone"

MUTANTS = [
    ("M8638", "an « invariants » check left out of the CD's list: a release without the machine's job, or "
     "with it red, deployed (CIJ1)", CD,
     '                   "image (annatar)", "image (glorfindel)", "invariants (py3.11)", "invariants (py3.12)")\n',
     '                   "image (annatar)", "image (glorfindel)", "invariants (py3.11)")\n'),
    ("M8639", "the night's guard reads the « invariants » job but never sums its tests: a run after CIJ1 "
     "is a step short, a test lost there unseen (CIJ1)", GUARD,
     "    return counts + extra\n",
     "    return counts\n"),
    ("M8640", "the night's guard never fetches the « invariants » job's log: the machine's tests out of its "
     "count (CIJ1)", GUARD,
     "        if name not in CI_JOBS and name not in MACHINE_JOBS.values():\n",
     "        if name not in CI_JOBS:\n"),
    ("M8641", "the night's guard asks the mutants' count of the « invariants » job too, which never runs "
     "mutant_anchors.py: every PR after CIJ1 refused (CIJ1)", GUARD,
     "        out += compare_mutants(job, mutant_counts(bases[job]), mutant_counts(heads[job]))\n",
     "        out += compare_mutants(job, mutant_counts(bases[job]), mutant_counts(heads[job]))\n"
     "        if machine in heads or machine in bases:\n"
     "            out += compare_mutants(machine, mutant_counts(bases.get(machine, \"\")),\n"
     "                                   mutant_counts(heads.get(machine, \"\")))\n"),
]
TESTS = {
    "M8638": f"{_CD}test_the_required_checks_are_the_ones_docs_sessions_lists "
             f"{_CD}test_a_release_without_the_invariants_jobs_waits_an_hour_then_is_refused",
    "M8639": f"{_READ} {_LOST}",
    "M8640": f"{_READ} {_LOST} {_MISSING}",
    "M8641": f"{_READ} {_MUTANTS}",
}
