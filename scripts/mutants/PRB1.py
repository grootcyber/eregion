"""PRB1 (#1802): the probation's ports rule whose write raised (a 429 after it landed, its answer lost; or a
suspended probation's rule of the same name standing there already) is read: not absent — present, or the read
failing too —, it is left on the NSG and said left, the state keeping it named; never taken off (r1: the
reassertion's rule put back would go too, the administration ports open again), never said « cancelled » while
it stands, abandoned then forgotten (I7, the 0.8.0 release gate's seed 954205983). M1976–M1979, measured by
tests/unit/test_probation_ports.py and the frozen sequences of tests/unit/test_invariant_regressions.py."""
RULE = "glorfindel/providers/azure/probation_rule.py"
_P = "tests/unit/test_probation_ports.py"
_R = ("tests/unit/test_invariant_regressions.py::"
      "test_prb1_seed_954205983_a_probation_rule_landed_under_a_429_stays_named_and_its_end_takes_it_off")

_READ = '                read = {n: self._rule_state(p["nsg_rg"], p["nsg_name"], n) for n in p["names"]}\n'
_KEPT = '                        for n, s in read.items() if s != "absent"]\n'

MUTANTS = [
    ("M1976", "the write that raised never read: a rule landed under a 429 left on the NSG, its placement said "
              "cancelled, nothing naming it any more (PRB1)", RULE,
     _READ, "                read = {}\n"),
    ("M1977", "a rule whose write raised kept only when read present: a read that fails too says it cancelled "
              "while it stands (PRB1)", RULE,
     _KEPT, '                        for n, s in read.items() if s == "present"]\n'),
    ("M1978", "a rule whose write raised taken off with the writes that answered: the reassertion's rule put "
              "back goes, the administration ports open again from the Internet (PRB1 r1)", RULE,
     _KEPT, _KEPT + "                written += [p] if kept else []\n"),
    ("M1979", "the rules left on purpose not said left: the state says « cancelled » a rule that stands (PRB1)",
     RULE,
     '        left = (self.remove_probation_rule("", written).get("failed") or []) + list(kept or [])\n',
     '        left = self.remove_probation_rule("", written).get("failed") or []\n'),
]
TESTS = {"M1976": f"{_P} {_R}", "M1977": _P, "M1978": _P, "M1979": f"{_P} {_R}"}
