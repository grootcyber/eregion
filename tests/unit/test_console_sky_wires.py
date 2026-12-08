"""SKY20 (Jonathan 08/12, on the sky: « c'est marrant, les fils sont croisés »): a module's satellites stand as their
tiles — the capture's lines no longer cross.

Over DETECT, two workspaces: the watch's, which serves nearly every tile, and a dedicated directory's (SKY12), which
serves its own tile of Entra ID only. Their satellites were set side by side by size — the largest on the left —, the
tenant's two tiles of Entra ID by their order: the directory's on the left. Each with a detection to judge, their two
dotted lines crossed over Glorfindel. A module's satellites are set now in the order of where what each serves
stands, seen from its arc; size still chooses who goes into the « +N ». An order limits crossings, it cannot forbid
them: a satellite that serves both sides of another's tiles crosses its lines whatever the order (SKY21, r1 of SKY20).

SKY21: a crowded DETECT, eight workspaces each serving its own group, drawn by group and without one: the five largest
and a « +N » of the three smallest, each where its tiles stand, the « +N » among them — no two satellites' lines cross.

The draw runs as it is (infra_sky.js, infra_sky_draw.js) on a DOM of the test's, in Node or a headless Chromium
(tests/unit/js_engine.py), inside a function's scope — the harness of test_console_sky_lines.py.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
DRAW = (STATIC / "infra_sky_draw.js").read_text(encoding="utf-8")

_MOUNT = r"""
function El(tag) { this.tagName = tag; this.attrs = {}; this.children = []; this.parentNode = null; this.style = {}; this.dataset = {}; this.textContent = ''; }
El.prototype.setAttribute = function (k, v) { v = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5)] = v; else this.attrs[k] = v; };
El.prototype.getAttribute = function (k) { const v = k.startsWith('data-') ? this.dataset[k.slice(5)] : this.attrs[k]; return v === undefined ? null : v; };
El.prototype.appendChild = function (c) { if (c.parentNode) c.remove(); c.parentNode = this; this.children.push(c); return c; };
El.prototype.remove = function () { const p = this.parentNode; if (p) { p.children = p.children.filter(x => x !== this); this.parentNode = null; } };
El.prototype.replaceChildren = function () { this.children.forEach(c => { c.parentNode = null; }); this.children = []; };
El.prototype.addEventListener = function () {};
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
  const calm = { d: 'watched', p: 'ready', a: false, r: 'protected' }, judge = { d: 'judge', p: null, a: false, r: null, w: ['detect'] };
  const T = (key, kw) => ({ key, name: key.split(/[/:]/).pop(), own: '', sub: 's', tenant: false, out: false, law: 'nb-law',
                            nsg: 'nsg:web', vault: 'nb-rsv', s: calm, ...kw });
  // The capture's sky: the directory's tile of Entra ID and the tenant's identities, each with a detection to judge;
  // the control plane and two VMs, served by the watch's workspace.
  const dir = T('entra:dir_tenant', { own: 'identity', tenant: true, sub: '', law: 'nb-dir_tenant', nsg: '', vault: '', s: judge });
  const ids = T('entra:identities', { own: 'identity', tenant: true, sub: '', nsg: '', vault: '', s: judge });
  const plane = T('plane:control', { own: 'control_plane', nsg: '', vault: '', s: { d: 'watched', p: null, a: false, r: null } });
  const vms = [T('/s/rg/vm-a'), T('/s/rg/vm-b')];
  const draw = tenant => {
    const tiles = [...tenant, plane, ...vms], D = fresh(), slot = new El('div'); root.appendChild(slot);
    D.mount(slot, { mode: 'rg', tiles, sectors: {}, watch: 0, reduced: true, heartOf: () => null,
      lanes: [{ key: 'tenant', label: 'tenant', tiles: tenant }, { key: 's/rg', label: 'rg', own: true, tiles: vms },
              { key: 's', label: 's', own: true, tiles: [plane] }],
      backends: { d: [{ id: 'nb-law', name: 'law' }, { id: 'nb-dir_tenant', name: 'dir_tenant' }],
                  p: [{ id: 'nsg:web', name: 'nsg-web' }], r: [{ id: 'nb-rsv', name: 'rsv' }] } });
    const svg = slot.children[0], num = s => s.split(',').map(Number);
    // The dotted lines (a verdict waits), each as its points, from its satellite to its tile.
    const wires = svg.all().filter(e => e.tagName === 'path' && e.dataset.gen && e.attrs.class === 'sky-flow')
      .map(e => e.attrs.d.slice(1).split(' L').map(num));
    // The satellites of DETECT, left to right, by their names.
    const sats = svg.all().filter(e => e.dataset.b && e.dataset.b.startsWith('nb-') && e.dataset.b !== 'nb-rsv')
      .map(g => [g.dataset.b, Number((g.children.find(c => c.tagName === 'circle') || { attrs: {} }).attrs.cx)])
      .sort((x, y) => x[1] - y[1]).map(([id]) => id);
    slot.remove();
    return { wires, sats };
  };
  // SKY21: a crowded DETECT — eight workspaces, each serving its own group, given by size out of their order round
  // the circle; the three smallest (c, d, e) go into the « +N », which stands where its tiles stand.
  const crowd = mode => {
    const sizes = { a: 3, c: 1, d: 1, e: 1, b: 2, f: 2, g: 2, h: 3 }, order = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'];
    const lanes = order.map(k => ({ key: 's/rg-' + k, label: 'rg-' + k, own: true,
      tiles: Array.from({ length: sizes[k] }, (_, i) => T(`/s/rg-${k}/vm-${k}${i}`, { law: 'nb-' + k, s: judge })) }));
    const tiles = lanes.flatMap(l => l.tiles), D = fresh(), slot = new El('div'); root.appendChild(slot);
    D.mount(slot, { mode, tiles, sectors: {}, watch: 0, reduced: true, heartOf: () => null, lanes,
      backends: { d: Object.keys(sizes).map(k => ({ id: 'nb-' + k, name: 'law-' + k })),
                  p: [{ id: 'nsg:web', name: 'nsg-web' }], r: [{ id: 'nb-rsv', name: 'rsv' }] } });
    const svg = slot.children[0], num = s => s.split(',').map(Number);
    const wires = svg.all().filter(e => e.tagName === 'path' && e.dataset.gen && e.attrs.class === 'sky-flow')
      .map(e => e.attrs.d.slice(1).split(' L').map(num));
    // DETECT's satellites, left to right: their names, their centres and what their bubble says.
    const sats = svg.all().filter(e => e.dataset.b && e.dataset.b !== 'nb-rsv' && e.dataset.b !== 'nsg:web')
      .map(g => { const c = g.children.find(x => x.tagName === 'circle'), t = g.children.find(x => x.tagName === 'title');
                  return [g.dataset.b, Number(c.attrs.cx), Number(c.attrs.cy), t ? t.textContent : ''] })
      .sort((x, y) => x[1] - y[1]);
    slot.remove();
    return { wires, sats };
  };
  emit(JSON.stringify({ capture: draw([dir, ids]), turned: draw([ids, dir]), crowd: { rg: crowd('rg'), none: crowd('none') } }));
})({ createElementNS: (ns, tag) => new El(tag), documentElement: root }, () => ({ getPropertyValue: n => n.slice(2) }), () => 1);
"""


@pytest.fixture(scope="module")
def drawn() -> dict:
    return json.loads(js_engine.run(_MOUNT.replace("SKY_SRC", SKY).replace("DRAW_SRC", DRAW)))


def _cross(p, q, r, s) -> bool:
    """Two segments p–q and r–s cross, strictly (a shared end is not a crossing)."""
    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return side(p, q, r) * side(p, q, s) < 0 and side(r, s, p) * side(r, s, q) < 0


def _crossing(a, b) -> bool:
    return any(_cross(a[i], a[i + 1], b[j], b[j + 1]) for i in range(len(a) - 1) for j in range(len(b) - 1))


@pytest.mark.parametrize("case", ["capture", "turned"])
def test_two_satellites_lines_never_cross(drawn, case):
    """As on the capture (the directory's tile on the left) and turned (on the right): two dotted lines, apart."""
    wires = drawn[case]["wires"]
    assert len(wires) == 2, wires
    assert not _crossing(*wires), case


def test_a_satellite_stands_on_the_side_of_what_it_serves(drawn):
    """The directory's satellite over its own tile: on the left on the capture, on the right turned — never by size."""
    assert drawn["capture"]["sats"] == ["nb-dir_tenant", "nb-law"]
    assert drawn["turned"]["sats"] == ["nb-law", "nb-dir_tenant"]


def _by_satellite(case) -> dict[str, list]:
    """Each dotted line under the satellite it leaves from: the nearest to its first point."""
    out: dict[str, list] = {}
    for w in case["wires"]:
        x, y = w[0]
        sat = min(case["sats"], key=lambda b: (b[1] - x) ** 2 + (b[2] - y) ** 2)
        out.setdefault(sat[0], []).append(w)
    return out


@pytest.mark.parametrize("mode", ["rg", "none"])
def test_a_crowded_sky_s_satellites_stand_as_their_tiles_and_the_plus_n_among_them(drawn, mode):
    """SKY21 (r1 of SKY20): more than six workspaces, given by size — the « +N » holds the three smallest, never others
    (size still chooses it), and stands where they stand, between b and f: by group and without one, no two
    satellites' lines cross. By size, as before SKY20, or with the « +N » placed as if it served nothing, they do."""
    case = drawn["crowd"][mode]
    assert [b[0] for b in case["sats"]] == ["nb-a", "nb-b", "more:nb-c|nb-d|nb-e", "nb-f", "nb-g", "nb-h"]
    assert case["sats"][2][3] == "3 more"
    lines = _by_satellite(case)
    assert sorted(lines) == sorted(b[0] for b in case["sats"]) and len(case["wires"]) == 15, lines.keys()
    names = sorted(lines)
    crossed = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]
               if any(_crossing(p, q) for p in lines[a] for q in lines[b])]
    assert crossed == [], crossed
