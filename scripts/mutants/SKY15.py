"""SKY15 (#1846; Jonathan 07/12, on a 34″ screen, then on the mockup, the answers recommended: « Un lot », « ×1,5 »,
« Suit le texte »): beside the circle, the four lists' text at one zoom, 1 under 440 px of room, then as the room grows,
×1.5 at most, following the browser's window; their columns as wide as their text grows. Each mutant takes a piece
back: no zoom, the text as small as before on a 34″ (M5526); no ceiling of its own, the text ×1.96 on a 4K's window
(M5527; SKY22, 16/12: the circle's scale caps it since, ×1.26 on a 34″); the columns
held at 440 px, the grown text wrapped in them (M5528); the lists' places written in the box's px, ×1.5 too wide and too
far (M5529); a line of the feed written in the box's px, past the arc (M5530); its relecture: a list's height read
in its own px, To judge over GUARDRAILS (M5531); a list measured at the box's width, its text wrapped wider than it will
be (M5532). M5526–M5532, measured by
tests/unit/test_console_sky_lists.py and tests/unit/test_console_sky_feed.py."""
SK_JS = "eregion_console/static/infra_sky.js"
GF_JS = "eregion_console/static/glorfindel.js"
_T = "tests/unit/test_console_sky_lists.py::test_on_a_wide_window_the_lists_text_grows_with_the_room_beside_the_circle"
_TP = "tests/unit/test_console_sky_lists.py::test_the_page_sets_the_lists_zoom_and_writes_their_places_in_their_own_px"
_TF = "tests/unit/test_console_sky_feed.py::test_at_the_lists_zoom_the_feed_is_measured_and_its_lines_written_in_the_right_px"
_ZOOM = "return Math.round(Math.max(1, Math.min(ZOOM_MAX, f.k, Math.floor(f.side - 40) / COL)) * 100) / 100;"
_PX = "const px = v => (v == null ? '' : (z === 1 ? Math.round(v) : Math.round(v / z * 10) / 10) + 'px');"
_LINE = "if (Number.isFinite(right)) v = Math.max(0, Math.floor((right - line.left) / z)) + 'px';"

MUTANTS = [
    ("M5526", "no zoom: on a 34″ the lists' text as small as before (SKY15)", SK_JS,
     _ZOOM, "return 1;"),
    ("M5527", "no ceiling of its own: on a 4K's window the lists' text ×1.96 (SKY15)", SK_JS,
     _ZOOM, "return Math.round(Math.max(1, Math.min(f.k, Math.floor(f.side - 40) / COL)) * 100) / 100;"),
    ("M5528", "the columns held at 440 px, the grown text wrapped in them (SKY15)", SK_JS,
     "const ww = Math.min(Math.round(COL * z), Math.floor(f.side - 40));", "const ww = Math.min(COL, Math.floor(f.side - 40));"),
    ("M5529", "the lists' places written in the box's px: ×1.5 too wide and too far from the edges (SKY15)", GF_JS,
     _PX, "const px = v => (v == null ? '' : Math.round(v) + 'px');"),
    ("M5530", "a line of the feed written in the box's px: ×1.5 too long, past the arc (SKY15)", GF_JS,
     _LINE, "if (Number.isFinite(right)) v = Math.max(0, Math.floor(right - line.left)) + 'px';"),
    ("M5531", "a list's height read in its own px, not as drawn: To judge over GUARDRAILS (SKY15)", GF_JS,
     "return z === 1 ? e.offsetHeight : e.getBoundingClientRect().height;", "return e.offsetHeight;"),
    ("M5532", "a list measured at the box's width, its text wrapped wider than it will be (SKY15)", GF_JS,
     "e.style.maxHeight = ''; e.style.width = width / z + 'px';", "e.style.maxHeight = ''; e.style.width = width + 'px';"),
]
TESTS = {"M5526": _T, "M5527": _T, "M5528": _T, "M5529": _TP, "M5530": _TF, "M5531": _TP, "M5532": _TP}
