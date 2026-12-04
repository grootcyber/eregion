"""ENQ5d (#1301; Jonathan, 29/11: « la photo part seule »): the snapshot the rule's ceiling allows goes alone
on a gap of the enquiry; the isolation stays a card that says the gaps (the run of 29/11 on Imladris, T1486 in
`loop`). Each mutant takes a piece back: the telemetry guard judging the model's isolation again, before the
ceiling (M8334); the guard skipped where no ceiling plays, a disruptive action the rule allows passing a gap
(M8335); the ceiling's card without the gaps (M8336); the snapshot let go whatever held it (M8337); the
gaps said in today's words, not the enquiry's (M8338); the snapshot held on a gap (M8339).
M8334–M8339, measured by tests/unit/test_rule_ceiling.py and tests/unit/test_enquiry_production.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
AGENT = "glorfindel/agent.py"
CEILING = "glorfindel/rule_ceiling.py"

_C = "tests/unit/test_rule_ceiling.py::"
_P = "tests/unit/test_enquiry_production.py::"

MUTANTS = [
    ("M8334", "the order put back: the telemetry guard judges the model's isolation, the snapshot held on a gap (ENQ5d)", "glorfindel/guards.py",     # POL1: the entry « telemetry » moved before « rule_ceiling »
     ('    Guard("telemetry", f"{A}:_apply_telemetry_guard", ("decision", "telemetry_gaps"),\n          "a disruptive action decided while a query of the enquiry failed (G2, ENQ5d)", _p(MODEL), "telemetry"),\n',
      '    Guard("rule_ceiling", f"{A}:_apply_rule_ceiling", ("decision", "signal", "telemetry_gaps", "enquete", "by"),\n'),
     ('',
      '    Guard("telemetry", f"{A}:_apply_telemetry_guard", ("decision", "telemetry_gaps"),\n          "a disruptive action decided while a query of the enquiry failed (G2, ENQ5d)", _p(MODEL), "telemetry"),\n    Guard("rule_ceiling", f"{A}:_apply_rule_ceiling", ("decision", "signal", "telemetry_gaps", "enquete", "by"),\n')),
    ("M8335", "the telemetry guard only where the ceiling played: a disruptive action the rule allows passes a gap (ENQ5d)", "glorfindel/guards.py",     # POL1: the telemetry's entry reads the ceiling
     ('    Guard("telemetry", f"{A}:_apply_telemetry_guard", ("decision", "telemetry_gaps"),\n',
      'def order(path: str) -> tuple[Guard, ...]:\n'),
     ('    Guard("telemetry", "glorfindel.guards:_telemetry_if_ceiling", ("decision", "telemetry_gaps", "ceiling"),\n',
      'def _telemetry_if_ceiling(d, gaps, ceiling):\n    from glorfindel.agent import _apply_telemetry_guard\n    _apply_telemetry_guard(d, gaps if ceiling else [])\n\n\ndef order(path: str) -> tuple[Guard, ...]:\n')),
    ("M8336", "the ceiling's card without the gaps: the isolation approved on evidence never read (ENQ5d)", AGENT,
     "    return rule_ceiling.said_with_gaps(record, gaps, enquete)\n",
     "    return record\n"),
    ("M8337", "the snapshot the ceiling allows let go whatever held it: a low confidence's hold released (ENQ5d)", "glorfindel/guards.py",     # POL1: the telemetry's entry reads the ceiling
     ('    Guard("telemetry", f"{A}:_apply_telemetry_guard", ("decision", "telemetry_gaps"),\n',
      'def order(path: str) -> tuple[Guard, ...]:\n'),
     ('    Guard("telemetry", "glorfindel.guards:_telemetry_then_lift", ("decision", "telemetry_gaps", "ceiling"),\n',
      'def _telemetry_then_lift(d, gaps, ceiling):\n    from glorfindel.agent import _apply_telemetry_guard\n    _apply_telemetry_guard(d, gaps)\n    d["escalate"] = d["escalate"] and not ceiling\n\n\ndef order(path: str) -> tuple[Guard, ...]:\n')),
    ("M8338", "the ceiling's card says the gaps in today's words, never each with its state in `loop` (ENQ5d)", CEILING,
     "    interrupteur.dire_trous(probe, enquete or {})\n",
     "    pass\n"),
    ("M8339", "the snapshot held on a gap by the telemetry guard (ENQ5d)", AGENT,
     "    if d[\"action\"] not in _DISRUPTIVE_AUTONOMOUS or not gaps:\n",
     "    if d[\"action\"] not in _DISRUPTIVE_AUTONOMOUS | {\"snapshot\"} or not gaps:\n"),
]

TESTS = {
    "M8334": f"{_C}test_with_a_gap_the_snapshot_goes_alone_and_the_isolation_card_says_the_gaps",
    "M8335": f"{_C}test_with_a_gap_a_rule_without_a_ceiling_keeps_its_isolation_held",
    "M8336": f"{_C}test_with_a_gap_the_snapshot_goes_alone_and_the_isolation_card_says_the_gaps",
    "M8337": f"{_C}test_with_a_gap_and_a_low_confidence_the_confidence_holds_as_before",
    "M8338": f"{_P}test_the_snapshot_the_ceiling_allows_goes_alone_on_a_gap_and_the_isolation_card_says_the_gaps",
    "M8339": f"{_C}test_with_a_gap_the_snapshot_goes_alone_and_the_isolation_card_says_the_gaps",
}
