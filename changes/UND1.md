### Added
- **The card of a detection the model did not decide carries fields, for display** (UND1, #2040;
  `docs/glorfindel.md`, `docs/design/correlation.md`). The card « Detection not decided by the model » said its rows
  as text only, a VM as a cut `_ResourceId`, and a duplicate without the decision it follows. It now carries `rows`,
  one entry per source address, its latest detection (`source`, `attempts`, `vm`, `kind`, and `login` written plain:
  `seen` with its `logins`, `none_seen`, `unchecked`, `not_checked` — never read from a missing field), at most ten
  (`card_rows.ROWS_MAX`, the newest first), `rows_omitted` (what the bound leaves out, and the lines a summary counts
  without carrying them), `rows_since` (since when the watch holds them: its restart starts them again, and a card
  whose `first_seen` comes before saw more than they count; otherwise they cover the whole card and the card alone —
  a card opened after one judged, or of another attribution, starts from its own detection, never the other's; the
  VM's worker and the reader of a full queue never write one card at once, a lock per VM, rule and source), and `dedup_of` on a duplicate's card (`signal_id`, `at`
  at the wall clock's hour, `action`, `executed`, `address`: the decided detection's address, maybe another one;
  the dedup key unchanged; maybe absent, or the latest duplicate's; never what keeps the window shut). TO JUDGE gives
  the four, None on a card of before. A row's label names the VM (`VM=`) and
  its `FailedAttempts=`. Nothing of it reaches the model: `none_seen` travels beside the signal, never in its row, and
  a copy of the signal falls back to `not_checked`. A card written before reads and folds as it did.
  - Tests: `tests/unit/test_undecided_card.py`; mutants M2370–M2377, M2390–M2394, M2396–M2398 (`scripts/mutants/UND1.py`); the anchor of M5736
    (SEC-E) follows the read of `_decided`.
