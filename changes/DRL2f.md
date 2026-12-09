### Fixed
- **The drill's minor points** (DRL2f, #1929; `docs/design/drill-rythme.md`, « DRL2f »;
  `docs/design/console.md`; `docs/design/drill-banc.md`; `docs/design/modele-de-menace.md`). Under
  « re-arm expected », said as soon as the disagreement is seen, the drill's thread now posts one
  message more when this slot's occurrence settles (its proof, its `missed`): the bot's key holds the
  slot's state and code once it is one of the occurrence's states, never one message per code of the
  wait. A slot missed under a disagreement is said first by the bot (« ❌ missed on this slot ») and its
  chip is red in the console, its mention kept. For another rhythm, the console's commands to copy name
  the Logic App's apply — `make orodruin-plan`, then `make orodruin-lock`, `drill_autostart_at` set as
  the check says — before `make orodruin-drill-arm`, never `terraform` itself; at the same rhythm, the
  check then the arming, no apply (`rearm` in `/api/dagorlad/drill`). The arming's guard of an exported
  `MAKEFLAGS` or `GNUMAKEFLAGS` also refuses the names the Makefile hands the drill (`EREGION_DRILL_*`,
  `DRILL_*`, `ORO_DRILL_*`): `DRILL_RETENTION=999` passed before Terraform's output.
  - Tests: `tests/unit/test_drill_watch.py` (the bot's thread from the waiting slot to its proof, a
    second code of the wait not reposted; the missed slot said first and red; the commands and the text
    rendered for another rhythm and the same), `tests/unit/test_drill_ops.py` (the internal names in an
    exported `MAKEFLAGS` and `GNUMAKEFLAGS`; DRL1's bytes test fails by an assertion naming the command,
    never `StopIteration`), `tests/unit/test_scheduled_drill.py` (one line per bound over the whole
    wait); mutants M7762 to M7769 (`scripts/mutants/DRL2f.py`).
