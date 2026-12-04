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
Third round (cross review 2): a re-isolation that drops the previous state's own isolation (M9540), an
exercise's moment bounded by the card alone (M9541), the unreadable state moved aside before the write (M9542),
a pending card without a date ignored at the isolation (M9543), the lift's fallback read from its own copy
(M9544), the commands to copy that write the card's date — bot (M9545), TUI (M9546), CLI (M9547), the
console's field (M9548) and its 📋 Cmd (M9549).
Fourth round (review 3, cross review 3): a state the process can't read that fails the isolation (M9550), the
old entry of an unreadable state moved before the write (M9551), an active state `{}` read as no state by the
lift (M9552), a card naming no resource dated by another (M9553), the unreadable state's warning printed at
each command to copy (M9554). Fifth round (cross review 4): the lift's window raising when the state's lookup is
refused (M9555), a command to copy raising on a value that is no card (M9556).
M9520–M9556, measured by tests/unit/test_incident_start.py, tests/unit/test_incident_bound.py and
tests/unit/test_restore_time_zone.py.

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
BOT = "glorfindel/bot.py"
TUI = "glorfindel/tui.py"
API = "eregion_console/api.py"
JS = "eregion_console/static/glorfindel.js"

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
_COPY = (f"{_B}test_the_commands_to_copy_carry_the_start_of_the_incident_not_the_card_s_date "
         f"{_B}test_the_commands_to_copy_write_no_moment_when_the_start_is_unknown")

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
     "                            isolating, aside)\n",
     "                            False, aside)\n"),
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
     "    aside = _set_aside_unreadable(rid or vm_ref, keep=True)\n",
     "    aside = _set_aside_unreadable(rid or vm_ref, keep=True) and \"\"\n"),
    ("M9533", "the lift's exercise window falls back on the isolation for a start unknown or unreadable (ISO3, "
              "review 1)", LIFT,
     "    if first is None and state and incident.KEY not in state:\n", "    if first is None and state:\n"),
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
    ("M9540", "a re-isolation drops the previous state's own isolation: a start dated after it is lost (ISO3, "
              "cross review 2)", INC,
     "        found += [(before, FROM_ISOLATION)] if before is not None else []\n", "        found += []\n"),
    ("M9541", "an exercise's moment bounded by the card alone, not by the bound already read (ISO3, cross "
              "review 2)", RP,
     "not_after=first_at if bound is None else min(bound, first_at))", "not_after=first_at)"),
    ("M9542", "the unreadable state moved aside before the write: a write that fails leaves nothing to tell "
              "the start is lost (ISO3, cross review 2)", STATE,
     "    aside = _set_aside_unreadable(rid or vm_ref, keep=True)\n",
     "    aside = _set_aside_unreadable(rid or vm_ref, keep=False)\n"),
    ("M9543", "a pending card without a date ignored at the isolation: the isolation dates the incident (ISO3, "
              "cross review 2)", INC,
     "        if why or at is None:", "        if why:"),
    ("M9544", "the lift's window falls back on its own older copy of the state (ISO3, cross review 2)", LIFT,
     "    state = _isolation_state(resource_id) if present else iso\n", "    state = iso\n"),
    ("M9545", "the bot's command to copy writes the card's date (ISO3, cross review 2)", BOT,
     "        before = command_before(esc)[0]\n",
     "        before = esc.get(\"first_seen\") or esc.get(\"timestamp\")\n"),
    ("M9546", "the TUI's command to copy writes the card's date (ISO3, cross review 2)", TUI,
     "        before = command_before(e)[0] if action == \"restore_from_backup\" else \"\"\n",
     "        before = e.get(\"first_seen\") or e.get(\"timestamp\")\n"),
    ("M9547", "the CLI's next steps write the card's date (ISO3, cross review 2)", CLI,
     "    return command_before(e)[0] or \"<ISO8601>\"\n",
     "    return str(e.get(\"first_seen\") or \"<ISO8601>\")\n"),
    ("M9548", "the console serves the card's date as the restore's moment (ISO3, cross review 2)", API,
     "            view[\"restore_before\"] = command_before(card)[0]\n",
     "            view[\"restore_before\"] = card.get(\"first_seen\") or \"\"\n"),
    ("M9549", "the console's 📋 Cmd writes the card's date (ISO3, cross review 2)", JS,
     "--before ${_zonedOr(esc.restore_before, '<ISO8601>')}",
     "--before ${_zonedOr(esc.first_seen || esc.timestamp, '<ISO8601>')}"),
    ("M9550", "a state the process can't read fails the isolation: its copy raises, no fallback (ISO3, review 3)",
     STATE, "    data = _bytes_of(f) if keep else None", "    data = f.read_bytes() if keep else None"),
    ("M9551", "the old entry of an unreadable state moved before the write: a write that fails leaves the short "
              "name's read without it (ISO3, cross review 3)", STATE,
     "_write_state(_ISOLATION_STATE_DIR, vm_ref, rid, state, move=not aside)",
     "_write_state(_ISOLATION_STATE_DIR, vm_ref, rid, state, move=True)"),
    ("M9552", "the lift reads an active state `{}` as no state: its own copy's fallback taken (ISO3, cross "
              "review 3)", LIFT,
     "    state = _isolation_state(resource_id) if present else iso\n",
     "    state = _isolation_state(resource_id) or iso\n"),
    ("M9553", "a card naming no resource gets the moment of another such card (ISO3, cross review 3)", RP,
     "    if not rid:\n        return \"\", \"the card names no resource: no moment to copy\"\n", ""),
    ("M9554", "each command to copy prints the unreadable state's warning (ISO3, review 3)", RP,
     "        with _console.capture():", "        with __import__(\"contextlib\").nullcontext():"),
    ("M9555", "the lift's window raises when the state's lookup is refused (ISO3, cross review 4)", LIFT,
     "        present = True", "        raise"),
    ("M9556", "a command to copy raises on a value that is no card (ISO3, cross review 4)", RP,
     "    esc = esc if isinstance(esc, dict) else {}", "    esc = esc or {}"),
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
    "M9540": f"{_B}test_a_re_isolation_keeps_the_bound_of_a_state_dated_after_its_own_isolation",
    "M9541": f"{_B}test_a_card_acknowledged_between_the_two_reads_never_lets_the_exercise_pass_the_bound",
    "M9542": f"{_B}test_a_failed_write_after_the_set_aside_keeps_the_proof_of_the_lost_start",
    "M9543": f"{_B}test_a_pending_card_without_a_date_at_the_isolation_leaves_the_start_unknown",
    "M9544": f"{_B}test_the_window_of_a_lift_reads_the_bound_and_its_fallback_from_one_state",
    "M9545": _COPY,
    "M9546": _COPY,
    "M9547": _COPY,
    "M9548": _COPY,
    "M9549": "tests/unit/test_restore_time_zone.py::test_the_console_s_copied_command_carries_no_time_without_zone",
    "M9550": f"{_B}test_a_state_the_process_cannot_read_never_fails_the_isolation",
    "M9551": f"{_B}test_a_failed_write_beside_an_old_named_state_keeps_it_unreadable_for_both_reads",
    "M9552": f"{_B}test_the_window_of_a_lift_reads_the_bound_and_its_fallback_from_one_state",
    "M9553": f"{_B}test_a_card_naming_no_resource_gets_no_moment_from_another_such_card",
    "M9554": f"{_B}test_the_commands_to_copy_read_an_unreadable_state_in_silence",
    "M9555": f"{_B}test_a_lift_window_whose_state_can_t_be_resolved_takes_no_copy_and_never_raises",
    "M9556": f"{_B}test_a_command_to_copy_for_a_value_that_is_no_card_never_raises",
}
