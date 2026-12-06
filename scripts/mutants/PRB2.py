"""PRB2 (#1804): a deny of an isolation or a block whose write raised (a 429 after it landed, its answer lost) is
read: not absent — present, or the read failing too —, it is counted in the placement's `applied`, so the partial
state (the isolation's) or entry (the block's) names it. Only what nothing names yet: one already on the NSG when
the plan read it is the earlier hold's, not counted (L1V's sequence, #864); and a failure on the first NIC whose
rules counted the state names already on that NSG (a put-back of the reassertion, landed under a 429) leaves that
state whole, the error bare — written partial, the hold was never reasserted again (the review of PRB2, M1909).
M1927–M1929 and M1909, measured by tests/unit/test_landed_rule.py and the frozen L1V sequence of
tests/unit/test_invariant_regressions.py."""
RULE = "glorfindel/providers/azure/landed.py"
_L = "tests/unit/test_landed_rule.py"
_V = "tests/unit/test_invariant_regressions.py::test_an_isolation_left_on_a_former_address_is_said_gone_not_bypassed"

_READ = '        if not had and conn._rule_state(nsg_rg, nsg_name, name) != "absent":\n'
_NAMED = "    return bool(applied) and all(n.lower() in names for n in applied)\n"

MUTANTS = [
    ("M1927", "the write that raised never read: a deny landed under a 429 counted nowhere, no state or entry "
              "naming it — a block of the Internet that never expires, an isolation the console never sees (PRB2)",
     RULE, _READ, "        if False:\n"),
    ("M1928", "a deny whose write raised counted only when read present: a read that fails too leaves it on the "
              "NSG, named by nothing (PRB2)", RULE,
     _READ, '        if not had and conn._rule_state(nsg_rg, nsg_name, name) == "present":\n'),
    ("M1929", "a rule there before the refused write counted as this write's: a state invented from a write that "
              "made nothing, a held isolation turned partial (PRB2, L1V)", RULE,
     _READ, '        if conn._rule_state(nsg_rg, nsg_name, name) != "absent":\n'),
    ("M1909", "a put-back of the reassertion landed under a 429 counted though its state names it already: a hold "
              "whole written partial, never reasserted again, its next disappearance neither put back nor said "
              "(PRB2's review)", RULE, _NAMED, "    return False\n"),
]
TESTS = {"M1927": _L, "M1928": _L, "M1929": f"{_L} {_V}", "M1909": _L}
