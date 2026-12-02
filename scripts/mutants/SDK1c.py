"""SDK1c (#1521): the anonymization of the bench's capture replaces the three forms it refused on 02/12,
never refusing less elsewhere (scripts/sdk_anonymize.py; tests/unit/test_sdk_anonymize_forms.py).

The tags: M9230 keeps every key Eregion's prefix opens (`eregion-owner`) — the closed list widened back;
M9231 keeps a kept key's value as it is (`eregion-target`'s, a bench's id); M9232 takes a tag's keys for
words of the structure — the leak check blind to a tag key left real.
The known fields: M9233 lets a CustomScript extension's `script` (a long base64) through to the check —
the capture refused again.
The marks: M9234 accepts only the marks of the NICs named in the same file — a rule's listing, its NIC
read elsewhere, refused again; M9235 accepts the mark of an id naming something real; M9236 leaves the
names of a NIC never met in a rule of Glorfindel; M9237 the check blind to them.
After the review (r1): M9252 keeps a tag's value for an ARM id it only holds, beside someone's words;
M9253 keeps any key Glorfindel's prefix opens; M9254 reads a rule of Glorfindel in lowercase only.

Ranges handed by the Orchestre: M9230–M9237, M9252–M9254."""
_A = "scripts/sdk_anonymize.py"
_F = "tests/unit/test_sdk_anonymize_forms.py"

MUTANTS = [
    ("M9230", "a tag key kept by Eregion's prefix alone: `eregion-owner`, someone's key, left real (SDK1c)", _A,
     "        if real.lower() in KEPT_TAG_KEYS or OUR_TAG_KEY.fullmatch(real.lower()):\n",
     '        if real.lower().startswith(("managed-by", "glorfindel-", "eregion-", "always-on")):\n'),
    ("M9231", "a kept tag key's value left as it is: the bench's id under `eregion-target` written out (SDK1c)", _A,
     "        if in_tags and not (value.lower() in SAFE_TAG_VALUES or ARM_ID.fullmatch(value)):\n",
     "        if in_tags and not (value.lower() in SAFE_TAG_VALUES or ARM_ID.fullmatch(value)\n"
     "                            or low in KEPT_TAG_KEYS or OUR_TAG_KEY.fullmatch(low)):\n"),
    ("M9232", "a tag's keys taken for words of the structure: a tag key left real passes the leak check (SDK1c)",
     _A, "            if not tags:\n                yield str(k)\n", "            yield str(k)\n"),
    ("M9233", "a CustomScript extension's `script` not replaced: the VM's capture refused again (SDK1c)", _A,
     '"customdata": "c3RhbmQtaW4=",\n                "script": "c3RhbmQtaW4="}\n',
     '"customdata": "c3RhbmQtaW4="}\n'),
    ("M9234", "a NIC's mark accepted only from an id in the same file: a rule's listing refused again (SDK1c)", _A,
     "    marks = _stand_in_marks(captures)\n    for name, cap in captures.items():\n"
     "        text = json.dumps(cap, ensure_ascii=False)\n",
     "    for name, cap in captures.items():\n        text = json.dumps(cap, ensure_ascii=False)\n"
     "        marks = _stand_in_marks({name: cap})\n"),
    ("M9235", "the mark of an id naming something real accepted by the check (SDK1c)", _A,
     "    return {mk for nic_id in ids if _id_of_stand_ins(nic_id) for mk in _marks(nic_id)}\n",
     "    return {mk for nic_id in ids for mk in _marks(nic_id)}\n"),
    ("M9236", "the names of a NIC never met left in a rule of Glorfindel, beside its stand-in mark (SDK1c)", _A,
     "        return OUR_RULE.sub(self._our_rule, out)\n", "        return out\n"),
    ("M9237", "the check blind to a rule of Glorfindel naming something real (SDK1c)", _A,
     '            ("a rule of Glorfindel naming something real",\n'
     "             any(not STAND_INS.fullmatch(m.group(2).lower()) for m in OUR_RULE.finditer(text))),\n", ""),
    ("M9252", "a tag's value kept for an ARM id it only holds: someone's words beside it written out (SDK1c r1)",
     _A, "        if in_tags and not (value.lower() in SAFE_TAG_VALUES or ARM_ID.fullmatch(value)):\n",
     "        if in_tags and not (value.lower() in SAFE_TAG_VALUES or ARM_ID.search(value)):\n"),
    ("M9253", "any tag key Glorfindel's prefix opens kept as written: `glorfindel-owner-<someone>` (SDK1c r1)", _A,
     "        if real.lower() in KEPT_TAG_KEYS or OUR_TAG_KEY.fullmatch(real.lower()):\n",
     '        if real.lower() in KEPT_TAG_KEYS or real.lower().startswith("glorfindel-"):\n'),
    ("M9254", "a rule of Glorfindel in capitals not read as ours: its names left real, the check blind (SDK1c r1)",
     _A, '(?![0-9a-fA-F])", re.IGNORECASE)\n', '(?![0-9a-fA-F])")\n'),
]
TESTS = {
    "M9230": f"{_F}::test_the_bench_s_tag_keys_are_kept_by_a_closed_list_and_their_values_replaced",
    "M9231": f"{_F}::test_the_bench_s_tag_keys_are_kept_by_a_closed_list_and_their_values_replaced",
    "M9232": f"{_F}::test_a_tag_key_left_real_is_a_leak",
    "M9233": f"{_F}::test_the_vm_s_ssh_key_custom_data_and_extension_script_come_out_as_stand_ins",
    "M9234": f"{_F}::test_a_rule_naming_a_nic_met_in_another_file_is_recomputed_and_check_says_it_clean",
    "M9235": f"{_F}::test_a_mark_of_an_id_naming_something_real_never_passes_the_check",
    "M9236": f"{_F}::test_a_rule_naming_a_nic_never_met_gets_stand_ins_never_the_real_mark",
    "M9237": f"{_F}::test_check_refuses_a_rule_of_glorfindel_that_names_something_real",
    "M9252": f"{_F}::test_a_tag_value_holding_an_arm_id_beside_words_is_free_text",
    "M9253": f"{_F}::test_glorfindel_s_tags_keep_their_key_their_mark_replaced",
    "M9254": f"{_F}::test_a_rule_of_glorfindel_written_in_capitals_gets_stand_ins_and_check_reads_it",
}
