"""INV1 (#1459): the three counterexamples the machine found after `quarantine_altered_then_reasserted` (I3, U1,
I7), two defects of the code. M9040 takes back the release's fix: on an NSG it lists for one NIC, the release takes
off that NIC's rules only, never a pair named with another NIC's hash of the VM that the NSG no longer governs
(`_mates_iso_rules`) — I3 and U1 come back. M9041 takes back the unblock's: its sweep no longer looks where the
block's entry places a NIC off the NSGs that govern it now (`_entry_nsgs_away`) — I7 comes back. Measured by the
sequences of tests/unit/test_invariant_regressions.py (INV1)."""
_REG = "tests/unit/test_invariant_regressions.py"

MUTANTS = [
    ("M9040", "the release takes off, on an NSG it lists for one NIC, that NIC's rules only: another NIC's pair of "
              "the VM, on an NSG that no longer governs it, stays, and `released` is said (INV1, I3, U1)",
     "glorfindel/providers/azure/release.py",
     "                own += self._mates_iso_rules(vm_name, t, t0, targets, rules)\n",
     "                own += []\n"),
    ("M9041", "the unblock's sweep looks only at the NSGs that govern a NIC now, never where its entry places it: "
              "a rule of the NIC's under its other name there stays, and `unblocked` is said (INV1, I7)",
     "glorfindel/providers/azure/unblock.py",
     "        away = self._entry_nsgs_away(targets, ip, resource_id)\n",
     "        away: dict = {}\n"),
]
TESTS = {
    "M9040": f"{_REG} -k inv1_release",
    "M9041": f"{_REG} -k inv1_unblock",
}
