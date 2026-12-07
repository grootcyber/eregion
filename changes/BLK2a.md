### Added
- **Design: one pair of block rules per network interface, every blocked address in it** (BLK2a, #1822;
  `docs/design/blocage-groupe.md`). Today a block writes one pair of deny rules per address and per
  network interface, each taking a priority: from the 81st pair on an NSG, priorities leave the 100–999
  range promised to Glorfindel. The note sets today's form beside the target (one pair per interface,
  its source and destination prefixes listing the blocked addresses), and goes through what changes for
  each part of the code: the rule's name (`glorfindel-block-vm-<vm>-<mark>`, read by no address
  pattern), the list written from the local state under the VM's lock with the intent noted before the
  write, the lift as a rewrite and the empty pair deleted, a turned rule now opening every address of its
  pair, the shadowing still judged per address, the priority step brought to 1 between 200 and 999 and
  refused beyond (the bound of Q29), the readers of both forms during the migration, the perimeter, the
  guard judging every address of every write, Azure's limits quoted from their sources (with a gap: 1000
  rules per NSG in the code, 2,000 on the limits page read on 07/12), the invariant machine with three
  attackers, nine bench measures, and the split of BLK2b into two lots. It asks four questions of the
  maintainer. No code changes.
