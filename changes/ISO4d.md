### Fixed
- **The same doubt read in another order no longer says the uncovered card again** (ISO4d, #1635;
  `docs/azure.md`). A perimeter block that doesn't cover one of the VM's NICs, a precedence unknown beside
  them (ISO4c): its « does not cover » card is said once per set of NICs and doubt, marked `uncovered_said`.
  The NICs were sorted in that mark, the doubt's rules kept in the order the NSG returned them: the same
  rules listed in another order read as a new doubt, and the card was said again with nothing changed. The
  doubt is now sorted too, as the bypass card's mark already sorts its rules; a rule more or less in it is
  still said.
  - Tests: `tests/unit/test_reassert.py` (the same doubt in another order, acknowledged: no card; a rule
    more: said); mutant M9877.
