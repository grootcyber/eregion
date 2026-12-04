"""ISO3 (#1532, R-E02): the start of an incident, written once in the isolation state, never moved forward. Each
mutant takes a guard of ISO3 back: the start written again at each isolation (M9520), the card being approved
ignored (M9521), the restore's guard reading `isolated_at` alone (M9522), the state's writer never told it isolates
(M9523), the points marked « during the incident » by the isolation (M9524), the proposed moment by the isolation
(M9525), the warning by the isolation (M9526), the AWS isolation that writes no start (M9527). M9520–M9527
(M9528–M9529 not taken), measured by tests/unit/test_incident_start.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
INC = "glorfindel/response/incident.py"
RP = "glorfindel/restore_plan.py"
STATE = "glorfindel/response/state.py"
AWS = "glorfindel/providers/aws/isolation.py"

_T = "tests/unit/test_incident_start.py::"
_APPROVED = f"{_T}test_a_card_approved_later_keeps_its_detection_as_the_start"
_REISOLATED = f"{_T}test_a_re_isolation_never_moves_the_start_forward"
_PARTIAL = f"{_T}test_a_partial_isolation_then_a_complete_one_keeps_the_first_start"
_MACHINE = f"{_T}test_the_start_of_the_incident_never_moves_forward"

MUTANTS = [
    ("M9520", "the incident's start written again at each isolation: the previous one dropped (ISO3, the defect "
              "back)", INC,
     "    found = [(epoch(s[KEY]), str(s.get(FROM) or \"\")) for s in (previous, state) if s.get(KEY)]\n",
     "    found = [(epoch(s[KEY]), str(s.get(FROM) or \"\")) for s in ((state,) if isolating else (previous, state))\n"
     "             if s.get(KEY)]\n"),
    ("M9521", "the card being approved ignored: the start is the isolation alone (ISO3)", INC,
     "        card = first_detection(resource_id)\n", "        card = None\n"),
    ("M9522", "the restore's guard reads isolated_at alone: the recorded start never read (ISO3)", RP,
     "    text = _recorded_start(resource_id)\n    if text:\n", "    text = \"\"\n    if text:\n"),
    ("M9523", "the state's writer never told it isolates: no start ever written (ISO3)", STATE,
     "_load_isolation_state(rid or vm_ref), state, isolating)",
     "_load_isolation_state(rid or vm_ref), state, False)"),
    ("M9524", "the points « taken during the incident » marked by the last isolation (ISO3)", RP,
     "    started = incident_start(resource_id)[0]\n", "    started = isolation_time(resource_id)[0]\n"),
    ("M9525", "the proposed moment bounded by the last isolation, not by the recorded start (ISO3)", RP,
     "    started, recorded = incident_record(resource_id)\n    if started is None and recorded:     # a recorded",
     "    started, recorded = isolation_time(resource_id)\n    if started is None and recorded:     # a recorded"),
    ("M9526", "the warning said by the last isolation, not by the recorded start (ISO3)", RP,
     "    started, why = incident_record(resource_id)\n", "    started, why = isolation_time(resource_id)\n"),
    ("M9527", "AWS's isolation writes no start (ISO3)", AWS,
     "_state._save_isolation_state(resource_id, state, isolating=True)",
     "_state._save_isolation_state(resource_id, state)"),
]
TESTS = {
    "M9520": f"{_REISOLATED} {_PARTIAL} {_MACHINE}",
    "M9521": f"{_APPROVED} {_MACHINE}",
    "M9522": f"{_APPROVED} {_REISOLATED} {_PARTIAL}",
    "M9523": f"{_APPROVED} {_T}test_a_released_vm_starts_its_next_incident_afresh",
    "M9524": f"{_APPROVED} {_REISOLATED}",
    "M9525": f"{_APPROVED} {_REISOLATED}",
    "M9526": f"{_APPROVED} {_REISOLATED}",
    "M9527": f"{_T}test_aws_partial_release_keeps_the_start",
}
