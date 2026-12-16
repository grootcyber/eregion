"""DOS12 (#2036): the block « since the decision » in TO JUDGE too — `escalations.to_judge` serves the card's enquiry and
the times of its decision, which `eregion_console/dossier_view.since` reads. Each mutant takes a piece back: the card's
time left out (M4546); its last decision's left out (M4547); the enquiry left out, no block in TO JUDGE (M4548); an
enquiry of another shape served as one (M4549). M4546–M4549, measured by tests/unit/test_observation.py.
The relecture's corrections: the verdicts per hypothesis never served (M4550), served raw, a hand-written line read
(M4551), served on a card without an enquiry (M4552); a hypothesis judged, TO JUDGE not read again (M4553)."""
ESC = "glorfindel/escalations.py"
ENQ_JS = "eregion_console/static/enquiry_card.js"
_O = "tests/unit/test_observation.py::"
_L = "tests/unit/test_enquiry_learning.py::"
_HV = '        card["hypothesis_verdicts"] = _hypothesis_verdicts(e) if card["enquete"] is not None else None\n'

MUTANTS = [
    ("M4546", "TO JUDGE without the card's time: the block's header loses its decision (DOS12)", ESC,
     '            "timestamp", "updated_at")}\n',
     '            "updated_at")}\n'),
    ("M4547", "TO JUDGE without its last decision's time: a card fired again said against its first (DOS12)", ESC,
     '            "timestamp", "updated_at")}\n',
     '            "timestamp")}\n'),
    ("M4548", "TO JUDGE without the card's enquiry: never the block « since the decision » (DOS12)", ESC,
     '        card["enquete"] = e.get("enquete") if isinstance(e.get("enquete"), dict) else None\n',
     '        card["enquete"] = None\n'),
    ("M4549", "TO JUDGE serves an enquiry of another shape as one (DOS12)", ESC,
     '        card["enquete"] = e.get("enquete") if isinstance(e.get("enquete"), dict) else None\n',
     '        card["enquete"] = e.get("enquete")\n'),
    ("M4550", "TO JUDGE without the verdicts given on the hypotheses: never « your verdict » in the list (DOS12)", ESC,
     _HV, '        card["hypothesis_verdicts"] = None\n'),
    ("M4551", "TO JUDGE serves the verdicts per hypothesis raw: a hand-written line read (DOS12)", ESC,
     _HV, '        card["hypothesis_verdicts"] = e.get("hypothesis_verdicts") if card["enquete"] is not None else None\n'),
    ("M4552", "TO JUDGE serves verdicts per hypothesis on a card without an enquiry (DOS12)", ESC,
     _HV, '        card["hypothesis_verdicts"] = _hypothesis_verdicts(e)\n'),
    ("M4553", "A hypothesis judged, TO JUDGE is not read again: its line never says the verdict (DOS12)", ENQ_JS,
     "    refreshObservation();               // DOS12: TO JUDGE says « your verdict » too (/api/to-judge)\n", ""),
]
TESTS = {
    "M4546": _O + "test_to_judge_carries_the_enquiry_and_the_times_of_its_decision",
    "M4547": _O + "test_to_judge_carries_the_enquiry_and_the_times_of_its_decision",
    "M4548": _O + "test_to_judge_carries_the_enquiry_and_the_times_of_its_decision",
    "M4549": _O + "test_to_judge_a_card_of_before_without_enquiry_nor_times_stays_as_it_was",
    "M4550": _O + "test_to_judge_carries_the_verdicts_given_on_the_hypotheses_of_its_enquiry",
    "M4551": _O + "test_to_judge_carries_the_verdicts_given_on_the_hypotheses_of_its_enquiry",
    "M4552": _O + "test_to_judge_carries_the_verdicts_given_on_the_hypotheses_of_its_enquiry",
    "M4553": _L + "test_a_verdict_on_a_hypothesis_redraws_to_judge_too",
}
