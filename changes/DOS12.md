### Fixed
- **The block « since the decision » in TO JUDGE too** (DOS12, #2036; `docs/design/console.md`). DOS11 drew it in a
  VM's « details » window only: `escalations.to_judge` built each card from a closed list of keys, without the card's
  enquiry nor the time of its decision, so `/api/to-judge` never allowed it. Each card of TO JUDGE now carries
  `enquete` (as the watch wrote it, bounded at its writing, never rewritten; `null` when absent or of another shape),
  `timestamp` and `updated_at` (`null` on a card of before). The list already went through the dossiers and drew the
  card as its VM's window does: the block shows there with a gap, the card's enquiry too; a card of before keeps its
  place, without the block.
  - The enquiry in the list says the verdicts given on its hypotheses (`hypothesis_verdicts`, read again as
    `hypothesis_verdict.of` reads them; `null` without an enquiry), and a verdict given reads TO JUDGE again: the line
    says « your verdict », as its VM's window does. Unfolding the enquiry in a line no longer opens its VM's window; a
    hypothesis or a read that is no object (a hand-written line of the store) is left out, never a throw that freezes
    the list.
  - Limit: the block's « decision » is the card's last update (`updated_at`), which usually follows its decision but
    also moves on `refresh()`, an identity check or a door read.
  - Tests: `tests/unit/test_observation.py`, `tests/unit/test_dossier_console.py`,
    `tests/unit/test_enquiry_learning.py`; mutants M4546–M4553 (`scripts/mutants/DOS12.py`); the anchor of M4929
    (JUG1) follows the list of keys.
