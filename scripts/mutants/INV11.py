"""INV11 (#2000): a block written again under the NIC's other pair of names keeps the deny of the pair it replaces
that holds another NIC's address of the VM — that NIC given the old address —, which the replacement, scoped to the
NIC's own, never holds: every allow after it counts, not only those before the replacement (I5, the nights from
11/12).

M5842–M5843 of the lot's range M5842–M5849."""
BLOCKS = "glorfindel/providers/azure/blocks.py"
NSG = "glorfindel/providers/azure/nsg.py"
_R = "tests/unit/test_invariant_regressions.py"

MUTANTS = [
    ("M5842", "a block written again weighs its dropped deny against its replacement's number alone: the deny holding "
     "another NIC's address of the VM taken off, that NIC opened (I5, INV11)", BLOCKS,
     "                                                           (t[\"private_ips\"] or []) if ip_scoped else None):\n",
     "                                                           None):\n"),
    ("M5843", "the guard counts only the allows before the replacement's number, even for a deny holding an address "
     "the replacement never holds (I5, INV11)", NSG,
     "    if beyond:                  # replaced by nothing for that address: every allow after it (INV11)\n",
     "    if False:\n"),
]

TESTS = {
    "M5842": f"{_R}::test_inv11_a_block_written_again_keeps_the_deny_that_holds_the_vms_other_nic",
    "M5843": (f"{_R}::test_a_deny_holding_an_address_its_replacement_never_holds_counts_every_allow_after_it "
              f"{_R}::test_inv11_a_block_written_again_keeps_the_deny_that_holds_the_vms_other_nic"),
}
