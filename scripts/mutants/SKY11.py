"""SKY11 (#1435; Jonathan 01/12, on a mockup, « ok c'est bon pour le vert, go »): the sky's suns, names and lines.
Grouped by resource group, the group's own tile is its sun, never a second body; the sun has no ring, its core the
group's tone (green at rest, blue a verdict waits), its line its VMs in words; DETECT's names apart; the bubble off
Glorfindel's disc; a line in one arc, out first from the ring; and the review of GRD3 — a relaxation waiting or not
read is never a row, by its class. Each mutant takes a piece back: the group's card a second body (M8994), merged
grouped by subscription too (M8995), the sun's core green whatever its group's card (M8996), the group's line to no
planet's place instead of its sun (M8997), DETECT's names centred, touching (M8998), the bubble over the disc (M8999),
a line from the ring turning at once, along Glorfindel's names (M9000), a proposal to answer made a row (M9001); its
relecture: a click on the sun of a group that waits opening the system's card, the group's card out of reach (M9004),
no place off both the lists and the disc and the bubble over To judge (M9005). M8994–M9001, M9004 and M9005, measured by tests/unit/test_console_sky_sun.py and tests/unit/test_console_guardrails.py."""
SK_JS = "eregion_console/static/infra_sky.js"
SD_JS = "eregion_console/static/infra_sky_draw.js"
GR = "eregion_console/static/guardrails.js"
_T = "tests/unit/test_console_sky_sun.py::"
_G = "tests/unit/test_console_guardrails.py::"

MUTANTS = [
    ("M8994", "the group's card a second body beside its own sun, grouped by resource group (SKY11)", SK_JS,
     "    return mode === 'rg' && lane.tiles.some(t => !t.own && !t.sat) ? lane.tiles.find(t => t.own === 'resource_group') || null : null;",
     "    return null;"),
    ("M8995", "the group's card taken into the subscription's sun, grouped by subscription (SKY11)", SK_JS,
     "return mode === 'rg' && lane.tiles.some(t => !t.own && !t.sat) ?", "return lane.tiles.some(t => !t.own && !t.sat) ?"),
    ("M8996", "the sun's core green whatever its group's card: a verdict waiting on the group unseen (SKY11)", SD_JS,
     "const tone = self ? core(self) : b.out ? C('dim') : C('green');", "const tone = b.out ? C('dim') : C('green');"),
    ("M8997", "the group's line to a planet's place that is none, not to its sun (SKY11)", SD_JS,
     "return b.lone || b.self === t.key ? b.pos : S.planetAt(", "return b.lone ? b.pos : S.planetAt("),
    # SRV2 (#1920): anchored on the decision itself — since SKY17, keepClear() rewrites every name's anchor from its
    # places right after build(), so the anchor given to label() never reaches the screen.
    ("M8998", "DETECT's two names at the top centred on each: they touch (SKY11)", SD_JS,
     "const side = anchor !== 'middle' ? anchor : ux < -0.02 ? 'end' : ux > 0.02 ? 'start' : 'middle';",
     "const side = anchor;"),
    ("M8999", "the bubble over Glorfindel's disc (SKY11)", SK_JS,
     "const clear = (p, h) => !disc(p, h) && off(p, h);", "const clear = (p, h) => off(p, h);"),
    ("M9000", "a line from the ring turning at once, along Glorfindel's names (SKY11)", SK_JS,
     "wait = ring ? 0.2 : 0,", "wait = 0,"),
    ("M9001", "a proposal to answer made a row, hidden behind a click (SKY11, the review of GRD3)", GR,
     "_grLine(waiting ? 'relw' : 'rel', 'EXCEPTIONS'", "_grLine('rel', 'EXCEPTIONS'"),
    ("M9004", "a click on the sun of a group that waits opens the system's card: the group's card out of reach (SKY11, relecture)", SD_JS,
     "    return t && S.RANK(t.s) ? { a: t.key } : f;", "    return f;"),
    ("M9005", "no place off both the lists and the disc: the bubble over To judge (SKY11, relecture)", SK_JS,
     "    if (best) return { left: Math.round(best.p[0]), top: Math.round(best.p[1]), h: Math.round(best.h), clear: true };\n", ""),
]
TESTS = {
    "M8994": f"{_T}test_grouped_by_resource_group_the_group_is_its_sun_never_a_second_body",
    "M8995": f"{_T}test_grouped_otherwise_the_group_keeps_its_lone_body_its_line_and_its_bubble",
    "M8996": f"{_T}test_the_sun_has_no_ring_its_core_the_group_s_tone_green_at_rest",
    "M8997": f"{_T}test_the_group_s_line_goes_to_its_sun",
    "M8998": f"{_T}test_detect_s_two_names_apart_one_alone_at_the_top_centred",
    "M8999": f"{_T}test_the_bubble_keeps_off_glorfindel_s_disc_and_within_a_narrow_box",
    "M9000": f"{_T}test_a_line_from_the_ring_goes_out_before_it_turns",
    "M9001": f"{_G}test_a_relaxation_a_row_unless_something_waits_or_it_does_not_read",
    "M9004": f"{_T}test_a_click_on_the_sun_of_a_group_that_waits_opens_the_group_s_bubble",
    "M9005": f"{_T}test_no_place_off_both_the_bubble_keeps_off_the_lists_the_least_over_the_disc",
}
