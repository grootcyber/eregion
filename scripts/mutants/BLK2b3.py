"""BLK2b3 (#1822): the perimeter of a subnet as one list per NSG, ours, behind the grouped switch, off
(docs/design/blocage-groupe.md §8, §16; Jonathan's decision of 07/12, BLK2-Q4 « Liste par NSG, la nôtre »):
`glorfindel-block-perimeter-<the NSG's fingerprint>`, an address out of it only when every holder let go (BLK1c),
under the NSG's lock between processes (L27, BLK2-Q5), each rewrite noted before and after with the address and its
holders (L1W), its readers following; the intention on disk before the list's PUT; the promotion proven on the list
before it takes the address out of the VM's pair; a perimeter pair per address moved into the list by BLK2b4's path,
I4D judged against the list; a member rejudged before it is written (BLK2-Q6); BLK1 counting each address of the list
as its own pair, once whoever holds it (§10).

M2592 (the range of §14, BLK2b2 passed it here: the answer of BLK2-Q4 reversed), M5577–M5584 (its reserve);
M5663–M5667 the corrections of its review r1 (F1 an old pair that covers more, at the migration and at the
retirement; F2 an allow before the old pair; F3 every holder's entry said; F4 away from the watch); M5668–M5669 those
of r2 (N1 the migration the form only, never a member Azure lost; N2 no VM's state written outside its own lock);
M5672 that of r3 (N3 the migration never widens a list someone narrowed); M5673–M5675 those of r4 (N4 a list rule
turned the other way, a member that is no address, a number moved after an allow: the migration puts back no
attribute of the list someone changed).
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
     "        members = self._rejudge(members, on_azure, add or lift, key, vm_name, resource_id,\n"
     "                                said)                                   # BLK2-Q6: judged again before written\n",
     ""),
    ("M5663", "an old perimeter pair someone widened (a source more, a /24) taken over by the list and deleted: what "
     "it covered beyond its address let through (r1 F1, BLK2b3)", LIST,
     "        if r is not None and not (_deny_blocks(r, d, ip, None) and listed(r) == {_host(ip)}):\n",
     "        if r is not None and not _deny_blocks(r, d, ip, None):\n"),
    ("M5664", "the retirement of an old perimeter pair deletes it whatever it covers now: the block path and the "
     "reprise on `perimeter_from` open what someone widened it to (r1 F1, BLK2b3)", LIST,
     "            if why := old_pair_why(pair, names, ip, half_alone=True):  # r1 F1: never one that covers more\n",
     "            if why := \"\":\n"),
    ("M5665", "the migration moves a perimeter pair into a list placed before a customer's allow: the flow that "
     "allow let through closed, in every mode (r1 F2, BLK2b3)", LIST,
     '            return "an allow lies between the list, before it, and the old pair: moved, it would close more"\n',
     "            pass\n"),
    ("M5666", "a member of the list abandoned said only for the writer: another holder's entry names a list that "
     "no longer holds it, without a word (r1 F3, BLK2b3)", LIST,
     "        _abandon_holders((said.get(\"abandoned\") or [])[gone:], holders, key, resource_id or vm_name, said)\n",
     ""),
    ("M5667", "away from the watch, the old perimeter pair's delete reads no address it holds: one the watch placed "
     "elsewhere taken off (r1 F4, BLK2-Q5, BLK2b3)", LIST,
     "            if unknown and self.grouped_host == \"away\":                 # r1 F4: BLK2-Q5, as at any removal\n",
     "            if False:\n"),
    ("M5668", "the migration writes the list from the state's holders: a member Azure lost written back, a flow "
     "closed in every mode, human_only included (r2 N1, BLK2b3)", LIST,
     "                                               resource_id=resource_id, said=said, form_only=True)   # r2 N1\n",
     "                                               resource_id=resource_id, said=said)\n"),
    ("M5669", "an abandon writes another VM's block file under the writer's lock, never that VM's: one write lost "
     "between them (r2 N2, BLK2b3)", LIST,
     "                say_abandoned(rid, vm, str(e[\"ip\"]), f\"{key[0]}/{key[1]}/{key[2]}\", closed=False)\n",
     "                from glorfindel.providers.azure.grouped_guards import GroupedGuardsMixin\n"
     "                GroupedGuardsMixin._abandon(vm, rid, str(e[\"ip\"]), key)\n"),
    ("M5672", "the migration rewrites a list someone narrowed (a port, a protocol, its other side) in its whole "
     "form: a flow closed in every mode, human_only included (r3 N3, BLK2b3)", LIST,
     "                    why = list_form_why(lst, base, existing, prio)\n",
     "                    why = \"\"\n"),
    ("M5673", "the migration rewrites a list rule someone turned the other way: its other side (`*`) read as its "
     "members, a deny of `*` written, every flow of that side closed behind the subnet's NSG, in every mode, "
     "human_only included (r4 N4, BLK2b3)", LIST,
     "        if _enum_text(getattr(r, \"direction\", \"\")) != d:      # r4 N4: its other side (`*`) read as members\n",
     "        if False:\n"),
    ("M5674", "the migration writes back as members what is no address (a wildcard, `any`, a range, a tag, an "
     "application security group): `*` in a deny, or a group dropped by the PUT (r4 N4, BLK2b3)", LIST,
     "        if not _only_hosts(r):                                 # r4 N4: a wildcard is never a member\n",
     "        if False:\n"),
    ("M5675", "the migration moves a list rule someone placed after a customer's allow back before it: the flow "
     "that allow let through closed, in every mode, human_only included (r4 N4's family, BLK2b3)", LIST,
     "        if _moved_after_an_allow(r, d, prio, existing, ours):\n",
     "        if False:\n"),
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
    "M5663": f"{_M}::test_an_old_perimeter_pair_that_covers_more_than_its_address_is_neither_taken_nor_deleted",
    "M5664": f"{_M}::test_the_block_path_never_deletes_an_old_perimeter_pair_that_covers_more",
    "M5665": f"{_M}::test_the_migration_never_closes_what_an_allow_before_the_old_pair_lets_through",
    "M5666": f"{_M}::test_a_member_abandoned_is_every_holders_not_only_the_writers",
    "M5667": f"{_M}::test_off_the_watchs_host_the_retirement_keeps_an_old_pair_holding_an_unknown_address",
    "M5668": f"{_M}::test_the_migration_writes_back_no_member_azure_lost_in_any_mode",
    "M5669": f"{_M}::test_an_abandon_never_writes_another_vms_state_without_its_lock",
    "M5672": f"{_M}::test_the_migration_never_widens_a_list_someone_narrowed",
    "M5673": f"{_M}::test_the_migration_never_puts_back_what_someone_changed_in_the_list",
    "M5674": f"{_M}::test_the_migration_never_puts_back_what_someone_changed_in_the_list",
    "M5675": f"{_M}::test_the_migration_never_puts_back_what_someone_changed_in_the_list",
}
