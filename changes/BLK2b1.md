### Added
- **One pair of block rules per network interface, every blocked address in it, behind a switch that is
  off** (BLK2b1, part of #1822; `docs/design/blocage-groupe.md` §14, `docs/azure.md`). Turned on, a block
  adds the address to its interface's grouped pair on each NSG (`glorfindel-block-vm-<vm>-<mark>`, its
  second name `-b-`, an IPv6 list under `vm6-`). The list is written from the local state, never from
  the rule read on Azure: an address there with no state entry is not written again, and that is said.
  An address being placed (its intent, persisted before the first write) or whose lift has not gone
  through stays in the list. Each member passes the form guard (one host, never an address of the
  interface); the protection layer judges only the address being added, so an address protected since
  its block stays blocked (ISO9). Each rule is read back after its write, a raised write included, and
  only its exact content confirms it. Numbers go from 200 to 999 by 1; past 999 the block is refused and
  said, nothing written. The shadowing is judged for the address added. The address's old per-address
  pair is taken off once the grouped pair holds it, unless an allow lies between them (I4D). A lift
  writes the list again without the address, and the last address out deletes the pair, never writing
  an empty list; a rule someone turned into an allow is kept and said, never rewritten. The unblock's
  sweep reads a grouped rule's content, never its name only. The reset takes the interface's grouped
  pairs. A promotion to the subnet takes the address out of the list. BLK1 counts and lifts each address
  of a grouped pair as its own. The switch (`grouped_names.GROUPED`) is read from no configuration, and
  `glorfindel-config.yaml` refuses a `block_grouped` key. Off, a block writes today's pair per address
  and every reader reads both forms. BLK2b2 turns it on once its guards hold.
  - Tests: `tests/unit/test_grouped_block.py`; mutants M2500–M2519 (`scripts/mutants/BLK2b1.py`).

### Changed
- **The maintainer's six answers on the grouped block, written into the design note** (BLK2b1, #1822;
  `docs/design/blocage-groupe.md` §8, §14, §15, §16). The watch migrates everywhere, `human_only`
  included: a named derogation from I5, for the form only, never a block. A lift on a turned grouped
  pair waits. An address read with no state entry is kept and said while the guards let it through. The
  subnet perimeter becomes one list per NSG under a per-NSG lock, in a lot of its own (BLK2b3). The
  watch is the authority: elsewhere, the CLI refuses a grouped gesture that would drop an address it
  doesn't know, which restricts CMD1. An address whose deny is not in effect is judged again before it
  is written. `blocks.py` and `unblock.py` were split before the grouped code went in (`block_holders.py`,
  `unblock_away.py`).
  - Tests: `tests/unit/test_actions_split.py`, `tests/unit/test_file_sizes.py`.
