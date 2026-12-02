"""IR1ca (#1491; docs/design/reponse-identite.md §9.2, §9.7): the card of the test tenant says its tenant, and its
plan never reads the real tenant's Graph for it. M9068 reads every tenant with the watch's reader; M9069 has `decide`
forget the card's tenant; M9070 has the RulePoller say none; M9071 has Verify check a card of the test tenant on the
watch's Graph (a 404 there reads a disabling « held »). The verb: M9072 keeps the real tenant's plan (the credential's
removal by the executor); M9073 leaves that removal the executor's; M9074 makes the principal's disabling light. The
test tenant's never_target: M9075 accepts it named nowhere; M9076 drops its ids; M9077 judges a principal without its
application's ids. M9078 lets a name draw a command in the steps' text (§6); M9079 takes another application's
principal for the target's. From the reviews (tour 1): M9120 lets a disabling whose ids are not all read stay the
executor's; M9121 keeps the real tenant's other verbs on the test tenant; M9122 checks a card written before IR1ca
on the watch's Graph; M9123 drops the application's ids from IR1f's check-first alone. Measured by tests/unit/test_dir_tenant_card.py."""
_T = "tests/unit/test_dir_tenant_card.py"

MUTANTS = [
    ("M9068", "every tenant read with the watch's reader: the plan of a card of the test tenant reads the real "
              "tenant's Graph (IR1ca)",
     "glorfindel/providers/azure/graph.py",
     '    if tenant == "":\n        return default_reader()\n',
     "    if True:\n        return default_reader()\n"),
    ("M9069", "`decide` forgets the card's tenant: its plan reads the real tenant's Graph (IR1ca)",
     "glorfindel/agent.py",
     '    reader = graph.NoGraph("dry run : Graph non lu") if state.get("dry_run") else graph.reader_for(tenant)\n',
     '    reader = graph.NoGraph("dry run : Graph non lu") if state.get("dry_run") else graph.reader_for("")\n'),
    ("M9070", "a rule on the dedicated backend makes cards that say no tenant (IR1ca)",
     "glorfindel/dedicated_backends.py",
     '    return str(name).strip().lower() if is_dedicated(name) else ""\n',
     '    return ""\n'),
    ("M9071", "Verify checks a card of the test tenant on the watch's Graph: its 404 reads the disabling « held » "
              "(IR1ca)",
     "glorfindel/identity_checks.py",
     '    return reader if tenant == "" else graph.reader_for(tenant)\n',
     "    return reader\n"),
    ("M9072", "a credential added on the test tenant keeps the real tenant's plan: its removal by the executor, no "
              "disabling (IR1ca)",
     "glorfindel/providers/azure/entra_plan.py",
     "        items = entra_tenant.credential_items(row, reads) if tenant else _credential_items(row, reads)\n",
     "        items = _credential_items(row, reads)\n"),
    ("M9073", "on the test tenant, the credential's removal stays the executor's verb (IR1ca)",
     "glorfindel/providers/azure/entra_tenant.py",
     '            i.update(by="human", why_human=REMOVE_BY_HAND)\n',
     "            i.update(why_human=REMOVE_BY_HAND)\n"),
    ("M9074", "the principal's disabling is light: one click, no operator's key (IR1ca)",
     "glorfindel/response/policy.py",
     'HEAVY_IDENTITY_ACTIONS = frozenset({"entra_disable_principal", "entra_disable_user"})\n',
     'HEAVY_IDENTITY_ACTIONS = frozenset({"entra_disable_user"})\n'),
    ("M9075", "the test tenant's never_target named nowhere is read as empty, not refused (IR1ca)",
     "eregion_core/never_target.py",
     "    if not got:\n",
     "    if False:\n"),
    ("M9076", "the test tenant's never_target ids are dropped: identity, the watch's reader, window B's account "
              "become targets (IR1ca)",
     "eregion_core/never_target.py",
     "    return NeverTarget(ids=home.ids | got, operators=home.operators,",
     "    return NeverTarget(ids=home.ids, operators=home.operators,"),
    ("M9077", "a principal's disabling judged on its own id only: an application never_target lists has its "
              "principal disabled by the executor (IR1ca)",
     "glorfindel/providers/azure/entra_plan.py",
     '    return [x for x in (t.get("application", ""), t.get("app_id", "")) if x]\n',
     "    return []\n"),
    ("M9078", "the steps' text keeps a name's backticks and line breaks: a name draws a command or a line (IR1ca, §6)",
     "glorfindel/providers/azure/entra_plan.py",
     "_UNFENCED = str.maketrans({\"`\": \"'\", **{chr(c): \" \" for c in _BREAKS}})\n",
     "_UNFENCED = {}\n"),
    ("M9079", "another application's principal taken for the target's: the executor would disable it (IR1ca)",
     "glorfindel/providers/azure/entra_tenant.py",
     '    if not isinstance(sp, dict) or guid(sp.get("appId")) != app_id or not guid(sp.get("id")):\n',
     '    if not isinstance(sp, dict) or not guid(sp.get("id")):\n'),
    ("M9120", "a disabling whose ids are not all read stays the executor's: an identity never_target lists by its "
              "client id has its principal disabled (IR1ca, review 1)",
     "glorfindel/providers/azure/entra_tenant.py",
     '        elif not (t.get("id") and t.get("application") and t.get("app_id")):\n',
     "        elif False:\n"),
    ("M9121", "on the test tenant, the executor keeps the real tenant's other verbs: a sign-in's credential "
              "removed by it (IR1ca, review 1)",
     "glorfindel/providers/azure/entra_tenant.py",
     '        if i["verb"] not in EXECUTOR_VERBS:\n',
     "        if False:\n"),
    ("M9122", "a card written before IR1ca, its plan saying no tenant, is checked on the watch's Graph — a card "
              "of the test tenant kept across the upgrade included (IR1ca, Codex's review)",
     "glorfindel/identity_checks.py",
     '    if not isinstance(plan.get("tenant"), str):     # written before IR1ca: its tenant is not on the card\n'
     '        return graph.NoGraph(LEGACY_UNKNOWN)\n    tenant = plan["tenant"]\n',
     '    tenant = plan.get("tenant") or ""\n'),
    ("M9123", "the plan's check-first of IR1f judges a disabling on its principal's id alone: an application "
              "never_target lists by its object id or client id loses it — the disabling a default human's step "
              "(IR1ca, Codex's review)",
     "glorfindel/providers/azure/entra_plan.py",
     '    return i["verb"] in _CUTS and any(listed(x) for x in [i["target"].get("id", "")] + _application_ids(i))\n',
     '    return i["verb"] in _CUTS and any(listed(x) for x in [i["target"].get("id", "")])\n'),
]
TESTS = {
    "M9068": f"{_T}::test_its_plan_never_reads_the_real_tenants_graph "
             f"{_T}::test_no_tenant_but_the_watchs_own_is_read_with_the_watchs_reader",
    "M9069": f"{_T}::test_its_plan_never_reads_the_real_tenants_graph",
    "M9070": f"{_T}::test_a_card_of_the_dedicated_tenant_says_its_tenant "
             f"{_T}::test_the_tenant_of_a_rule_is_its_dedicated_backend_and_nothing_else",
    "M9071": f"{_T}::test_verify_never_checks_a_card_of_the_test_tenant_on_the_watchs_graph "
             f"{_T}::test_verify_reads_the_watchs_graph_for_its_own_cards_only_a_mixed_lot",
    "M9072": f"{_T}::test_a_credential_added_on_the_test_tenant_disables_its_principal_heavy",
    "M9073": f"{_T}::test_a_credential_added_on_the_test_tenant_disables_its_principal_heavy",
    "M9074": f"{_T}::test_a_credential_added_on_the_test_tenant_disables_its_principal_heavy "
             f"{_T}::test_the_weights_of_the_verbs",
    "M9075": f"{_T}::test_the_test_tenants_list_unreadable_refuses_every_identity",
    "M9076": f"{_T}::test_an_identity_the_test_tenant_lists_is_never_the_executors "
             f"{_T}::test_the_test_tenants_ids_never_reach_the_real_tenants_list",
    "M9077": f"{_T}::test_an_identity_the_test_tenant_lists_is_never_the_executors "
             f"{_T}::test_the_real_tenants_list_still_holds_on_the_test_tenant",
    "M9078": f"{_T}::test_a_name_never_draws_a_command_nor_a_line_in_the_steps",
    "M9079": f"{_T}::test_another_applications_principal_is_never_taken",
    "M9120": f"{_T}::test_a_listed_identity_is_never_disabled_by_the_executor_whatever_is_read",
    "M9121": f"{_T}::test_on_the_test_tenant_no_other_verb_is_the_executors",
    "M9122": f"{_T}::test_verify_reads_the_watchs_graph_for_its_own_cards_only_a_mixed_lot",
    "M9123": f"{_T}::test_a_listed_identity_is_never_disabled_by_the_executor_whatever_is_read",
}
