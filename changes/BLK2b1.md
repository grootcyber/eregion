### Added
- **One pair of block rules per network interface, every blocked address in it, behind a switch that is
  off** (BLK2b1, part of #1822; `docs/design/blocage-groupe.md` §14, `docs/azure.md`). Turned on, a block
  adds the address to its interface's grouped pair on each NSG (`glorfindel-block-vm-<vm>-<mark>`, its
  second name `-b-`, an IPv6 list under `vm6-`). The list is written from the local state, never from the
  rule read on Azure: an address there with no state entry is kept and said (`foreign`) when the form
  guard and the protection layer let it through, otherwise not written again and said (`members_dropped`);
  on a block, a lift and a promotion. An address being placed (its intent, persisted before the first
  write) or whose lift has not gone through stays in the list. Each member passes the form guard (one
  host, never an address of the interface); the protection layer judges only the address being added, so
  an address protected since its block stays blocked (ISO9). Each rule is read back after its write, a
  raised write included, and only the exact content of both rules confirms the placement. Numbers go from
  200 to 999 by 1, each direction keeping its earlier number; past 999 the block is refused and said,
  nothing written. The shadowing is judged for the address added. The address's old per-address pair is
  taken off once the grouped pair holds it, unless an allow lies between them (I4D). A lift reads both
  rules of the pair first (one unreadable: nothing written, `unblock_partial`), writes the list again
  without the address, and the last address out deletes the pair, never writing an empty list; a rule
  someone turned into an allow is kept and said (`kept`), never rewritten by the lift (a block still
  writes it back as a deny until BLK2b2). A grouped name recorded in an entry is lifted by its content,
  never deleted by its two names, in the unblock and in a promotion. The unblock's sweep reads a grouped
  rule's content, never its name only (`A` and `A/32` the same address; a half pair missing: nothing
  written, `unblock_partial`). The reset takes the interface's grouped pairs, never on the mark alone: a
  pair aiming past the VM's addresses, or that another entry places, is kept. A promotion to the subnet
  takes the address out of the list. BLK1 counts and lifts each address of a grouped pair as its own. The
  switch (`grouped_names.GROUPED`) is read from no configuration, and `glorfindel-config.yaml` refuses a
  `block_grouped` key. Off, a block writes today's pair per address and every reader reads both forms.
  BLK2b2 turns it on once its guards hold.
  - Tests: `tests/unit/test_grouped_block.py`, `tests/unit/test_grouped_lift.py`; mutants M2500–M2519
    (M2516 unused), M3837–M3839 and M5534–M5541 (`scripts/mutants/BLK2b1.py`).

### Changed
- **The maintainer's six answers on the grouped block, written into the design note** (BLK2b1, #1822;
  `docs/design/blocage-groupe.md` §8, §14, §15, §16). The watch will migrate everywhere, `human_only`
  included (BLK2b2): a named derogation from I5, for the form only, never a block. A lift on a turned grouped pair
  waits. An address read with no state entry is kept and said while the guards let it through. The subnet
  perimeter becomes one list per NSG under a per-NSG lock, in a lot of its own (BLK2b3). The watch is the
  authority: elsewhere, the CLI will refuse a grouped gesture that would drop an address it doesn't know,
  which restricts CMD1 (BLK2b2). An address whose deny is not in effect will be judged again before it is
  written (BLK2b2). `blocks.py` and `unblock.py` were split before the grouped code went in
  (`block_holders.py`, `unblock_away.py`).
  - Tests: `tests/unit/test_actions_split.py`, `tests/unit/test_file_sizes.py`.
