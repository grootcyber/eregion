"""LEV5 (#1655): what a human sees of the lift after a restore and of the probation — the door as the server
confirms a lift with it (the watch's last reading for this quarantine; a door card with no reading is
unreadable, never closed), never a lift in one click on a door that reads open or unreadable (Codex 9: the
console's routes, the CLI's --yes, the queue's approval, the bot's button, the page's confirmation), Verify that
runs the watch's same pass once per request and notes its reading on the card, the probation listed once lifted
and its card filed when it begins. M9927–M9940, measured by tests/unit/test_lift_door.py and
tests/unit/test_lift_view.py."""
DOOR = "glorfindel/lift_door.py"
API = "eregion_console/api.py"
LIFT_JS = "eregion_console/static/lift_card.js"
_D = "tests/unit/test_lift_door.py"
_V = "tests/unit/test_lift_view.py"

MUTANTS = [
    ("M9927", "a door that reads unreadable lifted in one click: only an open one asks its state (LEV5, Codex 9)",
     DOOR, "    return door in NOT_ONE_CLICK and confirmed != door\n",
     "    return door == OPEN and confirmed != door\n"),
    ("M9928", "a reading of the door from another quarantine confirms the lift of this one (LEV5, §4.6)", DOOR,
     "        if isinstance(read, dict) and at is not None and (since is None or at >= since):\n",
     "        if isinstance(read, dict) and at is not None:\n"),
    ("M9929", "a card lift_door_open with no reading noted read as a door not read: the lift in one click "
     "(LEV5, Codex 9)", DOOR,
     '        return {"door": UNREADABLE, "why": ["a card says the door is not proven closed, and no reading of it '
     'is "\n',
     '        return {"door": NOT_READ, "why": ["a card says the door is not proven closed, and no reading of it '
     'is "\n'),
    ("M9930", "the console's Release lifts a VM whose door reads open without its state said (LEV5, Codex 9)", API,
     '        return {"error": f"No active isolation found for {vm_name}"}\n'
     "    if why := await asyncio.to_thread(lift_view.door_refusal, resource_id, lift_view.door_asked(door)):\n",
     '        return {"error": f"No active isolation found for {vm_name}"}\n'
     "    if why := False:\n"),
    ("M9931", "the console's Reset lifts a VM whose door reads open without its state said (LEV5, Codex 9)", API,
     '        return {"error": f"No active actions found for {vm_name}"}\n'
     "    if why := await asyncio.to_thread(lift_view.door_refusal, resource_id, lift_view.door_asked(door)):\n",
     '        return {"error": f"No active actions found for {vm_name}"}\n'
     "    if why := False:\n"),
    ("M9932", "`glorfindel release --yes` (and reset) lifts a door read open at the gesture without --door "
     "(LEV5, Codex 9)", "glorfindel/human_lift.py",
     "    door = str(lift.get(\"door\") or \"\")\n    if not unconfirmed(door, confirmed):\n",
     "    door = str(lift.get(\"door\") or \"\")\n    if True:\n"),
    ("M9933", "a release approved in one click (the queue, the bot) lifts a VM whose door reads open (LEV5, "
     "Codex 9)", "glorfindel/approval.py",
     '    return lift_door.refusal(str(esc.get("resource_id") or ""), None) or None\n', "    return None\n"),
    ("M9934", "a Verify answered never cleared: the watch runs its pass again and again for one request "
     "(LEV5, §4.6)", "glorfindel/escalations.py",
     "        if answered:\n            e.pop(\"door_check_requested\", None)\n",
     "        if False:\n            e.pop(\"door_check_requested\", None)\n"),
    ("M9935", "Verify runs the recoveries' pass at every check, not once per request (LEV5, §4.6)",
     "glorfindel/watch/housekeeping.py",
     '        if asked <= getattr(self, "_door_forced", ""):\n', '        if not asked:\n'),
    ("M9936", "the watch's pass judges the door and notes nothing: the console and the bot never see it, Verify "
     "goes unanswered (LEV5, §4.6)", "glorfindel/recovery_watch.py",
     '        _note_door(rid, name, now, isolated, _read["door"])\n', "        pass\n"),
    ("M9937", "the card probation_started filed for a probation not confirmed (LEV5, §3.1)",
     "glorfindel/probation_view.py",
     '    if not isinstance(state, dict) or state.get("status") != "active":\n',
     "    if not isinstance(state, dict):\n"),
    ("M9938", "the bot's Revert button on a VM whose door reads open: a lift in one click (LEV5, Codex 9)",
     "glorfindel/bot_lift.py",
     '    return bool(rid) and _door(rid)["door"] in lift_door.NOT_ONE_CLICK\n', "    return False\n"),
    ("M9939", "the console's confirmation of a lift on a door open is the usual one click (LEV5, Codex 9)", LIFT_JS,
     "  if (!_LIFT_NOT_ONE_CLICK.has(l.door)) {\n", "  if (true) {\n"),
    ("M9940", "a VM lifted into probation, no longer isolated, missing from `glorfindel list` (LEV5, §6)",
     "glorfindel/cli.py",
     "    all_ids_lower = sorted(set(isolations) | set(blocks) | set(discovered) | set(probations))\n",
     "    all_ids_lower = sorted(set(isolations) | set(blocks) | set(discovered))\n"),
]

TESTS = {
    "M9927": f"{_D}::test_a_door_read_open_or_unreadable_refuses_a_lift_that_does_not_carry_its_state "
             f"{_V}::test_a_lift_on_a_door_open_or_unreadable_runs_only_with_that_state",
    "M9928": f"{_D}::test_the_last_reading_wins_and_one_of_another_quarantine_is_never_read",
    "M9929": f"{_D}::test_a_door_card_with_no_reading_is_unreadable_never_closed",
    "M9930": f"{_V}::test_a_lift_on_a_door_open_or_unreadable_runs_only_with_that_state "
             f"{_V}::test_the_gate_comes_before_the_queue",
    "M9931": f"{_V}::test_a_lift_on_a_door_open_or_unreadable_runs_only_with_that_state",
    "M9932": f"{_D}::test_door_refused_and_said_by_the_lift_read_at_the_gesture "
             f"{_D}::test_release_yes_on_a_door_open_or_unreadable_lifts_nothing_without_its_state "
             f"{_D}::test_reset_yes_on_a_door_open_lifts_nothing_without_its_state",
    "M9933": f"{_D}::test_an_approved_release_on_a_door_open_is_refused_by_its_guard",
    "M9934": f"{_D}::test_a_reading_after_the_request_answers_it_on_the_card_and_clears_it "
             f"{_D}::test_the_watchs_pass_notes_the_door_beside_its_job_and_on_the_cards",
    "M9935": f"{_D}::test_a_verify_request_runs_the_recoveries_pass_at_once_and_once",
    "M9936": f"{_D}::test_the_watchs_pass_on_a_restore_notes_the_door_its_rule_read",
    "M9937": f"{_D}::test_a_probation_begun_files_its_card_closed_at_once",
    "M9938": f"{_D}::test_the_bot_gives_no_revert_button_on_a_door_open",
    "M9939": f"{_V}::test_a_lift_on_a_door_open_or_unreadable_asks_its_state_typed",
    "M9940": f"{_D}::test_list_shows_a_vm_in_probation_once_lifted",
}
