"""BLK2b3 (#1822): the perimeter of a subnet as one list per NSG, ours, behind the grouped switch, off
(docs/design/blocage-groupe.md §8, §16; Jonathan's decision of 07/12, BLK2-Q4 « Liste par NSG, la nôtre »):
`glorfindel-block-perimeter-<the NSG's fingerprint>`, an address out of it only when every holder let go (BLK1c),
under the NSG's lock between processes (L27, BLK2-Q5), each rewrite noted before and after with the address and its
holders (L1W), its readers following; the intention on disk before the list's PUT; the promotion proven on the list
before it takes the address out of the VM's pair; a perimeter pair per address moved into the list by BLK2b4's path,
I4D judged against the list; a member rejudged before it is written (BLK2-Q6); BLK1 counting each address of the list
as its own pair, once whoever holds it (§10).

M2592 (the range of §14, BLK2b2 passed it here: the answer of BLK2-Q4 reversed), M5577–M5584 (its reserve).
Measured by tests/unit/test_perimeter_list.py."""
LIST = "glorfindel/providers/azure/perimeter_list.py"
BLOCKS = "glorfindel/providers/azure/blocks.py"
JOURNAL = "glorfindel/response/pair_journal.py"
BLK1 = "glorfindel/internet_blocks.py"
_M = "tests/unit/test_perimeter_list.py"

MUTANTS = [
    ("M2592", "an address leaves the perimeter list when one of its holders lets go: another VM of the subnet "
     "the list protected reached again (BLK2-Q4 reversed, BLK1c, BLK2b3)", LIST,
     "            if others or unread:\n",
     "            if unread:\n"),
    ("M5577", "a rewrite of the list noted without before, after, the address or its holders: L1W can no longer "
     "tell whose write it was (BLK2b3)", LIST,
     "        note_pair_write(where, base, before=sorted(on_azure), after=members, added=add or None,\n"
     "                        removed=lift or None, holders={ip: _whose(es) for ip, es in sorted(holders.items())})\n",
     "        note_pair_write(where, base)\n"),
    ("M5578", "any write of the list read as every address's: a third party's change of one address's deny "
     "taken for Glorfindel's own (L1W, BLK2b3)", JOURNAL,
     '    return isinstance(after, list) and any(f"{pair}|{str(a).lower()}" in pairs for a in after)\n',
     "    return isinstance(after, list) and bool(after)\n"),
    ("M5579", "the lift outside the NSG's lock: two processes rewrite the list from two readings, an addition "
     "lost (L27, BLK2-Q5, BLK2b3)", LIST,
     "        with OneNsgAtATime() as held:\n"
     "            try:\n"
     "                held.take(nsg_rg, nsg_name)\n",
     "        with OneNsgAtATime() as held:\n"
     "            try:\n"
     "                pass\n"),
    ("M5580", "the list's PUT before its intention is on disk: a crash between them leaves an address in the list "
     "no entry holds (BLK2b3)", LIST,
     '        note_perimeter(vm_name, ip, resource_id, f"{nsg_rg}/{nsg_name}", base, threat_port, exposed)\n',
     ""),
    ("M5581", "the promotion proves the perimeter by the pair per address's name, never written once grouped: the "
     "address kept in the VM's pair, or taken out on a pair that isn't there (§8, BLK2b3)", BLOCKS,
     '            dropped, kept, guarded = self._promote(prev, off_ids, nic_id, f"{nsg_rg}/{nsg_name}", rule_name,\n',
     '            dropped, kept, guarded = self._promote(prev, off_ids, nic_id, f"{nsg_rg}/{nsg_name}",\n'
     '                                                   self._block_rule_name(ip, vm_name, scope="vm"),\n'),
    ("M5582", "no I4D at the perimeter's migration: an old pair an allow separates from the list taken off — the "
     "address passes through that allow (§7, BLK2b3)", LIST,
     "                if passed:\n",
     "                if passed and False:\n"),
    ("M5583", "BLK1 counts the list as one pair whatever addresses it holds: a subnet's addresses fill no room, the "
     "cap never reached (§10, BLK2b3)", BLK1,
     "    pairs |= lists                    # BLK2b3: an address of a perimeter list, after the coexistence (never "
     "the VM's)\n",
     '    pairs |= {(nsg, rule.split("|")[0]) for nsg, rule in lists}\n'),
    ("M5584", "a member of the list written again without being judged again: an address the guard refuses now, "
     "that Azure no longer holds, blocked again (BLK2-Q6, BLK2b3)", LIST,
     "        members = self._rejudge(members, on_azure, add or lift, (nsg_rg.lower(), nsg_name.lower(), base),\n"
     "                                vm_name, resource_id, said)            # BLK2-Q6: judged again before written\n",
     ""),
]

TESTS = {
    "M2592": f"{_M}::test_an_address_leaves_the_list_only_when_all_its_holders_let_go",
    "M5577": f"{_M}::test_each_rewrite_of_the_list_is_noted_before_after_the_address_and_its_holders",
    "M5578": f"{_M}::test_a_write_of_the_list_is_an_addresss_only_where_it_holds_it",
    "M5579": f"{_M}::test_a_lift_waits_for_the_nsgs_lock_another_process_holds",
    "M5580": f"{_M}::test_the_intention_is_on_disk_before_the_lists_put",
    "M5581": f"{_M}::test_a_promotion_takes_the_address_out_of_the_vms_pair_once_the_list_covers_it",
    "M5582": f"{_M}::test_an_old_perimeter_pair_an_allow_separates_from_the_list_stays_said",
    "M5583": f"{_M}::test_blk1_counts_an_address_of_the_list_once_whoever_holds_it",
    "M5584": f"{_M}::test_a_member_the_guard_refuses_now_and_azure_lost_is_abandoned_said",
}
