"""MKI1 (#1933): make -i refused by the Makefile, at its head, before anything runs; .IGNORE declared
nowhere (Makefile, its head; tests/unit/test_make_ignore.py). M5399–M5404 (M5405 unused).

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
MAKE = "Makefile"
T = "tests/unit/test_make_ignore.py::"
REFUSED = T + "test_every_form_of_make_i_is_refused_before_anything_runs"
LEGIT = T + "test_the_legitimate_calls_go_on_as_before"

_IF = "ifneq (,$(findstring i,$(firstword -$(MAKEFLAGS))))\n"
_ERROR = ("$(error make -i (or an i in an exported MAKEFLAGS or GNUMAKEFLAGS) would ignore the guards' refusals: "
          "nothing done. Run it again without -i)\n")
_HEAD = _IF + _ERROR + "endif\n"
_FIRST = "PYTHON := .venv/bin/python\nPIP    := .venv/bin/pip\n"

MUTANTS = [
    ("M5399", "the head refusal taken out: under make -i the drill's prerequisite, its read $(shell) and every "
     "recipe run again, a guard on its own line or in a prerequisite ignored (MKI1)", MAKE,
     _HEAD, ""),
    ("M5400", "the refusal reads all of MAKEFLAGS, not its first word: an i in a long option "
     "(--no-print-directory) or, under make 4.4, in a typed value (NOTE=ici) refuses a legitimate call (MKI1)",
     MAKE,
     "$(findstring i,$(firstword -$(MAKEFLAGS)))", "$(findstring i,$(MAKEFLAGS))"),
    ("M5401", "the refusal placed after the head's first definitions: a read-time $(shell) there (an include, an "
     "$(eval)) runs before it under make -i (MKI1)", MAKE,
     _HEAD + "\n" + _FIRST, _FIRST + "\n" + _HEAD),
    ("M5402", "a .IGNORE: declared in the Makefile: every recipe's error ignored, as under make -i, with no "
     "flag to refuse (MKI1)", MAKE,
     _FIRST, _FIRST + ".IGNORE:\n"),
    ("M5403", "the refusal only warns: its words in stderr, but every recipe, prerequisite and read $(shell) "
     "runs under make -i — the fake python's journal, not the words, catches it (MKI1)", MAKE,
     "$(error make -i (or an i", "$(warning make -i (or an i"),
    ("M5404", "the first word of MAKEFLAGS read without the - before it: with no one-letter flag, MAKEFLAGS "
     "starts with its long options, and --no-print-directory refuses a legitimate call (MKI1)", MAKE,
     "findstring i,$(firstword -$(MAKEFLAGS)))", "findstring i,$(firstword $(MAKEFLAGS)))"),
]
TESTS = {
    "M5399": REFUSED,
    "M5400": LEGIT,
    "M5401": T + "test_a_read_shell_after_the_head_never_runs_under_make_i",
    "M5402": T + "test_the_makefile_declares_no_ignore",
    "M5403": REFUSED,
    "M5404": LEGIT,
}
