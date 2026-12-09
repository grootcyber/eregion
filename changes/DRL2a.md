### Changed
- **The drill's image reads its rhythm in the arming, and bounds it: once a day at most (23 h apart at
  least), a slot never played twice** (DRL2a, #1909; `docs/design/drill-rythme.md` §11, §12; `docs/design/drill-banc.md`
  §2.1, §2.3, §2.4, §4; the threat model, boundary 10). Jonathan's decisions of 08/12 (Q-R1 to Q-R4).
  The arming (`armed.json`) and the permit may now carry a rhythm, `days` (weekdays, each once, in the
  week's order, 1 to 7) and `at` (one UTC hour, `HH:MM`), both or neither; the image's cap reads them
  (`drill.read_rhythm`), and an arming out of it is `disarmed`, its reason said. An occurrence plays
  within 30 min of a slot of the rhythm armed, else `off_schedule`. The registry now holds once a day
  at most whatever the rhythm: a slot already in it refuses with the new code `already_played`, and
  23 h at least between two occurrences, else `too_soon` (it was 6 days). A permit of another rhythm
  than the arming's is `permit_mismatch` (« re-arm »). The pulse (`drill.json`) carries the rhythm
  armed (`rhythm`: `days`, `at`), absent for an arming without one; `check` takes `--days` and `--at`
  and says the rhythm and its next occurrence; `fingerprint` adds `days`. **Nothing changes for the
  bench**: an arming and a permit of DRL1, without a rhythm, play at the drill file's (Tuesday 19:00),
  with no re-arming; the YAML, hence its fingerprint, unchanged. The rhythm is written by the arming
  of DRL2b, shown by the console in DRL2c; an Imladris older than this image refuses a pulse carrying
  `rhythm` and a permit carrying `days` and `at`, so Imladris is updated first. "Once a day" reads
  as 23 h apart, not as a calendar day: after a re-arming at another hour, two occurrences may fall on
  the same UTC day, more than 23 h apart.
  - Tests: `tests/unit/test_scheduled_drill.py` (the rhythm and its cap, its slots and its next
    occurrence, the 23 h and the slot played, the permit's rhythm, the pulse, `check`, a DRL1 arming
    unchanged; three tests of the weekly registry now say the daily one); mutants M6141 to M6146
    (`scripts/mutants/DRL2a.py`).
