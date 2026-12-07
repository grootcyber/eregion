"""ISO6b (#1824): a blocked address's sessions cut only when the watch saw it log in (Q1 of 07/12, option 3),
that address alone, checked as L7's drain, its Run Command known to SID1; the proof a card announced held by the
watch, never read from the card. M2520–M2524, measured by tests/unit/test_block_cut.py."""
CUT = "glorfindel/block_cut.py"
DRAIN = "glorfindel/providers/azure/block_drain.py"
SID1 = "glorfindel/providers/azure/own_run_command.py"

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
]
_T = "tests/unit/test_block_cut.py"
TESTS = {"M2520": _T, "M2521": _T, "M2522": _T, "M2523": _T, "M2524": _T}
