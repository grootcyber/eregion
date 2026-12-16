"""INV14 (#2012): the reset's search for the block of a NIC it leaves in our quarantine, its original unreadable.
INV12's review (Opus 5.5) saw it out of its range: the unblock looks for such a NIC's block by its hash on every NSG
(INV12, `_unplaced_blocks`), the reset did not — `_away_split` searched bare NICs alone, `_mates_swept` (INV2) the
isolation's pairs alone. INV12's sequence ended by a reset instead of the unblock: the turned rule left unnamed (I3
said, red on v0.7.0, v0.8.0, v0.8.5). Its blocks are looked for by their hash now (`_away_split`, `originals`).
Taken away from the reset (M5981), the name search for those NICs (M5982), their listing failure unsaid (M5983), or
their isolation's rules searched too, the NIC still in our quarantine (M5984), or the search by their older names
(SEC-H) skipping them, a pair under such a name left unsaid (M5985): a test goes red.

M5981–M5985 of the lot's range M5981–M5990."""
AWAY = "glorfindel/providers/azure/away.py"
SWEEP = "glorfindel/providers/azure/sweep.py"
_R = "tests/unit/test_invariant_regressions.py"
_Q = "tests/unit/test_reset_left_quarantine.py"

MUTANTS = [
    ("M5981", "the reset no longer looks by its hash for the block of a NIC it leaves in our quarantine, its original "
     "unreadable: its pair on the NSG it carried left there, a turned one unsaid (I3 said, INV14)", SWEEP,
     "                                      recorded=recorded, originals=originals,   # INV14: one left unknown\n",
     "                                      recorded=recorded,\n"),
    ("M5982", "the reset's search by name of a block skips the NICs whose original is unreadable (INV14)", AWAY,
     "                    t0 = next((t for t in bare + unplaced if name.lower() in {\n"
     "                        n for b in self._placement_rule_bases(prefix, vm_name, t[\"nic_short\"],\n",
     "                    t0 = next((t for t in bare if name.lower() in {\n"
     "                        n for b in self._placement_rule_bases(prefix, vm_name, t[\"nic_short\"],\n"),
    ("M5983", "a listing that fails no longer says the block of a NIC whose original is unreadable unlooked for: "
     "nothing found read as nothing there (A0, INV14)", AWAY,
     "                    (unplaced, \"NSG d'origine illisible, son blocage non cherché\"))\n",
     "                    ([], \"NSG d'origine illisible, son blocage non cherché\"))\n"),
    ("M5984", "the isolation's rules of a NIC the reset leaves in our quarantine, its original unreadable, looked for "
     "by its hash and taken off too: what may hold it when it is put back by hand, gone (INV14)", AWAY,
     "        for t0 in bare:\n"
     "            for b in self._placement_rule_bases(\"glorfindel-iso\", vm_name, t0[\"nic_short\"], t0[\"nic_id\"]):\n",
     "        for t0 in bare + unplaced:\n"
     "            for b in self._placement_rule_bases(\"glorfindel-iso\", vm_name, t0[\"nic_short\"], t0[\"nic_id\"]):\n"),
    ("M5985", "the reset's search of a block by its older names (SEC-H) skips the NICs whose original is unreadable: "
     "a pair under such a name, never taken off on its name alone, left unsaid (I3 said, INV14)", AWAY,
     "                        t0 = next((t for t in bare + unplaced if name.lower() in {\n"
     "                            n for b in self._older_rule_bases(prefix, vm_name, t[\"nic_short\"],\n",
     "                        t0 = next((t for t in bare if name.lower() in {\n"
     "                            n for b in self._older_rule_bases(prefix, vm_name, t[\"nic_short\"],\n"),
]

TESTS = {
    "M5981": f"{_R}::test_inv14_the_reset_looks_for_the_block_of_a_card_whose_original_is_unknown",
    "M5982": f"{_R}::test_inv14_the_reset_looks_for_the_block_of_a_card_whose_original_is_unknown",
    "M5983": f"{_Q}::test_an_unreadable_listing_says_the_block_unlooked_for",
    "M5984": f"{_Q}::test_an_unreadable_original_keeps_the_nic_in_quarantine",
    "M5985": f"{_Q}::test_a_block_under_an_older_name_of_a_nic_whose_original_is_unknown_is_left_and_said",
}
