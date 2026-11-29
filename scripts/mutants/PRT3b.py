"""PRT3b (#1316): the budget of the gate without a hole — the real's part of each minute, the count lost, the
account shared. Each mutant takes a piece back: an exercise's call counted in the graves' room again, a real
grave held behind a real ordinary that took the exercise's place (M8436); the exercises' part never checked,
a part wider than the graves' room let through (M8437); a part read below the graves' room (M8438); the hold
said at each detection, not once an episode (M8439); the count deleted counted from zero beside a journal
that holds the day (M8440); the count unreadable without a journal counted from zero, not full but for the
graves' reserve (M8441); another watch's calls not read before a decision (M8442); a line of Annatar's
planner counted in the buckets it names, a forged one on the real (M8443).
M8436–M8443, measured by tests/unit/test_model_budget_share.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
DQ = "glorfindel/decision_queue.py"
MB = "glorfindel/model_budget.py"
MJ = "glorfindel/model_journal.py"

_T = "tests/unit/test_model_budget_share.py::"

MUTANTS = [
    ("M8436", "an exercise's call counted in the graves' room again: a real grave waits behind the exercises and a "
     "real ordinary (PRT3b)", DQ,
     "            self._reserved[ticket] = (reserve, cls == LOW or exercise, floor)\n",
     "            self._reserved[ticket] = (reserve, cls == LOW, floor)\n"),
    ("M8437", "the exercises' part never checked: a part wider than the graves' room lets the exercise through "
     "(PRT3b)", DQ,
     "        over = ex + reserve > part\n",
     "        over = False\n"),
    ("M8438", "a part for the real read below the graves' room: the exercise let into it (PRT3b)", DQ,
     "    return value if floor <= value <= per_min - 1 else floor\n",
     "    return value if 0 <= value <= per_min - 1 else floor\n"),
    ("M8439", "the exercise held said at each detection held, not once an episode (PRT3b)", DQ,
     "        if not self._ex_said:\n",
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
}
