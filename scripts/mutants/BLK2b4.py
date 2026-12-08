"""BLK2b4 (#1822): the migration into the grouped pair, behind its switch, off (docs/design/blocage-groupe.md §7, §8,
§10, §11; Jonathan's decisions of 07/12, BLK2-Q1 « Watch partout »): written before it removes, under the VM's lock,
resumable, the old pair an allow separates from the grouped pair kept (I4D, its second name too), never a block
written by it, every mode `human_only` included; a promotion proven before it takes an address out of the grouped
pair; the admission by NSG and direction, BLK1's room counted first; BLK1 counting a coexistence once; the fake
Azure's limits (HYPOTHESES); a refusal held one way kept that way (C3); the sweep's hold (C4).

M2570–M2572, M2576, M2577, M2588, M2591, M2595, M5565 (the range of §14 and M2516's defect), M5570–M5573 (its
reserve); M5613–M5620, the review's round (r1): the form only — what Azure holds, half by half, at its numbers (F1,
F4) —, a kept pair neither migrated nor selected again (F2), the reassertion after a failed migration (F3), an
address refused now said (F5); M5621–M5622, its second round (r2): the reprise and the migration only behind
a grouped pair whole (N1, N2). Measured by tests/unit/test_grouped_migrate.py."""
MIGRATE = "glorfindel/providers/azure/grouped_migrate.py"
GROUPED = "glorfindel/providers/azure/grouped_block.py"
CONNECTOR = "glorfindel/providers/azure/connector.py"
PERIMETER = "glorfindel/providers/azure/perimeter.py"
GUARDS = "glorfindel/providers/azure/grouped_guards.py"
LIFT = "glorfindel/providers/azure/grouped_lift.py"
PASS = "glorfindel/response/grouped_migration.py"
WATCH = "glorfindel/watch/passes.py"
BLK1 = "glorfindel/internet_blocks.py"
FAKE = "tests/unit/fake_azure.py"
_M = "tests/unit/test_grouped_migrate.py"

MUTANTS = [
    ("M2570", "the old pair per address taken off before the grouped pair is written: a grouped PUT refused leaves "
     "the address unblocked (written before it removes, §7, BLK2b4)", MIGRATE,
     "        inbound, outbound, nic_side = self._migrate_lists(t, ip, resource_id, rg, nsg, plan, held)   # F1\n",
     "        self._drop_per_address(t, ip, vm_name, rg, nsg, plan, holders, dict(placement))\n"
     "        inbound, outbound, nic_side = self._migrate_lists(t, ip, resource_id, rg, nsg, plan, held)   # F1\n"),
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
     "        if why:                                   # BLK2-Q1: the form only — never a block written here\n",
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
    ("M5613", "the migration writes the state's members into the grouped pair: one Azure no longer holds blocked "
     "again, in every mode, human_only included (F1, BLK2-Q1: the form only)", MIGRATE,
     '        inbound, outbound = sorted(held.halves["in"] | {h}), sorted(held.halves["out"] | {h})\n',
     '        inbound = outbound = sorted({h} | {e["ip"] for e in _load_block_entries(resource_id) if e.get("ip")} '
     '| held)\n'),
    ("M5614", "the migration writes both halves of the grouped pair with their union: an address held one way "
     "blocked the other way too (F4, C3)", MIGRATE,
     '        inbound, outbound = sorted(held.halves["in"] | {h}), sorted(held.halves["out"] | {h})\n',
     "        inbound = outbound = sorted(held | {h})\n"),
    ("M5615", "the migration moves the grouped pair up to the first free number: what an allow before its number "
     "let through closed (F1)", MIGRATE,
     "        _pin(plan, own)\n",
     ""),
    ("M5616", "the migration moves an old pair into a grouped pair before it with an allow between: the address "
     "that allow let through closed (F1, I4D the other way)", MIGRATE,
     "            if isinstance(o, int) and g >= o:\n",
     "            if True:\n"),
    ("M5617", "an old pair kept (I4D, I4A, a delete refused) counted as migrated: a row and a card each pass (F2)",
     MIGRATE,
     "        if self._migrate_done(ip, p, placement, vm_name, resource_id):\n",
     "        if self._migrate_done(ip, p, placement, vm_name, resource_id) or True:\n"),
    ("M5618", "an old pair the grouped placement keeps selected again at each pass: judged and written again "
     "every minute (F2)", MIGRATE,
     "            and (f'{p.get(\"nsg_rg\")}/{p.get(\"nsg_name\")}'.lower(), _pair_base(str(p[\"rule\"]))) "
     "not in kept]\n",
     "            ]\n"),
    ("M5619", "the migration inside the reassertion's try: an exception of it skips the reassertion of every "
     "block and isolation (F3)", WATCH,
     "        report = reassert_pass(connector, autonomy)\n",
     "        from glorfindel.response.grouped_migration import migrate_pass\n"
     "        migrate_pass(connector, autonomy)\n"
     "        report = reassert_pass(connector, autonomy)\n"),
    ("M5620", "an address the guard refuses now moved without a word on the card (F5, ISO9)", MIGRATE,
     '            notes["protected"].append(f"{ip}: {_first_line(exc)[:_ERR_MAX]}")\n',
     "            pass\n"),
    ("M5621", "the reprise takes the old pair off behind a grouped pair that only lists the address: narrowed by "
     "someone to a port, what the old pair refused opens, in every mode (r2 N1)", MIGRATE,
     '        if not turned and grouped and _deny_blocks(own[0], "inbound", ip, nic) \\\n'
     '                and _deny_blocks(own[1], "outbound", ip, nic):\n',
     '        if not turned and grouped and _host(ip) in held.halves["in"] and _host(ip) in held.halves["out"]:\n'),
    ("M5622", "the migration rewrites at every port a grouped pair someone narrowed: a block added, in every mode, "
     "human_only included (r2 N2, BLK2-Q1: the form only)", MIGRATE,
     "            if r is not None and not _whole_form(r):\n",
     "            if False:\n"),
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
    "M5613": f"{_M}::test_a_member_azure_no_longer_holds_is_never_rewritten_by_the_migration",
    "M5614": f"{_M}::test_an_address_held_one_way_by_the_grouped_pair_stays_one_way",
    "M5615": f"{_M}::test_the_migration_never_moves_the_grouped_pair_up_past_an_allow",
    "M5616": f"{_M}::test_an_old_pair_behind_an_allow_is_never_moved_before_it",
    "M5617": f"{_M}::test_a_kept_old_pair_is_neither_migrated_nor_selected_again",
    "M5618": f"{_M}::test_a_kept_old_pair_is_neither_migrated_nor_selected_again",
    "M5619": f"{_M}::test_a_failed_migration_never_skips_the_reassertion",
    "M5620": f"{_M}::test_an_address_the_guard_refuses_now_is_moved_and_said",
    "M5621": f"{_M}::test_the_reprise_never_takes_the_old_pair_off_behind_a_narrowed_grouped_pair",
    "M5622": f"{_M}::test_a_grouped_pair_someone_narrowed_is_never_rewritten_at_every_port",
}
