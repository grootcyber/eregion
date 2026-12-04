"""SEC-A3b (#1391, Partie de #632): the corroboration, its core (docs/design/corroboration.md, §7). Each mutant takes
a piece back, and a disruptive action decided on a line the VM writes goes alone again, or the model reads the
verdict: the guard of `decide` gone (M4531); a verdict absent read as corroborated (M4532); a source that fails read
as corroborated (M4533); the verdict left in the signal the model reads (M4579); a query exempted by a mere mention
of a safe table, `in (Syslog | …)` included (M4580); the verdict never compared with the address and the VM the
action aims at (M4581); a key `corroboration` coming in kept on the signal (M4582); a joker on a safe name
exempted (`union Perf*`, M8890, the review's first round); no source declared made a card never approvable in one
click (M8891, Jonathan's decision of 30/11). M4531–M4533, M4579–M4582 (reserved by the design), M8890–M8891,
measured by tests/unit/test_corroboration.py."""
AGENT = "glorfindel/agent.py"
CORE = "glorfindel/corroboration.py"
QUERY = "glorfindel/corroboration_query.py"
_T = "tests/unit/test_corroboration.py::"

MUTANTS = [
    ("M4531", "the corroboration's guard gone from decide: a line the VM writes blocks alone (SEC-A3b)", "glorfindel/guards.py",     # POL1: _p(PROBATION) on the entry « corroboration »
     '_p(MODEL, PROBATION), "corroboration"),\n',
     '_p(PROBATION), "corroboration"),\n'),
    ("M4532", "a verdict absent read as corroborated (SEC-A3b)", CORE,
     "        return \"uncorroborated\", \"no verdict of corroboration for this detection: failed closed\"",
     "        return \"corroborated\", \"no verdict of corroboration for this detection: failed closed\""),
    ("M4533", "a source whose read fails read as corroborated (SEC-A3b)", CORE,
     "                got = [proof_source.Finding(\"unknown\", why=f\"its read failed (",
     "                got = [proof_source.Finding(\"corroborated\", why=f\"its read failed ("),
    ("M4579", "the verdict left in the signal the model reads (SEC-A3b)", AGENT,
     "            \"signal\": corroboration.strip(signal), \"corroboration\": corroboration.carried(signal),",
     "            \"signal\": {**signal, \"corroboration\": corroboration.carried(signal)}, "
     "\"corroboration\": corroboration.carried(signal),"),
    ("M4580", "a query exempted by a mere mention of a safe table, `in (Syslog | …)` included (SEC-A3b)", QUERY,
     "    try:\n        toks = tokens(query)\n",
     "    if any(t in (query or \"\") for t in SAFE_TABLES):\n        return False, \"mentions a safe table\"\n"
     "    try:\n        toks = tokens(query)\n"),
    ("M4581", "the verdict never compared with the VM and the address the action aims at (SEC-A3b)", CORE,
     ("    if not _same_vm(v.get(\"resource_id\"), rid):\n", "        if not aim or aim != v.get(\"ip\"):\n"),
     ("    if False:\n", "        if False:\n")),
    ("M4582", "a key `corroboration` coming in kept on the signal (SEC-A3b)", CORE,
     "    return {k: v for k, v in signal.items() if k != KEY}\n",
     "    return dict(signal)\n"),
    ("M8890", "a joker on a safe name exempted: `union Perf*` reads every Perf…_CL a VM fills (SEC-A3b)", QUERY,
     "        if self.text(i + 1) not in _AFTER_HEAD:\n", "        if False:\n"),
    ("M8891", "no source declared: a card never approvable in one click (SEC-A3b; Jonathan, 30/11)", CORE,
     "                out[id(row)] = verdict(\n                    \"unknown\", **base,",
     "                out[id(row)] = verdict(\n                    \"uncorroborated\", **base,"),
]
TESTS = {
    "M4531": f"{_T}test_an_sshd_line_without_its_proof_is_a_card_and_blocks_nothing",
    "M4532": f"{_T}test_no_verdict_is_a_card",
    "M4533": f"{_T}test_a_source_that_fails_is_unknown_never_corroborated",
    "M4579": f"{_T}test_the_message_the_model_reads_is_the_same_to_the_byte_with_and_without_a_verdict",
    "M4580": f"{_T}test_a_mere_mention_of_a_safe_table_exempts_nothing",
    "M4581": f"{_T}test_a_verdict_for_another_vm_is_held",
    "M4582": f"{_T}test_a_key_corroboration_in_a_signal_of_runs_is_taken_off_and_never_read",
    "M8890": f"{_T}test_a_joker_on_a_safe_name_exempts_nothing",
    "M8891": f"{_T}test_an_sshd_line_without_its_proof_is_a_card_and_blocks_nothing",
}
