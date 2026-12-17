"""WHO3 (#2063): a card of the control plane says who made the exercise — the injector named, purple; the marks of WHO2
and WSUB1 named, amber; folded, a line Window under Who (the run, a link, and the watch's phrase); « ⚠ outside any
window » when an injector made it on a real cycle, no window said. Each mutant takes one place back: the injector raw
again, grey (M2162); the marks raw (M2163); the line Window gone (M2164); the watch's phrase written raw (M2165); the
source not read, an exercise said outside any window (M2166); the store's line not read, To judge never saying it
(M2167); a group's line never saying it, the purple alone when folded (M2168, the review). M2162 to M2168, measured by
tests/unit/test_console_who_window.py."""
JW = "eregion_console/static/judge_who.js"
WV = "eregion_console/who_view.py"
_T = "tests/unit/test_console_who_window.py::"

MUTANTS = [
    ("M2162", "the injector raw again, grey — « unknown to this page » (WHO3)", JW,
     "  else if (known === 'injector') out.push(_whoBadge(..._WHO_INJECTOR));\n", ""),
    ("M2163", "the marks of WHO2 and WSUB1 raw again (WHO3)", JW,
     "  not_by_injector: ['jw-amb', '⚠ not the injector',", "  not_by_injector_: ['jw-amb', '⚠ not the injector',"),
    ("M2164", "the line Window gone, the run and the why only in the grey phrase (WHO3)", JW,
     "    + _whoWindow(w);\n", "    + '';\n"),
    ("M2165", "the watch's phrase written raw (WHO3)", JW,
     "title=\"${_attr(said)}\">${run ? '— ' : ''}${_attr(said)}</span>",
     "title=\"${_attr(said)}\">${run ? '— ' : ''}${said}</span>"),
    ("M2166", "the source not read: an injector's exercise said outside any window (WHO3)", WV,
     "    return True if src == \"real\" else None\n", "    return True\n"),
    ("M2167", "the store's line not read: To judge never says outside any window (WHO3)", WV,
     "    src = card[\"source\"] if \"source\" in card else by_id.get(str(card.get(\"id\") or \"\"))\n",
     "    src = card.get(\"source\")\n"),
    ("M2168", "a group's line never says its cards outside any window: the purple alone, folded (WHO3, the review)", JW,
     "  const outside = ws.filter(([c]) => c.who_outside === true).length;\n", "  const outside = 0;\n"),
]

TESTS = {
    "M2162": _T + "test_the_injector_purple_its_marks_amber_never_raw_never_green",
    "M2163": _T + "test_the_injector_purple_its_marks_amber_never_raw_never_green",
    "M2164": _T + "test_a_window_its_run_a_link_and_the_watchs_phrase_under_who_kept_in_the_sky",
    "M2165": _T + "test_everything_of_the_window_is_escaped",
    "M2166": _T + "test_outside_only_an_injector_on_a_real_cycle_without_a_window",
    "M2167": _T + "test_a_card_without_its_source_reads_its_line_in_the_store",
    "M2168": _T + "test_a_group_line_says_how_many_of_its_cards_are_outside_any_window",
}
