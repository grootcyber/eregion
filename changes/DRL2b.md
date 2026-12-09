### Changed
- **The drill's arming takes its rhythm, `DAYS=tue,fri AT=19:00`, and the scheduled start wakes
  Orodruin each armed day** (DRL2b, #1910; `docs/design/drill-rythme.md` §5, §12;
  `docs/design/drill-banc.md` §2.1, §2.4, §3.1, §5.1, §6.1; `docs/design/orodruin-contract.md`).
  Jonathan's decisions of 08/12 (Q-R1 to Q-R5). `make orodruin-drill-arm` and `make orodruin-drill-check`
  take `DAYS` and `AT`, both or neither, on the command line only (from the environment they do
  nothing; `make orodruin-drill-disarm` reads none of them, and one exported in the shell never stops
  it); without them, DRL1's arming as it was: no rhythm in `armed.json`, the permit or the pulse.
  A rhythm out of the image's cap is refused before any write, with the image's reason word for word;
  an image older than DRL2a refuses a rhythm (`make orodruin-push` first). The arming writes the rhythm
  in the arming, the permit, the timer (`OnCalendar=Tue,Fri *-*-* 19:00:00 UTC`) and the pulse. The
  check hands the rhythm to the image's check (the one given, else the arming's when it arms the same
  drill, else none) and says it
  and where it comes from. The scheduled start: `drill_autostart_at` takes several days
  (`"tue,fri 18:40"`, default `"tue 18:40"`, each day once), the ARM template's `weekDay` becomes the
  array `weekDays`; the arming refuses a Logic App that misses an armed day, or wakes on another, and
  says the value to apply (« apply first »), each day carried back across midnight. **The first apply
  after this lot redeploys the Logic App and leaves it `Disabled`: re-arm right after.** A new guard:
  a rhythm whose longest gap, plus a day, exceeds the channel's retention is refused (the permit would
  expire between two occurrences); the retention is read from the new output `channel_retention_days`
  (`RETENTION=<days>` when the Terraform state is unreadable; the output absent, a module older than
  this lot: judged at 8 days, said). The cost of a rhythm is said at the arming and the check, never a
  refusal. To measure at the bench: the two-day Recurrence, and the allowed values of an `Array`
  parameter judged per element.
  - Tests: `tests/unit/test_drill_ops.py` (an arming without a rhythm unchanged, a `tue,fri` arming
    everywhere, across midnight, a missed armed day, an old image, the check's rhythm, both or
    neither, the cap, the retention read and guarded, the cost, the Makefile from the command line and
    from the environment), `tests/unit/test_drill_autostart.py` and
    `infra/orodruin/tests/drill_autostart.tftest.hcl` (the days, the variable's validations, the
    retention output); mutants M6147 to M6151 and M6157 (`scripts/mutants/DRL2b.py`); M5899 (DRL1c) follows the
    variable's new validation.
