"""PRT3c (#1353): journalctl's vacuum admitted by the gate under its narrow form only, each value above a floor
(Jonathan, 30/11, « forme étroite + plancher »). Each mutant takes a piece back: the time's floor dropped, a
`--vacuum-time=1s` that erases everything given a motif (M8697); the size's floor dropped (M8698); the count of
files' floor lowered to one (M8699); an option given twice admitted (M8700); journalctl admitted under /usr/sbin and
/sbin too (M8701); the client's sensitive list no longer read for the narrow form (M8702).
M8697–M8702, measured by tests/unit/test_gate_exceptions.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
ALLOW = "glorfindel/gate_allowlist.py"
GX = "glorfindel/gate_exceptions.py"

_T = "tests/unit/test_gate_exceptions.py::"

MUTANTS = [
    ("M8697", "the time's floor dropped: --vacuum-time=1s, which erases everything, has a motif (PRT3c)", ALLOW,
     "        return m is not None and m[2] in TIME_UNITS and int(m[1]) * TIME_UNITS[m[2]] >= TIME_FLOOR\n",
     "        return m is not None and m[2] in TIME_UNITS and int(m[1]) * TIME_UNITS[m[2]] >= 1\n"),
    ("M8698", "the size's floor dropped: --vacuum-size=1K has a motif (PRT3c)", ALLOW,
     "        return m is not None and int(m[1]) * SIZE_UNITS[m[2]] >= SIZE_FLOOR\n",
     "        return m is not None and int(m[1]) * SIZE_UNITS[m[2]] >= 1\n"),
    ("M8699", "the count of files' floor lowered to one: --vacuum-files=1 has a motif (PRT3c)", ALLOW,
     "    return _COUNT.fullmatch(value) is not None and int(value) >= FILES_FLOOR\n",
     "    return _COUNT.fullmatch(value) is not None and int(value) >= 1\n"),
    ("M8700", "an option given twice admitted: --vacuum-time=14d --vacuum-time=14d has a motif (PRT3c)", ALLOW,
     "        if option in seen:\n            return False",
     "        if False:\n            return False"),
    ("M8701", "journalctl admitted under /usr/sbin and /sbin too, where it is not (PRT3c)", ALLOW,
     '    if folder not in JOURNAL_DIRS or name != "journalctl":\n',
     '    if folder not in PROGRAM_DIRS or name != "journalctl":\n'),
    ("M8702", "the client's sensitive list no longer read for journalctl's narrow form: a command it names has a "
     "motif (PRT3c)", GX,
     '        category = expected_sudo.sensitive(command, extra, skip=("logs",))\n',
     '        category = expected_sudo.sensitive(command, (), skip=("logs",))\n'),
]

TESTS = {
    "M8697": _T + "test_never_a_motif_outside_the_allowlist",
    "M8698": _T + "test_never_a_motif_outside_the_allowlist",
    "M8699": _T + "test_never_a_motif_outside_the_allowlist",
    "M8700": _T + "test_never_a_motif_outside_the_allowlist",
    "M8701": _T + "test_never_a_motif_outside_the_allowlist",
    "M8702": _T + "test_the_clients_sensitive_list_still_holds_journalctls_narrow_form",
}
