"""DET1b (#1537): the measure of reliable detection, against the cases the cross review found it could say
`reliable` wrongly. Each mutant takes a guard of DET1b back: the scope not known taken for the scope asked —
a discovery read partly, a VM asked for and absent (M9306) —, a discovery's bad entries left unsaid (M9307), a
workspace's freshness lent to another (M9308), a VM excluded from every rule said off before blind (M9309), a
target the rule poller holds with a trailing « / » taken for one it routes to (M9310), the instance view read
by an id with a trailing « / » (M9311), a rule by address with no address the map routes to the VM taken for
one that reaches it (M9312), the address map not read or unreadable taken for read (M9313), a rule replaced
under its name taking the old one's state (M9314), a power read that does not answer taken for a VM stopped
(M9315). M9306–M9315, measured by tests/unit/test_detection_reliability_review.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
DR = "glorfindel/detection_reliability.py"

_T = "tests/unit/test_detection_reliability_review.py::"

MUTANTS = [
    ("M9306", "a discovery read partly, or a VM asked for and absent, leaves the measure reliable (DET1b)", DR,
     "    if scope and verdict == RELIABLE:", "    if False:"),
    ("M9307", "a discovery entry that does not read skipped unsaid: a part taken for the whole (DET1b)",
     "glorfindel/discovery.py",
     '    return assets, (f"{bad} of {len(items)} entries unreadable" if bad else "")',
     '    return assets, ""'),
    ("M9308", "a rule's workspace table fed by another workspace's read (DET1b, LOGF1)", DR,
     '    e = freshness["reads"].get(f"{workspace}|{table}")\n'
     '    if not isinstance(e, dict) or e.get("workspace") != workspace or e.get("table") != table:',
     '    e = next((v for v in freshness["reads"].values() if isinstance(v, dict) and v.get("table") == table),'
     ' None)\n    if not isinstance(e, dict):'),
    ("M9309", "a VM no rule watches, read stopped, said off before blind (DET1b, choice 5)", DR,
     "    stale = beat is not None and now - beat > OFF_AFTER_S\n",
     "    stale = beat is not None and now - beat > OFF_AFTER_S\n"
     "    if stale:\n        return without_heartbeat(vm, now - beat, power)\n"),
    ("M9310", "a VM the rule poller holds by another id than its lines carry taken for one it routes to (DET1b)",
     DR, '        if att.attribute({"_ResourceId": own_id(vm["resource_id"])})[1] is not None:',
     "        if True:"),
    ("M9311", "the instance view read by the id as written, a trailing « / » and all (DET1b)", DR,
     '        def work(resource_id=own_id(vm["resource_id"]), box=box) -> None:',
     '        def work(resource_id=vm["resource_id"], box=box) -> None:'),
    ("M9312", "a rule by address with no address of the map routed to the VM taken for one that reaches it "
     "(DET1b, L21)", DR,
     '    if any(att.attribute({"CallerIpAddress": ip})[1] is not None for ip in owners_map if isinstance(ip, str)):',
     "    if True:"),
    ("M9313", "the address map not read, or unreadable, taken for one read: the rule by address reaches no VM "
     "but is said to (DET1b)", DR,
     '    if not isinstance(owners, dict) or owners.get("error") or not isinstance(owners_map, dict):',
     "    if False:"),
    ("M9314", "a rule replaced under its name takes the state of the one that ran before (DET1b)", DR,
     '    if st.get("ran") != ran_fingerprint(rule):', "    if False:"),
    ("M9315", "a power read that does not answer taken for a VM stopped (DET1b)", DR,
     '            out[rid] = {"state": None, "error": f"no response within {timeout_s:g} s"}',
     '            out[rid] = {"state": "stopped", "error": None}'),
]

TESTS = {
    "M9306": f"{_T}test_a_discovery_read_partly_is_said_and_never_measures_reliable "
             f"{_T}test_a_vm_asked_for_and_absent_makes_the_measure_unknown_at_best",
    "M9307": f"{_T}test_a_discovery_read_partly_is_said_and_never_measures_reliable",
    "M9308": f"{_T}test_a_workspace_s_freshness_is_never_lent_to_another",
    "M9309": f"{_T}test_a_vm_excluded_from_every_rule_and_read_stopped_is_blind",
    "M9310": f"{_T}test_a_target_with_a_trailing_slash_is_blind_as_the_rule_poller_routes_it",
    "M9311": f"{_T}test_the_instance_view_is_read_by_the_vm_s_own_id",
    "M9312": f"{_T}test_a_rule_by_address_needs_an_address_the_poller_s_map_routes_to_the_vm",
    "M9313": f"{_T}test_a_rule_by_address_needs_an_address_the_poller_s_map_routes_to_the_vm",
    "M9314": f"{_T}test_a_rule_s_state_is_the_state_of_the_query_and_workspace_that_ran",
    "M9315": f"{_T}test_a_power_read_that_does_not_answer_makes_the_measure_unknown",
}
