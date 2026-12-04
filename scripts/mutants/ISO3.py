"""ISO3 (#1532, R-E02): the start of an incident, written once in the isolation state, never moved forward, and
one bound on it for every reader. Each mutant takes a guard of ISO3 back: the start written again at each
isolation (M9520), the card being approved ignored (M9521), the recorded start never read (M9522), the state's
writer never told it isolates (M9523), the points marked « during the incident » by the isolation (M9524), the
proposed moment by the isolation (M9525), the warning by the isolation (M9526), the AWS isolation that writes no
start (M9527). Second round (review 1 and the cross review): an exercise's moment not bounded by the start
(M9528), REC1's guard reading `isolated_at` alone (M9529), the other pending cards of the VM ignored (M9530), a
value present but unreadable read as a state before ISO3 (M9531), a state set aside that notes a fresh start
(M9532), the lift's exercise window falling back on the isolation for an unknown start (M9533), a point taken at
the start itself not marked (M9534), a pending card undatable at the isolation ignored (M9535), a recorded start
after the isolation taken (M9536), a year out of range read as a date (M9537), the command that no longer says
why the start is unknown (M9538), a re-isolation that invents a start for a state written before ISO3 (M9539).
M9520–M9539, measured by tests/unit/test_incident_start.py and tests/unit/test_incident_bound.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
INC = "glorfindel/response/incident.py"
RP = "glorfindel/restore_plan.py"
STATE = "glorfindel/response/state.py"
AWS = "glorfindel/providers/aws/isolation.py"
WATCH = "glorfindel/recovery_watch.py"
LIFT = "glorfindel/lift_facts.py"
CLI = "glorfindel/cli.py"

_T = "tests/unit/test_incident_start.py::"
_APPROVED = f"{_T}test_a_card_approved_later_keeps_its_detection_as_the_start"
_REISOLATED = f"{_T}test_a_re_isolation_never_moves_the_start_forward"
_PARTIAL = f"{_T}test_a_partial_isolation_then_a_complete_one_keeps_the_first_start"
_MACHINE = f"{_T}test_the_start_of_the_incident_never_moves_forward"
_B = "tests/unit/test_incident_bound.py::"
_EXERCISE = f"{_B}test_an_exercise_never_dates_a_restore_after_the_incident_began"
_OLDER = f"{_B}test_a_card_older_than_the_isolation_written_after_it_bounds_every_reader"
_TWO = f"{_B}test_two_pending_cards_without_a_state_the_earliest_dates_the_restore"
_PRESENT = f"{_B}test_a_recorded_start_present_but_unreadable_is_unknown"
_UNDATABLE = f"{_B}test_a_pending_card_undatable_at_the_isolation_leaves_the_start_unknown"
_ASIDE = f"{_B}test_a_state_set_aside_leaves_the_start_unknown_until_the_full_lift"

MUTANTS = [
    ("M9520", "the incident's start written again at each isolation: the previous one dropped (ISO3, the defect "
              "back)", INC,
     "        found = [(start_epoch(s[KEY]), str(s.get(FROM) or \"\")) for s in (previous, state) if KEY in s]\n",
     "        found = [(start_epoch(s[KEY]), str(s.get(FROM) or \"\"))\n"
     "                 for s in ((state,) if isolating else (previous, state)) if KEY in s]\n"),
    ("M9521", "the card being approved ignored: the start is the isolation alone (ISO3)", INC,
     "            card, undatable = detections(resource_id)\n", "            card, undatable = None, \"\"\n"),
    ("M9522", "the recorded start never read: every reader keeps the rule of the isolation (ISO3)", RP,
     "    if incident.KEY in state:\n", "    if False:\n"),
    ("M9523", "the state's writer never told it isolates: no start ever written (ISO3)", STATE,
     "_load_isolation_state(rid or vm_ref), state, isolating, aside)",
     "_load_isolation_state(rid or vm_ref), state, False, aside)"),
    ("M9524", "the points « taken during the incident » marked by the last isolation (ISO3)", RP,
     "    started = incident_bound(resource_id)[0]\n", "    started = isolation_time(resource_id)[0]\n"),
    ("M9525", "the proposed moment bounded by the last isolation, not by the incident's start (ISO3)", RP,
     "    bound, bound_why = incident_bound(resource_id, esc)\n",
     "    bound, bound_why = isolation_time(resource_id)\n"),
    ("M9526", "the warning said by the last isolation, not by the incident's start (ISO3)", RP,
     "    begun, why = incident_bound(resource_id)\n    if begun is None:\n",
     "    begun, why = isolation_time(resource_id)\n    if begun is None:\n"),
    ("M9527", "AWS's isolation writes no start (ISO3)", AWS,
     "_state._save_isolation_state(resource_id, state, isolating=True)",
     "_state._save_isolation_state(resource_id, state)"),
    ("M9528", "an exercise's moment not bounded by the start of the incident: its attack_started after a real "
              "detection dates the restore (ISO3, review 1)", RP,
     "    bounds = [at for at in (not_after, begun) if at is not None]\n",
     "    bounds = [at for at in (not_after,) if at is not None]\n"),
    ("M9529", "REC1's guard reads isolated_at alone: a point after the detection, before the isolation, "
              "accepted (ISO3)", WATCH,
     "    first, why = restore_plan.incident_start(rid)\n",
     "    first, why = _epoch(iso.get(\"isolated_at\")), \"isolation\"\n"),
    ("M9530", "the other pending cards of the VM ignored: the card opened alone bounds the moment (ISO3, cross "
              "review 1)", RP,
     "    for card in pending_cards(resource_id) + ([esc] if esc else []):\n",
     "    for card in ([esc] if esc else []):\n"),
    ("M9531", "a recorded start present but empty or null read as a state before ISO3: the isolation dates "
              "the restore (ISO3, cross review 3)", RP,
     "    if incident.KEY in state:\n", "    if state.get(incident.KEY):\n"),
    ("M9532", "a state set aside at an isolation: the new state notes a fresh start, the detection forgotten "
              "(ISO3, cross review 2)", STATE,
     "    aside = _set_aside_unreadable(rid or vm_ref)\n",
     "    aside = _set_aside_unreadable(rid or vm_ref) and \"\"\n"),
    ("M9533", "the lift's exercise window falls back on the isolation for a start unknown or unreadable (ISO3, "
              "review 1)", LIFT,
     "    if first is None and incident.KEY not in iso:\n", "    if first is None:\n"),
    ("M9534", "a point taken at the start itself not marked « during the incident » (ISO3, review 1)", RP,
     "datetime.fromisoformat(p[\"time\"]).timestamp() >= started)",
     "datetime.fromisoformat(p[\"time\"]).timestamp() > started)"),
    ("M9535", "a pending card undatable at the isolation ignored: the isolation dates the incident (ISO3, "
              "cross review 3)", INC,
     "            if undatable:\n                return _unknown(state, undatable)\n",
     "            if False:\n                return _unknown(state, undatable)\n"),
    ("M9536", "a recorded start after the VM's isolation taken (ISO3)", RP,
     "        if isolated_at is not None and isolated_at < at:        # never after the isolation\n",
     "        if False:        # never after the isolation\n"),
    ("M9537", "a time the conversion to UTC refuses read as a date (ISO3, cross review 3)", INC,
     "        return dt.astimezone(timezone.utc).timestamp() if dt.tzinfo is not None else None\n",
     "        return dt.timestamp() if dt.tzinfo is not None else None\n"),
    ("M9538", "the command no longer says why the start is unknown (ISO3, review 1)", CLI,
     "    if plan.get(\"no_zone\") or plan.get(\"unknown\"):", "    if plan.get(\"no_zone\"):"),
    ("M9539", "a re-isolation invents a start for a state written before ISO3 (ISO3)", INC,
     "        if isolating and (not previous or KEY in previous):\n", "        if isolating:\n"),
]
TESTS = {
    "M9520": f"{_REISOLATED} {_PARTIAL} {_MACHINE}",
    "M9521": f"{_APPROVED} {_MACHINE}",
    "M9522": f"{_APPROVED} {_REISOLATED} {_PARTIAL}",
    "M9523": f"{_APPROVED} {_T}test_a_released_vm_starts_its_next_incident_afresh",
    "M9524": f"{_APPROVED} {_REISOLATED}",
    "M9525": f"{_APPROVED} {_REISOLATED}",
    "M9526": f"{_APPROVED} {_REISOLATED}",
    "M9527": f"{_T}test_aws_partial_release_keeps_the_start",
    "M9528": _EXERCISE,
    "M9529": f"{_APPROVED} {_OLDER}",
    "M9530": f"{_OLDER} {_TWO}",
    "M9531": _PRESENT,
    "M9532": _ASIDE,
    "M9533": f"{_B}test_a_start_unknown_chooses_no_exercise_window",
    "M9534": f"{_B}test_a_point_taken_at_the_start_itself_is_marked_during_the_incident",
    "M9535": _UNDATABLE,
    "M9536": f"{_B}test_a_recorded_start_after_the_isolation_is_never_taken",
    "M9537": _PRESENT,
    "M9538": f"{_B}test_the_command_says_the_recorded_start_and_why_it_is_unknown",
    "M9539": f"{_T}test_a_state_before_iso3_keeps_the_rule_of_the_isolation_and_says_it",
}
