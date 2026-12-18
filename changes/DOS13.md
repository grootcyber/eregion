### Fixed
- **The time of a card's decision is never moved by a note: the block « since the decision » no longer says
  « beside » for a note written after the dossier** (DOS13, #2076; `docs/design/console.md`, `docs/glorfindel.md`).
  `dossier_view.since` dated the decision by the card's `updated_at`, which the watch also moves for a note
  (`refresh`: the corroboration's wait, the drain, the reassertion; `note_identity_check`; `note_door_read`). A card
  now carries `decided_at`, written at its creation (the value of `timestamp`) and by a decision made again only
  (the material rewrite of `record`, which replaces its reason, its confidence and its enquiry); no note writes it.
  `to_judge` serves it beside `timestamp` and `updated_at` (None on a card of before); its VM's window already gets
  the whole card. The block reads `decided_at`, else `updated_at`, else `timestamp`: a card of before reads as it did.
  - Tests: `tests/unit/test_dossier_console.py`, `tests/unit/test_observation.py`.
