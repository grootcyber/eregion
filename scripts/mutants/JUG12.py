"""JUG12 (#2047, the minor remarks of five relectures): RESPONSE without a median counts those contained alone without
a time, its reason only when every one has its T0 refused (M2983, M2984); Runs reads its reason from the server's count
(M2985), counted on the runs contained alone without a time only (M2986); a card exactly a day before is still of the
burst (M2987); the store read once a request (M2988); « maybe » where a card's kept entries cannot settle it (M2989);
the watch's notes all read before any « ▸ all » is written (M4558), measured again on a width that changes without the
window's (M4559); the dossier's fold read from the page, never a flip (M2399), and the enquiry's (M3344).
M2983–M2989, M4558, M4559, M2399, M3344."""
INJ = "eregion_console/static/injector.js"
IND = "eregion_console/indicators.py"
WV = "eregion_console/who_view.py"
API = "eregion_console/api.py"
UND = "eregion_console/static/judge_undecided.js"
JC = "eregion_console/static/judge_card.js"
DOS = "eregion_console/static/dossier_card.js"
ENQ = "eregion_console/static/enquiry_card.js"
_D = "tests/unit/test_dagorlad_contain_tiles.py::"
_C = "tests/unit/test_console_judge_card.py::"

MUTANTS = [
    ("M2983", "RESPONSE says « T0 not believed » when only some are refused (JUG12)", INJ,
     "  const n = untimed.length, refused = n > 0 && untimed.every(i => i.t0_refused);\n",
     "  const n = untimed.length, refused = n > 0 && untimed.some(i => i.t0_refused);\n"),
    ("M2984", "RESPONSE without a median no longer counts those contained without a time (JUG12)", INJ,
     "    : Number(s.contained) ? `— no time counted${refused ? ': T0 not believed' : ''} (${n ? `${n} contained alone without a time` : ''}${refused ? '' : `${n ? ', ' : ''}each incident says why`})`\n",
     "    : Number(s.contained) ? (refused ? '— no time counted: T0 not believed' : '— no time counted (each incident says why)')\n"),
    ("M2985", "Runs no longer reads the server's count of the runs contained without a time (JUG12)", INJ,
     "  const allRefused = c.untimed_refused != null ? Number(c.untimed_refused) >= untimed\n",
     "  const allRefused = false ? Number(c.untimed_refused) >= untimed\n"),
    ("M2986", "every refused T0 counted as a run contained alone without a time (JUG12)", IND,
     "                untimed_refused += bool(refused)\n",
     "                untimed_refused = refused_t0\n"),
    ("M2987", "a card exactly a day before taken as seen, out of the burst (JUG12)", WV,
     '    return {"address_cards": len(before), "new_address": not any(u < t - RECENT for u in before)}\n',
     '    return {"address_cards": len(before), "new_address": not any(u <= t - RECENT for u in before)}\n'),
    ("M2988", "the state reads the store twice, once for each view (JUG12)", API,
     "undecided_view.with_decided(_with_watch_titles(who_view.with_seen(cards, store)), store)",
     "undecided_view.with_decided(_with_watch_titles(who_view.with_seen(cards, store)), None)"),
    ("M2989", "« another address » said sure when the card left entries aside (JUG12)", UND,
     "    : !covered ? (omitted ? `<span class=\"jw-badge jw-amb\" title=\"${_UND_MAYBE}\">maybe another address</span>`\n",
     "    : !covered ? (false ? `<span class=\"jw-badge jw-amb\" title=\"${_UND_MAYBE}\">maybe another address</span>`\n"),
    ("M4558", "each « ▸ all » written between two boxes read, the page laid out box by box (JUG12)", JC,
     "    fits.push([more, notes.every(n => n.scrollHeight <= n.clientHeight + 1)]);\n",
     "    more.hidden = notes.every(n => n.scrollHeight <= n.clientHeight + 1);\n"),
    ("M4559", "the list and the details window not observed: a width changed alone never measured (JUG12)", JC,
     "    if (el) _jcSeen.observe(el);\n",
     "    if (false) _jcSeen.observe(el);\n"),
    ("M2399", "the dossier's fold flipped, never read from the page (JUG12)", DOS,
     "  if (typeof open === 'boolean' ? open : !_dossierOpen.has(k)) _dossierOpen.add(k); else _dossierOpen.delete(k);\n",
     "  if (!_dossierOpen.has(k)) _dossierOpen.add(k); else _dossierOpen.delete(k);\n"),
    ("M3344", "the enquiry's fold flipped, never read from the page (JUG12)", ENQ,
     "  if (typeof open === 'boolean' ? open : !_enquiryOpen.has(k)) _enquiryOpen.add(k); else _enquiryOpen.delete(k);\n",
     "  if (!_enquiryOpen.has(k)) _enquiryOpen.add(k); else _enquiryOpen.delete(k);\n"),
]
TESTS = {
    "M2983": _D + "test_a_campaign_without_a_median_counts_those_contained_without_a_time",
    "M2984": _D + "test_a_campaign_without_a_median_counts_those_contained_without_a_time",
    "M2985": _D + "test_the_reason_read_from_the_servers_count_of_the_runs_contained_without_a_time",
    "M2986": "tests/unit/test_indicators.py::test_untimed_refused_counts_only_the_runs_contained_alone_without_a_time",
    "M2987": "tests/unit/test_who_view.py::test_a_card_exactly_a_day_before_is_still_of_the_burst",
    "M2988": "tests/unit/test_undecided_view.py::test_the_store_is_read_once_for_both_views_in_the_state_and_to_judge",
    "M2989": "tests/unit/test_console_judge_undecided.py::test_decided_for_this_address_another_others_its_action_done_or_not",
    "M4558": _C + "test_every_box_read_before_any_all_is_written",
    "M4559": _C + "test_the_list_and_the_vms_window_observed_a_width_changed_measures_again",
    "M2399": "tests/unit/test_dossier_console.py::test_the_dossier_folds_to_what_the_click_makes_it_read_from_the_page",
    "M3344": "tests/unit/test_enquiry_learning.py::test_the_enquiry_folds_to_what_the_click_makes_it_read_from_the_page",
}
