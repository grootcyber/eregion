"""BLK2b1 (#1822): the grouped pair per NIC behind its switch, off — the list written from the state, never from
Azure, an address being placed or whose lift did not end kept in it, the form's guard on each member and the
protection on the address added, the intention before the PUT and the exact content read back after it (after a
raise too), 200 to 999 by 1, the shadow judged for the address added, the pair per address taken off unless an
allow lies between (I4D), a lift writing the list again (the last one out deleting the pair), the sweep by the
content, BLK1 counting each address as its own. M2500–M2519, measured by tests/unit/test_grouped_block.py."""
GROUPED = "glorfindel/providers/azure/grouped_block.py"
BLOCKS = "glorfindel/internet_blocks.py"
_T = "tests/unit/test_grouped_block.py"

MUTANTS = [
    ("M2500", "the grouped list taken from the rule read on Azure: a third party's address written in it, never "
     "said (BLK2b1)", GROUPED,
     '        said["foreign"] += sorted(on_azure - {m.lower() for m in members} - {"*"} - set(said["foreign"]))\n',
     '        members = sorted(set(members) | (on_azure - {"*"}))\n'),
    ("M2501", "an address being placed (its intention, no placement yet) left out of the next list: lifted in "
     "silence by another address's block (BLK2b1)", GROUPED,
     "        if not (named or key in placing_names(e)):\n",
     "        if not named:\n"),
    ("M2502", "an address whose lift did not end left out of the list: lifted by another address's block "
     "(BLK2b1)", GROUPED,
     "        if ip == lift:\n",
     '        if ip == lift or e.get("unblock_failed"):\n'),
    ("M2503", "the protection judged on every member: an address protected since its block lifted by another "
     "address's (ISO9, BLK2b1)", GROUPED,
     "            addr = single_host_ip(str(ip))         # the form only (§9): the protection never lifts (ISO9)\n",
     "            addr = blockable_ip(str(ip))\n"),
    ("M2504", "no form guard on a member: the NIC's own address written in its deny (BLK2b1)", GROUPED,
     "        if addr.lower() in mine:\n",
     "        if False:\n"),
    ("M2505", "a lift deletes the grouped pair: every other address of the VM unblocked with it (BLK2b1)",
     GROUPED,
     "        if not members:                           # the last address out: the pair goes, never an empty "
     "list\n",
     "        if True:\n"),
    ("M2506", "the last address out writes an empty list instead of deleting the pair (BLK2b1)", GROUPED,
     "        if not members:                           # the last address out: the pair goes, never an empty "
     "list\n",
     "        if False:\n"),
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
    ("M2510", "the unblock's sweep by a grouped rule's name only: an address the rule doesn't hold rewrites it "
     "all the same (BLK2b1)", GROUPED,
     '        if _enum_text(getattr(rule, "access", "")) != "deny" or ip.lower() not in listed:\n',
     '        if _enum_text(getattr(rule, "access", "")) != "deny":\n'),
    ("M2511", "BLK1 keys a grouped pair by its VM only: two addresses one pair, lifted together (BLK2b1)", BLOCKS,
     "    own = f\"@{entry.get('resource_id') or ''}|{entry.get('ip') or ''}\".lower()\n",
     "    own = f\"@{entry.get('resource_id') or ''}\".lower()\n"),
    ("M2512", "BLK1 keys a grouped pair by its rule: every address of the VM counted as one (BLK2b1)", BLOCKS,
     "    return {(nsg, own) if (nsg, rule) in grouped else (nsg, rule) for nsg, rule in pairs}\n",
     "    return pairs\n"),
    ("M2513", "the intention written after the PUTs: a cut between them, the address in the list on Azure and "
     "in no entry (E2, BLK2b1)", GROUPED,
     "                     threat_port, exposed)           # E2: before the first PUT\n"
     "        self._put_grouped(nsg_rg, nsg_name, in_name, \"Inbound\", prio[\"inbound\"], members, nic_side)\n"
     "        self._put_grouped(nsg_rg, nsg_name, out_name, \"Outbound\", prio[\"outbound\"], nic_side, members)\n",
     "                     threat_port, exposed) if False else None\n"
     "        self._put_grouped(nsg_rg, nsg_name, in_name, \"Inbound\", prio[\"inbound\"], members, nic_side)\n"
     "        self._put_grouped(nsg_rg, nsg_name, out_name, \"Outbound\", prio[\"outbound\"], nic_side, members)\n"
     "        note_placing(vm_name, ip, resource_id, [{\"nsg_rg\": nsg_rg, \"nsg_name\": nsg_name, \"rule\": "
     "in_name}], threat_port, exposed)\n"),
    ("M2514", "the read-back by the rule's presence: a 429 before the write confirmed by A's rule there (E4, "
     "BLK2b1)", GROUPED,
     '        return (_enum_text(getattr(r, "access", "")) == "deny"\n',
     '        return True or (_enum_text(getattr(r, "access", "")) == "deny"\n'),
    ("M2515", "no read-back after a raise: a 429 whose write landed read as a failure (E4, BLK2b1)", GROUPED,
     "            raised = exc\n",
     "            raise\n"),
    ("M2516", "I4D skipped: the address's deny per address taken off past an allow lying between it and the "
     "grouped pair (BLK2b1)", GROUPED,
     "            if kept:                              # the pair stays whole: half taken off reads as a "
     "disappearance\n",
     '            if kept and not any(x.get("kind") == "before_allow" for x in kept):\n'),
    ("M2517", "a lift writes the NIC's side from the wrong one: the deny's destination becomes the attackers "
     "(BLK2b1)", GROUPED,
     '            nic_side = _prefixes(r, "destination" if direction == "Inbound" else "source") or ("*",)\n',
     '            nic_side = _prefixes(r, "source" if direction == "Inbound" else "destination") or ("*",)\n'),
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
]

TESTS = {
    "M2500": f"{_T}::test_a_third_partys_address_on_azure_is_not_taken_in_and_is_said",
    "M2501": f"{_T}::test_an_address_being_placed_stays_in_the_next_list",
    "M2502": f"{_T}::test_an_address_whose_lift_did_not_end_stays_in_the_list",
    "M2503": f"{_T}::test_each_member_passes_the_forms_guard_the_protection_judges_only_the_address_added",
    "M2504": f"{_T}::test_each_member_passes_the_forms_guard_the_protection_judges_only_the_address_added",
    "M2505": f"{_T}::test_a_lift_writes_the_list_again_without_the_address",
    "M2506": f"{_T}::test_the_last_address_out_deletes_the_pair_never_an_empty_list",
    "M2507": f"{_T}::test_the_shadow_is_judged_for_the_address_added",
    "M2508": f"{_T}::test_the_numbers_go_by_one",
    "M2509": f"{_T}::test_past_999_refused_and_said_nothing_written",
    "M2510": f"{_T}::test_the_sweep_reads_a_grouped_rules_content_never_its_name_only",
    "M2511": f"{_T}::test_blk1_counts_each_address_of_a_grouped_pair_as_its_own",
    "M2512": f"{_T}::test_blk1_counts_each_address_of_a_grouped_pair_as_its_own",
    "M2513": f"{_T}::test_the_intention_is_written_before_the_first_put",
    "M2514": f"{_T}::test_a_put_refused_before_it_lands_is_never_confirmed_by_the_rules_name",
    "M2515": f"{_T}::test_a_put_that_landed_then_raised_is_confirmed_by_its_content",
    "M2516": f"{_T}::test_the_pair_per_address_stays_when_an_allow_lies_between",
    "M2517": f"{_T}::test_a_lift_writes_the_list_again_without_the_address",
    "M2518": f"{_T}::test_the_nic_side_is_its_address_even_on_its_own_nsg",
    "M2519": f"{_T}::test_the_protection_judges_the_address_added_whoever_calls",
}
