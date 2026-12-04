"""SDK1e (#1591): a disk Azure names `<vm>_OsDisk_1_<32 hex>` is replaced whole, and an ARM id naming
something real is refused by its path, never its value (scripts/sdk_anonymize.py).

M9689 drops the pass of the names holding 32 hex before the 32 hex: the disk's hex replaced alone, its
name half real, the capture refused again. M9690 says a tag's key in the path of a refused id: a word of
someone's in the message (`check` on a folder prints it). M9694 says any key of the path, `PATH_KEY` dropped:
a key that is an ARM id, or a name with a dash, above a real id said in the message. M9695 says the type of
an id's refused segment even when the anonymizer does not know it: the segment, a word of someone's in a
malformed id, said in the message (review r1).

Ranges handed by the Driver: M9689–M9690, M9694–M9695."""
_A = "scripts/sdk_anonymize.py"
_F = "tests/unit/test_sdk_anonymize_forms.py"

MUTANTS = [
    ("M9689", "a name holding 32 hex left to the 32 hex pass: Azure's OS disk half real, its id refused (SDK1e)", _A,
     '        out = _sub_all(out, self.hex_names, r"(?<![A-Za-z0-9])", r"(?![A-Za-z0-9])")\n', ""),
    ("M9690", "a tag's key said in the path of a refused ARM id: someone's word in the message (SDK1e)", _A,
     '            said = str(k) if not tags and PATH_KEY.fullmatch(str(k)) else "*"\n',
     '            said = str(k) if PATH_KEY.fullmatch(str(k)) else "*"\n'),
    ("M9694", "any key said in the path of a refused ARM id, PATH_KEY dropped: an id or a name in the message (SDK1e)", _A,
     '            said = str(k) if not tags and PATH_KEY.fullmatch(str(k)) else "*"\n',
     '            said = str(k) if not tags else "*"\n'),
    ("M9695", "the refused segment's type said even when unknown: someone's word in the message (SDK1e)", _A,
     '            return rtype if rtype in KINDS else "another type"\n',
     '            return rtype\n'),
]

TESTS = {
    "M9689": f"{_F}::test_a_disk_named_by_azure_with_32_hex_is_replaced_whole",
    "M9690": f"{_F}::test_an_arm_id_naming_something_real_is_refused_with_its_path_never_its_value",
    "M9694": f"{_F}::test_an_arm_id_naming_something_real_is_refused_with_its_path_never_its_value",
    "M9695": f"{_F}::test_a_refused_segment_of_a_type_the_anonymizer_does_not_know_is_said_another_type",
}
