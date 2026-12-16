"""JUG10 (Jonathan 16/12, the card « Create forensic snapshot 62% »: « sacrée longue carte », the « less » at the
bottom, the dossier huge, HAPPENED unreadable, Glorfindel under it, and by To judge a card folded unfolded again; on a
mockup, « Une carte qui se lit »: A, the fact then the notes; a card never opened, unfolded, the fold kept). Each
mutant takes a piece back: Happened above Glorfindel again (M2252); the dossier unfolded in the card (M2253); « ▾ less »
at the bottom only (M2254); a line of To judge unfolding a card the operator folded (M2255); « ▾ less » that forgets
the operator folded it (M2256); the window opened by To judge unfolding its card whatever (M2257); the watch's notes one
block again (M2258); folded, the card saying the first note — a rule's ceiling — not the fact (M2259).
M2252–M2259, measured by tests/unit/test_console_judge_card.py and tests/unit/test_dossier_console.py."""
JC_JS = "eregion_console/static/judge_card.js"
GF_JS = "eregion_console/static/glorfindel.js"
_C = "tests/unit/test_console_judge_card.py::"
_D = "tests/unit/test_dossier_console.py::"

MUTANTS = [
    ("M2252", "HAPPENED above Glorfindel again (JUG10)", JC_JS,
     "    : `<dt>Glorfindel</dt><dd>${_jcGlorfindel(c, oor)}</dd>`\n"
     "      + `<dt>Happened</dt><dd>${_targetNote(c, vmName)}${addrs}${_jcHappened(c)}${since}${enquiry}</dd>`;\n",
     "    : `<dt>Happened</dt><dd>${_targetNote(c, vmName)}${addrs}${_jcHappened(c)}${since}${enquiry}</dd>`\n"
     "      + `<dt>Glorfindel</dt><dd>${_jcGlorfindel(c, oor)}</dd>`;\n"),
    ("M2253", "the dossier unfolded in the card, three screens (JUG10)", JC_JS,
     "  const dossier = typeof _dossierNote === 'function' ? _dossierNote(c, true) : '';\n",
     "  const dossier = typeof _dossierNote === 'function' ? _dossierNote(c) : '';\n"),
    ("M2254", "« ▾ less » at the bottom only (JUG10)", JC_JS,
     "${who ? _whoLine(c) : (o.line ? _jcTarget(c) : '')}${und}${open ? more : ''}${untimed}",
     "${who ? _whoLine(c) : (o.line ? _jcTarget(c) : '')}${und}${untimed}"),
    ("M2255", "a line of To judge unfolds a card the operator folded (JUG10)", JC_JS,
     "  if (!_jcFolded.has(`w|${id}`)) _jcOpen.add(`w|${id}`);\n",
     "  _jcOpen.add(`w|${id}`);\n"),
    ("M2256", "« ▾ less » that forgets the operator folded it (JUG10)", JC_JS,
     "  if (_jcOpen.has(k)) { _jcOpen.delete(k); _jcFolded.add(k); }",
     "  if (_jcOpen.has(k)) { _jcOpen.delete(k); }"),
    ("M2257", "the window opened by To judge unfolds its card whatever (JUG10)", GF_JS,
     "  if (focusId) _jcFocus(focusId);\n",
     "  if (focusId) _jcOpen.add('w|' + focusId);\n"),
    ("M2258", "the watch's notes one block again (JUG10)", JC_JS,
     "  const parts = String(reason || '').split(/\\. — (?=\\p{Lu})/u);\n",
     "  const parts = [String(reason || '')];\n"),
    ("M2259", "folded, the card says the first note, not the fact (JUG10)", JC_JS,
     "  const fact = _jcFact(c), gist = fact || c.reason || c.explanation || '';\n",
     "  const fact = _jcFact(c), gist = c.reason || c.explanation || '';\n"),
]
TESTS = {
    "M2252": _C + "test_unfolded_glorfindel_first_happened_the_fact_then_the_notes_the_dossier_folded",
    "M2253": _D + "test_the_judge_card_folded_shows_the_line_unfolded_the_detail_and_without_one_nothing",
    "M2254": _C + "test_less_at_the_top_too_and_the_operators_fold_kept_whatever_the_way",
    "M2255": _C + "test_less_at_the_top_too_and_the_operators_fold_kept_whatever_the_way",
    "M2256": _C + "test_less_at_the_top_too_and_the_operators_fold_kept_whatever_the_way",
    "M2257": _C + "test_the_page_opens_its_window_by_the_operators_fold_and_shows_the_notes_in_full",
    "M2258": _C + "test_the_watchs_notes_one_by_one_where_it_glued_them",
    "M2259": _C + "test_folded_the_card_says_the_fact_not_the_first_note",
}
