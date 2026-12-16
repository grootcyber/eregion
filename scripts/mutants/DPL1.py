"""DPL1 (#2046): the enquiry keeps its unfolding from one redraw to the next, as the dossier does. Each mutant takes a
piece back: the enquiry drawn folded at each redraw, read under the eyes of whoever reads it (M4554); the summary's
click no longer reaching the page's fold, the state never set (M4555); a card without an id kept open by the empty id
(M4556); the fold gone from the page's table of actions, the click dispatched to nothing (M4557). M4554–M4557,
measured by tests/unit/test_enquiry_learning.py."""
EC_JS = "eregion_console/static/enquiry_card.js"
GF_JS = "eregion_console/static/glorfindel.js"
_E = "tests/unit/test_enquiry_learning.py::"

MUTANTS = [
    ("M4554", "the enquiry drawn folded at each redraw (DPL1)", EC_JS,
     "  const open = id && _enquiryOpen.has(id) ? ' open' : '';\n",
     "  const open = '';\n"),
    ("M4555", "the summary's click no longer folds nor unfolds it (DPL1)", EC_JS,
     "  const fold = id ? ` ${_on('click', 'enquiryFold', id)}` : '';\n",
     "  const fold = '';\n"),
    ("M4556", "a card without an id kept open by the empty id (DPL1)", EC_JS,
     "  const open = id && _enquiryOpen.has(id) ? ' open' : '';\n",
     "  const open = _enquiryOpen.has(id) ? ' open' : '';\n"),
    ("M4557", "the fold gone from the page's table of actions (DPL1)", GF_JS,
     "  enquiryFold(id) { if (typeof id === 'string' && typeof _enquiryFold === 'function') _enquiryFold(id, _foldTo()); },",
     "  enquiryFold(id) { },"),
]

TESTS = {
    "M4554": _E + "test_the_enquiry_unfolded_stays_so_across_the_redraws_and_folded_stays_folded",
    "M4555": _E + "test_the_enquiry_unfolded_stays_so_across_the_redraws_and_folded_stays_folded",
    "M4556": _E + "test_the_enquiry_of_a_card_without_an_id_is_never_kept_open_nor_its_summary_a_fold",
    "M4557": _E + "test_the_fold_is_the_pages_action_kept_by_the_card_in_to_judge_and_in_its_window",
}
