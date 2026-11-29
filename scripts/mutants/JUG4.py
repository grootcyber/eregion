"""JUG4 (#1298): a batch's outcome in To judge leaves by itself, never over a card (Jonathan, 29/11, « Seul après
10 s, toujours »). Each mutant takes a piece back: the outcome that never leaves (M8329), an old timer that takes a
newer outcome away (M8330), an outcome that stays a minute (M8331), its ✕ that does nothing (M8332), in the sky the
outcome over the list's cards again (M8333). M8329–M8333, measured by tests/unit/test_console_batch_result.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
GF_JS = "eregion_console/static/glorfindel.js"
GF_HTML = "eregion_console/static/glorfindel.html"

_T = "tests/unit/test_console_batch_result.py::"

MUTANTS = [
    ("M8329", "a batch's outcome that never leaves: its timer never set (JUG4)", GF_JS,
     "  setTimeout(() => { if (B.result === result) { B.result = null; _batchRender(where); } }, _BATCH_SHOWN_MS);\n", ""),
    ("M8330", "an old batch's timer that takes a newer outcome away (JUG4)", GF_JS,
     "setTimeout(() => { if (B.result === result) {", "setTimeout(() => { if (true) {"),
    ("M8331", "an outcome that stays a minute, not 10 s (JUG4)", GF_JS,
     "const _BATCH_SHOWN_MS = 10000;", "const _BATCH_SHOWN_MS = 60000;"),
    ("M8332", "the outcome's ✕ that does nothing (JUG4)", GF_JS,
     "_batch[where].result) { _batch[where].result = null; _batchRender(where); } },", "_batch[where].result) { _batchRender(where); } },"),
    ("M8333", "in the sky, the outcome over the list's cards again (JUG4)", GF_HTML,
     "  body.sky-full #judge-list .judge-batch-result { position: relative; background: var(--bg1); }",
     "  body.sky-full #judge-list .judge-batch-result { position: sticky; bottom: 0; background: var(--bg1); }"),
]

TESTS = {
    "M8329": f"{_T}test_an_outcome_leaves_by_itself_after_10_s_never_a_newer_one",
    "M8330": f"{_T}test_an_outcome_leaves_by_itself_after_10_s_never_a_newer_one",
    "M8331": f"{_T}test_an_outcome_leaves_by_itself_after_10_s_never_a_newer_one",
    "M8332": f"{_T}test_its_close_takes_it_away_at_once",
    "M8333": f"{_T}test_in_the_sky_the_outcome_stays_in_the_list_s_flow",
}
