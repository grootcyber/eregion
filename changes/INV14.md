### Fixed
- **The reset looks for the block of a NIC it leaves in quarantine, its original NSG unreadable** (INV14, #2012;
  `docs/azure.md`). INV12's sequence ended by `glorfindel reset --from-azure` instead of an unblock: the reset leaves
  in our quarantine a NIC whose state and tag say no original NSG (« NSG d'origine illisible », ISO24), and looked
  for rules away from a NIC only for bare NICs and those it lifts to « none » (D80). That NIC's block, left on the
  VM's other NIC's NSG and placed by no entry, was neither looked for nor said (`swept_partial` for the original
  alone, the rule unsaid: I3, said). The reset now looks for such a NIC's blocks — never its isolation rules, the NIC
  staying isolated — by its hash on every NSG of the subscription, as a bare NIC's (`_away_split`, `originals`): taken
  off, as the unblock does since INV12 (the quarantine still cuts the NIC; a pair only named would stay unfound at the
  next reset); a turned rule another VM needs kept and said; a homonym's pair untouched; an unreadable listing said;
  the preview says it and writes nothing. The verdict stays `swept_partial` while the original is unreadable. The
  defect dates from D80 (31/10, v0.4.10); the frozen sequence is red on v0.7.0, v0.8.0 and v0.8.5.
  - Tests: `tests/unit/test_invariant_regressions.py` (the sequence frozen), `tests/unit/test_reset_left_quarantine.py`
    (removal, kept and said, homonym, unreadable listing); mutants M5981–M5984 (`scripts/mutants/INV14.py`).
