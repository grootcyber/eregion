### Fixed
- **The weekly drill's cold start is held by a test, and a Heartbeat read but dropped is said with the
  bound it misses** (DRL1j, #1905; `docs/design/drill-banc.md` §3.1, §6.2). Found by the review of
  DRL1i. The floor of a target the drill starts is its start's hour, not the 10 min budget alone, so
  that the last beat of a VM stopped minutes before the occurrence never makes it ready before its
  agent beats again; no test held it (removing it left the drill's 213 tests green), one does now, with
  its symmetric case (a first beat after the start, within the budget, makes the target ready). The
  tests' fake VM no longer beats in the future after its start (its first beat comes a minute later,
  not 59 s ahead at the first read), so the cold-start tests pass by the nominal case, not through the
  60 s of clock skew. A beat read but dropped — later than now + 60 s, or before its floor — is now said
  in one line per bound over a target's whole wait (the beat, its floor, now + 60 s, the bound it
  misses), and the reason of the skip names the last one; with no beat read, the reason stays « no
  fresh Heartbeat within 10 min ». No other change in the drill's behaviour; its YAML, hence the
  permit's fingerprint, unchanged: no re-arming.
  - Tests: `tests/unit/test_scheduled_drill.py` (occurrences played end to end: a cold start with a
    beat from before it, then with a first beat after it; a beat from the future, then one too old, each
    said once over the 21 reads of the wait with its bound; no beat read); mutants M6114 to M6116
    (`scripts/mutants/DRL1j.py`).
