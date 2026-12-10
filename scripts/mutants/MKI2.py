"""MKI2 (#1938): make --eval (or -E) refused by the Makefile, at its head, before MKI1's blocks and before
anything runs: typed or exported in MAKEFLAGS or GNUMAKEFLAGS, whatever its value; read from make's own
variable -*-eval-flags-*-, then a --eval=… word among MAKEFLAGS' options, before its first -- word
(Makefile, its head; tests/unit/test_make_ignore.py). M5170–M5174, then M5169 (r1).

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
MAKE = "Makefile"
T = "tests/unit/test_make_ignore.py::"
REFUSED = T + "test_every_form_of_make_eval_is_refused_before_anything_runs"

# The MAKEFLAGS word, read among make's options only: before the first "--" word of MAKEFLAGS (r1).
_OPTIONS = "$(subst ¤, ,$(firstword $(subst ¤--¤,$(if ,, ),x¤$(subst $(if ,, ),¤,$(MAKEFLAGS))¤)))"
_FALLBACK = "$(filter --eval=%," + _OPTIONS + ")"
_IF = "ifneq (,$(filter-out undefined,$(origin -*-eval-flags-*-))" + _FALLBACK + ")\n"
_ERROR = ("$(error make --eval (or -E, typed or in an exported MAKEFLAGS or GNUMAKEFLAGS) puts text before the "
          "Makefile and could undo its guards: nothing done. Run it again without --eval)\n")
_BLOCK = _IF + _ERROR + "endif\n"
_MKI1_HEAD = ("ifneq (,$(findstring i,$(firstword -$(MAKEFLAGS))))\n"
              "$(error make -i (or an i in an exported MAKEFLAGS or GNUMAKEFLAGS) would ignore the guards' "
              "refusals: nothing done. Run it again without -i)\nendif\n")
_FIRST = "PYTHON := .venv/bin/python\nPIP    := .venv/bin/pip\n"

MUTANTS = [
    ("M5170", "the refusal of --eval taken out: make --eval=X=1 reads text before the Makefile and runs every "
     "target; -i --eval=MAKEFLAGS= hides -i from MKI1's head under make 4.3, fault-rate's guard ignored (MKI2)",
     MAKE,
     _BLOCK, ""),
    ("M5171", "the detection reduced to $(findstring --eval,$(MAKEFLAGS)): --eval=MAKEFLAGS= (make 4.3), "
     "--eval='override MAKEFLAGS=' or 'undefine MAKEFLAGS' (4.3 and 4.4.1) empty what it reads, and the call "
     "runs (MKI2)", MAKE,
     _IF, "ifneq (,$(findstring --eval,$(MAKEFLAGS)))\n"),
    ("M5172", "the detection reduced to make's own variable, the --eval=… word of MAKEFLAGS no longer read: "
     "should a make to come rename its internal -*-eval-flags-*-, every --eval goes on (MKI2; replaces « the "
     "typed form alone », which has no sense here: make defines its variable and writes --eval= in MAKEFLAGS "
     "for the typed and the exported forms alike)", MAKE,
     "$(origin -*-eval-flags-*-))" + _FALLBACK + ")", "$(origin -*-eval-flags-*-)))"),
    ("M5173", "the refusal placed after the head's first definitions: a read-time $(shell) there (an include, "
     "an $(eval)) runs the fake python before it under make --eval (MKI2)", MAKE,
     (_BLOCK, _FIRST), ("", _FIRST + _BLOCK)),
    ("M5174", "the refusal of --eval placed after MKI1's blocks: -i --eval=X=1, or --eval=X=1 MAKEFLAGS= typed, "
     "refused in MKI1's words, never --eval's — the operator told the wrong cause (MKI2)",
     MAKE,
     (_BLOCK, _MKI1_HEAD), ("", _MKI1_HEAD + _BLOCK)),
    ("M5169", "the MAKEFLAGS word read in the whole MAKEFLAGS again, not among make's options only: under make "
     "4.4.1, a typed NOTE='some --eval=X=1' (written NOTE=some\\ --eval=X=1 after the -- of MAKEFLAGS, the "
     "escaped blank cutting a word --eval=X=1), exported or handed to a sub-make, is refused though no --eval "
     "was given (MKI2 r1)", MAKE,
     _FALLBACK, "$(filter --eval=%,$(MAKEFLAGS))"),
]
TESTS = {
    "M5169": (T + "test_the_makeflags_word_is_read_among_makes_options_only "
              + T + "test_a_value_holding_eval_is_no_eval"),
    "M5170": REFUSED,
    "M5171": REFUSED,
    "M5172": T + "test_without_makes_own_variable_the_makeflags_word_still_refuses",
    "M5173": T + "test_a_read_shell_after_the_head_never_runs_under_make_eval",
    "M5174": REFUSED,
}
