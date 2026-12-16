"""SKY22 (Jonathan 16/12, on the sky: the workspace on the left, its lines over the directory to its VMs at the bottom
right; on the 34″, « to judge et live feed écrits trop gros », « ça fait tache comparé aux noms dans la
constellation »): a satellite that serves nothing on the side the others' lines leave free, and the lists' text never
past the circle's own scale. Each mutant takes a piece back: the idle one at the end always, the directory pushing the
workspace to the left (M7582); at the start when as many lines go each way (M7583); the lines counted by their
satellite's mean, not where each goes (M7584); the lists' text past the circle's scale, ×1.5 on a 34″ beside names at
×1.26 (M7585). M7582–M7585, measured by tests/unit/test_console_sky.py and test_console_sky_lists.py."""
SKY_JS = "eregion_console/static/infra_sky.js"
_S = "tests/unit/test_console_sky.py::"
_L = "tests/unit/test_console_sky_lists.py::"

MUTANTS = [
    ("M7582", "a satellite that serves nothing at the end always, whatever side the others' lines leave free (SKY22)",
     SKY_JS, "x.d = lean > 0 ? -Infinity : Infinity;", "x.d = Infinity;"),
    ("M7583", "a satellite that serves nothing at the start when as many lines go each way (SKY22)", SKY_JS,
     "x.d = lean > 0 ? -Infinity : Infinity;", "x.d = lean >= 0 ? -Infinity : Infinity;"),
    ("M7584", "the lines counted by their satellite's mean, not where each goes (SKY22)", SKY_JS,
     "lean: as.reduce((n, a) => n + Math.sign(Math.sin(a - ANG[m])), 0)", "lean: as.length * Math.sign(d)"),
    ("M7585", "the lists' text past the circle's scale: ×1.5 on a 34″ beside names at ×1.26 (SKY22)", SKY_JS,
     "Math.min(ZOOM_MAX, f.k, Math.floor(f.side - 40) / COL)", "Math.min(ZOOM_MAX, Math.floor(f.side - 40) / COL)"),
]
TESTS = {
    "M7582": _S + "test_a_satellite_that_serves_nothing_stands_where_the_others_lines_do_not_go",
    "M7583": _S + "test_a_satellite_that_serves_nothing_stands_where_the_others_lines_do_not_go",
    "M7584": _S + "test_a_satellite_that_serves_nothing_stands_where_the_others_lines_do_not_go",
    "M7585": _L + "test_on_a_wide_window_the_lists_text_grows_with_the_room_beside_the_circle",
}
