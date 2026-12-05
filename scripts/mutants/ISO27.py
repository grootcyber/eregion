"""ISO27 (#1737, R-C08: in the exposed zone too, what the unblock's guard keeps on purpose has a card of its own).
Each mutant takes a piece back: the rules kept on purpose read as a failure again — the expiry says « failed »,
a high card, tries at each pass (M436); the lift kept never rests, tried at each pass (M437); the lift kept
logged again at each try (M438); a real failure rests as a rule kept would, no longer tried at each pass
(M439); the card of a failed lift left open once the lift is kept (M440). M436–M440, measured by
tests/unit/test_exposed_lift_kept.py."""
EXPOSED = "glorfindel/exposed_blocks.py"
_T = "tests/unit/test_exposed_lift_kept.py::"

MUTANTS = [
    ("M436", "the rules kept on purpose read as a failure in the exposed zone: « failed », a high card, tries at "
             "each pass (ISO27, R-C08)", EXPOSED,
     "    if kept := kept_on_purpose(out):\n",
     "    if False:\n"),
    ("M437", "the lift kept in the exposed zone never rests: the subscription's NSGs read at each pass (ISO27)",
     EXPOSED,
     "        why = \"\" if id(entry) in waiting else due(entry, now, snap)\n",
     "        why = due(entry, now, snap)\n"),
    ("M438", "the lift kept in the exposed zone logged again at each try (ISO27)", EXPOSED,
     "                          detail={\"ip\": ip, \"kept\": kept}) != \"already\":\n",
     "                          detail={\"ip\": ip, \"kept\": kept}) or True:\n"),
    ("M439", "a real failure rests as a rule kept would: no longer tried at each pass (ISO27)", EXPOSED,
     "            rested(entry, r[\"outcome\"] == \"kept\", now, _rest)\n",
     "            rested(entry, True, now, _rest)\n"),
    ("M440", "the card of a failed lift left open once the lift is kept: high, folded each minute (ISO27)",
     EXPOSED,
     "        for e in _pending_of(entry, (FAILED_TYPE,)):\n",
     "        for e in []:\n"),
]
TESTS = {
    "M436": f"{_T}test_a_rule_kept_on_purpose_is_said_kept_on_a_card_of_its_own_never_failed",
    "M437": (f"{_T}test_the_lift_kept_rests_and_its_card_is_said_once "
             f"{_T}test_its_rule_taken_off_by_hand_the_block_is_lifted_within_the_bound"),
    "M438": f"{_T}test_the_lift_kept_rests_and_its_card_is_said_once",
    "M439": f"{_T}test_a_real_failure_stays_failed_high_and_is_tried_at_each_pass",
    "M440": f"{_T}test_the_card_of_a_failed_lift_is_closed_once_the_lift_is_kept",
}
