### Fixed
- **A NIC's block rewritten under its other pair of names no longer takes off the deny that holds another NIC
  of the VM** (INV11, #2000; `docs/design/blocage-groupe.md` §5). A NIC's block rewritten under its other pair
  of names, scoped to the NIC's own addresses, took off the old inbound deny that still held another NIC of
  the same VM — that NIC given the old address —, the customer's allows after it then letting that NIC's 443
  in: the invariant machine's I5, every night from 11/12, the first nights of 2 × 5,000 sequences (NGT2). The
  defect is older: the frozen sequence is red on v0.7.0 already. A deny of the other pair holding an address
  of the VM its replacement never holds now counts every allow after it, past the replacement's number: kept
  and said (`before_allow`). The isolation and the grouped block still call that guard without the addresses
  their replacement holds. The limit INV11 left, the NIC's own pair rewritten in place on its current
  addresses alone (one PUT, no rule turned), which took the other NIC's deny off without passing through the
  guard — block, both NICs' addresses changed, block again (or the same with two isolations) opened that
  NIC's 443 —, is lifted by INV13 (#2009) for the block and the isolation; it stays for the grouped pair
  (BLK2b, behind its switch), followed in INV13b.
  - Tests: `tests/unit/test_invariant_regressions.py` (the sequence frozen, the guard alone); mutants
    M5842–M5843 (`scripts/mutants/INV11.py`), M2073 re-anchored.
