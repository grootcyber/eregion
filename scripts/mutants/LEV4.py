"""LEV4 (#690): the probation — the ports rule (a deny of 22, 3389, 5985, 5986 from the Internet, after every
narrow allow and before the first wide one, its placements written before it and read as Glorfindel's own), the
reisolation by the code at the first signal in the guest (never the model, never a memory), the probation
suspended by a reisolation and never ended by its clock then, its end that takes the rule off and reads it gone,
the reassertion once outside human_only, the heightened watch of the RulePoller, the reinfection whose restore
goes back before the original incident; r1: two NSGs read as one chain, decide's gates on the reisolation, the
rule displaced said and never moved, a held lift that goes back to suspended; r2: the card itself read again
(its addresses, its NSGs, a card added); r3: a deny from a service tag never closes the whole internet; r4: a
deny closes a port to the whole internet only when each of its fields is certain (no application group, no tag
but VirtualNetwork as its destination, every source port); r5: VirtualNetwork holds the card's private address,
a held lift says the allow it can't read. M5961–M5980, M9588–M9590, M9396–M9397, M9591–M9601, measured by
tests/unit/test_probation_decision.py, test_probation_ports.py, test_probation_end.py, test_rule_probation.py,
test_lift.py and test_invariants_probation.py (LV2, LV4–LV9)."""
DECISION = "glorfindel/probation_decision.py"
STATE = "glorfindel/probation.py"
PORTS = "glorfindel/providers/azure/probation_ports.py"
ADDR = "glorfindel/providers/azure/nsg_addresses.py"   # ISO4b: `_whole_internet` moved there
RULE = "glorfindel/providers/azure/probation_rule.py"
ACTIVITY = "glorfindel/providers/azure/activity.py"
SWEEP = "glorfindel/providers/azure/sweep.py"
REASSERT = "glorfindel/reassert_probation.py"
RULES = "glorfindel/rule_probation.py"
PLAN = "glorfindel/restore_plan.py"
AGENT = "glorfindel/agent.py"
_D = "tests/unit/test_probation_decision.py"
_P = "tests/unit/test_probation_ports.py"
_E = "tests/unit/test_probation_end.py"
_R = "tests/unit/test_rule_probation.py"
_L = "tests/unit/test_lift.py"
_M = "tests/unit/test_invariants_probation.py"

MUTANTS = [
    ("M5961", "a VM in probation decided like any other: the model reads its signal, a reinfection waits for a "
     "draw (LEV4, §6.3)", DECISION, "    state = probation.in_probation(rid)\n", "    state = None\n"),
    ("M5962", "a late detection of the original incident, dated before the restore, reisolates the VM just "
     "restored (LEV4, §6.3)", DECISION, "    elif at is not None and since is not None and at < since:\n",
     "    elif False:\n"),
    ("M5963", "the threshold the later of the job's end and the restored disk's creation: a persistence at boot "
     "under the quarantine read as late (LEV4, §6.3)", DECISION,
     "    return min(found) if found else None\n", "    return max(found) if found else None\n"),
    ("M5964", "a change of the control plane during the probation reisolates alone (LEV4, Q13)", DECISION,
     "    elif a._is_control_plane(signal):\n", "    elif False:\n"),
    ("M5965", "a VM marked assets.probation_card reisolated alone in non_disruptive (LEV4, §6.3)", DECISION,     # POL1 (r1): the mode missing keeps the card
     '    elif (not d["escalate"] or d.get("held_by") == MISSING) and d["action"] == "isolate_vm" and card_only(asset):\n',
     "    elif False:\n"),
    ("M5966", "the VM's mode ignored by the probation: a human_only VM reisolated by the code (LEV4, §6.3)", "glorfindel/guards.py",     # POL1: _p(MODEL, BUDGET) on the entry « mode »
     '_p(MODEL, PROBATION, BUDGET), out="mode_hold"),\n',
     '_p(MODEL, BUDGET), out="mode_hold"),\n'),
    ("M5967", "the attribution guard skipped: an unattributed detection isolates the anchor VM (LEV4, §6.3)", "glorfindel/guards.py",     # POL1: _p(MODEL, BUDGET) on the entry « attribution »
     '_p(MODEL, PROBATION, BUDGET), "attribution"),\n',
     '_p(MODEL, BUDGET), "attribution"),\n'),
    ("M5968", "a reisolation that leaves the probation active: its clock ends it, its rule read on a VM in "
     "quarantine (LEV4, §6.5)", DECISION,
     '        probation.suspend(rid, state.get("explanation") or "isolated during the probation")\n',
     "        pass\n"),
    ("M5969", "a cycle the probation decided stored in memory: the model's next draw reads a decision it never "
     "made (LEV4, §6.3)", AGENT,
     '        if not (_is_control_plane(signal) or _is_identity(signal) or state.get("decided_by") == "probation"):\n',
     "        if not (_is_control_plane(signal) or _is_identity(signal)):\n"),
    ("M5970", "a VM isolated again by another path still read in probation: its signals decided by the probation "
     "(LEV4, §6.5)", STATE, "    return None if reisolated(resource_id, state) else state\n",
     "    return state\n"),
    ("M5971", "a VM isolated again by another path ended by its probation's clock (LEV4, §6.5)", STATE,
     '                and not reisolated(str(s.get("resource_id") or ""), s))]\n', "                and True)]\n"),
    ("M5972", "an end whose removal failed clears the state: the rule left named nowhere (LEV4, LV5)", STATE,
     "    if failed:\n        return {\"status\": \"partial\"",
     "    if False:\n        return {\"status\": \"partial\""),
    ("M5973", "the narrow allows of the customer ignored: the deny placed above one cuts what was opened on "
     "purpose (LEV4, Q10, LV8)", PORTS, "                        lo = max(lo, r.priority)\n",
     "                        pass\n"),
    ("M5974", "a wide allow read as narrow at any prefix: a /8 of the Internet kept open as the customer's (LEV4, "
     "Q10)", PORTS, "    return net.prefixlen >= (NARROW_V4 if net.version == 4 else NARROW_V6)\n",
     "    return True\n"),
    ("M5975", "the probation's placements left out of what AL1 reads as Glorfindel's own: its write of the rule a "
     "detection (LEV4, §7.3)", ACTIVITY, "    return _targets_of(states + _probation_states(), blocks)\n",
     "    return _targets_of(states, blocks)\n"),
    ("M5976", "the rule put back at every pass: a fight with the customer's Terraform (LEV4, L5)", REASSERT,
     '    if _mode(autonomy, _vm(rid), rid) != "human_only" and put_back < 1:\n',
     '    if _mode(autonomy, _vm(rid), rid) != "human_only":\n'),
    ("M5977", "the rule put back on a human_only VM (LEV4, L5)", REASSERT,
     '    if _mode(autonomy, _vm(rid), rid) != "human_only" and put_back < 1:\n', "    if put_back < 1:\n"),
    ("M5978", "a rule `assets: [probation]` run on every VM: the noisy rule of the probation everywhere (LEV4, "
     "§6.2)", RULES,
     '        return list(targets) if unread else [t for t in targets if t[0].rstrip("/").lower() in live]\n',
     "        return list(targets)\n"),
    ("M5979", "the restore after a reinfection takes a point after the original incident (LEV4, §6.5)", PLAN,
     "    if origin[0] is not None:\n        found.append(origin)\n",
     "    if False:\n        found.append(origin)\n"),
    ("M5980", "`glorfindel reset` takes off the rule of a live probation: the ports open again in its 24 h "
     "(LEV4, §7.3)", SWEEP,
     "                    if live_probation is not None and name.lower() not in live_probation and name.lower() == \\\n",
     "                    if live_probation is not None and name.lower() == \\\n"),
    ("M9588", "two NSGs read apart: a wide allow on the subnet cuts the narrow source the NIC admits, the deny "
     "placed above it (LEV4 r1, Q10)", PORTS,
     '                    if access == "allow" and not named and source_kind(r)[0] == "wide":\n',
     '                    if access == "allow" and source_kind(r)[0] == "wide":\n'),
    ("M9589", "a reisolation by the code without the corroboration of its signal: a line the VM writes isolates "
     "it (LEV4 r1, SEC-A3b)", "glorfindel/guards.py",     # POL1: _p(MODEL) on the entry « corroboration »
     '_p(MODEL, PROBATION), "corroboration"),\n',
     '_p(MODEL), "corroboration"),\n'),
    ("M9590", "the breaker of the fleet skipped by the probation: reisolations past the fleet's ceiling "
     "(LEV4 r1, DJA1)", "glorfindel/guards.py",     # POL1: _p(MODEL) on the entry « breaker »
     '_p(MODEL, PROBATION), "breaker", out="breaker"),\n',
     '_p(MODEL), "breaker", out="breaker"),\n'),
    ("M9396", "the probation's rule read present wherever it stands: a wide allow added before it opens the "
     "ports again, never said (LEV4 r1, §7.3)", RULE,
     '        return "unknown" if "unknown" in states else self._probation_precedence(resource_id, placements)\n',
     '        return "unknown" if "unknown" in states else "present"\n'),
    ("M9397", "a lift held after a reisolation leaves the probation pending: read as live, its clock ends it with "
     "the VM in quarantine (LEV4 r1)", STATE,
     '        if placements(state) or state.get("reisolations"):\n', "        if False:\n"),
    ("M9591", "the card's addresses never compared to the rule's: a card whose address changed leaves the ports "
     "open from the Internet, the rule read present (LEV4 r2, §7.3)", RULE,
     '            if _addresses(p.get("ips")) != _addresses(ips):\n', "            if False:\n"),
    ("M9592", "a card with no rule of the probation never read: a card added since, the Internet reaches it, "
     "the rule read present (LEV4 r2, §7.3)", RULE,
     '            if plan_nic([(f"{a}/{b}", r) for (a, b), r in zip(chain, reads)], ips, name)["needed"]:\n',
     "            if False:\n"),
    ("M9593", "the rule's NSG never checked on the card's way: a card moved to another subnet leaves it on an NSG "
     "that no longer carries it, read present (LEV4 r2, §7.3)", RULE,
     '            if (p["nsg_rg"].lower(), p["nsg_name"].lower()) not in on_way:\n', "            if False:\n"),
    ("M9594", "a deny from a service tag read as closing the port to the whole internet: a deny from Storage "
     "before SSH open to all, the rule not needed, the internet on 22 (LEV4 r3, ISO4)", PORTS,
     "    return any(_whole_internet(v, ip) for v in _sources(rule))\n",
     "    return any(_prefix_open_to_internet(v) for v in _sources(rule))\n"),
    ("M9595", "the rule read back as written whatever public source it carries: rewritten from a service tag, "
     "it closes that tag's ranges only, read present (LEV4 r3)", PORTS,
     '            or [v.strip().lower() for v in _sources(mine)] != ["internet"]\n',
     "            or not any(_prefix_open_to_internet(v) for v in _sources(mine))\n"),
    ("M9596", "a deny from the other family's whole range read as closing: ::/0 before SSH open to all, an "
     "IPv4 card's port read closed, the rule not needed (LEV4 r3)", ADDR,
     "        return family is not None and ipaddress.ip_address(ip).version == family\n",
     "        return family is not None\n"),
    ("M9597", "a deny from an application group read as closing the port to the whole internet: the jump host's "
     "deny of SSH before SSH open to all, the rule not needed, the internet on 22 (LEV4 r4)", PORTS,
     "        return False                                  # its members only, never the whole internet\n",
     "        return True\n"),
    ("M9598", "a deny to an application group read as aimed at the card: everyone's deny of SSH to the db tier, "
     "the card in none, read closed — the rule not needed, a narrow allow after it cut by the floor (LEV4 r4)",
     ADDR, "        return False                                  # a group: the card may be outside it\n",
     "        return True\n"),
    ("M9599", "a deny's source ports never read: a deny from 1024-65535 only read as closing the port, the "
     "internet's other source ports reach it, the rule not needed (LEV4 r4)", PORTS,
     "        return False                                  # from some source ports only: the others get through\n",
     "        pass\n"),
    ("M9600", "the VirtualNetwork tag read as not holding the card's private address: a deny of SSH from all to it "
     "read open, a rule more; the office's allow to it passed by the floor, the lift held behind the SSH open "
     "to all (LEV4 r5)", ADDR,
     '    if low in ("*", "any", "virtualnetwork"):\n', '    if low in ("*", "any"):\n'),
    ("M9601", "a lift held behind an allow the floor can't read for certain says « a wide allow comes before a "
     "narrow one » — the wide one comes after (LEV4 r5)", PORTS,
     "        if lo == hi and unsure is not None and unsure < hi:\n", "        if False:\n"),
]
TESTS = {
    "M5961": f"{_D}::test_a_detection_on_a_vm_in_probation_is_reisolated_by_the_code_never_the_model",
    "M5962": f"{_D}::test_a_late_detection_of_the_original_incident_does_not_reisolate",
    "M5963": f"{_D}::test_the_restored_os_disk_earlier_than_the_job_end_counts_from_its_creation",
    "M5964": f"{_D}::test_a_control_plane_detection_on_the_vm_is_always_a_card",
    "M5965": f"{_D}::test_a_vm_marked_probation_card_is_a_card_even_in_non_disruptive",
    "M5966": f"{_D}::test_human_only_is_a_card_probation_signal_approvable_in_one_click",
    "M5967": f"{_D}::test_an_unattributed_detection_never_isolates_the_anchor",
    "M5968": f"{_D}::test_the_graph_reisolates_suspends_and_stores_no_cycle",
    "M5969": f"{_D}::test_the_graph_reisolates_suspends_and_stores_no_cycle",
    "M5970": f"{_D}::test_an_isolation_after_the_probation_began_reads_as_suspended",
    "M5971": f"{_E}::test_a_vm_isolated_again_by_another_path_is_read_suspended_and_never_ended_by_its_clock",
    "M5972": f"{_E}::test_a_failed_removal_keeps_the_state_ending_and_the_next_pass_tries_again "
             f"{_P}::test_an_end_whose_removal_fails_keeps_the_state_ending",
    "M5973": f"{_P} {_M}",
    "M5974": f"{_P}::test_a_public_prefix_wider_than_q10s_bound_is_the_internets_and_gets_closed",
    "M5975": f"{_P}::test_its_writes_are_glorfindels_own_for_al1",
    "M5976": f"{_P}::test_a_rule_gone_is_put_back_once_outside_human_only_then_only_said",
    "M5977": f"{_P}::test_in_human_only_a_rule_gone_is_said_once_never_put_back",
    "M5978": f"{_R}::test_a_probation_rule_runs_only_on_the_vms_in_probation_and_says_so",
    "M5979": f"{_L}::test_the_restore_after_a_reinfection_goes_back_before_the_original_incident",
    "M5980": f"{_P}::test_the_reset_keeps_a_live_probations_rule_and_takes_off_a_stale_one",
    "M9588": f"{_P}::test_a_narrow_allow_on_the_subnet_is_never_cut_by_a_rule_on_the_nic "
             f"{_P}::test_a_narrow_allow_on_the_nic_behind_a_wide_one_on_the_subnet_holds_the_lift",
    "M9589": f"{_D}::test_a_reisolation_without_its_proof_is_held_by_the_corroboration",
    "M9590": f"{_D}::test_the_breaker_of_the_fleet_holds_a_reisolation_past_five",
    "M9396": f"{_P}::test_a_rule_whose_precedence_moved_is_said_once_never_moved",
    "M9397": f"{_P}::test_a_held_lift_after_a_reisolation_goes_back_to_suspended_never_left_pending",
    "M9591": f"{_P}::test_a_card_whose_address_changed_is_displaced_never_present "
             f"{_P}::test_a_card_given_a_second_address_is_displaced "
             f"{_M}::test_the_machine_reaches_a_card_moved_in_probation",
    "M9592": f"{_P}::test_a_card_added_open_to_the_internet_is_displaced "
             f"{_M}::test_the_machine_reaches_a_card_moved_in_probation",
    "M9593": f"{_P}::test_a_card_moved_to_another_subnet_is_displaced "
             f"{_M}::test_the_machine_reaches_a_card_moved_in_probation",
    "M9594": f"{_P}::test_a_deny_from_a_tag_or_a_part_of_the_internet_before_a_wide_allow_still_needs_the_rule "
             f"{_P}::test_a_tag_deny_on_the_subnet_never_hides_a_wide_allow_added_before_the_rule "
             f"{_M}::test_the_machine_reaches_a_tag_deny",
    "M9595": f"{_P}::test_our_rule_rewritten_from_a_tag_is_never_read_as_written",
    "M9596": f"{_P}::test_a_deny_from_a_tag_or_a_part_of_the_internet_before_a_wide_allow_still_needs_the_rule",
    "M9597": f"{_P}::test_a_deny_that_names_an_application_group_never_closes_the_port_for_all[from-a-group] "
             f"{_P}::test_a_group_deny_on_the_subnet_never_hides_a_wide_allow_added_before_the_rule[from-a-group] "
             f"{_M}::test_the_machine_reaches_a_tag_deny",
    "M9598": f"{_P}::test_a_deny_that_names_an_application_group_never_closes_the_port_for_all[to-a-group] "
             f"{_P}::test_a_deny_to_an_application_group_never_hides_a_narrow_allow_from_the_floor "
             f"{_P}::test_a_group_deny_on_the_subnet_never_hides_a_wide_allow_added_before_the_rule[to-a-group] "
             f"{_P}::test_our_rule_rewritten_to_an_application_group_is_never_read_as_written "
             f"{_M}::test_the_machine_reaches_a_tag_deny",
    "M9599": f"{_P}::test_a_deny_with_a_field_not_certain_never_closes_the_port_for_all "
             f"{_P}::test_our_rule_rewritten_with_a_field_not_certain_is_never_read_as_written",
    "M9600": f"{_P}::test_a_deny_with_every_field_certain_closes_the_port_and_needs_no_rule "
             f"{_P}::test_an_office_allow_to_the_vnet_stops_the_floor_and_keeps_its_ssh "
             f"{_P}::test_a_deny_to_the_vnet_closes_ssh_and_the_rule_closes_rdp",
    "M9601": f"{_P}::test_an_office_allow_to_a_group_the_card_is_in_holds_and_says_why",
}
