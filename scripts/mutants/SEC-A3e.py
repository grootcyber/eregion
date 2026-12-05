"""SEC-A3e (#1699): the audit channel's table shown on a card as a hint, never a proof
(docs/design/corroboration.md, §3.9, §6.1 ter, §7). Each mutant loosens the strict reading: an address found as a
substring of the line (M4537); the account not compared (M4538); the 2 s tolerance taken off (M4539); the real uid
not compared — a setuid makes a hint (M4584); the enriched part read as fields (M4585). M327, M328 reserved,
given back. After the review r1: the cards filed after an action that ran alone — the floor's (store_cycle) and
the compromise's (verify_action) — lose the hint (M345, two edits, each caught alone too); the card turned
`uncorroborated_signal` by the wait loses it (M346). Measured by tests/unit/test_audit_hint.py, which reads the
hint returned and the cards written (A0)."""
AGENT = "glorfindel/agent.py"
WAIT = "glorfindel/corroboration_wait.py"
SOURCE = "glorfindel/audit_source.py"
RECORD = "glorfindel/audit_record.py"
_T = "tests/unit/test_audit_hint.py::"

MUTANTS = [
    ("M4537", "an address found as a substring of the line, not in its field (SEC-A3e)", SOURCE,
     "    return address(rec.msg.get(\"addr\")) == ip                # M4537\n",
     "    return f\"addr={ip}\" in rec.line\n"),
    ("M4538", "the account of the record not compared to the detection's (SEC-A3e)", SOURCE,
     "    return untrusted(rec.msg.get(\"acct\")) == account         # M4538\n",
     "    return True\n"),
    ("M4539", "the 2 s tolerance taken off: a record at any instant is this one's (SEC-A3e)", SOURCE,
     "    return abs(at - wanted) <= TOLERANCE_S                   # M4539\n",
     "    return True\n"),
    ("M4584", "the real uid not compared: a setuid by an account without privilege makes a hint (SEC-A3e)", SOURCE,
     "    return number(rec.outer.get(\"uid\")) == 0 and number(rec.outer.get(\"euid\")) == 0   # M4584\n",
     "    return number(rec.outer.get(\"euid\")) == 0\n"),
    ("M4585", "the enriched part read as fields: auditd's interpretation taken for the kernel's (SEC-A3e)", RECORD,
     "            raw = raw[:i]                           # M4585\n",
     "            raw = raw.replace(sep, \" \")\n"),
    ("M345", "the cards filed after an action that ran alone (the floor's, the compromise's) without the hint (SEC-A3e)",
     AGENT,
     ("            attribution=_card_attribution(signal), audit_hint=_audit_hint(signal),     # SEC-A3e: B3a's login\n",
      "            ceiling=_card_ceiling(state), audit_hint=_audit_hint(signal),     # SEC-A3e: a hint, never a proof\n"),
     ("            attribution=_card_attribution(signal),\n",
      "            ceiling=_card_ceiling(state),\n")),
    ("M346", "the card turned uncorroborated by the wait loses its hint (SEC-A3e)", WAIT,
     "            corroboration=field, audit_hint=card.get(\"audit_hint\") or None,     # SEC-A3e: kept, a hint\n",
     "            corroboration=field,\n"),
]
TESTS = {
    "M4537": f"{_T}test_a_brute_force_s_failures_are_counted_by_their_address_field",
    "M4538": f"{_T}test_an_account_created_is_matched_on_its_account",
    "M4539": f"{_T}test_the_instant_is_compared_within_two_seconds",
    "M4584": f"{_T}test_a_setuid_by_an_account_without_privilege_makes_no_hint",
    "M4585": f"{_T}test_a_field_only_in_the_enriched_part_makes_no_hint",
    "M345": f"{_T}test_the_floor_s_and_the_compromise_s_cards_say_the_hint_and_nothing_else_moves",
    "M346": f"{_T}test_a_card_turned_uncorroborated_keeps_its_hint",
}
