"""ACK1 (#1810): an activation's acknowledged reserves read under the readiness lock that writes their merge
(re-entrant, as `record_quarantine_refusal`'s since ISO36): two activations at once keep both sets, and a revoke
(the VM put back in human_only) is never written over by the set read before it. M2050, measured by the two
races between processes of tests/unit/test_locks.py."""
RDY = "glorfindel/readiness.py"

MUTANTS = [
    ("M2050", "the acknowledged reserves read out of the lock that writes their merge: a revoke run between the "
              "read and the write is written over, the VM back in human_only keeps the reserves accepted "
              "before; two activations at once, one set lost (ACK1)", RDY,
     "    with _locked():\n        merged = sorted(",
     "    with contextlib.nullcontext():\n        merged = sorted("),
]
TESTS = {"M2050": "tests/unit/test_locks.py -k activation"}
