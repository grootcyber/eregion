"""HLD1 (#1486): a card awaiting its proof gives way to its follow-up « Not corroborated » — out of TO JUDGE and the
report's counts, one event one card (M9732); a card written past its deadline already turns at once, never waits
beside its follow-up (M9734) —; and a card that holds its action says its verb, held, never « Suspicious IP
blocked » (M9733). M9732–M9734, measured by tests/unit/test_corroboration_wait.py; the console's part, M9806 (its titles)
and M9807 (Dagorlad's cards to judge). After the review r1: « held » only while the card waits (M9814 the Python,
M9815 the page), a group never mixes what holds its action with what ran (M9816), and a successor judged before it
took a card's place never carries that card's verdict (M9817)."""
ESC = "glorfindel/escalations.py"
WAIT = "glorfindel/corroboration_wait.py"
GJS = "eregion_console/static/glorfindel.js"
API = "eregion_console/api.py"
_T = "tests/unit/test_corroboration_wait.py::"
_R = "tests/unit/test_console_rule_titles.py::"

MUTANTS = [
    ("M9732", "a card replaced by its follow-up stays in TO JUDGE: two cards for one event, side by side (HLD1)", ESC,
     "        if str(e.get(\"id\")) in left:       # HLD1: its successor is the one to judge\n",
     "        if False:\n"),
    ("M9733", "a card that holds a block is titled « Suspicious IP blocked »: a block that never left, said done (HLD1)", ESC,
     "    return f\"{verb} — held\"\n",
     "    return _ACTION_LABELS.get(action, \"\")\n"),
    ("M9734", "a card written past its deadline opens a wait already over: « Waiting for its proof » beside its follow-up (HLD1)", WAIT,
     ("        if until > now:\n            data[key] = entry\n",
      "    if until <= now:\n"),
     ("        if True:\n            data[key] = entry\n",
      "    if False:\n")),
    ("M9806", "the console titles a group of blocks the corroboration held « Suspicious IP blocked ×3 »: blocks that never left, said done (HLD1)", GJS,
     "  if (held) return held;\n",
     ""),
    ("M9807", "Dagorlad counts « to judge » a card its follow-up replaced: two cards for one event (HLD1)", API,
     "    to_judge -= esc_module.covered(cards)   # HLD1: carried by its successor, the one to judge\n",
     ""),
    ("M9814", "a card closed without its action running says « Isolate VM — held »: a card no longer holding, said waiting (HLD1 r1)", ESC,
     "        return verb                       # closed, nothing ran: never « held » on a card no longer holding\n",
     "        return f\"{verb} — held\"\n"),
    ("M9815", "the console says « — held » on a card closed, its action run on approval or not: the VM believed open (HLD1 r1)", GJS,
     "  return _closed(e) ? verb : `${verb} — held`;\n",
     "  return `${verb} — held`;\n"),
    ("M9816", "the console groups a block that ran with a block held: one title, false for one of them (HLD1 r1)", GJS,
     "    const group = held ? `held:${held}|${kind}` : kind;\n",
     "    const group = kind;\n"),
    ("M9817", "a wait folded into a follow-up judged already leaves TO JUDGE: an event never judged (HLD1 r1)", ESC,
     "    return judged is not None and replaced is not None and judged >= replaced\n",
     "    return True\n"),
]

TESTS = {
    "M9732": _T + "test_the_turned_card_takes_the_place_of_the_waiting_one_in_to_judge",
    "M9733": _T + "test_a_held_card_says_its_verb_held_never_blocked",
    "M9734": _T + "test_a_card_written_past_its_deadline_turns_at_once_into_its_successor",
    "M9806": _R + "test_a_group_of_held_cards_is_titled_held_in_the_page_as_in_the_python",
    "M9807": "tests/unit/test_console_dagorlad_follow.py::test_the_route_says_a_card_replaced_by_its_follow_up_never_to_judge",
    "M9814": _R + "test_a_card_says_held_only_while_it_waits_and_done_once_its_action_ran",
    "M9815": _R + "test_a_card_says_held_only_while_it_waits_and_done_once_its_action_ran",
    "M9816": _R + "test_a_group_never_mixes_what_holds_its_action_with_what_ran",
    "M9817": _T + "test_a_wait_folded_into_a_follow_up_judged_already_stays_to_judge",
}
