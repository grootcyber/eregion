"""ISO25 (#1730, I7 at the night's deep pass of 05/12: the oracle's, never the code's). A deny of ours in front of
our probation rule turned into an allow, for the VM given its address since, is kept and said (I5Q, as LEV4 wrote
it). Each mutant takes a piece of that back: the probation's prefix out of the code's turned rules, the deny taken
off unsaid and that VM's administration ports left to the attacker (M426); the card telling to put the probation
rule back as a deny, which would close those ports (M427); the card no longer naming the turned rule, the operator
left to guess which one waits behind the deny (M428). M426–M428, measured by tests/unit/test_invariant_regressions.py."""
TURNED = "glorfindel/providers/azure/turned.py"
_T = "tests/unit/test_invariant_regressions.py::"
_TEST = f"{_T}test_a_deny_in_front_of_a_turned_probation_rule_is_kept_said_then_lifted"

MUTANTS = [
    ("M426", "the probation's prefix out of our turned rules: a deny in front of it taken off, unsaid (ISO25, LEV4)",
     TURNED,
     '_TURNED_NAMES = ("glorfindel-iso-", "glorfindel-block-", "glorfindel-probation-")   # LEV4: said, never fixed\n',
     '_TURNED_NAMES = ("glorfindel-iso-", "glorfindel-block-")\n'),
    ("M427", "a turned probation rule « à remettre en refus »: its VM's administration ports closed (ISO25)", TURNED,
     '    back = (name.lower().startswith("glorfindel-block-") and not total)\n',
     '    back = (name.lower().startswith(("glorfindel-block-", "glorfindel-probation-")) and not total)\n'),
    ("M428", "the turned rule a kept deny waits behind no longer named on the card (ISO25)", TURNED,
     '    return (f"notre règle {name} ({nsg_key.rsplit(\'/\', 1)[-1]}), retournée en autorisation par quelqu\'un, "\n',
     '    return (f"notre règle ({nsg_key.rsplit(\'/\', 1)[-1]}), retournée en autorisation par quelqu\'un, "\n'),
]
TESTS = {
    "M426": _TEST,
    "M427": _TEST,
    "M428": _TEST,
}
