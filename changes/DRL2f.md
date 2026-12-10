### Fixed
- **The drill's minor points** (DRL2f, #1929; `docs/design/drill-rythme.md`, « DRL2f »;
  `docs/design/console.md`; `docs/design/drill-banc.md`; `docs/dagorlad.md`;
  `docs/design/modele-de-menace.md`). Under « re-arm expected », said as soon as the disagreement is
  seen, the drill's thread now posts one message more when this slot's occurrence settles (its proof,
  its `missed`): the bot's key holds the slot's state and code once it is one of the occurrence's
  states, never one message per code of the wait. On deployment, an installation whose current verdict
  is already a « re-arm expected » with a settled slot sees its key change: one message more, once, at
  the bot's first pass. A slot missed under a disagreement is said first by the bot (« ❌ missed on
  this slot ») and its chip is red in the console, its mention kept. For another rhythm, the console's
  commands to copy name the Logic App's apply — `make orodruin-plan`, then `make orodruin-lock`,
  `drill_autostart_at` set as the check says — before `make orodruin-drill-arm`, never `terraform`
  itself; the same rhythm's re-arming, the check then the arming, is shown only when a re-arming is
  expected (`rearm` in `/api/dagorlad/drill`): its commands are DRL2c's to the byte, the line that
  shows them (« the same rhythm, re-armed: … ») is new. The arming's and the check's guard of an
  exported `MAKEFLAGS` or `GNUMAKEFLAGS` refuses an assignment they carry, an escaped blank
  (`DRILL_RETENTION\ =999`, which make reads as `DRILL_RETENTION`'s assignment), a newline (the guard read line by
  line and missed what follows it; it now reads it as a blank) or a `$` (a `$(…)` in the name) among them: `DRILL_RETENTION=999`
  passed before Terraform's output, `ORO_TF=` or `PYTHON=` before the command, `ORO_DRILL_ORIGIN=:` or
  `MAKELEVEL=1` before the guard itself; `DRILL_VMS=` (a public name of `orodruin-exercise`) is
  refused too, a prudent refusal. The guard is an `override` (neither the command line nor
  `MAKEFLAGS` replaces it), a `MAKELEVEL` spares it only when it comes from the environment, and
  `make -e` or `--eval` are refused; flags alone, `make -C` and `make -n` go on. It guards against an
  accident; against a hostile environment it is no boundary: an exported `MAKEFILES` changes the Makefile before it, a
  `SHELL=` or a `MAKELEVEL=` from `MAKEFLAGS` enter its line before its refusal.
  - Tests: `tests/unit/test_drill_watch.py` (the bot's thread from the waiting slot to its proof, a
    second code of the wait not reposted; the missed slot said first and red; the commands and the text
    rendered for another rhythm and the same, the same rhythm's line only under a re-arming expected),
    `tests/unit/test_drill_ops.py` (assignments in an exported `MAKEFLAGS` and `GNUMAKEFLAGS`, the
    guard's own name, `MAKELEVEL`, a name ending in an escaped blank or tab, a newline and a `$(…)` in
    a name among them; `make -e` and `--eval`; the guard not replaced from
    the command line; DRL1's bytes test fails by an assertion naming the command, never
    `StopIteration`), `tests/unit/test_scheduled_drill.py` (one line per bound over the whole wait);
    mutants M7762 to M7770 and M5393 to M5395 (`scripts/mutants/DRL2f.py`).
