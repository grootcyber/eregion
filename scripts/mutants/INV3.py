"""INV3 (#1468): the release gate's counterexample of the 0.7.3 (L1, seed 797519177): a merged block entry names one
rule on two NSGs (the subnet's, where the block moved, and its NIC's own); said gone by name on one, acknowledged, the
other's turned since read « no worse » — the same names gone, its signature read there both times — and the block
stayed gone in silence. The check says now the rules it read gone by NSG (`rules_gone`), the card keeps them
(`gone_at`), a rule more gone on its NSG is worse. M9045 has the check say none; M9046 has `_worse` read them not;
M9047 has `drift_meet` drop them from a baseline met; M9048 lets them into a cycle's record (what the model sees). From the review: M9049 leaves the other side of a pair
unnoted beside an absent one; M9050 reads a card from before the record as « nothing gone by NSG ».
Measured by the sequence of tests/unit/test_invariant_regressions.py (INV3) and tests/unit/test_reassert.py."""
_REG = "tests/unit/test_invariant_regressions.py"
_RA = "tests/unit/test_reassert.py"

MUTANTS = [
    ("M9045", "the block's check notes no rule read gone by NSG: a merged entry's rule turned on the subnet's NSG, "
              "said gone by name on its NIC's own, reads « no worse » — left gone in silence (INV3, L1)",
     "glorfindel/providers/azure/gone_by_nsg.py",
     '    cache.setdefault(_GONE, set()).update(f"{nsg_rg}/{nsg_name}/{n}".lower() for n in names)\n',
     "    cache.setdefault(_GONE, set())\n"),
    ("M9046", "a rule more gone on its own NSG is not worse than the card: by the names alone, as before (INV3, L1)",
     "glorfindel/reassert_said.py",
     '                or ("gone_at" in said and set(now.get("gone_at") or []) - set(said["gone_at"]))\n',
     "                or False\n"),
    ("M9047", "a baseline met drops the rules gone by NSG: after a pass better on one side, a rule gone again on "
              "its NSG reads « no worse » (INV3)",
     "glorfindel/reassert_cards.py",
     '               if "gone_at" in said and "gone_at" in now else {})}\n',
     "               if False else {})}\n"),
    ("M9048", "the rules read gone by NSG go into a cycle's record — what the model sees (INV3)",
     "glorfindel/response/policy.py",
     '_REASSERTION_ONLY = ("rules_seen", "rules_gone")\n',
     '_REASSERTION_ONLY = ("rules_seen",)\n'),
    ("M9049", "beside a side absent, the other side of the pair, there and turned, is not noted gone: intact at the "
              "card, turned since, read « no worse » (INV3, review)",
     "glorfindel/providers/azure/verify_block.py",
     "            _note_gone(cache, nsg_rg, nsg_name, missing + altered_sides(names, found, ip, ips))   # its other side too\n",
     "            _note_gone(cache, nsg_rg, nsg_name, missing)\n"),
    ("M9050", "a card from before the record by NSG read « nothing gone by NSG »: every card acknowledged before the "
              "update said again (INV3, review)",
     "glorfindel/reassert_said.py",
     '                or ("gone_at" in said and set(now.get("gone_at") or []) - set(said["gone_at"]))\n',
     '                or (set(now.get("gone_at") or []) - set(said.get("gone_at") or []))\n'),
]
TESTS = {
    "M9045": f"{_REG} -k inv3",
    "M9049": f"{_REG} -k inv3_the_check",
    "M9050": f"{_RA} -k from_before_the_record",
    "M9046": f"{_REG} -k inv3",
    "M9047": f"{_RA} -k baseline_met",
    "M9048": f"{_RA} -k reassertions_alone",
}
