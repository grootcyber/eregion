"""MAN4b (#1440): toggling a stage with the keyboard keeps focus on its redrawn group.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
FLOW = "docs/manuel/flow.js"
_T = "tests/unit/test_manuel_flow.py::"

MUTANTS = [
    ("M9006", "the redrawn flow stage does not regain keyboard focus (MAN4b)", FLOW,
     "      if (restoreFocus) groups[i].focus({ preventScroll: true });\n", ""),
]
TESTS = {
    "M9006": f"{_T}test_toggling_a_stage_with_the_keyboard_keeps_focus",
}
