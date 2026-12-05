"""ISO14 (#1707, R-E11): on a shared NSG, a rule of the door judged on what it held before a gesture as well as
after. M351: the old content ignored on a write — a deny re-aimed away from the VM by a third party read as « aimed
elsewhere », the door closed, the lift into probation. M352: unknown read as « did not cover » — a rewrite with
nothing sure behind it, silent. M353: the walk takes the oldest earlier operation, not the latest — a rule the
customer had already re-aimed read as still covering, a gesture more. M354: the isolation's list read as sure
whatever its moment — a list read after the write, or before the window, taken for the content before it.
Measured by tests/unit/test_door_rewritten_rule.py: the actors of the door's facts and the why of their gestures.
"""
_DOOR = "glorfindel/providers/azure/door.py"
_RULES = "glorfindel/providers/azure/door_rules.py"
_T = "tests/unit/test_door_rewritten_rule.py::"

MUTANTS = [
    ("M351", "a rule of a shared NSG rewritten away from the VM judged on its new content alone: a deny re-aimed "
             "elsewhere by a third party, no gesture — the door closed (ISO14, R-E11)",
     _DOOR,
     '                if not g["covers"] and (why := rule_before(t, rid, nsg, e)):   # ISO14: what it held before\n',
     "                if False:\n"),
    ("M352", "what a rule held before a gesture unknown read as « did not cover »: a rewrite or a deletion with "
             "nothing sure behind it, silent (ISO14, R-E11)",
     _RULES,
     '    return "" if said == "not" else DELETE_UNKNOWN if deleted else WRITE_UNKNOWN\n',
     '    return ""\n'),
    ("M353", "the rule's content before a gesture taken from its oldest earlier operation in the window, not the "
             "latest: a rule already re-aimed away read as covering, a gesture more (ISO14)",
     _RULES, "    for o in reversed(earlier):\n", "    for o in earlier:\n"),
    ("M354", "the isolation's list read as the rule's content before a gesture whatever its moment: read after "
             "the write, or before the window's start, and a door goes unseen (ISO14, R-E11)",
     _RULES,
     "    if when is None or start is None or when + SKEW > at or when - SKEW < start:\n",
     "    if when is None or start is None:\n"),
]

TESTS = {
    "M351": f"{_T}test_a_deny_noted_at_the_isolation_then_rewritten_away_from_the_vm_counts",
    "M352": f"{_T}test_what_a_rule_held_before_unknown_counts",
    "M353": f"{_T}test_the_latest_earlier_operation_says_what_the_rule_held",
    "M354": f"{_T}test_a_list_noted_after_the_write_is_not_what_the_rule_held_before_it "
            f"{_T}test_a_list_older_than_the_window_or_without_its_moment_is_not_read_as_sure",
}
