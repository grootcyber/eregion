"""ACK1 (#1810): an activation's acknowledged reserves read under the readiness lock that writes their merge
(re-entrant, as `record_quarantine_refusal`'s since ISO36): two activations at once keep both sets, and a revoke
(the VM put back in human_only) is never written over by the set read before it. M2050, measured by the two
races between processes of tests/unit/test_locks.py.

r2 (the cross review): B1 — the reserves noted only while the file the mode was written in still says the VM
autonomous, read again under the readiness lock (`acknowledge_while_autonomous`, shared by the watch's queue and
`glorfindel activate`): M2053 (the mode not read), M2054 (read out of the lock). P1 — an erase that reads before
it writes, under the same lock: M2051 (`clear_quarantine_refusal`), M2052 (`revoke` by id)."""
RDY = "glorfindel/readiness.py"
_ERASE = "tests/unit/test_locks.py -k erase"
_DISARM = "tests/unit/test_config_queue.py tests/unit/test_cli.py -k disarm_beside"

MUTANTS = [
    ("M2050", "the acknowledged reserves read out of the lock that writes their merge: a revoke run between the "
              "read and the write is written over, the VM back in human_only keeps the reserves accepted "
              "before; two activations at once, one set lost (ACK1)", RDY,
     "    with _locked():\n        merged = sorted(",
     "    with contextlib.nullcontext():\n        merged = sorted("),
    ("M2051", "a quarantine refusal's erase read out of the lock that erases it: an old record by name migrated "
              "meanwhile to a homonym, an empty record of this VM's created, its name ambiguous (ACK1 r2, P1)", RDY,
     "    with _locked():\n        if _raw(resource_id).get(\"quarantine_refused\"):",
     "    with contextlib.nullcontext():\n        if _raw(resource_id).get(\"quarantine_refused\"):"),
    ("M2052", "a revoke by id read out of the lock that erases: an old record by name migrated meanwhile to a "
              "homonym, an empty record of this VM's created (ACK1 r2, P1)", RDY,
     "        with _locked():                # ACK1 r2 (P1)",
     "        with contextlib.nullcontext():  # ACK1 r2 (P1)"),
    ("M2053", "the reserves noted without reading the mode again: a disarm written between an activation's mode "
              "and its note left them acknowledged under human_only, a later activation never shown them "
              "(ACK1 r2, B1)", RDY,
     "        if configured == \"human_only\":\n            return False\n        acknowledge(ref, codes, by)",
     "        if configured == \"never\":\n            return False\n        acknowledge(ref, codes, by)"),
    ("M2054", "the mode read again out of the readiness lock: a disarm's revoke run between the read and the note, "
              "the note after it (ACK1 r2, B1)", RDY,
     "    with _locked():\n        try:\n            configured = load_glorfindel_config(cfg_path)",
     "    with contextlib.nullcontext():\n        try:\n            configured = load_glorfindel_config(cfg_path)"),
]
TESTS = {"M2050": "tests/unit/test_locks.py -k activation", "M2051": _ERASE, "M2052": _ERASE,
         "M2053": _DISARM, "M2054": _DISARM}
