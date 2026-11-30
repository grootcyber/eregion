"""PRT3b (#1316): the budget of the gate without a hole — the real's part of each minute, the count lost, the
account shared. Each mutant takes a piece back: an exercise's call counted in the graves' room again, a real
grave held behind a real ordinary that took the exercise's place (M8436); the exercises' part never checked,
a part wider than the graves' room let through (M8437); a part read below the graves' room (M8438); the hold
said at each detection, not once an episode (M8439); the count deleted counted from zero beside a journal
that holds the day (M8440); the count unreadable without a journal counted from zero, not full but for the
graves' reserve (M8441); another watch's calls not read before a decision (M8442); a line of Annatar's
planner counted in the buckets it names, a forged one on the real (M8443). From its review (#1318): the card of
an exercise held written under the gate's lock (M8487); an exercise larger than its part let through, its reserve
cut (M8488); the journal not written, nothing refused (M8489); a line torn by a full disk stuck to the next
(M8490); a forged line counted at its word (M8491); the journal back in ~/.glorfindel, which the console, the
bot and the restore executor write (M8492); the zone ignored by the gate's reading (M8493); an episode measured
from its first hold, one card a minute during a campaign (M8494). From its second review (#1318): the ceiling
lowered by its variable (M8515); a ceiling raised kept from the low class's room, an exercise of `loop` still out
(M8516); an exercise that cannot reach the model never said (M8517), nor on a card at the start (M8518); the
ceiling to set said wrong (M8519); its card that says « waits » and « widen the real's part » (M8520); the
notice in a field of the gate, said by another call's thread (M8521); the ceiling's variable never read (M8522).
From its third review (#1318): a variable of the model's budget left out of the watch's service in
docker-compose.yml, set in host.env and never reaching the watch (M8547–M8553); the watch's start broken by the
card of the exercises' reach (M8554).
M8436–M8443, M8487–M8494, M8515–M8522, M8547–M8554, measured by tests/unit/test_model_budget_share.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
DQ = "glorfindel/decision_queue.py"
SPEND = "eregion_core/model_spend.py"
MB = "glorfindel/model_budget.py"
MJ = "glorfindel/model_journal.py"
DISPATCH = "glorfindel/watch/dispatch.py"
COMPOSE = "docker-compose.yml"

_T = "tests/unit/test_model_budget_share.py::"

MUTANTS = [
    ("M8436", "an exercise's call counted in the graves' room again: a real grave waits behind the exercises and a "
     "real ordinary (PRT3b)", DQ,
     "            self._reserved[ticket] = (reserve, cls == LOW or exercise, floor)\n",
     "            self._reserved[ticket] = (reserve, cls == LOW, floor)\n"),
    ("M8437", "the exercises' part never checked: a part wider than the graves' room lets the exercise through "
     "(PRT3b)", DQ,
     "        elif ex + share > part:\n",
     "        elif False:\n"),
    ("M8438", "a part for the real read below the graves' room: the exercise let into it (PRT3b)", DQ,
     "    return value if floor <= value <= per_min - 1 else floor\n",
     "    return value if 0 <= value <= per_min - 1 else floor\n"),
    ("M8439", "the exercise held said at each detection held, not once an episode (PRT3b)", DQ,
     "        if now - self._ex_last_held >= EXERCISE_EPISODE_S:\n",
     "        if True:\n"),
    ("M8440", "the count deleted counted from zero beside a journal that holds the day (PRT3b)", MB,
     "        if read.present:\n",
     "        if False:\n"),
    ("M8441", "the count unreadable without a journal counted from zero, not full but for the graves' reserve "
     "(PRT3b)", MB,
     "            self._fill(state)\n",
     "            pass\n"),
    ("M8442", "another watch's calls not read before a decision: two watches spend the account twice (PRT3b)", MB,
     "            self._critical_count = count\n            self._roll()\n            self._sync()\n",
     "            self._critical_count = count\n            self._roll()\n"),
    ("M8443", "a line of Annatar's planner counted in the buckets it names: a forged line spends the real "
     "(PRT3b)", MJ,
     "                    out.calls.append((_PLANNER_KEYS, parsed[2] if parsed else None))\n",
     "                    out.calls.append((parsed[1] if parsed else _PLANNER_KEYS, parsed[2] if parsed else None))\n"),
    # The review of PRT3b (#1318).
    ("M8487", "the card of an exercise held written under the gate's lock: a real grave waits on its webhook "
     "(PRT3b, review)", DQ,
     "            said.append(why)\n",
     "            said.append(why) if self.on_exercise_held is None else self.on_exercise_held(why)\n"),
    ("M8488", "an exercise larger than its part let through: its reserve cut, the part passed by its draws "
     "(PRT3b, review)", DQ,
     "        if share > part:\n",
     "        if False:\n"),
    ("M8489", "the journal not written, nothing refused: what is spent lives in memory alone, a restart loses it "
     "(PRT3b, review)", MB,
     "                    alerts += self._unjournaled(written)\n",
     "                    log.warning(\"model budget: call not journaled (%s)\", written)\n"),
    ("M8490", "a line torn by a full disk stuck to the next: a call lost from the journal (PRT3b, review)", SPEND,
     "            if size and os.pread(fd, 1, size - 1) != b\"\\n\":\n",
     "            if False:\n"),
    ("M8491", "a line counted at its word: one forged line pauses the real, two make an infinite sum (PRT3b, "
     "review)", SPEND,
     "None if usd is None else min(float(usd), LINE_MAX_USD)\n",
     "None if usd is None else float(usd)\n"),
    ("M8492", "the watches' journal back in ~/.glorfindel, which the console, the bot and the restore executor "
     "write (PRT3b, review)", MJ,
     "    return Path(raw).expanduser() if raw else model_spend.watch_dir()\n",
     "    return Path(raw).expanduser() if raw else Path.home() / \".glorfindel\" / \"model_calls\"\n"),
    ("M8493", "the zone ignored by the gate's reading: an exercise believed in production (PRT3b, review)", MB,
     "    if zone not in _ZONES:\n        return REAL, \"\"\n    return EXERCISE, run\n",
     "    return EXERCISE, run\n"),
    # The second review of PRT3b (#1318).
    ("M8515", "the ceiling's variable lowers it: room taken from the real (PRT3b, review 2)", DQ,
     "    return value if value >= MODEL_CALLS_PER_MIN else MODEL_CALLS_PER_MIN\n",
     "    return value if value >= 1 else MODEL_CALLS_PER_MIN\n"),
    ("M8516", "a ceiling raised kept from the low class's room: an exercise of `loop` still never fits (PRT3b, "
     "review 2)", DQ,
     "        self.low_per_min = (LOW_CALLS_PER_MIN + max(0, self.per_min - MODEL_CALLS_PER_MIN)\n",
     "        self.low_per_min = (LOW_CALLS_PER_MIN\n"),
    ("M8517", "an exercise that cannot reach the model never said (PRT3b, review 2)", DQ,
     "        if share <= part:\n            return \"\"\n",
     "        if True:\n            return \"\"\n"),
    ("M8518", "the watch's start says it, but no card (PRT3b, review 2)", DISPATCH,
     "                _dq.say_exercise_held(why, dry_run=dry_run)\n",
     "                pass\n"),
    ("M8519", "the ceiling to set said without the real's part: set so, the exercises still never fit (PRT3b, "
     "review 2)", DQ,
     "{CALLS_ENV} to at least {self.real_per_min + share}",
     "{CALLS_ENV} to at least {share}"),
    ("M8520", "the card of an exercise that cannot reach the model says it waits, and to widen the real's part "
     "(PRT3b, review 2)", DQ,
     "    if why.startswith(UNREACHABLE):\n",
     "    if False:\n"),
    ("M8521", "the notice of an exercise held in a field of the gate: another call's thread says it (PRT3b, "
     "review 2)", DQ,
     "        said: list = []\n",
     "        said: list = self.__dict__.setdefault(\"_said\", [])\n"),
    ("M8522", "the ceiling's variable never read: an exercise of `loop` never reaches the model (PRT3b, review 2)",
     DQ,
     "        self.per_min = calls_per_min() if per_min is None else per_min\n",
     "        self.per_min = MODEL_CALLS_PER_MIN if per_min is None else per_min\n"),
    ("M8494", "an episode measured from its first hold: one card a minute during a campaign (PRT3b, review)", DQ,
     "            said.append(why)\n        self._ex_last_held = now\n",
     "            said.append(why)\n            self._ex_last_held = now\n"),
    # The third review of PRT3b (#1318).
    ("M8547", "GLORFINDEL_MODEL_CALLS_PER_MIN left out of the watch's service: set in host.env, it never reaches the watch "
     "(PRT3b, review 3)", COMPOSE,
     "      GLORFINDEL_MODEL_CALLS_PER_MIN: ${GLORFINDEL_MODEL_CALLS_PER_MIN:-}\n", ""),
    ("M8548", "GLORFINDEL_MODEL_REAL_CALLS_PER_MIN left out of the watch's service: set in host.env, it never reaches the watch "
     "(PRT3b, review 3)", COMPOSE,
     "      GLORFINDEL_MODEL_REAL_CALLS_PER_MIN: ${GLORFINDEL_MODEL_REAL_CALLS_PER_MIN:-}\n", ""),
    ("M8549", "GLORFINDEL_MODEL_JOURNAL_DIR left out of the watch's service: set in host.env, it never reaches the watch "
     "(PRT3b, review 3)", COMPOSE,
     "      GLORFINDEL_MODEL_JOURNAL_DIR: ${GLORFINDEL_MODEL_JOURNAL_DIR:-}\n", ""),
    ("M8550", "GLORFINDEL_MODEL_REAL_USD_PER_DAY left out of the watch's service: set in host.env, it never reaches the watch "
     "(PRT3b, review 3)", COMPOSE,
     "      GLORFINDEL_MODEL_REAL_USD_PER_DAY: ${GLORFINDEL_MODEL_REAL_USD_PER_DAY:-}\n", ""),
    ("M8551", "GLORFINDEL_MODEL_EXERCISE_USD_PER_DAY left out of the watch's service: set in host.env, it never reaches the watch "
     "(PRT3b, review 3)", COMPOSE,
     "      GLORFINDEL_MODEL_EXERCISE_USD_PER_DAY: ${GLORFINDEL_MODEL_EXERCISE_USD_PER_DAY:-}\n", ""),
    ("M8552", "GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN left out of the watch's service: set in host.env, it never reaches the watch "
     "(PRT3b, review 3)", COMPOSE,
     "      GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN: ${GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN:-}\n", ""),
    ("M8553", "the part of a VM and the price of an unknown call left out of the watch's service (PRT3b, "
     "review 3)", COMPOSE,
     "      GLORFINDEL_MODEL_VM_USD_PER_DAY: ${GLORFINDEL_MODEL_VM_USD_PER_DAY:-}\n"
     "      GLORFINDEL_MODEL_UNKNOWN_CALL_USD: ${GLORFINDEL_MODEL_UNKNOWN_CALL_USD:-}\n", ""),
    ("M8554", "the card of the exercises' reach not guarded: a disk full keeps the watch from starting (PRT3b, "
     "review 3)", DISPATCH,
     "            try:                            # the watch always starts: a card that cannot be written is said\n"
     "                _dq.say_exercise_held(why, dry_run=dry_run)\n"
     "            except Exception as exc:\n"
     "                console.print(f\"[bold red]exercises' reach: card not recorded \"\n"
     "                              f\"({_esc_markup(type(exc).__name__)})[/bold red]\")\n",
     "            _dq.say_exercise_held(why, dry_run=dry_run)\n"),
]
TESTS = {
    "M8436": f"{_T}test_the_exercise_never_takes_the_graves_room_a_real_grave_finds_it_beside_a_real_ordinary",
    "M8437": f"{_T}test_a_wider_part_for_the_real_holds_the_exercise_sooner",
    "M8438": f"{_T}test_the_real_s_part_reads_from_the_graves_room_to_one_below_the_ceiling",
    "M8439": f"{_T}test_an_exercise_held_is_said_once_an_episode_and_its_low_ones_on_their_card",
    "M8440": f"{_T}test_a_count_deleted_is_rebuilt_from_the_journal_of_the_day_and_said_once",
    "M8441": f"{_T}test_a_count_unreadable_without_a_journal_is_full_but_for_the_graves_reserve",
    "M8442": f"{_T}test_two_watches_on_one_journal_count_each_other",
    "M8443": f"{_T}test_annatar_s_planner_counts_in_the_exercises_envelope_alone_whatever_its_lines_say",
    "M8487": f"{_T}test_the_card_of_an_exercise_held_is_written_outside_the_gate_s_lock",
    "M8488": f"{_T}test_an_exercise_larger_than_its_part_never_calls_and_says_why",
    "M8489": f"{_T}test_the_journal_not_written_counts_the_day_full_but_for_the_graves_reserve_said_once",
    "M8490": f"{_T}test_a_line_torn_by_a_full_disk_never_sticks_to_the_next",
    "M8491": f"{_T}test_a_forged_line_weighs_one_call_at_most_and_never_an_infinite_sum",
    "M8492": f"{_T}test_the_watches_journal_is_in_the_watch_s_own_directory_never_in_glorfindel_s_state",
    "M8493": f"{_T}test_exercise_of_reads_the_window_and_the_zone_through_its_real_reader",
    "M8494": f"{_T}test_an_episode_ends_after_a_minute_without_a_hold_never_once_a_minute_in_a_campaign",
    "M8515": f"{_T}test_the_ceiling_s_variable_only_ever_raises_it",
    "M8516": f"{_T}test_a_ceiling_raised_lets_an_exercise_of_loop_through_and_the_real_grave_keeps_its_room",
    "M8517": f"{_T}test_in_loop_at_the_defaults_the_start_says_the_ceiling_to_set_on_its_line_and_a_card",
    "M8518": f"{_T}test_in_loop_at_the_defaults_the_start_says_the_ceiling_to_set_on_its_line_and_a_card",
    "M8519": f"{_T}test_in_loop_at_the_defaults_the_start_says_the_ceiling_to_set_on_its_line_and_a_card",
    "M8520": f"{_T}test_the_card_of_an_exercise_too_large_says_the_ceiling_to_set_never_to_wait",
    "M8521": f"{_T}test_the_notice_of_an_exercise_held_is_said_by_its_own_call_never_by_another_s_thread",
    "M8522": f"{_T}test_a_ceiling_raised_lets_an_exercise_of_loop_through_and_the_real_grave_keeps_its_room",
    **{f"M{n}": f"{_T}test_each_variable_of_the_model_s_budget_reaches_the_watch_alone" for n in range(8547, 8554)},
    "M8554": f"{_T}test_the_start_never_breaks_on_the_card_of_the_exercises_reach",
}
