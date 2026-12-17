### Fixed
- **The Runs view names a run's dedicated subscription, never its id** (STP2, #2057; `docs/dagorlad.md`,
  `docs/design/console.md`). Since STS1, a run confined to its dedicated subscription has one target,
  `/subscriptions/<id>`, and the Runs view showed the subscription's GUID: on the window's line, in the title of its
  NOT ENROLLED chip, on hover and in its detail. The API now gives each window `target_names`, each target named as
  Stop all names it (`board.stop_target`, STP1), and these four places say `dedicated subscription`. A VM keeps its
  name, and its full id on hover, to the byte. A name that is missing, empty or not a string (a host from before)
  falls back to the last segment, as before. The NOT ENROLLED chip itself still shows on such a run: it comes from
  the console's own enrollment check (by tags), while for the watch the dedicated subscription stands for enrollment.
  - Tests: `tests/unit/test_console_exercises.py`; mutants M2218 to M2223 (`scripts/mutants/STP2.py`).
