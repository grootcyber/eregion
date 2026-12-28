"""N1228a (#2205): the oracle of an acknowledged block drift. A rule of the block intact as the last pass left it,
narrowed before the acknowledgement, written since by another VM's block and holding again never ends the episode: no
card said it gone. M10134 puts the defect back; M10135 lets it off gone again; M10136 lets off a rule a card said gone;
M10137 and M10138 let off a rule the last pass tells nothing of. A pass played beside another operation (the review of
#2210): M10139 leaves the reading of the pass before as it was, M10141 empties it, M10142 keeps a rule written meanwhile.
M10134–M10139, M10141 and M10142 of the lot's range (M10134–M10143); M10140 is N1228d's."""
_TI = "tests/unit/test_invariants.py"
_REG = "tests/unit/test_invariant_regressions.py::"
_SEQ = f"{_REG}test_n1228a_a_rule_no_card_said_gone_never_ends_an_acknowledged_episode"
_ORACLE = f"{_REG}test_n1228a_the_oracle_lets_off_only_a_rule_intact_at_the_pass_and_now"
_OFF = "        absent -= {k for k in absent if passed.get(k) == INTACT and now.get(k) == INTACT}\n"
_RACE = f"{_REG}test_n1228a_a_pass_in_a_race_leaves_only_what_it_can_only_have_read_intact"
_RACED = "        if held is not None:\n            self._passed_in_a_race(held, writes)\n"
_CUT = "                            if not _is_busy(vm)} if fault is None and err is None else {}\n"

MUTANTS = [
    ("M10134", "a rule no card said gone, written since the acknowledgement, ends its episode: a card demanded for "
     "what the operator has acknowledged (N1228a)", _TI, _OFF, ""),
    ("M10135", "a rule intact at the pass, written since, gone again, let off: a new disappearance counted said "
     "(N1228a)", _TI, _OFF, "        absent -= {k for k in absent if passed.get(k) == INTACT}\n"),
    ("M10136", "a rule the card said gone, written since, let off: what is still gone counted said (N1228a, L1G)",
     _TI, _OFF, "        absent -= {k for k in absent if now.get(k) == INTACT}\n"),
    ("M10137", "a pass under a fault keeps the hold of the pass before: a rule gone since then let off (N1228a)",
     _TI, _CUT, _CUT.replace("else {}", 'else getattr(self, "passed_hold", {})')),
    ("M10138", "a VM the pass skipped, its lock held, read as left intact by it: a rule its card said gone let off "
     "(N1228a, L1Qs)", _TI, _CUT, _CUT.replace("if not _is_busy(vm)}", "}")),
    ("M10139", "a pass beside another operation leaves the pass before's reading: a rule its card said gone let off "
     "(N1228a)", _TI, _RACED, ""),
    ("M10141", "a pass beside another operation empties the reading: a rule intact all along ends the acknowledged "
     "episode, N1228a again", _TI, _RACED, "        if held is not None:\n            self.passed_hold = {}\n"),
    ("M10142", "a rule written while the pass ran beside it kept as read intact: what the pass read is unknown (N1228a)",
     _TI, "if state == INTACT and k not in written\n", "if state == INTACT\n"),
]
TESTS = {"M10134": f"{_SEQ} {_ORACLE}", "M10135": _ORACLE, "M10136": _ORACLE, "M10137": _ORACLE, "M10138": _ORACLE,
         "M10139": f"{_RACE}[narrowed_before]", "M10141": f"{_SEQ}[raced-batch_first] {_RACE}[intact_all_along]",
         "M10142": f"{_RACE}[written_meanwhile]"}
