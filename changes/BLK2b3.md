### Added
- **A subnet's perimeter as one list per NSG, Glorfindel's own, behind the grouped switch, still off**
  (BLK2b3, ref. #1822; `docs/design/blocage-groupe.md` §8, §14, §16). The maintainer's answer of 07/12
  (BLK2-Q4, « Liste par NSG, la nôtre »), written: with the switch on, « Extend to subnet » writes the
  address into `glorfindel-block-perimeter-<the NSG's fingerprint>` (`-out`; `perimeter6` for IPv6),
  one pair for every perimeter address of the NSG, rebuilt from the state, never a pair per address
  (`glorfindel/providers/azure/perimeter_list.py`). An address leaves the list only when every holder
  of it let go (BLK1c); each rewrite runs under the NSG's lock between processes (L27, BLK2-Q5) and is
  noted before and after, with the address and its holders, so L1W tells Glorfindel's own write from a
  third party's change of one address; the intention is on disk before the list's PUT. A member is
  judged again before it is written (BLK2-Q6): one the guard refuses now that Azure no longer holds is
  abandoned, said. An addition while the list is turned is refused, said; the reassertion puts the list
  back (BLK2-Q2). The promotion takes the address out of the VM's grouped pair only once the list
  reads back as covering it, no allow in between. A perimeter pair per address moves into the list by
  BLK2b4's path, persisted before removal; one an allow separates from the list stays, said (I4D).
  The migration changes the form only, never a flow: the list gets what Azure holds in it now, half by
  half, plus the address moved in, never the state's members — one Azure lost stays lost, in every
  mode, the reassertion's to judge by its VM's mode; an old pair someone widened (a source added, a
  /24) or narrowed (a port, a protocol) is neither taken over nor deleted, checked again just before
  the delete (the reprise and the block path too); a list someone narrowed (a protocol, a port, or its
  other side) is never rewritten by the migration — it would be widened to Glorfindel's whole form and
  close a flow in every mode: kept as it is, nothing written, said (« the list's form changed by
  someone », the reassertion's to judge); nor is any other attribute of the list someone changed put
  back, each rule read as the migration would write it: a rule turned the other way (it would read its other side,
  `*`, as members and close every flow of that side behind the subnet's NSG), a member that is no
  address (`*`, `any`, a range, a tag, an application security group), a number moved after a
  customer's allow — kept as it is, nothing written, said; a rule gone or turned into an allow changes
  no flow either; one a customer's allow separates from the list's
  planned number, before it, stays, said (« moved, it would close more »); away from the watch's host,
  an address the state doesn't know in it refuses its delete (BLK2-Q5). A member abandoned by the
  guard is every holder's: the other VMs that held it are said (`held_elsewhere`, their card), never
  written from the writer's lock — a VM's state is written under its own lock alone, by its own path
  (its next write of the list abandons it, its unblock drops it); no holder writes the member again
  while the guard refuses it.
  BLK1 counts each address of the list as its own pair, once whoever holds it (§10). Limits, said in §8:
  a migration that wrote only part of the list stays stuck without saying so until the address is
  lifted — nothing opened, nothing closed (BLK2b5 will say it); a list rewritten from the state, by a
  block or a lift of another address, puts back the members Azure lost, whatever the holder's mode (L1W,
  « written again, it is back »; never the migration). Off — the default,
  and on `main` — nothing of this is written: no behaviour changes. Nothing is switched on before BLK2b5.
  - Tests: `tests/unit/test_perimeter_list.py`; the invariant machine with the list
    (`tests/unit/test_invariants.py`, grouped run); mutants M2592 (redescribed), M5577–M5584,
    M5663–M5669, M5672–M5675 (`scripts/mutants/BLK2b3.py`).
