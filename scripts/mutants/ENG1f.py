"""ENG1f (#1414): protect the readiness text copied into the cycle's escalation outcome."""

MUTANTS = [
    ("M8931", "the readiness hold is translated where the model reads it back (ENG1f)", "glorfindel/readiness.py",
     '"message": "préparation pas encore contrôlée"', '"message": "readiness not checked yet"'),
]

TESTS = {
    "M8931": "tests/unit/test_readiness.py::test_the_gate_messages_kept_in_cycle_memory_are_unchanged",
}
