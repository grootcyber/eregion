"""BLK2b4b (#1878, réf. #1822): the grouped migration and the promotion change the form only, the switch still off
(docs/design/blocage-groupe.md §7, §8, §14; Jonathan's decisions of 07/12, BLK2-Q1 « Watch partout », BLK2-Q5
« La watch fait autorité »): an old pair whose NIC side spills past the NIC's addresses now kept (On1, the reprise
too); the migration deletes only the names it judged (On2); the promotion proves its coverage on the NIC's addresses
now and the grouped pair's NIC side read on Azure (On4); the migration's switch, dry run and host read before the
VM's lock, away from the watch refused (Off1, On3); the perimeter's list judged again on the read it is written from
(r5 of BLK2b3, limit 1).

M5623–M5627, M5629 (the lot's range M5623–M5629; M5628 given back: the machine's rule it would have measured is
BLK2b5's). Measured by tests/unit/test_grouped_form_only.py."""
MIGRATE = "glorfindel/providers/azure/grouped_migrate.py"
GROUPED = "glorfindel/providers/azure/grouped_block.py"
COVER = "glorfindel/providers/azure/grouped_cover.py"
CONNECTOR = "glorfindel/providers/azure/connector.py"
LIST = "glorfindel/providers/azure/perimeter_list.py"
_M = "tests/unit/test_grouped_form_only.py"

MUTANTS = [
    ("M5623", "an old pair whose NIC side spills past the NIC's addresses now (one of them another VM's since) "
     "migrated: the grouped pair blocks the attacker for that VM too, or the old pair's delete opens it (On1, "
     "BLK2b4b)", MIGRATE,
     "    if nic and not side <= {_host(a) for a in nic}:\n",
     "    if False:\n"),
    ("M5624", "the migration deletes every half of the pair on Azure, the second name it never judged included: a "
     "block it did not move taken off (On2, BLK2b4b)", GROUPED,
     "            present = [n for n in pair if n.lower() in existing and (not judged or n.lower() in judged)]\n",
     "            present = [n for n in pair if n.lower() in existing]\n"),
    ("M5625", "the promotion proves its coverage on the placement's recorded addresses, not the NIC's now: an "
     "address the NIC gained since taken out of the grouped pair, uncovered (On4, BLK2b4b)", COVER,
     "    ips = nic_side(theirs, pl, now)\n",
     '    ips = [a for a in pl.get("ips") or [] if a] or None\n'),
    ("M5626", "the migration switched off reaches the VM's lock and its reads: on main, every call takes the lock "
     "(Off1, BLK2b4b)", CONNECTOR,
     "        if not grouped_on():\n            return out\n",
     ""),
    ("M5627", "the migration run away from the watch's host (`grouped_host` set): two writers of the grouped pair "
     "(On3, BLK2-Q5, BLK2b4b)", CONNECTOR,
     '        if getattr(self, "grouped_host", ""):\n',
     "        if False:\n"),
    ("M5629", "the perimeter's list written from a read no longer judged: a rule turned between the two reads "
     "written as a member, every inbound flow behind the subnet's NSG closed (r5 of BLK2b3, BLK2b4b)", LIST,
     "            if why := list_form_why(pair, base, existing, prio):     # BLK2b4b: judged on the read written "
     "from\n",
     '            if why := "":\n'),
]

TESTS = {
    "M5623": (f"{_M}::test_the_migration_keeps_an_old_pair_whose_nic_side_spills_past_the_nics_addresses "
              f"{_M}::test_the_reprise_keeps_an_old_pair_whose_nic_side_spills_past_the_nics_addresses"),
    "M5624": f"{_M}::test_the_migration_never_deletes_a_half_under_the_second_name_it_never_judged",
    "M5625": f"{_M}::test_the_promotion_keeps_the_address_for_an_address_the_nic_gained_since",
    "M5626": f"{_M}::test_off_the_migration_takes_no_lock {_M}::test_in_dry_run_the_migration_takes_no_lock",
    "M5627": f"{_M}::test_off_the_watchs_host_the_migration_is_refused",
    "M5629": f"{_M}::test_the_migration_never_writes_a_list_turned_between_its_two_reads",
}
