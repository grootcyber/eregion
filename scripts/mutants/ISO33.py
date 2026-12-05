"""ISO33 (#1749: the orphan sweep split, U1O and I5Q out of `_sweep` into glorfindel/orphan_replaced.py, the pass's
end into `_end_pass`). Nothing of the behaviour changed; what the split made is the seams, the state the pass hands
to the new functions and takes back. Each mutant breaks one: the VMs kept unproven not handed to the loop that
replaces the cards (M481); the pass's report not handed to the loop that says them (M482); the rules skipped busy
and the cards closed in a write swapped at the pass's end (M483). M481–M483, measured by the orphan sweep's tests."""
ORPHANS = "glorfindel/orphans.py"
_S = "tests/unit/test_orphan_sweep.py::"
_B = "tests/unit/test_orphan_replaced_busy.py::"

MUTANTS = [
    ("M481", "the VMs a card named that left unproven not handed to the replacing loop: let go, the card replaced "
             "for what came alone (ISO33, U1O seam)", ORPHANS,
     "    replaced = replace_moved(orphans, alerts, cut_said, about, kept)\n",
     "    replaced = replace_moved(orphans, alerts, cut_said, about, {})\n"),
    ("M482", "the pass's report not handed to the loop that keeps a VM unproven gone: never said in it (ISO33, "
             "U1O seam)", ORPHANS,
     "    kept = unproven_left(connector, orphans, alerts, cut_said, about, report)\n",
     "    kept = unproven_left(connector, orphans, alerts, cut_said, about, [])\n"),
    ("M483", "the rules skipped busy and the cards closed in a write swapped at the pass's end (ISO33, ISO32 seam)",
     ORPHANS,
     "    _end_pass(alerts, cut_said, odd, before, replaced, skipped, closed, current)\n",
     "    _end_pass(alerts, cut_said, odd, before, replaced, closed, skipped, current)\n"),
]
TESTS = {
    "M481": _S + "test_a_vm_missing_from_a_partial_listing_stays_named_when_another_comes",
    "M482": _S + "test_a_vm_missing_from_a_partial_nic_listing_keeps_its_card",
    "M483": _B + "test_a_card_to_be_replaced_stays_open_while_the_pass_skips_its_rule "
            + _B + "test_a_rule_skipped_busy_beside_a_kept_deny_is_never_left_on_the_closed_card",
}
