"""DET1 (#1518): reliable detection on the targeted VMs, defined and measured. Each mutant takes a guard
back, each one a measure that would say `reliable` where a VM is blind or not known: a per-VM read that
failed taken for a read (M9219), a VM's own lines fed whatever their age (M9220), the feed of a VM not read
taken for fed (M9221), a rule the watch stopped polling taken for one that polls (M9222), a failed query
taken for a failed reading step (M9223), a rule whose lines name no VM taken for one that routes them
(M9224), a VM no rule watches taken for a reliable one (M9225), nothing measured taken for reliable
(M9226). After the first review (02/12): a VM without Heartbeat and its power not read said off (M9255), a
running one said off (M9256), a power read that failed taken for stopped (M9257), an auto rule on no
backend (M9258) or a VM the discovery does not hold (M9259) taken for one the rule poller routes to, an Arc
machine measured as a VM (M9260). After the second review: the power read of a VM of another
subscription left outside the subscription guard (M9269). M9219–M9226, M9255–M9260 and M9269, measured by
tests/unit/test_detection_reliability.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
DR = "glorfindel/detection_reliability.py"

_T = "tests/unit/test_detection_reliability.py::"

MUTANTS = [
    ("M9219", "a per-VM read that failed read as an answer: the VM silent, or fed (DET1)", DR,
     '    if read.get("error"):\n        return "unknown", None, f"the read of {table} failed',
     '    if False:\n        return "unknown", None, f"the read of {table} failed'),
    ("M9220", "a VM's own lines fed whatever their age (DET1)", DR,
     "    if now - at > fresh_h * 3600:", "    if False:"),
    ("M9221", "a VM's own lines not read (no --live) taken for fed (DET1)", DR,
     '        return "unverified", None, "not read for this VM (--live reads it)"',
     '        return "fresh", None, ""'),
    ("M9222", "a rule the watch stopped polling taken for one that polls (DET1)", DR,
     "    if now - last > limit:", "    if False:"),
    ("M9223", "a failed query taken for a failed reading step: the rule said to read (DET1)", DR,
     "    if err and not _STEP_FAULT.match(err):", "    if False:"),
    ("M9224", "a rule whose lines name no VM taken for one that routes them (DET1, SEC-A4)", DR,
     '    if out["attribution"] == "none":', "    if False:"),
    ("M9225", "a VM no rule watches (each excluded) said reliable (DET1)", DR,
     '    if not watching:\n        return BLIND, ["no rule watches it"]\n', ""),
    ("M9226", "nothing measured (no VM, or every one off) said reliable, exit 0 (DET1)", DR,
     "    if not on:\n        return NOTHING\n", ""),
    # The first review (02/12): the power state read (the maintainer's « lire l'alimentation »), the rules
    # that concern a VM as the rule poller routes them, an Arc machine.
    ("M9255", "a VM without Heartbeat, its power not read (no --live), said off: the measure reliable (DET1)", DR,
     "    if power is None:\n        return UNKNOWN,", "    if power is None:\n        return OFF,"),
    ("M9256", "a running VM without Heartbeat (its agent or its DCR stopped) said off (DET1)", DR,
     "    if state in OFF_STATES:", '    if state in OFF_STATES + ("running",):'),
    ("M9257", "a power read that failed taken for a VM stopped (DET1)", DR,
     '            out[rid] = {"state": None, "error": short_error(box["exc"])}',
     '            out[rid] = {"state": "stopped", "error": None}'),
    ("M9258", "an auto rule on no backend taken for one on every VM's (DET1, RulePoller._targets)", DR,
     '        return bool(rule.monitoring_backend_name) and bool(vm.get("discovered")) \\',
     '        return not rule.monitoring_backend_name or bool(vm.get("discovered")) \\'),
    ("M9259", "a VM the discovery does not hold taken for one an auto rule routes to (DET1)", DR,
     ' and bool(vm.get("discovered")) \\', " and True \\"),
    ("M9260", "an Arc machine, to which the rule poller routes no line, measured as a VM (DET1)", DR,
     '    if is_arc(vm["resource_id"]):', "    if False:"),
    ("M9269", "the power read of a VM of another subscription runs on its namesake in the watch's (DET1)",
     "glorfindel/providers/azure/connector.py",
     '"observed_restore", "observed_actors", "observed_rights", "vm_power"):',
     '"observed_restore", "observed_actors", "observed_rights"):'),
]

TESTS = {
    "M9219": f"{_T}test_a_per_vm_read_that_failed_is_unknown_never_silent_nor_fresh",
    "M9220": f"{_T}test_a_vm_whose_own_lines_stopped_is_blind_past_the_threshold",
    "M9221": f"{_T}test_without_live_a_vm_s_own_lines_are_unverified_never_reliable",
    "M9222": f"{_T}test_a_rule_the_watch_stopped_polling_is_blind",
    "M9223": f"{_T}test_a_failed_query_is_blind_a_failed_reading_step_is_not",
    "M9224": f"{_T}test_a_rule_whose_lines_name_no_vm_is_blind",
    "M9225": f"{_T}test_a_vm_no_rule_watches_is_blind",
    "M9226": f"{_T}test_nothing_measured_is_never_reliable",
    "M9255": f"{_T}test_a_vm_without_heartbeat_and_no_power_read_is_never_off",
    "M9256": f"{_T}test_a_running_vm_without_heartbeat_is_blind",
    "M9257": f"{_T}test_a_vm_without_heartbeat_and_no_power_read_is_never_off",
    "M9258": f"{_T}test_an_auto_rule_on_no_backend_concerns_no_vm",
    "M9259": f"{_T}test_a_vm_named_by_a_rule_only_is_watched_by_that_rule_only",
    "M9260": f"{_T}test_an_arc_machine_is_blind_and_says_why",
    "M9269": f"{_T}test_the_power_read_refuses_a_vm_of_another_subscription",
}
