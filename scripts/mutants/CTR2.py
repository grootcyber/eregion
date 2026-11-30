"""CTR2 (#1350): the register of the public contracts — a number each, the canonical fingerprint of
each one's shape held against its own table (tests/contracts/<contract>/empreintes.json), and samples
of today read by their readers (tests/unit/contracts.py, tests/unit/test_contracts.py).

M8685: the fingerprint that ignores a required field; M8686: a description counted (a false red);
M8687: a sample left unread; M8688: the table not read; M8689: a number without its line let through;
M8690: the freeze read on a 0.x; M8691: a method turned abstract unseen; M8692: an adapter that
refuses a call of the interface let through. Second round (the review of 30/11): M8693: the return
type ignored; M8694: a default of the interface that starts to say « verified », caught by the
adapter's sample; M8695: the samples at the bounds of the signals left unread; M8696: a parameter's
type ignored."""
REGISTER = "tests/unit/contracts.py"
INTERFACE = "glorfindel/providers/interface.py"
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
     "    return sorted({path for pattern in contract.samples for path in where.glob(pattern)})\n",
     "    return sorted({path for pattern in contract.samples for path in where.glob(pattern)})[:1]\n"),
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
    ("M8693", "what a method of the interface returns left out of its fingerprint: `-> str` turned "
              "`-> dict` unseen (CTR2)",
     REGISTER,
     '        members[name] = {"kind": kind, "params": _params(fn), "returns": _returns(fn),\n',
     '        members[name] = {"kind": kind, "params": _params(fn), "returns": None,\n'),
    ("M8694", "a default of the interface that starts to claim: verify_release says verified where it "
              "said no claim — the fingerprint does not see a body, the adapter's sample does (CTR2)",
     INTERFACE,
     '        return {"verified": None, "method": "not_implemented"}\n',
     '        return {"verified": True, "method": "not_implemented"}\n'),
    ("M8695", "the samples at the bounds of the signals never read: a bound or a form tightened unseen "
              "(CTR2)",
     REGISTER,
     '             ("*.jsonl", "*.bornes.json")),\n',
     '             ("*.jsonl",)),\n'),
    ("M8696", "a parameter's type left out of the interface's fingerprint: `since: float` turned `str` "
              "unseen (CTR2)",
     REGISTER,
     "    return [[p.name, p.kind.name, _annotation(p.annotation), None if p.default is p.empty else repr(p.default)]\n",
     "    return [[p.name, p.kind.name, None, None if p.default is p.empty else repr(p.default)]\n"),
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
    "M8691": f"{_T}test_the_interface_fingerprint_sees_abstract_methods_defaults_and_types "
             f"{_T}test_each_contract_agrees_with_its_table",
    "M8692": f"{_T}test_an_adapter_that_refuses_a_call_of_the_interface_is_said",
    "M8693": f"{_T}test_the_interface_fingerprint_sees_abstract_methods_defaults_and_types "
             f"{_T}test_each_contract_agrees_with_its_table",
    "M8694": f"{_T}test_the_adapter_samples_hold_the_interface",
    "M8695": f"{_T}test_the_signal_samples_at_the_bounds_are_admitted_or_refused_as_recorded "
             f"{_T}test_no_contract_directory_nothing_reads",
    "M8696": f"{_T}test_the_interface_fingerprint_sees_abstract_methods_defaults_and_types "
             f"{_T}test_each_contract_agrees_with_its_table",
}
