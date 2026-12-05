"""ISO12 (#1686, R-B18): a merged entry's perimeter pair judged by its precedence, as the perimeter block alone is,
said apart from the VM's verdict, and carded by the reassertion (docs/design/registre-isolation.md §4,
docs/design/reaffirmation.md). Each mutant puts back a way it could go wrong: M315 reads the merged pair by its
content alone again (its precedence never read: the subnet's other VMs reached, the check `True`, nothing said);
M316 reads the bypass and never says it; M317 says it in the check but never on the reassertion's card; M318 reads
its precedence unknown (its order unread) and says nothing, the pair taken for holding. Review r1 (c1): M216 reads
an allow by tag before the pair (its membership unread) and says nothing, the pair taken for holding; M217 cuts the
card's allows in two again, one allow before the VM's deny and the pair on one subnet NSG counted the perimeter's
alone — the VM reached, never named. Measured by tests/unit/test_perimeter_precedence.py (ISO12)."""
_VB = "glorfindel/providers/azure/verify_block.py"
_PER = "glorfindel/providers/azure/perimeter.py"
_CARDS = "glorfindel/reassert_cards.py"
_T = "tests/unit/test_perimeter_precedence.py::"

MUTANTS = [
    ("M315", "a merged entry's perimeter pair read by its content alone, its precedence never read: an allow before "
             "it reopens the subnet's other VMs, the check `True`, nothing said (ISO12, R-B18)",
     _VB, "                    pair = self._pair_precedence_said(cache, perimeter, ip, entry, list(targets.values()))\n",
     "                    pair = {}\n"),
    ("M316", "a merged entry's perimeter pair read bypassed, never said (ISO12, R-B18)",
     _PER, '            return {"perimeter_bypassed": bypass, **where}\n', "            return {}\n"),
    ("M317", "a merged entry's perimeter pair said bypassed by the check, never by the reassertion's card (ISO12)",
     _CARDS, '    return [f for f in verification.get("perimeter_bypassed") or [] if isinstance(f, dict)]\n',
     "    return []\n"),
    ("M318", "a merged entry's perimeter pair, its precedence unknown (its order unread), said nothing: taken for "
             "holding (ISO12, A0)",
     _PER, '        return {"perimeter_precedence_unknown": unknown, **where} if unknown else {}\n',
     "        return {}\n"),
    ("M216", "a merged entry's perimeter pair behind an allow by tag (its membership unread) said nothing: taken for "
             "holding (ISO12, review r1, A0)",
     _PER, '            return {"perimeter_precedence_unknown": [x["rule"] for x in unsure], '
           '"perimeter_maybe_shadowed_by": unsure,\n                    **where}\n',
     "            return {}\n"),
    ("M217", "the bypass card's allows cut in two again: one allow before the VM's deny and the perimeter pair on one "
             "subnet NSG counted the perimeter's alone, the VM reached never named (ISO12, review r1)",
     _CARDS, "    own = _own_bypassing(verification, ip) or []\n", "    own = [f for f in found if f not in perim]\n"),
]
_SAID = f"{_T}test_an_allow_before_a_merged_perimeter_pair_is_said_apart_and_carded"
TESTS = {
    "M315": _SAID,
    "M316": _SAID,
    "M317": _SAID,
    "M318": f"{_T}test_a_merged_pairs_precedence_unread_is_said_unknown_never_held",
    "M216": f"{_T}test_an_allow_by_tag_before_a_merged_pair_is_said_unknown_never_bypassed",
    "M217": f"{_T}test_one_allow_before_the_vms_block_and_the_pair_on_one_subnet_nsg_says_both",
}
