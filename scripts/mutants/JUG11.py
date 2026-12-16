"""JUG11 (the relectures of JUG9 and JUG10): an explanation the reason holds, with a space or a line feed on its edges,
said twice again in a card (M1602) or in a tile's details (M1604); a tile's details that never show an explanation
the reason does not hold — the pendant in glorfindel.js of M7955 (M1603); « ▸ all » always shown, even where every
note holds in its two lines (M1605). M1602–M1605, measured by tests/unit/test_console_judge_card.py."""
JC_JS = "eregion_console/static/judge_card.js"
GF_JS = "eregion_console/static/glorfindel.js"
_C = "tests/unit/test_console_judge_card.py::"

MUTANTS = [
    ("M1602", "a card says twice an explanation with spaces on its edges (JUG11)", JC_JS,
     "  const explanation = c.explanation && !String(c.reason || '').includes(String(c.explanation).trim())\n",
     "  const explanation = c.explanation && !String(c.reason || '').includes(String(c.explanation))\n"),
    ("M1603", "a tile's details never show an explanation the reason does not hold (JUG11)", GF_JS,
     "  const explanation = e.explanation && !String(e.reason || '').includes(String(e.explanation).trim())\n",
     "  const explanation = false\n"),
    ("M1604", "a tile's details say twice an explanation with spaces on its edges (JUG11)", GF_JS,
     "  const explanation = e.explanation && !String(e.reason || '').includes(String(e.explanation).trim())\n",
     "  const explanation = e.explanation && !String(e.reason || '').includes(String(e.explanation))\n"),
    ("M1605", "« ▸ all » always shown, every note holding in its two lines (JUG11)", JC_JS,
     "    fits.push([more, notes.every(n => n.scrollHeight <= n.clientHeight + 1)]);\n",
     "    fits.push([more, false]);\n"),
]
TESTS = {
    "M1602": _C + "test_an_explanation_with_spaces_on_its_edges_is_still_said_once",
    "M1603": _C + "test_a_cards_body_in_its_window_says_them_once_too",
    "M1604": _C + "test_an_explanation_with_spaces_on_its_edges_is_still_said_once",
    "M1605": _C + "test_all_only_where_a_note_is_cut_measured_once_drawn",
}
