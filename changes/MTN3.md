### Fixed
- **A collection error a mutant causes is a catch again** (MTN3, #2096; `docs/sessions.md`,
  « Tes mutants, tous attrapés »). Since MTN2, `scripts/mutation_check.py` refused every pytest
  exit 4 or 5 as no measure. But a mutant that breaks the module a test node is in (a `SyntaxError`,
  an error raised on import) makes pytest exit 4 (« found no collectors »), not 2: the 0.8.10's
  release gate stopped on four such catches (M3423, M3805, M6587, M7511). An exit 4 or 5 now counts
  caught when pytest's output holds its header for a module it could not collect
  (`ERROR collecting <file>`, « test session » aside) and says no path or node not found; without
  one it stays no measure, as MTN2 made it (a test renamed, a `-k` that selects nothing). The
  unmutated run still stops the pass on a collection error, now said « fails ». The night's pass
  (`scripts/mutation_night.py`) judges by the same function (`judged`) instead of its own copy of
  the rule, so it now refuses exit 4 too. Mutants M1356–M1359.
  - Tests: `tests/unit/test_mutant_timeout.py`, `tests/unit/test_mutation_night.py`.
