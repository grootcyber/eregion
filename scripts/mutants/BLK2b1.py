"""BLK2b1 (#1822): the grouped pair per NIC behind its switch, off — the list written from the state, what Azure
holds that no entry names kept and said when the guards leave it (BLK2-Q3), an address being placed or whose lift
did not end kept in it, the form's guard on each member and the protection on the address added, the intention
before the PUT and the exact content of both rules read back before the placement (after a raise too), 200 to 999
by 1, each direction keeping its earlier number (I5R), the shadow judged for the address added, the pair per
address taken off unless an allow lies between (I4D), a lift reading both rules first and writing the list again
(the last one out deleting the pair, a turned rule kept on purpose), a grouped name read by its content in the
unblock's step 2 and in a promotion, the sweep by the content (a host read as `A/32`, a half missing held), the
reset never on the mark alone, BLK1 counting each address as its own.

M2500–M2519 (M2516 unused: its defect — I4D skipped at the second name or the `alt_nsg` migration — has no code
in BLK2b1, docs/design/blocage-groupe.md §14, « Reporté à BLK2b2 »), M3837–M3839 (the definitions delivered
first under M2515–M2517, kept: they catch real defects) and M5534–M5541 (the first review's and Codex's
findings). Measured by tests/unit/test_grouped_block.py and tests/unit/test_grouped_lift.py."""
GROUPED = "glorfindel/providers/azure/grouped_block.py"
LIFT = "glorfindel/providers/azure/grouped_lift.py"
UNBLOCK = "glorfindel/providers/azure/unblock.py"
PERIM = "glorfindel/providers/azure/perimeter.py"
BLOCKS = "glorfindel/internet_blocks.py"
_T = "tests/unit/test_grouped_block.py"
_L = "tests/unit/test_grouped_lift.py"

MUTANTS = [
    ("M2500", "the grouped list taken from the rules read on Azure, never from the state: an address the state "
     "places and Azure lost not written again (§2, BLK2b1)", GROUPED,
     "        members = sorted(set(members) | set(kept))\n",
     "        members = sorted(on_azure | {ip})\n"),
    ("M2501", "an address being placed (its intention, no placement yet) left out of the next list: lifted in "
     "silence by another address's block (BLK2b1)", LIFT,
     "        if not (named or key in placing_names(e)):\n",
     "        if not named:\n"),
    ("M2502", "an address whose lift did not end (`unblocking_at` alone, or `unblock_failed`) left out of the "
     "list: lifted by another address's block (§2, BLK2b1)", LIFT,
     "        if ip == lift:\n",
     '        if ip == lift or e.get("unblocking_at") or e.get("unblock_failed"):\n'),
    ("M2503", "the protection judged on every member: an address protected since its block lifted by another "
     "address's (ISO9, BLK2b1)", LIFT,
     "            addr = single_host_ip(str(ip))         # the form only (§9): the protection never lifts (ISO9)\n",
     "            addr = blockable_ip(str(ip))\n"),
    ("M2504", "no form guard on a member: the NIC's own address written in its deny (BLK2b1)", LIFT,
     "        if addr.lower() in mine:\n"
     '            dropped.append(f"{ip} (an address of the NIC)")\n',
     "        if False:\n"
     '            dropped.append(f"{ip} (an address of the NIC)")\n'),
    ("M2505", "a lift deletes the grouped pair: every other address of the VM unblocked with it (BLK2b1)", LIFT,
     "            if not its:                           # the last address out: the half goes, never an empty list "
     "(C3)\n",
     "            if True:\n"),
    ("M2506", "the last address out writes an empty list instead of deleting the pair (BLK2b1)", LIFT,
     "            if not its:                           # the last address out: the half goes, never an empty list "
     "(C3)\n",
     "            if False:\n"),
    ("M2507", "the shadow judged for every member: an allow of another address read as one bypassing the address "
     "added (BLK2b1)", GROUPED,
     "        shadowed = _shadowing_rules(plan[\"existing\"], prio, inbound_src=[ip], inbound_dst=vm_ips,\n",
     "        shadowed = _shadowing_rules(plan[\"existing\"], prio, inbound_src=members, inbound_dst=vm_ips,\n"),
    ("M2508", "the grouped pair's number by 10: 80 places from 200 to 999 instead of 800 (§6, BLK2b1)", GROUPED,
     "                                step=1, keep_others=True)\n",
     "                                step=10, keep_others=True)\n"),
    ("M2509", "no cap at 999: a grouped pair written past Q29's bound (§6, BLK2b1)", GROUPED,
     "        if any(n > LAST for n in prio.values()):\n",
     "        if False:\n"),
    ("M2510", "the unblock's sweep by a grouped rule's name only: a pair that doesn't hold the address rewritten "
     "all the same (BLK2b1)", LIFT,
     "            if not any(host in _named(r) for r in halves.values()):\n",
     "            if False:\n"),
    ("M2511", "BLK1 reads a grouped pair as shared by the VM's addresses: A due beside B placed by hand, A's "
     "lift kept for B (§10, BLK2b1)", BLOCKS,
     "    own = f\"@{entry.get('resource_id') or ''}|{entry.get('ip') or ''}\".lower()\n",
     "    own = f\"@{entry.get('resource_id') or ''}\".lower()\n"),
    ("M2512", "BLK1's cap counts the placements, not the addresses: two addresses of one pair counted once, one "
     "address on two pairs counted twice (§10, BLK2b1)", BLOCKS,
     "    return {(nsg, own) if (nsg, rule) in grouped else (nsg, rule) for nsg, rule in pairs}\n",
     "    return pairs\n"),
    ("M2513", "the intention written after the PUTs: a cut between them, the address in the list on Azure and "
     "in no entry (E2, BLK2b1)", GROUPED,
     "                     threat_port, exposed)           # E2: before the first PUT\n"
     "        self._put_grouped(nsg_rg, nsg_name, in_name, \"Inbound\", prio[\"inbound\"], inbound, nic_side)\n"
     "        self._put_grouped(nsg_rg, nsg_name, out_name, \"Outbound\", prio[\"outbound\"], nic_side, outbound)\n",
     "                     threat_port, exposed) if False else None\n"
     "        self._put_grouped(nsg_rg, nsg_name, in_name, \"Inbound\", prio[\"inbound\"], inbound, nic_side)\n"
     "        self._put_grouped(nsg_rg, nsg_name, out_name, \"Outbound\", prio[\"outbound\"], nic_side, outbound)\n"
     "        note_placing(vm_name, ip, resource_id, [{\"nsg_rg\": nsg_rg, \"nsg_name\": nsg_name, \"rule\": "
     "in_name}], threat_port, exposed)\n"),
    ("M2514", "the read-back by the rule's presence: a 429 before the write confirmed by A's rule there (E4, "
     "BLK2b1)", GROUPED,
     '        return (_enum_text(getattr(r, "access", "")) == "deny"\n',
     '        return True or (_enum_text(getattr(r, "access", "")) == "deny"\n'),
    ("M2515", "the placement noted before both rules read back: the outbound refused, the address placed on "
     "its inbound half alone (§14, BLK2b1)", GROUPED,
     "        if not self._grouped_reads_back(nsg_rg, nsg_name, name, direction, srcs, dsts, form):\n",
     '        if direction == "Inbound" and not self._grouped_reads_back(nsg_rg, nsg_name, name, direction, srcs, '
     "dsts, form):\n"),
    ("M2517", "the number judged on one direction: the outbound written at the inbound's number, moved down "
     "behind what it preceded (I5R, §14, BLK2b1)", GROUPED,
     "        self._put_grouped(nsg_rg, nsg_name, out_name, \"Outbound\", prio[\"outbound\"], nic_side, outbound)\n",
     "        self._put_grouped(nsg_rg, nsg_name, out_name, \"Outbound\", prio[\"inbound\"], nic_side, outbound)\n"),
    ("M2518", "the joker on the NIC's side on its own NSG: the deny written for every address, not the NIC's "
     "(L24, BLK2b1)", GROUPED,
     '        nic_side = ips or ["*"]                  # the joker only without an address, on an NSG not shared '
     "(L24)\n",
     '        nic_side = ["*"]\n'),
    ("M2519", "the protection never judges the address added when the grouped block is called directly (SEC2, "
     "BLK2b1)", GROUPED,
     "        ip = blockable_ip(ip)                     # whoever calls: the protection layer on the address added "
     "(SEC2)\n",
     "        ip = ip\n"),
    ("M3837", "no read-back after a raise: a 429 whose write landed read as a failure (E4, BLK2b1)", GROUPED,
     "            raised = exc\n",
     "            raise\n"),
    ("M3838", "I4D skipped: the address's deny per address taken off past an allow lying between it and the "
     "grouped pair (BLK2b1)", GROUPED,
     "            if kept:                              # the pair stays whole: half taken off reads as a "
     "disappearance\n",
     '            if kept and not any(x.get("kind") == "before_allow" for x in kept):\n'),
    ("M3839", "a lift writes the NIC's side from the wrong one: the deny's destination becomes the attackers "
     "(BLK2b1)", LIFT,
     '            side = _prefixes(r, "destination" if direction == "Inbound" else "source") or ("*",)\n'
     "            try:\n"
     "                self._put_grouped(rg, nsg, n, direction, r.priority,\n",
     '            side = _prefixes(r, "source" if direction == "Inbound" else "destination") or ("*",)\n'
     "            try:\n"
     "                self._put_grouped(rg, nsg, n, direction, r.priority,\n"),
    ("M5534", "a lift writes only the state's members: an address Azure holds with no entry taken off with A — "
     "the lift of A erases B (BLK2-Q3, Codex X1)", LIFT,
     "        kept, refused = judge_foreign(read - set(members) - {_host(ip)}, nic_ips)\n",
     "        kept, refused = [], []\n"),
    ("M5535", "a rule of the pair unreadable read as gone: the other half written alone (Codex X1)", LIFT,
     "                if not _is_not_found(exc):\n",
     "                if False:\n"),
    ("M5536", "a turned rule of the grouped pair said as a failure, never as kept on purpose (BLK2-Q2, "
     "ISO26)", LIFT,
     '        if hasattr(guard, "noted"):\n',
     "        if False:\n"),
    ("M5537", "the unblock's recorded rule deleted by its name when grouped: every address of the pair lifted "
     "with it (Codex X2)", UNBLOCK,
     '            if is_grouped_name(entry["rule"]):   # BLK2b1: a grouped pair by its content, never by its '
     "name\n",
     "            if False:\n"),
    ("M5538", "a promotion deletes a grouped rule named without placements by its name: every address of the pair "
     "lifted with it (Codex X2)", PERIM,
     "            if is_grouped_name(rule):         # BLK2b1: a grouped pair by its content, never both names\n",
     "            if False:\n"),
    ("M5539", "the sweep reads `A/32` as another address than A: the pair that holds it left as it is (Codex "
     "X3)", LIFT,
     "        if net.num_addresses != 1:\n",
     "        if True:\n"),
    ("M5540", "the sweep rewrites a half pair alone: an `unblocked` said with the other half's state unknown "
     "(Codex X3)", LIFT,
     "            if len(halves) < 2:\n",
     "            if False:\n"),
    ("M5541", "the reset takes a grouped pair on its mark alone: one that aims at an address another NIC may "
     "hold now taken off (Codex X4)", LIFT,
     "        if away:\n",
     "        if False:\n"),
]

TESTS = {
    "M2500": f"{_T}::test_an_address_the_state_places_comes_back_in_the_list",
    "M2501": f"{_T}::test_an_address_being_placed_stays_in_the_next_list",
    "M2502": f"{_T}::test_an_address_whose_lift_did_not_end_stays_in_the_list[unblocking-alone]",
    "M2503": f"{_T}::test_each_member_passes_the_forms_guard_the_protection_judges_only_the_address_added",
    "M2504": f"{_T}::test_each_member_passes_the_forms_guard_the_protection_judges_only_the_address_added",
    "M2505": f"{_T}::test_a_lift_writes_the_list_again_without_the_address",
    "M2506": f"{_T}::test_the_last_address_out_deletes_the_pair_never_an_empty_list",
    "M2507": f"{_T}::test_the_shadow_is_judged_for_the_address_added",
    "M2508": f"{_T}::test_the_numbers_go_by_one",
    "M2509": f"{_T}::test_past_999_refused_and_said_nothing_written",
    "M2510": f"{_T}::test_the_sweep_reads_a_grouped_rules_content_never_its_name_only",
    "M2511": f"{_L}::test_blk1_lifts_a_due_address_alone_beside_one_placed_by_hand",
    "M2512": f"{_L}::test_blk1_counts_a_grouped_pair_by_address_for_the_cap",
    "M2513": f"{_T}::test_the_intention_is_written_before_the_first_put",
    "M2514": f"{_T}::test_a_put_refused_before_it_lands_is_never_confirmed_by_the_rules_name",
    "M2515": f"{_L}::test_the_placement_waits_for_both_rules_read_back",
    "M2517": f"{_L}::test_each_direction_keeps_its_own_earlier_number",
    "M2518": f"{_T}::test_the_nic_side_is_its_address_even_on_its_own_nsg",
    "M2519": f"{_T}::test_the_protection_judges_the_address_added_whoever_calls",
    "M3837": f"{_T}::test_a_put_that_landed_then_raised_is_confirmed_by_its_content",
    "M3838": f"{_T}::test_the_pair_per_address_stays_when_an_allow_lies_between",
    "M3839": f"{_T}::test_a_lift_writes_the_list_again_without_the_address",
    "M5534": f"{_L}::test_the_lift_of_a_never_takes_b_off",
    "M5535": f"{_L}::test_a_lift_reads_both_rules_first_an_unreadable_one_writes_nothing",
    "M5536": f"{_T}::test_a_lift_on_a_turned_pair_waits",
    "M5537": f"{_L}::test_the_unblocks_recorded_rule_lifts_a_grouped_pair_by_its_content",
    "M5538": f"{_L}::test_a_promotion_lifts_a_grouped_rule_named_without_placements_by_its_content",
    "M5539": f"{_L}::test_the_sweep_reads_a_slash_32_as_its_host",
    "M5540": f"{_L}::test_the_sweep_on_a_half_pair_writes_nothing_and_never_says_unblocked",
    "M5541": f"{_L}::test_the_reset_keeps_a_pair_that_aims_past_the_vms_addresses",
}
