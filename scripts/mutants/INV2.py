"""INV2 (#1466): `reset --from-azure` had INV1's blind spot. M9711 takes back its fix: on an NSG it reads for one
NIC, the reset takes off that NIC's rules only, never a pair named with another NIC's hash of the VM that the NSG
no longer governs (`_mates_swept`, by `_mates_iso_rules`) — I3 comes back, `swept` said with the pair left. Measured
by the sequence of tests/unit/test_invariant_regressions.py (INV2)."""
_REG = "tests/unit/test_invariant_regressions.py"

MUTANTS = [
    ("M9711", "the reset takes off, on an NSG it reads for one NIC, that NIC's rules only: another NIC's pair of the "
              "VM, on an NSG that no longer governs it, stays, and `swept` is said (INV2, I3)",
     "glorfindel/providers/azure/sweep.py",
     "            take, held_mates = self._mates_swept(vm_name, t, targets, rules, seen, guard, own_ips, mates)\n",
     "            take, held_mates = [], []\n"),
]
TESTS = {
    "M9711": f"{_REG} -k inv2_reset",
}
