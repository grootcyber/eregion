### Fixed
- **The night's guard compares each CI step with the same step of main, never a total** (NGL2, #2073;
  `docs/sessions.md`, « La garde »). A step run without xdist could print a summary of its own (« 9999
  passed ») and leave with `os._exit(0)`: the inflated sum covered tests dropped from another step. Steps are now
  paired by their command (the script lines of their header, never their `env:`), then by rank; a step on one
  side only, or a different number of steps of one command, is refused. In each step, `collected` never goes
  down and must rise by the tests the diff adds by name in the files that step collects (exactly, when the
  step names only `.py` files); `skipped`, `xfailed` and `deselected` never go up. A test added where its
  step's command cannot be read, or in a file no step runs, is refused. The « invariants » job (CIJ1) is still
  read, for runs from before and after it.
  - Tests: `tests/unit/test_night_guard.py`; mutants M2324–M2329 (`scripts/mutants/NGL2.py`).
