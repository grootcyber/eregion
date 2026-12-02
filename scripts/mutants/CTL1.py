"""CTL1 (#1516): the control set never falls back — its floor, a guard of the code. A floor mutant
caught in no round makes the total of the release gate and of the night red (M9213), and a run of its
own (M9214), whether it survives, is caught by the frozen sequences only, or went stale (M9215). The
floor rises by a command, never lower (M9216), and only to the mutants every measure caught in every
round (M9217). Every survivor out of the floor has its reason, checked before a push (M9218).
"""
HARNESS = "scripts/mutation_check.py"
FLOOR = "scripts/control_floor.py"
_CF = "tests/unit/test_control_floor.py::"

MUTANTS = [
    ("M9213", "the total never holds the control floor: a fall back green at the gate and at night (CTL1)", HARNESS,
     "    problems += hold_floor(control_rows, examples, rounds, control_seed_of)\n",
     "    hold_floor(control_rows, examples, rounds, control_seed_of)\n"),
    ("M9214", "a run of its own (`--control`) green on a fall back of the floor (CTL1)", HARNESS,
     "    if fell and not args.json:\n        return 1 ",
     "    if False:\n        return 1 "),
    ("M9215", "a floor mutant caught by the frozen sequences only, or stale, taken for a draw (CTL1)", FLOOR,
     "    lost = [r for r in measured if caught_rounds(r) == 0]\n",
     "    lost = [r for r in measured if r[2] == \"SURVIVES\"]\n"),
    ("M9216", "a raise lowers the floor: a floor mutant at the edge of one measure dropped (CTL1)", FLOOR,
     "    ids = sorted(set(old[\"mutants\"]) | every, key=_order)\n",
     "    ids = sorted(every, key=_order)\n"),
    ("M9217", "a raise takes in a mutant caught in every round of one measure only (CTL1)", FLOOR,
     "    every = set.intersection(*(", "    every = set.union(*("),
    ("M9218", "a control survivor without its reason passes the check before a push (CTL1)", FLOOR,
     "            for m in sorted(control - floor - set(reasons))]\n",
     "            for m in sorted(set())]\n"),
]

TESTS = {
    "M9213": f"{_CF}test_a_fall_back_makes_the_gate_and_the_night_red {_CF}test_a_floor_mutant_caught_in_no_round_is_red",
    "M9214": f"{_CF}test_a_run_of_its_own_is_red_on_a_fall_back_a_shard_leaves_it_to_the_total",
    "M9215": f"{_CF}test_a_floor_mutant_caught_in_no_round_is_red",
    "M9216": f"{_CF}test_a_floor_mutant_at_the_edge_of_a_measure_stays_in_the_floor",
    "M9217": f"{_CF}test_the_floor_rises_to_what_every_measure_caught_in_every_round",
    "M9218": f"{_CF}test_a_survivor_without_its_reason_is_a_fault {_CF}test_mutant_anchors_holds_the_floor_s_file",
}
