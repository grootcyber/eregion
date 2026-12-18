### Fixed
- **The mutation harness never counts a run that measured nothing as a catch** (MTN2, #2091;
  `docs/sessions.md`, « Tes mutants, tous attrapés »). `scripts/mutation_check.py` counted a mutant
  caught as soon as pytest exited non-zero, exit 5 (no test selected: a `-k` whose test was renamed)
  and exit 4 (a test path or node not found) included. Elsewhere the unmutated run of the target
  stopped the pass first; but the release gate's `--skip-machine-baseline` leaves out that run for a
  machine's file, and there such a mutant was counted caught. Exit 4 or 5 now raises, as a copy that
  cannot import does: the pass stops, naming the target and the exit — never a catch, never a
  survivor. A failed test (1) or a broken collection (2) is still a catch. The unmutated run still
  stops a shard on it (exit 2), now saying « no test selected » or « not found » rather than
  « fails »; so does `--narrow`'s. `scripts/mutant_anchors.py` takes a parameter's id off a node
  before cutting it on `::`, so an id that holds one no longer cuts the name; the tree's check of the
  tests a mutant names now gives its true reason to skip in a copy the harness measures (no `.git`).
  Mutants M1325–M1328.
  - Tests: `tests/unit/test_mutant_timeout.py`, `tests/unit/test_mutant_anchors.py`.
