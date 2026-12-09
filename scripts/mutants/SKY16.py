"""SKY16 (#1854; Jonathan 07/12, « le libellé et le cœur »): the watch's cards from the sky — its words over the
centre a button, the centre's card that lists them, and a watched tile's health in the sky (IDT1's dot). Each mutant
takes a piece back: a click on the watch's words opens nothing (M5547); a watched tile's core drawn from its law
alone (M5548); a satellite's words written over the watch's (M5549); the sky's tile of Entra ID without its health — drawn
green over silent logs, the bench's of 07/12 (M5550); the centre's card without the watch's cards (M5551).
M5547–M5551, measured by tests/unit/test_console_sky_watch.py."""
GF_JS = "eregion_console/static/glorfindel.js"
DRAW_JS = "eregion_console/static/infra_sky_draw.js"
_W = "tests/unit/test_console_sky_watch.py::"

MUTANTS = [
    ("M5547", "a click on the watch's words opens nothing (SKY16)", DRAW_JS,
     "      if (watchOf(ev.target)) { M.watchOpen(); return; }\n", ""),
    ("M5548", "a watched tile's core drawn from its law alone, never its health (SKY16)", DRAW_JS,
     "const core = t => (t.out || t.health === 'silent' ? C('dim') : t.health === 'error' ? C('red')",
     "const core = t => (t.out ? C('dim') : false ? C('red')"),
    ("M5549", "a satellite's words written over the watch's (SKY16)", DRAW_JS,
     "() => [L.watch]];", "() => []];"),
    ("M5550", "the sky's tile without its health: green over silent logs (SKY16)", GF_JS,
     "             health: h && h.state !== 'ok' ? h.state : '',\n", "             health: '',\n"),
    ("M5551", "the centre's card without the watch's cards (SKY16)", GF_JS,
     "const cards = _watchCards(), names = _watchNameList(cards);", "const cards = [], names = _watchNameList(cards);"),
]
TESTS = {
    "M5547": _W + "test_a_click_enter_or_space_opens_the_watch_s_cards_never_a_pin",
    "M5548": _W + "test_a_watched_tile_s_core_says_its_health_first",
    "M5549": _W + "test_a_satellite_s_words_keep_clear_of_the_watch_s",
    "M5550": _W + "test_the_sky_s_tile_carries_its_health_and_its_way_to_the_watch",
    "M5551": _W + "test_the_centre_s_card_lists_the_watch_s_cards_and_opens_them",
}
