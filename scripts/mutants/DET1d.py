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

The third round: a `let` or a union read by its first table (M9472, M9473), an address the query writes (M9474), a
`let` named as the source (M9475), a control name in brackets (M9476). M9472–M9476, measured by
tests/unit/test_detection_reliability_sources.py.

The fourth round (the family closed the strict way: `routed: yes`, and so off, only on a text read whole): the
port taken off or the fill followed by a comparison (M9477, M9478), a complement filling with nothing said (M9479,
M9480, M9485), a `~~~` literal (M9481), a storage rule after a `let` of AzureActivity (M9482), a name in brackets
glued to its operator (M9483) or in a data rule (M9484). M9477–M9485 (M9486 not taken), measured by
tests/unit/test_detection_reliability_whole.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
DR = "glorfindel/detection_reliability.py"
RR = "eregion_core/rule_routing.py"

_T = "tests/unit/test_detection_reliability_coverage.py::"
_S = "tests/unit/test_detection_reliability_shapes.py::"
_O = "tests/unit/test_detection_reliability_sources.py::"
_W = "tests/unit/test_detection_reliability_whole.py::"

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
    ("M9462", "an address written in brackets read as an unknown name, never the bare one (DET1d)", RR,
     '" " + name if _IDENT.match(name) else m.group(0)]', "m.group(0)]"),
    ("M9463", "a storage line tried by the VM's id, its `_ResourceId` the storage account's (DET1d)", DR,
     "    return source_table(rule) in STORAGE_TABLES", "    return False"),
    ("M9464", "a resource key the query writes taken for the one Azure wrote, while it stays (DET1d)", RR,
     "    if written & set(RESOURCE_COLUMNS):", "    if written & set(RESOURCE_COLUMNS) - have:"),
    ("M9465", "a VM discovered twice said off, only reliable guarded (DET1d)", DR,
     '        if vm.get("aliases") and vm["verdict"] in (RELIABLE, OFF):',
     '        if vm.get("aliases") and vm["verdict"] == RELIABLE:'),
    ("M9466", "`--vm` matches a VM by its first discovery name only (DET1d)", DR,
     '        return [v for v in out if wanted & {e["name"].lower() for e in entries(v)}], instances, missing',
     '        return [v for v in out if v["name"].lower() in wanted], instances, missing'),
    ("M9472", "the table read as the first of the query's first statement, a `let`'s (`table_of` back) (DET1d)", DR,
     '    tables = source_tables(rule.query or "")\n    if tables is None and first_table(rule.query) is None:\n'
     '        return table_of(rule)\n',
     '    return table_of(rule)\n'),
    ("M9473", "a union of two tables read as one of them (DET1d)", DR,
     "    return next(iter(tables)) if tables and len(tables) == 1 else None",
     "    return sorted(tables)[0] if tables else None"),
    ("M9474", "an address the query writes taken for a way by address (DET1d)", RR,
     '    return any(m.group(1).lower() == "calleripaddress" for m in _KEY_WRITTEN.finditer(text))',
     "    return False"),
    ("M9475", "a `let` the source names read as a table of that name (DET1d)", RR,
     "        return _origin(lets[head], lets, depth + 1) if head in lets else frozenset({head})",
     "        return frozenset({head})"),
    ("M9476", "a control name in brackets read as the query writes it, never not told (DET1d)", RR,
     "    if _bracket_names(text):\n", "    if False:\n"),
    ("M9477", "the port taken off the address, then compared: the comparison read as the address (DET1d)", RR,
     r'    r"\s*\[\s*0\s*\]\s*\)" + _WHOLE)', r'    r"\s*\[\s*0\s*\]\s*\)")'),
    ("M9478", "the address of another line, then compared: the comparison read as the address (DET1d)", RR,
     r'\s*,\s*(\w+)\s*,\s*(\w+)\s*\)" + _WHOLE)', r'\s*,\s*(\w+)\s*,\s*(\w+)\s*\)")'),
    ("M9479", "a complement whose condition reads no column (`false`) taken for an address Azure wrote (DET1d)",
     RR, 'args[0] == "CallerIpAddress" and _reads_a_column(args[1])', 'args[0] == "CallerIpAddress"'),
    ("M9480", "an `iif` whose condition is `true` or `false` taken for the shipped fill (DET1d)", RR,
     ' or cond.lower() in ("true", "false") or ', " or "),
    ("M9481", "a `~~~` literal read as text: its `;` and its `//` read as the query's (DET1d)", RR,
     '        if fence in ("```", "~~~"):', '        if fence == "```":'),
    ("M9482", "a storage rule after a `let` of AzureActivity tried by the VM's id (by_storage by the plane) (DET1d)",
     DR, "    return source_table(rule) in STORAGE_TABLES",
     '    return plane(rule) == "data" and source_table(rule) in STORAGE_TABLES'),
    ("M9483", "a name in brackets glued to its operator (`project-away['x']`) read as an index (DET1d)", RR,
     "        elif (w := _WORD_BEFORE.search(before))", "        elif False and (w := _WORD_BEFORE.search(before))"),
    ("M9484", "a data rule's name in brackets: its keys proven at load taken by the measure (DET1d)", DR,
     '        return None if names_in_brackets(rule.query or "") else proven_keys(rule.query)',
     "        return proven_keys(rule.query)"),
    ("M9485", "a complement that goes on after its `take_anyif` (`== \"\"`) taken for an address Azure wrote (DET1d)",
     RR, r'                    and re.match(r"\s*(?:,|\||;|by\b|$)", text[i + 1:]) is not None)',
     "                    )"),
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
    "M9462": f"{_O}test_an_address_written_otherwise_is_rewritten",
    "M9463": f"{_S}test_a_storage_rule_with_two_keys_never_routes_by_the_vm_s_id "
             f"{_W}test_a_storage_rule_after_a_let_of_azure_activity_is_never_tried_by_the_vm_s_id",
    "M9464": f"{_S}test_a_resource_key_written_is_not_told_never_carried",
    "M9465": f"{_S}test_a_stopped_vm_discovered_twice_is_unknown_never_off",
    "M9466": f"{_S}test_vm_asked_by_either_of_its_discovery_names_is_found",
    "M9472": f"{_O}test_a_storage_rule_after_a_let_routes_by_its_address_only_stopped_or_running "
             f"{_O}test_a_let_of_heartbeat_before_a_syslog_rule_reads_its_syslog",
    "M9473": f"{_O}test_a_union_of_two_tables_is_unknown_never_off_nor_blind",
    "M9474": f"{_O}test_an_address_written_empty_is_unknown_never_a_way_by_address",
    "M9475": f"{_O}test_a_let_named_as_the_source_is_read_through",
    "M9476": f"{_O}test_a_name_escaped_in_brackets_is_not_told "
             f"{_S}test_a_key_in_brackets_dropped_or_renamed_is_not_told_and_the_stopped_vm_is_never_off "
             f"{_S}test_the_forms_of_a_control_query_are_read_or_not_told "
             f"{_W}test_a_control_name_in_brackets_is_not_told",
    "M9477": f"{_W}test_an_admitted_address_form_followed_by_an_operator_is_written "
             f"{_W}test_a_storage_rule_whose_port_form_goes_on_is_refused_never_off",
    "M9478": f"{_W}test_an_admitted_address_form_followed_by_an_operator_is_written",
    "M9479": f"{_W}test_a_complement_that_fills_with_nothing_said_is_unknown",
    "M9480": f"{_W}test_a_complement_that_fills_with_nothing_said_is_unknown",
    "M9481": f"{_W}test_a_tilde_literal_hides_its_semicolon_and_its_comment",
    "M9482": f"{_W}test_a_storage_rule_after_a_let_of_azure_activity_is_never_tried_by_the_vm_s_id",
    "M9483": f"{_W}test_a_control_name_in_brackets_is_not_told "
             f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure "
             f"{_O}test_a_name_escaped_in_brackets_is_not_told",
    "M9484": f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure",
    "M9485": f"{_W}test_a_complement_that_fills_with_nothing_said_is_unknown",
}
