"""DAG1 (#2034, Dagorlad's Runs, every T0 of the 30 days not believed: the tile said `detect 0s` and `— nothing
contained alone` beside `1 of 5`): a median said only where there is one; contained without a time, said and counted;
its reason only when it is sure. Each mutant takes a piece back: `detect` written from a null median, the perfect
detection again (M1606); contained without a time read as nothing contained (M1607); `T0 not believed` said when only
some T0s are refused (M1608); the overview's real tile says nothing contained beside a containment (M1609).
M1606–M1609, measured by tests/unit/test_dagorlad_contain_tiles.py."""
INJ = "eregion_console/static/injector.js"
OV = "eregion_console/static/overview.js"
_T = "tests/unit/test_dagorlad_contain_tiles.py::"

MUTANTS = [
    ("M1606", "a null median of detection written 0s, a perfect detection (DAG1)", INJ,
     "  const med = [c.detect_s != null ? 'detect ' + esc(dur(Number(c.detect_s))) : '',\n",
     "  const med = ['detect ' + esc(dur(Number(c.detect_s))),\n"),
    ("M1607", "a run contained alone without a time read as nothing contained (DAG1)", INJ,
     "    : untimed ? (allRefused ? '— no time counted: T0 not believed' : '— no time counted')\n",
     "    : false ? (allRefused ? '— no time counted: T0 not believed' : '— no time counted')\n"),
    ("M1608", "« T0 not believed » said when only some T0s are refused (DAG1)", INJ,
     "  const allRefused = Number(c.detected) > 0 && Number(c.t0_refused) >= Number(c.detected);\n",
     "  const allRefused = Number(c.t0_refused) > 0;\n"),
    ("M1609", "the overview's real tile says nothing contained beside a containment (DAG1)", OV,
     "  const containVal = c.contain_s != null ? dur(c.contain_s) : untimed ? '— no time counted' : '— nothing contained alone';\n",
     "  const containVal = c.contain_s != null ? dur(c.contain_s) : '— nothing contained alone';\n"),
]
TESTS = {
    "M1606": _T + "test_every_t0_refused_says_no_time_never_a_perfect_detection",
    "M1607": _T + "test_every_t0_refused_says_no_time_never_a_perfect_detection",
    "M1608": _T + "test_contained_without_a_time_some_t0_believed_gives_no_reason_it_cannot_be_sure_of",
    "M1609": _T + "test_the_real_tile_says_a_containment_without_a_time_never_nothing",
}
