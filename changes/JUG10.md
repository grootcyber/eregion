### Changed
- **A card to judge that reads** (JUG10, #2028; `docs/design/console.md`). Jonathan on the card « Create forensic
  snapshot 62% », unfolded in its VM's window: a long card, « less » at the bottom only, the dossier unfolded over
  about three screens, HAPPENED four of the watch's notes glued together with the fact in grey under them, and a card
  folded unfolded again when opened by To judge. Decided on a mockup: unfolded, **Glorfindel first**, then Happened;
  **Happened says the fact first**, then the watch's notes one a line, two lines each, counted, in full on « ▸ all »
  (the reason cut where the watch glued them, « . — » then a capital, never rewritten); folded, the card says the
  fact, not the first note; **the dossier folded** in the card as everywhere else; **« ▾ less » at the top too**;
  **the operator's fold kept whatever the way back** (a line of To judge unfolds a card only if the operator never
  folded it; never opened, it opens unfolded). A card without a fact apart keeps its reason in one block; a window's
  card with nothing to judge (`_cardBody`) is unchanged.
  - Tests: `tests/unit/test_console_judge_card.py`, `tests/unit/test_dossier_console.py`; mutants M2252–M2259
    (`scripts/mutants/JUG10.py`).
