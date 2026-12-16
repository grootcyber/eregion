### Fixed
- **A block or an isolation written again in place never opens the VM through its other NIC** (INV13, #2009;
  `docs/design/blocage-groupe.md` §5, `docs/azure.md`). With no rule of ours turned, nothing sets a NIC's pair
  aside: it is written again in place (one PUT, its own names) on the NIC's current addresses. The address
  another NIC of the same VM was given since — the NIC's old one — left the deny with no rule dropped, so
  without the I4D guard (INV11) to weigh it, and the customer's allows after the deny opened that NIC to the
  attacker, inbound and outbound: the invariant machine's I5, found by INV11's review on the same VM. The
  defect is old: the frozen sequences are red on v0.5.0 already. A pair written again in place now holds the
  NIC's addresses and every address of the VM its deny held already; an address no longer the VM's goes, as
  before. This lifts the known limit INV11 left (#2009). It stays for the grouped pair (BLK2b, behind its
  switch, off), which still writes its NIC side on the NIC's addresses alone (INV13b, to come). Two more
  known limits, neither opening anything: the I4D guard gets `covers` narrowed to the NIC's addresses, so a deny whose
  address a replacement already there holds is kept, and said kept; and `note_same_address` does not say
  R-A08 again for the address kept (the cut was there before the rewrite: no regression).
  - Tests: `tests/unit/test_invariant_regressions.py` (the block, threat port 22 or unknown, and the isolation,
    inbound and outbound, frozen; `_rewrite_holds` alone); mutants M5912–M5918 (`scripts/mutants/INV13.py`),
    M03 and M252 re-anchored.
