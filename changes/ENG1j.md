### Changed
- **The bench preflight reads Imladris status in either language** (ENG1j, #1417, compatibility step). It accepts deployed-reference, running-release and latest-release lines from the English host commands and from the French CD until it is reinstalled. An unreadable deployment reference is reported once, and a missing or unreadable latest release is kept out of the comparison in either language.
  - Tests: `tests/unit/test_bench_preflight.py`.
