"""INV12 (#2007): the I3 (said) of the mutant tranches' unmutated machine (seed 773729937, from 14/12). The unblock
of a VM whose NIC sits in quarantine, its original NSG unknown, looked for that NIC's block nowhere — its pair on
another NIC's NSG of the VM, read there for that NIC's names alone, stayed unsaid; it is looked for by its hash on
every NSG now, as a bare NIC's (`_unplaced_blocks`, M5850).

M5850 of the lot's range M5850–M5859."""
UNB = "glorfindel/providers/azure/unblock.py"
_R = "tests/unit/test_invariant_regressions.py"

MUTANTS = [
    ("M5850", "the unblock no longer looks by its hash for the block of a NIC in quarantine whose original NSG is "
     "unknown: its pair on another NIC's NSG of the VM left there, unsaid (I3 said, INV12)", UNB,
     "                # here for that NIC's names alone: the rule stayed there unsaid. Looked for by its hash, as a "
     "bare one.\n"
     "                if t0[\"nic_id\"].rstrip(\"/\").lower() not in known:\n",
     "                # here for that NIC's names alone: the rule stayed there unsaid. Looked for by its hash, as a "
     "bare one.\n"
     "                if False:\n"),
]

TESTS = {
    "M5850": f"{_R}::test_inv12_the_block_of_a_card_whose_original_is_unknown_is_looked_for_by_its_hash",
}
