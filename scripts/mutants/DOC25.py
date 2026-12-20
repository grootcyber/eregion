"""DOC25 (#2114): the follow-ups of the reviews of INV15, CHN1, CPW1, DOS13, N1219a, INV16, INV17, MTN4, NGT3,
N1220a and N1220c. Three guards held by a test, the rest is documentation.

M4518: a NIC under our altered quarantine, its subnet unreadable (not read whole), claims its pair gone all the
same — the guard of N1220c's branch (`providers/azure/verify.py`) taken off; the test of `verify` gained that case.
M1754: the same guard on the branch « not found » (INV17): no test caught it (an unreadable NIC beside was always
one whose listing failed, and `_recorded_gone` claims nothing on a listing it cannot read); a NIC whose own NSG
is read but whose subnet is not now says it.
M4519: NoMeasure built with `said` alone in its args (scripts/mutation_check.py) — copied or pickled across a
process pool, rebuilt as `cls(*args)`, it would raise a TypeError and lose its `why` (latent: the harness's pool
is threads, nothing copies it today).
All three of the lot's ids (M4518, M4519, M1754)."""
_VERIFY = "glorfindel/providers/azure/verify.py"
_MC = "scripts/mutation_check.py"

MUTANTS = [
    ("M4518", "A NIC under our altered quarantine, its subnet unreadable, claims its pair gone (DOC25)", _VERIFY,
     "                uncovered.append(t0[\"nic_short\"])\n                bare += [] if unknown else [t0]\n"
     "            else:\n",
     "                uncovered.append(t0[\"nic_short\"])\n                bare += [t0]\n            else:\n"),
    ("M1754", "A NIC not found, its subnet unreadable, claims its pair gone beside an uncovered one (DOC25)", _VERIFY,
     "                halves += [f for f in half if f not in halves] if not unknown else []\n"
     "                bare += [] if unknown else [t0]\n",
     "                halves += [f for f in half if f not in halves] if not unknown else []\n"
     "                bare += [t0]\n"),
    ("M4519", "NoMeasure keeps said alone in its args: a copy or a pickle raises, its why lost (DOC25)", _MC,
     "        super().__init__(said, why)\n",
     "        super().__init__(said)\n"),
]

TESTS = {
    "M4518": "tests/unit/test_glorfindel.py::test_a_pair_in_our_altered_quarantine_says_its_rules_gone",
    "M1754": "tests/unit/test_glorfindel.py::test_an_uncovered_nic_beside_an_unreadable_one_says_only_its_own_rules_gone",
    "M4519": "tests/unit/test_mutant_timeout.py::test_a_no_measure_copied_or_pickled_keeps_its_why_and_its_text",
}
