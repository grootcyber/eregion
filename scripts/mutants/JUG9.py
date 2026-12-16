"""JUG9 (Jonathan 16/12, the card « NSG changed outside Glorfindel »: HAPPENED said the same words twice, white then
grey): a card of the control plane or of an identity writes its reason as its explanation followed by its severity; the
grey line goes when the reason already holds it. Each mutant takes a piece back: the card of To judge says them twice
again (M7953); a tile's details say them twice again (M7954); an explanation the reason does not hold, never shown
(M7955). M7953–M7955, measured by tests/unit/test_console_judge_card.py."""
JC_JS = "eregion_console/static/judge_card.js"
GF_JS = "eregion_console/static/glorfindel.js"
_C = "tests/unit/test_console_judge_card.py::"

MUTANTS = [
    ("M7953", "HAPPENED says a detection's words twice in its card (JUG9)", JC_JS,
     "  const explanation = c.explanation && !String(c.reason || '').includes(String(c.explanation).trim())\n",
     "  const explanation = c.explanation && c.explanation !== c.reason\n"),
    ("M7954", "a tile's details say a detection's words twice (JUG9)", GF_JS,
     "  const explanation = e.explanation && !String(e.reason || '').includes(String(e.explanation).trim())\n",
     "  const explanation = e.explanation && e.explanation !== e.reason\n"),
    ("M7955", "an explanation the reason does not hold never shown (JUG9)", JC_JS,
     "  const explanation = c.explanation && !String(c.reason || '').includes(String(c.explanation).trim())\n",
     "  const explanation = false\n"),
]
TESTS = {
    "M7953": _C + "test_happened_says_a_detections_words_once",
    "M7954": _C + "test_a_cards_body_in_its_window_says_them_once_too",
    "M7955": _C + "test_happened_says_a_detections_words_once",
}
