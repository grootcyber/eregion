"""ISO4c (#1607, after ISO4b): what a precedence unknown never silences — the NICs beside it. Each mutant takes back one
piece: the perimeter block's NICs off its subnet left unread under the doubt (M9818: a VM on two subnets, blocked on
one behind an allow by tag, its other NIC never said uncovered); the VM's NICs whose listing failed dropped from its
check under the doubt (M9819: `nics_unread`, no card names them); each NIC's why dropped there (M9820:
`nics_unknown`). M9821, the oracle: a NIC off the perimeter said uncovered only when no doubt stands beside it —
caught by the machine (I3: a NIC off the perimeter, nothing of ours on its way, the IP reaching it, no fault
played, is said uncovered; read on the fake's rules and flows, A0), and by its sequence frozen in
tests/unit/test_invariant_regressions.py (the machine finds it at 500 examples, not always at 60). Measured by
tests/unit/test_service_tags.py and, for M9821, that frozen sequence."""
VERIFY = "glorfindel/providers/azure/verify_block.py"
_UNIT = "tests/unit/test_service_tags.py"

MUTANTS = [
    ("M9818", "a perimeter block's NICs off its subnet left unread under its precedence unknown: a VM on two subnets, "
              "blocked on one behind an allow by tag, its other NIC never said uncovered (ISO4c)", VERIFY,
     "                if entry.get(\"scoped\") is False:     # the VM's NICs it doesn't cover (RB1, review)\n",
     "                if entry.get(\"scoped\") is False and not doubt:     # the VM's NICs it doesn't cover\n"),
    ("M9819", "the VM's NICs whose listing failed dropped from its check under a precedence unknown: `nics_unread` "
              "lost, no card names them (ISO4c)", VERIFY,
     "                return {**said_unknown, **said, **({\"error\": f\"the VM's NICs unreadable ({nics_unread}); \"\n",
     "                return {**said_unknown, **{k: v for k, v in said.items() if k != \"nics_unread\"}, **({} if "
     "said_unknown else {\"error\": f\"the VM's NICs unreadable ({nics_unread}); \"\n"),
    ("M9820", "each NIC's why dropped from the VM's check under a precedence unknown: `nics_unknown` lost (ISO4c)",
     VERIFY,
     "                return {**said_unknown, **said, **({\"error\": f\"the VM's NICs unreadable ({nics_unread}); \"\n",
     "                return {**said_unknown, **{k: v for k, v in said.items() if not k.startswith(\"nics_unknown\")}, "
     "**({\"error\": f\"the VM's NICs unreadable ({nics_unread}); \"\n"),
    ("M9821", "a NIC off the perimeter said uncovered only without a doubt beside it: under an allow by tag before "
              "the pair, said unread — caught by I3, on the fake's rules, and its frozen sequence (ISO4c, the oracle)", VERIFY,
     "                    if off:\n                        return {**doubt, \"verified\": False,",
     "                    if off and not doubt:\n                        return {**doubt, \"verified\": False,"),
]
TESTS = {"M9818": _UNIT, "M9819": _UNIT, "M9820": _UNIT,
         "M9821": "tests/unit/test_invariant_regressions.py -k iso4c"}
