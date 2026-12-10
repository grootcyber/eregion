### Security
- **`make -i` is refused by the Makefile, for every target, before anything runs** (MKI1, #1933;
  `docs/operations.md`, « CLI — référence complète »; `docs/design/modele-de-menace.md`;
  `docs/design/drill-rythme.md`, « DRL2g »; `infra/orodruin/README.md`). Under `make -i` (typed,
  `--ignore-errors`, or an `i` in an exported `MAKEFLAGS` or `GNUMAKEFLAGS`), make ignores the error of
  a recipe line and of a prerequisite: a guard's `exit 1` on a line of its own, or a guard that is a
  prerequisite, no longer stopped the command it protects (DRL2g found 116 such pairs besides the
  drill's). The Makefile's head now reads the one-letter flags (the first word of `MAKEFLAGS`) and
  stops with `make -i … would ignore the guards' refusals: nothing done. Run it again without -i`: no
  target, no prerequisite, no read `$(shell …)` runs. An `i` in a long option
  (`--no-print-directory`), in an option's argument (`-I infra`, `--debug=i`) or in a typed value does
  not count; `-k`, `-j`, `-n`, `-s`, `-C` and sub-makes go on as before. **A `MAKEFLAGS` or
  `GNUMAKEFLAGS` given on the command line is refused first** (r1): typed (`make -i MAKEFLAGS=`,
  `make GNUMAKEFLAGS=i`), or after the `--` of an exported `MAKEFLAGS` or `GNUMAKEFLAGS`
  (`MAKEFLAGS='i -- MAKEFLAGS='`). Such a `MAKEFLAGS` replaced the value the `-i` refusal reads while
  make kept its `-i` (`Error 1 (ignored)`, then the command ran), such a `GNUMAKEFLAGS=i` gave `-i`
  without writing it in `MAKEFLAGS`, and a typed `MAKEFLAGS=--no-print-directory` was refused with
  `-i`'s words; the refusal now says `MAKEFLAGS or GNUMAKEFLAGS given on the command line would hide
  make's own flags from the -i check: nothing done. Pass the flags themselves, or export MAKEFLAGS`.
  An exported `MAKEFLAGS` (no assignment in it) goes on as before. The Makefile declares no `.IGNORE`
  and assigns neither `MAKEFLAGS` nor `GNUMAKEFLAGS` (a `MAKEFLAGS += -i` after the head would give
  `-i` the head never read), and tests forbid both. The drill's one-shell guard (DRL2g) stays,
  defence in depth. Not refused, deliberately: the gestures that change the Makefile itself —
  `make --eval='.IGNORE:'` or `--eval='MAKEFLAGS+=…'`, an exported `MAKEFILES`, `make -f <other
  file>` (outside the 10/12 decision; the drill's guard already refuses `--eval`). Measured under GNU
  Make 4.3 and 4.4.1. Nothing else changes for the operator: only `make -i`, and a `MAKEFLAGS` or
  `GNUMAKEFLAGS` assigned on the command line, are no longer accepted (the drill's disarming included:
  run it without them).
  - Tests: `tests/unit/test_make_ignore.py` (every form of `-i` — typed, `--ignore-errors`, `-ki`,
    `-ni`, `-i -j4`, `MAKEFLAGS=i`, `ik`, `i -- X=1`, `GNUMAKEFLAGS=i` — on the drill's check, arming
    and disarming, a local read and the default goal: the fake python's journal empty, the refusal in
    stderr; every form of a `MAKEFLAGS` or `GNUMAKEFLAGS` given on the command line, on `fault-rate`
    (its guard on a line of its own), the drill's check and a local read, refused in its own words; a
    guard on a line of its own stopping its call without `-i`; the legitimate forms reaching their
    call, `-I infra`, `--debug=i` and an exported `MAKEFLAGS=--no-print-directory` included; a real
    sub-make, and one under a parent's `-i`; a read `$(shell)` after the head never run; no `.IGNORE`,
    no assignment of `MAKEFLAGS` or `GNUMAKEFLAGS`), `tests/unit/test_drill_ops.py` (DRL2g's tests
    under `-i` on a copy of the Makefile without the two head blocks); mutants M5399 to M5405 and
    M5164 to M5167 (`scripts/mutants/MKI1.py`).
