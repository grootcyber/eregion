"""DET1 (#1518): reliable detection on the targeted VMs, defined and measured. Each mutant takes a guard
back, each one a measure that would say `reliable` where a VM is blind or not known: a per-VM read that
failed taken for a read (M9219), a VM's own lines fed whatever their age (M9220), the feed of a VM not read
taken for fed (M9221), a rule the watch stopped polling taken for one that polls (M9222), a failed query
taken for a failed reading step (M9223), a rule whose lines name no VM taken for one that routes them
(M9224), a VM no rule watches taken for a reliable one (M9225), nothing measured taken for reliable
(M9226). M9219–M9226, measured by tests/unit/test_detection_reliability.py.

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
}
