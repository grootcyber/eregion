"""INV12 (#2007): the two I3 of the mutant tranches' unmutated machine (seeds 773729937 and 637057342, from 14/12).
A product's: the unblock of a VM whose NIC sits in quarantine, its original NSG unknown, looked for that NIC's block
nowhere — its pair on another NIC's NSG of the VM, read there for that NIC's names alone, stayed unsaid; it is looked
for by its hash on every NSG now, as a bare NIC's (`_unplaced_blocks`, M5850). An oracle's: a block unsure of its
precedence whose check said `verified` was allowed only where each NIC sat in our intact quarantine or had no allow
by tag before a deny of ours on its way; it is allowed now where the NIC is cut off with every tag holding the
attacker (`_tags_hold_the_attacker`). Taken away (M5851) or the worst world given back as it is (M5852), the frozen
sequence or the helper's test go red; what the widened oracle must still catch stays measured: a check that proves a
NIC an allow by tag precedes (M5853).

M5850–M5853 of the lot's range M5850–M5859."""
UNB = "glorfindel/providers/azure/unblock.py"
VERIFY = "glorfindel/providers/azure/verify_block.py"
_I = "tests/unit/test_invariants.py"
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
    ("M5851", "the oracle's third way to be sealed taken away: a block unsure of its precedence whose check says "
     "`verified`, each NIC cut off whatever the tag holds, judged false again (I3, INV12)", _I,
     "                    or n[\"id\"].rsplit(\"/\", 1)[-1] not in worst for n in self._nics(vm))\n",
     "                    for n in self._nics(vm))\n"),
    ("M5852", "the oracle's worst world given back as it is: a tag's membership read as the fake's, never as "
     "holding the attacker (INV12)", _I,
     "        if str(r.get(\"access\", \"\")).lower() != \"allow\" or not any(_unsure_tag(v) for v in values):\n",
     "        if True:\n"),
    ("M5853", "an allow by tag on the threat port, its membership unknown, before the block's deny on a NIC's path "
     "read as nothing: that NIC proven, the check `verified` where the attacker may pass (I3, what INV12's oracle must "
     "still catch)", VERIFY,
     "                    if found is None or self._threat_open(found) and not _bypass_certain(found):\n"
     "                        # An allow by tag on the threat port, its membership unknown (ISO4b): never `True`, nor\n"
     "                        # « bypassed » — the precedence unknown, the rule named.\n"
     "                        nic_unknown.append(f'{p[\"nsg_rg\"]}/{p[\"nsg_name\"]}')\n"
     "                        maybe += [f for f in _bypass_unsure(found or []) if f not in maybe]\n"
     "                    elif self._threat_open(found):\n",
     "                    if found is None:\n"
     "                        # An allow by tag on the threat port, its membership unknown (ISO4b): never `True`, nor\n"
     "                        # « bypassed » — the precedence unknown, the rule named.\n"
     "                        nic_unknown.append(f'{p[\"nsg_rg\"]}/{p[\"nsg_name\"]}')\n"
     "                        maybe += [f for f in _bypass_unsure(found or []) if f not in maybe]\n"
     "                    elif self._threat_open(found) and _bypass_certain(found):\n"),
]

TESTS = {
    "M5850": f"{_R}::test_inv12_the_block_of_a_card_whose_original_is_unknown_is_looked_for_by_its_hash",
    "M5851": f"{_R}::test_inv12_a_block_unsure_of_its_precedence_is_verified_where_each_card_is_cut_off_whatever_the_tag",
    "M5852": f"{_R}::test_inv12_every_tag_holds_the_attacker_in_the_worst_world",
    "M5853": _I,
}
