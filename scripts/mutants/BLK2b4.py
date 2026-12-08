"""BLK2b4 (#1822): the migration into the grouped pair, behind its switch, off (docs/design/blocage-groupe.md §7, §8,
§10, §11; Jonathan's decisions of 07/12, BLK2-Q1 « Watch partout »): written before it removes, under the VM's lock,
resumable, the old pair an allow separates from the grouped pair kept (I4D, its second name too), never a block
written by it, every mode `human_only` included; a promotion proven before it takes an address out of the grouped
pair; the admission by NSG and direction, BLK1's room counted first; BLK1 counting a coexistence once; the fake
Azure's limits (HYPOTHESES); a refusal held one way kept that way (C3); the sweep's hold (C4).

M2570–M2572, M2576, M2577, M2588, M2591, M2595, M5565 (the range of §14 and M2516's defect), M5570–M5573 (its
reserve). Measured by tests/unit/test_grouped_migrate.py."""
MIGRATE = "glorfindel/providers/azure/grouped_migrate.py"
GROUPED = "glorfindel/providers/azure/grouped_block.py"
CONNECTOR = "glorfindel/providers/azure/connector.py"
PERIMETER = "glorfindel/providers/azure/perimeter.py"
GUARDS = "glorfindel/providers/azure/grouped_guards.py"
LIFT = "glorfindel/providers/azure/grouped_lift.py"
PASS = "glorfindel/response/grouped_migration.py"
BLK1 = "glorfindel/internet_blocks.py"
FAKE = "tests/unit/fake_azure.py"
_M = "tests/unit/test_grouped_migrate.py"

MUTANTS = [
    ("M2570", "the old pair per address taken off before the grouped pair is written: a grouped PUT refused leaves "
     "the address unblocked (written before it removes, §7, BLK2b4)", MIGRATE,
     "        inbound, outbound, nic_side = self._grouped_lists(t, ip, vm_name, resource_id, rg, nsg, plan, said)\n",
     "        self._drop_per_address(t, ip, vm_name, rg, nsg, plan, holders, dict(placement))\n"
     "        inbound, outbound, nic_side = self._grouped_lists(t, ip, vm_name, resource_id, rg, nsg, plan, said)\n"),
    ("M2571", "no I4D at the migration: an old pair an allow separates from the grouped pair taken off — the "
     "address passes through that allow (§7, BLK2b4)", GROUPED,
     '                elif passed := _allows_passed_by_its_replacement(plan["existing"], rule, plan["priority"],\n'
     '                                                                 list(holders.get("vm_nics") or {})):\n',
     "                elif passed := []:\n"),
    ("M2572", "the migration outside the VM's lock: its lists rewritten while another writer of the VM writes them "
     "(§7, BLK2b4)", CONNECTOR,
     "AzureConnector.migrate_grouped = _a_vm_id(_same_subscription(_one_writer(AzureConnector.migrate_grouped)))\n",
     "AzureConnector.migrate_grouped = _a_vm_id(_same_subscription(AzureConnector.migrate_grouped))\n"),
    ("M2576", "a promotion takes the address out of the grouped pair without the proof that the perimeter covers "
     "it: an allow before the perimeter lets it in (§8, BLK2b4)", PERIMETER,
     "            if why := uncovered(self._network, cover, nsg, rule_name, prev[\"ip\"], pl):\n",
     "            if why := \"\":\n"),
    ("M2577", "the fake Azure past 2,000 rules per NSG takes the rule: the admission's refusal never measured "
     "against it (§11, BLK2b4)", FAKE,
     "    if len(rules) > RULES_PER_NSG:\n",
     "    if False:\n"),
    ("M2588", "the grouped placement persisted without the old one before the old pair is taken off: a crash at "
     "its delete leaves on Azure a pair no entry names (§7, BLK2b4)", MIGRATE,
     "        _update_block_entry(resource_id, ip, placements=[*others, placement])   # persisted, the old one kept "
     "(M2588)\n",
     "        _update_block_entry(resource_id, ip, placements=[*[x for x in others if _placement_key(x) != "
     "_placement_key(p)], placement])\n"),
    ("M2591", "the migration writes a block whose old pair is no longer on Azure, or turned: the form only no "
     "longer (BLK2-Q1, BLK2b4)", MIGRATE,
     "        if not whole:\n",
     "        if False:\n"),
    ("M2595", "BLK1 counts an address on its old pair and on the grouped pair of the same NSG twice: a coexistence "
     "fills the cap (E5, BLK2b4)", BLK1,
     "    grouped |= {(nsg, rule) for nsg, rule in pairs if any(nsg == g for g, _ in grouped)}   # BLK2b4: a "
     "coexistence\n",
     ""),
    ("M5565", "I4D on the NIC's first name only: an old pair under its second name, an allow between it and the "
     "grouped pair, taken off (M2516's defect, BLK2b4)", GROUPED,
     '                elif passed := _allows_passed_by_its_replacement(plan["existing"], rule, plan["priority"],\n'
     '                                                                 list(holders.get("vm_nics") or {})):\n',
     '                elif pair is pairs[0] and (passed := _allows_passed_by_its_replacement(\n'
     '                        plan["existing"], rule, plan["priority"], list(holders.get("vm_nics") or {}))):\n'),
    ("M5570", "the watch's migration skips a human_only VM: its pairs per address never grouped (BLK2-Q1 « Watch "
     "partout », BLK2b4)", PASS,
     "    wanted = list(vms)                         # every mode, human_only included (BLK2-Q1: the form only)\n",
     '    wanted = [v for v in vms if autonomy.resolve(v.rsplit("/", 1)[-1]) != "human_only"]\n'),
    ("M5571", "the admission refuses past 200 before BLK1 made room: an Internet address never blocked while the "
     "pair is full of addresses BLK1 would lift (E5, BLK2b4)", GROUPED,
     "              liftable(entries, members, ip))     # §10: by NSG and direction, BLK1's room counted first "
     "(E5)\n",
     "              0)\n"),
    ("M5572", "a member refused now that one half alone still holds abandoned: the refusal in force taken off "
     "(C3, ISO9, BLK2b4)", GUARDS,
     '                if held := [d for d in ("in", "out") if h in halves[d]]:     # C3: the refusal in force stays\n',
     "                if held := []:\n"),
    ("M5573", "the unblock's sweep (the VM's entry lost) rewrites a grouped pair whose NIC is another VM's now: "
     "that VM's block taken off (C4, BLK2b4)", LIFT,
     "            if hold := self._sweep_hold(t0, rg, nsg, names[0]):\n",
     '            if hold := "":\n'),
]

TESTS = {
    "M2570": f"{_M}::test_a_grouped_put_refused_leaves_the_old_pair_and_the_reprise_ends_it",
    "M2571": f"{_M}::test_an_old_pair_an_allow_separates_from_the_grouped_pair_stays_said",
    "M2572": f"{_M}::test_the_migration_holds_the_vms_lock",
    "M2576": f"{_M}::test_a_promotion_keeps_the_address_when_an_allow_lies_before_the_perimeter",
    "M2577": f"{_M}::test_the_fake_refuses_past_each_limit_of_azures_page",
    "M2588": f"{_M}::test_a_crash_at_the_old_pairs_delete_keeps_both_placements_then_the_reprise",
    "M2591": f"{_M}::test_an_old_pair_gone_from_azure_is_never_written_by_the_migration",
    "M2595": f"{_M}::test_blk1_counts_a_coexistence_once",
    "M5565": f"{_M}::test_an_old_pair_under_its_second_name_is_judged_by_i4d_too",
    "M5570": f"{_M}::test_the_watchs_pass_moves_a_human_only_vm_too",
    "M5571": f"{_M}::test_a_pair_past_200_waits_for_blk1_unless_it_can_make_room",
    "M5572": f"{_M}::test_a_refusal_held_one_way_stays_that_way_only_its_entry_kept",
    "M5573": f"{_M}::test_the_sweep_keeps_a_pair_whose_nic_is_another_vms_now",
}
