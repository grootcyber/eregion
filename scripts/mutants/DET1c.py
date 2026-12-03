"""DET1c (#1556): a VM read stopped that no rule covers is blind, whether it is excluded, routed none of its lines
or named by no line of its rules (the maintainer's decision of 03/12, « aveugle dans les deux cas »). Each mutant
takes a guard of DET1c back: a cell the rule poller routes none of its lines to taken for one that covers the VM
(M9414), a cell whose lines name no VM taken for one (M9415), a VM read stopped whose routing is not told said off
(M9416), each rule's reason left unsaid beside « no rule watches it » (M9417). After the review: a VM that runs
without Heartbeat, its routing not told, said unknown rather than blind (M9422); a VM read stopped that one rule is
told to route to said unknown rather than off (M9423). M9414–M9417, M9422, M9423, measured by
tests/unit/test_detection_reliability_uncovered.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
DR = "glorfindel/detection_reliability.py"

_T = "tests/unit/test_detection_reliability_uncovered.py::"

_COVERS = '    return c["state"] != SET_ASIDE and c.get("attribution") != "none" and c.get("routed") != "no"'
_NOT_TOLD = '        if verdict == OFF and all(c.get("routed") == "unknown" for c in covering):'

MUTANTS = [
    ("M9414", "a VM read stopped whose rules route none of its lines to it said off (DET1c, choice 5)", DR,
     _COVERS, '    return c["state"] != SET_ASIDE and c.get("attribution") != "none"'),
    ("M9415", "a VM read stopped whose rules' lines name no VM said off (DET1c, choice 5)", DR,
     _COVERS, '    return c["state"] != SET_ASIDE and c.get("routed") != "no"'),
    ("M9416", "a VM read stopped whose routing is not told said off (DET1c)", DR,
     _NOT_TOLD, "        if False:"),
    ("M9417", "a VM no rule covers said blind without each rule's reason (DET1c)", DR,
     """        return BLIND, ["no rule watches it"] + [f"{c['rule']}: {'; '.join(c['why'])}" for c in cells] + \\""",
     """        return BLIND, ["no rule watches it"] + \\"""),
    ("M9422", "a running VM without Heartbeat, its routing not told, said unknown rather than blind (DET1c)", DR,
     _NOT_TOLD, '        if all(c.get("routed") == "unknown" for c in covering):'),
    ("M9423", "a VM read stopped that one rule is told to route to said unknown rather than off (DET1c)", DR,
     _NOT_TOLD, '        if verdict == OFF and any(c.get("routed") == "unknown" for c in covering):'),
]

TESTS = {
    "M9414": f"{_T}test_a_stopped_vm_its_rules_route_none_of_its_lines_to_is_blind "
             f"{_T}test_a_stopped_vm_excluded_unrouted_and_unnamed_is_blind",
    "M9415": f"{_T}test_a_stopped_vm_whose_rules_name_no_vm_is_blind "
             f"{_T}test_a_stopped_vm_excluded_unrouted_and_unnamed_is_blind",
    "M9416": f"{_T}test_a_stopped_vm_whose_routing_is_not_told_is_never_off",
    "M9417": f"{_T}test_a_stopped_vm_its_rules_route_none_of_its_lines_to_is_blind "
             f"{_T}test_a_running_vm_no_rule_covers_says_each_rule_s_reason",
    "M9422": f"{_T}test_a_running_vm_whose_routing_is_not_told_stays_blind",
    "M9423": f"{_T}test_a_stopped_vm_whose_routing_is_not_told_is_never_off",
}
