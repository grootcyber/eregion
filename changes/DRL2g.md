### Fixed
- **The drill's arming guard holds under `make -i`, and the console no longer promises « no apply »**
  (DRL2g, #1931; `docs/design/drill-rythme.md`, « DRL2g »; `infra/orodruin/README.md`;
  `docs/operations.md`; `docs/design/console.md`; `docs/design/drill-banc.md`; `docs/dagorlad.md`).
  The recipe of `make orodruin-drill-check` and `make orodruin-drill-arm` had three lines: the guard of
  origin, then `DRILL` and `TARGETS` required, then the call to `drill_ops.py`. Under `make -i` (typed,
  or an `i` in an exported `MAKEFLAGS` or `GNUMAKEFLAGS`), make ignores a recipe line's error and runs
  the next one: the guard's refusal was ignored, and `drill_ops.py` ran with what it refused — a `DAYS`
  exported in the shell, an assignment in an exported `MAKEFLAGS`, an arming without `TARGETS`. The
  three are now one recipe line, one shell: the guard's `exit` stops the call, and `make -i` only exits
  0. Its words, its meaning and its `override` are kept; the disarming, which has no guard, is
  untouched. Measured under GNU Make 4.3 and 4.4.1. Under « re-arm expected », the console's
  same-rhythm line said « no apply »: false when the Logic App wakes Orodruin on other days than the
  permit's, the check then answering « apply first, drill_autostart_at = … ». The console never knows
  the Logic App: the line now says the check tells whether the apply comes first, and names it
  (`make orodruin-plan`, then `make orodruin-lock`); its commands stay DRL2c's, to the byte.
  - Tests: `tests/unit/test_drill_ops.py` (the check and the arming under `make -i`, `MAKEFLAGS=i`
    and `GNUMAKEFLAGS=i` exported: a `DAYS` exported, an assignment in `MAKEFLAGS`, an arming without
    `TARGETS` — the fake python's log empty, the guard's words in stderr; `-i`, `-j4`, `-k` legitimate
    calls reaching `drill_ops.py` once; the disarming under `-i` untouched),
    `tests/unit/test_drill_watch.py` (the same rhythm's line, rendered, leaves the apply to the check);
    mutants M5396 to M5398 (`scripts/mutants/DRL2g.py`).
