"""SKY6 (#1268): the lists in the sky — on a desktop, the 360° without the column (Jonathan, 27/11, on the mockup v26).

To judge, the feed and the legend in the room the circle leaves, the sky fitted to the window: a window with a column
beside the circle, the feed at the top left and To judge at the top right, at the edges, the legend at the bottom left
as wide as the circle lets it; a box nearly square, the circle at the right and the three at the left, To judge at
the top (SKY7; its corners until then); a tall one, under the circle — never into the orbit's labels. The bands at the sky's top, between the feed and To judge; « group by » in the column's header. The
column's own nodes are moved into the sky, never copied (JUG3's boxes and bar go with them), and back for the table, a
phone, the configuration. A click on a line (To judge, the feed) or on a target opens its bubble where the target is:
its state, what waits on it with the tile's own buttons and guards, « open its card ▸ » to the card of SKY4; the bubble
opens by itself for a card that came to judge or to approve, a minute, never while something is pinned.

Run as it is, in Node or a headless Chromium (tests/unit/js_engine.py): the rules of the pure module, the page's
functions on neighbours of the test's.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")
STYLE = HTML.split("<style>", 1)[1].split("</style>", 1)[0]
BASE = STYLE.split("  @media (max-width: 759px) {\n", 1)[0]

# A list's height at a width, as the page would measure it: the legend wraps when narrow.
_HEIGHTS = r"""
const heightOf = (name, w) => name === 'legend' ? (w >= 600 ? 64 : w >= 300 ? 96 : 150) : name === 'feed' ? 120 : 92;
const off = (c, r) => { const L = r.left != null ? r.left : r.boxW - r.right - r.width, T = r.top != null ? r.top : r.boxH - r.bottom - r.h;
  const nx = Math.max(L, Math.min(c.x, L + r.width)), ny = Math.max(T, Math.min(c.y, T + r.h)); return Math.round(Math.hypot(nx - c.x, ny - c.y) - c.r); };
"""


def _lists(w, h, tall=False):
    heights = _HEIGHTS if not tall else _HEIGHTS.replace("name === 'feed' ? 120 : 92", "name === 'feed' ? 2400 : 1800")
    return json.loads(js_engine.run(SKY + heights + f"""
const box = {{ w: {w}, h: {h} }}, L = InfraSky.skyLists(box, heightOf), c = L.c;
const hh = n => Math.min(heightOf(n, L[n].width), L[n].maxH || Infinity);       // as tall as it may be: past it, it scrolls
const rect = n => Object.assign({{ boxW: box.w, boxH: box.h, h: hh(n) }}, L[n]);
emit(JSON.stringify({{ arr: L.arr, align: L.align, feed: L.feed, judge: L.judge, legend: L.legend, guard: L.guard, bands: L.bands || null,
  gap: {{ feed: off(c, rect('feed')), judge: off(c, rect('judge')), legend: off(c, rect('legend')), guard: off(c, rect('guard')) }},
  inBox: ['feed', 'judge', 'legend', 'guard'].every(n => hh(n) <= box.h), c }}));
"""))


def test_a_wide_window_the_feed_at_the_top_left_to_judge_at_the_top_right_the_legend_at_the_bottom_left():
    for w, h in ((1896, 874), (3416, 1234)):                 # a 24–27″ window, a 34″ one
        got = _lists(w, h)
        assert got["arr"] == "sides" and got["align"] == "xMidYMid"
        assert got["feed"]["left"] == 16 and got["feed"]["top"] == 16      # at the edges
        assert got["judge"]["right"] == 16 and got["judge"]["top"] == 16
        assert got["legend"]["left"] == 16 and got["legend"]["bottom"] == 14
        assert got["legend"]["width"] > got["feed"]["width"]                # wider than a column, as the circle lets it
        assert min(got["gap"].values()) >= 0, got["gap"]                    # never into the orbit's labels
        g = got["guard"]                                                     # GRD1: GUARDRAILS at the bottom right
        assert g["right"] == 16 and g["bottom"] == 14 and h - 14 - 92 >= 16 + 92   # under To judge, never over it
        assert got["bands"] is None                                          # GRD2: no band over the sky any more
    assert 1100 < _lists(3416, 1234)["legend"]["width"] <= 1650              # a 34″: at the lists' zoom (SKY15)


def test_a_box_nearly_square_the_circle_at_the_right_the_three_at_the_left():
    """SKY7 (#1282; Jonathan 27/11, « Cercle à droite », « To judge, puis le fil »): in its corners until then (SKY6)."""
    for w, h in ((1696, 1234), (1056, 754)):                 # half a 34″, a vertical screen shared by two browsers
        got = _lists(w, h)
        assert got["arr"] == "left" and got["align"] == "xMaxYMid"
        assert got["c"]["x"] > w / 2 and got["c"]["x"] + got["c"]["r"] <= w + 1         # at the right, within the box
        assert got["judge"]["left"] == 10 and got["judge"]["top"] == 10                  # To judge at the top
        assert got["feed"]["left"] == 10 and got["feed"]["top"] > got["judge"]["top"]   # the feed under it
        assert got["legend"]["left"] == 10 and got["legend"]["bottom"] == 10             # the legend at the bottom
        # GRD1: GUARDRAILS above the legend — the feed under To judge keeps its lines' width (measured).
        g = got["guard"]
        assert g["left"] == 10 and g["top"] > got["feed"]["top"] and g["top"] + 92 <= h - 10 - 96 - 14 + 1
        assert got["feed"]["maxH"] <= g["top"] - 14 - got["feed"]["top"]
        assert min(got["gap"].values()) >= 0, got["gap"]                    # each off the circle
    small = _lists(1056, 754)
    # SKY24: To judge as wide as in the sides (COL, 440), the circle permitting — no longer 300.
    assert small["judge"]["width"] <= 440 and small["legend"]["width"] <= 430


def test_lists_taller_than_the_box_are_held_off_the_circle_and_scroll():
    """The relecture: in the corners, a feed of 52 lines had no maxH and a sqrt of a negative (NaN) — over the drawing,
    over the legend, the bands left where they were. Held: as tall as each may be, never into the circle, never NaN."""
    for w, h in ((1256, 900), (1056, 754), (1696, 1234), (1896, 874), (3416, 1234)):
        got = _lists(w, h, tall=True)
        assert min(got["gap"].values()) >= 0, (w, h, got["gap"])
        assert got["inBox"], (w, h)
        assert json.dumps(got).count("null") <= 3 and "NaN" not in json.dumps(got)   # finite places (a maxH may be none)
    # SKY7: the circle at the right, the feed under To judge — To judge as tall as 45 % of the box, the feed the rest
    # down to the legend, as wide as the circle lets it there (at least 200 px).
    for w, h in ((1256, 900), (1696, 1234)):
        got = _lists(w, h, tall=True)
        j, f, g = got["judge"], got["feed"], got["guard"]
        assert j["maxH"] == int(h * 0.45) and f["top"] == 10 + j["maxH"] + 14 and f["width"] >= 200
        # GRD1: GUARDRAILS above the legend, 22 % of the box at most; the feed down to it.
        assert g["maxH"] == int(h * 0.22) and f["maxH"] == g["top"] - 14 - f["top"] and f["maxH"] >= 120
    # A legend taller than half the box: its corner reaches the centre's height — the whole radius kept off, never a sqrt
    # of a negative (the relecture, M8185: a window hardly taller than its legend, beside a wide one); the circle at the
    # right, held to a third of the box, it scrolls (SKY7).
    legend = json.loads(js_engine.run(SKY + _HEIGHTS.replace("name === 'legend' ? (w >= 600 ? 64 : w >= 300 ? 96 : 150)",
                                                             "name === 'legend' ? 900") + """
const low = InfraSky.skyLists({ w: 3416, h: 420 }, heightOf), left = InfraSky.skyLists({ w: 1056, h: 754 }, heightOf);
emit(JSON.stringify({ low: low.legend, arr: low.arr, left: left.legend, feed: left.feed }));
"""))
    assert legend["arr"] == "sides" and "NaN" not in json.dumps(legend) and legend["low"]["width"] >= 200
    # GRD1: the feed down to GUARDRAILS, above the legend (22 % of the box at most).
    assert legend["left"]["maxH"] == 754 // 3 and legend["feed"]["maxH"] >= 754 - legend["feed"]["top"] - 754 // 3 - 24 - int(754 * 0.22) - 14


def test_a_wide_window_to_judge_goes_down_to_guardrails_never_under_its_45_percent():
    """SKY14 (#1815; Jonathan 07/12, on a 34″ screen, then on the mockup): To judge scrolled at 45 % of the sky, the room
    under it empty. GUARDRAILS' own height first, To judge the rest of the column, their gap kept; never under 45 %:
    GUARDRAILS opened taller, To judge keeps what it had and GUARDRAILS scrolls."""
    def run(w, h, judge, guard):
        return json.loads(js_engine.run(SKY + f"""
const heightOf = (name, w) => name === 'judge' ? {judge} : name === 'guard' ? {guard} : name === 'legend' ? 64 : 120;
const L = InfraSky.skyLists({{ w: {w}, h: {h} }}, heightOf);
emit(JSON.stringify({{ arr: L.arr, judge: L.judge, guard: L.guard }}));
"""))
    # The skies of 07/12, measured in Chromium: a 34″ (3423 × 1260), a desktop (1920 × 1080), a laptop (1600 × 900);
    # 14 cards to judge (621 px), GUARDRAILS folded (156 px).
    for w, h in ((3400, 1158), (1900, 978), (1584, 798)):
        got = run(w, h, 621, 156)
        j, g = got["judge"], got["guard"]
        assert got["arr"] == "sides", (w, h)
        assert j["maxH"] == h - 16 - 156 - 14 - 32 > int(h * 0.45), (w, h, j)    # down to GUARDRAILS, the gap kept
        assert g["maxH"] >= 156, (w, h, g)                                       # GUARDRAILS whole, never squeezed
        assert 16 + min(621, j["maxH"]) + 32 <= h - 14 - 156, (w, h)             # To judge ends above it
    opened = run(3400, 1158, 621, 900)                       # GUARDRAILS opened (« what is this? »), taller than half
    j, g = opened["judge"], opened["guard"]
    assert j["maxH"] == int(1158 * 0.45)                     # To judge keeps its 45 %
    assert 16 + min(621, j["maxH"]) + 32 <= 1158 - 14 - min(900, g["maxH"])   # GUARDRAILS under it, the gap kept
    for guard in (156, 900):                                 # a To judge of 2000 px: it scrolls, GUARDRAILS under it
        j, g = (got := run(3400, 1158, 2000, guard))["judge"], got["guard"]
        assert j["maxH"] < 2000 and 16 + j["maxH"] + 32 <= 1158 - 14 - min(guard, g["maxH"]), (guard, j, g)


def test_on_a_wide_window_the_lists_text_grows_with_the_room_beside_the_circle():
    """SKY15 (Jonathan 07/12, on a 34″ screen, then on the mockup: « ×1,5 », « suit le texte »): beside the circle, the
    four lists' text at one zoom — 1 under 440 px of room, then as the room grows, ×1.5 at most; their columns as wide as
    their text grows. It follows the browser's window (the box), never the screen; 1 in every other arrangement."""
    def run(w, h):
        return json.loads(js_engine.run(SKY + _HEIGHTS + f"""
const box = {{ w: {w}, h: {h} }}, f = InfraSky.skyFit(box), L = InfraSky.skyLists(box, heightOf);
emit(JSON.stringify({{ z: InfraSky.listZoom(box), side: f.side, arr: L.arr, zoom: L.zoom, judge: L.judge.width, feed: L.feed.width,
  guard: L.guard.width, legend: L.legend.width }}));
"""))
    # The skies of 07/12, measured in Chromium: a laptop (1600 × 900), a desktop (1920 × 1080), a 24–27″ window — 1.
    for w, h in ((1584, 798), (1900, 978), (1896, 874)):
        got = run(w, h)
        assert got["arr"] == "sides" and got["z"] == got["zoom"] == 1, (w, h, got)
        assert got["judge"] == min(440, int(got["side"] - 40)) and got["legend"] <= 1100, (w, h, got)   # as before
    # A 34″ (3423 × 1260, its box 3400 × 1158; and 3416 × 1234): SKY22 (Jonathan 16/12, « trop gros », « ça fait tache
    # comparé aux noms dans la constellation »), the circle's own scale — ×1.26 and ×1.34, no longer ×1.5 —, the columns
    # 440 px of their own text, the legend 1100 px of its own at most.
    for (w, h), k in (((3400, 1158), 1.26), ((3416, 1234), 1.34)):
        got = run(w, h)
        assert got["z"] == got["zoom"] == k == round(h / 920, 2), (w, h, got)
        assert got["judge"] == got["feed"] == round(440 * k) and got["guard"] <= round(440 * k), (w, h, got)
        assert 1100 < got["legend"] <= round(1100 * k), (w, h, got)
    # A taller window (a 4K's, 3840 × 1800: the circle at ×1.96): ×1.5 still at most, the columns at 660 px.
    got = run(3840, 1800)
    assert got["z"] == got["zoom"] == 1.5 and got["judge"] == got["feed"] == 660, got
    # Between (a QHD window): the factor the room gives (to the hundredth), the column 440 px of its own text, in it.
    for w, h in ((2540, 1238), (2536, 1300)):
        got = run(w, h)
        room = int(got["side"] - 40)
        assert 1 < got["z"] < 1.5 and got["z"] == round(room / 440, 2), (w, h, got)
        assert got["judge"] == min(round(440 * got["z"]), room), (w, h, got)
    # Wider and wider: never less, never past the circle's scale (SKY22: 1158 / 920, ×1.26), whatever the room.
    zs = [run(w, 1158)["z"] for w in (1900, 2400, 2800, 3400, 5000, 7000)]
    assert zs == sorted(zs) and zs[0] == 1 and zs[-1] == zs[-3] == 1.26
    # The circle at the right, or under it: 1.
    for w, h in ((1696, 1234), (1256, 900), (1056, 754), (900, 1400)):
        got = run(w, h)
        assert got["arr"] in ("left", "below") and got["z"] == got["zoom"] == 1, (w, h, got)


_TOGGLE = r"""
const calls = [], heard = [];
const list = { dataset: {}, addEventListener: (type, fn, capture) => heard.push({ type, fn, capture }),
               querySelector: () => null, querySelectorAll: () => [] };
const word = { textContent: '', className: '' };
const doc = { getElementById: id => (id === 'guard-list' ? list : id === 'guard-word' ? word : null) };
let _state = {}, full = true;
const _grSection = () => ({ bad: 0, word: 'all held', cls: '', html: '' }), _skyWrite = () => {}, _showMobileTab = () => {};
const _skyFull = () => full, _skyLists = () => calls.push('lists'), _skyPlaceAll = () => calls.push('place');
FNS
renderGuardrails(); renderGuardrails(); calls.splice(0);
heard.forEach(h => h.fn()); const opened = calls.splice(0);
full = false; heard.forEach(h => h.fn()); const table = calls.splice(0);
emit(JSON.stringify({ heard: heard.map(h => [h.type, h.capture]), opened, table }));
"""


def test_a_guardrails_row_opened_at_a_click_places_the_lists_again_at_once():
    """SKY14 (the relecture): GUARDRAILS' own height places To judge — a row opened at a click (`toggle`, which does not
    bubble: heard on its way down) places the lists again at once, not at the next refresh; set once."""
    got = json.loads(js_engine.run(_TOGGLE.replace("FNS", js_engine.take(JS, "renderGuardrails").replace("document.", "doc."))))
    assert got["heard"] == [["toggle", True]]                # once, across renders, on its way down
    assert got["opened"] == ["lists", "place"]               # placed again, the cards after
    assert got["table"] == []                                # the table or a phone: nothing to place


def test_a_tall_box_the_circle_at_its_top_the_three_under_it():
    got = _lists(1056, 1714)                                 # a vertical screen
    assert got["arr"] == "below" and got["align"] == "xMidYMin"
    assert got["legend"]["top"] >= round(920 * 1056 / 1000)  # under the circle
    assert got["feed"]["top"] > got["legend"]["top"] and got["feed"]["left"] == 12 and got["judge"]["right"] == 12


def test_the_bubble_sits_beside_its_target_on_its_outer_side_off_the_lists():
    got = json.loads(js_engine.run(SKY + r"""
const box = { w: 1900, h: 900 }, c = { x: 950, y: 450 }, size = { w: 300, h: 120 };
const right = { x: 1300, y: 400, w: 40, h: 40 }, left = { x: 500, y: 400, w: 40, h: 40 };
const a = InfraSky.bubbleAt(box, right, size, c, []);                                    // right of the centre: further right
const b = InfraSky.bubbleAt(box, left, size, c, []);                                     // left of it: further left
const list = { x: 1350, y: 300, w: 400, h: 300 };
const d = InfraSky.bubbleAt(box, right, size, c, [list]);                                // a list there: its inner side
const e = InfraSky.bubbleAt(box, { x: 1870, y: 850, w: 20, h: 20 }, size, c, []);       // at the corner: held within
const edge = { x: 1700, y: 400, w: 60, h: 40 };                                          // its outer side, held, over it
const f = InfraSky.bubbleAt(box, edge, size, c, []);
emit(JSON.stringify({ a, b, d, e, f }));
"""))
    assert got["a"]["left"] == 1356 and got["b"]["left"] == 500 - 300 - 16
    assert got["d"]["left"] + 300 <= 1350                    # off the list
    assert got["e"]["left"] + 300 <= 1900 - 8 and got["e"]["top"] + 120 <= 900 - 8
    assert got["f"]["left"] + 300 <= 1700                    # held within the box, it would cover its target: its inner side


_ROOM = r"""
const box = { w: 1256, h: 617 }, c = { x: 628, y: 308 }, size = { w: 340, h: 370 };
const lists = [{ x: 16, y: 16, w: 300, h: 240 }, { x: 940, y: 16, w: 300, h: 200 }, { x: 16, y: 470, w: 420, h: 133 }, { x: 336, y: 10, w: 584, h: 50 }];
const over = r => lists.some(o => r.left < o.x + o.w && r.left + size.w > o.x && r.top < o.y + o.h && r.top + r.h > o.y);
const t = { x: 40, y: 320, w: 20, h: 20 };
const whole = InfraSky.bubbleAt(box, t, size, c, lists, size.h), shorter = InfraSky.bubbleAt(box, t, size, c, lists);
const none = InfraSky.bubbleAt(box, { x: 40, y: 300, w: 20, h: 20 }, size, c, lists);
emit(JSON.stringify({ whole: whole.clear, shorter: [shorter.clear, shorter.h, over(shorter)], none: none.clear }));
"""


def test_a_tall_bubble_is_made_shorter_to_find_room_off_the_lists_or_says_there_is_none():
    """The second relecture: a bubble of 370 px (its verdicts) in a box of 1256 × 617 with its lists — held at the box's top,
    it lay over To judge or the feed. The tallest that finds a place off the lists; none: said (clear false)."""
    got = json.loads(js_engine.run(SKY + _ROOM))
    assert got["whole"] is False                              # at its full height, no place off the lists
    assert got["shorter"][0] is True and got["shorter"][1] < 370 and got["shorter"][2] is False
    assert got["none"] is False


def test_the_card_keeps_off_the_lists():
    got = json.loads(js_engine.run(SKY + r"""
const box = { w: 1900, h: 900 }, t = { x: 1300, y: 400, w: 40, h: 40 }, card = { w: 340, h: 300 }, c = { x: 950, y: 450, r: 100 };
const free = InfraSky.placeCard(box, t, card, c, null, []);
const list = { x: 1350, y: 150, w: 520, h: 600 };
const kept = InfraSky.placeCard(box, t, card, c, null, [list]);
const over = p => p.left < list.x + list.w && p.left + card.w > list.x && p.top < list.y + list.h && p.top + card.h > list.y;
emit(JSON.stringify({ free, kept, freeOver: over(free), keptOver: over(kept) }));
"""))
    assert got["freeOver"] and not got["keptOver"]           # its first place was over the list: another taken


_FULL_ON = r"""
const mk = id => ({ id, parentElement: null, kids: [], attrs: {}, hasAttribute(n) { return n in this.attrs; }, removeAttribute(n) { delete this.attrs[n]; }, append(...ns) { ns.forEach(n => { if (n.parentElement) n.parentElement.kids = n.parentElement.kids.filter(k => k !== n); n.parentElement = this; this.kids.push(n); }); } });
const col = mk('feed-col'), judge = mk('sky-judge'), feed = mk('sky-feed'), guard = mk('sky-guard'), wrap = mk('sky-wrap'), topo = mk('topo-body');
const nodes = ['judge-head', 'judge-list', 'guard-head', 'guard-list', 'feed-head', 'feed-list'].map(mk), legend = mk('sky-legend');
col.append(...nodes); topo.append(wrap); topo.append(legend);
const all = [col, judge, feed, guard, wrap, topo, legend, ...nodes];
const cls = new Set();
const doc = { getElementById: id => all.find(n => n.id === id) || null, querySelectorAll: () => [],
              body: { classList: { toggle: (c, on) => { if (on) cls.add(c); else cls.delete(c); } } } };
let _skyFeedClip = '';                                        // SKY7: the feed's clip, let go with its style
const run = (function (document) { FNS; return _skyFullOn; })(doc);
const where = () => ({ judge: nodes[1].parentElement.id, guard: nodes[3].parentElement.id, feed: nodes[5].parentElement.id, legend: legend.parentElement.id,
                       order: col.kids.map(k => k.id), full: cls.has('sky-full') });
const same = nodes[1];
run(true); const on = where(); const kept = doc.getElementById('judge-list') === same;
legend.attrs.style = 'left: 16px; width: 620px'; judge.attrs.style = 'right: 16px';    // placed in the sky
run(false); const off = where(); off.styles = [legend, judge].map(n => 'style' in n.attrs);
run(true); judge.id = 'gone'; run(true); const without = where();
emit(JSON.stringify({ on, kept, off, without }));
"""


def test_the_column_s_nodes_are_moved_into_the_sky_and_back_never_copied():
    """Driver's relecture: the same nodes, moved — their ids and listeners, JUG3's boxes and bar with them, never a copy."""
    got = json.loads(js_engine.run(_FULL_ON.replace("FNS", js_engine.take(JS, "_COL_NODES", "_skyFullOn"))))
    assert got["on"] == {"judge": "sky-judge", "guard": "sky-guard", "feed": "sky-feed", "legend": "sky-wrap", "order": [], "full": True}
    assert got["kept"]                                       # the very node, not a copy
    assert got["off"] == {"judge": "feed-col", "guard": "feed-col", "feed": "feed-col", "legend": "topo-body",
                          "order": ["judge-head", "judge-list", "guard-head", "guard-list", "feed-head", "feed-list"], "full": False,
                          "styles": [False, False]}      # their places let go (the relecture: a phone kept the legend's 620 px)
    assert got["without"]["full"] is False                   # no place in the sky: the column keeps them


def test_the_sky_takes_the_lists_on_a_desktop_s_360_only():
    got = json.loads(js_engine.run(js_engine.take(JS, "_skyFull") + r"""
let view = 'sky', phone = false, _configMode = false;
const _infraView = () => view, _isPhone = () => phone;
const out = [_skyFull()];
view = 'table'; out.push(_skyFull()); view = 'sky';
phone = true; out.push(_skyFull()); phone = false;
_configMode = true; out.push(_skyFull());
emit(JSON.stringify(out));
"""))
    assert got == [True, False, False, False]                # the 360° on a desktop; never the table, a phone, the configuration


def test_the_table_and_the_configuration_take_the_column_back_first():
    render = JS.split("\nfunction renderInfra() {", 1)[1].split("\n}\n", 1)[0]
    table = render.split("// OCT1 (#1240): else the table", 1)[1]
    assert table.index("_skyFullOn(false); _infraTools('');") < table.index("body.innerHTML = `")   # out before it is written over
    rebuilt = render.split("if (!graph || !list.contains(graph) || !body) {", 1)[1]
    assert rebuilt.index("_skyFullOn(false);") < rebuilt.index("list.innerHTML = ")
    config = JS.split("\nfunction toggleConfig() {", 1)[1].split("\n}\n", 1)[0]
    assert "if (_configMode) { _skyFullOn(false); _infraTools(''); }" in config and "if (!_configMode) renderInfra();" in config


_LINES = r"""
const pins = [], windows = [];
const InfraSkyDraw = { pinTo: f => pins.push(f) };
const showEscModal = (key, focus) => windows.push([key, focus]);
let full = true, modal = 0;
const _skyFull = () => full;
const _tiles = new Map([['k1', { key: 'k1', vm_name: 'vm-Web-01' }], ['k2', { key: 'k2', vm_name: 'vm-data-01' }]]);
const _escById = { e1: { id: 'e1', on: 'k2' } }, _toJudge = [{ id: 'e1', on: 'k2' }, { id: 'e9', on: 'nowhere' }];
const _onTile = (e, r) => e.on === r.key;
const doc = { getElementById: id => { modal++; throw new Error('the modal: ' + id); } };
const row = vm => ({ target: { closest: () => ({ dataset: { vm } }) } });
(function (document) {
  FNS
  const out = {};
  openJudgeLine('e1'); out.judge = [pins.slice(), windows.slice()];                     // its tile pinned, its VM's window on it
  openJudgeLine('e9'); out.no_tile = [pins.length, windows[1]];                           // no tile: the window of the card alone
  full = false; openJudgeLine('e1'); out.table_line = [pins.length, windows[2]]; full = true;   // the table: its window, nothing pinned
  _feedLineClick(row('VM-WEB-01')); out.feed = pins.slice(1);                            // its VM's, whatever the case
  _feedLineClick(row('vm-gone')); _feedLineClick(row(undefined)); out.feed_none = pins.length;
  full = false; _feedLineClick(row('vm-web-01')); out.table = pins.length;                          // the table: nothing pinned
  emit(JSON.stringify(out));
})(doc);
"""


def test_a_line_of_to_judge_opens_its_vms_window_and_one_of_the_feed_its_tile_s_bubble_in_the_sky():
    """JUG6 (Jonathan 29/11, « Une seule fenêtre »): a line of To judge opens its VM's window, on its card — in the
    sky its tile pinned behind it; a card on no tile, its window alone. A line of the feed, its tile's bubble."""
    fns = js_engine.take(JS, "_tileOfCard", "_tileOfVm", "openJudgeLine", "_feedLineClick")
    got = json.loads(js_engine.run(_LINES.replace("FNS", fns)))
    assert got["judge"] == [[{"a": "k2"}], [["k2", "e1"]]]
    assert got["no_tile"] == [1, [None, "e9"]]
    assert got["table_line"] == [1, ["k2", "e1"]]
    assert got["feed"] == [{"a": "k1"}]
    assert got["feed_none"] == 2 and got["table"] == 2


_BUBBLE = r"""
let writes = 0, focused = [], active = null, blocked = '', full = true, pinned = { a: 'k' };
const btn = (on) => ({ tagName: 'BUTTON', attrs: { 'data-on-click': on }, disabled: false, removed: false,
  getAttribute(n) { return this.attrs[n] || null; }, remove() { this.removed = true; }, closest: () => null });
let buttons = [];
const el = { hidden: true, dataset: {}, style: {}, offsetWidth: 300, offsetHeight: 120, childElementCount: 0,
  set innerHTML(v) { writes++; this.childElementCount = 1; this.html = v; buttons = [...v.matchAll(/data-on-click="(\w+)"/g)].map(m => btn(m[1])); },
  replaceChildren() { this.childElementCount = 0; buttons = []; }, contains: x => x === active,
  querySelectorAll: () => buttons };
const doc = { getElementById: id => (id === 'sky-bubble' ? el : null), get activeElement() { return active; } };
const InfraSkyDraw = { pinned: () => pinned, focusOn: f => focused.push(f) };
let _skyModelLast = { tiles: [{ key: 'k', s: { p: 'isolated' } }, { key: 'o', s: {} }] };
const _skyCtx = { vmEscs: [{ id: 'e1', on: 'k' }, { id: 'e2', on: 'o' }] };
const _tiles = new Map([['k', { key: 'k', vm_name: 'web-1' }], ['o', { key: 'o', vm_name: 'dev-1' }], ['a', { key: 'a', vm_name: 'web-2' }]]);
const _onTile = (e, r) => e.on === r.key, _isOor = r => r.key === 'o', _writesBlocked = () => blocked;
const _toJudge = [{ id: 'j1', on: 'k', action: 'isolate_vm', confidence: 0.88, explanation: 'shadow copies deleted' },
                  { id: 'x1', on: 'k', action: 'block_suspicious_ip', action_params: { ip: '203.0.113.7', port: 22 }, exercise: true, exercise_run: 'run-42',
                    time_unreadable: true, proposed_verdict: { verdict: 'right', drill: 'drill-ssh', rule: 'ssh-brute-force', after_s: 12, within_s: 60 } },
                  { id: 'j2', on: 'a', action: 'block_suspicious_ip', explanation: 'a scan, acknowledged' }];
const actionLabelVerb = a => ({ isolate_vm: 'Isolate VM', block_suspicious_ip: 'Block IP' }[a] || a), escTitle = c => c.title || '?';
const _groupEscs = escs => escs.map(e => [e]);
const _renderEscGroup = (g, r) => `<div><button data-on-click="doApproveAction">▶ Approve &amp; execute</button><button data-on-click="doAckAll">✓ Ack</button></div>`;
const _skyFull = () => full, _skyPlaceBubble = () => {}, _tileHealth = () => null;   // SKY16: no watched tile here
let _skyCardFull = false, _skyAuto = null, _skyBubbleLast = '', _skyBubbleGuard = '', _skyBubbleOf = null;
(function (document) {
  FNS
  const out = {};
  _skyBubble(); out.open = [el.hidden, writes, el.html.includes('ISOLATED'), el.html.includes('Approve'), el.html.includes('open its card')];
  out.judge = [el.html.includes('data-on-click="judgeIn"'), el.html.includes('judgeFromBubble'), el.html.includes('note (optional)'),
               el.html.match(/<button type="button" class="sky-bubble-judge-link" data-on-click="showEscModal" data-click-args="([^"]*)">([^<]*)<\/button>/)];
  _skyBubble(); _skyBubble(); out.at_rest = writes;                                                   // nothing rewritten at rest
  blocked = 'read-only'; _skyBubble(); out.read_only = buttons.filter(b => b.disabled).map(b => b.attrs['data-on-click']);
  blocked = ''; pinned = { a: 'o' }; _skyBubble(); out.out_of_reach = buttons.filter(b => !b.removed).map(b => b.attrs['data-on-click']);
  pinned = { a: 'a' }; _skyBubble(); out.acked = [el.html.includes('nothing waits here'), el.html.includes('1 to judge · details ▸'), buttons.filter(b => b.attrs['data-on-click'] === 'showEscModal').length];
  pinned = { a: 'o' }; _skyBubble();
  active = buttons[0]; pinned = null; _skyBubble(); out.closed = [el.hidden, focused];                // closed from within
  pinned = { a: 'k' }; _skyCardFull = true; _skyBubble(); out.card_open = el.hidden;                  // its card open: no bubble
  _skyCardFull = false; full = false; _skyBubble(); out.table = el.hidden;
  emit(JSON.stringify(out));
})(doc);
"""


def test_the_bubble_shows_what_waits_with_the_tile_s_buttons_and_the_card_s_guards():
    fns = js_engine.take(JS, "_attr", "_on", "_WRITE_HANDLERS", "_OOR_DROPS", "_dropWrites", "_applyReadOnlyGuards", "_skyFocusSig",
                         "_skyBubbleKey", "_skyBubbleHtml", "_skyBubble")
    got = json.loads(js_engine.run(_BUBBLE.replace("FNS", fns)))
    assert got["open"] == [False, 1, True, True, True]       # its state, its card's buttons, « open its card ▸ »
    assert got["at_rest"] == 1
    assert "doApproveAction" in got["read_only"] and "skyBubbleClose" not in got["read_only"]
    assert "doApproveAction" not in got["out_of_reach"] and "skyBubbleClose" in got["out_of_reach"]   # nothing written out of reach
    assert got["closed"] == [True, [{"a": "o"}]]             # the focus back on what it was on
    # JUG6 (Jonathan 29/11): its tile's cards to judge — an acknowledged one too, never « nothing waits here » —
    # counted, one way to them: its VM's window, on the first; no verdict, no note of the bubble's own any more.
    judge_in, from_bubble, note, link = got["judge"]
    assert (judge_in, from_bubble, note) == (False, False, False)
    assert link[1:] == ["[&quot;k&quot;,&quot;j1&quot;]", "⚖ 2 to judge · details ▸"]
    assert got["acked"] == [False, True, 1]
    assert got["card_open"] is True and got["table"] is True


_AUTO = r"""
let clock = Date.parse('2026-11-27T12:00:00Z'), pinned = null, timers = [], modalOpen = false, _state = {};
const Date_ = { now: () => clock + 120000, parse: s => Date.parse(s) };      // the browser's clock, two minutes ahead
const setTimeout_ = (fn, ms) => { timers.push({ fn, at: clock + ms }); return timers.length; };
const doc = { getElementById: id => (id === 'modal' ? { classList: { contains: c => c === 'open' && modalOpen } } : null) };
const InfraSkyDraw = { pinned: () => pinned };
const _tiles = new Map([['k', { key: 'k' }], ['j', { key: 'j' }]]);
const _onTile = (e, r) => e.on === r.key, _isHeld = e => e.held, _skyFull = () => true, _skyBubble = () => {};
let _toJudge = [{ id: 'v1' }], _skySeen = null, _skyAuto = null, _skyAutoT = 0, _skyCardFull = false;
const ago = s => new Date(clock - s * 1000).toISOString(), iso = t => new Date(t).toISOString();   // the server's clock
(function (Date, setTimeout, clearTimeout, document) {
  SKY_SRC
  FNS
  const out = {};
  _skyAsks({ vmEscs: [{ id: 'early', on: 'k', held: true, created_at: ago(5) }] }); out.before_state = [_skySeen, _skyAuto];
  _state = { now: iso(clock) };
  _skyAsks({ vmEscs: [{ id: 'found', on: 'k', held: true, created_at: ago(5) }] }); out.found = _skyAuto;           // the first state's
  _skyAsks({ vmEscs: [{ id: 'old', on: 'k', held: true, created_at: ago(300) }] }); out.old = _skyAuto;              // five minutes old
  _skyAsks({ vmEscs: [{ id: 'h1', on: 'k', held: true, created_at: ago(10) }] }); out.fresh = _skyAuto && [_skyAuto.key, _skyAuto.until - Date.now()];
  _skyAuto = null; _skyAsks({ vmEscs: [{ id: 'h1', on: 'k', held: true, created_at: ago(12) }] }); out.again = _skyAuto;   // seen: once
  pinned = { a: 'j' }; _skyAsks({ vmEscs: [{ id: 'v1', on: 'j', created_at: ago(5) }] }); out.pinned = _skyAuto;           // pinned: none
  pinned = null; _skyAsks({ vmEscs: [{ id: 'v2', on: 'j', verdict: 'right', created_at: ago(5) }] }); out.judged = _skyAuto;
  modalOpen = true; _skyAsks({ vmEscs: [{ id: 'h3', on: 'j', held: true, created_at: ago(3) }] }); out.modal = _skyAuto; modalOpen = false;
  _skyAuto = { key: 'k', until: Date.now() + 60000, held: false };
  clock += 30000; out.key_30s = _skyBubbleKey(); _skyAutoEnd(); out.kept_30s = !!_skyAuto;
  clock += 31000; out.key_61s = _skyBubbleKey(); _skyAutoEnd(); out.gone_61s = _skyAuto;
  _skyAuto = { key: 'k', until: Date.now() - 1, held: true }; _skyAutoEnd(); out.held = !!_skyAuto;                    // under the pointer
  emit(JSON.stringify(out));
})(Date_, setTimeout_, () => {}, doc);
"""


def test_a_card_that_comes_to_judge_or_to_approve_opens_its_bubble_by_itself_for_a_minute():
    fns = js_engine.take(JS, "_skyNew", "_skyAsks", "_skyAutoEnd", "_skyBubbleKey")
    got = json.loads(js_engine.run(_AUTO.replace("SKY_SRC", SKY).replace("FNS", fns)))
    assert got["before_state"] == [None, None]               # no state read yet: nothing taken as seen, nothing opened
    assert got["found"] is None                              # the cards a page finds when it loads: no news, however young
    assert got["old"] is None                                # five minutes old: no news
    assert got["fresh"] == ["k", 60000]                      # by the server's clock (the browser's two minutes ahead)
    assert got["again"] is None and got["pinned"] is None and got["judged"] is None
    assert got["modal"] is None                              # never under an open window (the relecture)
    assert got["key_30s"] == "k" and got["kept_30s"] is True
    assert got["key_61s"] is None and got["gone_61s"] is None
    assert got["held"] is True                               # kept while the pointer is on it


def test_group_by_goes_into_the_header_written_only_when_it_changes():
    got = json.loads(js_engine.run(r"""
let writes = 0, active = null;
const tools = { id: 'infra-tools', dataset: {}, set innerHTML(v) { writes++; this.html = v; }, contains: x => x === active,
                querySelectorAll: () => [{ dataset: { grp: 'rg' }, focus: o => { tools.focused = o; } }] };
const head = { insertBefore: () => {} };
const doc = { getElementById: id => ({ 'right-col-header': head, 'infra-tools': tools }[id] || null), get activeElement() { return active; } };
(function (document) {
  FNS
  _infraTools('<b>bar</b>'); _infraTools('<b>bar</b>');
  active = { dataset: { grp: 'rg' } }; _infraTools('<b>bar, pressed</b>');
  emit(JSON.stringify([writes, tools.focused || null]));
})(doc);
""".replace("FNS", js_engine.take(JS, "_infraTools"))))
    assert got == [2, {"preventScroll": True}]               # once, then again only when changed — its pressed button's focus kept


def test_the_legend_in_the_sky_folds_to_its_two_lines_of_lines_beside_its_name():
    legend = JS.split("\nfunction _legend(view) {", 1)[1].split("\n}\n", 1)[0]
    rows = [r.split("</span>", 1)[0] for r in legend.split('<span class="lg-h">')[1:]]
    assert rows == ["MODULES", "WAITING", "DONE", "DOTS", "TILES"]           # folded: the 2nd and 3rd kept
    assert ("body.sky-full #sky-legend.folded .legend > .lg-row:nth-child(1), "
            "body.sky-full #sky-legend.folded .legend > .lg-row:nth-child(n+4) { display: none; }") in BASE
    html = JS.split("\nfunction _skyLegendHtml() {", 1)[1].split("\n}\n", 1)[0]
    assert html.index("LEGEND <button") < html.index("_legend()")            # « more » beside its name
    assert "localStorage.setItem('eregion.skyLegend'" in JS                  # kept per browser


def test_the_table_and_a_phone_are_left_as_they_were():
    """Every rule of SKY6 that touches a node of the page is under body.sky-full: without the class (the table, a phone, the
    configuration), nothing changes. The phone's block stays the stylesheet's last (test_console_phone)."""
    block = BASE.split("/* ── SKY6 (#1268", 1)[1].split("/* ── A phone (MOB4", 1)[0]
    for line in block.splitlines():
        rule = line.strip()
        if not rule or rule.startswith("/*") or rule.startswith("*") or "{" not in rule or rule.startswith("."):
            continue
        selectors = rule.split("{", 1)[0]
        if selectors.startswith("#infra-tools"):
            continue                                         # the header's own slot, empty without the sky
        assert all(s.strip().startswith("body.sky-full") for s in selectors.split(",")), rule
    assert "@media" not in block


_SCROLL = r"""
const lists = { 'judge-list': { scrollTop: 300 }, 'feed-list': { scrollTop: 120 } };
// A container measured without its maxHeight lets its list grow: the list scrolls back to its top, as a browser does.
const box = (list, h) => ({ offsetHeight: h, style: new Proxy({}, { set(o, k, v) { o[k] = v; if (k === 'maxHeight' && v === '' && list) lists[list].scrollTop = 0; return true; } }) });
const els = { 'sky-wrap': { clientWidth: 1256, clientHeight: 900, dataset: {} }, 'sky-judge': box('judge-list', 300), 'sky-feed': box('feed-list', 400),
              'sky-legend': box(null, 90), 'sky-guard': box(null, 120), ...lists };
const doc = { getElementById: id => els[id] || null };
const InfraSkyDraw = { align() {} }, _skyFull = () => true;
// SKY7: the feed's widths and its lines, the page's own (tests/unit/test_console_sky_feed.py).
const _skyModelLast = null, _groupBy = 'rg', _skyFeedWidths = () => ({ natural: NaN, least: NaN }), _skyFeedLines = () => {};
let _skyLayout = null;
(function (document) {
  SKY_SRC
  FNS
  _skyLists();
  emit(JSON.stringify([lists['judge-list'].scrollTop, lists['feed-list'].scrollTop, els['sky-wrap'].dataset.arr]));
})(doc);
"""


def test_the_lists_keep_where_they_were_read_when_they_are_placed_again():
    """The relecture: measured without their maxHeight at each refresh, To judge scrolled back to its top (300 → 0)."""
    got = json.loads(js_engine.run(_SCROLL.replace("SKY_SRC", SKY).replace("FNS", js_engine.take(JS, "_skyLists"))))
    assert got == [300, 120, "left"]


_ZOOM = r"""
const zoomed = h => ({ offsetHeight: h, style: {}, read: [], getBoundingClientRect() { this.read.push(this.style.width); return { height: h * (Number(this.style.zoom) || 1) }; } });
const els = { 'sky-wrap': { clientWidth: 3840, clientHeight: 1800, dataset: {} }, 'sky-judge': zoomed(300), 'sky-feed': zoomed(400),
              'sky-legend': zoomed(60), 'sky-guard': zoomed(120) };
const doc = { getElementById: id => els[id] || null };
const InfraSkyDraw = { align() {} }, _skyFull = () => true;
let widthsAt = null;
const _skyModelLast = null, _groupBy = 'rg', _skyFeedWidths = z => { widthsAt = z; return { natural: NaN, least: NaN }; }, _skyFeedLines = () => {};
let _skyLayout = null;
const seen = () => Object.fromEntries(['sky-judge', 'sky-feed', 'sky-legend', 'sky-guard'].map(id => [id, Object.assign({}, els[id].style)]));
(function (document) {
  SKY_SRC
  FNS
  const out = {};
  _skyLists(); out.wide = seen(); out.layout = { zoom: _skyLayout.zoom, judge: _skyLayout.judge, legend: _skyLayout.legend }; out.widthsAt = widthsAt;
  out.read = Object.fromEntries(['sky-judge', 'sky-guard'].map(id => [id, [...new Set(els[id].read)]]));
  els['sky-wrap'].clientWidth = 1256; els['sky-wrap'].clientHeight = 900;
  _skyLists(); out.narrow = seen(); out.narrowZoom = _skyLayout.zoom; out.narrowAt = widthsAt;
  emit(JSON.stringify(out));
})(doc);
"""


def test_the_page_sets_the_lists_zoom_and_writes_their_places_in_their_own_px():
    """SKY15: the page sets the four lists' zoom (InfraSky.listZoom) — a width or a place written in their own px (÷ z),
    a height read as drawn (the zoom in it), the feed's widths in the box's px; back to 1, the zoom let go."""
    got = json.loads(js_engine.run(_ZOOM.replace("SKY_SRC", SKY).replace("FNS", js_engine.take(JS, "_skyLists"))))
    assert got["layout"]["zoom"] == 1.5 and got["widthsAt"] == 1.5
    for el in ("sky-judge", "sky-feed", "sky-legend", "sky-guard"):
        assert got["wide"][el]["zoom"] == "1.5", el
        assert got["narrow"][el]["zoom"] == "", el                       # 1: no zoom left on it
    j = got["wide"]["sky-judge"]
    assert j["width"] == "440px" and j["right"] == "10.7px" and j["top"] == "10.7px"   # 660 and 16 px of the box, ÷ 1.5
    assert j["maxHeight"] == f"{round(got['layout']['judge']['maxH'] / 1.5 * 10) / 10:g}px"
    # A height read as drawn: GUARDRAILS' 120 px of its own are 180 of the box, To judge the rest of the column
    # (1800 − 16 − 180 − 14 − 32; its own 120, 1618: To judge over GUARDRAILS). SKY22: a 4K's window (3840 × 1800), where
    # the circle at ×1.96 lets the lists reach ×1.5 — no longer the 34″'s (×1.26 since, the circle's own scale).
    assert got["layout"]["judge"]["maxH"] == 1558
    # Measured at the width it will be given, in its own px: 660 px of the box, 440 of its own (660: its text wrapped
    # wider than it will be, its height too short).
    assert got["read"] == {"sky-judge": ["440px"], "sky-guard": ["440px"]}
    lg = got["wide"]["sky-legend"]
    assert float(lg["width"][:-2]) == round(got["layout"]["legend"]["width"] / 1.5 * 10) / 10
    assert got["narrowZoom"] == 1 and got["narrowAt"] == 1
    # SKY24: as wide as the circle lets it, at most COL — no longer 300 (a tall To judge, 414 px here).
    assert got["narrow"]["sky-judge"]["width"] == "414px" and got["narrow"]["sky-judge"]["left"] == "10px"


_FALLBACK = r"""
const style = {}, classes = new Set();
const box = { hidden: false, offsetWidth: 340, offsetHeight: 300, style, classList: { contains: c => classes.has(c), remove: c => classes.delete(c), toggle: (c, on) => { if (on) classes.add(c); else classes.delete(c); } }, scrollIntoView() {} };
const wrap = { dataset: { arr: 'corners' }, getBoundingClientRect: () => ({ left: 0, top: 0, width: 640, height: 640, right: 640, bottom: 640 }) };
const doc = { getElementById: id => ({ 'sky-panel': box, 'sky-wrap': wrap }[id] || null) };
const win = { innerHeight: 640 };
let full = true, _sheetH = 0, _skyDock = { w: -1, docked: false };
const InfraSkyDraw = { pinned: () => ({ a: 'k' }), centre: () => ({ x: 320, y: 320, r: 300 }), rectOf: () => ({ left: 420, top: 310, width: 20, height: 20, right: 440, bottom: 330 }) };
const _isPhone = () => false, _skyFull = () => full, _skyListRects = () => [];
(function (document, window) {
  SKY_SRC
  FNS
  _skyPlaceCard(true); const sky = [classes.has('docked'), style.left || '', style.top || ''];
  full = false; _skyPlaceCard(true); const table = classes.has('docked');
  emit(JSON.stringify({ sky, table }));
})(doc, win);
"""


def test_in_the_sky_the_card_is_never_laid_under_the_circle():
    """Nowhere off the disc (a large centre in a small window): in the sky, over the disc's edge then — the sky fills the
    window, nothing lies under the circle; elsewhere (no sky), under it, as SKY4 did."""
    got = json.loads(js_engine.run(_FALLBACK.replace("SKY_SRC", SKY).replace("FNS", js_engine.take(JS, "_skyPlaceCard"))))
    assert got["sky"][0] is False and got["sky"][1].endswith("px") and got["sky"][2].endswith("px")
    assert got["table"] is True


_PLACE_BUBBLE = r"""
let _skyAuto = { key: 'k' }, _skyBubbleLast = 'x', _skyBubbleGuard = 'y', target = { left: 40, top: 320, width: 20, height: 20, right: 60, bottom: 340 };
const el = { hidden: false, dataset: { key: 'k', auto: '' }, style: {}, offsetWidth: 340, offsetHeight: 200, scrollHeight: 600, replaceChildren() { this.emptied = true; } };
const wrap = { dataset: { arr: 'corners' }, getBoundingClientRect: () => ({ left: 0, top: 0, width: 1256, height: 617, right: 1256, bottom: 617 }) };
const doc = { getElementById: id => ({ 'sky-bubble': el, 'sky-wrap': wrap }[id] || null) };
const InfraSkyDraw = { rectOf: () => target, systemOf: () => null, centre: () => ({ x: 628, y: 308, r: 120 }) };
const lists = [{ x: 16, y: 16, w: 300, h: 240 }, { x: 940, y: 16, w: 300, h: 200 }, { x: 16, y: 470, w: 420, h: 133 }, { x: 336, y: 10, w: 584, h: 50 }];
const _skyListRects = () => lists;
(function (document) {
  SKY_SRC
  FNS
  const out = {};
  _skyPlaceBubble(); out.clicked = [el.hidden, el.style.maxHeight, el.style.left, el.style.top];
  target = { left: 40, top: 300, width: 20, height: 20, right: 60, bottom: 320 };                    // no room at all
  _skyPlaceBubble(); out.clicked_no_room = el.hidden;                                                   // a clicked one: shown
  el.dataset.auto = '1'; _skyPlaceBubble(); out.auto_no_room = [el.hidden, _skyAuto, !!el.emptied];    // by itself: none
  emit(JSON.stringify(out));
})(doc);
"""


def test_the_bubble_is_held_off_the_lists_in_every_arrangement_and_by_itself_opens_only_with_room():
    got = json.loads(js_engine.run(_PLACE_BUBBLE.replace("SKY_SRC", SKY).replace("FNS", js_engine.take(JS, "_skyPlaceBubble"))))
    hidden, most, left, top = got["clicked"]
    assert hidden is False and most.endswith("px") and int(most[:-2]) < 370 and left.endswith("px")   # shorter, its content scrolls
    assert got["clicked_no_room"] is False                    # a click: it opens all the same, off its target
    assert got["auto_no_room"] == [True, None, True]          # by itself, with no room off the lists: not at all


_CARD_TALL = r"""
const style = {}, classes = new Set();
const box = { hidden: false, offsetWidth: 340, offsetHeight: 300, style, classList: { contains: c => classes.has(c), remove: c => classes.delete(c), toggle: (c, on) => { if (on) classes.add(c); else classes.delete(c); } }, scrollIntoView() {} };
const wrap = { dataset: { arr: 'below' }, getBoundingClientRect: () => ({ left: 0, top: 0, width: 880, height: 1300, right: 880, bottom: 1300 }) };
const doc = { getElementById: id => ({ 'sky-panel': box, 'sky-wrap': wrap }[id] || null) };
const win = { innerHeight: 1300 };
let _sheetH = 0, _skyDock = { w: -1, docked: false };
// The circle at the top (0–810), the lists under it from 820 — the target at the circle's foot.
const InfraSkyDraw = { pinned: () => ({ a: 'k' }), centre: () => ({ x: 440, y: 405, r: 380 }), rectOf: () => ({ left: 600, top: 760, width: 20, height: 20, right: 620, bottom: 780 }) };
const _isPhone = () => false, _skyFull = () => true, _skyListRects = () => [{ x: 12, y: 820, w: 856, h: 80 }, { x: 12, y: 910, w: 422, h: 380 }, { x: 446, y: 910, w: 422, h: 380 }];
(function (document, window) {
  SKY_SRC
  FNS
  _skyPlaceCard(true);
  emit(JSON.stringify([parseFloat(style.top) + 300, classes.has('docked')]));
})(doc, win);
"""


def test_in_a_tall_window_the_card_is_held_above_the_lists():
    """The relecture: at 900 × 1400, « open its card ▸ » laid the card over the feed, 721 px from its target."""
    bottom, docked = json.loads(js_engine.run(_CARD_TALL.replace("SKY_SRC", SKY).replace("FNS", js_engine.take(JS, "_skyPlaceCard"))))
    assert docked is False and bottom <= 820


def test_to_judge_at_the_left_of_the_circle_is_as_wide_as_the_circle_lets_it():
    """SKY24 (#2151; Jonathan 21/12, « une barre de slide horizontale sur la colonne to judge sur un petit écran alors
    qu'on a la place »): the circle at the right, To judge was held to 300 px — a card's head (EXERCISE, DETECT ONLY,
    its time) no longer held in it, its time out of the list. As wide as in the sides now (COL, 440), the circle
    permitting; never into it."""
    for w, h in ((1415, 1025), (1056, 754), (1696, 1234), (1256, 900)):        # Jonathan's window, then SKY7's
        got = _lists(w, h)
        assert got["arr"] == "left" and got["judge"]["width"] == 440, (w, h, got["judge"])
        assert got["gap"]["judge"] >= 0, (w, h, got["gap"])
    for w, h in ((1415, 1025), (1696, 1234)):                     # tall: narrower where the circle comes, still past 300
        got = _lists(w, h, tall=True)
        assert 300 < got["judge"]["width"] < 440 and got["gap"]["judge"] >= 0, (w, h, got["judge"], got["gap"])
    for w, h in ((900, 700), (760, 900)):                         # a small box: what the circle leaves, at least 200
        for tall in (False, True):
            got = _lists(w, h, tall=tall)
            assert 200 <= got["judge"]["width"] <= 440 and got["gap"]["judge"] >= 0, (w, h, tall, got["judge"])


def _sky_rule(selector):
    """The declarations of every rule of BASE for exactly `selector`, merged in their order (a later one wins)."""
    got = {}
    for m in re.finditer(r"(?m)^\s*([^{}\n]+?)\s*\{([^{}]*)\}", BASE):
        if selector in [s.strip() for s in m.group(1).split(",")]:
            for decl in m.group(2).split(";"):
                if ":" in decl:
                    k, v = decl.split(":", 1)
                    got[k.strip()] = v.split("/*")[0].strip()
    return got


def test_in_the_sky_a_card_s_head_cuts_its_time_never_the_list_scrolled_sideways():
    """SKY24: in a narrow To judge, the title cut to nothing (JUG8), the time « 10:42 UTC · 27m ago » went on past the
    list's edge — a bar to scroll it sideways. The time gives way too now (« … »), the head held in its line; the
    title takes what is left, never more than its text (measured in a Chromium at 200 to 440 px)."""
    head = _sky_rule("body.sky-full #judge-list .judge-head")
    assert head.get("overflow") in ("hidden", "clip") and head.get("min-width") == "0", head   # clip: SUI6
    ts = _sky_rule("body.sky-full #judge-list .judge-ts")
    assert ts.get("flex-shrink") == "1" and ts.get("min-width") == "0", ts
    assert ts.get("overflow") == "hidden" and ts.get("text-overflow") == "ellipsis" and ts.get("white-space") == "nowrap", ts
    what = _sky_rule("body.sky-full #judge-list .judge-what")
    grow, shrink, basis = what.get("flex", "").split()
    assert int(grow) >= 100 and shrink == "1" and basis == "0" and what.get("max-width") == "max-content", what
    assert what.get("text-overflow") == "ellipsis" and what.get("min-width") == "0", what


def _px(value):
    """« 3px » → 3.0; anything else (none, a keyword) → 0."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)px", (value or "").strip())
    return float(m.group(1)) if m else 0.0


def test_in_the_sky_a_card_s_head_never_cuts_the_focus_ring_of_its_box_nor_of_its_fold():
    """SUI6 (#2166, SKY24's review): the head held in its line by `overflow: hidden` cut the focus ring of a card's
    box and of a group's fold — the keyboard no longer saw where it was. Clipped now, never a scroll box, as far
    past its edge as the fold's ring reaches (its width, its offset): the box's ring, the browser's, within it too
    (measured in a Chromium: `hidden` and a clip without margin cut both; 3 px, both whole, no sideways scroll)."""
    head = _sky_rule("body.sky-full #judge-list .judge-head")
    assert head.get("overflow") == "clip", head                    # hidden: a scroll box, its edge cuts the ring
    fold = _sky_rule(".grp-fold:focus-visible")
    ring = _px(fold.get("outline", "").split()[0]) + _px(fold.get("outline-offset"))
    assert ring >= 3, fold
    assert _px(head.get("overflow-clip-margin")) >= ring, (head, fold)
