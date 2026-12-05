"""ISO32 (#1746, R-C09: a card to be replaced, its rule skipped by a busy pass). Each mutant takes a piece back:
the busy pass closes the card it would replace, no card in its place (M475); the rule put back without its
card, said as new, what it cut lost (M476); what the card said the rule cut dropped from orphan_alerts.json, the
VM unproven gone no longer named at the next pass (M477); the rule's card no longer put back, the pass ends with
no card held for it (M478); a rule skipped left on a card another write of the pass closed (M479). M475–M479,
measured by tests/unit/test_orphan_replaced_busy.py."""
ORPHANS = "glorfindel/orphans.py"
_T = "tests/unit/test_orphan_replaced_busy.py::"

MUTANTS = [
    ("M475", "the busy pass closes the card it would replace, no card in its place (ISO32, R-C09)", ORPHANS,
     "        if not spoke & skipped and _pending(c):\n",
     "        if _pending(c):\n"),
    ("M476", "a rule skipped busy put back only when its card left the store (ISO31 alone): the key not "
             "put back in orphan_alerts.json, its card to be replaced forgotten (ISO32)", ORPHANS,
     "                alerts.update({k: start[k]} if k in start else {})       # its card, what it cut, kept (ISO32)\n",
     "                alerts.update({k: again[k]} if k in again else {})\n"),
    ("M477", "what the card said the rule cut lost for a rule skipped busy: the VM unproven gone no longer "
             "named (ISO32)", ORPHANS,
     "    cuts = {k: v for k, v in cut_said.items() if k in alerts or k in skipped}\n",
     "    cuts = {k: v for k, v in cut_said.items() if k in alerts and k not in skipped}\n"),
    ("M478", "a rule skipped busy no longer marked: its card closed at the end of the pass (ISO32)", ORPHANS,
     "                skipped.add(k)\n",
     "                pass\n"),
    ("M479", "a rule skipped busy left on a card another write of the pass closed: held as said on it "
             "(ISO32)", ORPHANS,
     "        del alerts[k]                               # its card closed in another's write: said at the next (ISO32)\n",
     "        pass\n"),
]
TESTS = {
    "M475": _T + "test_a_card_to_be_replaced_stays_open_while_the_pass_skips_its_rule",
    "M476": _T + "test_a_card_to_be_replaced_stays_open_while_the_pass_skips_its_rule "
            + _T + "test_the_pass_after_the_busy_one_still_names_the_vm_it_cut_once",
    "M477": _T + "test_a_card_to_be_replaced_stays_open_while_the_pass_skips_its_rule "
            + _T + "test_the_pass_after_the_busy_one_still_names_the_vm_it_cut_once",
    "M478": _T + "test_a_card_to_be_replaced_stays_open_while_the_pass_skips_its_rule",
    "M479": _T + "test_a_rule_skipped_busy_beside_a_kept_deny_is_never_left_on_the_closed_card",
}
