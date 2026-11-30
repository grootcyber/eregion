"""SEC-A3a (#1361): the bounds of the correlation, the first lot of the corroboration (#632,
docs/design/corroboration.md §7). The mutant takes the bound back: the service and the account a
« session opened … by » line names recopied whole into the reason of `SessionOrigin` (M4530).
M4530, measured by tests/unit/test_correlation.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
COR = "glorfindel/correlation.py"

_T = "tests/unit/test_correlation.py::"

MUTANTS = [
    ("M4530", "the bound removed: a session line's service and account recopied whole into the reason (SEC-A3a)",
     COR,
     '            out.append({"via": p["service"][:NAME_KEPT], "origin": "", "at": when,\n'
     '                        "by": by[:NAME_KEPT] or "le système"})\n',
     '            out.append({"via": p["service"], "origin": "", "at": when,\n'
     '                        "by": by or "le système"})\n'),
]

TESTS = {
    "M4530": _T + "test_a_service_and_account_of_10_000_characters_are_bounded_in_the_reason",
}
