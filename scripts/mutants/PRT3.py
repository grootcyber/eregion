"""PRT3 (#1308): the gate that sorts — the order of the grave ones that wait, the exceptions proposed after three
false alarms (glorfindel/decision_queue.py, glorfindel/gate_exceptions.py). Each mutant takes a piece back: the
proposal at the second false alarm (M8390), the seven days that never end (M8391), the jump of volume that never
breaks (M8392), a grave technique neither breaking nor kept from the exception (M8393), a different motif that
never breaks (M8394), an exercise set aside (M8395), an unreadable state taken for an empty one and rewritten
(M8396), the order blind to the level (M8397) or to the already handled (M8398), the level before the gravity
(M8399), a detection set aside unsaid in the journal (M8400), a refusal taken as an acceptance (M8401). And the
review's: an address read as « # » (M8428), a sudo line with ENV= given a motif (M8429), the users sudo ran as left
out of the motif (M8430), a waiter back late losing its age (M8431), a card folded outside a decision never mixed
(M8432), a refusal forgotten past fifty ends (M8433), a proposal closed without an answer waiting for ever (M8434),
the base of the volume read on the occurrences, not their hourly rate (M8435). M8390–M8401 and M8428–M8435,
measured by tests/unit/test_gate_exceptions.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
GX = "glorfindel/gate_exceptions.py"
DQ = "glorfindel/decision_queue.py"

_T = "tests/unit/test_gate_exceptions.py::"

MUTANTS = [
    ("M8390", "an exception proposed at the second false alarm, not the third (PRT3, 29/11)", GX,
     "            if len(judged) < PROPOSE_AFTER:\n",
     "            if len(judged) < PROPOSE_AFTER - 1:\n"),
    ("M8391", "the seven days never end at the gate: an exception sets aside past its term (PRT3)", GX,
     '        expired = [k for k, x in mine.items() if now >= _parse(x["expires_at"])]\n',
     "        expired = []\n"),
    ("M8392", "a jump of volume never breaks it: a burst of the same command is set aside (PRT3)", GX,
     '            if len(recent) + 1 > VOLUME_FACTOR * x["base"]:\n',
     "            if False:\n"),
    ("M8393", "a grave technique neither breaks the VM's exceptions nor is kept from them (PRT3)", GX,
     "        if gravity(data) != LOW:\n",
     "        if False:\n"),
    ("M8394", "a different motif of its rule never breaks it: another command passes as the job's (PRT3)", GX,
     "        elif same and key not in same:\n",
     "        elif False:\n"),
    ("M8395", "an exercise's detection set aside: the injector's run measured with the exceptions (PRT3)", GX,
     '        elif key in same and _source(data) == "real":\n',
     "        elif key in same:\n"),
    ("M8396", "an unreadable state taken for an empty one: rewritten, what a human must read lost (PRT3)", GX,
     '        return None, f"{type(exc).__name__}"\n',
     '        return _fresh(now), ""\n'),
    ("M8397", "the order blind to the level: an essential VM's grave one waits behind a standard one (PRT3)", DQ,
     "        level = 0 if autonomy.level_of(vm) == ESSENTIAL else 1\n",
     "        level = 1\n"),
    ("M8398", "the order blind to the already handled: an incident's follow-up passes before a new one (PRT3)", DQ,
     "        handled = 1 if inc is not None and ttp and ttp in (inc.ttps or []) else 0\n",
     "        handled = 0\n"),
    ("M8399", "the level before the gravity: a grave one on an essential VM passes before a compromise (PRT3)", DQ,
     "        return (cls, level, handled, seq), first\n",
     "        return (level, cls, handled, seq), first\n"),
    ("M8400", "a detection set aside unsaid: no line of the journal, the report counts nothing (PRT3)", GX,
     '                _journal("set_aside", {**x, "key": key}, now, signal_id=str(data.get("signal_id") or ""))\n',
     ""),
    ("M8401", "a refusal taken as an acceptance: the exception lives seven days all the same (PRT3)", GX,
     '        elif answer == "accepted":\n',
     '        elif answer in ("accepted", "refused"):\n'),
    ("M8428", "an address, a host:port, a mode read as « # »: rsync to another host passes as the job's (PRT3 review)",
     GX, '    if not token.startswith("/") or token.startswith("/dev/") or any(c in token for c in ":@="):\n'
         '        return token\n',
     '    if not token.startswith("/") or token.startswith("/dev/") or any(c in token for c in ":@="):\n'
     '        return _DIGITS.sub("#", token)\n'),
    ("M8429", "a sudo line that hands on ENV= given a motif: LD_PRELOAD passes as the cron's (PRT3 review)", GX,
     '        if line is None or "ENV=" in line.fields:       # a variable handed on: never one motif with the job\'s\n',
     "        if line is None:\n"),
    ("M8430", "the users sudo ran as left out of the motif: USER=postgres passes as USER=root (PRT3 review)", GX,
     "        return line.account, f\"as {','.join(line.run_as) or '?'}, {tty}\", line.command\n",
     "        return line.account, tty, line.command\n"),
    ("M8431", "a waiter back late loses its arrival and its age: the 120 s no longer hold (PRT3 review)", DQ,
     "        for k in [k for k, w in self._waiting.items() if now > w[1] + ORDER_STALE_S + ORDER_AGE_S]:\n",
     "        for k in [k for k, w in self._waiting.items() if now > w[1] + ORDER_STALE_S]:\n"),
    ("M8432", "a card folded outside a decision never mixed: a queue full folds a line of another motif (PRT3 review)",
     GX, '        if not new and card.get("motif"):\n            card["motif_mixed"] = True\n', ""),
    ("M8433", "a refusal forgotten past fifty ends: the same exception proposed again at once (PRT3 review)", GX,
     '    return _parse(state["last_end"].get(key))\n',
     '    ends = [at for x in state["ended"] if x.get("key") == key and (at := _parse(x.get("ended_at")))]\n'
     "    return max(ends) if ends else None\n"),
    ("M8434", "a proposal closed without an answer waits for ever: never refused, never proposed again (PRT3 review)",
     GX, '        elif card.get("status") != "pending":\n', "        elif False:\n"),
    ("M8435", "the base read on the occurrences: a card judged a week late lifts the jump to 21 an hour (PRT3 review)",
     GX, "    base = min(hourly(e) for e in cards)\n",
     '    base = max(1, min(int(e.get("occurrences") or 1) for e in cards))\n'),
]
TESTS = {
    "M8390": _T + "test_two_false_alarms_propose_nothing_the_third_does",
    "M8391": _T + "test_the_seven_days_end_it_and_the_detection_goes_to_the_model",
    "M8392": _T + "test_a_jump_of_volume_breaks_it_beyond_three_times_its_base_in_an_hour",
    "M8393": _T + "test_a_grave_technique_is_never_set_aside_whatever_the_state_says",
    "M8394": _T + "test_a_different_motif_of_its_rule_breaks_it_and_goes_to_the_model",
    "M8395": _T + "test_an_exercise_detection_is_never_set_aside",
    "M8396": _T + "test_an_unreadable_state_sets_nothing_aside_is_never_rewritten_and_is_said",
    "M8397": _T + "test_the_level_ranks_the_grave_ones_that_wait_essential_first",
    "M8398": _T + "test_the_new_before_the_already_handled_at_equal_level",
    "M8399": _T + "test_the_gravity_first_always_a_compromise_on_a_standard_vm_before_a_grave_one_on_an_essential",
    "M8400": _T + "test_accepted_it_sets_aside_the_motif_seven_days_counted_never_silent",
    "M8401": _T + "test_refused_nothing_changes_and_it_is_proposed_again_only_after_three_new_false_alarms",
    "M8428": _T + "test_what_gives_a_power_is_never_normalized",
    "M8429": _T + "test_sudo_says_who_it_ran_as_and_whether_with_a_terminal_and_env_has_no_motif",
    "M8430": _T + "test_sudo_says_who_it_ran_as_and_whether_with_a_terminal_and_env_has_no_motif",
    "M8431": _T + "test_a_late_waiter_keeps_its_age_the_120_s_hold_even_when_it_comes_back_late",
    "M8432": _T + "test_a_card_folded_outside_a_decision_in_flight_is_mixed",
    "M8433": _T + "test_a_refusal_is_never_forgotten_after_fifty_other_ends",
    "M8434": _T + "test_a_proposal_closed_without_an_answer_is_a_refusal_said_and_listed_with_its_card",
    "M8435": _T + "test_the_base_is_the_lowest_hourly_rate_of_the_false_alarms",
}
