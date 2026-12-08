"""SKY12 (#1456; Jonathan 02/12, on a mockup, the three answers recommended): the watch's band names its cards, a
dedicated directory's identity cards on a tile of their own, and one meaning of « to judge » everywhere. Each mutant
takes a piece back: the sky's band a count again, to compare with To judge (M9104), the sky's model without the names
(M9105), an acknowledged card's tile purple, not blue — an approval said to wait where a verdict does (M9106), the
GLORFINDEL node's band a count again (M9107), a backend merely bound taken for a dedicated one — the watch's own
identity cards off its tile (M9108), a dedicated directory's cards back on the watch's tile (M9109), both identity tiles
holding every identity card (M9110), a dedicated directory's tile drawn from the watch's workspace (M9111), an
acknowledged card's tile no longer to judge (M9112), the cards To judge keeps without a tile of their own (M9113); its
relecture: a dedicated directory's rules said on the watch's tile — its health, its block (M9136), a card done alone
and acknowledged drawing a line the same card pending never drew (M9137). M9104–M9113, M9136 and M9137, measured by
tests/unit/test_console_sky_judged.py."""
SD_JS = "eregion_console/static/infra_sky_draw.js"
GL_JS = "eregion_console/static/glorfindel.js"
_T = "tests/unit/test_console_sky_judged.py::"

MUTANTS = [
    ("M9104", "the sky's band a count again, to compare with To judge (SKY12)", SD_JS,
     "M.watchSaid ? `the watch: ${M.watchSaid}` : ", ""),  # SKY16: the ⚠ written once, before the words
    ("M9105", "the sky's model without the names of the watch's cards (SKY12)", GL_JS,
     "watchSaid: _watchNames(_watchCards())", "watchSaid: ''"),
    ("M9106", "an acknowledged card's tile: the verdict that waits on it unsaid, purple not blue (SKY12)", GL_JS,
     ".concat(acked.some(c => !_isExecuted(c)) ? ['detect'] : [])", ""),
    ("M9107", "the GLORFINDEL node's band a count again (SKY12)", GL_JS,
     "others.length ? `the watch: ${_watchNames(others)}` : ''",
     "others.length ? `${Number(others.length)} card${others.length > 1 ? 's' : ''} of the watch` : ''"),
    ("M9108", "a backend merely bound taken for a dedicated one: the watch's own identity cards off its tile (SKY12)", GL_JS,
     "return b && b.dedicated === true ? String(b.name) : '';", "return b ? String(b.name) : '';"),
    ("M9109", "a dedicated directory's cards back on the watch's « Entra ID — identities » (SKY12)", GL_JS,
     "return _dedicatedOf(e) ? 'entra:' + _dedicatedOf(e) : _IDENTITY_TILE;", "return _IDENTITY_TILE;"),
    ("M9110", "both identity tiles holding every identity card (SKY12)", GL_JS,
     "return _isIdentityCard(e) && _ownTile(e) === r.vm_name;", "return _isIdentityCard(e);"),
    ("M9111", "a dedicated directory's tile drawn from the watch's workspace (SKY12)", GL_JS,
     "law: r.backend ? 'nb-' + r.backend", "law: false ? 'nb-' + r.backend"),
    ("M9112", "an acknowledged card's tile no longer to judge, To judge still listing it (SKY12)", GL_JS,
     "d: acked.length || cards.some(", "d: cards.some("),
    ("M9113", "the cards To judge keeps without a tile of their own: a group's, an identity's (SKY12)", GL_JS,
     "_tileMap(knownResources, resources, discovered, vmEscs.concat(judged), _state.handled)",
     "_tileMap(knownResources, resources, discovered, vmEscs, _state.handled)"),
    ("M9136", "a dedicated directory's rules said on the watch's tile: its health, its block (SKY12, relecture)", GL_JS,
     "    && !dedicated.has(r.monitoring_backend_name)) : [];", "    ) : [];"),
    ("M9137", "a card done alone and acknowledged drawing a line it never drew pending (SKY12, relecture)", GL_JS,
     ".concat(acked.some(c => !_isExecuted(c)) ? ['detect'] : [])", ".concat(acked.length ? ['detect'] : [])"),
]
TESTS = {
    "M9104": f"{_T}test_the_sky_s_band_says_the_names_above_the_ring",
    "M9105": f"{_T}test_the_sky_s_model_carries_the_names",
    "M9106": f"{_T}test_an_acknowledged_card_waits_for_a_verdict_only_blue_never_to_approve",
    "M9107": f"{_T}test_the_glorfindel_node_names_them_too_the_breaker_first",
    "M9108": f"{_T}test_a_card_of_a_dedicated_backend_s_rule_is_of_that_directory",
    "M9109": f"{_T}test_a_card_of_a_dedicated_backend_s_rule_is_of_that_directory",
    "M9110": f"{_T}test_a_dedicated_directory_has_a_tile_of_its_own_the_watch_s_its_own_cards",
    "M9111": f"{_T}test_a_dedicated_directory_s_tile_is_drawn_from_its_backend",
    "M9112": f"{_T}test_a_card_acknowledged_without_a_verdict_keeps_its_tile_to_judge",
    "M9113": f"{_T}test_the_page_gives_the_cards_to_judge_their_tiles_and_their_summaries",
    "M9136": f"{_T}test_the_watch_s_tile_never_says_a_dedicated_directory_s_rules",
    "M9137": f"{_T}test_an_acknowledged_card_waits_for_a_verdict_only_blue_never_to_approve",
}
