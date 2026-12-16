### Fixed
- **Stop all names a run's dedicated subscription, never its id** (STP1, #2053; `docs/dagorlad.md`,
  `docs/design/console.md`). Since STS1, a run of an engine confined to its dedicated subscription has one target,
  `/subscriptions/<id>`, and Stop all listed it by the subscription's GUID. It now says `dedicated subscription`.
  Both decide together: the window's confinement (`confinement_of`; an unknown value or not a string is none) and
  the target exactly a subscription's scope, its case aside. The target's shape alone never does, and within such a
  window a target that is not that scope keeps its name: a VM is never said a subscription. A run without a
  confinement keeps its VM's name, to the byte; the rows still in their grace follow the same rule.
  - Tests: `tests/unit/test_console_dagorlad_request.py`; mutants M6254, M6255, M3124 and M3125
    (`scripts/mutants/STP1.py`).
