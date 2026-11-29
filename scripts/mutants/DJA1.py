"""DJA1 (#1307; Jonathan, 23/11 and 29/11): the breaker of the actions — beyond 5 isolations or blocks gone
alone in 15 minutes on the whole fleet, the disruptive autonomy is suspended, critical objects included; a card
« is it real? » gives its incident back. Each mutant takes a piece back: the sixth let go (M8380); the window
that never slides (M8381); a decision another gate held asked, its hold lifted (M8382); the held action's
card of another type, never « held: action breaker » (M8383); an alert for every action held, not
one a trip (M8384); the snapshot counted and held (M8385); the approval that gives nothing back (M8386); any
incident given back lets every other go (M8387); the breaker re-armed 15 min after its trip, whatever it held
since (M8388); an unreadable state read as a fresh count (M8389).
M8380–M8389, measured by tests/unit/test_action_breaker.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
BREAKER = "glorfindel/action_breaker.py"
AGENT = "glorfindel/agent.py"
APPROVAL = "glorfindel/approval.py"

_T = "tests/unit/test_action_breaker.py::"

MUTANTS = [
    ("M8380", "the sixth isolation in 15 min goes alone: the threshold read as « at most 6 » (DJA1)", BREAKER,
     "        if not trip and counted(state, now) < THRESHOLD:\n",
     "        if not trip and counted(state, now) <= THRESHOLD:\n"),
    ("M8381", "the window never slides: every action of the file counts, 30 min of them (DJA1)", BREAKER,
     "    return sum(1 for a in state[\"actions\"] if not a.get(\"exempt\") and now - a[\"at\"] < WINDOW_S)\n",
     "    return sum(1 for a in state[\"actions\"] if not a.get(\"exempt\"))\n"),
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
     "    action_breaker.approved(esc)\n",
     "    pass\n"),
    ("M8387", "any incident given back lets every other go alone: another incident never trips it again (DJA1)",
     BREAKER,
     "        if trip and m[\"key\"] in state[\"allowed\"]:\n",
     "        if trip and state[\"allowed\"]:\n"),
    ("M8388", "the breaker re-armed 15 min after its trip, whatever it held since (DJA1)", BREAKER,
     "    if trip and now - trip[\"last_held\"] >= WINDOW_S:\n",
     "    if trip and now - trip[\"at\"] >= WINDOW_S:\n"),
    ("M8389", "an unreadable state read as a fresh count: a corrupt file releases the breaker (DJA1)", BREAKER,
     "        raise Unreadable(\"its file is unreadable (JSON)\") from None\n",
     "        return _fresh()\n"),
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
    "M8388": f"{_T}test_the_breaker_rearms_once_a_window_passes_with_nothing_held",
    "M8389": f"{_T}test_a_corrupt_state_holds_and_is_written_tripped",
}
