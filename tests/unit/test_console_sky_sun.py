"""SKY11 (#1435; Jonathan 01/12, on a mockup, « ok c'est bon pour le vert, go »): the sky's suns, names and lines.

- Grouped by resource group, the group's own tile — a card filed on the group — is its sun, never a second body beside
  it: no star of its own, its line and its bubble to the sun. The sun has no ring; its core says the group in the tone
  of any body — green at rest, blue when its card waits for a verdict, purple for another card —, its line says its
  VMs in words (« 2 resources · 1 blocked · the group: 1 to judge »). Grouped by subscription, or not at all: the
  group's lone body stays, its line and its bubble with it.
- DETECT's two satellites at the top: their names apart, as the line under them already is.
- The bubble keeps off Glorfindel's disc, as the card does; held within a narrow box (390 px) all the same.
- A line goes in one arc from its satellite to its target, never nearer the centre than its two ends; from the ring
  itself, out first.

The draw runs as it is (infra_sky.js, infra_sky_draw.js) on a DOM of the test's, in Node or a headless Chromium
(tests/unit/js_engine.py), inside a function's scope.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pytest

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
DRAW = (STATIC / "infra_sky_draw.js").read_text(encoding="utf-8")
GRP = "group:/subscriptions/s/resourcegroups/rg"

_MOUNT = r"""
let focused = null;
function El(tag) { this.tagName = tag; this.attrs = {}; this.children = []; this.parentNode = null; this.style = {}; this.dataset = {}; this.textContent = ''; }
El.prototype.setAttribute = function (k, v) { v = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5)] = v; else this.attrs[k] = v; };
El.prototype.getAttribute = function (k) { const v = k.startsWith('data-') ? this.dataset[k.slice(5)] : this.attrs[k]; return v === undefined ? null : v; };
El.prototype.appendChild = function (c) { if (c.parentNode) c.remove(); c.parentNode = this; this.children.push(c); return c; };
El.prototype.remove = function () { const p = this.parentNode; if (p) { p.children = p.children.filter(x => x !== this); this.parentNode = null; } };
El.prototype.replaceChildren = function () { this.children.forEach(c => { c.parentNode = null; }); this.children = []; };
El.prototype.addEventListener = function (type, fn) { (this.on = this.on || {})[type] = [...((this.on || {})[type] || []), fn]; };
El.prototype.focus = function () { focused = this; };
El.prototype.getBoundingClientRect = function () { return { left: 0, top: 0, width: 0, height: 0 }; };
El.prototype.all = function () { return this.children.flatMap(c => [c, ...c.all()]); };
El.prototype.contains = function (x) { for (let e = x; e; e = e.parentNode) if (e === this) return true; return false; };
El.prototype.querySelectorAll = function (sel) { const m = /^\[([\w-]+)\]$/.exec(sel); return this.all().filter(e => e.getAttribute(m[1]) !== null); };
El.prototype.querySelector = function (sel) { return this.querySelectorAll(sel)[0] || null; };
El.prototype.closest = function (sel) { const m = /^\[([\w-]+)\]$/.exec(sel); for (let e = this; e; e = e.parentNode) if (e.getAttribute(m[1]) !== null) return e; return null; };
Object.defineProperty(El.prototype, 'isConnected', { get() { let e = this; while (e.parentNode) e = e.parentNode; return e === root; } });
const root = new El('div');
(function (document, getComputedStyle, requestAnimationFrame) {
  SKY_SRC
  const fresh = () => { DRAW_SRC
    return InfraSkyDraw; };
  const S = InfraSky;
  const T = (key, s, more = {}) => ({ key, name: key, own: '', sub: 's', tenant: false, out: false, law: 'nb-law', nsg: 'nsg:web', vault: 'nb-rsv', s, ...more });
  const G = (s, more = {}) => T(GRP_KEY, s, { name: 'rg', own: 'resource_group', nsg: '', vault: '', ...more });
  const end = d => d.split(' L').pop().replace(/^M/, '').split(',').map(Number);
  // Drawn, then read back: the suns, the stars, the lines, the satellites' names; pinned, where the focus goes.
  const draw = (tiles, mode, laws = ['nb-law']) => {
    const D = fresh(), slot = new El('div'); root.appendChild(slot);
    const lanes = mode === 'none' ? null : mode === 'rg' ? [{ key: 's/rg', label: 's / rg', own: false, tiles }]
      : [{ key: 's', label: 's', own: false, tiles }];
    D.mount(slot, { mode, tiles, lanes, sectors: {}, watch: 0, reduced: true,
      backends: { d: laws.map(id => ({ id, name: id.replace('nb-', '') })), p: [{ id: 'nsg:web', name: 'nsg-web' }], r: [{ id: 'nb-rsv', name: 'rsv' }] },
      heartOf: () => null });
    const svg = slot.children[0];
    const suns = svg.all().filter(e => e.dataset.s).map(g => {
      const c = g.children, core = c.find(x => x.dataset.core), texts = c.filter(x => x.tagName === 'text');
      return { id: g.dataset.s, core: core ? core.attrs.fill : '', ring: c.some(x => x.attrs['stroke-width'] === '2.4'),
               sub: texts.length ? texts[texts.length - 1].textContent : '', pos: [Number(c[0].attrs.cx), Number(c[0].attrs.cy)],
               tip: (c.find(x => x.tagName === 'title') || {}).textContent };
    });
    const stars = svg.all().filter(e => e.dataset.a).map(g => g.dataset.a);
    const lone = svg.all().filter(e => e.dataset.a === GRP_KEY).map(g => g.style.transform)[0] || '';
    const paths = svg.all().filter(e => e.tagName === 'path' && e.dataset.gen).map(e => ({ stroke: e.attrs.stroke, end: end(e.attrs.d) }));
    const names = svg.all().filter(e => e.dataset.b && e.dataset.b.startsWith('nb-law')).map(g => g.children
      .filter(x => x.tagName === 'text' && x.attrs['font-size'] === '11').map(x => [x.textContent, x.attrs['text-anchor']])[0]);
    // A click on the sun, then Enter on it (the relecture of Driver): what it pins.
    const sunEl = svg.all().find(e => e.dataset.s), hit = sunEl ? sunEl.children[0] : null, clicked = [];
    if (hit) {
      (svg.on.click || []).forEach(fn => fn({ target: hit })); clicked.push(D.pinned());
      (svg.on.click || []).forEach(fn => fn({ target: hit })); clicked.push(D.pinned());
      (svg.on.keydown || []).forEach(fn => fn({ target: hit, key: 'Enter', preventDefault() {} })); clicked.push(D.pinned());
      D.unpin();
    }
    focused = null; D.pinTo({ a: GRP_KEY }); D.focusOn({ a: GRP_KEY });
    const pinned = { focus: focused ? (focused.dataset.s || focused.dataset.a || '') : null, system: D.systemOf(GRP_KEY), clicked };
    slot.remove();
    return { suns, stars, lone, paths, names, pinned };
  };
  const vm1 = T('vm-1', { d: 'watched', p: 'blocked', a: false, r: 'protected', w: [] });
  const vm2 = T('vm-2', { d: 'watched', p: 'ready', a: false, r: 'protected', w: [] });
  const verdict = G({ d: 'judge', p: '', a: false, r: '', w: ['detect'] });
  const card = G({ d: 'card', p: '', a: false, r: '', w: ['other'] });
  const vm3 = T('vm-3', { d: 'card', p: 'ready', a: false, r: 'protected', w: ['other'] });
  const quiet = G({ d: 'watched', p: '', a: false, r: '', w: [] });
  const out = {};
  out.rg = draw([vm1, vm2, verdict], 'rg');
  out.rg_card = draw([vm1, vm2, card], 'rg');
  out.rg_card3 = draw([vm1, vm2, vm3, card], 'rg');
  out.rg_quiet = draw([vm1, vm2, quiet], 'rg');
  out.rg_none = draw([vm1, vm2], 'rg');
  out.sub = draw([vm1, vm2, verdict], 'subscription');
  out.flat = draw([vm1, vm2, verdict], 'none');
  out.group_alone = draw([verdict], 'rg');
  // DETECT's satellites: two at the top, either side of it; one alone.
  out.two = draw([T('vm-1', vm1.s), T('vm-2', vm2.s, { law: 'nb-law2' })], 'none', ['nb-law', 'nb-law2']).names;
  out.one = draw([vm1], 'none').names;
  // The lines: one arc between their two ends' radii; from the ring itself, out first.
  const r = q => Math.hypot(q[0] - S.G.cx, q[1] - S.G.cy), ang = q => Math.atan2(q[1] - S.G.cy, q[0] - S.G.cx);
  const arcs = [];
  for (const [a1, a2, r1, r2, grouped] of [[-1.4, 1.2, S.G.RB, S.G.RS, true], [-1.75, 2.6, S.G.RB, S.G.RA, false], [0.5, -2.2, S.G.RB, 230, true],
                                            [2.6, -0.4, S.G.RB, S.G.RS, false]]) {
    for (const lane of [S.laneOf(0, grouped), S.laneOf(8, grouped)]) for (const sh of [-5, 0, 16]) {
      const pts = S.route(S.polar(a1, r1), S.polar(a2, r2), lane, sh), rs = pts.map(r);
      let back = 0, prev = ang(pts[0]), dir = 0;
      for (const q of pts.slice(1)) {
        let d = ang(q) - prev; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; prev = ang(q);
        if (Math.abs(d) < 1e-9) continue;
        if (dir && Math.sign(d) !== dir) back++; dir = Math.sign(d);
      }
      arcs.push({ min: Math.min(...rs) - Math.min(r1, r2), back });
    }
  }
  out.arcs = arcs;
  const two = [S.route(S.polar(-1.4, S.G.RB), S.polar(1.2, S.G.RS), S.laneOf(0, true), 0), S.route(S.polar(-1.4, S.G.RB), S.polar(1.2, S.G.RS), S.laneOf(1, true), 0)];
  out.lanes_apart = Math.max(...two[0].map((q, i) => Math.hypot(q[0] - two[1][i][0], q[1] - two[1][i][1])));
  const ring = S.route(S.polar(-Math.PI / 2, S.G.RG + 4), S.polar(Math.PI * 0.9, S.G.RS), S.laneOf(0, true), 0, true);
  out.from_ring = ring.slice(0, 10).map(q => Math.round(ang(q) * 1000) / 1000);
  out.from_ring_min = Math.round(Math.min(...ring.map(r)));
  // A satellite on its orbit (its radius read back a hair under G.RB, as Math.hypot rounds it): it turns at once.
  const sats = [-1.75, -1.39, 0.52, 2.62].map(a => S.route(S.polar(a, S.G.RB), S.polar(a + 2, S.G.RS), S.laneOf(0, true), 0));
  out.from_sat = sats.map(pts => Math.round(Math.abs(ang(pts[3]) - ang(pts[0])) * 1000) / 1000);
  out.near = S.route(S.polar(0, S.G.RB), S.polar(0.3, S.G.RS), S.laneOf(3, true), 0).length;
  emit(JSON.stringify(out));
})({ createElementNS: (ns, tag) => new El(tag), documentElement: root }, () => ({ getPropertyValue: n => n.slice(2) }), () => 1);
"""


@pytest.fixture(scope="module")
def ran() -> dict:
    src = _MOUNT.replace("SKY_SRC", SKY).replace("DRAW_SRC", DRAW).replace("GRP_KEY", json.dumps(GRP))
    return json.loads(js_engine.run(src))


def test_grouped_by_resource_group_the_group_is_its_sun_never_a_second_body(ran):
    """M8994: the group's card a second body beside its own sun (« pk c'est pas le même que celui tout en bas ? »)."""
    d = ran["rg"]
    assert [s["id"] for s in d["suns"]] == ["sys:s/rg"]
    assert GRP not in d["stars"] and sorted(d["stars"]) == ["vm-1", "vm-2"]
    assert (d["pinned"]["focus"], d["pinned"]["system"]) == ("sys:s/rg", "sys:s/rg")   # pinned from To judge: the sun, its bubble there


def test_the_sun_has_no_ring_its_core_the_group_s_tone_green_at_rest(ran):
    """M8996: the sun's core green whatever its group's card. Jonathan 01/12: no ring; blue when its card waits for a
    verdict, purple for another card, green at rest — the tone code of any body. A group without a card: green."""
    assert [(s["core"], s["ring"]) for s in ran["rg"]["suns"]] == [("blue", False)]
    assert [s["core"] for s in ran["rg_card"]["suns"]] == ["purple"]
    assert [s["core"] for s in ran["rg_quiet"]["suns"]] == ["green"]
    assert [(s["core"], s["ring"]) for s in ran["rg_none"]["suns"]] == [("green", False)]
    assert [s["core"] for s in ran["sub"]["suns"]] == ["green"]              # a subscription's sun: no group in it


def test_the_sun_says_its_vms_in_words_and_the_group_s_own_card(ran):
    assert ran["rg"]["suns"][0]["sub"] == "2 resources · 1 blocked · the group: 1 to judge"
    # The relecture: a card other than a verdict (purple) was left out of the words.
    assert ran["rg_card3"]["suns"][0]["sub"] == "3 resources · 1 blocked · 1 with a card · the group: 1 with a card"
    assert ran["rg_quiet"]["suns"][0]["sub"] == "2 resources · 1 blocked"
    assert ran["rg_none"]["suns"][0]["sub"] == "2 resources · 1 blocked"
    # SKY25 (review): on hover, its name and its line, both whole — cut where a list covers them.
    assert all(x["suns"][0]["tip"] == "s / rg\n" + x["suns"][0]["sub"] for x in (ran["rg"], ran["rg_card3"], ran["rg_quiet"]))


def test_the_group_s_line_goes_to_its_sun(ran):
    """M8997: the group's line to a planet's place that is none (its index in the orbit, -1), not to its sun."""
    d = ran["rg"]
    sun = d["suns"][0]["pos"]
    blue = [p for p in d["paths"] if p["stroke"] == "blue"]
    assert blue and all(math.dist(p["end"], sun) < 0.2 for p in blue), (blue, sun)


def test_a_click_on_the_sun_of_a_group_that_waits_opens_the_group_s_bubble(ran):
    """M9004 (the relecture of Driver): grouped by resource group, the group had no body of its own any more — a click on its
    sun opened the system's card, a card to approve on the group out of reach from the sky. A click (or Enter) on a sun
    whose group waits pins the group, as a click on its body did; again, it lets go; a calm group, the system's card."""
    assert ran["rg"]["pinned"]["clicked"] == [{"a": GRP}, None, {"a": GRP}]
    assert ran["rg_card"]["pinned"]["clicked"] == [{"a": GRP}, None, {"a": GRP}]
    assert ran["rg_quiet"]["pinned"]["clicked"] == [{"s": "sys:s/rg"}, None, {"s": "sys:s/rg"}]
    assert ran["rg_none"]["pinned"]["clicked"] == [{"s": "sys:s/rg"}, None, {"s": "sys:s/rg"}]


_PANEL = r"""
const _attr = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const _tiles = new Map();
SKY_SRC
FNS
const T = (key, s, own = '') => ({ key, name: key, own, s });
const tiles = [T('vm-1', { p: 'blocked' }), T('vm-2', { d: 'card' }), T('GRP', { d: 'judge' }, 'resource_group')];
const m = mode => ({ mode, tiles, lanes: [{ key: 's/rg', label: 's / rg', tiles }], backends: { d: [], p: [], r: [] } });
const dim = html => (/class="sky-panel-dim">([^<]*)</.exec(html) || [])[1];
emit(JSON.stringify({ rg: dim(_skyPanelHtml({ s: 'sys:s/rg' }, m('rg'))), sub: dim(_skyPanelHtml({ s: 'sys:s/rg' }, m('subscription'))) }));
"""


def test_the_system_s_card_says_what_its_sun_says():
    """The relecture of Driver: the system's card counted « 3 resources », the group with them, where its sun said 2;
    and left a card other than a verdict out."""
    fns = js_engine.take((STATIC / "glorfindel.js").read_text(encoding="utf-8"), "_skyPanelHtml")
    got = json.loads(js_engine.run(_PANEL.replace("SKY_SRC", SKY).replace("FNS", fns)))
    assert got == {"rg": "2 resources · 1 blocked · 1 with a card · the group: 1 to judge",
                   "sub": "2 resources · 1 blocked · 1 with a card"}


@pytest.mark.parametrize("view", ["sub", "flat"])
def test_grouped_otherwise_the_group_keeps_its_lone_body_its_line_and_its_bubble(ran, view):
    """M8995: grouped by subscription, the group's card taken into the subscription's sun."""
    d = ran[view]
    assert GRP in d["stars"]
    assert all(s["id"] != "sys:s/rg" for s in d["suns"])
    at = [float(x) for x in re.findall(r"[-\d.]+", d["lone"])[:2]]
    blue = [p for p in d["paths"] if p["stroke"] == "blue"]
    assert blue and all(math.dist(p["end"], at) < 0.2 for p in blue), (blue, at)   # its line to its own body
    assert d["pinned"]["focus"] == GRP                                              # its bubble on its own body


def test_a_group_with_no_vm_keeps_its_own_body(ran):
    d = ran["group_alone"]
    assert d["suns"] == [] and d["stars"] == [GRP]


def test_detect_s_two_names_apart_one_alone_at_the_top_centred(ran):
    """M8998: two satellites of DETECT at the top, either side of it — their names centred on each, they touched."""
    assert sorted(ran["two"]) == [["law", "end"], ["law2", "start"]]
    assert ran["one"] == [["law", "middle"]]


def test_a_line_in_one_arc_never_nearer_the_centre_than_its_ends(ran):
    """M7911 (re-anchored): a line drawn straight, through Glorfindel. Jonathan 01/12, « les traits font un effet un
    poil bizarre »: one arc — it never turns back, and never comes nearer the centre than its two ends."""
    assert all(a["min"] >= -0.5 for a in ran["arcs"]), ran["arcs"]
    assert all(a["back"] == 0 for a in ran["arcs"]), ran["arcs"]
    assert ran["lanes_apart"] >= 2                                           # two satellites' lines: two tracks
    assert ran["near"] == 25                                                 # a near target: one curve, as before


def test_a_line_from_the_ring_goes_out_before_it_turns(ran):
    """M9000: from the ring itself (a tile with no satellite of its module), the line turned at once — along
    Glorfindel's names, its arcs' letters."""
    assert len(set(ran["from_ring"])) == 1, ran["from_ring"]
    assert ran["from_ring_min"] >= 75
    # The relecture of Driver: read from its radius, a satellite's rounding (171.99999…) took it for the ring.
    assert all(d > 0.01 for d in ran["from_sat"]), ran["from_sat"]


_BUBBLE = r"""
SKY_SRC
const S = InfraSky;
// A phone's width: the disc measured in Chromium at 390 × 844 (r 54 px), a planet on its right.
const box = { w: 390, h: 600 }, c = { x: 195, y: 300, r: 54 }, t = { x: 300, y: 250, w: 24, h: 24 }, size = { w: 300, h: 180 };
const at = S.bubbleAt(box, t, size, c, []);
const near = (p, h) => { const nx = Math.max(p.left, Math.min(c.x, p.left + size.w)), ny = Math.max(p.top, Math.min(c.y, p.top + h)); return Math.hypot(nx - c.x, ny - c.y); };
// No room off the disc: the place that does not cover its target, the least over the disc, within the box all the same.
const tight = S.bubbleAt({ w: 390, h: 420 }, { x: 300, y: 190, w: 24, h: 24 }, { w: 300, h: 150 }, { x: 195, y: 210, r: 150 }, []);
// No place off both the lists and the disc: off the lists, the least over the disc (measured at 1 600 × 900, a system
// alone at the top: over To judge).
const judge = [{ x: 1180, y: 20, w: 300, h: 300 }];
const both = S.bubbleAt({ w: 1500, h: 800 }, { x: 700, y: 50, w: 140, h: 150 }, { w: 340, h: 250 }, { x: 710, y: 400, r: 140 }, judge);
const offList = p => judge.every(o => p.left >= o.x + o.w || p.left + 340 <= o.x || p.top >= o.y + o.h || p.top + p.h <= o.y);
// A large disc, To judge on the right (the relecture of Driver): no place off both at any height — off the lists, the
// least over the disc, never on To judge.
const right = [{ x: 1060, y: 20, w: 320, h: 400 }];
const tgt = { x: 820, y: 150, w: 40, h: 40 };
const big = S.bubbleAt({ w: 1400, h: 900 }, tgt, { w: 340, h: 360 }, { x: 600, y: 470, r: 330 }, right);
const bigOff = right.every(o => big.left >= o.x + o.w || big.left + 340 <= o.x || big.top >= o.y + o.h || big.top + big.h <= o.y);
const bigCovers = big.left < tgt.x + tgt.w && big.left + 340 > tgt.x && big.top < tgt.y + tgt.h && big.top + big.h > tgt.y;
// Without its radius (an older caller), as before.
const old = S.bubbleAt(box, t, size, { x: c.x, y: c.y }, []);
emit(JSON.stringify({ at, off: near(at, at.h), tight, old, both, both_off: offList(both), big, big_off: bigOff, big_covers: bigCovers }));
"""


def test_the_bubble_keeps_off_glorfindel_s_disc_and_within_a_narrow_box():
    """M8999: the bubble over Glorfindel's disc, below its target (Jonathan 01/12, on the mockup). At 390 px: above
    it, off the disc; no room anywhere: within the box, off its target. M9000 is the route's; the lists before the disc
    when no place is off both — measured at 1 600 × 900, the bubble went over To judge."""
    got = json.loads(js_engine.run(_BUBBLE.replace("SKY_SRC", SKY)))
    at = got["at"]
    assert got["off"] >= 54 and at["clear"] is True, got
    assert 8 <= at["left"] and at["left"] + 300 <= 390 - 8 and at["top"] >= 8
    tight = got["tight"]
    assert 8 <= tight["left"] <= 390 - 300 - 8 and 8 <= tight["top"] <= 420 - 150 - 8
    assert not (tight["left"] < 300 + 24 and tight["left"] + 300 > 300 and tight["top"] < 190 + 24 and tight["top"] + 150 > 190)
    assert got["old"]["top"] > 250                                           # no radius: below its target, as before
    assert got["both_off"] is True and got["both"]["clear"] is True, got["both"]   # never over To judge


def test_no_place_off_both_the_bubble_keeps_off_the_lists_the_least_over_the_disc():
    """M9005 (the relecture of Driver): no place off both the lists and the disc at any height — the bubble went to the
    first place off its target, over To judge."""
    got = json.loads(js_engine.run(_BUBBLE.replace("SKY_SRC", SKY)))
    assert got["big_off"] is True and got["big_covers"] is False and got["big"]["clear"] is True, got["big"]
