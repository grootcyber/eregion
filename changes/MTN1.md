### Fixed
- **The check before a push says a test a mutant names that the tree no longer holds** (MTN1, #2087;
  `docs/sessions.md`, « Avant de pousser »). Each mutant names the tests that must catch it: the harness's
  own `TESTS`, a lot's `TESTS` and a lot's `TESTS_ALSO`. `scripts/mutant_anchors.py` read none of them
  (only `scripts/mutants/narrowed.json`), so a test renamed or removed, or a test file renamed, passed
  in silence; the unmutated run of its target then failed (pytest: not found) and stopped the night's
  pass or the release gate — or, at the gate, which skips a machine's unmutated run, the mutant's own
  run, whose `-k` selected nothing, was counted caught (refused since MTN2). It now reads every target as the harness assembles it, the control set
  included: a file missing or untracked, or a node whose function, or whose class, its file no longer
  defines, is a fault naming the mutant and where the name is written (the harness, a lot's file, or the
  lot whose `TESTS_ALSO` added it). Read as text, never by pytest: a parameter's id (`[…]`) is not
  read. The reading is shared with the narrowed nodes' check, which now checks a node's class too.
  No stale name was found on `main`; the check adds well under a second. Mutants M2625–M2627.
  - Tests: `tests/unit/test_mutant_anchors.py`.
