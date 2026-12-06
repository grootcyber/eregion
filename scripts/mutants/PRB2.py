"""PRB2 (#1804): a deny of an isolation or a block whose write raised (a 429 after it landed, its answer lost) is
read: not absent — present, or the read failing too —, it is counted in the placement's `applied`, so the partial
state (the isolation's) or entry (the block's) names it; one already on the NSG when the plan read it is the
earlier hold's, not counted — a refused write never turns a held state partial (L1V's sequence, #864). M1927–M1929,
measured by tests/unit/test_landed_rule.py and the frozen L1V sequence of tests/unit/test_invariant_regressions.py."""
RULE = "glorfindel/providers/azure/landed.py"
_L = "tests/unit/test_landed_rule.py"
_V = "tests/unit/test_invariant_regressions.py::test_an_isolation_left_on_a_former_address_is_said_gone_not_bypassed"

_READ = '        if not had and conn._rule_state(nsg_rg, nsg_name, name) != "absent":\n'

MUTANTS = [
    ("M1927", "the write that raised never read: a deny landed under a 429 counted nowhere, no state or entry "
              "naming it — a block of the Internet that never expires, an isolation the console never sees (PRB2)",
     RULE, _READ, "        if False:\n"),
    ("M1928", "a deny whose write raised counted only when read present: a read that fails too leaves it on the "
              "NSG, named by nothing (PRB2)", RULE,
     _READ, '        if not had and conn._rule_state(nsg_rg, nsg_name, name) == "present":\n'),
    ("M1929", "a rule there before the refused write counted as this write's: a held isolation turned partial, "
              "never reasserted again, its disappearance unsaid (PRB2, L1V)", RULE,
     _READ, '        if conn._rule_state(nsg_rg, nsg_name, name) != "absent":\n'),
]
TESTS = {"M1927": _L, "M1928": _L, "M1929": f"{_L} {_V}"}
