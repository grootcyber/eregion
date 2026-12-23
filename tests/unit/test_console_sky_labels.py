"""SKY17 (#1857; Jonathan 07/12, on a mockup, the three answers recommended): the satellites' words that keep clear,
the details window at the lists' zoom.

- « S'évitent »: each satellite's name and line at the first of their places — as drawn, mirrored, under its ring,
  over it — where they touch nothing the sky draws (a sun's words, a star and its name, a satellite's ring) nor
  another satellite's already placed; none free, as drawn. Measured on the screen, at each draw: a label that touches
  nothing stays where it is drawn; a sky not drawn (hidden: nothing measured) moves nothing. A crowd (r1: several
  satellites to a module) holds the rings and the satellites' words between them.
- « details ×1,5, bulle ×1 »: in the sky, the details window at the lists' zoom (SKY15), its bound on the screen its
  own (92vh); any other window as it is, the bubble at ×1; closed, at ×1 again.

The draw runs as it is (infra_sky.js, infra_sky_draw.js) on a DOM of the test's that measures — a text by its place,
its anchor, its size and its length, a circle by its centre and radius, a group by what it holds, each moved by its
groups' transforms (tests/unit/js_engine.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
DRAW = (STATIC / "infra_sky_draw.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")


# ── Its places, the first free ────────────────────────────────────────────────────────────────────────────────────
_PLACES = r"""
SKY_SRC
const S = InfraSky, ring = { cx: 100, cy: 200, r: 10 };
const P = an => S.labelPlaces({ nx: 120, ny: 204, sx: 120, sy: 216, an }, ring);
const B = (left, top, right, bottom) => ({ left, top, right, bottom });
const places = P('start'), at = { 0: [B(0, 0, 50, 10)], 1: [B(100, 0, 150, 10)], 2: [B(200, 0, 250, 10)], 3: [B(300, 0, 350, 10)] };
const boxesAt = p => at[places.indexOf(p)];
const pick = taken => places.indexOf(S.freePlace(places, boxesAt, taken));
emit(JSON.stringify({ start: places, end: P('end')[1].an, middle: P('middle')[1].an,
  first: pick([]), second: pick([B(40, 5, 60, 15)]), third: pick([B(40, 5, 60, 15), B(140, 5, 160, 15)]),
  none: pick([B(0, 0, 400, 10)]), nothing: S.freePlace(places, () => [], [B(0, 0, 400, 10)]) === places[0],
  apart: [S.touch(B(0, 0, 10, 10), B(12, 0, 20, 10)), S.touch(B(0, 0, 10, 10), B(14, 0, 20, 10)),
          S.touch(B(0, 0, 10, 10), B(0, 10.5, 10, 20)), S.touch(B(0, 0, 10, 10), B(0, 11.5, 10, 20))] }));
"""


@pytest.fixture(scope="module")
def places() -> dict:
    return json.loads(js_engine.run(_PLACES.replace("SKY_SRC", SKY)))


def test_its_places_as_drawn_mirrored_under_its_ring_over_it(places):
    drawn, mirrored, under, over = places["start"]
    assert drawn == {"nx": 120, "ny": 204, "sx": 120, "sy": 216, "an": "start"}
    assert mirrored == {"nx": 80, "ny": 204, "sx": 80, "sy": 216, "an": "end"}        # the other side of its ring
    assert (places["end"], places["middle"]) == ("start", "middle")
    assert under == {"nx": 100, "ny": 228, "sx": 100, "sy": 240, "an": "middle"}     # its name first, its line under it
    assert over == {"nx": 100, "ny": 166, "sx": 100, "sy": 178, "an": "middle"}     # its line under its name, both over


def test_the_first_place_free_none_free_as_drawn(places):
    assert (places["first"], places["second"], places["third"]) == (0, 1, 2)
    assert places["none"] == 0 and places["nothing"] is True
    # Apart by more than 3 px side by side, 1 px one over the other: they touch at 2 px, not at 4; at 0.5, not at 1.5.
    assert places["apart"] == [True, False, True, False]


# ── In the sky, measured ──────────────────────────────────────────────────────────────────────────────────────────
# A DOM of the test's that measures (SKY16 measures the watch's words on it too: test_console_sky_watch.py).
_MEASURING = r"""
let MEASURE = true;
function El(tag) { this.tagName = tag; this.attrs = {}; this.children = []; this.parentNode = null; this.style = {}; this.dataset = {}; this.textContent = ''; }
El.prototype.setAttribute = function (k, v) { v = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5)] = v; else this.attrs[k] = v; };
El.prototype.getAttribute = function (k) { const v = k.startsWith('data-') ? this.dataset[k.slice(5)] : this.attrs[k]; return v === undefined ? null : v; };
El.prototype.appendChild = function (c) { if (c.parentNode) c.remove(); c.parentNode = this; this.children.push(c); return c; };
El.prototype.remove = function () { const p = this.parentNode; if (p) { p.children = p.children.filter(x => x !== this); this.parentNode = null; } };
El.prototype.replaceChildren = function () { this.children.forEach(c => { c.parentNode = null; }); this.children = []; };
El.prototype.addEventListener = function () {};
El.prototype.all = function () { return this.children.flatMap(c => [c, ...c.all()]); };
El.prototype.querySelectorAll = function (sel) { const m = /^\[([\w-]+)\]$/.exec(sel); return this.all().filter(e => e.getAttribute(m[1]) !== null); };
El.prototype.querySelector = function (sel) { return this.querySelectorAll(sel)[0] || null; };
// What the screen would measure: a text 0.6 em a character, from its anchor; a circle its square; a group what it
// holds; each moved by its own transform and its groups'. Nothing measured: a sky not drawn.
const move = (b, e) => {
  const m = /translate\(([-\d.]+)px, ([-\d.]+)px\) scale\(([-\d.]+)\)/.exec(e.style.transform || '');
  if (!b || !m) return b;
  const [tx, ty, k] = m.slice(1).map(Number);
  return { left: tx + b.left * k, right: tx + b.right * k, top: ty + b.top * k, bottom: ty + b.bottom * k };
};
El.prototype.own = function () {
  const n = k => Number(this.attrs[k]) || 0;
  if (this.tagName === 'text') {
    if (!this.textContent || this.attrs.transform) return null;
    const s = n('font-size') || 10, w = this.textContent.length * s * 0.6, an = this.attrs['text-anchor'] || 'start';
    const left = an === 'end' ? n('x') - w : an === 'middle' ? n('x') - w / 2 : n('x');
    return { left, right: left + w, top: n('y') - s * 0.8, bottom: n('y') + s * 0.2 };
  }
  if (this.tagName === 'circle') return n('r') ? { left: n('cx') - n('r'), right: n('cx') + n('r'), top: n('cy') - n('r'), bottom: n('cy') + n('r') } : null;
  if (this.tagName !== 'g') return null;
  const bs = this.children.map(c => move(c.own(), c)).filter(Boolean);
  return bs.length ? bs.reduce((a, b) => ({ left: Math.min(a.left, b.left), right: Math.max(a.right, b.right),
    top: Math.min(a.top, b.top), bottom: Math.max(a.bottom, b.bottom) })) : null;
};
El.prototype.getBoundingClientRect = function () {
  let b = MEASURE ? move(this.own(), this) : null;
  for (let p = this.parentNode; p && b; p = p.parentNode) b = move(b, p);
  return b ? { ...b, width: b.right - b.left, height: b.bottom - b.top } : { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 };
};
const root = new El('div');
"""
_MOUNT = _MEASURING + r"""
(function (document, getComputedStyle, requestAnimationFrame) {
  SKY_SRC
  const fresh = () => { DRAW_SRC
    return InfraSkyDraw; };
  const S = InfraSky;
  const T = (key, law = 'nb-law', nsg = 'nsg:web', vault = 'nb-rsv') => ({ key, name: key, own: '', sub: 's', tenant: false, out: false,
                      law, nsg, vault, s: { d: 'watched', p: 'ready', a: false, r: 'protected', w: [] } });
  const NSG = '2 VMs · the NSG: 2 to judge';
  const vms = n => Array.from({ length: n }, (_, i) => T('vm-sentinel-' + i));
  const one = sub => ({ d: [{ id: 'nb-law', name: 'law', sub: sub.d }], p: [{ id: 'nsg:web', name: 'nsg-web', sub: sub.p }],
                        r: [{ id: 'nb-rsv', name: 'rsv', sub: sub.r }] });
  // Drawn (once, or again on the same sky), then read back: each satellite's words — where, what they touch of what
  // the sky draws (`hits`), which satellites' words touch each other's (`mutual`) — and its ring (always measured: the
  // test's own eye).
  const sky = (tiles, mode, backends = one) => {
    const D = fresh(), slot = new El('div'); root.appendChild(slot);
    const lanes = mode === 'none' ? null : [{ key: 's', label: 's', own: false, tiles }];
    const look = sub => {
      D.mount(slot, { mode, tiles, lanes, sectors: {}, watch: 0, reduced: true, heartOf: () => null, backends: backends(sub) });
      const svg = slot.children[0], was = MEASURE; MEASURE = true;
      const box = e => e.getBoundingClientRect(), touch = (a, b) => a.left < b.right + 3 && b.left < a.right + 3 && a.top < b.bottom + 1 && b.top < a.bottom + 1;
      const clear = [...svg.all().filter(e => e.dataset.s).flatMap(g => g.children.filter(x => x.tagName === 'text' && x.textContent)),
                     ...svg.all().filter(e => e.dataset.a), ...svg.all().filter(e => e.dataset.ring)].map(box).filter(r => r.width);
      const sats = svg.all().filter(e => e.dataset.b).map(g => [g.dataset.b, g.children.filter(x => x.tagName === 'text')]);
      const words = sats.map(([id, ts]) => [id, ts.filter(t => t.textContent).map(box)]);
      const ring = g => g.children.find(x => x.dataset.ring);
      const out = { hits: sats.flatMap(([id, ts]) => ts.filter(t => t.textContent && clear.some(c => touch(box(t), c))).map(t => id + ': ' + t.textContent)),
                    mutual: words.flatMap(([a, wa], i) => words.slice(i + 1).filter(([, wb]) => wa.some(x => wb.some(y => touch(x, y)))).map(([b]) => a + '|' + b)),
                    at: Object.fromEntries(sats.map(([id, ts]) => [id, ts.map(t => [Math.round(+t.attrs.x), Math.round(+t.attrs.y), t.attrs['text-anchor']])])),
                    ring: Object.fromEntries(svg.all().filter(e => e.dataset.b).map(g => [g.dataset.b, ['cx', 'cy', 'r'].map(k => Math.round(+ring(g).attrs[k]))])) };
      MEASURE = was;
      return out;
    };
    return { look, done: () => slot.remove() };
  };
  const subs = { d: '3 watched', p: NSG, r: '2 protected' }, quiet = { d: '3 watched', p: '', r: '2 protected' };
  const once = (tiles, mode, sub, backends) => { const s = sky(tiles, mode, backends), o = s.look(sub); s.done(); return o; };
  const out = { eight: once(vms(8), 'none', subs), twelve: once(vms(12), 'subscription', subs), three: once(vms(3), 'none', subs) };
  // Several satellites to a module (r1 of SKY17): three VMs, each its workspace, its NSG, its vault — the words of any
  // length (what matters is their width), the satellites placed in their order (DETECT's, PROTECT's, RECOVER's).
  // SKY20: that order, side by side as what each serves stands (vm-0, vm-1, vm-2 from the left of the top round), one
  // that serves none at the end — the places of SKY17's crowd, each satellite at its own. SKY22: RECOVER's that serves
  // none (rsv) where the others' lines do not go, at the start: rsv first, vault-backup-1 serving vm-2, the places kept.
  const B = (m, list) => list.map(([name, sub], i) => ({ id: 'nb-' + m + i, name, sub }));
  const crowd = () => ({ d: B('d', [['workspace-0', '12 watched · logs silent 3h'], ['workspace-1', ''], ['law', '1 watched'], ['ops', '12 watched · logs silent 3h']]),
                         p: B('p', [['nsg-prod-eu', NSG], ['nsg-backend-01', NSG]]),
                         r: B('r', [['rsv', ''], ['rsv-prod-eu', '1 restore'], ['vault-backup-1', '12 protected · 1 to restore'], ['bkp', '1 restore']]) });
  const served = [['d3', 'p0', 'r3'], ['d3', 'p1', 'r1'], ['d0', 'p1', 'r2']].map(([d, p, r], i) => T('vm-' + i, 'nb-' + d, 'nb-' + p, 'nb-' + r));
  out.crowd = once(served, 'none', {}, crowd);
  // At each draw: the same sky, its NSG's line written, then cleared, then written again.
  const s = sky(vms(8), 'none');
  out.redrawn = [s.look(quiet), s.look(subs), s.look(quiet)]; s.done();
  MEASURE = false; out.hidden = once(vms(8), 'none', subs); MEASURE = true;
  emit(JSON.stringify(out));
})({ createElementNS: (ns, tag) => new El(tag), documentElement: root }, () => ({ getPropertyValue: n => n.slice(2) }), () => 1);
"""


def _sky(draw: str) -> dict:
    return json.loads(js_engine.run(_MOUNT.replace("SKY_SRC", SKY).replace("DRAW_SRC", draw)))


_MOUNTED = "paint(); place(); rings(); keepClear();"        # the mount's draw, in order (SKY25: rings, the sectors' names)


@pytest.fixture(scope="module")
def kept() -> dict:
    return _sky(DRAW)


@pytest.fixture(scope="module")
def drawn() -> dict:
    """The same skies, their words where the build draws them (keepClear taken out): what the test's scenes are."""
    assert _MOUNTED in DRAW                     # SKY25: the mount changed once under this replace, which then did nothing
    return _sky(DRAW.replace(_MOUNTED, _MOUNTED.replace(" keepClear();", "")))   # test_the_scenes_touch_as_drawn


def test_the_scenes_touch_as_drawn(drawn):
    """The mockup's: the NSG's line on a star (eight VMs); the workspace's over a star (twelve, by subscription). The
    crowd (three VMs, several satellites to a module): an NSG's line and a vault's on a star, nothing on each other."""
    assert drawn["eight"]["hits"] == ["nsg:web: 2 VMs · the NSG: 2 to judge"]
    assert drawn["twelve"]["hits"] == ["nb-law: 3 watched"]
    assert drawn["three"]["hits"] == []
    assert drawn["crowd"]["hits"] == ["nb-p0: 2 VMs · the NSG: 2 to judge", "nb-r2: 12 protected · 1 to restore"]
    assert [drawn[k]["mutual"] for k in ("eight", "twelve", "three", "crowd")] == [[], [], [], []]


def test_a_satellite_s_words_touch_nothing_at_their_first_free_place(kept, drawn):
    assert kept["eight"]["hits"] == [] and kept["twelve"]["hits"] == []
    # The NSG's name and line mirrored, to the other side of its ring; the workspace's under its ring.
    (nx, ny, nan), (sx, sy, san) = drawn["eight"]["at"]["nsg:web"]
    assert kept["eight"]["at"]["nsg:web"][0][1:] == [ny, "end"] and nan == "start"
    assert kept["eight"]["at"]["nsg:web"][1][1:] == [sy, "end"]
    assert kept["eight"]["at"]["nsg:web"][0][0] < nx
    assert [a[2] for a in kept["twelve"]["at"]["nb-law"]] == ["middle", "middle"]
    law_name, law_line = kept["twelve"]["at"]["nb-law"]
    assert law_name[1] > drawn["twelve"]["at"]["nb-law"][0][1] and law_line[1] > law_name[1]   # under, its line under its name


def test_a_label_that_touches_nothing_stays_where_it_is_drawn(kept, drawn):
    assert kept["three"]["at"] == drawn["three"]["at"]
    for scene, moved in (("eight", {"nsg:web"}), ("twelve", {"nb-law"}), ("crowd", {"nb-p0", "nb-r2"})):
        others = {k: v for k, v in kept[scene]["at"].items() if k not in moved}
        assert others == {k: v for k, v in drawn[scene]["at"].items() if k not in moved}


def test_measured_at_each_draw(kept, drawn):
    """The same sky, its shape unchanged (no build): its NSG's line written moves it; cleared, its name back."""
    before, written, cleared = kept["redrawn"]
    assert [x["hits"] for x in kept["redrawn"]] == [[], [], []]
    assert written["at"]["nsg:web"] == kept["eight"]["at"]["nsg:web"]
    assert before["at"]["nsg:web"][0] == cleared["at"]["nsg:web"][0] == drawn["eight"]["at"]["nsg:web"][0]


def test_a_sky_not_drawn_moves_nothing(kept, drawn):
    """Hidden (the list view, a phone): nothing measured — its words where the build draws them."""
    assert kept["hidden"]["at"] == drawn["eight"]["at"]


def test_a_satellite_s_words_keep_clear_of_another_s_ring(kept):
    """The crowd: vault-backup-1's line on a star as drawn, on nsg-prod-eu's words mirrored (placed before it), on the
    ring of rsv, its neighbour below, under its own ring: over its ring, it touches nothing — nor anything else does."""
    crowd = kept["crowd"]
    assert crowd["hits"] == []                                 # a sun's words, a star, a ring: any satellite's
    cx, cy, r = crowd["ring"]["nb-r2"]
    (nx, ny, nan), (sx, sy, san) = crowd["at"]["nb-r2"]
    assert (nx, sx, nan, san) == (cx, cx, "middle", "middle")
    assert ny < sy < cy - r                                    # over its ring, its line under its name
    rx, ry, rr = crowd["ring"]["nb-r0"]
    # Under its ring, its line (baseline cy + r + 30, its text below it) would be on rsv's ring — rsv serving none
    # since SKY22, its ring the smallest: its top on that baseline.
    assert abs(rx - cx) < 60 and ry - rr <= cy + r + 30


def test_the_satellites_words_keep_clear_of_each_other_in_their_order(kept, drawn):
    """The crowd: nsg-prod-eu's words placed first (PROTECT's before RECOVER's), mirrored off a star, keep that
    place; vault-backup-1's, mirrored too, would touch them: they go further. No two satellites' words touch."""
    crowd, before = kept["crowd"], drawn["crowd"]
    assert crowd["mutual"] == []
    (pnx, pny, pan), (psx, psy, _) = crowd["at"]["nb-p0"]
    (dnx, dny, dan), (dsx, dsy, _) = before["at"]["nb-p0"]
    cx = crowd["ring"]["nb-p0"][0]
    assert (dan, pan) == ("start", "end") and (pny, psy) == (dny, dsy)
    assert abs(pnx - (2 * cx - dnx)) <= 1                     # mirrored (each rounded to the pixel)
    vault_name, _ = crowd["at"]["nb-r2"]
    assert vault_name[2] == "middle" and vault_name[1] < before["at"]["nb-r2"][0][1]       # neither drawn nor mirrored


# ── The details window at the lists' zoom ─────────────────────────────────────────────────────────────────────────
_ZOOM = r"""
let full = true, _skyLayout = { zoom: 1.5 };
const _skyFull = () => full;
const modal = { style: {}, dataset: {}, classList: { remove() {} } }, outer = { classList: { remove() {} }, dataset: { owner: 'x' } };
const confirm = { style: { display: 'none' }, disabled: true };
(function (document) {
  ZOOM_CLOSE
  const z = () => { _detailsZoom(modal); return [modal.style.zoom, modal.style.maxHeight]; };
  const out = { wide: z() };
  _skyLayout = { zoom: 1 }; out.fhd = z();
  _skyLayout = { zoom: 1.5 }; full = false; out.lists = z();
  full = true; _skyLayout = null; out.early = z();
  _skyLayout = { zoom: 1.5 }; z(); closeModal(); out.closed = [modal.style.zoom, modal.style.maxHeight];
  out.unmarked = 'lists' in modal.dataset;
  // SKY23: open, it follows each resize — the 34″ at ×1.5, half of it at 1, out of the full sky at 1, back at ×1.5.
  const r = () => { _detailsRezoom(); return [modal.style.zoom, modal.style.maxHeight]; };
  z(); _skyLayout = { zoom: 1 }; out.half = r();
  _skyLayout = { zoom: 1.5 }; out.big = r();
  full = false; out.narrow = r();
  full = true; out.again = r();
  // closed, or a window never at the lists' zoom: a resize leaves it as it is.
  closeModal(); out.closedThen = r();
  modal.style.zoom = '2'; out.other = r();
  emit(JSON.stringify(out));
})({ getElementById: id => id === 'modal' ? outer : confirm, querySelector: () => modal });
"""


def test_the_details_window_at_the_lists_zoom_its_bound_its_own():
    got = json.loads(js_engine.run(_ZOOM.replace(
        "ZOOM_CLOSE", js_engine.take(JS, "_detailsZoom", "_detailsRezoom", "closeModal"))))
    zoom, bound = got["wide"]
    assert zoom == "1.5" and bound.endswith("vh") and abs(float(bound[:-2]) * 1.5 - 92) < 1e-9   # 92vh on the screen
    assert got["fhd"] == ["", ""] and got["lists"] == ["", ""] and got["early"] == ["", ""]
    assert got["closed"] == ["", ""] and got["unmarked"] is False                             # closed: ×1, unmarked


def test_the_details_window_open_follows_each_resize():
    """SKY23 (Jonathan 16/12): from the 34″ to half of it and back, the details window open takes the lists' zoom
    again — its bound with it; out of the full sky, 1. Closed, or a window never at the lists' zoom, a resize leaves it."""
    got = json.loads(js_engine.run(_ZOOM.replace(
        "ZOOM_CLOSE", js_engine.take(JS, "_detailsZoom", "_detailsRezoom", "closeModal"))))
    assert got["half"] == ["", ""]                                                            # half the 34″: 1
    zoom, bound = got["big"]
    assert zoom == "1.5" and abs(float(bound[:-2]) * 1.5 - 92) < 1e-9                         # back on it: ×1.5
    assert got["narrow"] == ["", ""] and got["again"][0] == "1.5"
    assert got["closedThen"] == ["", ""] and got["other"] == ["2", ""]


_RESIZE = r"""
let full = false, rezoomed = 0, placed = 0, frame = null;
const order = [];
const _skyFull = () => full, _skyLists = () => { order.push('lists'); }, _skyPlaceAll = () => { placed++; order.push('place'); };
const _detailsRezoom = () => { rezoomed++; order.push('details'); };
const cancelAnimationFrame = () => {}, requestAnimationFrame = f => { frame = f; return 1; };
const handlers = {};
(function (window) {
  RESIZE
  handlers.resize(); frame(); const narrow = [rezoomed, placed];
  full = true; handlers.resize(); frame();
  emit(JSON.stringify({ narrow, full: [rezoomed, placed], order }));
})({ addEventListener: (type, f) => { handlers[type] = f; } });
"""


def test_a_resize_takes_the_details_window_again_out_of_the_full_sky_too():
    """The resize handler itself: out of the full sky, the lists are not placed again, the details window is. In the
    full sky, the lists first: `_detailsZoom` reads `_skyLayout.zoom`, which `_skyLists` alone computes again — the
    details window after them, or one snap to half the 34″ would leave it at ×1.5 (relecture 5.5, SKY23)."""
    start = JS.index("let _skyResizeRaf = 0;")
    handler = JS[start:JS.index("\n});\n", start) + 5]
    got = json.loads(js_engine.run(_RESIZE.replace("RESIZE", handler)))
    assert got["narrow"] == [1, 0] and got["full"] == [2, 1]
    assert got["order"] == ["details", "lists", "place", "details"]                          # the lists, then details


def test_only_the_details_window_the_bubble_at_one():
    calls = [m.start() for m in re.finditer(r"_detailsZoom\(", JS)]
    assert len(calls) == 3                                   # its definition, its opening, a resize (SKY23)
    rezoom = JS[JS.index("function _detailsRezoom("):].split("\n}\n", 1)[0]
    assert "_detailsZoom(m)" in rezoom and "m.dataset.lists" in rezoom
    body = JS[JS.index("function showEscModal("):].split("\n}\n", 1)[0]
    assert "_detailsZoom(document.querySelector('.modal'));" in body
    bubble = JS[JS.index("function _skyPlaceBubble("):].split("\n}\n", 1)[0]
    assert "zoom" not in bubble.replace("listZoom", "")
