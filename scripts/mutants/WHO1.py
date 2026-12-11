"""WHO1 (#1976): who made the operation, a field `who` of the control plane's card — glorfindel/caller_who.py,
`_card_who` in glorfindel/agent.py, `record(who=…)` in glorfindel/escalations.py. M6208–M6213: `who` put in the
store's dedup (two cards that fold today kept apart by their caller); `known` compared without lower case (an
operator named in capitals not known); `operator` and `glorfindel` inverted; the ids of `who` kept as the row
writes them; a summary card of several callers naming the first; the agent not handing `who` to the store.
Measured by tests/unit/test_activity_logs.py."""
WHO = "glorfindel/caller_who.py"
ESC = "glorfindel/escalations.py"
AGENT = "glorfindel/agent.py"
_T = "tests/unit/test_activity_logs.py"

MUTANTS = [
    ("M6208", "`who` put in the store's dedup: a caller that changes makes a new card (WHO1)", ESC,
     "                and escalation_type != THRESHOLD_TYPE\n            ):\n",
     "                and escalation_type != THRESHOLD_TYPE\n"
     "                and (e.get(\"who\") or None) == (who or None)\n            ):\n"),
    ("M6209", "`known` compared without lower case: an operator's object id in capitals not known (WHO1)", WHO,
     "    seen = {str(i).strip().lower() for i in ids if str(i or \"\").strip()}\n",
     "    seen = {str(i).strip() for i in ids if str(i or \"\").strip()}\n"),
    ("M6210", "`operator` and `glorfindel` inverted in `known` (WHO1)", WHO,
     "        return KNOWN_GLORFINDEL\n    if seen & NeverTarget.from_env().operators:\n        return KNOWN_OPERATOR\n",
     "        return KNOWN_OPERATOR\n    if seen & NeverTarget.from_env().operators:\n        return KNOWN_GLORFINDEL\n"),
    ("M6211", "the ids of `who` as the row writes them, not in lower case (WHO1)", WHO,
     "            \"oid\": caller[\"oid\"].lower(), \"app\": caller[\"app\"].lower()}\n",
     "            \"oid\": caller[\"oid\"], \"app\": caller[\"app\"]}\n"),
    ("M6212", "a summary card of several callers names the first, never says `several_callers` (WHO1)", WHO,
     "    one = len({_key(c) for c in callers}) <= 1\n", "    one = True\n"),
    ("M6213", "the agent does not hand `who` to the store: the card without its caller (WHO1)", AGENT,
     "            who=state.get(\"who\") if escalation_type == \"control_plane_change\" else None,",
     "            who=None,"),
]

TESTS = {f"M{n}": _T for n in range(6208, 6214)}
