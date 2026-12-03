"""DET1b (#1537): the measure of reliable detection, against the cases the cross review found it could say
`reliable` wrongly. Each mutant takes a guard of DET1b back: the scope not known taken for the scope asked —
a discovery read partly, a VM asked for and absent (M9306) —, a discovery's bad entries left unsaid (M9307), a
workspace's freshness lent to another (M9308), a VM excluded from every rule said off before blind (M9309), a
target the rule poller holds with a trailing « / » taken for one it routes to (M9310), the instance view read
by an id with a trailing « / » (M9311), a rule by address with no address the map routes to the VM taken for
one that reaches it (M9312), the address map not read or unreadable taken for read (M9313), a rule replaced
under its name taking the old one's state (M9314), a power read that does not answer taken for a VM stopped
(M9315). After the second cross review: a rule retargeted under its name (M9336) or whose exceptions changed
(M9337) taking the old state, two discovery entries for one VM kept as one (M9338) and said reliable (M9339), a
dry run's pass taken for the watch's (M9340), a fingerprint that raises and keeps a failed pass's error unwritten
(M9341), a write path that keeps the `ran` before (M9342, M9343). M9306–M9315 and M9336–M9343, measured by
tests/unit/test_detection_reliability_review.py.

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
     # The map not read, or unreadable, read as an empty map (the second review: a verdict, never a TypeError).
     "    owners_map = owners_map if isinstance(owners_map, dict) else {}\n    if False:"),
    ("M9314", "a rule replaced under its name takes the state of the one that ran before (DET1b)", DR,
     '    if st.get("ran") != ran_fingerprint(rule, cfg):', "    if False:"),
    ("M9315", "a power read that does not answer taken for a VM stopped (DET1b)", DR,
     '            out[rid] = {"state": None, "error": f"no response within {timeout_s:g} s"}',
     '            out[rid] = {"state": "stopped", "error": None}'),
    # The second cross review (02/12): what ran, its targeting, its origin; the discovery's entries one VM joins.
    ("M9336", "a rule retargeted under its name (another VM's id, another backend) takes the old one's state "
     "(DET1b)", "glorfindel/detection_rules.py",
     '''             str(rule.monitoring_backend_name or "") if auto else "", "" if auto else str(rule.resource_id or ""),''',
     '''             "", "",'''),
    ("M9337", "an auto rule whose exceptions changed takes the state of the pass before (DET1b)",
     "glorfindel/detection_rules.py",
     "                   if e.excludes_rule(rule.name)) if auto else []",
     "                   if False) if auto else []"),
    ("M9338", "two discovery entries one VM's id joins kept as the last one, unsaid (DET1b)", DR,
     "        if key in vms:\n", "        if False:\n"),
    ("M9339", "a VM two discovery entries join said reliable (DET1b)", DR,
     '        if vm.get("aliases") and vm["verdict"] in (RELIABLE, OFF):', "        if False:"),
    ("M9340", "a dry run's pass taken for the watch's (DET1b)", "glorfindel/detection_rules.py",
     '        return ("dry_run:" if self._dry_run else "") + ran_fingerprint(rule, self._cfg)',
     "        return ran_fingerprint(rule, self._cfg)"),
    ("M9341", "a lone surrogate in a query makes the fingerprint raise: the failed pass's error never written "
     "(DET1b)", "glorfindel/detection_rules.py",
     'json.dumps(parts, ensure_ascii=True).encode("ascii")', 'json.dumps(parts, ensure_ascii=False).encode("utf-8")'),
    ("M9342", "a failed query's pass keeps the `ran` of the pass before (DET1b)", "glorfindel/detection_rules.py",
     '                st["last_poll"], st["last_error"] = now_iso, dedicated.poll_error(rule, exc)\n'
     '                st["ran"] = self._ran(rule)\n',
     '                st["last_poll"], st["last_error"] = now_iso, dedicated.poll_error(rule, exc)\n'),
    ("M9343", "a poll that raised keeps the `ran` of the pass before (DET1b)", "glorfindel/detection_rules.py",
     '                st["last_poll"], st["ran"] = datetime.now(timezone.utc).isoformat(), self._ran(rule)',
     '                st["last_poll"] = datetime.now(timezone.utc).isoformat()'),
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
    "M9336": f"{_T}test_a_rule_retargeted_under_its_name_is_unknown",
    "M9337": f"{_T}test_a_rule_retargeted_under_its_name_is_unknown",
    "M9338": f"{_T}test_two_discovery_entries_for_one_vm_refuse_reliable",
    "M9339": f"{_T}test_two_discovery_entries_for_one_vm_refuse_reliable",
    "M9340": f"{_T}test_a_dry_run_s_pass_is_never_the_watch_s",
    "M9341": f"{_T}test_the_fingerprint_never_raises_and_the_error_is_written",
    "M9342": f"{_T}test_the_watch_writes_what_ran_on_each_of_its_three_paths",
    "M9343": f"{_T}test_the_watch_writes_what_ran_on_each_of_its_three_paths",
}
