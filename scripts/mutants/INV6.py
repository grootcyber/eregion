"""INV6 (#1672): the two U1 INV5's shrinking met, both oracles', both on the probation's ports rule (LEV4, #1583, from
v0.7.6 on). U1a: a live VM's probation, its NIC's address moved, keeps its rule where it stood (`displaced`, said,
never moved — LEV4 r2) until its end; the machine never ended one, and its teardown wanted the VM that took the old
address back to its whole design — it ends each live VM's probation now (§6.4). U1b: a deleted VM's probation rule
is an orphan (§7.3), taken off by the sweep; the oracle didn't know the probation's prefix. What the code owes in
both stays measured: its end takes off a rule said displaced (glorfindel/probation.py), its sweep reads the
probation's prefix (glorfindel/providers/azure/probation_rule.py). M9024, M9025.
Measured by the sequences frozen in tests/unit/test_invariant_regressions.py (INV6); M9025 also where nobody took
the old address (INV6 r1): the teardown reads the rule by its name, not the code's `ended`.
"""
PROB = "glorfindel/probation.py"
RULE = "glorfindel/providers/azure/probation_rule.py"
_R = "tests/unit/test_invariant_regressions.py"

MUTANTS = [
    ("M9024", "the orphan sweep's prefixes without the probation's: a deleted VM's ports rule, aimed at an address "
              "another VM took, left on its NSG — that VM's administration ports closed from the Internet for "
              "good, unsaid (INV6, U1b)", RULE,
     'OURS_PREFIXES = ("glorfindel-iso-", "glorfindel-block-", PROBATION_PREFIX)\n',
     'OURS_PREFIXES = ("glorfindel-iso-", "glorfindel-block-")\n'),
    ("M9025", "the probation's end leaves a ports rule said displaced: its NIC's address moved, the rule stays on "
              "the address another VM took, the probation said ended (INV6, U1a)", PROB,
     '    where = placements(state)\n',
     '    where = [] if (state.get("ports_rule") or {}).get("displaced_at") else placements(state)\n'),
]

TESTS = {
    "M9024": f"{_R}::test_inv6_the_sweep_takes_off_a_deleted_vms_probation_rule_and_says_it",
    "M9025": f"{_R}::test_inv6_a_probation_whose_nic_moved_ends_and_frees_the_vm_that_took_its_address "
             f"{_R}::test_inv6_a_probation_whose_nic_moved_ends_with_its_rule_off_though_nobody_took_its_address",
}
