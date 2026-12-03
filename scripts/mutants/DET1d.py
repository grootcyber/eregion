"""DET1d (#1561): the measure computes whether a rule covers a VM as the rule poller routes its lines — the
control plane's too, each discovery entry of a VM, both ways of a rule with two keys —, and a VM read stopped
whose covering rules poll nothing is blind (the maintainer's decision of 03/12, « Aveugle, les 4 cas »). Each
mutant takes a guard of DET1d back: the control plane's columns taken for a VM's id whatever its query keeps
(M9436), its routing not asked (M9437), a VM measured on its first discovery entry only (M9438), a rule with two
keys tried by its id alone (M9439), a rule that polls nothing taken for one that covers (M9440), a rule whose
state is not told taken for one told to poll (M9441). M9436–M9441, measured by
tests/unit/test_detection_reliability_coverage.py.

The second round (the Opus review, Codex's cross review): a key in brackets read as an unknown name (M9462), a
storage line tried by the VM's id (M9463), a resource key the query writes taken for Azure's (M9464), a VM
discovered twice said off (M9465), `--vm` by a VM's first name only (M9466). M9462–M9466, measured by
tests/unit/test_detection_reliability_shapes.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
DR = "glorfindel/detection_reliability.py"
RR = "eregion_core/rule_routing.py"

_T = "tests/unit/test_detection_reliability_coverage.py::"
_S = "tests/unit/test_detection_reliability_shapes.py::"

MUTANTS = [
    ("M9436", "a control rule's lines taken to name a VM whatever its query keeps (DET1d)", DR,
     '    return carried_columns(rule.query or "")', '    return frozenset({"_ResourceId"})'),
    ("M9437", "a control rule's routing to the VM not asked: it covers by default (DET1d)", DR,
     '    if not keys:\n        return "", ""\n',
     '    if not keys or plane(rule) != "data":\n        return "", ""\n'),
    ("M9438", "a VM discovered twice measured on its first entry only (DET1d)", DR,
     "    held = [e for e in entries(vm) if holds(rule, vm, e)]",
     "    held = [e for e in entries(vm)[:1] if holds(rule, vm, e)]"),
    ("M9439", "a rule with two keys tried by its id alone, its address never (DET1d)", DR,
     '    if "CallerIpAddress" not in keys:', '    if not_by_id or "CallerIpAddress" not in keys:'),
    ("M9440", "a VM read stopped whose covering rules poll nothing said off (DET1d, « Aveugle, les 4 cas »)", DR,
     ' and c.get("routed") != "no" \\\n        and c.get("working") not in NOT_POLLING\n',
     ' and c.get("routed") != "no"\n'),
    ("M9441", "a VM read stopped whose rule's state is not told said off (DET1d)", DR,
     '        told = [c for c in covering if c.get("routed") != "unknown" and c.get("working") != UNMATCHED]',
     '        told = [c for c in covering if c.get("routed") != "unknown"]'),
    ("M9462", "a key in brackets read as an unknown name, never the bare one (DET1d)", RR,
     "        lambda m: strings[int(m.group(1))] if _IDENT.match(strings[int(m.group(1))]) else m.group(0), text)",
     "        lambda m: m.group(0), text)"),
    ("M9463", "a storage line tried by the VM's id, its `_ResourceId` the storage account's (DET1d)", DR,
     '    return plane(rule) == "data" and table_and_by(rule)[0] in STORAGE_TABLES',
     "    return False"),
    ("M9464", "a resource key the query writes taken for the one Azure wrote, while it stays (DET1d)", RR,
     "    if written & set(RESOURCE_COLUMNS):", "    if written & set(RESOURCE_COLUMNS) - have:"),
    ("M9465", "a VM discovered twice said off, only reliable guarded (DET1d)", DR,
     '        if vm.get("aliases") and vm["verdict"] in (RELIABLE, OFF):',
     '        if vm.get("aliases") and vm["verdict"] == RELIABLE:'),
    ("M9466", "`--vm` matches a VM by its first discovery name only (DET1d)", DR,
     '        return [v for v in out if wanted & {e["name"].lower() for e in entries(v)}], instances, missing',
     '        return [v for v in out if v["name"].lower() in wanted], instances, missing'),
]

TESTS = {
    "M9436": f"{_T}test_a_control_rule_whose_lines_name_no_vm_covers_none_end_to_end "
             f"{_T}test_a_control_rule_whose_text_does_not_tell_its_columns_is_unknown_never_off",
    "M9437": f"{_T}test_a_control_line_naming_a_vm_discovered_with_a_slash_reaches_none_and_the_vm_is_blind",
    "M9438": f"{_T}test_one_vm_discovered_twice_is_measured_on_each_entry "
             f"{_T}test_one_vm_discovered_twice_each_entry_keeps_its_own_exceptions",
    "M9439": f"{_T}test_a_data_rule_with_two_keys_routes_by_address_when_its_id_does_not",
    "M9440": f"{_T}test_a_stopped_vm_whose_rules_poll_nothing_is_blind",
    "M9441": f"{_T}test_a_stopped_vm_whose_rule_s_state_is_not_told_is_unknown_never_off",
    "M9462": f"{_S}test_a_key_in_brackets_dropped_or_renamed_carries_none_and_the_stopped_vm_is_blind "
             f"{_S}test_the_forms_of_a_control_query_are_read_or_not_told",
    "M9463": f"{_S}test_a_storage_rule_with_two_keys_never_routes_by_the_vm_s_id",
    "M9464": f"{_S}test_a_resource_key_written_is_not_told_never_carried",
    "M9465": f"{_S}test_a_stopped_vm_discovered_twice_is_unknown_never_off",
    "M9466": f"{_S}test_vm_asked_by_either_of_its_discovery_names_is_found",
}
