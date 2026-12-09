### Changed
- **Imladris and the console follow the drill's rhythm armed: the occurrence expected, the next one,
  the one before and Orodruin's silence read in the permit, never in the pulse alone; the console
  says « DRILL », the rhythm, and the commands to copy for another one** (DRL2c, #1911;
  `docs/design/drill-rythme.md` §7.2, §10, §12; `docs/design/drill-banc.md` §2.1, §2.4, §3.2, §4, §5.3,
  §6.1; `docs/dagorlad.md`; `docs/design/console.md`; `docs/glorfindel.md`; the threat model,
  boundary 10). Jonathan's decisions of 08/12 (Q-R4, Q-R7). The watch reads the rhythm armed in the
  permit listed in the channel (`days`, `at`), the drill file's when it holds none or when no permit
  is listed: a `tue,fri 19:00` drill expects Friday's slot, and its absence is `not_run` for Friday's slot
  (2 h after its hour, the next UTC day for a late slot), never an alarm for a day not armed. The pulse's rhythm is held to the permit's: another one, or an
  occurrence said without one under a permit that holds one, is « re-arm expected » (code `rhythm`);
  the arming's pulse, which says no occurrence, may hold none. « Orodruin silent » follows the largest
  gap of the rhythm plus a day (8 days for one day a week, 5 for Tuesday and Friday, 2 for every day).
  The occurrence before is the rhythm's slot before (two `unknown` in a row: Tuesday then Friday). The
  occurrences' states are kept for 90 days, whatever their number (it was the last 12).
  `already_played` is said with a mention, like `too_soon`. The verdict carries the rhythm followed
  (`rhythm`: `days`, `at`, `from`) and, after a re-arming whose next slot comes less than 23 h 30
  (`MIN_GAP_S` + `WINDOW_S`) after the last slot played, when the image will play again (`allowed`,
  a prudent bound drawn from the planned hour). The bot says a rhythm armed beside
  the next occurrence; at the file's rhythm its text is DRL1's. On Dagorlad, the line « WEEKLY DRILL »
  becomes « DRILL »: the rhythm (« armed » or « the drill file's »), « next allowed after … », and the
  dry run then the arming to copy into a terminal (`make orodruin-drill-check DRILL=… TARGETS=VM_NAME
  DAYS=… AT=…`, then `make orodruin-drill-arm` with the same arguments; `commands` in
  `GET /api/dagorlad/drill`): no field, no button that arms, no route that writes. The tile of the
  last proof says « from the drill ». **Nothing changes in what Imladris judges for a drill armed
  without a rhythm**: the file's Tuesday 19:00, a week apart, 8 days of silence. The « DRILL » label,
  the file's rhythm and the commands to copy show for every drill. Imladris already read DRL2's pulse and permit
  (DRL2a's shared readers): this lot proves it through the channel's pull, so Imladris can be updated
  before Orodruin is re-armed with a rhythm.
  - Tests: `tests/unit/test_drill_watch.py` (a DRL1 arming unchanged, `tue,fri` Friday expected and
    its absence, a day not armed, the slot before, the silence by the largest gap, the permit and the
    pulse of two rhythms, the arming's pulse, no permit, the next allowed, 90 days kept,
    `already_played`, the bot's rhythm, the image's cap held equal, DRL1's and DRL2's documents
    pulled, the console's commands and the line rendered and escaped; the console's empty answer
    now carries `commands`); mutants M6152 to M6156 (`scripts/mutants/DRL2c.py`).
