"""INV5b (#1676): behind a quarantine whose verdict is unknown (the config unread), a pair gone or bypassed on an NSG
that governs the NIC said the NIC open (`open_nics`, « the IP is no longer blocked »), though the quarantine may cut
the IP off — an old path the condition `not ps` (L26) never covered, found by INV5's review. Unknown now
(`nics_unknown`, « quarantaine illisible »), the rules gone still named. M9026: the old path back; M9033: the rules
gone held, not said (the check « blocked »). M9027: INV5's `missing += off_gone` in the `for … else` dropped (the
review's finding 4: no mutant on it). Measured by the connector's tests in tests/unit/test_invariant_regressions.py.
"""
_VBL = "glorfindel/providers/azure/verify_block.py"
_R = "tests/unit/test_invariant_regressions.py::"
_OPEN = f"{_R}test_inv5b_a_pair_gone_or_bypassed_on_a_governing_nsg_behind_an_unknown_quarantine_never_says_the_nic_open"
_L1C = f"{_R}test_inv5_the_check_reads_the_rules_off_a_nic_behind_an_unknown_quarantine_beside_a_governing_one"
_UNKNOWN = ('                    undecided.append(short)\n'
            '                    unknown_why[short] = _Q_UNREAD\n')

MUTANTS = [
    ("M9026", "behind a quarantine whose verdict is unknown, a pair gone or bypassed on an NSG that governs the NIC "
              "says the NIC open: « the IP is no longer blocked », though the quarantine may cut it off (INV5b, the "
              "old path back)",
     _VBL, '                if short in q_unknown and holds in ("no", "group"):\n', "                if False:\n"),
    ("M9033", "the NIC behind an unknown quarantine said unknown, its rules gone held and not said: the check "
              "« blocked », nothing put back (INV5b)",
     _VBL, _UNKNOWN + "                    return False\n", _UNKNOWN + "                    return True\n"),
    ("M9027", "the block's rules off the NIC, read gone behind an unknown quarantine, dropped where the placement "
              "that governs it leaves the NIC unknown or open: said nowhere, never put back (INV5, the review's "
              "finding 4)",
     _VBL, "                else:\n                    missing += off_gone\n", "                else:\n"),
]

TESTS = {
    "M9026": f"{_OPEN}",
    "M9033": f"{_OPEN}",
    "M9027": f"{_L1C}",
}
