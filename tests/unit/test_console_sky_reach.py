"""SKY25 (#2189; Jonathan 23/12, on Imladris at half a screen: « le nom à rallonge … qui passe sous live feed et live
feed qui passe sur … SEEN, OUT OF REACH »): nothing the sky writes under a list.

- A name (a star's, a sun's and its line) cut to the room it has before a list or the drawing's edge, its end an
  ellipsis, whole on hover (its `<title>`); no list known, whole as SKY7 says (« Le nom entier partout »). A lone star
  whose name is cut turns it the other way when it keeps more of it there.
- A sector's name along its arc where no list and no name that stays put covers it: out from its middle a letter at a
  time, its letters within the sector and half the gaps beside it; none free, its middle.
- A sector out of reach beside the tenant's, on the side its workspaces stand on DETECT's arc: its line short, never up
  to the frame's edge across the sky.

The rules run as they are (infra_sky.js); the drawing (infra_sky_draw.js) on the DOM of test_console_sky_labels.py that
measures, its svg the drawing's own box on the screen (tests/unit/js_engine.py).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from tests.unit import js_engine
from tests.unit.test_console_sky_labels import _MEASURING

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
DRAW = (STATIC / "infra_sky_draw.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")

# The bench's sample, its identifiers neutral (no real one in the repository).
LONG = "sample-exercise-shareable-link-rg-0a1b2c3d4"


# ── A name cut to its room ────────────────────────────────────────────────────────────────────────────────────────
_FIT = r"""
SKY_SRC
const S = InfraSky, view = { x0: 0, y0: 0, x1: 1000, y1: 920 };
const K = rects => ({ view, rects: rects.map(([x0, y0, x1, y1, disc]) => ({ x0, y0, x1, y1, disc: disc || 0 })) });
const N = 'LONG', F = (...a) => S.fitName(...a);
emit(JSON.stringify({
  nokeep: F(N, 900, 100, 10, 'start', null), whole: F('vm-0', 100, 100, 10, 'start', K([])), empty: F('', 100, 100, 10, 'start', K([])),
  edge: F(N, 900, 100, 10, 'start', K([])), list: F(N, 100, 100, 10, 'start', K([[300, 50, 600, 150]])),
  under: F(N, 400, 100, 10, 'start', K([[300, 50, 600, 150]])), band: F(N, 100, 300, 10, 'start', K([[300, 50, 600, 150]])),
  end: F(N, 400, 100, 10, 'end', K([[0, 50, 250, 150]])), middle: F(N, 400, 100, 10, 'middle', K([[0, 50, 300, 150]])),
  tiny: F(N, 100, 100, 10, 'start', K([[108, 50, 600, 150]])), one: F(N, 100, 100, 10, 'start', K([[110, 50, 600, 150]])),
  arc: F(N, 200, 460, 10, 'end', K([[0, 400, 450, 520, 372]])), flat: F(N, 200, 460, 10, 'end', K([[0, 400, 450, 520]])),
  inside: F(N, 300, 460, 10, 'start', K([[200, 400, 450, 520, 372]])), adv: S.ADV }));
"""


@pytest.fixture(scope="module")
def fit() -> dict:
    return json.loads(js_engine.run(_FIT.replace("SKY_SRC", SKY).replace("LONG", LONG)))


def test_no_list_known_the_name_whole(fit):
    assert fit["nokeep"] == LONG and fit["whole"] == "vm-0" and fit["empty"] == ""
    assert fit["band"] == LONG                      # a list beside it, not in its band: its room to the drawing's edge


def test_a_name_cut_to_its_room_its_end_an_ellipsis(fit):
    # A letter, 0.62 of its size (6.2 at 10); its room less 2: 98 at the edge → 15 letters, 14 and « … ».
    assert fit["adv"] == 0.62
    assert fit["edge"] == LONG[:14] + "…"
    assert fit["list"] == LONG[:30] + "…"            # before the list: 200 − 2 → 31
    assert fit["end"] == LONG[:22] + "…"             # running left, its room at its left: 150 − 2 → 23
    assert fit["middle"] == LONG[:30] + "…"          # both ways: twice the nearer, 2 × 100 − 2 → 31
    assert (fit["tiny"], fit["one"]) == ("", "…")    # no room for a letter, nothing; for one, the ellipsis


def test_its_foot_under_a_list_nothing(fit):
    assert fit["under"] == ""


def test_a_list_clipped_at_the_arc_lets_the_sky_show_inside(fit):
    # The feed laid along the arc (SKY13): inside the disc, nothing barred; beyond it, the list's.
    assert fit["inside"] == LONG
    assert fit["arc"] == LONG[:10] + "…" and fit["flat"] == ""


# ── A sector's words off the lists ────────────────────────────────────────────────────────────────────────────────
_RING = r"""
SKY_SRC
const S = InfraSky, view = { x0: 0, y0: 0, x1: 1000, y1: 920 }, up = -Math.PI / 2;
const K = rects => ({ view, rects: rects.map(([x0, y0, x1, y1]) => ({ x0, y0, x1, y1, disc: 0 })) });
const touches = (mid, n, keep) => S.ringLetters(mid, n, 10.5, 1, 380, false)
  .some(r => keep.rects.some(k => k.x0 < r.x1 && k.x1 > r.x0 && k.y0 < r.y1 && k.y1 > r.y0));
const P = (half, rects, n = 10) => S.ringPlace(up - half, up + half, n, 10.5, 1, 380, false, rects && K(rects));
const step = (10.5 * S.ADV + 1) / 380, over = [[450, 0, 550, 200]], left = [[0, 0, 550, 200]];
const letters = S.ringLetters(up, 4, 10, 1, 300, false), under = S.ringLetters(Math.PI / 2, 4, 10, 1, 300, true);
const placed = P(0.5, over), right = P(0.5, left);
// SKY25 (review): a sector's name cut to the room its sector leaves it — 60 px free at the top, then none.
const F = (rects, text = 'ABCDEFGHIJ') => S.ringFit(up - 0.5, up + 0.5, text, 10.5, 1, 380, false, rects && K(rects));
const window60 = [[0, 0, 470, 200], [530, 0, 1000, 200]], cut = F(window60);
const fits = { whole: F([]), unknown: F(null), cut, blocked: F([[0, 0, 1000, 200]]), empty: F([], ''),
  clear: !touches(cut.mid, [...cut.text].length, K(window60)),
  miss: [S.ringPlace(up - 0.5, up + 0.5, 10, 10.5, 1, 380, false, K([[0, 0, 1000, 200]]), 0.16, null),
         S.ringPlace(up - 0.5, up + 0.5, 10, 10.5, 1, 380, false, K([]), 0.16, null)] };
emit(JSON.stringify({ fits, top: up, step, room: (1 + 0.16) / 2 - step * 5,
  none: P(0.5, null), free: P(0.5, []), placed, right, blocked: P(0.5, [[0, 0, 1000, 200]]), narrow: P(0.12, over),
  clear: [touches(placed, 10, K(over)), touches(placed + step, 10, K(over)), touches(right, 10, K(left)), touches(up, 10, K(over))],
  letters: letters.map(r => [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, r.x1 - r.x0]), under: under.map(r => (r.y0 + r.y1) / 2) }));
"""


@pytest.fixture(scope="module")
def ring() -> dict:
    return json.loads(js_engine.run(_RING.replace("SKY_SRC", SKY)))


def test_a_sector_s_letters_a_square_each_on_its_arc(ring):
    xs = [x for x, _, _ in ring["letters"]]
    assert len(xs) == 4 and xs == sorted(xs) and math.isclose(sum(xs) / 4, 500, abs_tol=1e-6)   # its middle at `mid`
    assert all(math.isclose(y, 460 - 303.5, abs_tol=0.5) and math.isclose(w, 9, abs_tol=1e-9) for _, y, w in ring["letters"])
    assert all(math.isclose(y, 460 + 296.5, abs_tol=0.5) for y in ring["under"])   # below, read from inside


def test_a_sector_s_name_at_its_middle_where_nothing_covers_it(ring):
    assert ring["none"] == ring["top"] and ring["free"] == ring["top"]


def test_a_sector_s_name_moved_off_a_list_the_nearest_place(ring):
    under_at_mid, clear, one_back, right = ring["clear"][3], *ring["clear"][:3]
    assert under_at_mid and not clear and one_back and not right
    assert ring["top"] - ring["room"] <= ring["placed"] < ring["top"]     # its left first, within the sector
    assert ring["right"] > ring["top"]                                    # its left covered too: its right


def test_no_place_in_the_sector_its_middle(ring):
    assert ring["blocked"] == ring["top"]
    assert ring["narrow"] == ring["top"]            # the place free lies past the sector's room: never over a neighbour


def test_a_sector_s_name_cut_to_the_room_its_sector_leaves_it(ring):
    f, top = ring["fits"], ring["top"]
    assert f["whole"] == {"mid": top, "text": "ABCDEFGHIJ"} and f["unknown"] == f["whole"]   # no list known: never cut
    assert f["cut"]["text"] == "ABCDEF…" and abs(f["cut"]["mid"] - top) < ring["step"] and f["clear"]   # 7 squares in 60 px
    assert f["blocked"] == {"mid": top, "text": ""}                     # no room at all: nothing drawn, never under a list
    assert f["empty"] == {"mid": top, "text": ""}
    assert f["miss"] == [None, top]                                     # no place: `miss`, given; a place: itself


# ── A sector out of reach beside the tenant's, on its workspaces' side ────────────────────────────────────────────
_REACH = r"""
SKY_SRC
const S = InfraSky;
const sectors = [{ key: 'tenant', out: true }, { key: 's-watch', out: false }, { key: 's-oor', out: true }, { key: 's-left', out: true }, { key: 's-none', out: true }];
const d = [{ id: 'law-a' }, { id: 'law-b', more: ['law-c'] }, { id: 'law-d' }];
const T = (key, sub, law) => ({ key, sub, law, tenant: sub === 'tenant' });
const tiles = [T('e', 'tenant', 'law-d'), T('w', 's-watch', 'law-d'), T('o1', 's-oor', 'law-d'), T('o2', 's-oor', 'law-c'),
               T('l1', 's-left', 'law-a'), T('n1', 's-none', ''), T('n2', 's-none', 'law-x')];
const B = (id, sector) => ({ id, lone: id, planets: [], sector, out: false, w: 1 });
const list = [B('a', 's1'), B('b', 'tenant'), B('c', 's2'), B('d', 's3')];
const order = sides => { const L = S.layout(list, 0.16, sides); return { keys: L.sectors.map(s => s.key), arcs: L.sectors.map(s => [s.a0, s.a1]) }; };
emit(JSON.stringify({ sides: S.reachSides(sectors, d, tiles), two: S.reachSides([{ key: 's-oor', out: true }], [{ id: 'l0' }, { id: 'l1' }], [T('x', 's-oor', 'l1')]),
  empty: S.reachSides(sectors, [], tiles), plain: order(null), right: order({ s3: 1 }), left: order({ s1: -1 }), both: order({ s1: -1, s3: 1 }),
  before: S.layout(list).sectors.map(s => [s.key, s.a0, s.a1]) }));
"""


@pytest.fixture(scope="module")
def reach() -> dict:
    return json.loads(js_engine.run(_REACH.replace("SKY_SRC", SKY)))


def test_a_sector_out_of_reach_on_its_workspaces_side(reach):
    # law-d at the arc's right (+1), law-c folded into its middle (0): the right. law-a at its left: the left. No
    # workspace known (none, or one not on the arc): the left, the room it took before. The tenant's and a sector in
    # reach: none.
    assert reach["sides"] == {"s-oor": 1, "s-left": -1, "s-none": -1}
    assert reach["two"] == {"s-oor": 1} and reach["empty"] == {"s-oor": -1, "s-left": -1, "s-none": -1}


def test_its_side_of_the_tenant_s_the_others_in_their_order(reach):
    assert reach["plain"]["keys"] == ["tenant", "s1", "s2", "s3"]
    assert reach["right"]["keys"] == ["tenant", "s3", "s1", "s2"]
    assert reach["left"]["keys"] == ["tenant", "s2", "s3", "s1"]
    assert reach["both"]["keys"] == ["tenant", "s3", "s2", "s1"]
    (t0, t1), *_, (_, last) = reach["right"]["arcs"]
    assert math.isclose(reach["right"]["arcs"][1][0], t1 + 0.16)          # just after the tenant's, at its right
    assert math.isclose(reach["left"]["arcs"][-1][1] + 0.16, t0 + 2 * math.pi)   # just before it, at its left
    assert [[k, a0, a1] for k, (a0, a1) in zip(reach["plain"]["keys"], reach["plain"]["arcs"])] == reach["before"]


# ── In the sky, measured ──────────────────────────────────────────────────────────────────────────────────────────
_MOUNT = _MEASURING + r"""
// The svg, the drawing's own box on the screen: its units the screen's (the lists' rects read as they are).
El.prototype.getScreenCTM = function () { return this.tagName === 'svg' ? { a: 1, d: 1, e: 0, f: 0 } : null; };
const measured = El.prototype.getBoundingClientRect;
El.prototype.getBoundingClientRect = function () {
  return this.tagName === 'svg' ? { left: 0, top: 0, right: 1000, bottom: 920, width: 1000, height: 920 } : measured.call(this);
};
(function (document, getComputedStyle, requestAnimationFrame) {
  SKY_SRC
  const fresh = () => { DRAW_SRC
    return InfraSkyDraw; };
  const T = (key, name, sub = 's') => ({ key, name: name || key, own: '', sub, tenant: false, out: false, law: 'nb-law', nsg: 'nsg:web', vault: 'nb-rsv',
                              s: { d: 'watched', p: 'ready', a: false, r: 'protected', w: [] } });
  const backends = { d: [{ id: 'nb-law', name: 'law', sub: '' }], p: [{ id: 'nsg:web', name: 'nsg-web', sub: '' }], r: [{ id: 'nb-rsv', name: 'rsv', sub: '' }] };
  const one = { s: { label: 'bench-subscription · Glorfindel acts here' } };
  let lists = null, sectors = one, watch = {};
  const model = tiles => ({ mode: 'none', tiles, lanes: null, sectors, watch: 0, ...watch, reduced: true, heartOf: () => null, backends,
                            ...(lists === undefined ? {} : { keepOff: () => lists || [] }) });
  // Drawn, then read back: each star — where it is, its name as written, its box, its anchor, its title; each of the
  // sector's letters (its foot, before it turns).
  const sky = tiles => {
    const D = fresh(), slot = new El('div'); root.appendChild(slot);
    const look = () => {
      const svg = slot.children[0];
      const stars = svg.all().filter(e => e.dataset.a).map(g => {
        const lab = g.children.find(x => x.dataset.label), m = /translate\(([-\d.]+)px, ([-\d.]+)px\)/.exec(g.style.transform);
        return { key: g.dataset.a, x: +m[1], y: +m[2], text: lab.textContent, an: lab.attrs['text-anchor'],
                 box: lab.getBoundingClientRect(), title: (g.children.find(x => x.tagName === 'title') || {}).textContent };
      });
      const ring = svg.all().find(e => e.attrs.class === 'sky-sectors');           // the sectors' names (Glorfindel's own: not moved)
      const letters = ring.all().filter(e => e.tagName === 'text' && e.attrs.transform).map(e => [+e.attrs.x, +e.attrs.y]);
      // Each sector's name (SKY25 review): its letters as drawn, its feet; its title, the name whole.
      const words = ring.children.filter(e => e.tagName === 'g').map(g => {
        const t = g.children.filter(x => x.tagName === 'text');
        return { text: t.map(x => x.textContent).join(''), at: t.map(x => [+x.attrs.x, +x.attrs.y]),
                 title: (g.children.find(x => x.tagName === 'title') || {}).textContent };
      });
      // Each sector's arc for the pointer (SKY25, second review): its stroke, its width, its title — in the sectors' order.
      const arcs = ring.children.filter(e => e.tagName === 'path' && e.attrs.class === 'sky-arc').map(e => ({
        stroke: e.attrs.stroke, width: +e.attrs['stroke-width'], title: (e.children.find(x => x.tagName === 'title') || {}).textContent }));
      // Glorfindel's figure: its disc, its satellites' rings.
      const rings = svg.all().filter(e => e.dataset.ring).map(e => [+e.attrs.cx, +e.attrs.cy, +e.attrs.r]);
      const w = svg.all().find(e => e.dataset.w);
      return { stars, letters, words, arcs, rings, watch: w.textContent && w.getBoundingClientRect() };
    };
    D.mount(slot, model(tiles));
    return { D, slot, look };
  };
  const eight = Array.from({ length: 8 }, (_, i) => T('vm-sentinel-' + i));
  const out = {};
  lists = undefined; let s = sky(eight); out.none = s.look(); s.slot.remove();
  lists = []; s = sky(eight); out.empty = s.look(); s.slot.remove();
  // The right half under a list (the feed, To judge at half a screen): nothing of the sky's words under it.
  lists = [{ left: 500, top: 0, right: 1000, bottom: 920, arc: false }]; s = sky(eight); out.half = s.look(); s.slot.remove();
  // The longest name, on the star at the drawing's right, no list: cut at the edge, or turned the other way, whole.
  const rightmost = out.none.stars.reduce((a, b) => (b.x > a.x ? b : a)).key;
  lists = []; s = sky(eight.map(t => (t.key === rightmost ? T(t.key, 'LONG') : t))); out.long = s.look(); out.rightmost = rightmost; s.slot.remove();
  // The star at the drawing's left, its name running left: a list before it (28 px of room: « vm-… »); its other side
  // free (turned, whole), or 10 px of room there too (kept, cut).
  const lone = out.none.stars.reduce((a, b) => (b.x < a.x ? b : a));
  const band = (x0, x1) => ({ left: x0, top: lone.y - 10, right: x1, bottom: lone.y + 10, arc: false });
  lists = [band(0, lone.x - 17 - 30)]; s = sky(eight); out.turned = s.look(); s.slot.remove();
  lists = [band(0, lone.x - 17 - 30), band(lone.x + 17 + 12, 1000)]; s = sky(eight); out.squeezed = s.look(); out.lone = lone.key; s.slot.remove();
  // Turned toward Glorfindel's figure, a name longer than its room there: cut before the watch's line, never over it.
  const upper = out.none.stars.filter(t => t.y < 460).reduce((a, b) => (b.x < a.x ? b : a));
  const row = (x0, x1) => ({ left: x0, top: upper.y - 10, right: x1, bottom: upper.y + 10, arc: false });
  watch = { watch: 3, watchSaid: 'Glorfindel restarted, 3 rules stale since 08:12' };
  lists = [row(0, upper.x - 17 - 30)]; s = sky(eight.map(t => (t.key === upper.key ? T(t.key, 'LONG' + '-and-a-longer-tail') : t)));
  out.figure = s.look(); out.upper = upper.key; s.slot.remove(); watch = {};
  // Eight sectors of one star each, their names longer than their arcs: none over its neighbour's, cut rather.
  sectors = Object.fromEntries(eight.map((t, i) => ['s' + i, { label: `bench-subscription-${i} · Glorfindel acts here, its workspaces` }]));
  lists = []; s = sky(eight.map((t, i) => T(t.key, t.key, 's' + i))); out.sectors = s.look(); s.slot.remove();
  // The same, the top half under a list: a sector with no room even for two letters — its name on its arc.
  lists = [{ left: 0, top: 0, right: 1000, bottom: 460, arc: false }]; s = sky(eight.map((t, i) => T(t.key, t.key, 's' + i)));
  out.roomless = s.look(); s.slot.remove(); sectors = one;
  // The lists moved after the draw (the page places them, then aligns the drawing): read again there.
  lists = []; s = sky(eight); out.before = s.look();
  lists = [{ left: 500, top: 0, right: 1000, bottom: 920, arc: false }]; s.D.align('xMidYMid', 0); out.aligned = s.look(); s.slot.remove();
  emit(JSON.stringify(out));
})({ createElementNS: (ns, tag) => new El(tag), documentElement: root }, () => ({ getPropertyValue: n => n.slice(2) }), () => 1);
"""


def _sky(draw: str = DRAW) -> dict:
    return json.loads(js_engine.run(_MOUNT.replace("SKY_SRC", SKY).replace("DRAW_SRC", draw).replace("'LONG'", json.dumps(LONG))))


@pytest.fixture(scope="module")
def drawn() -> dict:
    return _sky()


def test_no_list_known_every_name_whole_and_on_hover(drawn):
    for scene in ("none", "empty"):
        assert [(s["text"], s["title"]) for s in drawn[scene]["stars"]] == [("vm-sentinel-%d" % i,) * 2 for i in range(8)]


def _clear_of_half(stars):
    return [s["key"] for s in stars if s["text"] and s["box"]["right"] > 500 + 0.5]


def test_nothing_of_the_sky_s_words_under_a_list(drawn):
    stars = drawn["half"]["stars"]
    assert _clear_of_half(stars) == []
    assert all(s["title"] == s["key"] for s in stars)                    # whole on hover, cut or not
    assert any(s["x"] > 520 and s["text"] == "" for s in stars)          # a star under the list: its name not drawn
    assert any(s["text"].endswith("…") for s in stars) or any(s["an"] == "end" and s["x"] < 500 for s in stars)
    # The sector's name, at the top when nothing covers it, moved to the left of the list, all its letters.
    assert any(x > 505 for x, _ in drawn["none"]["letters"])
    assert drawn["half"]["letters"] and all(x < 500 - 4.7 for x, _ in drawn["half"]["letters"])


def test_a_lone_star_s_name_cut_before_a_list_or_turned_the_other_way(drawn):
    def star(scene):
        return next(s for s in drawn[scene]["stars"] if s["key"] == drawn["lone"])
    assert (star("none")["text"], star("none")["an"]) == (drawn["lone"], "end")      # at the left, running left
    assert (star("turned")["text"], star("turned")["an"]) == (drawn["lone"], "start")  # more of it at its right: whole
    assert (star("squeezed")["text"], star("squeezed")["an"]) == ("vm-…", "end")      # 4 letters at its left, 1 at its right
    assert star("squeezed")["title"] == drawn["lone"]


def test_a_long_name_at_the_edge_cut_or_turned_whole(drawn):
    star = next(s for s in drawn["long"]["stars"] if s["key"] == drawn["rightmost"])
    assert star["title"] == LONG
    assert star["box"]["right"] <= 1000 and star["box"]["left"] >= 0
    assert star["text"] == LONG and star["an"] == "end"                  # more of it at its left: turned, whole


def _over(a, b):
    return a["left"] < b["right"] and b["left"] < a["right"] and a["top"] < b["bottom"] and b["top"] < a["bottom"]


def test_a_name_turned_toward_glorfindel_s_figure_cut_before_it(drawn):
    # Review of f882e92e7: the side was chosen past the names and the figure, the name cut past the lists alone.
    star = next(s for s in drawn["figure"]["stars"] if s["key"] == drawn["upper"])
    assert star["an"] == "start" and star["title"] == LONG + "-and-a-longer-tail"   # turned: more of it at its right
    assert star["text"].endswith("…") and len(star["text"]) > 5                     # cut there, more than at its left
    assert drawn["figure"]["watch"] and not _over(star["box"], drawn["figure"]["watch"])   # never over the watch's line


def test_no_star_s_name_over_a_satellite_s_ring(drawn):
    for scene in ("none", "half", "turned", "squeezed", "long", "figure"):
        rings = [{"left": x - r - 4, "right": x + r + 4, "top": y - r - 4, "bottom": y + r + 4} for x, y, r in drawn[scene]["rings"]]
        assert len(rings) == 3
        assert [s["key"] for s in drawn[scene]["stars"] if s["text"] and any(_over(s["box"], r) for r in rings)] == []


def test_a_sector_with_no_letters_its_name_on_its_arc(drawn):
    scene = drawn["roomless"]
    words, arcs = scene["words"], scene["arcs"]
    assert len(arcs) == len(words) == 8
    assert any(w["text"] == "" for w in words)                           # a sector with no room: no letter drawn
    for i, (w, a) in enumerate(zip(words, arcs)):
        whole = "bench-subscription-%d · Glorfindel acts here, its workspaces" % i
        assert a["title"] == whole                                         # its name whole on hover, on its arc
        assert a["stroke"] == "transparent" and a["width"] >= 10           # unseen, wide enough for the pointer
        assert w["title"] == whole


def test_two_sectors_names_never_one_over_the_other_cut_rather(drawn):
    words = drawn["sectors"]["words"]
    assert sorted(w["title"] for w in words) == [f"bench-subscription-{i} · Glorfindel acts here, its workspaces" for i in range(8)]
    assert any(w["text"].endswith("…") for w in words) and all(len(w["text"]) >= 2 for w in words)   # cut, whole on hover
    for i, a in enumerate(words):                                       # a square each letter (InfraSky.ringLetters)
        for b in words[i + 1:]:
            assert min(max(abs(p[0] - q[0]), abs(p[1] - q[1])) for p in a["at"] for q in b["at"]) >= 9
    assert drawn["half"]["words"][0]["title"] == "bench-subscription · Glorfindel acts here"


def test_the_lists_moved_after_the_draw_read_again(drawn):
    assert _clear_of_half(drawn["before"]["stars"]) != []                # the right half's names drawn there first
    assert _clear_of_half(drawn["aligned"]["stars"]) == []
    assert drawn["aligned"]["letters"] == drawn["half"]["letters"]


# ── The page: the lists it gives the drawing ──────────────────────────────────────────────────────────────────────
_PAGE = r"""
const byId = {}, el = (id, r, shown = true) => (byId[id] = { id, offsetParent: shown ? {} : null, offsetHeight: shown ? r.bottom - r.top : 0, getBoundingClientRect: () => r });
el('sky-feed', { left: 0, top: 500, right: 300, bottom: 700 }); el('sky-judge', { left: 700, top: 500, right: 1000, bottom: 900 });
el('sky-legend', { left: 0, top: 0, right: 0, bottom: 0 }, false); el('sky-guard', { left: 400, top: 0, right: 600, bottom: 40 });
(function (document) {
  let full = true, _skyLayout = { feed: { arc: 372 } };
  const _skyFull = () => full;
  PAGE_SRC
  const a = _skyKeepOff(); _skyLayout = { feed: {} }; const b = _skyKeepOff(); full = false; const c = _skyKeepOff();
  emit(JSON.stringify({ a, b, c }));
})({ getElementById: id => byId[id] || null });
"""


def test_the_page_gives_the_lists_on_the_screen_the_feed_clipped_at_the_arc():
    got = json.loads(js_engine.run(_PAGE.replace("PAGE_SRC", js_engine.take(JS, "_skyKeepOff"))))
    assert [r["arc"] for r in got["a"]] == [True, False, False]          # the feed along the arc; the legend folded away
    assert got["a"][1] == {"left": 700, "top": 500, "right": 1000, "bottom": 900, "arc": False}
    assert [r["arc"] for r in got["b"]] == [False, False, False]         # the feed not on the arc: its whole rect
    assert got["c"] == []                                                # out of the sky: nothing kept off
    assert "keepOff: _skyKeepOff" in JS
