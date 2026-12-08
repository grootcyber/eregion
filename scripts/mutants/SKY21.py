"""SKY21 (#1907; the seven minors of the r1 of SKY20 and of VRF1, 08/12): what those reviews found unmeasured, measured.
Each mutant takes a piece back: where a satellite's tiles stand, no longer turned back past -180° — a vault whose tile
stands at -150°, seen from RECOVER's arc (150°), on the far left (M6117); their arithmetic mean, not their circular one
— a pair at 170° and -170° read at 0° (M6118); « NOT held » said as a missing reader when a step not counted has none
(M6119); the satellites no longer sorted by size before the « +N » — it holds the last given, not the smallest
(M6120). M6117–M6120, measured by tests/unit/test_console_sky.py, test_console_sky_wires.py and
test_console_identity_verify.py."""
SKY_JS = "eregion_console/static/infra_sky.js"
JS = "eregion_console/static/glorfindel.js"
_S = "tests/unit/test_console_sky.py::"
_W = "tests/unit/test_console_sky_wires.py::"
_V = "tests/unit/test_console_identity_verify.py::"

MUTANTS = [
    ("M6117", "where a satellite's tiles stand, no longer turned back past -180° (SKY21)", SKY_JS,
     "        while (d <= -Math.PI) d += 2 * Math.PI;\n", ""),
    ("M6118", "where a satellite's tiles stand: their arithmetic mean, not their circular one (SKY21)", SKY_JS,
     "Math.atan2(as.reduce((n, a) => n + Math.sin(a), 0), as.reduce((n, a) => n + Math.cos(a), 0))",
     "(as.reduce((n, a) => n + a, 0) / as.length)"),
    ("M6119", "« NOT held » said as a missing reader, a step not counted having none (SKY21)", JS,
     "  const none = c.verdict === 'unreadable' && (c.items || [])\n", "  const none = (c.items || [])\n"),
    ("M6120", "the satellites no longer sorted by size: the « +N » holds the last given, not the smallest (SKY21)",
     SKY_JS, "const sized = list.map(b => ({ ...b, n: served(b.id) })).sort((x, y) => y.n - x.n);",
     "const sized = list.map(b => ({ ...b, n: served(b.id) }));"),
]
TESTS = {
    "M6117": _S + "test_where_a_satellite_s_tiles_stand_is_a_turn_and_a_circular_mean",
    "M6118": _S + "test_where_a_satellite_s_tiles_stand_is_a_turn_and_a_circular_mean",
    "M6119": _V + "test_not_held_keeps_its_line_whatever_a_step_not_counted_says",
    "M6120": _W + "test_a_crowded_sky_s_satellites_stand_as_their_tiles_and_the_plus_n_among_them",
}
