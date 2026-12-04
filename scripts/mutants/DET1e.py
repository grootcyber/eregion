"""DET1e (#1576): the measure reads a query of several tabular results as the watch reads it — the rule poller reads
every table, their rows flattened —: one rule, the load's (`_one_result`), its keys and its source not told.
The cell counts as covering. Whether the rule watches the VM is unknown. The VM's verdict is unknown, never off
or reliable. Each mutant takes a guard of DET1e back: the measure's keys read on the last expression alone
(M9581, the behaviour of 00bc5022), its source too (M9582), the shared rule that keeps the
last expression (M9583: the load admits it, the measure reads it), a rule whose keys are not told routed to the VM
(M9584). M9581–M9584, measured by tests/unit/test_detection_reliability_results.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
DR = "glorfindel/detection_reliability.py"
RR = "eregion_core/rule_routing.py"

_R = "tests/unit/test_detection_reliability_results.py::"
_B = "tests/unit/test_rule_routing_brackets.py::"

MUTANTS = [
    ("M9581", "a query of several results read by the measure on its last expression alone (DET1e)", RR,
     "    main, lets = _one_result(text)\n    if not main:\n        return None                           # no result",
     "    main, lets = (lambda r: (r[0][-1] if r[0] else \"\", r[1]))(_results(text))\n    if not main:\n"
     "        return None                           # no result"),
    ("M9582", "a query of several results said to come from its last expression's source (DET1e)", RR,
     "    main, lets = _one_result(text)\n    return _origin(",
     "    main, lets = (lambda r: (r[0][-1] if r[0] else \"\", r[1]))(_results(text))\n    return _origin("),
    ("M9583", "the rule of one result keeps the last expression: the load admits it, the measure reads it (DET1e)",
     RR,
     '    return (None if len(results) > 1 else results[0] if results else ""), lets',
     '    return (results[-1] if results else ""), lets'),
    ("M9584", "a rule whose keys are not told routed to the VM: the cell watched, the measure reliable (DET1e)", DR,
     '    if keys is None:\n        return "unknown", "its query\'s text does not tell',
     '    if keys is None:\n        return "yes", "its query\'s text does not tell'),
]

TESTS = {
    "M9581": f"{_R}test_a_query_of_several_results_does_not_tell_its_keys_nor_its_source "
             f"{_R}test_the_measure_reads_a_rule_of_several_results_unknown_never_off_never_reliable "
             f"{_R}test_the_measure_never_says_none_where_the_first_result_s_lines_are_routed",
    "M9582": f"{_R}test_a_query_of_several_results_does_not_tell_its_keys_nor_its_source",
    "M9583": f"{_R}test_a_query_of_several_results_does_not_tell_its_keys_nor_its_source "
             f"{_B}test_more_than_one_result_is_refused_on_the_data_plane_only",
    "M9584": f"{_R}test_a_rule_whose_keys_are_not_told_is_never_reliable_whatever_else_holds",
}
