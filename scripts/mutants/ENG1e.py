"""ENG1e (#1336): the reasons `glorfindel/agent.py` writes that never reach the model, in English — the
decisions of the control plane and of an identity, the cards beside the decision, their steps, a cycle that
raised; what reaches the model (an escalation's reason, copied into the outcome the memory's cycle keeps)
stays as written. Each mutant takes a piece back: the compromise read again by the text up to « : », so its
French form is said twice (M8613), or by its English mark alone (M8614); an unchecked login said twice
(M8615); the control plane's severity back in French (M8616), its French spacing (M8617), its quotes (M8618),
the rows of an unreadable reply (M8619); a cycle that raised said in French (M8620); the outcome that no
longer carries the escalation's reason, the path the reasons left French are read again by (M8621); a step
of the compromise's own card back in French (M8622); the English mark back in the escalation's reason, which
the memory keeps and the model reads again — what ENG1b had changed with no run end to end (M8623).
M8613–M8623; M8624 unused.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
AGENT = "glorfindel/agent.py"

_COR = "tests/unit/test_correlation.py::"
_FO = "tests/unit/test_french_output.py::"
_EN = f"{_FO}test_the_reasons_agent_writes_off_the_model_are_in_english"

MUTANTS = [
    ("M8613", "the compromise read by the text up to « : »: a reason filed in French says it twice (ENG1e)", AGENT,
     "    if said and not any(mark in reason for mark in _correlation_marks(said[0])):\n",
     '    if said and said[1].split(" :", 1)[0] not in reason:\n'),
    ("M8614", "the compromise read by its English mark alone: a card filed in French says it twice (ENG1e)", AGENT,
     '    return COMPROMISE_MARKS if etype == "account_compromised" else (UNCHECKED_MARK,)\n',
     '    return (COMPROMISE_MARKS[0],) if etype == "account_compromised" else (UNCHECKED_MARK,)\n'),
    ("M8615", "an unchecked login no longer read by its mark: said twice (ENG1e)", AGENT,
     '    return COMPROMISE_MARKS if etype == "account_compromised" else (UNCHECKED_MARK,)\n',
     '    return COMPROMISE_MARKS if etype == "account_compromised" else ()\n'),
    ("M8616", "the control plane's severity back in French (ENG1e)", AGENT,
     '    severity = "critical" if signal.get("severity") == "critical" else "medium" if incomplete else "high"\n',
     '    severity = "critique" if signal.get("severity") == "critical" else "moyenne" if incomplete else "haute"\n'),
    ("M8617", "the French spacing back on the control plane's card (ENG1e)", AGENT,
     "    what = f\"Control plane: {op}{f' ({status})' if status else ''} by {who}{where} on {target}.\"\n",
     "    what = f\"Control plane : {op}{f' ({status})' if status else ''} by {who}{where} on {target}.\"\n"),
    ("M8618", "the French quotes back around a value of an unreadable reply (ENG1e)", AGENT,
     '    return f"“{text}”"\n', '    return f"« {text} »"\n'),
    ("M8619", "the rows of an unreadable reply said in French again (ENG1e)", AGENT,
     '        carried.append(f"row {i}: " + ("; ".join(cols) if cols else "no column"))\n',
     '        carried.append(f"ligne {i} : " + ("; ".join(cols) if cols else "aucune colonne"))\n'),
    ("M8620", "a cycle that raised said in French again (ENG1e)", AGENT,
     '        f"Cycle interrupted ({stage}): {err} — the signal was not handled to the end, human triage required."\n',
     '        f"Cycle interrompu ({stage}) : {err} — le signal n\'a pas été traité jusqu\'au bout, triage humain requis."\n'),
    ("M8621", "the outcome no longer carries the escalation's reason: the memory's cycle would not say it (ENG1e)",
     AGENT,
     '            "reason": state["escalation_reason"],\n', '            "reason": "",\n'),
    ("M8622", "a step of the compromise's own card back in French (ENG1e)", AGENT,
     '            suggested_steps=["Change the account\'s password and revoke its SSH keys.",\n',
     '            suggested_steps=["Changer le mot de passe et révoquer les clés SSH du compte.",\n'),
    ("M8623", "the English mark back in a compromise's escalation reason: the model reads it again (ENG1e)", AGENT,
     '            f"{COMPROMISE_MARKS[1]} : brute force SSH puis connexion réussie depuis {ip} (compte : "\n',
     '            f"{COMPROMISE_MARKS[0]} : brute force SSH puis connexion réussie depuis {ip} (compte : "\n'),
]

TESTS = {
    "M8613": f"{_COR}test_a_reason_that_says_the_compromise_already_never_says_it_twice",
    "M8614": f"{_COR}test_a_reason_that_says_the_compromise_already_never_says_it_twice",
    "M8615": f"{_COR}test_an_unchecked_login_is_said_once_too",
    "M8616": _EN,
    "M8617": _EN,
    "M8618": _EN,
    "M8619": _EN,
    "M8620": _EN,
    "M8621": "tests/unit/test_cycle_line.py::test_an_escalation_s_reason_reaches_the_model_by_the_memory_s_cycle",
    "M8622": f"{_FO}test_no_product_file_reads_more_french_than_its_ceiling",
    "M8623": "tests/unit/test_cycle_line.py::test_a_compromise_s_escalation_gives_the_model_what_it_read_before_eng1b",
}
