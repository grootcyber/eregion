### Fixed
- **Stabilized the host CD tests under runner load** (FLK8, #1452). Fake rule checks wait for the simulated command to finish, and fake Docker publishes its state atomically so an interrupted check cannot make the watch appear absent.
  - Tests: `tests/unit/test_host_cd.py`.
