### Fixed
- **The orphan sweep no longer keeps a deleted VM's block cutting off a VM in probation** (BLK2b4c, #1881,
  ref. #1822; `docs/design/blocage-groupe.md` §14, `docs/design/levee-probation.md`). A VM blocked, then
  deleted with its NIC, its address handed to another VM that a release had put in probation: since LEV4,
  the sweep counted a probation as holding any rule that cut its VM, so the deleted VM's block stayed,
  cutting the VM in probation off for nothing. A probation now holds its own port rule only. This is a fix
  on the path in use today, the grouped switch off too; the invariant machine found it (U1).
- **The grouped block pair, still switched off, keeps its form and is found when its state is lost**
  (BLK2b4c, #1881, ref. #1822; `docs/design/blocage-groupe.md` §8, §14). With the grouped path turned on in
  tests: a lift, a promotion or the lift's sweep that takes an address out of a grouped pair rewrote it
  whole, its protocol and ports back to `*`, so a pair a third party had narrowed to one port closed the
  other ports of the other addresses; the rewrite now keeps the form it read, and its read-back checks it.
  The unblock of a NIC without an NSG of its own, its state lost and its subnet's NSG taken off, looked on
  every NSG for its per-address names only and said `not_found` while its grouped pair stood; it now looks
  for that NIC's grouped pair too, by its content, without one more call to Azure (I7). The candidate
  machine rule F2 is now in the grouped invariant machine. Nothing turns on: the switch
  (`grouped_names.GROUPED`) stays off until BLK2b5, which inherits the limits written in §14 (an add to a
  narrowed pair rewritten whole, a deleted VM's unblock that does not look for grouped names).
  - Tests: `tests/unit/test_probation_ports.py`, `tests/unit/test_grouped_lift.py`,
    `tests/unit/test_invariant_regressions.py` (the U1 and I7 sequences), `tests/unit/test_invariants_grouped.py`;
    mutants M5686 to M5690 (`scripts/mutants/BLK2b4c.py`).
