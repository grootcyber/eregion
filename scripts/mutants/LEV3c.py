"""LEV3c (#1884): the neutralization in the form the bench measured (Q19, 08/12) — its Started and Accepted
under operationId A, its Succeeded under B whose correlationId is A. The excuse takes the whole operation by
its correlationId (M5693), for the principal that made the Succeeded alone (M5694); the deallocation that ties
the command to the restore is read whole by its correlationId, each of its events held to the conditions — a
Started under A begun before the command's success ties nothing (M5695). Measured by tests/unit/test_lift.py
and tests/unit/test_recovery_lift_tie.py."""
EXCUSE = "glorfindel/providers/azure/door_excuse.py"
WATCH = "glorfindel/recovery_watch.py"
_L = "tests/unit/test_lift.py"
_T = "tests/unit/test_recovery_lift_tie.py"

MUTANTS = [
    ("M5693", "the neutralization excused by the operationId of its Succeeded alone: its Started and Accepted, "
     "under the operationId its correlationId names, a third party's — the door says open on every restore "
     "(LEV3c, Q19)", EXCUSE,
     "    return frozenset({corr or op_id, op_id}), who\n", "    return frozenset({op_id}), who\n"),
    ("M5694", "the neutralization's operation excused whoever names it: another restore principal's gesture "
     "under the same operationId excused with it (LEV3c)", EXCUSE,
     '    return bool(ops) and str(g.get("operation_id") or "") in ops and bool(ids & who)\n',
     '    return bool(ops) and str(g.get("operation_id") or "") in ops\n'),
    ("M5695", "the deallocation read by the operationId of its Succeeded alone: its Started, under the "
     "correlationId, held to no condition — begun before the command's success, it ties (LEV3c, Q19)", WATCH,
     "            events = [*alone, *_whole_operation(alone, deallocations)]\n",
     "            events = alone\n"),
]

TESTS = {
    "M5693": f"{_L}::test_the_measured_neutralization_is_excused_whole_by_its_correlation_id "
             f"{_L}::test_the_door_does_not_say_open_for_the_measured_neutralization",
    "M5694": f"{_L}::test_another_principal_is_never_excused_for_the_neutralization",
    "M5695": f"{_T}::test_a_deallocation_in_the_measured_form_is_read_whole_by_its_correlation_id",
}
