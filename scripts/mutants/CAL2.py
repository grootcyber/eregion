"""CAL2 (#2116): the calibration tells a card rewritten after its verdict by its `decided_at`, which the watch moves
with a rewrite of its confidence only (DOS13), never by its `updated_at`, which a note moves too. M4593 (the update
read again: a card noted after its verdict out of the bands), M4594 (an unreadable `decided_at` read in place of it
on `updated_at`: an order not known taken as known), M4595 (a card of before DOS13 read on `decided_at` alone: none
of them counts any more, its rule of before lost)."""
CAL = "glorfindel/calibration.py"
_READ = '        decided = e.get("decided_at") if "decided_at" in e else e.get("updated_at")\n'
_F = "tests/unit/test_observation.py::"
_TESTS = " ".join(_F + t for t in ("test_a_card_noted_after_its_verdict_keeps_the_confidence_judged",
                                    "test_a_card_of_before_dos13_keeps_the_rule_on_its_update",
                                    "test_an_unreadable_decided_at_or_no_verdict_at_never_counts",
                                    "test_a_card_rewritten_then_noted_after_its_verdict_counts_in_the_report"))

MUTANTS = [
    ("M4593", "the calibration reads the card's `updated_at` again: a card noted after its verdict (a refresh, an "
              "identity check, a reading of the door) leaves the bands, though the confidence judged is still its "
              "own — always the same cards, those the watch notes (CAL2)", CAL,
     _READ,
     '        decided = e.get("updated_at")\n'),
    ("M4594", "an unreadable `decided_at` read in place of it on `updated_at`: the order of the decision and the "
              "verdict not known, the card counted all the same (CAL2)", CAL,
     _READ,
     '        decided = e.get("decided_at") if _instant(e.get("decided_at")) else e.get("updated_at")\n'),
    ("M4595", "a card of before DOS13, without `decided_at`, read on it alone: none of them counts any more, the "
              "rule on its `updated_at` lost (CAL2)", CAL,
     _READ,
     '        decided = e.get("decided_at")\n'),
]
TESTS = {m[0]: _TESTS for m in MUTANTS}
