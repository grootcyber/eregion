"""DJA1b (#1386; Jonathan, 30/11: « la sentinelle de production compte au réel »): the breaker of the actions —
an exercise on the sentinel of production counts to the real, a card bound to its trip, each alert says its
perimeter, an unreadable state said. Each mutant takes a piece back: an exercise believed whatever the zone
(M8848); the zone's word ignored by the count (M8849); the budget's rule unreadable read as an exercise
(M8850); a card of an earlier trip that gives its incident back to the new one (M8851); a card naming no trip
that gives back (M8852); the breaker's word never in the approval's answer (M8853); the exercises' alert said
« the whole fleet » (M8854); Discord's fields without the perimeter (M8855); an unreadable state not said
(M8856); the next card of that trip silent on it (M8857); a key given back in one count replaying a card of
the other (M8858); TO JUDGE filing a sentinel's card with the exercises (M8859); after the review, a card
held again keeping its first trip (M8872), an unreadable state's alert titled « the exercises » (M8873) or
saying one count suspended (M8874).
M8848–M8859, M8872–M8874, measured by tests/unit/test_action_breaker.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
BREAKER = "glorfindel/action_breaker.py"
APPROVAL = "glorfindel/approval.py"
ESCALATIONS = "glorfindel/escalations.py"
BOT = "glorfindel/bot.py"
PAGE = "eregion_console/static/glorfindel.js"

_T = "tests/unit/test_action_breaker.py::"

MUTANTS = [
    ("M8848", "an exercise believed whatever the zone: the sentinel of production counts to the exercises (DJA1b)",
     BREAKER,
     "        return model_budget.envelope_of(signal, read_source=lambda _data: (source, \"\"))[0]\n",
     "        return EXERCISE\n"),
    ("M8849", "the zone's word ignored by the count: an exercise on the sentinel drawn on the exercises (DJA1b)",
     BREAKER,
     "    if m.get(\"envelope\") == REAL:          # DJA1b: an exercise the zone does not believe\n",
     "    if False:\n"),
    ("M8850", "the budget's rule unreadable read as an exercise: the safe side lost (DJA1b)", BREAKER,
     "    except Exception:          # the rule itself unreadable: the real (the safe side)\n        return REAL\n",
     "    except Exception:\n        return EXERCISE\n"),
    ("M8851", "a card of an earlier trip gives its incident back to the new trip (DJA1b)", BREAKER,
     "                stale = _stale(held, env[\"trip\"])\n",
     "                stale = \"\"\n"),
    ("M8852", "a card naming no trip gives its incident back (DJA1b)", BREAKER,
     "    if mine and mine == now_id:\n",
     "    if not mine or mine == now_id:\n"),
    ("M8853", "the breaker's word never in the approval's answer: a card of an earlier trip silent (DJA1b)",
     APPROVAL,
     "    return {**verification, \"breaker\": breaker_said} if breaker_said else verification\n",
     "    return verification\n"),
    ("M8854", "the exercises' alert said « the whole fleet » (DJA1b)", ESCALATIONS,
     "    if etype == \"action_breaker_tripped\" and (e or {}).get(\"source\") == \"exercise\":\n",
     "    if False:\n"),
    ("M8855", "Discord's fields say the type's label alone: the exercises' alert « on the whole fleet » (DJA1b)",
     BOT,
     "    type_label = escalation_label(esc)                               # DJA1b: the breaker's alert says its count\n",
     "    type_label = _ESCALATION_LABELS.get(esc.get(\"escalation_type\", \"\"), \"\")\n"),
    ("M8856", "an unreadable state not said: no new approval asked on the alert nor the card (DJA1b)", BREAKER,
     "        said_why = (f\"{UNREADABLE_WORDS} — {why}; both counts are held tripped, the incidents given back and the \"\n",
     "        said_why = (f\"the breaker's state is unreadable ({why}): both counts are held tripped, \"\n"),
    ("M8857", "the next card of a trip from an unreadable state silent on it, its count said 0 (DJA1b)", BREAKER,
     "        why = str(trip[\"why\"]) if str(trip[\"id\"]).endswith(\"-u\") else \"\"    # DJA1b: tripped by an unreadable state\n",
     "        why = \"\"\n"),
    ("M8858", "a key given back in one count replays a card of the other (DJA1b)", BREAKER,
     "             and (envelope_of(held_of(e)), str(held_of(e).get(\"motif\") or \"\")) in allowed\n",
     "             and str(held_of(e).get(\"motif\") or \"\") in {k for _n, k in allowed}\n"),
    ("M8859", "TO JUDGE files a sentinel's card with the exercises, by its source alone (DJA1b)", PAGE,
     "    && (c.breaker_envelope || (c.exercise ? 'exercise' : 'real')) === _judgeHeld);\n",
     "    && (c.exercise ? 'exercise' : 'real') === _judgeHeld);\n"),
    ("M8872", "a card held again under the next trip keeps its first trip: its approval refused (DJA1b, review)",
     ESCALATIONS,
     "                    e[\"breaker\"] = dict(breaker)\n",
     "                    pass\n"),
    ("M8873", "an unreadable state read by an exercise titles its alert « the exercises » (DJA1b, review)", BREAKER,
     "            self._alert(alert, REAL if str(alert.get(\"id\") or \"\").endswith(\"-u\") else env)\n",
     "            self._alert(alert, env)\n"),
    ("M8874", "the alert of an unreadable state says one count suspended, the other keeping its own (DJA1b, review)",
     BREAKER,
     "    both = str(trip.get(\"id\") or \"\").endswith(\"-u\")      # DJA1b: a state read unreadable trips both counts\n",
     "    both = False\n"),
]

TESTS = {
    "M8848": f"{_T}test_an_exercise_on_the_production_sentinel_counts_to_the_real",
    "M8849": f"{_T}test_an_exercise_on_the_production_sentinel_counts_to_the_real",
    "M8850": f"{_T}test_the_rule_of_the_model_budget_unreadable_counts_to_the_real",
    "M8851": f"{_T}test_a_card_of_a_trip_acknowledged_then_tripped_again_gives_nothing_back",
    "M8852": f"{_T}test_a_card_naming_no_trip_gives_nothing_back",
    "M8853": f"{_T}test_a_card_of_an_earlier_trip_approved_gives_nothing_back_to_the_next",
    "M8854": f"{_T}test_the_two_alerts_say_their_perimeter",
    "M8855": f"{_T}test_the_two_alerts_say_their_perimeter",
    "M8856": f"{_T}test_an_unreadable_state_says_a_new_approval_is_needed_and_nothing_resumes",
    "M8857": f"{_T}test_an_unreadable_state_says_a_new_approval_is_needed_and_nothing_resumes",
    "M8858": f"{_T}test_a_key_given_back_in_one_count_never_replays_a_card_of_the_other",
    "M8859": f"{_T}test_to_judge_and_the_page_file_a_sentinel_card_with_the_real",
    "M8872": f"{_T}test_a_card_held_again_under_the_next_trip_names_it_and_gives_back",
    "M8873": f"{_T}test_an_unreadable_state_read_by_an_exercise_alerts_the_whole_fleet",
    "M8874": f"{_T}test_an_unreadable_state_read_by_an_exercise_alerts_the_whole_fleet",
}
