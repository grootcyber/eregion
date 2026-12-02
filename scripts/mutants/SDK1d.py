"""SDK1d (#1529) covers legacy names, short marks and IPv6 block names in SDK captures."""
_A = "scripts/sdk_anonymize.py"
_F = "tests/unit/test_sdk_anonymize_forms.py"

MUTANTS = [
    ("M9270", "the 6-hex rule mark is mistaken for part of a name", _A,
     "[0-9a-f]{32}|[0-9a-f]{8}|[0-9a-f]{6}", "[0-9a-f]{32}|[0-9a-f]{8}"),
    ("M9271", "the 8-hex rule mark is mistaken for part of a name", _A,
     "[0-9a-f]{32}|[0-9a-f]{8}|[0-9a-f]{6}", "[0-9a-f]{32}|[0-9a-f]{6}"),
    ("M9272", "an unmarked IPv4 block keeps its VM name", _A,
     '        if names and not STAND_INS.fullmatch(names):\n',
     '        if names and not STAND_INS.fullmatch(names) and not (prefix.startswith(BLOCK_PREFIX) and not mark):\n'),
    ("M9273", "the old VM-suffixed isolation is left without name substitution", _A,
     '        if names and not STAND_INS.fullmatch(names):\n',
     '        if names and not STAND_INS.fullmatch(names) and prefix != "glorfindel-isolation-deny-all":\n'),
    ("M9274", "the 12-hex quarantine tag mark is left real", _A,
     "        out = ORIG_MARK.sub(lambda m: m[1] + self._short_mark(m[2].lower()), text)\n", "        out = text\n"),
    ("M9275", "the colon-form IPv6 address is left real", _A,
     '            fake = self.ipv6(address.replace("-", ":"))\n',
     '            fake = address if ":" in address else self.ipv6(address.replace("-", ":"))\n'),
    ("M9276", "the dashed IPv6 address is left real", _A,
     '            fake = self.ipv6(address.replace("-", ":"))\n',
     '            fake = self.ipv6(address) if ":" in address else address\n'),
    ("M9277", "a cut IPv6 block with the full address hash is unrecognized", _A,
     "[0-9a-f]{16}|[0-9a-f]{14}-b", "[0-9a-f]{14}-b"),
    ("M9278", "a dashed IPv6 name with multiple interpretations is accepted", _A,
     "    return candidates[0] if len(candidates) == 1 else None\n",
     "    return candidates[0] if candidates else None\n"),
    ("M9279", "the second cut IPv6 block with the shortened address hash is unrecognized", _A,
     "[0-9a-f]{16}|[0-9a-f]{14}-b", "[0-9a-f]{16}"),
    ("M9280", "a short real mark led by two zeros passes for a stand-in", _A,
     "    left = 2 if len(mark) <= 12 else 4\n", "    left = 4\n"),
]

TESTS = {
    "M9270": f"{_F}::test_unseen_rule_forms[mark-6]",
    "M9271": f"{_F}::test_unseen_rule_forms[mark-8]",
    "M9272": f"{_F}::test_unseen_rule_forms[unmarked-block]",
    "M9273": f"{_F}::test_unseen_rule_forms[unmarked-isolation]",
    "M9274": f"{_F}::test_unseen_quarantine_tag_mark",
    "M9275": f"{_F}::test_ipv6_block_address_is_replaced_and_checked[colon]",
    "M9276": f"{_F}::test_ipv6_block_address_is_replaced_and_checked[dashed]",
    "M9277": f"{_F}::test_unseen_rule_forms[ipv6-cut]",
    "M9278": f"{_F}::test_check_refuses_an_uncertain_ipv6_rule",
    "M9279": f"{_F}::test_unseen_rule_forms[ipv6-cut-second]",
    "M9280": f"{_F}::test_a_short_real_mark_led_by_zeros_never_passes_for_a_stand_in",
}
