"""ISO12b (#1830, Q16 A, 07/12): the perimeter pair bypassed for sure under a block whose check concludes nothing for
the VM (`verified: None`) — said by one sentence more on the « unverified » card (docs/design/registre-isolation.md
R-B18, docs/design/reaffirmation.md). Each mutant takes back a piece of it: M2550 never hands the verification to the
card (the fact said nowhere, as before ISO12b); M2551 keeps a waiting card's text when only the perimeter changed
(the sentence never added nor taken off while the error is the same); M2552 says a « may be » (an allow by tag
before the pair, `perimeter_maybe_shadowed_by`) as the certainty. Measured by tests/unit/test_perimeter_said_true.py
(ISO12b)."""
_REASSERT = "glorfindel/reassert.py"
_CARDS = "glorfindel/reassert_cards.py"
_T = "tests/unit/test_perimeter_said_true.py::"

MUTANTS = [
    ("M2550", "a block's check inconclusive for the VM: its verification never handed to the « unverified » card, "
              "the perimeter bypassed for sure said nowhere (ISO12b, Q16 A)",
     _REASSERT, "                       verification=verification)      # its perimeter bypassed for sure, said on it "
                "(ISO12b)\n",
     "                       )\n"),
    ("M2551", "a waiting « unverified » card refreshed on its error alone: the perimeter bypassed since, or held "
              "again, never said on it (ISO12b)",
     _CARDS, '        elif (waiting.get("unverified_perimeter") or "") != perimeter:     # the perimeter alone came or '
             'went (ISO12b)\n',
     "        elif False:\n"),
    ("M2552", "a perimeter pair maybe bypassed (an allow by tag before it) said bypassed for sure on the "
              "« unverified » card (ISO12b, A0)",
     _CARDS, '    if not any(isinstance(f, dict) for f in verification.get("perimeter_bypassed") or []):\n',
     '    if not any(isinstance(f, dict) for f in verification.get("perimeter_bypassed")\n'
     '               or verification.get("perimeter_maybe_shadowed_by") or []):\n'),
]
TESTS = {
    "M2550": f"{_T}test_the_perimeter_bypassed_under_an_unverified_vm_is_said_on_its_card "
             f"{_T}test_the_perimeter_bypassed_is_said_on_a_new_unverified_card",
    "M2551": f"{_T}test_the_perimeter_bypassed_under_an_unverified_vm_is_said_on_its_card",
    "M2552": f"{_T}test_a_perimeter_held_or_maybe_bypassed_adds_nothing_to_the_unverified_card",
}
