"""JUG5 (#1303): a card's « to judge ▸ » in a tile's details opens the card to judge, in the sky too (Jonathan, 29/11, on
Imladris: the click did nothing — the bubble opened behind the details' window, SKY6's way for a line of To judge). Each
mutant takes a piece back: the card's opener sending to the bubble again (M8341), a line of To judge in the sky no
longer opening its tile's bubble (M8342), the line's action out of the page's table (M8343). M8341–M8343, measured by
tests/unit/test_console_sky_lists.py and tests/unit/test_judge_console.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
GF_JS = "eregion_console/static/glorfindel.js"

MUTANTS = [
    ("M8341", "a card's « to judge ▸ » in a tile's details sending to the bubble behind the window, in the sky (JUG5)", GF_JS,
     "function openJudgeCard(escId) {\n",
     "function openJudgeCard(escId) {\n  if (_skyFull() && typeof InfraSkyDraw !== 'undefined') { const r = _tileOfCard(escId); if (r) { InfraSkyDraw.pinTo({ a: r.key }); return; } }\n"),
    ("M8342", "a line of To judge in the sky opening its card, not its tile's bubble (JUG5)", GF_JS,
     "  if (_skyFull() && typeof InfraSkyDraw !== 'undefined') { const r = _tileOfCard(escId); if (r) { InfraSkyDraw.pinTo({ a: r.key }); return; } }\n  openJudgeCard(escId);\n",
     "  openJudgeCard(escId);\n"),
    ("M8343", "a line of To judge that does nothing: its action out of the page's table (JUG5)", GF_JS,
     "  openJudgeLine,                                  // a line of TO JUDGE: in the sky its tile's bubble, else its card (JUG5)\n", ""),
]

TESTS = {
    "M8341": "tests/unit/test_console_sky_lists.py::test_a_line_of_to_judge_or_of_the_feed_opens_its_tile_s_bubble_in_the_sky",
    "M8342": "tests/unit/test_console_sky_lists.py::test_a_line_of_to_judge_or_of_the_feed_opens_its_tile_s_bubble_in_the_sky",
    "M8343": "tests/unit/test_judge_console.py::test_a_line_of_to_judge_opens_its_card",
}

# JUG6 (#1304; Jonathan 29/11, « Une seule fenêtre »): the card's own window gone (M8341 with it) — a line of To judge
# opens its VM's window, on its card, in the sky its tile pinned behind it.
_JUG6 = {
    "M8342": ("a line of To judge in the sky leaving its tile unpinned behind its VM's window (JUG5, JUG6)", GF_JS,
              "  if (r && _skyFull() && typeof InfraSkyDraw !== 'undefined') InfraSkyDraw.pinTo({ a: r.key });\n", ""),
    "M8343": (None, GF_JS, "  openJudgeLine,                                  // a line of TO JUDGE: its VM's window, on its card (JUG5, JUG6)\n", ""),
}
MUTANTS = [(m[0], _JUG6[m[0]][0] or m[1], *_JUG6[m[0]][1:]) if m[0] in _JUG6 else m for m in MUTANTS if m[0] != "M8341"]
TESTS.pop("M8341", None)
TESTS["M8342"] = "tests/unit/test_console_sky_lists.py::test_a_line_of_to_judge_opens_its_vms_window_and_one_of_the_feed_its_tile_s_bubble_in_the_sky"
