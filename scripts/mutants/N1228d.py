"""N1228d (#2208): the oracle of a lift that names an older rule of another NIC of the VM. The Mutants run of 26/12, on
unmutated code (I3, seed 651449843): the release left, and said, the pair of db-nic-1 under an earlier version's names
on the NSG that governs db-nic-0 alone, its verdict `released` — Jonathan's decision (07/12, ISO30, answer A) — and the
oracle read it as left without a word. Now the operator runs the command the lift says, then I3 judges.

M10164–M10166 put the defect back, one lift each. M10167–M10170 let off a rule the decision does not name: under our
128-bit mark, on the NSG that governs its NIC, recorded by the state, written since the loss; so does M10140, of a NIC
that carries no NSG of its own (the lift is partial for it: the review of #2210). M10171 forgets an isolation
a crash cut before its state. M10172 and M10173 are the product's: the lift no longer says the rule, I3 catches it."""
_TI = "tests/unit/test_invariants.py"
_AZ = "glorfindel/providers/azure/"
_REG = "tests/unit/test_invariant_regressions.py::"
_SEQ = f"{_REG}test_n1228d_an_older_name_of_the_other_nic_is_a_note_not_a_failure"
_LIFT = f"{_REG}test_n1228d_the_lift_is_judged_once_the_rule_it_names_is_taken_off"
_ONLY = f"{_REG}test_n1228d_the_oracle_takes_off_only_the_rule_the_decision_names"

MUTANTS = [
    ("M10164", "the teardown's release judged before the operator runs the command it says: a true `released` fails "
     "I3 (N1228d)", _TI,
     "                    self._operator_takes_off_the_other_nics_older(vm, out, state)     # N1228d\n", ""),
    ("M10165", "the release judged before the operator runs the command it says (N1228d)", _TI,
     "                self._operator_takes_off_the_other_nics_older(vm, out, states_before_release)     # N1228d\n", ""),
    ("M10166", "`reset --from-azure` judged before the operator runs the command it says (N1228d)", _TI,
     "            # Its own rules named for a NIC of the VM, left on an NSG it read, count as for the release (INV2).\n"
     "            self._operator_takes_off_the_other_nics_older(vm, out, state)     # N1228d\n", ""),
    ("M10167", "a rule under our 128-bit mark let off: the lift may leave it, provided it says so (N1228d, INV1)", _TI,
     '            off.update(dict.fromkeys(_nic_marks(n["id"])[1:], governs))\n',
     '            off.update(dict.fromkeys(_nic_marks(n["id"]), governs))\n'),
    ("M10168", "an older rule on the NSG that governs its NIC let off: the VM may stay cut off (N1228d)", _TI,
     "mark in off and g not in off[mark]\n", "mark in off\n"),
    ("M10169", "an older rule the VM's state records let off: proven the VM's, the lift must take it off (N1228d, "
     "SEC-H)", _TI,
     "                        and (g, rule) not in recorded and (at < lost_at", "                        and (at < lost_at"),
    ("M10170", "an older rule written since the state was lost let off (N1228d)", _TI,
     "and (at < lost_at or any(a <= at < b for a, b in spans))\n                        and self.fake.nsgs.get(g, {})",
     "and at < len(self.fake.journal)\n                        and self.fake.nsgs.get(g, {})"),
    ("M10140", "an older rule of a NIC that carries no NSG of its own let off: a note where the lift must be partial "
     "(N1228d, D80)", _TI,
     '            if n["nsg"] is None:        # its rules looked for on every NSG (D80): the lift is partial, never a note\n'
     "                continue\n", ""),
    ("M10171", "an isolation a crash cut before its state: its older rule no longer let off (N1228d)", _TI,
     "and (at < lost_at or any(a <= at < b for a, b in spans))\n                        and self.fake.nsgs.get(g, {})",
     "and at < lost_at\n                        and self.fake.nsgs.get(g, {})"),
    ("M10172", "the release leaves an older rule of another NIC without a word (N1228d, ISO30)", _AZ + "release.py",
     '                **({"older_left": s} if (s := mates_said(found, gesture=True)) else {})}\n',
     '                **({"older_left": s} if (s := mates_said({}, gesture=True)) else {})}\n'),
    ("M10173", "`reset --from-azure` leaves an older rule of another NIC without a word (N1228d, ISO30)",
     _AZ + "sweep.py", '            **({"older_left": said} if said else {}),\n', ""),
]
TESTS = {
    "M10164": f"{_SEQ}[run] {_SEQ}[shrunk]",
    "M10165": f"{_LIFT}[release-said] {_LIFT}[release_by_the_cli-said]",
    "M10166": f"{_LIFT}[reset_from_azure-said]",
    "M10167": f"{_ONLY}[128_bits]", "M10168": f"{_ONLY}[governs_its_nic]", "M10169": f"{_ONLY}[recorded]",
    "M10170": f"{_ONLY}[written_since]", "M10140": f"{_ONLY}[no_nsg_of_its_own]",
    "M10171": f"{_SEQ}[cut]",
    "M10172": f"{_LIFT}[release-said]", "M10173": f"{_LIFT}[reset_from_azure-said]",
}
