### Fixed
- **The move into the grouped block pair and the promotion change the form only, the switch still off**
  (BLK2b4b, #1878, ref. #1822; `docs/design/blocage-groupe.md` §7, §11, §14). A cross-review of BLK2b4,
  sorted on the in-memory Azure, found three cases where, with the grouped path turned on in tests, the
  migration or the promotion opened a flow. Now: an old pair whose NIC side names an address the NIC no
  longer holds (another VM's since, on a shared NSG) is kept and said, its resumption included, never
  moved; the migration deletes only the names it judged (the placement's rule and its `-out`), never the
  NIC's second name; the promotion proves the perimeter's coverage on the NIC's addresses read now and the
  grouped pair's NIC side read on Azure, never on the addresses recorded in the placement (the NIC
  unreadable: the address stays in the grouped pair, said). `migrate_grouped` reads its switch, its dry run
  and its host before the VM's lock: off, it takes no lock and reads nothing; away from the watch
  (`grouped_host` set), it is refused, nothing written (BLK2-Q5). The perimeter's list is judged again on
  the very read it is written from: a rule someone turns between the two reads is never written as a `*`
  member. Nothing turns on: the switch (`grouped_names.GROUPED`) stays off until BLK2b5, which also
  inherits the limits written in §14 (a rollback from on to off, BLK1's merge feeding `over_cap`, the
  admission judged pair by pair, the turned grouped pair of another NIC of the VM).
  - Tests: `tests/unit/test_grouped_form_only.py`; mutants M5623 to M5627 and M5629
    (`scripts/mutants/BLK2b4b.py`). `scripts/manuel.py` reads a part's follow-up (`BLK2b4b`) as a lot name.
