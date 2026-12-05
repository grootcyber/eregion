"""ISO12c (#1694, R-B18): the perimeter pair said as the flows go — what ISO12 left (docs/design/registre-isolation.md
§4, docs/design/reaffirmation.md). Each mutant puts back a way it went wrong: M253 never reads a customer's deny
before an allow (the allow said to bypass a pair it never reaches); M254 never reads the subnet's ranges (an allow
toward another subnet said to bypass); M255 reads an allow whose place in the subnet is unknown as outside it (the
pair taken for holding: a false « held »); M256 keeps the bypass card's text when the VM's side moved (it says the
VM held, the VM reached); M257 takes the `-out` deny's priority, unread, from the inbound one (an allow out before
it read after, the pair said holding); M342 closes a bypass card when the perimeter's side is unknown (a 429 on
the subnet's ranges said « holds again »); M343 strips the perimeter from a card that said both while it is unknown
(relecture r1). Measured by tests/unit/test_perimeter_said_true.py (ISO12c)."""
_PER = "glorfindel/providers/azure/perimeter.py"
_CARDS = "glorfindel/reassert_cards.py"
_T = "tests/unit/test_perimeter_said_true.py::"

MUTANTS = [
    ("M253", "a customer's deny before an allow never read: the allow said to bypass a perimeter pair it never "
             "reaches (ISO12c, R-B18)",
     _PER, "        shadowed = [f for f in shadowed if not _dropped_first(rules, f, ip, None)]\n",
     "        shadowed = list(shadowed)\n"),
    ("M254", "a perimeter pair's allows never read against the subnet it protects: an allow toward another subnet "
             "said to bypass it (ISO12c, R-B18)",
     _PER, "        if not shadowed or seen is None:\n            return shadowed\n",
     "        if True:\n            return shadowed\n"),
    ("M255", "an allow whose place in the subnet cannot be read taken for outside it: the perimeter pair said "
             "holding (ISO12c, A0)",
     _PER, "            if inside is not False:\n", "            if inside:\n"),
    ("M256", "the bypass card's text kept when the VM's side moved: it says the VM held, the VM reached (ISO12c)",
     _CARDS, '        if current.get("said_shape") != shape or current.get("reason") != reason:\n',
     "        if False:\n"),
    ("M257", "a perimeter pair's `-out` priority, unread, taken from its inbound deny: an allow out before it read "
             "after, the pair said holding (ISO12c, A0)",
     _PER, '        if isinstance(getattr(by_name.get(f"{rule}-out".lower()), "priority", None), int):\n',
     "        if True:\n"),
    ("M342", "a bypass card closed when the perimeter's side is unknown: a 429 on the subnet's ranges said « holds "
             "again » (ISO12c, r1)",
     _CARDS, "    if _perimeter_unknown(verification, ip) and (not found or any(_says_both(e) for e in cards)):\n",
     "    if False:\n"),
    ("M343", "a card that said the VM reached and the perimeter bypassed stripped of the perimeter while it is "
             "unknown (ISO12c, r1)",
     _CARDS, "    if _perimeter_unknown(verification, ip) and (not found or any(_says_both(e) for e in cards)):\n",
     "    if _perimeter_unknown(verification, ip) and not found:\n"),
]
TESTS = {
    "M253": f"{_T}test_an_allow_an_earlier_deny_drops_never_bypasses_the_merged_pair "
            f"{_T}test_an_allow_an_earlier_deny_drops_never_bypasses_the_perimeter_alone",
    "M254": f"{_T}test_an_allow_toward_no_address_of_the_subnet_never_bypasses_the_merged_pair "
            f"{_T}test_an_allow_toward_no_address_of_the_subnet_never_bypasses_the_perimeter_alone",
    "M255": f"{_T}test_an_allow_whose_place_in_the_subnet_cannot_be_read_is_said_unknown_never_held",
    "M256": f"{_T}test_the_card_says_the_vm_reached_once_its_own_deny_passes_after_the_allow "
            f"{_T}test_the_card_says_the_vm_held_again_once_its_own_deny_passes_first",
    "M257": f"{_T}test_the_out_priority_unread_never_reads_the_pair_held "
            f"{_T}test_the_out_priority_unread_on_the_perimeter_alone_is_unknown",
    "M342": f"{_T}test_the_subnet_ranges_unread_never_close_the_card_as_held "
            f"{_T}test_the_out_priority_unread_never_closes_the_card_as_held",
    "M343": f"{_T}test_the_out_priority_unread_keeps_the_perimeter_on_a_card_that_says_both",
}
