"""JUG8 (#1977; Jonathan 11/12, on a mockup, « La source en tête »): a card of the control plane says its source first.
The last 24 hours counted as seen — a burst of a stolen token said new on its first card only (M6202); the address
seen for any caller (M6203); an exercise making an address seen (M6204); /api/to-judge without `who_seen` (M6205);
the line Who taken from under a card's head (M6206); Glorfindel's identity said by its mark only (M6207); a card
judged a real threat making its address seen (M7957, relecture 1).
M6202–M6207 and M7957, measured by tests/unit/test_who_view.py and tests/unit/test_console_judge_who.py."""
WV = "eregion_console/who_view.py"
API = "eregion_console/api.py"
JC_JS = "eregion_console/static/judge_card.js"
JW_JS = "eregion_console/static/judge_who.js"
_V = "tests/unit/test_who_view.py::"
_W = "tests/unit/test_console_judge_who.py::"

MUTANTS = [
    ("M6202", "the last 24 hours counted as seen: a burst said new on its first card only (JUG8)", WV,
     '    return {"address_cards": len(before), "new_address": not any(u <= t - RECENT for u in before)}\n',
     '    return {"address_cards": len(before), "new_address": not before}\n'),
    ("M6203", "an address seen for any caller (JUG8)", WV,
     "    return (k, ip, t) if k and ip and t is not None else None\n",
     '    return ("", ip, t) if k and ip and t is not None else None\n'),
    ("M6204", "an exercise makes an address seen (JUG8)", WV,
     '        if not isinstance(e, dict) or e.get("source") == "exercise":\n',
     "        if not isinstance(e, dict):\n"),
    ("M6205", "/api/to-judge without who_seen (JUG8)", API,
     "lambda: _with_watch_titles(with_seen(with_dossiers(esc_module.to_judge(start))))",
     "lambda: _with_watch_titles(with_dossiers(esc_module.to_judge(start)))"),
    ("M6206", "the line Who taken from under a card's head (JUG8)", JC_JS,
     "${head}${who ? _whoLine(c) : (o.line ? _jcTarget(c) : '')}",
     "${head}${o.line ? _jcTarget(c) : ''}"),
    ("M6207", "Glorfindel's identity said by its mark only (JUG8)", JW_JS,
     "  const glorfindel = known === 'glorfindel' || marks.includes('glorfindel_identity');\n",
     "  const glorfindel = marks.includes('glorfindel_identity');\n"),
    ("M7957", "a card judged a real threat makes its address seen (JUG8)", WV,
     '        if e.get("verdict") in _NOT_SEEN:\n',
     '        if e.get("verdict") == "unsure":\n'),
]
TESTS = {
    "M6202": _V + "test_an_address_seen_only_in_the_last_day_is_new_on_each_card_of_the_burst",
    "M6203": _V + "test_another_caller_or_another_address_is_new_the_key_is_the_watchs",
    "M6204": _V + "test_an_exercise_never_makes_an_address_seen",
    "M6205": _V + "test_to_judge_and_the_state_carry_who_seen_from_every_card_of_the_store",
    "M6206": _W + "test_folded_who_what_does_under_its_head_detect_only_in_it",
    "M6207": _W + "test_the_badges_blue_for_the_operator_red_for_glorfindel_amber_to_look_never_green",
    "M7957": _V + "test_a_card_judged_a_real_threat_or_unsure_never_makes_its_address_seen",
}
