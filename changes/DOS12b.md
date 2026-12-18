### Fixed
- **TO JUDGE reads a card's hypotheses only from a list** (DOS12b, #2074). `hypothesis_verdict.hypotheses_of`
  iterated the enquiry's `hypotheses` whatever its type: a line written by hand (`5`, `true`) raised a `TypeError` in
  `escalations.to_judge`, which took `/api/to-judge` down for every card, and the bot's TO JUDGE count with it. Any
  other type now shows no hypothesis: the card stays listed, its `hypothesis_verdicts` `{}`. A list is read as
  before (an item without an `id` ignored, the id cut at 60). The watch always writes a list.
  - Tests: `tests/unit/test_observation.py`.
