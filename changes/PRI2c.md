### Added
- **The watch reports an essential priority lost outside the signed queue** (PRI2c, #1232, `docs/design/classification.md`). It compares the last valid levels with each configuration read, including at startup, and opens an informational watch card for each affected name or pattern.
  - Tests: `tests/unit/test_priority_losses.py`, `tests/unit/test_config_queue.py`.
