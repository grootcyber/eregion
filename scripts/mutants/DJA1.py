"""DJA1 (#1307; Jonathan, 23/11 and 29/11, and the evening of 29/11: two counts, the re-arm at 15 min): the
breaker of the actions — beyond 5 isolations or blocks gone alone in 15 minutes on the whole fleet, the
disruptive autonomy is suspended, critical objects included; a card « is it real? » gives its incident back.
Each mutant takes a piece back: the sixth let go (M8380); the window that never slides (M8381); a decision
another gate held asked, its hold lifted (M8382); the held action's card of another type, never « held:
action breaker » (M8383); an alert for every action held, not one a trip (M8384); the snapshot counted and
held (M8385); the approval that gives nothing back (M8386); any incident given back lets every other go
(M8387); the breaker re-armed only after 15 min with nothing held, a source no one controls suspending the
fleet for good (M8388); an unreadable state read as a fresh count (M8389); a source `unknown` counted with
the exercises (M8444); one count for the real and the exercises (M8445); a card that cannot be settled
never verified (M8446); a card's try kept in memory only, tried again after a restart (M8447); the replay
without the approval's guard (M8448); a card refused tried at every pass (M8449); a count held of the wrong
type read as a count (M8450); a moment out of any plausible range read as a moment (M8451).
M8380–M8389, M8444–M8451, measured by tests/unit/test_action_breaker.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
BREAKER = "glorfindel/action_breaker.py"
AGENT = "glorfindel/agent.py"
APPROVAL = "glorfindel/approval.py"

_T = "tests/unit/test_action_breaker.py::"

MUTANTS = [
    ("M8380", "the sixth isolation in 15 min goes alone: the threshold read as « at most 6 » (DJA1)", BREAKER,
     "        if not trip and counted(env, now) < THRESHOLD:\n",
     "        if not trip and counted(env, now) <= THRESHOLD:\n"),
    ("M8381", "the window never slides: every action of the file counts, 30 min of them (DJA1)", BREAKER,
     "    return sum(1 for a in env[\"actions\"] if not a.get(\"exempt\") and now - a[\"at\"] < WINDOW_S)\n",
     "    return sum(1 for a in env[\"actions\"] if not a.get(\"exempt\"))\n"),
    ("M8382", "a decision another gate held is asked: counted, and its hold replaced by the breaker's (DJA1)",
     BREAKER,
     "    if breaker is None or d[\"escalate\"] or d[\"action\"] not in COUNTED:\n",
     "    if breaker is None or d[\"action\"] not in COUNTED:\n"),
    ("M8383", "the held action's card of another type: never « held: action breaker » (DJA1)", AGENT,
     "    \"breaker\": action_breaker.HELD_TYPE,     # DJA1: past the breaker of the actions, a card « is it real? »\n",
     ""),
    ("M8384", "an alert for every action held, not one a trip (DJA1)", BREAKER,
     "        if trip is None or trip.get(\"acknowledged\"):\n",
     "        if True:\n"),
    ("M8385", "the snapshot counted and held by the breaker: the photo no longer goes alone (DJA1)", BREAKER,
     "COUNTED = frozenset({\"isolate_vm\", \"block_suspicious_ip\"})\n",
     "COUNTED = frozenset({\"isolate_vm\", \"block_suspicious_ip\", \"snapshot\"})\n"),
    ("M8386", "the approval of a held card gives nothing back: its incident stays held (DJA1)", APPROVAL,
     "    breaker_said = action_breaker.approved(esc)\n",
     "    breaker_said = \"\"\n"),
    ("M8387", "any incident given back lets every other go alone: another incident never trips it again (DJA1)",
     BREAKER,
     "        if trip and m[\"key\"] in env[\"allowed\"]:\n",
     "        if trip and env[\"allowed\"]:\n"),
    ("M8388", "re-armed only after 15 min with nothing held: a burst that goes on suspends the fleet for good (DJA1)",
     BREAKER,
     "    if trip and now - trip[\"at\"] >= WINDOW_S:\n",
     "    if trip and now - trip[\"last_held\"] >= WINDOW_S:\n"),
    ("M8389", "an unreadable state read as a fresh count: a corrupt file releases the breaker (DJA1)", BREAKER,
     "        raise Unreadable(\"its file is unreadable (JSON)\") from None\n",
     "        return _fresh()\n"),
    ("M8444", "a source `unknown` counted with the exercises: the real's safe side lost (DJA1)", BREAKER,
     "    return EXERCISE if m.get(\"source\") == EXERCISE else REAL\n",
     "    return REAL if m.get(\"source\") == REAL else EXERCISE\n"),
    ("M8445", "one count for the real and the exercises: a burst of exercises holds the real (DJA1)", BREAKER,
     "        env = envelope_of(m)\n",
     "        env = REAL\n"),
    ("M8446", "a replayed card that cannot be settled is never verified (DJA1)", BREAKER,
     "    except Exception as exc:          # SEC-B: the action is done; the card stays open, said\n",
     "    except ZeroDivisionError as exc:\n"),
    ("M8447", "a card's try kept in memory only: after a restart, tried again (DJA1)", BREAKER,
     "    why = _mark_tried(cid, now)\n",
     "    why = \"\"\n"),
    ("M8448", "the replay without the approval's guard: a card older than 2 h, a restore since, run alone (DJA1)",
     BREAKER,
     "    why = why or approval.approval_refusal(card, vm) or (\"\" if approval.in_perimeter(rid) else\n",
     "    why = why or (\"\" if approval.in_perimeter(rid) else\n"),
    ("M8449", "a card refused tried at every pass (DJA1)", BREAKER,
     "             and str(e.get(\"id\") or \"\") not in tried and str(e.get(\"id\") or \"\") not in _TRIED]\n",
     "             ]\n"),
    ("M8450", "a count held of the wrong type read as a count (DJA1)", BREAKER,
     "                         and _count(t.get(\"held\")) and isinstance(t.get(\"acknowledged\"), bool)\n",
     "                         and isinstance(t.get(\"acknowledged\"), bool)\n"),
    ("M8451", "a moment out of any plausible range read as a moment (DJA1)", BREAKER,
     "            and _MIN_TS <= v <= _MAX_TS)\n",
     "            )\n"),
]

TESTS = {
    "M8380": f"{_T}test_five_go_alone_on_the_fleet_and_the_sixth_is_held",
    "M8381": f"{_T}test_the_window_slides",
    "M8382": f"{_T}test_only_what_goes_alone_counts",
    "M8383": f"{_T}test_the_sixth_isolation_becomes_a_card_that_says_why",
    "M8384": f"{_T}test_one_critical_alert_a_trip",
    "M8385": f"{_T}test_the_snapshot_still_goes_alone_when_tripped",
    "M8386": f"{_T}test_approved_its_actions_run_and_its_incident_acts_alone_again",
    "M8387": f"{_T}test_an_action_of_another_incident_trips_it_again",
    "M8388": f"{_T}test_the_breaker_rearms_15_minutes_after_its_trip_and_trips_again_with_a_new_alert",
    "M8389": f"{_T}test_a_corrupt_state_holds_and_is_written_tripped",
    "M8444": f"{_T}test_a_source_unknown_counts_to_the_real",
    "M8445": f"{_T}test_a_burst_of_exercises_never_holds_a_real_action",
    "M8446": f"{_T}test_a_card_that_cannot_be_settled_is_verified_all_the_same",
    "M8447": f"{_T}test_a_card_refused_is_tried_once_even_after_a_restart",
    "M8448": f"{_T}test_each_guard_of_the_replay_refuses_and_calls_nothing",
    "M8449": f"{_T}test_a_card_refused_is_tried_once_even_after_a_restart",
    "M8450": f"{_T}test_a_state_of_the_right_shape_with_wrong_fields_holds",
    "M8451": f"{_T}test_a_state_of_the_right_shape_with_wrong_fields_holds",
}
