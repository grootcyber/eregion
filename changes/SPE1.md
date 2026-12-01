### Fixed
- **A failed Stratus phase says the cause Stratus gave** (SPE1, #1457, `docs/operations.md`). Stratus writes Terraform's error on stdout and often leaves stderr empty, so a failed `warmup`, `detonate`, `revert` or `cleanup` read `exited 1:` with no cause, and the phase had to be replayed to learn it. The error now carries stderr when it says something, else stdout, its last 600 characters; the success path and the journal are unchanged, and the console still prints the error through `outside()`.
  - Tests: `tests/unit/test_annatar_stratus.py`, `tests/unit/test_annatar_console.py`.
