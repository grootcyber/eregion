### Changed
- **The console API serves the watch-card title from the catalog shared with Discord** (WTH1b, #1424, `docs/glorfindel.md`). The console renders the title as text and falls back to the existing type label when the field is missing.
  - Tests: `tests/unit/test_bot_watch_thread.py` and `tests/unit/test_console_watch_cards.py`. Mutants M8969–M8972.
