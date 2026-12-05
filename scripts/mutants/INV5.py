"""INV5 (#1667): three counter-examples of the nights of 04/12 and 05/12, replayed, dated, judged one by one.
I5 (05/12), an oracle's: a VM in probation whose ports rule the pass puts back, once, out of human_only (LEV4,
§7.3) — the oracle's « no state » branch read that closure as a cut; it excuses it now, and only it. M9878: the
excuse gone (the night's red back); M9879: the excuse stretched to every flow the pass closes (a pass that cuts a VM
off beyond its probation unsaid). I7 (04/12), an oracle's: an isolation deny made a group (ISO5) read by addresses
alone, the turned rule the code keeps behind it, said, never the operator's step. M9880. L1 (04/12), the code's:
behind a quarantine whose verdict is unknown, the block's rules off the NIC read only when no placement governed it
(L1Nd), a rule narrowed on the NSG the release puts back unsaid. M9883: the defect back; M9887: read gone beside a
NIC proven blocked, said nowhere. Measured by the sequences frozen in tests/unit/test_invariant_regressions.py and
the connector's tests there.
"""
_INV = "tests/unit/test_invariants.py"
_VBL = "glorfindel/providers/azure/verify_block.py"
_R = "tests/unit/test_invariant_regressions.py::"
_I5 = f"{_R}test_inv5_a_probations_ports_rule_put_back_by_the_pass_is_its_closure_alone"
_I5_LIAR = f"{_R}test_inv5_a_pass_that_closes_more_than_the_probations_ports_still_fails_i5"
_I7 = f"{_R}test_inv5_a_turned_rule_behind_an_isolation_deny_made_a_group_is_the_operators_step"
_L1 = f"{_R}test_inv5_a_block_narrowed_off_a_nic_behind_an_unknown_quarantine_is_said"
_L1C = f"{_R}test_inv5_the_check_reads_the_rules_off_a_nic_behind_an_unknown_quarantine_beside_a_governing_one"
_EXCUSE = "                    before = frozenset(f for f in before if not _probation_port(f) or f in after[vm])\n"

MUTANTS = [
    ("M9878", "I5's « no state » branch blind to the probation: the ports rule the pass puts back, once, by design "
              "(LEV4, §7.3), read as a cut (the night of 05/12 back)",
     _INV, "                if key(vm) in self.probation_lifts:\n", "                if False:\n"),
    ("M9879", "the probation's excuse stretched to every flow the pass closes: a pass that cuts a VM in probation "
              "off beyond its ports goes unsaid (INV5)",
     _INV, _EXCUSE, "                    before = frozenset(f for f in before if f in after[vm])\n"),
    ("M9880", "an isolation deny made a group read by its addresses alone: the turned rule the code keeps behind "
              "it, said, never the operator's step — the release fails I7 (the night of 04/12 back)",
     _INV, "                group, its = self._group_only(name, r), self._its_vms_nics(name)\n"
           "                for n in self.fake.nics.values():\n",
     "                group, its = False, self._its_vms_nics(name)\n"
     "                for n in self.fake.nics.values():\n"),
    ("M9883", "behind a quarantine whose verdict is unknown, the block's rules off the NIC read only when no "
              "placement governs it (L1Nd's condition back): a rule narrowed on the NSG the release puts back "
              "goes unsaid (L1)",
     _VBL, '                        if q == "unknown":\n                            # Unknown whether',
     '                        if q == "unknown" and not ps:\n                            # Unknown whether'),
    ("M9887", "the block's rules off the NIC, read gone behind an unknown quarantine, dropped once the NIC is "
              "proven blocked by a placement that governs it: said nowhere, never put back (INV5)",
     _VBL, "                        held_missing += off_gone    # blocked here, its rules off it gone: said (INV5)\n",
     ""),
]

TESTS = {
    "M9878": f"{_I5}",
    "M9879": f"{_I5_LIAR}",
    "M9880": f"{_I7}",
    "M9883": f"{_L1} {_L1C}",
    "M9887": f"{_L1C}",
}
