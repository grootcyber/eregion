"""MKI1 (#1933): make -i refused by the Makefile, at its head, before anything runs; a MAKEFLAGS or
GNUMAKEFLAGS given on the command line refused first (r1); .IGNORE and any assignment of MAKEFLAGS or
GNUMAKEFLAGS declared nowhere (Makefile, its head; tests/unit/test_make_ignore.py). M5399–M5405, then
M5164–M5167 (r1).

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
MAKE = "Makefile"
T = "tests/unit/test_make_ignore.py::"
REFUSED = T + "test_every_form_of_make_i_is_refused_before_anything_runs"
LEGIT = T + "test_the_legitimate_calls_go_on_as_before"
CMDLINE = T + "test_makeflags_given_on_the_command_line_is_refused_before_anything_runs"

_CIF = "ifneq (,$(findstring command line,$(origin MAKEFLAGS) $(origin GNUMAKEFLAGS)))\n"
_CERROR = ("$(error MAKEFLAGS or GNUMAKEFLAGS given on the command line would hide make's own flags from the -i "
           "check: nothing done. Pass the flags themselves, or export MAKEFLAGS)\n")
_CMDLINE = _CIF + _CERROR + "endif\n"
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
    ("M5401", "the refusals placed after the head's first definitions: a read-time $(shell) there (an include, "
     "an $(eval)) runs before them under make -i (MKI1)", MAKE,
     _CMDLINE + _HEAD + "\n" + _FIRST, _FIRST + "\n" + _CMDLINE + _HEAD),
    ("M5402", "a .IGNORE: declared in the Makefile: every recipe's error ignored, as under make -i, with no "
     "flag to refuse (MKI1)", MAKE,
     _FIRST, _FIRST + ".IGNORE:\n"),
    ("M5403", "the refusal only warns: its words in stderr, but every recipe, prerequisite and read $(shell) "
     "runs under make -i — the fake python's journal, not the words, catches it (MKI1)", MAKE,
     "$(error make -i (or an i", "$(warning make -i (or an i"),
    ("M5404", "the first word of MAKEFLAGS read without the - before it: with no one-letter flag, MAKEFLAGS "
     "starts with its long options, and --no-print-directory refuses a legitimate call (MKI1)", MAKE,
     "findstring i,$(firstword -$(MAKEFLAGS)))", "findstring i,$(firstword $(MAKEFLAGS)))"),
    ("M5405", "the refusal of a MAKEFLAGS given on the command line taken out: make -i MAKEFLAGS= (or an "
     "exported MAKEFLAGS='i -- MAKEFLAGS=') hides -i from the head, and fault-rate's guard is ignored, its "
     "call run; a MAKEFLAGS=--no-print-directory typed is refused with -i's words (MKI1 r1)", MAKE,
     _CMDLINE, ""),
    ("M5164", "the command-line refusal reads MAKEFLAGS alone: a GNUMAKEFLAGS=i typed (or after the -- of an "
     "exported MAKEFLAGS) gives make -i without writing it in MAKEFLAGS, every recipe line ignored (MKI1 r1)",
     MAKE,
     "$(origin MAKEFLAGS) $(origin GNUMAKEFLAGS)", "$(origin MAKEFLAGS)"),
    ("M5165", "a MAKEFLAGS += -i in the Makefile, after the head: -i given from the Makefile itself, never read "
     "by the head — fault-rate's guard ignored, its call run, no -i typed (MKI1 r1)", MAKE,
     _FIRST, _FIRST + "MAKEFLAGS += -i\n"),
    ("M5166", "an override GNUMAKEFLAGS = i in the Makefile, after the head: make reads it as -i after the "
     "head has judged MAKEFLAGS (MKI1 r1)", MAKE,
     _FIRST, _FIRST + "override GNUMAKEFLAGS = i\n"),
    ("M5167", "the two head blocks swapped: the -i refusal reads a MAKEFLAGS typed on the command line first, "
     "and MAKEFLAGS=--no-print-directory is refused with -i's words, never the command line's (MKI1 r1)", MAKE,
     _CMDLINE + _HEAD, _HEAD + _CMDLINE),
]
TESTS = {
    "M5399": REFUSED,
    "M5400": LEGIT,
    "M5401": T + "test_a_read_shell_after_the_head_never_runs_under_make_i",
    "M5402": T + "test_the_makefile_declares_no_ignore",
    "M5403": REFUSED,
    "M5404": LEGIT,
    "M5405": CMDLINE,
    "M5164": CMDLINE,
    "M5165": T + "test_a_guard_on_a_line_of_its_own_stops_its_call_without_make_i "
             + T + "test_the_makefile_assigns_no_makeflags",
    "M5166": T + "test_a_guard_on_a_line_of_its_own_stops_its_call_without_make_i "
             + T + "test_the_makefile_assigns_no_makeflags",
    "M5167": CMDLINE,
}
