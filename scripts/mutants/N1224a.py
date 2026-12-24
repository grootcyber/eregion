"""N1224a (#2197): one of our quarantine NSGs is never the original of a NIC. The Mutants run of 24/12, on unmutated
code (I3, seed 464251803 at 1000): our quarantine NSG had lost its tag `managed-by` for a moment when the VM was
isolated again, the configuration naming another group; read as the NSG the NIC carried, it was written as its
original, and the release put the NIC back on it and said `released`, the VM still cut off.

M10093 is the defect at its source: the isolation writes our quarantine NSG as the original. M10100 takes an NSG of the
customer with our name for ours (Q6), M10102 loses why the original is unknown (SEC-H). The five readers of an original
an earlier version wrote in the state: the release and the lift's door (M10094), its sweep (M10095), the reset of a NIC
in quarantine (M10096) and of a bare one (M10097), the unblock (M10098). What the check reads: an older quarantine NSG
without `managed-by` that still carries this NIC's original, put back (M10099); one that can't be read, put back
(M10101)."""
_AZ = "glorfindel/providers/azure/"
_ORI = _AZ + "release_origin.py"
_U = "tests/unit/test_quarantine_never_an_original.py::"
_SEQ = ("tests/unit/test_invariant_regressions.py::"
        "test_n1224a_our_quarantine_without_its_tag_is_never_taken_for_the_original")
_AGAIN = f"{_U}test_isolated_again_while_our_quarantine_lost_its_tag_the_first_original_stands"

MUTANTS = [
    ("M10093", "our quarantine NSG, its tag gone, written as the NIC's original by the isolation: the release puts "
     "the NIC back on it and says `released` (N1224a)", _AZ + "quarantine.py",
     "            if was_ours:\n",
     "            if False:\n"),
    ("M10094", "the release and the lift's door follow a state that names one of our quarantine NSGs as the "
     "original (N1224a)", _ORI,
     '        if _is_quarantine_nsg(p.get("original_nsg_id") or ""):\n',
     "        if False:\n"),
    ("M10095", "the release's sweep puts a NIC back on the older quarantine NSG it is on: `released`, still cut "
     "off (N1224a)", _AZ + "release.py",
     '                        original = self._never_a_quarantine(original, q, t0["nic_id"])     # N1224a\n',
     "                        pass\n"),
    ("M10096", "the reset puts a NIC in quarantine back on the older quarantine NSG the state names (N1224a)",
     _AZ + "away.py",
     '                    original = self._never_a_quarantine(original, t0["quarantine"], t0["nic_id"])     # N1224a\n',
     "                    pass\n"),
    ("M10097", "the reset puts a bare NIC on the older quarantine NSG the state names (N1224a)",
     _AZ + "reset_bare.py",
     '                    recorded = self._never_a_quarantine(recorded, q_bare, t0["nic_id"])\n',
     "                    pass\n"),
    ("M10098", "the unblock looks for the block on the older quarantine NSG the state names: `not_found`, the "
     "address still blocked at the release (N1224a)", _AZ + "unblock_away.py",
     "            return self._never_a_quarantine(original, q, nic_id)\n",
     "            return original\n"),
    ("M10099", "an older quarantine NSG without `managed-by`, this NIC's original still in its tags, taken for the "
     "customer's and put back (N1224a)", _ORI,
     "        if not ours and not self._orig_tags(nic_id) & set(tags):\n",
     "        if not ours:\n"),
    ("M10100", "an NSG of the customer with our name taken for ours because the state records another quarantine "
     "of this NIC: their NSG never put back (N1224a, Q6)", _ORI,
     '        if not any(_same_id(p.get("nsg_id") or "", own_id) for p in held):\n',
     "        if not held:\n"),
    ("M10101", "an older quarantine NSG that can't be read taken for one that is gone: put back unread (N1224a)", _ORI,
     "            if _is_not_found(exc):\n                return original\n            raise\n",
     "            return original\n"),
    ("M10102", "why the original is unknown lost when the VM is isolated again: the release no longer says it "
     "(N1224a, SEC-H)", _ORI,
     '            return True, _UNKNOWN, next((str(p["original_conflict"]) for p in held if '
     'p.get("original_conflict")), "")\n',
     '            return True, _UNKNOWN, ""\n'),
]

TESTS = {
    "M10093": f"{_AGAIN}[True-True] {_AGAIN}[True-False] {_AGAIN}[False-True] {_AGAIN}[False-False] "
              f"{_SEQ}[run] {_SEQ}[shrunk]",
    "M10094": f"{_U}test_the_release_never_puts_a_nic_back_on_our_older_quarantine[True] "
              f"{_U}test_the_door_s_plan_is_the_release_s",
    "M10095": f"{_U}test_the_sweep_takes_a_nic_moved_back_by_hand_out_of_our_older_quarantine",
    "M10096": f"{_U}test_the_reset_never_puts_a_nic_back_on_our_older_quarantine[False]",
    "M10097": f"{_U}test_the_reset_never_puts_a_nic_back_on_our_older_quarantine[True] "
              f"{_U}test_the_reset_of_a_bare_nic_whose_original_nothing_says_is_partial",
    "M10098": f"{_U}test_the_unblock_looks_on_the_nic_s_own_nsg_not_on_our_older_quarantine",
    "M10099": f"{_U}test_our_older_quarantine_without_its_tag_is_not_put_back_either",
    "M10100": f"{_U}test_a_state_of_another_quarantine_does_not_make_the_customer_s_nsg_ours",
    "M10101": f"{_U}test_the_older_quarantine_unreadable_is_unknown_never_released",
    "M10102": f"{_U}test_isolated_again_an_original_nothing_says_is_unknown_and_why_is_kept",
}
