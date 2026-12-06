### Fixed
- **The tests of a webhook post bounded by its deadline wait for the post's thread to begin, never read it at once** (FLK2, #1781). The caller returns at the deadline while the post goes on in a thread of its own, which under load may not have begun: the tests wait for it (`Event.wait`) where they read it at once, and a held post has begun before the test lets it go. Nothing of Glorfindel changed.
  - Tests: `tests/unit/test_notify_bounded.py`, `tests/unit/test_webhook_unwaited.py`, `tests/unit/test_bot_fallback.py`.
