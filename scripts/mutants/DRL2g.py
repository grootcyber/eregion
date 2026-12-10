"""DRL2g (#1931): the arming's guard holds under make -i, and the console no longer promises « no apply »
(docs/design/drill-rythme.md, « DRL2g »). M5396–M5398.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
MAKE = "Makefile"
JS = "eregion_console/static/dagorlad.js"
OPS = "tests/unit/test_drill_ops.py::"
T = "tests/unit/test_drill_watch.py::"

MUTANTS = [
    ("M5396", "the guard of origin cut from the call, on a recipe line of its own: under make -i its exit 1 "
     "is ignored, and drill_ops.py runs with the DAYS exported or the MAKEFLAGS assignment it refused (DRL2g)",
     MAKE,
     "\t@$(ORO_DRILL_ORIGIN); \\\n\tcase \"$@\" in orodruin-drill-arm)",
     "\t@$(ORO_DRILL_ORIGIN)\n\t@case \"$@\" in orodruin-drill-arm)"),
    ("M5397", "the call cut from the guard and the DRILL/TARGETS check, on a line of its own: under make -i, "
     "an arming without TARGETS, or a DAYS exported, reaches drill_ops.py (DRL2g)", MAKE,
     "nothing armed\" >&2; exit 1; };; esac && \\\n\t$(PYTHON) infra/orodruin/drill_ops.py",
     "nothing armed\" >&2; exit 1; };; esac\n\t@$(PYTHON) infra/orodruin/drill_ops.py"),
    ("M5398", "the same rhythm's re-arming promises « no apply » again: false when the Logic App wakes "
     "Orodruin on other days than the permit's, the check then answering « apply first » (DRL2g)", JS,
     "re-armed: ${same}. The check says whether the Logic App needs its apply first (it may wake Orodruin on "
     "other days than the permit's) — if it says \"apply first\": <code>make orodruin-plan</code>, then "
     "<code>make orodruin-lock</code>, before the arming.</span>",
     "re-armed: ${same} — no apply.</span>"),
]
TESTS = {
    "M5396": OPS + "test_under_make_i_a_refused_check_or_arming_never_reaches_drill_ops",
    "M5397": OPS + "test_under_make_i_a_refused_check_or_arming_never_reaches_drill_ops",
    "M5398": T + "test_the_same_rhythm_s_re_arming_leaves_the_apply_to_the_check_never_promises_none",
}
