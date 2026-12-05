"""ISO26 (#1735, R-C08: what the unblock's guard keeps on purpose has a card of its own). Each mutant takes a
piece back: the rules kept on purpose no longer told from a failure — the expiry says « failed » and tries
again at each pass (M431); the rest unbounded, a rule taken off by hand lifted past the hour (M432); a lift
kept said again at each try, its trace and log repeated (M433); a block that rests still tried by the expiry
and the cap, the NSG past its cap stuck behind it (M434); the queue's receipt back to a bare « unblocked in
part », the rule and the gesture unsaid (M435). M431–M435, measured by tests/unit/test_internet_lift_kept.py."""
LIFT = "glorfindel/internet_lift.py"
_T = "tests/unit/test_internet_lift_kept.py::"

MUTANTS = [
    ("M431", "the rules kept on purpose read as a failure: the expiry says « failed », tries at each pass "
             "(ISO26, R-C08)", LIFT,
     "    if out.get(\"status\") != \"unblock_partial\":\n",
     "    if True:\n"),
    ("M432", "the rest of a lift kept unbounded: a rule taken off by hand, the block lifted past the hour "
             "(ISO26)", LIFT,
     "        wait = min(_rest[k][1] * 2, KEPT_WAIT_MAX_S) if k in _rest else KEPT_WAIT_S\n",
     "        wait = _rest[k][1] * 2 if k in _rest else KEPT_WAIT_S\n"),
    ("M433", "a lift kept said again at each try: its trace and its log repeated (ISO26)", LIFT,
     "        if r[\"outcome\"] in (\"held\", \"kept\") and _held_said.get(key) != r[\"detail\"]:\n",
     "        if r[\"outcome\"] == \"kept\" or r[\"outcome\"] == \"held\" and _held_said.get(key) != r[\"detail\"]:\n"),
    ("M434", "a block that rests still tried by the expiry and the cap: the NSG past its cap stuck behind it "
             "(ISO26)", "glorfindel/internet_blocks.py",
     "    ours = [e for e in ours if id(e) not in waiting]\n",
     ""),
    ("M435", "the queue's receipt back to a bare « unblocked in part »: the rule kept and the gesture unsaid "
             "(ISO26)", "glorfindel/queue_watch.py",
     "            if kept := kept_on_purpose(result):\n",
     "            if False:\n"),
]
TESTS = {
    "M431": f"{_T}test_a_rule_kept_on_purpose_is_said_on_a_card_of_its_own_never_failed",
    "M432": (f"{_T}test_its_rule_taken_off_by_hand_the_block_is_lifted_within_the_bound "
             f"{_T}test_the_lift_kept_rests_and_its_card_is_said_once"),
    "M433": f"{_T}test_the_lift_kept_rests_and_its_card_is_said_once",
    "M434": f"{_T}test_the_cap_passes_over_a_block_that_rests",
    "M435": f"{_T}test_the_queue_says_the_rule_kept_on_purpose_and_the_gesture",
}
