"""CTR2 (#1350): the register of the public contracts — a number each, the canonical fingerprint of
each one's shape held against its own table (tests/contracts/<contract>/empreintes.json), and samples
of today read by their readers (tests/unit/contracts.py, tests/unit/test_contracts.py).

M8685: the fingerprint that ignores a required field; M8686: a description counted (a false red);
M8687: a sample left unread; M8688: the table not read; M8689: a number without its line let through;
M8690: the freeze read on a 0.x; M8691: a method turned abstract unseen; M8692: an adapter that
refuses a call of the interface let through."""
REGISTER = "tests/unit/contracts.py"
_T = "tests/unit/test_contracts.py::"

MUTANTS = [
    ("M8685", "the canonical form of a schema drops `required`: a field turned required, or one no longer "
              "required, leaves the fingerprint as it was (CTR2)",
     REGISTER,
     "        if key in _ANNOTATIONS:\n            continue\n",
     "        if key in _ANNOTATIONS or key == \"required\":\n            continue\n"),
    ("M8686", "the descriptions and titles counted in a schema's fingerprint: a reworded description turns "
              "the contract red, a false red (CTR2)",
     REGISTER,
     '_ANNOTATIONS = frozenset({"description", "title", "$comment", "examples"})\n',
     '_ANNOTATIONS = frozenset({"$comment"})\n'),
    ("M8687", "only the first sample of a contract read: the others are never held against their readers "
              "(CTR2)",
     REGISTER,
     "    return sorted((Path(contracts_dir) / contract.name / SAMPLES).glob(contract.samples))\n",
     "    return sorted((Path(contracts_dir) / contract.name / SAMPLES).glob(contract.samples))[:1]\n"),
    ("M8688", "the table not read: the shape is compared to its own fingerprint, so a shape changed "
              "without its table is never red (CTR2)",
     REGISTER,
     "    if versions[number] != seen:\n",
     "    if seen != seen:\n"),
    ("M8689", "a number without its line in its table let through: the check reads the highest line "
              "instead (CTR2)",
     REGISTER,
     "    if number not in versions:\n",
     "    if not versions:\n"),
    ("M8690", "the freeze read from the release 0.x on: a contract's table may take a new line before "
              "the 1.0.0, and the rule said is the frozen one (CTR2)",
     REGISTER,
     "    return bool(major) and int(major.group()) >= 1\n",
     "    return bool(major) and int(major.group()) >= 0\n"),
    ("M8691", "a method of the interface turned abstract unseen by its fingerprint (CTR2)",
     REGISTER,
     '                         "abstract": bool(getattr(fn, "__isabstractmethod__", False))}\n',
     '                         "abstract": False}\n'),
    ("M8692", "an adapter that refuses a call the interface allows let through: only its abstract "
              "methods are checked (CTR2)",
     REGISTER,
     "            inspect.signature(getattr(cls, name)).bind(*lead, *positional, **named)\n",
     "            pass\n"),
]

TESTS = {
    "M8685": f"{_T}test_every_change_of_what_is_accepted_moves_the_fingerprint "
             f"{_T}test_each_contract_agrees_with_its_table",
    "M8686": f"{_T}test_what_only_says_never_moves_the_fingerprint "
             f"{_T}test_each_contract_agrees_with_its_table",
    "M8687": f"{_T}test_no_contract_directory_nothing_reads",
    "M8688": f"{_T}test_a_shape_changed_without_its_table_is_red",
    "M8689": f"{_T}test_a_number_without_its_line_is_red",
    "M8690": f"{_T}test_the_freeze_is_the_release_1_0_0 {_T}test_until_the_freeze_each_contract_stays_at_1_0",
    "M8691": f"{_T}test_the_interface_fingerprint_sees_abstract_methods_and_defaults "
             f"{_T}test_each_contract_agrees_with_its_table",
    "M8692": f"{_T}test_an_adapter_that_refuses_a_call_of_the_interface_is_said",
}
