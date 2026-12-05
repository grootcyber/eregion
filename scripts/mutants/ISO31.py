"""ISO31 (#1745, R-C09 and R-C18: the orphan sweep after ISO29's review). Each mutant takes a piece back: a
rule whose card left the store, skipped by a busy pass, forgotten — said as new, the VM unproven gone no
longer named (M470); « Said again » on a card the watch closes at once, the rule taken off (M471); a card id
of another shape counted absent, a new card on a doubt (M472); compared as it is, the whole pass down at each
minute (M473); a card without an id in the store taking the pass down, or closed by the sweep (M474). M470–M474, measured by
tests/unit/test_orphan_busy_pass.py."""
ORPHANS = "glorfindel/orphans.py"
ALERTS = "glorfindel/orphan_alerts.py"
_T = "tests/unit/test_orphan_busy_pass.py::"

MUTANTS = [
    ("M470", "a rule whose card left the store, skipped by a busy pass, forgotten: said as new, the VM "
             "unproven gone no longer named (ISO31, R-C09)", ORPHANS,
     "                alerts.update({k: start[k]} if k in start else {})       # its card, what it cut, kept (ISO32)\n",
     "                alerts.update({})\n"),
    ("M471", "« Said again » on a card the watch closes at once, the rule taken off (ISO31)", ORPHANS,
     "        if k in again and out.get(\"removed\") is not True:      # never on a card closed at once (ISO31)\n",
     "        if k in again:\n"),
    ("M472", "a card id of another shape in orphan_alerts.json counted absent: a new card on a doubt "
             "(ISO31, R-C18)", ALERTS,
     "    alerts.update(dict.fromkeys(odd))\n",
     "    [alerts.pop(k) for k in odd]\n"),
    ("M473", "a card id of another shape compared as it is: the whole pass down at each minute (ISO31, "
             "R-C18)", ALERTS,
     "    alerts.update(dict.fromkeys(odd))\n",
     "    pass\n"),
    ("M474", "a card without an id in the escalation store: resolved, it takes the pass down; pending, the "
             "sweep closes it by mistake (ISO31, R-C18)", ORPHANS,
     "    about = {e[\"id\"]: (e.get(\"resource_id\") or \"\").lower() for e in escalations.all_escalations()\n"
     "             if isinstance(e.get(\"id\"), str)}\n",
     "    about = {e.get(\"id\"): (e.get(\"resource_id\") or \"\").lower() for e in escalations.all_escalations()}\n"),
]
TESTS = {
    "M470": _T + "test_a_rule_skipped_busy_is_still_said_again_at_the_next_pass "
            + _T + "test_a_rule_skipped_busy_still_names_the_vm_it_cut_unproven_gone",
    "M471": _T + "test_a_rule_the_watch_takes_off_is_never_said_again",
    "M472": _T + "test_a_card_id_of_another_shape_never_takes_the_pass_down "
            + _T + "test_a_card_id_of_another_shape_is_held_once_the_store_is_emptied",
    "M473": _T + "test_a_card_id_of_another_shape_never_takes_the_pass_down",
    "M474": _T + "test_a_card_without_an_id_in_the_store_never_takes_the_pass_down",
}
