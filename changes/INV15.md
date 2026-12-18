### Fixed
- **A NIC bypassed beside another NIC of the VM read uncovered is said bypassed** (INV15, #2083;
  `docs/design/preuves.md`, `docs/design/reaffirmation.md` §3). The isolation check returned on its
  « uncovered » path (our quarantine NSG read altered, a pair gone) before reading the precedence of the NICs a
  whole pair of ours covers: a customer allow before that pair reached the NIC while only the drift was carded
  (L1, the deep invariants run of 18/12, seed 557504092; red on v0.6.3 already). The precedence is now read for
  every covered NIC on that path too (`_held_precedence`, `glorfindel/providers/azure/verify.py`), its bypass
  added to `shadowed_by` once per allow, so the reassertion writes its bypass card beside the drift's; a NIC one
  deny of ours holds whole is never said bypassed.
  - Tests: `tests/unit/test_invariant_regressions.py` (the run's sequence and its shrinking),
    `tests/unit/test_glorfindel.py`; mutants `scripts/mutants/INV15.py`.
