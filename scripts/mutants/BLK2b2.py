"""BLK2b2 (#1822): the grouped pair's guards and its reprises, behind its switch, off — Jonathan's decisions of
07/12 (docs/design/blocage-groupe.md §16): a pair someone turned into an allow never written over by an addition,
the address under the second name, alone (BLK2-Q2); an address with no entry kept and said on its card (BLK2-Q3);
on a host with no live watch, an address unknown here refuses the grouped gesture (BLK2-Q5); a member whose deny is
gone judged again, refused and abandoned (BLK2-Q6); the pair's right is the pair's (§4); a NIC now another VM's
never written; a lift never rewrites a half alone; the sweep keeps the pair's other addresses.

M2573–M2575, M2589, M2590, M2593, M2594 (the range of §14; the others pass to BLK2b4, M2592 to BLK2b3), M5566 to M5569;
r1 of its review: M5533 (a human lift that failed is never undone by the reprise of a placement cut off, BLK2-Q2),
M5587 (`glorfindel respond` marked as the CLI's gestures, BLK2-Q5), M5599 (the lift judges the members again, BLK2-Q6).
Measured by tests/unit/test_grouped_guards.py."""
GROUPED = "glorfindel/providers/azure/grouped_block.py"
GUARDS = "glorfindel/providers/azure/grouped_guards.py"
LIFT = "glorfindel/providers/azure/grouped_lift.py"
REASSERT = "glorfindel/reassert.py"
SWEEP = "glorfindel/providers/azure/sweep.py"
CLI = "glorfindel/cli.py"
_G = "tests/unit/test_grouped_guards.py"

MUTANTS = [
    ("M2573", "the access of a grouped pair never read: a pair someone turned into an allow written over by an "
     "addition — every address of it blocked again behind the customer's back (BLK2-Q2, BLK2b2)", GUARDS,
     '                and _enum_text(getattr(r, "access", "")) != "deny"]\n',
     "                ]\n"),
    ("M2574", "an address read in the pair with no entry, kept by the guards, not written: taken off by another "
     "address's block (BLK2-Q3, BLK2b2)", GROUPED,
     "        members = sorted(set(members) | set(kept))\n",
     "        members = sorted(set(members))\n"),
    ("M2575", "no read of the pair before an addition on a host with no live watch: the watch's addresses, "
     "unknown here, kept in silence and the grouped gesture written from two states (BLK2-Q5, BLK2b2)", GROUPED,
     "        self._away_check(targets, ip, vm_name, resource_id, said)     # BLK2-Q5: before any write\n",
     ""),
    ("M2589", "the pair's right per address: another address of a grouped pair put back once already, the pair "
     "rewritten again by the reassertion (§4, BLK2b2)", REASSERT,
     "    autonomy = None if spent else autonomy        # spent: said as in human_only, never written again\n",
     "    autonomy = autonomy\n"),
    ("M2590", "the lift of a grouped pair whose NIC is now another VM's: the list rewritten, that VM's addresses "
     "taken off (§16, BLK2b2)", LIFT,
     '        if elsewhere := self._nic_elsewhere(p.get("nic_id", ""), resource_id, f"{rg}/{nsg}/{base}"):\n',
     '        if elsewhere := False:\n'),
    ("M2593", "a member whose deny is gone written again without the guard at the write: an address protected "
     "since blocked again by another address's block (BLK2-Q6, BLK2b2)", GROUPED,
     "        members = self._rejudge(members, on_azure, ip, key, vm_name, resource_id, said)   # BLK2-Q6\n",
     ""),
    ("M2594", "the sweep's rewrite of a grouped pair without its other addresses: the lift of one address by its "
     "content takes the whole pair off (BLK2-Q3, BLK2b2)", LIFT,
     "                name, rest = _rule_name(r), sorted(listed(r) - {host})\n",
     "                name, rest = _rule_name(r), []\n"),
    ("M5566", "a lift writing the half of a grouped pair whose other half is missing: the pair left one-sided, "
     "said as lifted (BLK2b2)", LIFT,
     "        if sum(rules[n] is None for n in names) == 1:   # a half alone: nothing rewritten, as the sweep "
     "(BLK2b2)\n",
     "        if False:\n"),
    ("M5567", "a reset reading another NIC's grouped pair as a perimeter block: marked seen, its own NIC's pass "
     "skips it, the pair left on Azure behind a reset said swept (BLK2b2)", SWEEP,
     '                elif prefix is None and name.startswith("glorfindel-block-") and not is_grouped_name(name):\n',
     '                elif prefix is None and name.startswith("glorfindel-block-"):\n'),
    ("M5568", "a half alone that holds only the lifted address kept by its lift: a crash between the halves of a "
     "first block leaves it on Azure for ever, the address cut one way behind an unblock (BLK2b2)", LIFT,
     "            if listed(rules[alone]) <= {_host(ip)}:     # `ip` all of it (a crash between the halves): deleted\n",
     "            if False:\n"),
    ("M5569", "the same half alone kept by the unblock's sweep, its state lost: never taken off (BLK2b2)", LIFT,
     "            if len(halves) < 2 and set().union(*map(listed, halves.values())) <= {host}:\n",
     "            if False:\n"),
    ("M5533", "a placement cut off finished by the reassertion over a human lift that failed or still runs: the "
     "address being lifted blocked again by an automatic reprise (BLK2-Q2, r1 of BLK2b2)", REASSERT,
     '    if b.get("placing_at") and not (b.get("unblock_failed") or b.get("unblocking_at")) and resume_placing(\n',
     '    if b.get("placing_at") and resume_placing(\n'),
    ("M5587", "`glorfindel respond` builds its connector unmarked: on a host with no live watch it writes a grouped "
     "pair from its own state, the watch's addresses taken off without AwayFromTheWatch (BLK2-Q5, r1 of BLK2b2)", CLI,
     "    agent = GlorfindelAgent(dry_run=dry_run, model=model, memory_path=memory_path, "
     "connector=connector_here(dry_run))\n",
     "    agent = GlorfindelAgent(dry_run=dry_run, model=model, memory_path=memory_path)\n"),
    ("M5599", "the lift of one address writes the pair's other members unjudged: one whose deny was gone and whose "
     "address is protected since blocked again by another address's lift (BLK2-Q6, r1 of BLK2b2)", LIFT,
     '        members = self._rejudge(members, read, ip, key, resource_id.rstrip("/").rsplit("/", 1)[-1], '
     'resource_id,\n'
     "                                said if said is not None else {})\n",
     ""),
]

TESTS = {
    "M2573": f"{_G}::test_a_turned_pair_is_passed_over_the_address_goes_under_the_second_name_alone",
    "M2574": f"{_G}::test_an_address_with_no_entry_is_kept_in_both_rules_and_said_on_one_card",
    "M2575": f"{_G}::test_away_an_address_unknown_here_refuses_the_grouped_block",
    "M2589": f"{_G}::test_the_pairs_right_is_spent_by_another_address[spent]",
    "M2590": f"{_G}::test_the_lift_never_writes_a_pair_whose_nic_is_another_vms_now",
    "M2593": f"{_G}::test_a_member_whose_deny_is_gone_and_now_refused_is_abandoned_with_its_card",
    "M2594": f"{_G}::test_the_sweep_keeps_the_pairs_other_addresses",
    "M5566": f"{_G}::test_a_lift_never_rewrites_a_half_alone",
    "M5567": f"{_G}::test_the_reset_never_takes_another_nics_grouped_pair_for_a_perimeter_block",
    "M5568": f"{_G}::test_a_half_alone_that_holds_only_the_address_is_deleted_by_its_lift",
    "M5569": f"{_G}::test_the_sweep_deletes_a_half_alone_that_holds_only_the_address",
    "M5533": f"{_G}::test_a_failed_lift_is_never_undone_by_the_reprise_of_a_cut_placement",
    "M5587": f"{_G}::test_respond_marks_its_connector_as_the_cli_gestures",
    "M5599": f"{_G}::test_the_lift_judges_the_members_again_before_it_writes",
}
