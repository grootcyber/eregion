### Fixed
- **The tests of a block placed and lifted while the activity detector waits no longer depend on the clock** (FLK10, #1799). The first reply of the played workspace places and lifts the block; under a loaded runner it took longer than the wait's 0.3 s, and `poll_alert` ended on its delay before a second reply. The wait now runs on a clock of the test that moves only by its own sleeps: the second reply always comes, and the wait that ends with nothing stays short. Nothing of Glorfindel changed.
  - Tests: `tests/unit/test_own_writes_sweep.py`.
