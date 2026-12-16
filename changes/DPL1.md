### Fixed
- **The enquiry keeps its unfolding from one redraw to the next** (DPL1, #2046; `docs/design/console.md`). The
  enquiry's `<details>` on a card (`_enquiryNote`, `eregion_console/static/enquiry_card.js`) was drawn folded at each
  `refreshObservation` (every 30 s, and after each verdict, a hypothesis's given in the enquiry itself included): an
  enquiry being read folded under the reader's eyes. Its unfolding is now kept by the card's id, as the dossier's is
  (`_enquiryOpen`, as `_dossierOpen`), changed by its summary's click alone (`enquiryFold`, in `glorfindel.js`'s
  `ACTIONS`), the same in TO JUDGE and in the VM's « details » window. An enquiry never unfolded is drawn folded; a
  card without an id is never kept open.
  - Tests: `tests/unit/test_enquiry_learning.py`; mutants M4554–M4557 (`scripts/mutants/DPL1.py`).
