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
  `undefine` changes it, measured under 4.3 and 4.4.1), then the `--eval=…` word of `MAKEFLAGS`, should
  a later make rename that variable. A typed value holding `--eval` (`NOTE=--eval`) is no `--eval` and
  goes on (the drill's guard, more cautious, still refuses it). Still not refused, deliberately: what
  the `--eval` text runs itself (a `$(shell …)`, an `include`), read before the head; an exported
  `MAKEFILES`; `make -f <other file>`. Nothing else changes for the operator: no recipe, workflow or
  documented gesture passes `--eval`; to read a variable of the Makefile, pass
  `-f Makefile -f probe.mk` instead.
  - Tests: `tests/unit/test_make_ignore.py` (21 forms of `--eval` — typed, `-E`, `-sE`, with `-i`,
    emptying or overriding `MAKEFLAGS`, undefining make's own variable, exported in `MAKEFLAGS` or
    `GNUMAKEFLAGS` — on `fault-rate`, the drill's check and a local read: the fake python's journal
    empty, the refusal in stderr, never MKI1's words; the `MAKEFLAGS` word still refusing on a copy
    without make's own variable; a typed value holding `--eval` going on; a read `$(shell)` after the
    head never run; no recipe handing make an `--eval`; `-i GNUMAKEFLAGS=` refused), and
    `tests/unit/test_drill_ops.py` (the drill's own `--eval` refusal, on a copy without the head
    block); `tests/unit/test_profiles.py`, `test_host_ssh.py` and `test_identity_act.py` probe the
    Makefile with `-f Makefile -f probe.mk` instead of `--eval`; mutants M5170 to M5174
    (`scripts/mutants/MKI2.py`).
