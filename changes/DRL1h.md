### Fixed
- **The weekly drill reads its target's Heartbeat in the form ARM answers, so a target that beats is no
  longer skipped `not_ready`** (DRL1h, #1897; `docs/design/drill-banc.md` §6.2). Measured on 08/12: the
  occurrence of 19:00 UTC started its target, whose first Heartbeat came 54 s later and then every
  minute, and still skipped its wire `not_ready`. `Arm.last_heartbeat` read only the direct API's form
  (`tables`, `rows`), while a query through ARM answers `Tables`, `Columns`, `ColumnName`, `Rows`: it
  found no time at all, and every occurrence was skipped, its target up or not. The answer is now read by
  one reader shared with Gothmog, `eregion_core/log_query.py` (Gothmog's `_rows` moved there, its
  behaviour unchanged, a malformed answer still unreadable since DRL1i): the first table alone, its columns by name, in either form. `LastSeen` is taken
  from that first table only, never from the tables ARM adds after it (the third, the query's status,
  holds a `Timestamp` that is the query's hour, never a Heartbeat); a null, absent or unreadable value is
  no Heartbeat, as before, and the time is given back in UTC. The 10-minute budget for a cold start holds
  (54 s measured).
  - Tests: `tests/unit/test_log_query.py` (both forms, the first table only, columns by name);
    `tests/unit/test_scheduled_drill.py` (ARM's answer measured on 08/12, reduced and without any
    identifier, read through a fake `requests` that records the call; `[[null]]`; the lowercase form; a
    status table more recent than the result; an occurrence played end to end with the real reader, a
    target up, one started cold, one that never beats); mutants M6036 to M6040
    (`scripts/mutants/DRL1h.py`).
