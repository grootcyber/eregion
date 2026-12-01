### Changed
- **Imladris CD reminders, checks and deployment notices are in English** (ENG1hb, #1417). Credential expiry and renewal notices include ISO dates, and the workstation reads reminders from installed agents in either language.
  - Tests: `tests/unit/test_host_cd.py`, `tests/unit/test_pair_rotate.py`, `tests/unit/test_console_rotate.py`.
