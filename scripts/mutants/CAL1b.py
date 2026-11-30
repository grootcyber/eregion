"""CAL1b (#1382; Jonathan, 30/11): the learned threshold (CAL1) holds its last raise when the store is unreadable,
and a lowering accepted lapses after 90 days. Each mutant takes a piece back: the store unreadable, the raise let go
(M8836); the gate's computation (M8837) or the watch's pass (M8838) keeping nothing; a kept raise outliving a table
that no longer raises (M8839); a kept raise under the base read, the base brought down (M8840); a value out of
(0, 1.01] (M8841) or another action's raise (M8842) read; a lowering accepted that never lapses (M8843), nor one
no date says (M8844); a lapsed lowering never proposed again (M8845); a lowering lapsed before its 90 days (M8846);
a date in the future keeping an acceptance in force (M8847). After the review: a raise dated in the future read
as malformed, the threshold down to the base (M8860); an absent store letting the raise go (M8861); `decide` in
dry-run keeping the raise (M8862); a process of another base removing the watch's raise (M8863). M8836–M8847,
M8860–M8863, measured by tests/unit/test_threshold_hold.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
HOLD = "glorfindel/threshold_hold.py"
LT = "glorfindel/learned_threshold.py"
AGENT = "glorfindel/agent.py"
_T = "tests/unit/test_threshold_hold.py::"

MUTANTS = [
    ("M8836", "the store unreadable, the base comes back: the last raise let go (CAL1b)", HOLD,
     '    if kept is not None and kept["value"] > base + _EPS:\n',
     "    if False:\n"),
    ("M8837", "the gate's computation keeps no raise (CAL1b)", LT,
     '    if keep and (unwritten := hold.follow(action, said["raised"], base, now)):     # CAL1b: never in dry-run\n'
     '        etat["raise_unwritten"] = unwritten\n',
     ""),
    ("M8838", "the watch's pass keeps no raise (CAL1b)", LT,
     "        if unwritten := threshold_hold.follow(action, raised, base, now):      # CAL1b: the last raise kept\n"
     '            done.setdefault("unwritten", {})[action] = unwritten\n',
     ""),
    ("M8839", "a kept raise outlives a table that no longer raises (CAL1b)", HOLD,
     "            path(action).unlink(missing_ok=True)\n",
     "            pass\n"),
    ("M8840", "a kept raise under the base is read: the base brought down (CAL1b)", HOLD,
     '    if kept is not None and kept["value"] > base + _EPS:\n',
     "    if kept is not None:\n"),
    ("M8841", "a kept raise out of (0, 1.01] is read (CAL1b)", HOLD,
     "            or not 0 < value <= ABOVE_ALL + _EPS\n",
     ""),
    ("M8842", "another action's kept raise is read (CAL1b)", HOLD,
     '            or raw.get("action") != action\n',
     ""),
    ("M8843", "a lowering accepted never lapses (CAL1b)", HOLD,
     "    if at is not None and now - at < KEEP:\n",
     "    if True:\n"),
    ("M8844", "a lowering accepted that no date says never lapses (CAL1b)", HOLD,
     "    if at is not None and now - at < KEEP:\n",
     "    if at is None or now - at < KEEP:\n"),
    ("M8845", "a lapsed lowering still blocks its card: never proposed again (CAL1b)", LT,
     "            if threshold_hold.lapsed(c, _field(c), now) is None:\n"
     "                return True\n"
     "            continue                           # lapsed after 90 days: proposed again while the table holds it\n",
     "            return True\n"),
    ("M8846", "a lowering accepted lapses after 30 days, not 90 (CAL1b)", HOLD,
     "KEEP = timedelta(days=90)          # a lowering accepted acts this long, then is proposed again\n",
     "KEEP = timedelta(days=30)\n"),
    ("M8847", "a date in the future dates an acceptance: in force for ever (CAL1b)", HOLD,
     "    return at if now is None or at <= now + SKEW else None\n",
     "    return at\n"),
    # Round 2 (the review of f65a54e2): M8860–M8863.
    ("M8860", "a kept raise dated in the future read as malformed: the base under the raise (CAL1b, review)", HOLD,
     '            or _when(raw.get("at")) is None):\n',
     '            or _when(raw.get("at"), now) is None):\n'),
    ("M8861", "an absent card store read as an empty table: the raise let go (CAL1b, review)", LT,
     "        hold.absent(action, base, now)                           # CAL1b: an absent store never lets a raise go\n",
     ""),
    ("M8862", "decide in dry-run keeps the raise: written by a --dry-run watch or respond (CAL1b, review)", AGENT,
     'keep=not state.get("dry_run"))   # CAL1, CAL1b\n',
     "keep=True)   # CAL1, CAL1b\n"),
    ("M8863", "a process of another base removes the watch's kept raise (CAL1b, review)", HOLD,
     "        elif escalations._STORE.exists() and _same_base(action, base):\n",
     "        elif escalations._STORE.exists():\n"),
]
TESTS = {
    "M8836": f"{_T}test_an_unreadable_store_after_a_raise_holds_the_last_raise_and_says_it",
    "M8837": f"{_T}test_an_unreadable_store_after_a_raise_holds_the_last_raise_and_says_it",
    "M8838": f"{_T}test_the_watch_s_pass_keeps_the_raise_too",
    "M8839": f"{_T}test_the_store_readable_again_the_table_decides_and_the_kept_raise_follows",
    "M8840": f"{_T}test_a_kept_raise_never_lowers_the_base",
    "M8841": f"{_T}test_a_malformed_raise_is_unreadable_never_zero",
    "M8842": f"{_T}test_a_malformed_raise_is_unreadable_never_zero",
    "M8843": f"{_T}test_a_lowering_accepted_lapses_after_90_days_and_its_card_comes_back",
    "M8844": f"{_T}test_an_acceptance_without_its_date_is_dated_by_its_card_or_lapses_at_once",
    "M8845": f"{_T}test_a_lowering_accepted_lapses_after_90_days_and_its_card_comes_back",
    "M8846": f"{_T}test_a_lowering_accepted_less_than_90_days_ago_acts_as_before",
    "M8847": f"{_T}test_an_acceptance_without_its_date_is_dated_by_its_card_or_lapses_at_once",
    "M8860": f"{_T}test_a_raise_dated_in_the_future_is_held_still",
    "M8861": f"{_T}test_an_absent_store_never_lets_a_raise_go",
    "M8862": f"{_T}test_decide_in_dry_run_keeps_nothing",
    "M8863": f"{_T}test_a_raise_is_removed_only_under_its_own_base",
}
