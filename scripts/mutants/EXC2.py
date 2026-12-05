"""EXC2 (#1626): every text that says an exclusion says what it does — the VM leaves the rules applied to every VM,
never a rule written for it, and the watch reads the change without a restart (CFG5). M9846–M9847: the card's tip
that sends the operator to restart the watch again; the view « Relaxed » that says a partial exclusion takes the
rules it names whole. Measured by tests/unit/test_exclusion_visible.py and tests/unit/test_relaxed_view.py."""
_JS = "eregion_console/static/glorfindel.js"

MUTANTS = [
    ("M9846", "the card's tip of an excluded VM says an exclusion written since waits for the watch's restart, as "
     "before CFG5 (EXC2)", _JS,
     "The watch reads a change at its next pass (every minute), without a restart;",
     "The watch applies it from its start: an exclusion written since waits for its restart;"),
    ("M9847", "the view « Relaxed » says a partial exclusion takes the rules it names whole, a rule written for the "
     "VM included (EXC2)", "glorfindel/relaxed.py",
     "\", \".join(map(str, rules)) + \" where applied to all VMs\")",
     "\", \".join(map(str, rules)))"),
]

TESTS = {"M9846": "tests/unit/test_exclusion_visible.py", "M9847": "tests/unit/test_relaxed_view.py"}
