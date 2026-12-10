### Security
- **`make --eval` (or `-E`) is refused at the head of the Makefile, before anything runs** (MKI2,
  #1938; `docs/operations.md`, « CLI — référence complète »; `docs/design/modele-de-menace.md`). The
  text of a `--eval` is read before the Makefile and could undo its guards: under GNU Make 4.3,
  `make -i --eval=MAKEFLAGS=` emptied the variable MKI1's `-i` refusal reads, and the guard's error
  was then ignored. The refusal comes first, typed (`--eval=…`, `--eval …`, `-E …`, `-sE …`) or in an
  exported `MAKEFLAGS` or `GNUMAKEFLAGS` (`MAKEFLAGS='-E X=1'`), whatever its text, and says
  `make --eval (or -E, typed or in an exported MAKEFLAGS or GNUMAKEFLAGS) puts text before the Makefile
  and could undo its guards: nothing done. Run it again without --eval`. It reads make's own variable
  for every `--eval` (`-*-eval-flags-*-`, origin « automatic »: no assignment, `override` or
  `undefine` changes it, measured under 4.3 and 4.4.1), then an `--eval=…` word among the options of
  `MAKEFLAGS`, before its first `--` word, should a later make rename that variable. A typed value
  holding `--eval` is no `--eval` and goes on, under make 4.3 and 4.4.1, typed, exported after the `--`
  of a `MAKEFLAGS` or handed to a sub-make, even after a blank (`NOTE=--eval`, `NOTE='some
  --eval=X=1'`, which make 4.4.1 writes `NOTE=some\ --eval=X=1` after that `--`: a filter of the whole
  `MAKEFLAGS` took it for an option); the drill's guard, more cautious, still refuses it. Still not
  refused, deliberately: what
  the `--eval` text runs itself (a `$(shell …)`, an `include`), read before the head; an exported
  `MAKEFILES`; `make -f <other file>`. Nothing else changes for the operator: no recipe, workflow or
  documented gesture passes `--eval`; to read a variable of the Makefile, pass
  `-f Makefile -f probe.mk` instead.
  - Tests: `tests/unit/test_make_ignore.py` (20 forms of `--eval` — typed, `-E`, `-sE`, with `-i`,
    emptying or overriding `MAKEFLAGS`, undefining make's own variable, exported in `MAKEFLAGS` or
    `GNUMAKEFLAGS` — on `fault-rate`, the drill's check and a local read: the fake python's journal
    empty, the refusal in stderr, never MKI1's words; the `MAKEFLAGS` word still refusing on a copy
    without make's own variable, read among `MAKEFLAGS`' options only; a value holding `--eval` going
    on, after a blank too, typed, exported or handed to a real sub-make; a read `$(shell)` after the
    head never run; no recipe handing make an `--eval`; `-i GNUMAKEFLAGS=` refused), and
    `tests/unit/test_drill_ops.py` (the drill's own `--eval` refusal, on a copy without the head
    block); `tests/unit/test_profiles.py`, `test_host_ssh.py` and `test_identity_act.py` probe the
    Makefile with `-f Makefile -f probe.mk` instead of `--eval`; mutants M5169 to M5174
    (`scripts/mutants/MKI2.py`).
