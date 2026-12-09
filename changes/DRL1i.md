### Fixed
- **The weekly drill takes a target for ready only on a Heartbeat fresh at the moment of each decision:
  never one from the future, never one older than its budget then** (DRL1i, #1903;
  `docs/design/drill-banc.md` §3.1, §6.2). Found by the cross-review of DRL1h, in `_ready` since DRL1a
  and reachable once the Heartbeat was read. A `LastSeen` later than now made a target ready: a beat
  must now be no later than Orodruin's clock plus 60 s (one Heartbeat period of skew between the VM that
  stamps `TimeGenerated` and Orodruin that decides), and the query drops later beats before its `max`,
  so one hour from the future never hides a valid beat. The floor of a running target's freshness was
  the drill's start for all its reads: after a 503, a beat 10 min 29 s old was taken for fresh at
  19:00:30; it is now computed at each read (no older than 10 min then, nor than a cold start's own
  hour). A time out of range once in UTC (`9999-12-31T23:59:59-01:00`) is no Heartbeat, as
  `last_heartbeat`'s contract says, instead of an `OverflowError`. The reader shared with Gothmog
  (`eregion_core/log_query.py`) raises `ValueError` on an answer that is no query's answer (not an
  object, a first table that is not one, a row that is not a list) instead of giving no row: Gothmog's
  probe says `unreadable` again, as its own reader did before DRL1h, and the drill reads the Heartbeat
  again. A well-formed answer with no row is still no row. The permit's fingerprint is the drill's YAML,
  not this query: no re-arming.
  - Tests: `tests/unit/test_scheduled_drill.py` (occurrences played end to end: a beat only from the
    future, a future beat beside a fresh one with the query's filter applied by the fake, the skew at
    5 s, 60 s, 2 min, 5 min, a 503 then a beat 10 min 29 s old, then a fresh one; the query sent; a time
    out of range); `tests/unit/test_log_query.py` (each malformed answer raises);
    `tests/unit/test_gothmog.py` (a malformed answer is an `unreadable` probe, no fault started);
    mutants M6109 to M6113 (`scripts/mutants/DRL1i.py`).
