"""INV10 (#1861): an isolation's drift episode narrowed as a block's (L1Q) — what its card said gone or unread,
then what still holds of it pass after pass: a NIC held back, then gone again, is worse and said again (L1).
M5588–M5590 and M5597, measured by tests/unit/test_reassert.py and the 0.8.2 gate's sequence frozen in
tests/unit/test_invariant_regressions.py."""
CARDS = "glorfindel/reassert_cards.py"
RA = "glorfindel/reassert.py"

MUTANTS = [
    ("M5588", "an isolation's episode never narrowed: a NIC held back, then gone again, reads « no worse than its "
              "card » and goes unsaid (L1, INV10)", CARDS,
     "    _NARROWED[k] = said & (gone | {str(x) for x in v.get(\"unreadable_nics\") or []})\n",
     "    pass\n"),
    ("M5589", "the isolation's « already said » read on the mark and the card alone, never on what got worse: the "
              "0.8.2 gate's L1 (INV10)", RA,
     "        if not iso_worse(ref or vm, verification):\n",
     "        if True:\n"),
    ("M5590", "the human_only card's baseline not recorded: the episode has nothing to narrow, a NIC gone again "
              "after its return unsaid (L1, INV10)", RA,
     "        iso_said(ref or vm, verification)        # what this card said gone: a later worse is said (INV10)\n",
     "        pass\n"),
    ("M5597", "a put-back that failed or held in part not recorded: the episode has nothing to narrow, a NIC "
              "held back since, then gone again, unsaid (L1, INV10)", RA,
     "        iso_said(ref or vm, after if outcome == \"partial\" else verification)     # what it said (INV10)\n",
     "        pass\n"),
]
_T = "tests/unit/test_reassert.py tests/unit/test_invariant_regressions.py::test_inv10_an_isolation_half_back_then_gone_again_is_said_again"
TESTS = {m[0]: _T for m in MUTANTS}
