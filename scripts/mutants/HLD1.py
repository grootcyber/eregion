"""HLD1 (#1486): a card awaiting its proof gives way to its follow-up « Not corroborated » — out of TO JUDGE and the
report's counts, one event one card (M9732); a card written past its deadline already turns at once, never waits
beside its follow-up (M9734) —; and a card that holds its action says its verb, held, never « Suspicious IP
blocked » (M9733). M9732–M9734, measured by tests/unit/test_corroboration_wait.py."""
ESC = "glorfindel/escalations.py"
WAIT = "glorfindel/corroboration_wait.py"
_T = "tests/unit/test_corroboration_wait.py::"

MUTANTS = [
    ("M9732", "a card replaced by its follow-up stays in TO JUDGE: two cards for one event, side by side (HLD1)", ESC,
     "        if _replaced_unjudged(e):           # HLD1: its successor is the one to judge\n",
     "        if False:\n"),
    ("M9733", "a card that holds a block is titled « Suspicious IP blocked »: a block that never left, said done (HLD1)", ESC,
     "    return f\"{verb} — {'not done' if etype in _TRIED_TYPES else 'held'}\"\n",
     "    return _ACTION_LABELS.get(action, \"\")\n"),
    ("M9734", "a card written past its deadline opens a wait already over: « Waiting for its proof » beside its follow-up (HLD1)", WAIT,
     ("        if until > now:\n            data[key] = entry\n",
      "    if until <= now:\n"),
     ("        if True:\n            data[key] = entry\n",
      "    if False:\n")),
]

TESTS = {
    "M9732": _T + "test_the_turned_card_takes_the_place_of_the_waiting_one_in_to_judge",
    "M9733": _T + "test_a_held_card_says_its_verb_held_never_blocked",
    "M9734": _T + "test_a_card_written_past_its_deadline_turns_at_once_into_its_successor",
}
