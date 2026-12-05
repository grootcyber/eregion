### Fixed
- **A precedence unknown no longer silences the NICs beside it** (ISO4c, #1607; `docs/azure.md`). A VM on two
  subnets, blocked on one (scope subnet) behind a customer's allow by service tag: the check of the perimeter
  block returned its precedence unknown before reading the VM's NICs off the subnet, so the NIC the attacker
  still reached was never said uncovered — the block said the VM's NICs unreadable, its check `verified: null`
  without `uncovered_nics`. The NICs off the perimeter are now read under the doubt: one it doesn't cover is
  said (`uncovered_nics`, `open_nics`, `verified: false`), `precedence_unknown` and the rule kept beside it, and
  the reassertion's « does not cover » card says the doubt too, again when it comes or goes. The VM's own block
  (its placements) no longer drops, under a precedence unknown, the NICs it could not judge: their listing
  unread (`nics_unread`, first in its error, so the « unverified » card names it) and each NIC's why
  (`nics_unknown`). Rules read in place still close their episode as before: said again, never silenced.
  `docs/azure.md` lists the four sources of a precedence unknown (an allow by tag, `VirtualNetwork` without
  known address spaces, an NSG's rules unreadable, our rule missing from the listing).
  - Tests: `tests/unit/test_service_tags.py` (a VM on two subnets behind an allow by tag; the VM's check keeping
    its NICs), `tests/unit/test_reassert.py` (the closure unchanged, the unread NICs named; the doubt on the
    uncovered card), `tests/unit/test_invariants.py` (I3: a NIC off the perimeter, nothing of ours on its way,
    the attacker reaching it, no fault played, is said uncovered, read on the in-memory Azure's rules); mutants
    M9818–M9821.
