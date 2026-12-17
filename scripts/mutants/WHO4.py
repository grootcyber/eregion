"""WHO4 (#2068): a follow-up of WHO3's review. On To judge's group line, « ⚠ N outside any window » back at the end,
after the addresses, where a loaded group's two lines cut it (M2311). M2311, measured by
tests/unit/test_console_who_window.py."""
JW = "eregion_console/static/judge_who.js"
_T = "tests/unit/test_console_who_window.py::"

MUTANTS = [
    ("M2311", "a group's line says outside any window last, cut on a loaded group (WHO4)", JW,
     "<span class=\"jw-lab\">who</span>${named}${away}`\n"
     "    + ` <span class=\"jw-dim\">· ${from}</span>${news}${before ?",
     "<span class=\"jw-lab\">who</span>${named}`\n"
     "    + ` <span class=\"jw-dim\">· ${from}</span>${news}${away}${before ?"),
]

TESTS = {
    "M2311": _T + "test_a_group_line_says_how_many_of_its_cards_are_outside_any_window",
}
