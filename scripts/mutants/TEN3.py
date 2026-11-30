"""TEN3 (#1380): a monitoring backend read only by the rules that name it (glorfindel/dedicated_backends.py)
— one mutant per closed default: the configuration keeping it apart from the watch's backends, never an
implicit candidate, never a fallback on another workspace, an unreadable workspace said unreadable, and
each reader (health, readiness, proposals, relaxed view) that never reads it. M8821–M8835, measured by
tests/unit/test_dedicated_backend.py."""
CONFIG = "glorfindel/config.py"
DEDICATED = "glorfindel/dedicated_backends.py"
RULES = "glorfindel/detection_rules.py"
_T = "tests/unit/test_dedicated_backend.py::"

MUTANTS = [
    ("M8821", "the config putting a dedicated backend among the watch's: the discovery, the enquiry and the "
     "readiness read it (TEN3)", CONFIG,
     "        (dedicated_backends if is_dedicated(name) else monitoring_backends).append(MonitoringBackendConfig(",
     "        monitoring_backends.append(MonitoringBackendConfig("),
    ("M8822", "a dedicated backend an implicit candidate: a rule that names none takes it, or a shipped rule "
     "made ambiguous (TEN3)", RULES,
     "    candidates = [b for b in backends if b.type == source and dedicated.candidate(b)]",
     "    candidates = [b for b in backends if b.type == source]"),
    ("M8823", "a rule naming an absent dedicated backend falling back on the watch's workspace (TEN3)", RULES,
     "        if dedicated.is_dedicated(named_backend_name):\n            return None\n", ""),
    ("M8824", "the dedicated backends never bound: a rule that names one never reads its workspace (TEN3)", RULES,
     '        for b in [*glorfindel_cfg.monitoring_backends, *(getattr(glorfindel_cfg, "dedicated_backends", None) or [])]:',
     "        for b in glorfindel_cfg.monitoring_backends:"),
    ("M8825", "the reserved name read to the letter: DIR_TENANT falls back on another workspace (TEN3)", DEDICATED,
     '    return str(name or "").strip().lower() in DEDICATED_BACKENDS',
     '    return str(name or "") in DEDICATED_BACKENDS'),
    ("M8826", "a rule turned off for an absent dedicated backend without its reason said (TEN3)", RULES,
     "            notes.append(dedicated.missing_note(item[\"name\"], primary_backend_name))\n", ""),
    ("M8827", "a rule naming an absent dedicated backend left on when its source is not Log Analytics' (TEN3)",
     RULES,
     "            notes.append(dedicated.missing_note(item[\"name\"], primary_backend_name))\n"
     "            rule_enabled = False\n",
     "            notes.append(dedicated.missing_note(item[\"name\"], primary_backend_name))\n"),
    ("M8828", "an unreadable dedicated workspace said as any error: nothing tells it is unreadable (TEN3)", DEDICATED,
     "    if is_dedicated(name):\n        return (f\"dedicated workspace", "    if False:\n        return (f\"dedicated workspace"),
    ("M8829", "every rule's error said a dedicated workspace's: the other rules' state changes (TEN3, dormant)",
     DEDICATED,
     "    if is_dedicated(name):\n        return (f\"dedicated workspace", "    if True:\n        return (f\"dedicated workspace"),
    ("M8830", "the logs' health reading the dedicated workspace (another tenant's) as the watch's (TEN3)",
     "glorfindel/log_freshness.py",
     '        if is_dedicated(getattr(rule, "monitoring_backend_name", "")):\n'
     "            continue        # TEN3: the watch's health never reads a dedicated workspace (another tenant's)\n",
     ""),
    ("M8831", "the readiness counting a dedicated backend's rule on each of the watch's VMs (TEN3)",
     "glorfindel/audit.py",
     '        if is_dedicated(getattr(r, "monitoring_backend_name", "")):\n'
     "            continue        # TEN3: a rule of a dedicated backend watches none of the watch's VMs\n",
     ""),
    ("M8832", "an approved rule bound to the dedicated backend of the first rule that names one (TEN3)",
     "glorfindel/proposed_rules.py",
     "                     if r.monitoring_backend_name and not is_dedicated(r.monitoring_backend_name)), \"\")",
     "                     if r.monitoring_backend_name), \"\")"),
    ("M8833", "rules check not saying a rule's dedicated backend is absent: the generic reason (TEN3)",
     "glorfindel/rule_check.py",
     "    if not rule.workspace_id and is_dedicated(rule.monitoring_backend_name):",
     "    if False:"),
    ("M8834", "the health taking a dedicated backend alone for the watch's: no_backend unsaid (TEN3)", RULES,
     "    if not [b for b in backends if dedicated.candidate(b)]:      # TEN3: a dedicated one is not the watch's",
     "    if not backends:"),
    ("M8835", "the relaxed view naming another backend's place when a dedicated one comes first (TEN3)",
     "glorfindel/relaxed.py",
     '        i = backend.at if getattr(backend, "at", None) is not None else i\n', ""),
    ("M8870", "a watch blind to its own park (the dedicated backend alone) not said inert by its banner (TEN3, "
     "review)", RULES,
     "    return len(watch_pollable(rules)) == 0", "    return len(pollable_rules(rules)) == 0"),
    ("M8871", "the health card saying nothing of a watch with the dedicated backend alone (TEN3, review)", RULES,
     "    if watch_pollable(rules):         # TEN3: a dedicated backend's rule alone never reads the watch's park",
     "    if pollable_rules(rules):"),
]
TESTS = {
    "M8821": f"{_T}test_the_config_keeps_a_dedicated_backend_apart_from_the_watchs",
    "M8822": f"{_T}test_it_never_makes_a_rule_that_names_no_backend_ambiguous",
    "M8823": f"{_T}test_a_rule_naming_it_absent_is_disabled_said_and_never_falls_back",
    "M8824": f"{_T}test_a_rule_that_names_it_queries_the_dedicated_workspace",
    "M8825": f"{_T}test_a_rule_naming_it_in_another_case_never_falls_back",
    "M8826": f"{_T}test_a_rule_naming_it_absent_is_disabled_said_and_never_falls_back",
    "M8827": f"{_T}test_a_rule_naming_it_absent_is_off_whatever_its_source",
    "M8828": f"{_T}test_an_unreadable_dedicated_workspace_is_said_unreadable",
    "M8829": f"{_T}test_another_rules_error_is_said_as_before",
    "M8830": f"{_T}test_the_logs_freshness_never_reads_it",
    "M8831": f"{_T}test_the_readiness_coverage_never_counts_its_rules",
    "M8832": f"{_T}test_an_approved_rule_is_never_bound_to_it",
    "M8833": f"{_T}test_rules_check_says_why_a_rule_on_an_absent_dedicated_backend_does_not_run",
    "M8834": f"{_T}test_no_backend_but_a_dedicated_one_is_no_backend_for_the_health",
    "M8835": f"{_T}test_the_relaxed_view_keeps_each_backends_place_in_the_file",
    "M8870": f"{_T}test_a_watch_with_the_dedicated_backend_alone_is_inert_said_no_backend",
    "M8871": f"{_T}test_a_watch_with_the_dedicated_backend_alone_is_inert_said_no_backend",
}
