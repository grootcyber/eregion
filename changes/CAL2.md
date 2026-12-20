### Fixed
- **The calibration tells a card decided again after its verdict by its `decided_at`, no longer by its
  `updated_at`: a card the watch only noted after its verdict counts again** (CAL2, #2116;
  `docs/observation.md`, `docs/raisonnement.md`, `docs/glorfindel.md`). `calibration.judged_confidence` left out
  the verdict of a card whose confidence a re-fire had rewritten once (`first_confidence`) as soon as its
  `updated_at` passed its `verdict_at`; but `updated_at` also moves with a note of the watch (`refresh`: the
  corroboration's wait, the drain, the reassertion; `note_identity_check`; `note_door_read`), so those cards left
  the report by confidence and the learned threshold of the gate though the confidence judged was still theirs —
  always the same cards, those the watch notes. Since DOS13 the watch writes `decided_at` at the card's creation
  and with each rewrite of its confidence, in the same place (`escalations.record`'s material re-fire, the only
  write of a card's confidence after its creation), never with a note: the calibration reads it. A card of before
  DOS13, without `decided_at`, keeps the rule on its `updated_at`; a `decided_at` there but unreadable (`null`
  included, never replaced by `updated_at`), or no readable `verdict_at`, never counts. The limit written: a
  future write of a card's confidence must write `decided_at` with it.
  - Tests: `tests/unit/test_observation.py`.
  - Mutants: M4593-M4595 (`scripts/mutants/CAL2.py`).
