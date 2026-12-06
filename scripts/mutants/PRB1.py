"""PRB1 (#1802): the probation's ports rule whose write raised after landing (a 429 after it, its answer lost)
is taken off by the rollback with the writes that answered — read not absent (present, or the read failing
too); never left on the NSG while the state says it « cancelled », abandoned then forgotten, nothing naming it
any more (I7, the 0.8.0 release gate's seed 954205983). M1976–M1977, measured by
tests/unit/test_probation_ports.py and the frozen sequences of tests/unit/test_invariant_regressions.py."""
RULE = "glorfindel/providers/azure/probation_rule.py"
_P = "tests/unit/test_probation_ports.py"
_R = "tests/unit/test_invariant_regressions.py::test_prb1_seed_954205983_a_probation_rule_landed_under_a_429_is_taken_off"

MUTANTS = [
    ("M1976", "the rollback takes off only the writes that answered: a rule landed under a 429 left on the NSG, "
              "its placement said cancelled, nothing naming it any more (PRB1)", RULE,
     '                if any(self._rule_state(p["nsg_rg"], p["nsg_name"], n) != "absent" for n in p["names"]):\n',
     "                if False:\n"),
    ("M1977", "a rule whose write raised taken off only when read present: a read that fails too leaves it on "
              "the NSG (PRB1)", RULE,
     '                if any(self._rule_state(p["nsg_rg"], p["nsg_name"], n) != "absent" for n in p["names"]):\n',
     '                if any(self._rule_state(p["nsg_rg"], p["nsg_name"], n) == "present" for n in p["names"]):\n'),
]
TESTS = {"M1976": f"{_P} {_R}", "M1977": _P}
