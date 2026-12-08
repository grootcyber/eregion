### Fixed
- **The neutralization of a restore is excused whole, by its correlationId: the door no longer reads open
  on every restore** (LEV3c, #1884; `docs/design/levee-probation.md` §3.3 and §4.2,
  `docs/design/registre-isolation.md` R-E10, `docs/design/modele-de-menace.md`). The activity log of two
  restores of the bench, read on 08/12 (Q19), gives an asynchronous operation's form: its Started and
  Accepted under one operationId, its Succeeded under one of its own whose correlationId names the first.
  Read by its operationId alone, the neutralization's Started and Accepted were a third party's gestures.
  The door and the restore watch now ask for `correlationId`; each gesture carries it
  (`observed_actors`). The neutralization excuses, for the principal that made the Succeeded and that
  principal alone, that Succeeded under its own operationId, and the Started and Accepted under the
  operationId its correlationId names, between the isolation and that Succeeded; both ids read whatever
  their case. Another operation under the same correlationId (a client may set it), a Failed under that
  operationId or a gesture out of that window, another command of the same principal, another principal
  that restores, are third parties. The deallocation that ties the command to the restore is read with the
  events of its correlationId, each held to every condition (a Started begun before the command's success,
  or by another caller, ties nothing): a condition more, never one less; its Started and Accepted, so read,
  are no longer read alone besides (the card no longer says it "has no Succeeded"). Still to measure at the
  bench of 12/12: the order of the deallocation's Started and the command's Succeeded — inverted, every
  lift is held ("begins before the command's success"), the safe way. The in-memory Azure of the tests
  writes the activity log in the measured form.
  - Tests: `tests/unit/test_lift.py`, `tests/unit/test_recovery_lift_tie.py`,
    `tests/unit/test_recovery_watch.py`; mutants M5693 to M5697 (`scripts/mutants/LEV3c.py`).
