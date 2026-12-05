"""EXC2 (#1626): every text that says an exclusion says what it does — the VM leaves the rules applied to every VM,
never a rule written for it, and the watch reads the change without a restart (CFG5), save the posture checks, which
take it at its next start. M9846–M9847: the card's tip that sends the operator to restart the watch again; the view
« Relaxed » that says a partial exclusion takes the rules it names whole. M9851 (r1): the view « Relaxed » that says
`exclude_rules: [posture]` like a rule applied to every VM. Measured by tests/unit/test_exclusion_visible.py and
tests/unit/test_relaxed_view.py."""
_JS = "eregion_console/static/glorfindel.js"
_RELAXED = "glorfindel/relaxed.py"

MUTANTS = [
    ("M9846", "the card's tip of an excluded VM says an exclusion written since waits for the watch's restart, as "
     "before CFG5 (EXC2)", _JS,
     "The watch reads a change at its next pass (every minute), without a restart;",
     "The watch applies it from its start: an exclusion written since waits for its restart;"),
    ("M9847", "the view « Relaxed » says a partial exclusion takes the rules it names whole, a rule written for the "
     "VM included (EXC2)", _RELAXED,
     "said = \"excluded from \" + \", \".join(named) + \" where applied to all VMs\"",
     "said = \"excluded from \" + \", \".join(named)"),
    ("M9851", "the view « Relaxed » says the posture checks like a rule applied to every VM: « excluded from posture "
     "where applied to all VMs » (EXC2, r1)", _RELAXED,
     "named = [r for r in map(str, rules) if r != \"posture\"]",
     "named = list(map(str, rules))"),
]

TESTS = {"M9846": "tests/unit/test_exclusion_visible.py", "M9847": "tests/unit/test_relaxed_view.py",
         "M9851": "tests/unit/test_relaxed_view.py"}
