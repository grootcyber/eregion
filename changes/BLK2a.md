### Added
- **Design: one pair of block rules per network interface, every blocked address in it** (BLK2a, #1822;
  `docs/design/blocage-groupe.md`). Today a block writes one pair of deny rules per address and per
  network interface, each taking a priority: on an NSG free at the start, the 81st pair leaves the
  100–999 range promised to Glorfindel, sooner if numbers are already taken. The note sets today's form
  beside the target (one pair per interface, its source and destination prefixes listing the blocked
  addresses, the interface's private addresses on the other side, the `*` wildcard only as today's
  fallback), and goes through what changes for each part of the code: the rule's name
  (`glorfindel-block-vm-<vm>-<mark>`, read by no address pattern), the list written from the local state
  under the VM's lock with the intent persisted before the write, no address read without a state entry
  ever taken out silently, every address whose lift has not gone through (held back, partial) kept in the
  list, every lift that rewrites a grouped pair taking the VM's lock (the CLI and `reset` included), the
  reread comparing exact sets, the lift as a rewrite and the empty pair deleted, BLK1's cap and expiry
  still counting and lifting per address (a grouped pair is not a shared one), a turned rule now opening
  every address of its pair (left open until a human acts in `human_only`), the shadowing still judged
  per address and I4D per old rule replaced in each direction, the priority step brought to 1 between
  200 and 999 as a change of convention and refused beyond (the bound of Q29), the readers of both forms
  during the migration, the perimeter's promotion only after a proof of coverage, a form guard on every
  address of every write while an address protected since its block stays blocked and said (ISO9 kept),
  the operator's CLI on a second host overwriting the list, Azure's limits quoted from their sources (a
  gap: 1000 rules per NSG in a comment of the code, 2,000 on the limits page read on 07/12), the
  invariant machine with three attackers and a property drawn from the test's log, nine bench measures
  and their limits, six requirements to hold before any grouped pair is written, and the split of BLK2b
  into two lots (20 and 16 mutants), the first one behind a switch off by default. It asks six
  questions of the maintainer; the recommended answer to the fifth restricts what the operator's CLI may
  write from a host without a live watch, with a named escape. No code changes.
