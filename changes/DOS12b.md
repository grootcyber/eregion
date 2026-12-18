### Fixed
- **A card's hypotheses are read only from a list: TO JUDGE, the watch's pass and the bot** (DOS12b, #2074).
  `hypothesis_verdict.hypotheses_of` iterated the enquiry's `hypotheses` whatever its type: a line written by hand
  (`5`, `true`) raised a `TypeError` in `escalations.to_judge`, which took `/api/to-judge` down for every card, and
  the bot's TO JUDGE count with it. Any other type now shows no hypothesis: the card stays listed, its
  `hypothesis_verdicts` `{}`. The two other readers of a stored card follow the same rule: the watch's pass
  (`enquiry/apprentissage.py`, `du_carte`) draws no event from such a card instead of stopping on it, and the bot's
  embed (`bot_hypotheses.hypotheses`) shows no hypothesis field nor menu. A list is read as before (an item
  without an `id` ignored, the id cut at 60). The watch always writes a list.
  - Tests: `tests/unit/test_observation.py`, `tests/unit/test_enquiry_learning.py`.
