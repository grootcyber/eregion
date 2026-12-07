"""ISO6b (#1824): a blocked address's sessions cut only when the watch saw it log in (Q1 of 07/12, option 3),
that address alone, checked as L7's drain, its Run Command known to SID1; the proof a card announced held by the
watch, never read from the card. M2520–M2524, and M3820–M3823 for the review r1 (no account in the memory, the
breaker's replay, the door of the lift, an IPv6 zone refused), and M3830 for the CI's correction (the cut declared
an optional hook of the provider contract), measured by tests/unit/test_block_cut.py."""
CUT = "glorfindel/block_cut.py"
DRAIN = "glorfindel/providers/azure/block_drain.py"
SID1 = "glorfindel/providers/azure/own_run_command.py"
BREAKER = "glorfindel/action_breaker.py"
DOOR = "glorfindel/providers/azure/door_excuse.py"
DECLARED = "glorfindel/providers/declared.py"

MUTANTS = [
    ("M2520", "the brute force alone taken for a login: every blocked address's sessions cut, a login never seen "
              "(ISO6b, Q1: only on a sshd « Accepted » the correlation saw)", CUT,
     "    if row.get(\"Correlation\") == COMPROMISED:",
     "    if row.get(\"Correlation\") == COMPROMISED or row.get(\"FailedAttempts\"):"),
    ("M2521", "the cut without its address: every established session of the VM cut, the operator's own and the "
              "application's (ISO6b: that address alone)", DRAIN,
     "        f\"ss -K state established {flt} >/dev/null 2>&1\",",
     "        \"ss -K state established >/dev/null 2>&1\","),
    ("M2522", "a cut that did not hold leaves the block verified: refused, sessions left, a proof lost — the "
              "attacker logged in keeps the hand, no card says it (ISO6b, as L7's drain)", CUT,
     "    if verification.get(\"verified\") is not True or not which:\n        return verification",
     "    if True:\n        return verification"),
    ("M2523", "the cut of a block unknown to SID1: its own Run Command read as one outside any drain, a critical "
              "card for Glorfindel's own gesture (ISO6b)", SID1,
     "        if rid and (cuts := recorded_drains(entry)):\n            times.setdefault(rid, []).extend(cuts)",
     "        if rid and (cuts := recorded_drains(entry)):\n            pass"),
    ("M2524", "the proof held by a card's id read for another address: the approval of a card of the store "
              "(written by the console or the bot, SEC-B) cuts the sessions of an address never seen to log in "
              "(ISO6b)", CUT,
     "            and _same(entry[\"ip\"], ip)):",
     "            and True):"),
    # r1 (relecture 5.5 de la PR #1837)
    ("M3820", "the accounts of the logins seen kept in the block's outcome: a syslog line's text in the memory the "
              "model reads again, cycle after cycle (ISO6b r1, SEC-A3a: the card alone says them)", CUT,
     "            \"last_login_at\": max(times).isoformat() if times else \"\"}",
     "            \"last_login_at\": max(times).isoformat() if times else \"\", \"logins\": logins}"),
    ("M3821", "the breaker's replay blocks without the cut its card announced: an attacker logged in keeps the "
              "hand, and the block is verified (ISO6b r1)", BREAKER,
     "            if action == \"block_suspicious_ip\":       # ISO6b: the cut its card announced, on the proof "
     "held here",
     "            if False:"),
    ("M3822", "the door of the lift blind to a block's cuts: Glorfindel's own Run Command read as a third party's "
              "gesture, the lift held (ISO6b r1, LEV3)", DOOR,
     "              *(block_drains(str(iso.get(\"resource_id\") or \"\")) if blocks is None else blocks)]",
     "              ]"),
    ("M3823", "an IPv6 zone let into the cut's filter: `%x] or dst any or dst [::1` rewrites `ss`'s grammar, every "
              "session of the VM cut (ISO6b r1)", DRAIN,
     "    if \"%\" in str(ip):",
     "    if False:"),
    # the CI's correction: the cut declared in the provider contract
    ("M3830", "the cut left out of what the readiness says an adapter does not follow: a provider without it "
              "blocks an address seen to log in, its sessions never cut, and no reserve says it (ISO6b, CTR5)",
     DECLARED,
     "    \"drain_blocked_ip\": \"the cut of the sessions a blocked address holds open, after a login seen from it\",\n",
     ""),
]
_T = "tests/unit/test_block_cut.py"
TESTS = {"M2520": _T, "M2521": _T, "M2522": _T, "M2523": _T, "M2524": _T,
         "M3820": _T, "M3821": _T, "M3822": _T, "M3823": _T, "M3830": _T}
