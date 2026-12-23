"""SKY17 (#1857; Jonathan 07/12, on a mockup, the three answers recommended): the satellites' words keep clear of what
the sky draws; « Signal not processed » on one line in To judge; details at the lists' zoom, the bubble at ×1; a
card's directory said by its plan first (IR1ca). Each mutant takes a piece back: an identity card of a dedicated
directory filed on the watch's tile when its rule is not in the config, or before /api/config (M5552); the signals not
processed one line each again (M5553); two decisions of the model without a rule grouped (M5554); the line of the
signals not processed saying « rule » with no name (M5555); the satellites' words left where the build draws them, on
a star (M5556); no place free, no place at all — the draw breaks (M5557); the details window's bound not divided by
its zoom, below the screen (M5558); closed at ×1.5, the next window (a confirmation) zoomed too (M5559). r1: the
satellites' rings no longer kept clear of, a line on its neighbour's ring (M5603); a satellite's words placed but not
kept clear of by the next, two satellites' words one on the other (M5604). M5552–M5559 and M5603–M5604, measured by
tests/unit/test_console_sky_judged.py, test_console_judge_group.py and test_console_sky_labels.py."""
GF_JS = "eregion_console/static/glorfindel.js"
JG_JS = "eregion_console/static/judge_group.js"
SKY_JS = "eregion_console/static/infra_sky.js"
DRAW_JS = "eregion_console/static/infra_sky_draw.js"
_J = "tests/unit/test_console_sky_judged.py::"
_G = "tests/unit/test_console_judge_group.py::"
_L = "tests/unit/test_console_sky_labels.py::"

MUTANTS = [
    ("M5552", "a card's directory read from its rule only, never its plan (SKY17)", GF_JS,
     "  if (typeof tenant === 'string') {\n", "  if (false) {\n"),
    ("M5553", "the signals not processed one line each again (SKY17)", JG_JS,
     "  if (!c.rule_name && !c.action && c.escalation_type === 'cycle_failed')\n"
     "    return JSON.stringify(['', 'cycle_failed', '', c.exercise || c.source === 'exercise' ? 'exercise' : 'real']);\n",
     ""),
    ("M5554", "two decisions of the model without a rule grouped as signals not processed (SKY17)", JG_JS,
     "if (!c.rule_name && !c.action && c.escalation_type === 'cycle_failed')",
     "if (!c.rule_name && c.escalation_type === 'cycle_failed')"),
    ("M5555", "a group without a rule says « rule » and no name (SKY17)", JG_JS,
     "c.rule_name ? `rule ${c.rule_name}` : 'no rule'", "`rule ${c.rule_name}`"),
    ("M5556", "the satellites' words left where the build draws them (SKY17)", DRAW_JS,
     "paint(); place(); rings(); keepClear(); lines();", "paint(); place(); rings(); lines();"),
    ("M5557", "no place free: no place at all (SKY17)", SKY_JS,
     "taken.some(f => touch(m, f)))) || places[0];", "taken.some(f => touch(m, f))));"),
    ("M5558", "the details window's bound not divided by its zoom (SKY17)", GF_JS,
     "92 / z + 'vh'", "92 + 'vh'"),
    ("M5559", "the details window closed at its zoom, the next window zoomed too (SKY17)", GF_JS,
     "  Object.assign(document.querySelector('.modal').style, { zoom: '', maxHeight: '' });   // SKY17: the details' zoom\n",
     ""),
    ("M5603", "the satellites' rings out of what their words keep clear of (SKY17 r1)", DRAW_JS,
     "() => Object.values(L.bring || {}),", "() => [],"),
    ("M5604", "a satellite's words placed, never kept clear of by the next (SKY17 r1)", DRAW_JS,
     "taken.push(...at(S.freePlace(places, at, taken)));", "at(S.freePlace(places, at, taken));"),
]
TESTS = {
    "M5552": _J + "test_a_card_s_plan_says_its_directory_first",
    "M5553": _G + "test_the_signals_not_processed_hold_one_line_the_real_and_the_exercises_apart",
    "M5554": _G + "test_the_signals_not_processed_hold_one_line_the_real_and_the_exercises_apart",
    "M5555": _G + "test_the_line_of_the_signals_not_processed_says_no_rule_its_vms_and_their_techniques",
    "M5556": _L + "test_a_satellite_s_words_touch_nothing_at_their_first_free_place",
    "M5557": _L + "test_the_first_place_free_none_free_as_drawn",
    "M5558": _L + "test_the_details_window_at_the_lists_zoom_its_bound_its_own",
    "M5559": _L + "test_the_details_window_at_the_lists_zoom_its_bound_its_own",
    "M5603": _L + "test_a_satellite_s_words_keep_clear_of_another_s_ring",
    "M5604": _L + "test_the_satellites_words_keep_clear_of_each_other_in_their_order",
}
