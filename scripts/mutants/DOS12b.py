"""DOS12b (#2074): `hypothesis_verdict.hypotheses_of` reads a card's hypotheses only from a list — a line written by
hand (`5`, `true`) no longer raises in `escalations.to_judge`, which would take TO JUDGE down for every card. Each
mutant takes the bound back: no bound, the line read as before (M2330); a bound on emptiness, not on the type — a
number or `true` still iterated (M2331). Measured by tests/unit/test_observation.py.
Widened on 18/12 to the two other readers of a stored card: the watch's pass reads its hypotheses whatever their
type (M2338); the bot's embed does (M2339). Measured by tests/unit/test_enquiry_learning.py."""
HV = "glorfindel/hypothesis_verdict.py"
AP = "glorfindel/enquiry/apprentissage.py"
BH = "glorfindel/bot_hypotheses.py"
_O = "tests/unit/test_observation.py::"
_L = "tests/unit/test_enquiry_learning.py::"
_AP = '    listed = q.get("hypotheses") if isinstance(q.get("hypotheses"), list) else []\n'
_GUARD = "    if not isinstance(hyps, list):\n"

MUTANTS = [
    ("M2330", "A card's hypotheses read whatever their type: a hand-written 5 takes TO JUDGE down (DOS12b)", HV,
     _GUARD, "    if False:\n"),
    ("M2331", "A card's hypotheses bounded on emptiness, not on the type: 5 or true still iterated (DOS12b)", HV,
     _GUARD, "    if not hyps:\n"),
    ("M2338", "The watch's pass reads a stored card's hypotheses whatever their type: a hand-written 5 stops it "
     "(DOS12b)", AP, _AP, '    listed = q.get("hypotheses") or []\n'),
    ("M2339", "The bot's embed reads a card's hypotheses whatever their type: a hand-written 5 raises (DOS12b)", BH,
     _GUARD, "    if False:\n"),
]
TESTS = {
    "M2330": _O + "test_to_judge_lists_a_card_whose_hypotheses_are_not_a_list_without_raising",
    "M2331": _O + "test_to_judge_lists_a_card_whose_hypotheses_are_not_a_list_without_raising",
    "M2338": _L + "test_a_stored_card_whose_hypotheses_are_not_a_list_teaches_nothing_never_raises",
    "M2339": _L + "test_the_bots_field_shows_no_hypothesis_when_they_are_not_a_list_never_raises",
}
