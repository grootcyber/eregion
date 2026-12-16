"""T0I1 (#2039): the T0's guard no longer takes a gesture of the injector itself — its preparation probes, a
Run Command on the VM before its T0 — for the watch's first sight of the attack (analysis/containment.py
`by_injector`, `first_sight`), WHO2's `who` written on the watch's line (glorfindel/agent.py
`_write_debug_record`) and kept by the console's slim cycle (eregion_console/api.py `_slim_cycle`); the report's
median said when no T0 is believed (`_median_said`); the reason in English for Dagorlad
(eregion_console/indicators.py `t0_confronted`). M2382–M2389: the probe still taken for a sight; any caller
left out; the reason in French in the console; several callers left out; a line without `who` left out; a
slim cycle's truthy mark taken; the report's « no incident contained alone » again; the watch's line without
`who`. Measured by tests/unit/test_containment.py, tests/unit/test_indicators.py and
tests/unit/test_who_injector.py."""
CT = "analysis/containment.py"
IND = "eregion_console/indicators.py"
AGENT = "glorfindel/agent.py"
_CT = "tests/unit/test_containment.py"
_IND = "tests/unit/test_indicators.py"
_WHO = "tests/unit/test_who_injector.py"

MUTANTS = [
    ("M2382", "the injector's probe before its T0 still taken for the watch's first sight: refused (T0I1)", CT,
     "        if by_injector(rec):\n            continue\n",
     ""),
    ("M2383", "every caller left out of the first sight, an operator's Run Command too: the guard gone (T0I1)", CT,
     "    return who.get(\"known\") == INJECTOR and SEVERAL_CALLERS not in marks\n",
     "    return SEVERAL_CALLERS not in marks\n"),
    ("M2384", "the console asks the report's French: Dagorlad says the reason in French again (T0I1)", IND,
     "        received=index.received(run[\"run_id\"]), lang=\"en\")",
     "        received=index.received(run[\"run_id\"]))"),
    ("M2385", "lines naming several callers left out as the injector's: the unknown believed (T0I1)", CT,
     "    return who.get(\"known\") == INJECTOR and SEVERAL_CALLERS not in marks\n",
     "    return who.get(\"known\") == INJECTOR\n"),
    ("M2386", "a line without `who` (the 15/12's, a signal from inside the VM) left out: the guard gone (T0I1)", CT,
     "    if not isinstance(who, dict):\n        return False\n",
     "    if not isinstance(who, dict):\n        return True\n"),
    ("M2387", "a slim cycle's mark read truthy: a text « true » left out of the first sight (T0I1)", CT,
     "        return rec.get(\"by_injector\") is True       # a console's slim cycle\n",
     "        return bool(rec.get(\"by_injector\"))       # a console's slim cycle\n"),
    ("M2388", "the report says « no incident contained alone » beside « 1 of 2 » when no T0 is believed (T0I1)", CT,
     "    if not untimed:\n        return \"**—** (aucun incident contenu seul)\"\n",
     "    if True:\n        return \"**—** (aucun incident contenu seul)\"\n"),
    ("M2389", "the watch's line without `who`: the injector's probe a first sight again (T0I1)", AGENT,
     "(\"autonomy_gate\", \"cycle_error\", \"telemetry_gaps\", \"who\") if state.get(k)})",
     "(\"autonomy_gate\", \"cycle_error\", \"telemetry_gaps\") if state.get(k)})"),
]

TESTS = {"M2382": _CT, "M2383": _CT, "M2384": _IND, "M2385": _CT, "M2386": _CT, "M2387": _CT, "M2388": _CT,
         "M2389": _WHO}
