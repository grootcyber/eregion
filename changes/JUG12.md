### Fixed
- **The minor remarks of five relectures, on the cards to judge and on Dagorlad** (JUG12, #2047;
  `docs/design/console.md`, `docs/dagorlad.md`).
  - **A duplicate whose card left entries aside** (UND2's relecture). The card keeps ten entries, the newest; the
    address decided may be among those it did not keep. Its chip now says `maybe another address`, `other addresses`
    (no number) or `maybe other addresses` when the only address kept is the decision's; its title says why. Several
    logins not checked: `N logins not checked`. The store is read once a request for the two views that need it
    (`who_seen`, `dedup_card`), in `/api/state` as in `/api/to-judge` (`undecided_view.store_once`).
  - **The burst of an address** (JUG8's relecture). « Older than a day » is now exact: a card exactly 24 hours
    before is still of the burst. Helps' title says the cards judged a real threat or unsure are left apart.
  - **The time to contain** (DAG1's relecture). A campaign's RESPONSE line without a median counts those contained
    alone without a time too (`— no time counted (2 contained alone without a time, each incident says why)`).
    Dagorlad's Runs says `T0 not believed` when every run contained alone without a time has its T0 refused, as the
    server counts them (`untimed_refused`, new in `/api/dagorlad/indicators`). A host from before it keeps the old
    rule.
  - **The watch's notes measured** (JUG11's relecture). Every box is read before any `▸ all` is written: a write
    between two reads laid the page out again for each box of a long To judge list. The To judge list and the
    details window are observed (`ResizeObserver`), so a width that changes without the window's is measured again.
  - **The dossier's fold, and the enquiry's** (DPL1's relecture). Set to what the click makes it, read from the page
    (the page's actions run in capture, before the browser folds it), never a flip of the console's set, which a
    lost click left crossed with the page.
  - Tests: `tests/unit/test_console_judge_undecided.py`, `tests/unit/test_undecided_view.py`,
    `tests/unit/test_who_view.py`, `tests/unit/test_indicators.py`, `tests/unit/test_dagorlad_contain_tiles.py`,
    `tests/unit/test_console_judge_card.py`, `tests/unit/test_dossier_console.py`,
    `tests/unit/test_enquiry_learning.py`; mutants M2983–M2989, M4558, M4559, M2399 and M3344
    (`scripts/mutants/JUG12.py`).
