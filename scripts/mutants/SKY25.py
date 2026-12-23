"""SKY25 (#2189): nothing the sky writes under a list (Jonathan 23/12, on Imladris at half a screen: the long name of a
group out of reach under the feed, the feed over its sector's words) — eregion_console/static/infra_sky.js (`fitName`,
`barred`, `reachSides`, `layout`'s sides, `ringPlace`), infra_sky_draw.js (a lone star's name turned). M10047: a name
always whole, under a list or not. M10048: the feed clipped at the arc read as a full rect (a name inside the arc cut).
M10049: the sector out of reach on the side its workspaces do not stand. M10050: the sides given to the layout ignored.
M10051: a sector's words left at its middle, under a list. M10052: a lone star's name never turned the other way.
After the review of f882e92e7: M10053, a name turned the other way cut past the lists alone (over the watch's line);
M10054, a sector's words placed past the lists alone (over its neighbour's). After the second review (d0ddf3169):
M10055, a sector with no room for its letters, its name nowhere on hover (no title on its arc). Measured by
tests/unit/test_console_sky_reach.py."""
SKY = "eregion_console/static/infra_sky.js"
DRAW = "eregion_console/static/infra_sky_draw.js"
_T = "tests/unit/test_console_sky_reach.py"

MUTANTS = [
    ("M10047", "a name always whole, under a list or past the view's edge (SKY25)", SKY,
     "    if (k >= chars.length) return s;\n",
     "    if (k >= 0) return s;\n"),
    ("M10048", "the feed clipped at the arc read as its full rect: a name inside the arc, where the sky shows, cut "
     "(SKY25)", SKY,
     "w = r.disc > dy ? Math.sqrt(r.disc * r.disc - dy * dy) : -1;",
     "w = -1;"),
    ("M10049", "the sector out of reach laid on the side its workspaces do not stand (SKY25)", SKY,
     "      out[s.key] = lean > 0 ? 1 : -1;\n",
     "      out[s.key] = lean > 0 ? -1 : 1;\n"),
    ("M10050", "the layout ignores the sides: the sector out of reach back in the order given (SKY25)", SKY,
     "    const side = s => (s.key === 'tenant' ? -2 : (sides && sides[s.key]) === 1 ? -1 : (sides && sides[s.key]) === -1 ? 1 : 0);\n",
     "    const side = s => (s.key === 'tenant' ? -2 : 0);\n"),
    ("M10051", "a sector's words left at its middle, a list over them or not (SKY25)", SKY,
     "    for (let d = 0; d <= room + 1e-9; d += step) {\n",
     "    for (let d = 0; d <= 0; d += step) {\n"),
    ("M10052", "a lone star's name never turned the other way: cut where the other side holds it whole (SKY25)", DRAW,
     "> keeps(right)) { right = !right; by = other; }",
     "> keeps(right)) { by = other; }"),
    ("M10053", "a lone star's name turned the other way, cut past the lists alone: over Glorfindel's figure, a "
     "satellite, a name that stays put (SKY25, review)", DRAW,
     "{ right = !right; by = other; }",
     "{ right = !right; }"),
    ("M10054", "a sector's words placed past the lists and the names alone: over the words of the sector laid "
     "before it (SKY25, review)", DRAW,
     "const k = keep && { view: keep.view, rects: [...keep.rects, ...words] };",
     "const k = keep;"),
    ("M10055", "a sector with no room even for two letters: its name whole nowhere, no title on its arc (SKY25, "
     "second review)", DRAW,
     "      el('title', {}, hit).textContent = String(info.label || '');\n",
     "\n"),
]

TESTS = {f"M{n}": _T for n in range(10047, 10056)}
