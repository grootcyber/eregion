### Fixed
- **A mutant caught again after the output went English** (REL073b, #1471): `glorfindel rules` silent on a shipped rule turned off (M1319). The loader's note now shares the first words of the CLI's own line, and the test read only those; it reads the whole line now.
  - Tests: `tests/unit/test_forged_logs.py`.
