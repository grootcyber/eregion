"""DOS12b (#2074): `hypothesis_verdict.hypotheses_of` reads a card's hypotheses only from a list — a line written by
hand (`5`, `true`) no longer raises in `escalations.to_judge`, which would take TO JUDGE down for every card. Each
mutant takes the bound back: no bound, the line read as before (M2330); a bound on emptiness, not on the type — a
number or `true` still iterated (M2331). Measured by tests/unit/test_observation.py."""
HV = "glorfindel/hypothesis_verdict.py"
_O = "tests/unit/test_observation.py::"
_GUARD = "    if not isinstance(hyps, list):\n"

MUTANTS = [
    ("M2330", "A card's hypotheses read whatever their type: a hand-written 5 takes TO JUDGE down (DOS12b)", HV,
     _GUARD, "    if False:\n"),
    ("M2331", "A card's hypotheses bounded on emptiness, not on the type: 5 or true still iterated (DOS12b)", HV,
     _GUARD, "    if not hyps:\n"),
]
TESTS = {
    "M2330": _O + "test_to_judge_lists_a_card_whose_hypotheses_are_not_a_list_without_raising",
    "M2331": _O + "test_to_judge_lists_a_card_whose_hypotheses_are_not_a_list_without_raising",
}
