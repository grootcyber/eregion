"""CTL1b (#1530): guards for the control floor, its raises and its replay diagnostics."""
HARNESS = "scripts/mutation_check.py"
FLOOR = "scripts/control_floor.py"
ANCHORS = "scripts/mutant_anchors.py"
_CF = "tests/unit/test_control_floor.py::"

MUTANTS = [
    ("M9261", "a floor mutant removed from the tree goes unnoticed (CTL1b)", FLOOR,
     'for m in sorted(set(doc["floor"]["mutants"]) - control)]',
     'for m in sorted(set(doc["floor"]["mutants"]) - set(doc["floor"]["mutants"]))]'),
    ("M9262", "either budget dimension is enough to hold the floor (CTL1b)", FLOOR,
     'return examples >= doc["floor"]["examples"] and rounds >= doc["floor"]["rounds"]',
     'return examples >= doc["floor"]["examples"] or rounds >= doc["floor"]["rounds"]'),
    ("M9263", "the floor can rise over a fall back (CTL1b)", FLOOR,
     '    if problems or not measures:\n', '    if not measures:\n'),
    ("M9264", "a measure with missing or duplicate control mutants can raise the floor (CTL1b)", HARNESS,
     '    if sorted(r[0] for r in rows) != sorted(m[0] for m in CONTROL):\n', '    if False:\n'),
    ("M9265", "an unreadable floor file leaves the total green (CTL1b)", HARNESS,
     '        return [f"the control floor: {exc}"]\n', '        return []\n'),
    ("M9266", "an untracked floor file passes the anchor check (CTL1b)", ANCHORS,
     'faults = [] if ctl.FILE in tracked else [f"{ctl.FILE}: not tracked by git: the gate\'s total would hold no floor"]',
     'faults = []'),
    ("M9267", "a measure below the current budget can raise the floor (CTL1b)", FLOOR,
     '        if not held(doc, examples, rounds):\n', '        if False:\n'),
    ("M9268", "a fall back reports only the shard replay (CTL1b)", FLOOR,
     '        if floor_seeds:\n', '        if False:\n'),
]

TESTS = {
    "M9261": f"{_CF}test_a_floor_mutant_the_tree_lost_is_red",
    "M9262": f"{_CF}test_below_the_floor_s_budget_the_floor_is_said_not_held",
    "M9263": f"{_CF}test_the_floor_never_rises_over_a_fall_back",
    "M9264": f"{_CF}test_a_measure_not_whole_raises_nothing",
    "M9265": f"{_CF}test_a_floor_s_file_unreadable_is_red",
    "M9266": f"{_CF}test_mutant_anchors_holds_the_floor_s_file",
    "M9267": f"{_CF}test_a_raise_below_the_floor_s_budget_is_refused",
    "M9268": f"{_CF}test_a_fall_back_lists_the_floor_seeds_for_replay",
}
