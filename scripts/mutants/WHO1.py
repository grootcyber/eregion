"""WHO1 (#1976): who made the operation, a field `who` of the control plane's card — glorfindel/caller_who.py,
`_card_who` in glorfindel/agent.py, `record(who=…)` in glorfindel/escalations.py. M6208–M6214: `who` put in `record`'s fold (the store's, for a
card that folds: two cards of one kind kept apart by their caller — a control-plane card never folds there, AL1);
`known` compared without lower case (an operator named in capitals not known); `operator` and `glorfindel`
inverted; the ids of `who` kept as the row writes them; a summary card of several callers naming the first; the
agent not handing `who` to the store; the address of the call put in the RulePoller's identity of an operation
(the dedup of these cards: two lines of one operation from two addresses, two cards); M6215: `known` said on
the lines of one operation that name several callers (a badge on the last line's caller); M6216: `at` says a
word out of schema as a time (CPT1c: « Exceptions »).
Measured by tests/unit/test_activity_logs.py."""
DR = "glorfindel/detection_rules.py"
WHO = "glorfindel/caller_who.py"
ESC = "glorfindel/escalations.py"
AGENT = "glorfindel/agent.py"
_T = "tests/unit/test_activity_logs.py"

MUTANTS = [
    ("M6208", "`who` put in `record`'s fold, in general: a card that folds kept apart by its caller (WHO1)", ESC,
     "                and escalation_type != THRESHOLD_TYPE\n            ):\n",
     "                and escalation_type != THRESHOLD_TYPE\n"
     "                and (e.get(\"who\") or None) == (who or None)\n            ):\n"),
    ("M6209", "`known` compared without lower case: an operator's object id in capitals not known (WHO1)", WHO,
     "    seen = {str(i).strip().lower() for i in ids if str(i or \"\").strip()}\n",
     "    seen = {str(i).strip() for i in ids if str(i or \"\").strip()}\n"),
    ("M6210", "`operator` and `glorfindel` inverted in `known` (WHO1)", WHO,
     "        return KNOWN_GLORFINDEL, None\n    if seen & NeverTarget.from_env().operators:\n"
     "        return KNOWN_OPERATOR, None\n",
     "        return KNOWN_OPERATOR, None\n    if seen & NeverTarget.from_env().operators:\n"
     "        return KNOWN_GLORFINDEL, None\n"),
    ("M6211", "the ids of `who` as the row writes them, not in lower case (WHO1)", WHO,
     "            \"oid\": caller[\"oid\"].lower(), \"app\": caller[\"app\"].lower()}\n",
     "            \"oid\": caller[\"oid\"], \"app\": caller[\"app\"]}\n"),
    ("M6212", "a summary card of several callers names the first, never says `several_callers` (WHO1)", WHO,
     "    one = len({_key(c) for c in callers}) <= 1\n", "    one = True\n"),
    ("M6213", "the agent does not hand `who` to the store: the card without its caller (WHO1)", AGENT,
     "            who=state.get(\"who\") if escalation_type == \"control_plane_change\" else None,",
     "            who=None,"),
    ("M6214", "the address of the call in an operation's identity: its lines from two addresses, two cards (WHO1)",
     DR,
     "                                for k in (\"CorrelationId\", \"OperationNameValue\", \"_ResourceId\"))\n",
     "                                for k in (\"CorrelationId\", \"OperationNameValue\", \"_ResourceId\",\n"
     "                                          \"CallerIpAddress\"))\n"),
    ("M6215", "`known` said on lines naming several callers: a badge on the last line's caller (WHO1)", WHO,
     "        k, made = (\"\", None) if several else _known((caller",
     "        k, made = _known((caller"),
    ("M6216", "`at` says a word out of schema as a time: « Exceptions » where the console reckons a date (WHO1)",
     WHO,
     "    return text if text[:4].isdigit() else \"\"\n",
     "    return text\n"),
]

TESTS = {f"M{n}": _T for n in range(6208, 6217)}
