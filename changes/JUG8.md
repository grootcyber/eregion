### Changed
- **A card of the control plane says its source first** (JUG8, #1977; Jonathan, 11/12, on a mockup, « La source en
  tête »; `docs/design/console.md`). The caller, its address and « Detection only » were lost in a grey sentence of
  10 px cut at two lines. A card that carries the watch's `who` (WHO1) now says, folded, under its head: **Who** (the
  caller's name as Azure wrote it, its address, the operation's time in UTC), **What** (the status read on the row, a
  status read at Start in amber « may have failed after », the target), **Does** (« nothing taken, nothing proposed »,
  its technique), and **DETECT ONLY** in its head; the Activity Log's phrase moves to « Line », unfolded. **« operator
  account »** in blue when the watch matched the row's object id with the operator's (`known: operator`), never green:
  a fact, not a verdict; Glorfindel's own identity in red. **« new address »** in amber when this caller and this
  address are on none of the cards of the 30 days before, the last 24 hours aside (a stolen token looks like its owner
  and comes in a burst: each card of the burst says it), exercises, cards of several callers and cards judged a real
  threat or unsure never counted (`eregion_console/who_view.py`, `who_seen` on `/api/to-judge` and `/api/state`); an
  address not compared says so in its title, never the grey of an address seen. The limit: an attacker who stays more
  than a day on one address, his cards unjudged, makes it seen on his later cards; a card judged right or unsure
  no longer counts, that card only: the address stays seen while another of the same caller and address, unjudged
  or judged wrong, comes more than a day before. **The line of a group** in To judge
  (JUG7) says its authors and their count, its addresses, « ⚠ N new address », DETECT ONLY and the range of its cards'
  hours; display only, the group stays by rule. A card without `who` is drawn as before; a `known` or a mark the
  console does not know is shown raw and escaped, never green (`eregion_console/static/judge_who.js`).
  - Tests: `tests/unit/test_who_view.py`, `tests/unit/test_console_judge_who.py`; mutants M6202–M6207 and M7957
    (`scripts/mutants/JUG8.py`); M2252, M2254 (JUG10), M2596 (JUG7), M8969, M8972 (WTH1b) re-anchored.
