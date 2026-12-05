"""ISO29 (#1740, R-C09: an orphan rule said whose card the escalation store no longer holds is said again,
once). Each mutant takes a piece back: the card gone from the store never said again, the VM cut off left
mute (M446); a card a human resolved taken for one gone, said again (M447); a store that does not read whole
taken for an emptied one, its rules said again on a doubt (M448); the card looked for by the rule's key
instead of its id, said again at each pass (M449); a card id that does not read counted as gone, doubled
on a doubt (M464). M446–M449, M464, measured by tests/unit/test_orphan_said_again.py."""
ORPHANS = "glorfindel/orphans.py"
_T = "tests/unit/test_orphan_said_again.py::"

MUTANTS = [
    ("M446", "an orphan rule whose card left the escalation store never said again: the VM cut off stays "
             "mute (ISO29, R-C09)", ORPHANS,
     "    gone = {k for k in asked if alerts[k] not in ids}\n",
     "    gone = set()\n"),
    ("M447", "a card a human resolved taken for one gone from the store: said again (ISO29)", ORPHANS,
     "            ids.add(e[\"id\"])\n",
     "            ids.add(e[\"id\"]) if e.get(\"status\") == \"pending\" else None\n"),
    ("M448", "a store that does not read whole taken for an emptied one: its rules said again on a doubt "
             "(ISO29)", ORPHANS,
     "    if whole:\n",
     "    if True:\n"),
    ("M449", "the card looked for by the rule's key, not its id: said again at each pass (ISO29)", ORPHANS,
     "    gone = {k for k in asked if alerts[k] not in ids}\n",
     "    gone = {k for k in asked if k not in ids}\n"),
    ("M464", "a card id that does not read counted as gone from the store: doubled on a doubt (ISO29)",
     ORPHANS,
     "    asked = {k for k in keys if isinstance(alerts.get(k), str) and alerts[k]}\n",
     "    asked = {k for k in keys if k in alerts}\n"),
]
TESTS = {
    "M446": f"{_T}test_a_rule_whose_card_left_the_store_is_said_again_once",
    "M447": (f"{_T}test_a_card_a_human_resolved_is_never_said_again "
             f"{_T}test_a_rule_whose_card_left_the_store_is_said_again_once"),
    "M448": f"{_T}test_a_store_that_does_not_read_whole_is_never_emptied",
    "M449": (f"{_T}test_a_rule_whose_card_left_the_store_is_said_again_once "
             f"{_T}test_a_card_still_pending_is_never_doubled"),
    "M464": f"{_T}test_a_card_id_that_does_not_read_counts_as_held",
}
