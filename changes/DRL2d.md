### Changed
- **Imladris says a disagreement of the drill's arming at once, keeps the mark of a slot played,
  and mentions an unread channel at the rhythm armed's silence** (DRL2d, #1915;
  `docs/design/drill-rythme.md` §5, §7.3, §11, §12; `docs/design/drill-banc.md` §3.2, §4;
  `docs/dagorlad.md`; `docs/design/console.md`; `docs/glorfindel.md`; the threat model, boundary 10).
  A rhythm, a fingerprint or a drill changed that disagree with the permit are « re-arm expected » as
  soon as the watch sees them, even when an occurrence played on the slot both rhythms share (before:
  only at the next slot the permit alone expected); that slot's result is kept in the history, shown
  under « before: » in the console and said in the reason. The arming's own pulse that holds another
  rhythm than its permit is « re-arm expected » with its own code, `arming_rhythm`, never an
  occurrence's. The mark of a slot played is kept apart from the slot's last state (`marked` in the
  watch's store): an `already_played` refusal of the same slot no longer erases « next allowed after
  … », a prudent bound drawn from the planned hour (23 h 30: `MIN_GAP_S` + `WINDOW_S`). The history
  never keeps a slot to come. Jonathan's decision of 09/12: the unread channel (`channel_unread`) is
  mentioned after the rhythm armed's silence (its largest gap plus a day: 8 days for Tuesday alone, as
  before, 5 for Tuesday and Friday, 2 for every day; 8 days when no rhythm reads), never after a fixed
  8 days: `UNREAD_MENTION_S` is gone. The commands to copy on Dagorlad name the target `VM_NAME`
  instead of `<vm>`, which zsh read as a redirection.
  - Tests: `tests/unit/test_drill_watch.py` (the disagreement on the common slot for the three
    checks, the arming's pulse of another rhythm, `already_played` after the proof, the history never
    to come, the unread channel per rhythm and never at the pulse's alone, a late slot's `not_run` the
    next UTC day, the commands pasted in zsh and escaped with the console's own `esc`); mutants M7696
    to M7700 and M6385 (`scripts/mutants/DRL2d.py`).

### Fixed
- **The drill's image closes on a registry line whose slot does not read, checks the slot's window
  again once its lock is held, and refuses an empty day in `DAYS`** (DRL2d, #1915;
  `docs/design/drill-rythme.md` §5; the threat model, boundary 10). A line of
  `runs/orodruin/drills/played.jsonl` whose `occurrence` is empty, `null`, a number or not an hour
  makes the registry unreadable (`too_soon`): it never reads as a line without one, which would
  reopen the slot; a line without the key plays as before. One reading of the clock, under the lock,
  serves the slot's window (`off_schedule`, « once the lock is held »), the 23 h gap and the hour the
  registry writes: an occurrence never registers out of its slot's window, however the clock moved
  while the permit was rewritten. `DAYS=tue,`, `DAYS=,tue` or `DAYS=tue,,fri` is refused with its
  reason (« holds an empty day between its commas »), at the arming as in the image; days written
  well read as before. The threat model now says, as a limit, that a registry emptied or a clock
  moved ahead on Orodruin reopens a slot or bypasses the 23 h: the cap bounds the timer, not root.
  - Tests: `tests/unit/test_scheduled_drill.py` (the slot that holds no time, the line without the
    key, the window checked again under the lock, a ticking clock, the empty day, the days written
    well); mutants M6158 to M6160 and M6384 (`scripts/mutants/DRL2d.py`).
