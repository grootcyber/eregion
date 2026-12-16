### Fixed
- **The unblock of a NIC in quarantine whose original NSG is unknown looks for its block by its hash** (INV12, #2007;
  `docs/azure.md`). A VM with two NICs, one in our quarantine with neither its state nor our tag saying its original
  NSG, the block's entry lost: the unblock said « NSG d'origine inconnu » for that NIC and looked for its block
  nowhere. Its pair, left on the VM's other NIC's NSG — read there for that other NIC's names alone —, stayed unsaid,
  its inbound deny turned into an allow by someone and aimed at an address a new VM had taken (`unblock_partial`,
  `kept: []`). Such a NIC, placed by no entry, is now looked for by its hash on every NSG of the subscription, as a
  bare NIC's (`_unplaced_blocks`): taken off, or kept and said — a VM's single such NIC too, whose pair on the NSG it
  carried before the quarantine was left as it was (U3F, ISU), and goes now, the verdict still `unblock_partial`. The
  defect dates from 30/10 (f2b4333ba, v0.4.8); the frozen sequence is red from v0.7.6, the first tag it replays on.
  Found by the mutant tranches' unmutated machine (I3, seed 773729937, 14/12).
- **The invariants' I3 oracle reads a NIC cut off whatever a service tag holds** (INV12, #2007;
  `docs/design/preuves.md`). A block unsure of its precedence (an allow by tag before another VM's deny that holds
  the NIC's address) whose check said `verified` was judged false, though the NIC's own NSG denied the attacker in
  each direction with nothing before (I3, seed 637057342, 15/12). The oracle now also allows it where each NIC is cut
  off with every tag holding the attacker (`_tags_hold_the_attacker`); never where the attacker reaches the VM. The
  product is unchanged there.
  - Tests: `tests/unit/test_invariant_regressions.py` (the two sequences frozen, the worst world alone; the U3F and
    ISU regressions now want the pair gone); mutants M5850–M5853 (`scripts/mutants/INV12.py`).
