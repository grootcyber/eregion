"""VRS2 (#2174): `reset --from-azure` and `verify_release`, with a state that names no quarantine (an isolation by
rules: `GLORFINDEL_QUARANTINE_NSG=0`, `isolation.quarantine_nsg: false`, our quarantine refused by a policy), read our
quarantine NSG of the configured group as the release reads it by that state (INV18) — the maintainer's decision of
22/12, « read as the release ». Before (VRS1), nothing more was read with a state: the first isolation's pairs, left
on our quarantine after its state was lost and the NICs put back, stayed behind a `swept`, and the verification never
saw them (N1222a's limit).

M10024 skips the read for a state by rules (VRS1's limit back: `swept`, the pairs left, `verified: True`); M10025
takes off, on our quarantine read with a state, an older name nothing proves (a pair of another VM of that name at that
address); M10026 passes a read refused in silence when a state is there (`swept`, `verified: True` on a read that did
not happen). VRS1's M6892 (the read with a state too) is turned by this lot: it is the product now; M6892 is the
subscription's listing searched with a state too (scripts/mutants/VRS1.py)."""
_RR = "glorfindel/providers/azure/regional_reads.py"
_SWEEP = "glorfindel/providers/azure/sweep.py"
_T = "tests/unit/test_reset_verify_by_rules.py::"
_U = "tests/unit/test_verify_regional_quarantine.py::"

MUTANTS = [
    ("M10024", "our quarantine NSG of the configured group never read by the reset and the verification with a state "
     "by rules: the first isolation's pairs left there, `swept`, `verified: True` (VRS2, N1222a's limit)", _RR,
     "    stateless = regional_stateless(state)          # VRS2: a state read as the release reads it, its listing "
     "alone\n",
     "    stateless = regional_stateless(state)\n"
     "    if not stateless:\n"
     "        return []\n"),
    ("M10025", "an older name nothing proves, on our quarantine NSG read with a state, taken as the NIC's: another "
     "VM's pair of that name at that address taken off, `swept` (VRS2, SEC-H)", _SWEEP,
     '                judge = older_judge(t["nsg_rg"], t["nsg_name"], t["nic_id"], t.get("private_ips"), recorded)\n',
     '                judge = (lambda r: True) if t.get("out_of_sight") and own_state else older_judge(\n'
     '                    t["nsg_rg"], t["nsg_name"], t["nic_id"], t.get("private_ips"), recorded)\n'),
    ("M10026", "a read of our quarantine NSG of the configured group that fails passed in silence when a state is "
     "there: `swept`, `verified: True` on a read that did not happen (VRS2)", _RR,
     "    said += [s for s in dict.fromkeys(failed) if not isinstance(s, Note) and s not in said]\n",
     "    said += [s for s in dict.fromkeys(failed) if not isinstance(s, Note) and s not in said] "
     "if stateless else []\n"),
]

TESTS = {
    "M10024": f"{_T}test_the_reset_by_rules_takes_off_the_pairs_left_on_our_quarantine "
              f"{_T}test_the_verification_by_rules_sees_the_pairs_left_on_our_quarantine "
              f"{_U}test_a_gesture_by_rules_reads_the_configured_quarantine_and_lists_no_more",
    "M10025": f"{_T}test_an_older_name_on_our_quarantine_by_rules_is_left_and_said",
    "M10026": f"{_T}test_a_read_refused_by_rules_is_never_swept_nor_verified",
}
