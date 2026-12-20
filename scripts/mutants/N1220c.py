"""N1220c (#2106): a pair of ours written in our quarantine NSG while its tag was off (read as the NIC's own, N1220a),
the tag back — the NIC read under our quarantine, altered: uncovered and nothing more, the pair there or not. Taken off
once its card was acknowledged, « no worse than its card »: the VM open again unsaid (L1, the night of 20/12, seed
373809783).

M4515–M4517 of the lot's range (M4518–M4519 left free)."""
VERIFY = "glorfindel/providers/azure/verify.py"
_G = "tests/unit/test_glorfindel.py"
_GONE = f"{_G}::test_a_pair_in_our_altered_quarantine_says_its_rules_gone"
_RV = "tests/unit/test_reassert_verified.py"
_SAID = f"{_RV}::test_a_pair_in_our_quarantine_taken_off_after_its_card_is_said_again"

_BARE = ("                uncovered.append(t0[\"nic_short\"])\n"
         "                bare += [] if unknown else [t0]\n"
         "            else:\n")
_VIEWS = "                                                    for v in self._nic_nsg_views(t0)} | _quarantine_view(t0)\n"
_OWN = "            if p.get(\"kind\") == \"quarantine\" and where in quarantines.get(nic, ()):\n"

MUTANTS = [
    ("M4515", "a NIC under our altered quarantine never answers for what is gone: a pair written there taken off "
              "once its card was acknowledged reads the same — the VM open again unsaid (L1, N1220c)", VERIFY, _BARE,
     "                uncovered.append(t0[\"nic_short\"])\n"
     "            else:\n"),
    ("M4516", "our quarantine NSG never governs the NIC for its pair: the pair gone from it never said (L1, N1220c)",
     VERIFY, _VIEWS, "                                                    for v in self._nic_nsg_views(t0)}\n"),
    ("M4517", "the quarantine's own denies read as a pair: an emptied quarantine says them gone beside its own "
              "« altered » (N1220c)", VERIFY, _OWN, "            if False:\n"),
]

TESTS = {
    "M4515": f"{_GONE} {_SAID}",
    "M4516": f"{_GONE} {_SAID}",
    "M4517": _GONE,
}
