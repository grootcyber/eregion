"""N1228b (#2206): a perimeter block behind an allow by application security group is not known, never « no » nor
« holds ». The deep run of 27/12, on unmutated code (I3, seed 687766040): the VM's own `-out`, aimed at a group nobody
is in and turned into an allow before the perimeter's pair, was read as one that covers the NIC; the card said the IP
no longer blocked on a NIC the perimeter cut off.

M10144 is the defect. M10145 is its opposite, the one that matters most: the doubt read as held. M10146 and M10147
look at one side of the rule only; M10148 calls « group » a view where an allow names the NIC for sure beside it.
M10149 loses what wasn't read behind a « group » (the subnet's NSG in M4867, re-anchored). The readers: M10150 the NIC
open again in the VM's check, M10151 the perimeter alone `True` on it, M10152 a NIC added since left out of what is
put back, M10153 INV5b's « undecided » lost.

M10174–M10183, the first review. M10174: the episode of a perimeter's pair put back kept open by the doubt on the VM's
other NIC (`perimeter_unread`): taken off again, it was said no more. The others: a perimeter read, an allow of a group
before it, said « illisible » — by the check (M10175), the « unverified » card (M10176), the drift card (M10177,
M10178), the « uncovered » card (M10179), the answer of a block (M10180, M10181); M10182 the opposite, one that could
not be read said read; M10183 the words of the same rules listed in another order, not the same."""
_PER = "glorfindel/providers/azure/perimeter.py"
_VBL = "glorfindel/providers/azure/verify_block.py"
_U = "tests/unit/test_perimeter_behind_a_group.py::"
_SAID = f"{_U}test_the_ip_is_never_said_unblocked_behind_an_allow_of_a_group"
_SEQ = ("tests/unit/test_invariant_regressions.py::"
        "test_n1228b_an_allow_of_a_group_before_the_perimeter_is_never_read_as_opening_the_nic")
_GROUP = '                if st == "present" and _only_for_a_group(rules, sure):\n'
_RAS = "glorfindel/reassert.py"
_SAI = "glorfindel/reassert_said.py"
_CAR = "glorfindel/reassert_cards.py"
_BLK = "glorfindel/providers/azure/blocks.py"
_AGAIN = f"{_U}test_the_pair_gone_again_is_said_again"
_WORDS = f"{_U}test_a_perimeter_behind_a_group_is_never_said_unreadable"
_DRIFT = f"{_U}test_a_drift_card_says_why_the_perimeter_is_not_known"
_BESIDE = f"{_U}test_the_block_says_why_beside_its_nics_read"
_ADDED = '                        if perimeter and t1 and self._perimeter_holds(cache, t1, ip, port) == "unknown":\n'

MUTANTS = [
    ("M10144", "an allow by application security group before the perimeter's pair read as one that covers the NIC: "
     "« no longer blocked » of an IP the perimeter cuts off (N1228b, the defect)", _PER,
     _GROUP, "                if False:\n"),
    ("M10145", "an allow by group before the perimeter's pair read as letting nothing through: the NIC said held, "
     "though it may be in the group (N1228b)", _PER,
     _GROUP + '                    st = "group"\n', _GROUP + '                    return "holds"\n'),
    ("M10146", "a group on the destination side not seen: the allow read as covering the NIC (N1228b)", _PER,
     '             or getattr(r, "destination_application_security_groups", None)}\n', "             }\n"),
    ("M10147", "a group on the source side not seen: the allow read as covering the NIC (N1228b)", _PER,
     'if getattr(r, "source_application_security_groups", None)\n             or getattr(r, "dest',
     'if (None)\n             or getattr(r, "dest'),
    ("M10148", "an allow that names the NIC for sure, beside one by group, forgotten: not known instead of open "
     "(N1228b)", _PER,
     '    return all(x["rule"].lower() in named for x in bypass)\n',
     '    return any(x["rule"].lower() in named for x in bypass)\n'),
    ("M10149", "a NIC's NSG whose allow is by tag, beside its other NSG behind a group: the unknown lost, the last "
     "one read wins (N1228b)", _PER,
     '            out = st if st == "unknown" or (st == "group" and out == "no") else out\n',
     '            out = st if st in ("unknown", "group") else out\n'),
    ("M10150", "the VM's check says the NIC open behind a perimeter that an allow by group precedes (N1228b)", _VBL,
     '                    (unsure if holds in ("unknown", "group") else open_nics).append(short)\n',
     '                    (unsure if holds == "unknown" else open_nics).append(short)\n'),
    ("M10151", "the perimeter alone: a NIC off its subnet, its own perimeter behind an allow by group, left out of the "
     "unread — `True` (N1228b)", _VBL,
     '                    unsure = [n for n, s in stand.items() if s in ("unknown", "group")]\n',
     '                    unsure = [n for n, s in stand.items() if s == "unknown"]\n'),
    ("M10152", "a NIC added since the block, its perimeter behind an allow by group, taken for one that couldn't be "
     "read: no rule of the block on it, never put back (N1228b)", _VBL,
     _ADDED, _ADDED.replace('== "unknown"', 'in ("unknown", "group")')),
    ("M10153", "behind a quarantine whose verdict is unknown, a perimeter an allow by group precedes answers for it: "
     "the quarantine's doubt unsaid (N1228b, INV5b)", _VBL,
     '                if short in q_unknown and holds in ("no", "group"):\n',
     '                if short in q_unknown and holds == "no":\n'),
    ("M10174", "a perimeter's pair put back beside a NIC whose own perimeter is not known: its episode kept open, the "
     "pair taken off again said no more (N1228b's review)", _RAS,
     '    doubt = verification.get("precedence_unknown") or verification.get("perimeter_unread")\n',
     '    doubt = verification.get("precedence_unknown")\n'),
    ("M10175", "the perimeter alone: a NIC's own perimeter read, an allow by group before it, said « illisible » by the "
     "check (N1228b's review)", _VBL,
     "                        blind = [n for n in unsure if n not in group]\n",
     "                        blind = list(unsure)\n"),
    ("M10176", "the « unverified » card of a block silent on a perimeter behind an allow by group: neither « read » nor "
     "what to do (N1228b's review)", _CAR,
     "    perimeter = _perimeter_said_unverified(verification, ip) + behind\n",
     "    perimeter = _perimeter_said_unverified(verification, ip)\n"),
    ("M10177", "a drift card: « not known on » a NIC, the allow and the group behind it unsaid (N1228b's review)", _SAI,
     '        tail += f" ({behind})" if behind else ""\n', ""),
    ("M10178", "a drift card, a NIC open beside: « the perimeter rule could not be read » of one that was (N1228b's "
     "review)", _SAI,
     "    blind, by_group = [n for n in unsure if n not in group], [n for n in unsure if n in group]\n",
     "    blind, by_group = list(unsure), []\n"),
    ("M10179", "the « uncovered » card leaves out the NIC beside it whose own perimeter an allow by group precedes "
     "(N1228b's review)", _RAS,
     "                      + behind_a_group(verification))\n", "                      )\n"),
    ("M10180", "the answer of a block names a NIC behind an allow by group « périmètre illisible » (N1228b's review)",
     _VBL, "group.get(n, 'périmètre illisible') if n in unsure", "'périmètre illisible' if n in unsure"),
    ("M10181", "the answer of a perimeter block, its check not concluded for a NIC behind an allow by group: « NICs "
     "unreadable » (N1228b's review)", _BLK,
     'resource_id) if check.get("perimeter_group") else ([], [], "")\n', 'resource_id) if False else ([], [], "")\n'),
    ("M10182", "a perimeter that could not be read, beside one behind an allow by group, said read: no « illisible » "
     "left (N1228b's review, the opposite)", _VBL,
     "                                if blind else f", "                                if len(blind) == len(unsure) else f"),
    ("M10183", "the allows and groups noted in the order Azure lists them: the same rules, other words, the card "
     "written again (N1228b's review)", _PER,
     '    names = sorted({x["rule"] for x in passing})\n', '    names = [x["rule"] for x in passing]\n'),
]

TESTS = {
    "M10144": f"{_SAID} {_SEQ}",
    "M10145": f"{_SAID} {_U}test_the_ip_is_never_said_held_where_the_nic_is_in_the_group",
    "M10146": f"{_SAID}",
    "M10147": f"{_SAID}",
    "M10148": f"{_U}test_an_allow_that_names_the_nic_beside_the_groups_still_opens_it",
    "M10149": f"{_U}test_what_isnt_read_stays_unknown_beside_a_group",
    "M10150": f"{_SAID} {_SEQ}",
    "M10151": f"{_U}test_a_perimeter_alone_never_concludes_on_a_nic_behind_a_group",
    "M10152": f"{_U}test_a_nic_added_since_behind_a_group_is_still_put_back",
    "M10153": f"{_U}test_behind_a_quarantine_it_cant_judge_the_nic_stays_undecided",
    "M10174": _AGAIN,
    "M10175": _WORDS,
    "M10176": _WORDS,
    "M10177": _DRIFT,
    "M10178": _DRIFT,
    "M10179": f"{_U}test_the_uncovered_card_names_the_nic_behind_a_group_too",
    "M10180": _BESIDE,
    "M10181": _BESIDE,
    "M10182": f"{_U}test_a_perimeter_that_could_not_be_read_keeps_its_words",
    "M10183": f"{_U}test_the_same_rules_in_another_order_are_the_same_words",
}
