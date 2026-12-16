### Fixed
- **The time to contain never says a time nobody counted** (DAG1, #2034; `docs/dagorlad.md`,
  `docs/design/console.md`). Dagorlad's Runs, every T0 of the 30 days not believed: the tile said `detect 0s` (a
  median null, written `dur(Number(null))`: a perfect detection) and `— nothing contained alone` beside a tile that
  said `1 of 5`, the run contained alone giving no time since its T0 is not believed. Now `detect` and `decide` are
  said only for a median there is (none: `no time counted`); a run contained alone without a time is counted and said
  (`1 contained alone without a time`); `— nothing contained alone` only when none was. The same on the overview's
  `TIME TO CONTAIN · REAL` and on a campaign's RESPONSE line. The reason `T0 not believed` is said only where it is
  sure: in Runs when every detected run's T0 is refused; on RESPONSE, which reads the incidents, when every incident
  contained alone without a time has its T0 refused (else `each incident says why`); on the REAL tile never, its T0
  being the detection's time.
  - Tests: `tests/unit/test_dagorlad_contain_tiles.py` (the page's own functions run); mutants M1606–M1609
    (`scripts/mutants/DAG1.py`).
