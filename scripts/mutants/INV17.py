"""INV17 (#2088): a NIC read uncovered says the rules its isolation's state records gone from an NSG that governs it —
an inbound deny turned into a group's, then the pair taken off, both read « the NIC uncovered » and nothing more: the
second « no worse than its card », the VM open again unsaid (L1, the deep run of 19/12, seed 798709393).

M1585–M1588 of the lot's range."""
VERIFY = "glorfindel/providers/azure/verify.py"
CARDS = "glorfindel/reassert_cards.py"
_R = "tests/unit/test_invariant_regressions.py"
_SEQ = f"{_R}::test_inv17_an_isolation_turned_then_taken_off_is_said_again"
_G = "tests/unit/test_glorfindel.py"
_GONE = f"{_G}::test_an_uncovered_nic_says_the_rules_of_its_pair_gone"
_BESIDE = f"{_G}::test_an_uncovered_nic_beside_an_unreadable_one_says_only_its_own_rules_gone"
_RA = "tests/unit/test_reassert.py::test_an_isolation_turned_then_taken_off_is_said_again"

_GONE_LINE = "            gone = self._recorded_gone(resource_id, vm_name, bare, cache)\n"
_RETURN = "                    **({\"missing_rules\": gone} if gone else {}),\n"

MUTANTS = [
    ("M1585", "an uncovered NIC's rules gone never read: a deny turned, then the pair taken off, said the same — the "
              "VM open again unsaid (L1, INV17)", VERIFY, _GONE_LINE, "            gone = []\n"),
    ("M1586", "every NIC answers for what is gone beside an uncovered one: a held NIC's stale placement said gone "
              "(INV17)", VERIFY, _GONE_LINE,
     "            gone = self._recorded_gone(resource_id, vm_name, targets, cache)\n"),
    ("M1587", "the rules gone said only when no other NIC is unreadable (INV17)", VERIFY, _RETURN,
     "                    **({\"missing_rules\": gone} if gone and not unreadable else {}),\n"),
    ("M1588", "an isolation's episode compares only its NICs, never its rules: a deny turned then the pair taken off "
              "reads « no worse than its card » (L1, INV17)", CARDS,
     "    return {str(x) for f in (\"uncovered_nics\", \"missing_rules\", \"held_missing\") for x in v.get(f) or []}\n",
     "    return {str(x) for f in (\"uncovered_nics\",) for x in v.get(f) or []}\n"),
]

TESTS = {
    "M1585": f"{_SEQ} {_GONE}",
    "M1586": _BESIDE,
    "M1587": _BESIDE,
    "M1588": f"{_SEQ} {_RA}",
}
