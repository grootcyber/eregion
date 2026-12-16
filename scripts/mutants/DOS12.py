"""DOS12 (#2036): the block « since the decision » in TO JUDGE too — `escalations.to_judge` serves the card's enquiry and
the times of its decision, which `eregion_console/dossier_view.since` reads. Each mutant takes a piece back: the card's
time left out (M4546); its last decision's left out (M4547); the enquiry left out, no block in TO JUDGE (M4548); an
enquiry of another shape served as one (M4549). M4546–M4549, measured by tests/unit/test_observation.py."""
ESC = "glorfindel/escalations.py"
_O = "tests/unit/test_observation.py::"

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
]
TESTS = {
    "M4546": _O + "test_to_judge_carries_the_enquiry_and_the_times_of_its_decision",
    "M4547": _O + "test_to_judge_carries_the_enquiry_and_the_times_of_its_decision",
    "M4548": _O + "test_to_judge_carries_the_enquiry_and_the_times_of_its_decision",
    "M4549": _O + "test_to_judge_a_card_of_before_without_enquiry_nor_times_stays_as_it_was",
}
