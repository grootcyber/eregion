### Fixed
- **The block « since the decision » in TO JUDGE too** (DOS12, #2036; `docs/design/console.md`). DOS11 drew it in a
  VM's « details » window only: `escalations.to_judge` built each card from a closed list of keys, without the card's
  enquiry nor the time of its decision, so `/api/to-judge` never allowed it. Each card of TO JUDGE now carries
  `enquete` (as the watch wrote it, bounded at its writing, never rewritten; `null` when absent or of another shape),
  `timestamp` and `updated_at` (`null` on a card of before). The list already went through the dossiers and drew the
  card as its VM's window does: the block shows there with a gap, the card's enquiry too; a card of before keeps its
  place, without the block.
  - Tests: `tests/unit/test_observation.py`, `tests/unit/test_dossier_console.py`; mutants M4546–M4549
    (`scripts/mutants/DOS12.py`); the anchor of M4929 (JUG1) follows the list of keys.
