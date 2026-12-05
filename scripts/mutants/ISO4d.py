"""ISO4d (#1635, after ISO4c): the uncovered card's mark keeps its doubt sorted, as the NICs beside it — the
same rules read before the pair in another order are the same doubt, never said again. M9877 takes the sort
back: the doubt kept in the NSG's order, a reordered listing says the card again with nothing changed. Measured
by tests/unit/test_reassert.py."""
REASSERT = "glorfindel/reassert.py"

MUTANTS = [
    ("M9877", "the uncovered card's doubt kept in the NSG's order, not sorted: the same rules read in another order "
              "say the card again with nothing changed (ISO4d)", REASSERT,
     "        uncovered, doubt = list(nics), sorted(str(n) for n in verification.get(\"precedence_unknown\") or [])\n",
     "        uncovered, doubt = list(nics), [str(n) for n in verification.get(\"precedence_unknown\") or []]\n"),
]
TESTS = {"M9877": "tests/unit/test_reassert.py -k uncovered_card"}
