"""LEV6b (#1677): after LEV6 — the same pair twice, at the target's case aside, refused by the console before
the plan is judged (a 400 that says why, nothing written, never two boxes folded into one), and the follow
that says the lift's path when a ticked request's window does not carry the box, never an outcome it does
not know (docs/design/levee-probation.md §5.3). M9251, M9670, measured by
tests/unit/test_console_dagorlad_request.py."""
BOARD = "eregion_console/board.py"
DAGORLAD_JS = "eregion_console/static/dagorlad.js"
_T = "tests/unit/test_console_dagorlad_request.py"

MUTANTS = [
    ("M9251", "the same pair twice at case aside reaches the plan again: refused there, or folded into one box "
     "by as_real_of, never said before it is judged (LEV6b)", BOARD,
     "        if (e, t.lower()) in seen:\n", "        if False:\n"),
    ("M9670", "the follow warns of a window without the box before any window is there: a ticked wire "
     "waiting for its injector said lifted by the exercise's rule (LEV6b)", DAGORLAD_JS,
     "as a real incident${said === false ? ' — ", "as a real incident${!said ? ' — "),
]

TESTS = {mid: _T for mid in ("M9251", "M9670")}
