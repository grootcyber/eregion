"""N1228c (#2207): the oracle of a lift cut off (I9). `_release` counts it not started when all it wrote is the
probation's ports rule (LEV4 §7.5), every deny still there. M10154 takes the exception off (the night's false alarm);
M10155–M10157 let off a lift that took a deny or a NIC off, or turned a deny; M10158 one already under way; M10159 one
that was not cut off. M10154–M10159 of the lot's range (M10154–M10163)."""
_TI = "tests/unit/test_invariants.py"
_REG = "tests/unit/test_invariant_regressions.py::"
_SEQ = f"{_REG}test_n1228c_a_lift_cut_off_at_the_probations_ports_leaves_the_isolation_kept"
_ORACLE = f"{_REG}test_n1228c_the_oracle_still_refuses_an_isolation_put_back_mid_release"
_OFF = ("        elif err is not None and not under_way and "
        "_only_the_probations_ports(self.fake.journal[writes:]):\n")
_ALL = ('    return all(e["op"] == "rule.write" and e["rule"].startswith("glorfindel-probation-") '
        'for e in entries)\n')

MUTANTS = [
    ("M10154", "a lift cut off at the probation's ports rule counted under way: the isolation the reassertion rightly "
     "puts back read as a release undone (N1228c)", _TI, _OFF, "        elif False:\n"),
    ("M10155", "any lift cut off let off, a deny already taken off: the reassertion may undo it (N1228c, I9)",
     _TI, _ALL, "    return True\n"),
    ("M10156", "a NIC already taken out of our quarantine read as nothing lifted (N1228c, I9)", _TI, _ALL,
     _ALL.replace("for e in entries)", 'for e in entries if e["op"].startswith("rule."))')),
    ("M10157", "any rule of ours written let off, a deny turned into an allow with it (N1228c, I9)", _TI, _ALL,
     _ALL.replace("glorfindel-probation-", "glorfindel-")),
    ("M10158", "a lift already under way, cut off again at the ports rule, counted not started (N1228c, I9)",
     _TI, _OFF, _OFF.replace("not under_way and ", "")),
    ("M10159", "a lift that wrote the ports rule alone without being cut off counted not started (N1228c, I9)",
     _TI, _OFF, _OFF.replace("err is not None and ", "")),
]
TESTS = {"M10154": _SEQ, "M10155": f"{_SEQ} {_ORACLE}", "M10156": _ORACLE, "M10157": _ORACLE,
         "M10158": _ORACLE, "M10159": _ORACLE}
