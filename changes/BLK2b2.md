### Added
- **The grouped block pair's guards and resumptions, behind its switch, still off** (BLK2b2, ref. #1822;
  `docs/design/blocage-groupe.md` §14, §16, `docs/azure.md`). The maintainer's answers of 07/12, written:
  a block reads the access of both rules of the pair before writing; a pair someone turned into an allow
  is never rewritten: the address goes under the second name, alone, judged for the shadow, and it is said
  (`turned`); only the reassertion puts the pair back as a deny (`glorfindel/reassert_grouped.py`). An
  address read in the pair with no state entry is kept and said (`foreign`) on a block (in both rules), a
  lift and a promotion; its card carries `unblock` and `block` for each such address
  (`glorfindel/response/grouped_cards.py`). The unblock's sweep keeps it too, without saying it: a known
  limit, until BLK2b5 (`docs/design/blocage-groupe.md` §14). A member whose deny is not on Azure is judged
  again by `blockable_ip` before it is written; refused, it is dropped, its entry closed, its card
  `protected_block`. The reassertion counts the right to put back per pair, never per address; a
  placement cut before its first write (`placing_at`) is resumed once, said in `human_only`, dropped with its
  `protected_block` card when the protection layer refuses it. The verification and the preparation read the pair's content and number
  (`readers.py`). A pair whose card is now another VM's is never rewritten nor deleted; a lift never
  rewrites one half alone. Nothing turns on: the switch (`grouped_names.GROUPED`) stays off until BLK2b5,
  after the measure on the bench; the migration, the second name's I4D and the fake Azure's limits are
  BLK2b4's; the perimeter as a list per NSG and its lock, BLK2b3's. From the review's first round: a
  placement cut off is never resumed over a human lift that failed or still runs (the lift waits); a lift
  judges the pair's other members again before it writes, as a block does, and says those it drops
  (`abandoned`); the lift of an entry's mirror passes the NIC of a placement bearing its mark, for the
  guard of a NIC now another VM's; a turned pair put back to a deny names, on its card and in the report,
  the addresses its allow held with no entry here, not carried over (`not_carried`).
  - Tests: `tests/unit/test_grouped_guards.py`, `tests/unit/test_invariants_grouped.py` (the invariant
    machine with the switch on, its own factory and its own key in Hypothesis's database; it runs with the
    rest of the suite, not at night, capped at 200 sequences under xdist — the whole budget waits for a
    workflow step running it alone); mutants M2573, M2574, M2575, M2589, M2590, M2593, M2594,
    M5566 to M5569, M5533, M5587 and M5599 (`scripts/mutants/BLK2b2.py`).

### Fixed
- **A reset no longer takes another NIC's grouped pair for a perimeter block** (BLK2b2, ref. #1822;
  `glorfindel/providers/azure/sweep.py`). Found by the invariant machine with the switch on: on a NSG two
  NICs read, one NIC's pass said the other's grouped pair `kept_perimeter` and marked it seen, so its own
  NIC's pass skipped it — the reset said `swept`, cleared the entries and left the pair on Azure. A grouped
  name is never a perimeter block: it is left to its own NIC's pass. Off, no grouped name is ever written.
  - Tests: `tests/unit/test_grouped_guards.py`
    (`test_the_reset_never_takes_another_nics_grouped_pair_for_a_perimeter_block`); mutant M5567.
- **A half alone that holds only the lifted address is deleted by its lift** (BLK2b2, ref. #1822;
  `glorfindel/providers/azure/grouped_lift.py`). Found by the same machine: a crash between the two halves
  of a first block left one half holding that address alone; the lift and the unblock's sweep kept it
  (`to examine`), so the address stayed cut one way behind every unblock. Nothing else is in it: the lift
  and the sweep delete it. A half alone that holds other addresses is still never rewritten, and said.
  - Tests: `tests/unit/test_grouped_guards.py`; mutants M5568, M5569.

### Changed
- **The watch is the authority on the grouped pair: away from it, a gesture that would drop an address it
  doesn't know is refused** (BLK2b2, ref. #1822; `docs/operations.md`, `docs/design/blocage-groupe.md`
  §16, BLK2-Q5). The CLI marks its connector (`glorfindel/grouped_host.py`); on a host without a live
  watch, a grouped block or lift that meets an address unknown to this host's state writes nothing and
  says so (`AwayFromTheWatch`), naming `docker exec -it eregion-watch glorfindel …` and the new
  `--merge-azure-list` flag of `glorfindel block` and `glorfindel unblock`, which writes the union of the
  state and Azure, said (`merged`). The lift and the reset keep such a pair and say it; the reset never
  merges. A derogation from CMD1 (said, never refused) for the grouped path alone; off, nothing changes.
  `glorfindel respond` builds its connector marked the same way, never merged
  (`grouped_host.connector_here`).
  - Tests: `tests/unit/test_grouped_guards.py`.
- **Contract `fournisseur` 1.0 (rewritten before the freeze): the attribute `grouped_host` out of the
  contract** (BLK2b2, ref. #1822; `docs/design/contrats-publics.md`). The Azure connector's mark of the
  CLI's host joins `explicit_credential` and `list_nsgs` in `OUT_OF_CONTRACT`.
  - Tests: `tests/unit/test_provider_interface.py`, `tests/contracts/`.
