"""LEV5b (#1662): three limits of LEV5's third review — a lift's configuration that can't be read at the gesture
is a door unreadable, never the server's older reading lifted in one click (the CLI and the queue: one plan,
``human_lift._judged``), the rule judging with the configuration the plan read once; the text of a door
``not_read`` true in each of its cases; a refusal whose door was read again at the gesture, and differs from the
one confirmed, says the way out. M9977–M9982, measured by tests/unit/test_lift_door_config.py."""
LIFT = "glorfindel/human_lift.py"
_C = "tests/unit/test_lift_door_config.py"

MUTANTS = [
    ("M9977", "a configuration unread at the gesture leaves the lift without its door: the server's older reading "
     "(not_read, closed) counts, a lift in one click by the CLI and the queue (LEV5b, Codex 9)", LIFT,
     "    if cfg[2]:          # LEV5b (Codex 9)", "    if False:          # LEV5b (Codex 9)"),
    ("M9978", "the rule reads the configuration again, not the plan's read: the door said unreadable on one read, "
     "the verdict judged on another (LEV5b)", "glorfindel/lift_facts.py",
     "    lift_cfg, patterns, cfg_why = config() if cfg is None else cfg\n",
     "    lift_cfg, patterns, cfg_why = config()\n"),
    ("M9979", "the door's reason copies the configuration's error, a text from outside (LEV5b)", LIFT,
     '        read = {"door": UNREADABLE, "door_why": [CONFIG_UNREAD]}\n',
     '        read = {"door": UNREADABLE, "door_why": [cfg[2]]}\n'),
    ("M9980", "a door not read says the lift reads it at its gesture, false without a restore judged or on a VM "
     "held (LEV5b)", "glorfindel/lift_door.py",
     "        return NOT_READ_SAID\n",
     '        return "the door is not read (no restore judged by the watch): the lift reads it at its gesture"\n'),
    ("M9981", "a door read again at the gesture that the confirmation did not name refuses without its way out: "
     "the console reconfirms the watch's reading and loops (LEV5b)", LIFT,
     "    if now and confirmed:\n", "    if False:\n"),
    ("M9982", "a refusal on the server's door says to confirm the door read now, a door no gesture read (LEV5b)",
     LIFT, "    if now and confirmed:\n", "    if confirmed:\n"),
]

TESTS = {
    "M9977": f"{_C}::test_a_configuration_unread_at_the_gesture_is_a_door_unreadable_never_the_servers "
             f"{_C}::test_the_cli_refuses_one_click_on_a_configuration_unread_and_lifts_with_door_unreadable "
             f"{_C}::test_the_queue_refuses_a_configuration_unread_unless_the_request_carries_unreadable",
    "M9978": f"{_C}::test_the_rule_judges_with_the_configuration_the_plan_read_once",
    "M9979": f"{_C}::test_a_configuration_unread_at_the_gesture_is_a_door_unreadable_never_the_servers",
    "M9980": f"{_C}::test_the_text_of_a_door_not_read_is_true_in_each_of_its_cases "
             f"{_C}::test_the_console_and_the_bot_show_the_text_of_a_door_not_read",
    "M9981": f"{_C}::test_a_door_read_again_that_the_confirmation_did_not_name_says_the_way_out "
             f"{_C}::test_the_cli_and_the_queue_say_the_way_out",
    "M9982": f"{_C}::test_a_refusal_without_a_state_or_on_the_servers_door_keeps_its_words",
}
