"""SKY20 (#1893; Jonathan 08/12, on the sky: « c'est marrant, les fils sont croisés »): a module's satellites side by
side in the order of where what each serves stands, seen from its arc — never by size. Each mutant takes a piece back:
the satellites by size again, the directory's on the right of the watch's workspace over their tiles the other way
round — the capture's crossed lines (M6028); where their tiles stand measured from the right, not from the module's arc
(M6029); a module's satellites placed by the workspaces' tiles, whatever the module (M6030); the « +N » placed as if it
served nothing (M6031). M6028–M6031, measured by tests/unit/test_console_sky_wires.py and test_console_sky.py."""
SKY_JS = "eregion_console/static/infra_sky.js"
DRAW_JS = "eregion_console/static/infra_sky_draw.js"
_W = "tests/unit/test_console_sky_wires.py::"
_S = "tests/unit/test_console_sky.py::"

MUTANTS = [
    ("M6028", "the satellites by size again: the capture's lines cross (SKY20)", DRAW_JS,
     "    const mods = S.facing(Object.fromEntries(MODS.map(([m]) => [m, S.satellites(M.backends[m] || [], served)])), M.tiles, bodyOf);\n",
     "    const mods = Object.fromEntries(MODS.map(([m]) => [m, S.satellites(M.backends[m] || [], served)]));\n"),
    ("M6029", "where a satellite's tiles stand, measured from the right, not from its module's arc (SKY20)", SKY_JS,
     "as.reduce((n, a) => n + Math.cos(a), 0)) - ANG[m];", "as.reduce((n, a) => n + Math.cos(a), 0));"),
    ("M6030", "a module's satellites placed by the workspaces' tiles, whatever the module (SKY20)", SKY_JS,
     "tiles.filter(t => ids.includes(t[FIELD[m]]))", "tiles.filter(t => ids.includes(t.law))"),
    ("M6031", "the « +N » placed as if it served nothing (SKY20)", SKY_JS,
     "        const ids = b.more || [b.id];\n", "        const ids = [b.id];\n"),
]
TESTS = {
    "M6028": _W + "test_two_satellites_lines_never_cross " + _W + "test_a_satellite_stands_on_the_side_of_what_it_serves",
    "M6029": _S + "test_a_module_s_satellites_stand_as_what_they_serve",
    "M6030": _S + "test_a_module_s_satellites_stand_as_what_they_serve",
    "M6031": _S + "test_a_module_s_satellites_stand_as_what_they_serve",
}
