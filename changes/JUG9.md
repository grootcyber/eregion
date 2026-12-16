### Fixed
- **HAPPENED says a detection's words once** (JUG9, #2026; `docs/design/console.md`). Jonathan on the card « NSG
  changed outside Glorfindel »: the same text twice, white then grey. A card of the control plane or of an identity
  writes its reason as its explanation followed by its severity (« Severity: high. Detection only: … human review. »);
  the console hid the grey line only when it was the very same text. It now goes when the reason already holds it, in
  the card (`judge_card.js`) and in a tile's details (`_cardBody`); an explanation the reason does not hold, the
  model's, stays under it.
  - Tests: `tests/unit/test_console_judge_card.py`; mutants M7953–M7955 (`scripts/mutants/JUG9.py`).
