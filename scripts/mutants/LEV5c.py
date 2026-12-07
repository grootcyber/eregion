"""LEV5c (#1826, Q5 of 07/12): a VM held before the door (cases 1 to 3) has its door read all the same — by the
watch at its pass, noted (the console and the bot show it), and by a human's lift at its gesture —; the hold stays
(it says who lifts), the door says whether in one click: open or unreadable, its confirmation asked, never one
click. M2530–M2533, measured by tests/unit/test_lift_door_held.py and tests/unit/test_lift_door_config.py."""
FACTS = "glorfindel/lift_facts.py"
_H = "tests/unit/test_lift_door_held.py"
_C = "tests/unit/test_lift_door_config.py"

MUTANTS = [
    ("M2530", "a hold of cases 1 to 3 keeps its door unread again: the server's not_read counts, a lift in one "
     "click on a door open or unreadable (LEV5c, Q5 of 07/12)", FACTS,
     "    if first.kind == WAIT or (held and cfg_why):\n",
     "    if first.kind == WAIT or held:\n"),
    ("M2531", "past a hold of cases 1 to 3 the rule reads on after the door: the probation's ports, read live on the "
     "network, and the reinfection, for a verdict the hold has already given (LEV5c)", FACTS,
     "    if held:         # LEV5c: the hold stays — who lifts; the door read past it says whether in one click\n"
     "        return first, seen\n",
     "    pass\n"),
    ("M2532", "the watch reads no door past case 1 (the neutralization not proven): the console and the bot say "
     "the door not read on a VM whose door is open (LEV5c)", "glorfindel/recovery_watch.py",
     "        _held_door(connector, iso, rid, name, now, isolated, start, end, point[\"time\"], verdict.reason)\n",
     "        pass\n"),
    ("M2533", "a human's lift of a held VM does not say the door read past the hold: the refusal names a door the "
     "lift never said it read (LEV5c)", "glorfindel/human_lift.py",
     '    if verdict.kind == "hold" and verdict.case <= 3 and read["door"] and not cfg[2]:\n',
     "    if False:\n"),
]

TESTS = {
    "M2530": f"{_H}::test_the_watch_reads_the_door_past_a_hold_and_keeps_the_hold "
             f"{_H}::test_a_humans_lift_of_a_held_vm_reads_the_door_and_asks_its_confirmation "
             f"{_C}::test_a_configuration_read_whole_and_a_readable_hold_read_the_door_past_it",
    "M2531": f"{_H}::test_the_watch_reads_the_door_past_a_hold_and_keeps_the_hold "
             f"{_H}::test_a_door_read_closed_past_a_hold_still_holds "
             f"{_H}::test_past_a_hold_the_rule_reads_the_door_and_nothing_after_it",
    "M2532": f"{_H}::test_the_watch_reads_the_door_past_a_hold_and_keeps_the_hold "
             f"{_H}::test_a_humans_lift_where_case_one_held_the_watch_reads_the_door_too",
    "M2533": f"{_H}::test_a_humans_lift_of_a_held_vm_reads_the_door_and_asks_its_confirmation "
             f"{_H}::test_a_humans_lift_of_a_held_vm_whose_door_reads_closed_is_one_click",
}
