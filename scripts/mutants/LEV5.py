"""LEV5 (#1655): what a human sees of the lift after a restore and of the probation — the door as the server
confirms a lift with it (the watch's last reading for this quarantine; a door card with no reading is
unreadable, never closed), never a lift in one click on a door that reads open or unreadable (Codex 9: the
console's routes, the CLI's --yes, the queue's approval, the bot's button, the page's confirmation), Verify that
runs the watch's same pass once per request and notes its reading on the card, the probation listed once lifted
and its card filed when it begins. M9927–M9940, measured by tests/unit/test_lift_door.py and
tests/unit/test_lift_view.py; M9963–M9968 (relecture 1: by no path — the queue, the
CLI's fallback on the server's door, reset --from-azure, `glorfindel list`), also by tests/unit/test_lift_door_queue.py;
M9971–M9972 (relecture 2: a rule unreadable at the gesture, the door confirmed under the VM's lock)."""
DOOR = "glorfindel/lift_door.py"
API = "eregion_console/api.py"
LIFT_JS = "eregion_console/static/lift_card.js"
_D = "tests/unit/test_lift_door.py"
_V = "tests/unit/test_lift_view.py"
_Q = "tests/unit/test_lift_door_queue.py"
QUEUE = "glorfindel/queue_watch.py"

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
     "    door, why, now = door_of(lift, resource_id)\n    if not unconfirmed(door, confirmed):\n",
     "    door, why, now = door_of(lift, resource_id)\n    if True:\n"),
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
    # LEV5 r1 (relecture 1): by no path — the queue, the CLI's fallback, reset --from-azure, `glorfindel list`.
    ("M9963", "a release asked through the signed queue lifts a VM whose door reads open without its state (LEV5 "
     "r1, Codex 9)", QUEUE,
     "        lift = _door_gate(req, plan(self.connector, req.resource_id))   # LEV3: the restore read here",
     "        lift = plan(self.connector, req.resource_id)   # LEV3: the restore read here"),
    ("M9964", "a reset asked through the signed queue (the console's, the bot's Revert) lifts a VM whose door "
     "reads open without its state (LEV5 r1, Codex 9)", QUEUE,
     "            from glorfindel.human_lift import plan\n"
     "            lift = _door_gate(req, plan(self.connector, req.resource_id))\n",
     "            from glorfindel.human_lift import plan\n"
     "            lift = plan(self.connector, req.resource_id)\n"),
    ("M9965", "a lift whose plan read no door at the gesture (a hold, WAIT) passes in one click on a door the "
     "watch read open (LEV5 r1, Codex 9)", "glorfindel/human_lift.py",
     "    s = lift_door.state(resource_id)\n    return str(s.get(\"door\") or lift_door.UNREADABLE)",
     "    s = {\"door\": lift_door.NOT_READ}\n    return str(s.get(\"door\") or lift_door.UNREADABLE)"),
    ("M9966", "`glorfindel reset --from-azure --yes` lifts a door read open without --door (LEV5 r1, Codex 9)",
     "glorfindel/cli.py",
     "    if yes and lifts and (why := door_refused(lift, door or None, resource_id)):",
     "    if yes and lifts and (why := False):"),
    ("M9967", "`glorfindel list` offers `release --yes` on a VM whose door reads open: a command that will be "
     "refused (LEV5 r1)", DOOR,
     "    if s[\"door\"] not in NOT_ONE_CLICK:\n        return f\"glorfindel {verb} {target} --yes\"\n",
     "    if True:\n        return f\"glorfindel {verb} {target} --yes\"\n"),
    ("M9968", "a request of the queue says a door on any verb, or any state: never refused as malformed (LEV5 r1, "
     "FS1)", "eregion_core/action_queue.py",
     "    if \"door\" in doc and (doc[\"door\"] not in DOOR_STATES or doc[\"verb\"] not in DOOR_VERBS):\n",
     "    if False:\n"),
    # LEV5 r2 (relecture 2): a rule that can't be read at the gesture is a door unreadable; the door confirmed.
    ("M9971", "a rule that raises at the gesture leaves the lift without its door: the server's older reading "
     "(not_read, closed) counts, a lift in one click (LEV5 r2, Codex 9)", "glorfindel/human_lift.py",
     '        return {**out, "restore": "read", "door": UNREADABLE,\n'
     '                "door_why": [f"the lift\'s rule could not be read ({type(exc).__name__})"]}\n',
     '        return {**out, "restore": "read",\n'
     '                "door_why": [f"the lift\'s rule could not be read ({type(exc).__name__})"]}\n'),
    ("M9972", "a door that changes under an unchanged verdict between the plan and the gesture lifts on the door "
     "confirmed before (LEV5 r2)", "glorfindel/human_lift.py",
     '            if str(fresh.get("door") or "") != str(lift.get("door") or ""):',
     "            if False:"),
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
    "M9963": f"{_Q}::test_a_lift_of_the_queue_on_a_door_open_or_unreadable_carries_that_state "
             f"{_Q}::test_a_release_approved_on_its_card_is_held_to_the_door_read_at_the_gesture",
    "M9964": f"{_Q}::test_a_lift_of_the_queue_on_a_door_open_or_unreadable_carries_that_state "
             f"{_Q}::test_the_bots_revert_on_its_card_is_held_to_the_door",
    "M9965": f"{_D}::test_a_lift_whose_gesture_read_no_door_is_held_to_the_servers "
             f"{_D}::test_release_yes_held_by_a_rule_reads_the_servers_door "
             f"{_Q}::test_no_door_read_at_the_gesture_the_servers_counts",
    "M9966": f"{_D}::test_reset_from_azure_yes_on_a_door_open_lifts_nothing_without_its_state",
    "M9967": f"{_D}::test_list_never_offers_a_lift_in_one_click_on_a_door_open",
    "M9968": f"{_Q}::test_the_door_is_signed_with_the_request_and_said_only_by_a_lift",
    "M9971": f"{_Q}::test_a_rule_that_raises_at_the_gesture_reads_the_door_unreadable "
             f"{_Q}::test_release_yes_with_a_rule_raising_lifts_nothing_without_unreadable "
             f"{_Q}::test_a_lift_of_the_queue_with_a_rule_raising_carries_unreadable",
    "M9972": "tests/unit/test_lift.py::test_a_human_plan_whose_door_changed_under_the_same_verdict_lifts_nothing",
}
