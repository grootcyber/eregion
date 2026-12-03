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
port taken off then compared (M9477), a `~~~` literal (M9481), a storage rule after a `let` of AzureActivity
(M9482), a name in brackets glued to its operator (M9483) or in a data rule (M9484).

The fifth round (Opus r4, XR-DET1d4), the fourth round's fill guards replaced: the caller's address filled from
another line read on a shipped rule's whole text only — never its form (M9479), never its fill line kept in a text
changed (M9480); an operand of a projection the measure does not read in full leaves the keys not told — the data
plane's (M9478), `project-away` (M9485), `project-rename` (M9486), `project` (M9487); a shipped rule's
complement, read whole, kept a way by address (M9488). M9477–M9488, measured by
tests/unit/test_detection_reliability_whole.py.

The sixth round (Opus r5): a name in brackets prefixed or in several strings read only in a projection (M9489), or
as its first string (M9490); a literal fingerprinted without its notation (M9491); the bench's copy read with its
GUID — its text as written not kept (M9492), not read (M9493), or kept for another entry (M9494). M9489–M9494,
measured by tests/unit/test_detection_reliability_whole.py.

The seventh round (XR-DET1d6): a bracket glued to a word read as an index unless the word is an operator — the
behaviour of 4f0c54d2, `mv-expand kind=array[h'_ResourceId']` read as an index (M9495) —; a prefixed or joined
bracket glued to an expression (M9496), a verbatim one (M9497), a plain one glued to an operator's option (M9498)
read as an index; the text before the GUIDs given to another entry of that name whose query runs the same (M9494,
re-anchored on the entry's identity). M9495–M9498, measured by tests/unit/test_detection_reliability_whole.py.

The eighth round (XR-DET1d7): the map's address routed raw when the query takes the port off — the behaviour of
f5d0ec84, an IPv6 `fd00::4` said to reach its VM while the rule poller reads `fd00` (M9499). M9499, measured by
tests/unit/test_detection_reliability_whole.py; M9498's witness now also the caller's address written by a plain
bracket glued to `kind=array`.

The ninth round (XR-DET1d8, doc and witnesses only): M9499's witness pinned (`routed: no`, the reason, B blind,
code 1); the positive witness of an IPv4 hands the rule poller the raw `10.0.0.5:443` when the query keeps the
column — the rule poller that stops taking the port off (M9500). M9500 (M9501–M9503 not taken), measured by
tests/unit/test_detection_reliability_whole.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
DR = "glorfindel/detection_reliability.py"
RR = "eregion_core/rule_routing.py"
DRULES = "glorfindel/detection_rules.py"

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
     "    if _not_followed(text, lexemes):\n", "    if False:\n"),
    ("M9477", "the port taken off the address, then compared: the comparison read as the address (DET1d)", RR,
     r'    r"\s*\[\s*0\s*\]\s*\)" + _WHOLE)', r'    r"\s*\[\s*0\s*\]\s*\)")'),
    ("M9478", "a data rule's projection operand not read in full passed over by the measure (DET1d)", RR,
     "    return _not_followed(text, lexemes)\n", "    return bool(_bracket_names(text, lexemes))\n"),
    ("M9479", "a complement read by its form (any `iif`), not a shipped rule's whole text (DET1d)", RR,
     "    if _fingerprint(text, lexemes) in SHIPPED_ADDRESS_FILLS:",
     '    if _fingerprint(text, lexemes) in SHIPPED_ADDRESS_FILLS or "iif(" in text:'),
    ("M9480", "a complement recognized by the shipped fill line, the rest of the text changed (DET1d)", RR,
     "    if _fingerprint(text, lexemes) in SHIPPED_ADDRESS_FILLS:",
     '    if _fingerprint(text, lexemes) in SHIPPED_ADDRESS_FILLS or "iif(Fill, NamedCallerIp, CallerIpAddress)" '
     'in text or "iif(OtherCaller, CallerIpAddress, NamedIp)" in text:'),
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
    ("M9485", "an operand of `project-away` not read in full (`[h'x']`) passed over: it drops nothing (DET1d)", RR,
     "        return bool(_PATTERN.match(item))", "        return True"),
    ("M9486", "a `project-rename` from an operand not read in full taken for a rename read (DET1d)", RR,
     "        return a is not None and bool(_IDENT.match(a[1]))", "        return a is not None"),
    ("M9487", "an operand of `project` not read in full passed over: the key read as dropped (DET1d)", RR,
     "    return a is not None or bool(_IDENT.match(item))", "    return True"),
    ("M9488", "a shipped rule's complement, read whole, taken for an address written: its VMs unknown (DET1d)", RR,
     "    if _fingerprint(text, lexemes) in SHIPPED_ADDRESS_FILLS:", "    if False:"),
    ("M9489", "a name in brackets prefixed or in several strings not read as a name, out of a projection (DET1d)",
     RR, """_BRACKET = re.compile(r'\\[\\s*(?:[hH]\\s*)?"\\d+"(?:\\s*(?:[hH]\\s*)?"\\d+")*\\s*\\]')""",
     """_BRACKET = re.compile(r'\\[\\s*"\\d+"\\s*\\]')"""),
    ("M9490", "a name in brackets read as its first string only (DET1d)", RR,
     """        name = "".join(strings[int(k)] for k in re.findall(r'"(\\d+)"', m.group(0)))""",
     """        name = strings[int(re.findall(r'"(\\d+)"', m.group(0))[0])]"""),
    ("M9491", "a literal fingerprinted without its notation: `@\"x\"` the shipped `\"x\"` (DET1d)", RR,
     "        lexemes.append(query[start:end])", "        lexemes.append(text)"),
    ("M9492", "the bench's copy loaded without its text before the GUID (DET1d)", DRULES,
     "            query_as_written=_as_written(layers.as_written, item),",
     '            query_as_written="",'),
    ("M9493", "the measure reads the bench's copy with its GUID: no shipped fill, its VMs unknown (DET1d)", DR,
     '    written = getattr(rule, "query_as_written", "") or rule.query or ""',
     '    written = rule.query or ""'),
    ("M9494", "the text before the GUIDs kept for any entry of that name whose query runs the same (DET1d)", DRULES,
     '    return written if entry is item else ""',
     '    return written if entry is not None and entry.get("query") == item.get("query") else ""'),
    ("M9495", "a bracket glued to a word an index unless the word is an operator: `kind=array[h'x']` (DET1d)", RR,
     '        elif "h" in m.group(0).lower() or len(keys) > 1:\n'
     '            out.append(m)                     # prefixed or joined: a name, glued or not\n'
     '        elif lexemes is not None and any(lexemes[int(k)].startswith("@") for k in keys):\n'
     '            out.append(m)                     # verbatim: a name, glued or not\n'
     '        elif _OPTIONS_END.search(before):\n'
     '            out.append(m)                     # glued to an operator\'s option: its name\n',
     ''),
    ("M9496", "a bracket prefixed or of several strings glued to an expression read as an index (DET1d)", RR,
     '        elif "h" in m.group(0).lower() or len(keys) > 1:',
     '        elif False and ("h" in m.group(0).lower() or len(keys) > 1):'),
    ("M9497", "a verbatim bracket glued to an expression read as an index (DET1d)", RR,
     '        elif lexemes is not None and any(lexemes[int(k)].startswith("@") for k in keys):',
     '        elif False:'),
    ("M9498", "a plain bracket glued to an operator's option (`kind=array['x']`) read as an index (DET1d)", RR,
     "        elif _OPTIONS_END.search(before):",
     "        elif False:"),
    ("M9499", "the map's address routed raw when the query takes the port off: an IPv6 reaches its VM (DET1d)", DR,
     '    if any(att.attribute({"CallerIpAddress": ip.split(":")[0] if cut else ip})[1] is not None for ip in ips):',
     '    if any(att.attribute({"CallerIpAddress": ip})[1] is not None for ip in ips):'),
    ("M9500", "the rule poller routes a caller's address with its port as it came: `10.0.0.5:443` reaches no VM "
              "(DET1d)", DRULES,
     '            return v.rsplit(":", 1)[0] if v.count(":") == 1 else v',
     '            return v'),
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
    "M9478": f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure",
    "M9479": f"{_W}test_a_complement_that_fills_with_nothing_said_is_unknown",
    "M9480": f"{_W}test_a_complement_that_fills_with_nothing_said_is_unknown "
             f"{_W}test_a_shipped_fill_changed_is_no_shipped_fill",
    "M9481": f"{_W}test_a_tilde_literal_hides_its_semicolon_and_its_comment",
    "M9482": f"{_W}test_a_storage_rule_after_a_let_of_azure_activity_is_never_tried_by_the_vm_s_id",
    "M9483": f"{_W}test_a_control_name_in_brackets_is_not_told "
             f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure "
             f"{_O}test_a_name_escaped_in_brackets_is_not_told",
    "M9484": f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure",
    "M9485": f"{_W}test_a_control_name_in_brackets_is_not_told "
             f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure",
    "M9486": f"{_W}test_a_control_name_in_brackets_is_not_told "
             f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure",
    "M9487": f"{_W}test_a_control_name_in_brackets_is_not_told",
    "M9488": f"{_W}test_a_shipped_fill_read_whole_stays_a_way_by_address",
    "M9489": f"{_W}test_a_control_name_in_brackets_is_not_told "
             f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure",
    "M9490": f"{_W}test_a_name_in_brackets_is_read_as_its_strings_joined",
    "M9491": f"{_W}test_two_notations_of_one_string_are_two_texts "
             f"{_W}test_a_shipped_fill_with_a_literal_written_otherwise_is_no_shipped_fill",
    "M9492": f"{_W}test_the_bench_copy_with_its_guid_stays_a_way_by_address",
    "M9493": f"{_W}test_the_bench_copy_with_its_guid_stays_a_way_by_address",
    "M9494": f"{_W}test_the_text_before_the_guids_is_the_merged_entry_s_only "
             f"{_W}test_the_text_before_the_guids_is_only_the_entry_that_took_them",
    "M9495": f"{_W}test_the_name_glued_to_kind_array_is_reproduced_unknown_on_both_planes "
             f"{_W}test_a_control_name_in_brackets_is_not_told "
             f"{_W}test_a_data_name_in_brackets_is_not_told_in_the_measure "
             f"{_W}test_a_caller_glued_to_kind_array_is_an_address_written",
    "M9496": f"{_W}test_a_bracket_prefixed_joined_or_after_an_option_is_a_name_wherever_it_stands",
    "M9497": f"{_W}test_a_bracket_prefixed_joined_or_after_an_option_is_a_name_wherever_it_stands",
    "M9498": f"{_W}test_a_bracket_prefixed_joined_or_after_an_option_is_a_name_wherever_it_stands "
             f"{_W}test_a_caller_glued_to_kind_array_is_an_address_written",
    "M9499": f"{_W}test_the_port_taken_off_cuts_an_ipv6_and_the_stopped_vm_is_blind_never_off "
             f"{_W}test_the_shipped_storage_rule_keeps_its_verdict_by_an_ipv4_and_cuts_an_ipv6",
    "M9500": f"{_W}test_the_way_by_address_holds_where_the_port_cut_leaves_the_address",
}
