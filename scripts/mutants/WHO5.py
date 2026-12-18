"""WHO5 (#2079): a card of the control plane says which injector made the operation. The watch writes `who.injector`,
the name of the injector's line, from the reading that gave `known` (M2355: none written; M2356: a second reading,
which could differ); the console's badge says it (M2357: « injector » alone). M2355, M2356, measured by
tests/unit/test_who_injector.py; M2357, by tests/unit/test_console_judge_who.py."""
CW = "glorfindel/caller_who.py"
JW = "eregion_console/static/judge_who.js"
_W = "tests/unit/test_who_injector.py::"
_C = "tests/unit/test_console_judge_who.py::"

MUTANTS = [
    ("M2355", "the card's injector never named (WHO5)", CW,
     '"status": str(row.get("ActivityStatusValue") or "").strip(),\n'
     '                  "known": k, "injector": _name(k, made)}',
     '"status": str(row.get("ActivityStatusValue") or "").strip(),\n'
     '                  "known": k, "injector": ""}'),
    ("M2356", "the card's injector read a second time, apart from known (WHO5)", CW,
     '"known": k, "injector": _name(k, made)}\n    return {**{k: fields[k]',
     '"known": k, "injector": _name(k, _injector(caller["oid"], caller["app"]))}\n    return {**{k: fields[k]'),
    ("M2357", "the injector's badge without its name (WHO5)", JW,
     "return _whoBadge('jw-inj', `injector · ${name}`, tip(_WHO_INJECTORS[name]));",
     "return _whoBadge('jw-inj', 'injector', tip(_WHO_INJECTORS[name]));"),
]

TESTS = {
    "M2355": _W + "test_the_card_names_orodruin_or_the_stratus_engine",
    "M2356": _W + "test_the_name_comes_from_the_reading_that_gave_known_never_a_second",
    "M2357": _C + "test_the_injector_badge_names_orodruin_or_the_stratus_engine",
}
