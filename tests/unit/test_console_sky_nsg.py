"""SKY13 (#1483; Jonathan 02/12, on a mockup, the two answers recommended): an NSG, one body in the sky.

On Imladris, four cards « NSG changed outside Glorfindel » filed on nsg-celebrimbor drew the NSG twice: its satellite of
PROTECT, yellow, and a blue planet beside the sun of rg-celebrimbor that carried the dotted lines of the cards to judge.

- An NSG's own tile — a card filed on the NSG — is its satellite, never a second body, in the three views: the page
  names it (`sat`: an NSG of the inventory that governs a VM, in reach); one the inventory does not know keeps its body.
- The satellite says its card in its core, as any body does — blue a verdict waits, purple another card —, its ring its
  module's; at rest, its module's colour. Its line says the NSG's cards to judge, counted as cards (« the NSG: 4 to
  judge »).
- DETECT's line goes to the satellite, as a group's goes to its sun; a line from the NSG's own satellite to itself,
  none.
- A click (or Enter) on a satellite whose NSG waits pins the NSG — its bubble beside the satellite —; a calm one, its
  card, as before.

Run as it is (glorfindel.js, infra_sky.js, infra_sky_draw.js), in Node or a headless Chromium (tests/unit/js_engine.py),
on a DOM and neighbours of the test's.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
DRAW = (STATIC / "infra_sky_draw.js").read_text(encoding="utf-8")
GROUPS = (STATIC / "infra_groups.js").read_text(encoding="utf-8")

# ── The page: which tile is its satellite, and what the satellite says ────────────────────────────────────────────
_RG = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-web/providers/"
_PAGE = r"""
let _groupBy = 'rg', _tableSums = [];
const _watchSub = () => '00000000…0000';
const Console = { watchStatus: () => ({ subscriptions: { names: {} }, status: 'running', age_s: 3 }), watchSaid: () => ({ tone: 'green', short: '3s ago' }) };
const _state = { discovered_assets: [] };
let _auditStale = null, _auditData = null;
const _cfgData = { monitoring_backends: [{ name: 'law-prod', reachable: true }], assets: [] };
const _backupItems = null;
const VM = n => RG + 'Microsoft.Compute/virtualMachines/' + n, NSG = n => RG + 'Microsoft.Network/networkSecurityGroups/' + n;
const FAR = '/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-far/providers/Microsoft.Network/networkSecurityGroups/nsg-web';
// The namesake out of reach listed with a VM of its own: only the reach keeps it from being the satellite of its tile.
const _nsgItems = { nsgs: [{ nsg: 'rg-web/nsg-web', id: NSG('nsg-web').toUpperCase(), vms: [VM('web-1'), VM('web-2')] },
                           { nsg: 'rg-web/nsg-idle', id: NSG('nsg-idle'), vms: [] },
                           { nsg: 'rg-far/nsg-web', id: FAR, vms: [FAR.replace('Network/networkSecurityGroups/nsg-web', 'Compute/virtualMachines/far-1')] }] };
const _isOor = r => /11111111/.test(r.resource_id || '');
const _vmProtected = () => null;
const _watchCards = () => [], _tileHealth = () => null;     // SKY16: no watched tile here
const _onTile = (e, r) => e.resource_id.toLowerCase() === String(r.resource_id || '').toLowerCase();
const tile = (rid, more = {}) => ({ key: rid.toLowerCase(), resource_id: rid, vm_name: rid.split('/').pop(), states: [], ...more });
const TILES = [tile(VM('web-1')), tile(VM('web-2')), tile(NSG('nsg-web'), { is_nsg: true }), tile(NSG('nsg-idle'), { is_nsg: true }),
               tile(FAR, { is_nsg: true })];
const card = (rid, type, id) => ({ id, resource_id: rid, escalation_type: type });
// On nsg-web: two cards pending, two judged and not acknowledged yet (pending, no longer to judge), a posture gap; and
// one acknowledged without a verdict (no longer pending, still to judge) — To judge and the bubble count three.
const pending = CARDS ? [card(NSG('nsg-web'), 'control_plane_change', 'p1'), card(NSG('nsg-web'), 'control_plane_change', 'p2'),
                         card(NSG('nsg-web'), 'control_plane_change', 'j1'), card(NSG('nsg-web'), 'control_plane_change', 'j2'),
                         card(NSG('nsg-web'), 'posture_gap', 'g1'), card(NSG('nsg-idle'), 'control_plane_change', 'i1')] : [];
let _skyCtx = { vmEscs: pending };
let _toJudge = CARDS ? [card(NSG('nsg-web'), 'control_plane_change', 'p1'), card(NSG('nsg-web'), 'control_plane_change', 'p2'),
                        card(NSG('nsg-web'), 'control_plane_change', 'a1'), card(NSG('nsg-idle'), 'control_plane_change', 'i1')] : [];
const NSG_SUM = SUMMARY;
_tableSums = [{ key: TILES[0].key, d: 'watched', p: 'blocked' }, { key: TILES[1].key, d: 'watched', p: 'ready' },
              { key: TILES[2].key, ...NSG_SUM }, { key: TILES[3].key, d: 'judge', p: 'ready', w: ['detect'] },
              { key: TILES[4].key, d: 'judge', p: null, w: ['detect'] }];
const m = (function (window) { FNS; return _skyModel(TILES); })({ matchMedia: () => ({ matches: true }) });
emit(JSON.stringify({ tiles: m.tiles.map(t => [t.name, t.sat, t.judge]), protect: m.backends.p.map(b => [b.id, b.sub]),
  lanes: (m.lanes || []).map(l => l.tiles.map(t => t.name)) }));
"""


def _model(summary: dict, cards: bool = True) -> dict:
    fns = js_engine.take(JS, "_fullId", "_sameAsset", "_vaultUnread", "_faultSeen", "_glorfindelFaults", "_skyModel")
    script = (GROUPS + SKY + f"const RG = {json.dumps(_RG)};\n"
              + _PAGE.replace("SUMMARY", json.dumps(summary)).replace("CARDS", json.dumps(cards)).replace("FNS", fns))
    return json.loads(js_engine.run(script))


@pytest.fixture(scope="module")
def verdict() -> dict:
    return _model({"d": "judge", "p": "ready", "a": False, "w": ["detect"]})


def test_an_nsg_of_the_inventory_that_governs_a_vm_is_its_satellite(verdict):
    """M9062: an NSG that governs no VM has no satellite — taken for one, it would be drawn nowhere. M9066: a namesake out
    of reach listed with a VM is never the satellite of its tile."""
    web1, web2, nsg, idle, far = (s for _, s, _ in verdict["tiles"])
    assert nsg == "nsg:rg-web/nsg-web"                      # by its id, any case
    assert idle == ""                                       # governs no VM: no satellite, it keeps its body
    assert far == ""                                        # a namesake out of reach: its own body
    assert web1 == web2 == ""
    assert [p[0] for p in verdict["protect"]] == ["nsg:rg-web/nsg-web", "nsg:rg-far/nsg-web"]


def test_the_satellite_says_the_nsg_s_cards_to_judge_as_to_judge_counts_them(verdict):
    """M9063: the satellite's line says what waits on the NSG itself. The relecture of Driver: counted as To judge and
    the bubble count them — an acknowledged card without a verdict in, a card judged and not acknowledged out."""
    assert [n for _, s, n in verdict["tiles"] if s] == [3]
    assert verdict["protect"] == [["nsg:rg-web/nsg-web", "2 VMs · 1 acted · the NSG: 3 to judge"], ["nsg:rg-far/nsg-web", "0 watched"]]


def test_what_else_waits_on_the_nsg_is_said_once_never_counted_among_its_vms():
    """Its block said as the NSG's, never as one more VM acted on; at rest, nothing of its own."""
    blocked = _model({"d": "judge", "p": "blocked", "a": False, "w": ["detect"]})
    assert blocked["protect"][0] == ["nsg:rg-web/nsg-web", "2 VMs · 1 acted · the NSG: 3 to judge · 1 blocked"]
    calm = _model({"d": None, "p": "ready", "a": False, "w": []}, cards=False)
    assert calm["protect"][0] == ["nsg:rg-web/nsg-web", "2 VMs · 1 acted"]


# ── The sky: drawn as it is, read back ────────────────────────────────────────────────────────────────────────────
_SKY = r"""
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
  const T = (key, s, more = {}) => ({ key, name: key, own: '', sub: 's', tenant: false, out: false, law: 'nb-law', nsg: 'nsg:web', vault: 'nb-rsv', sat: '', s, ...more });
  const N = (s, sat = 'nsg:web') => T('nsg-key', s, { name: 'nsg-web', vault: '', sat });
  const end = d => d.split(' L').pop().replace(/^M/, '').split(',').map(Number);
  const start = d => d.split(' L')[0].replace(/^M/, '').split(',').map(Number);
  const model = (tiles, mode) => ({ mode, tiles, sectors: {}, watch: 0, reduced: true, heartOf: () => null,
    lanes: mode === 'none' ? null : [{ key: mode === 'rg' ? 's/rg' : 's', label: 's', own: false, tiles }],
    backends: { d: [{ id: 'nb-law', name: 'law' }], p: [{ id: 'nsg:web', name: 'nsg-web' }], r: [{ id: 'nb-rsv', name: 'rsv' }] } });
  // Drawn, then read back: the stars, the satellite's core and place, the lines; clicked, Enter, focused.
  const draw = (tiles, mode = 'rg', again = null) => {
    const D = fresh(), slot = new El('div'); root.appendChild(slot);
    D.mount(slot, model(tiles, mode));
    if (again) D.mount(slot, model(again, mode));
    const svg = slot.children[0], sat = svg.all().find(e => e.dataset.b === 'nsg:web');
    const disc = sat.children.find(c => c.tagName === 'circle'), at = [Number(disc.attrs.cx), Number(disc.attrs.cy)];
    const core = (sat.children.find(c => c.dataset.core) || { attrs: {} }).attrs.fill;
    const cores = Object.fromEntries(svg.all().filter(e => e.dataset.b).map(g => [g.dataset.b, (g.children.find(c => c.dataset.core) || { attrs: {} }).attrs.fill]));
    const stars = svg.all().filter(e => e.dataset.a).map(g => g.dataset.a);
    const paths = svg.all().filter(e => e.tagName === 'path' && e.dataset.gen).map(e => ({ stroke: e.attrs.stroke, start: start(e.attrs.d), end: end(e.attrs.d) }));
    const clicked = [];
    (svg.on.click || []).forEach(fn => fn({ target: disc })); clicked.push(D.pinned());
    D.unpin();
    (svg.on.keydown || []).forEach(fn => fn({ target: disc, key: 'Enter', preventDefault() {} })); clicked.push(D.pinned());
    D.unpin();
    const law = svg.all().find(e => e.dataset.b === 'nb-law').children.find(c => c.tagName === 'circle');
    (svg.on.click || []).forEach(fn => fn({ target: law })); const lawClick = D.pinned();
    D.unpin();
    focused = null; D.pinTo({ a: 'nsg-key' }); D.focusOn({ a: 'nsg-key' });
    const focus = focused ? (focused.dataset.b || focused.dataset.a || '') : null;
    slot.remove();
    return { stars, at, core, cores, paths, clicked, lawClick, focus };
  };
  const vm1 = T('vm-1', { d: 'watched', p: 'blocked', a: false, r: 'protected', w: [] });
  const vm2 = T('vm-2', { d: 'judge', p: 'ready', a: false, r: 'protected', w: ['detect'] });
  const verdict = { d: 'judge', p: 'ready', a: false, r: null, w: ['detect'] };
  const out = {};
  for (const mode of ['rg', 'subscription', 'none']) out[mode] = draw([vm1, vm2, N(verdict)], mode);
  out.card = draw([vm1, vm2, N({ d: 'card', p: 'ready', a: false, r: null, w: ['other'] })]);
  out.calm = draw([vm1, vm2, N({ d: null, p: 'ready', a: false, r: null, w: [] })]);
  out.blocked = draw([vm1, vm2, N({ d: null, p: 'blocked', a: false, r: null, w: [] })]);
  out.unknown = draw([vm1, vm2, N(verdict, '')]);
  out.later = draw([vm1, vm2, N(verdict, '')], 'rg', [vm1, vm2, N(verdict)]);       // the inventory read after the first draw
  // A group's card beside an NSG's, no VM in the group: the group keeps its own body (no sun to be).
  const grp = T('grp', verdict, { name: 'rg', own: 'resource_group', nsg: '', vault: '' });
  out.group_nsg = draw([grp, N(verdict)]);
  out.group_nsg.lone = S.bodies([grp, N(verdict)], model([grp, N(verdict)], 'rg').lanes, 'rg').map(b => b.lone).filter(Boolean);
  // The bodies: an NSG that is its satellite, none — in the three views.
  out.bodies = ['rg', 'subscription', 'none'].map(mode => { const m = model([vm1, vm2, N(verdict)], mode);
    return S.bodies(m.tiles, m.lanes, mode).flatMap(b => [b.lone, ...b.planets, b.self]).filter(Boolean); });
  // A « +N » holds two NSGs: it says the one that asks the most, whatever their order.
  const calmN = T('n-calm', { d: null, p: 'ready', w: [] }, { sat: 'nsg:a' }), waitN = T('n-wait', verdict, { sat: 'nsg:b' });
  const plus = k => (k === 'nsg:a' || k === 'nsg:b' ? 'more:nsg:a|nsg:b' : k);
  out.plus = [S.satSelf([calmN, waitN], 'more:nsg:a|nsg:b', plus), S.satSelf([waitN, calmN], 'more:nsg:a|nsg:b', plus)].map(t => t && t.key);
  out.none_of_its = S.satSelf([vm1, vm2], 'nsg:web', k => k);
  emit(JSON.stringify(out));
})({ createElementNS: (ns, tag) => new El(tag), documentElement: root }, () => ({ getPropertyValue: n => n.slice(2) }), () => 1);
"""


@pytest.fixture(scope="module")
def ran() -> dict:
    return json.loads(js_engine.run(_SKY.replace("SKY_SRC", SKY).replace("DRAW_SRC", DRAW)))


@pytest.mark.parametrize("view", ["rg", "subscription", "none"])
def test_an_nsg_that_is_its_satellite_is_never_a_second_body(ran, view):
    """M9056 (grouped), M9057 (« none »), M9058 (its star drawn all the same)."""
    assert "nsg-key" not in ran[view]["stars"]
    assert "nsg-key" not in ran["bodies"][["rg", "subscription", "none"].index(view)]
    assert {"vm-1", "vm-2"} <= set(ran[view]["stars"])


def test_one_the_inventory_does_not_know_keeps_its_body(ran):
    assert "nsg-key" in ran["unknown"]["stars"]


def test_a_group_whose_only_other_tile_is_an_nsg_s_satellite_keeps_its_own_body(ran):
    """A sun is a group with a VM: an NSG that is its satellite is none — the group a body of its own, never nowhere."""
    assert ran["group_nsg"]["stars"] == ["grp"]
    assert ran["group_nsg"]["lone"] == ["grp"]                # a body of its own, where its star is placed


def test_the_inventory_read_after_the_first_draw_takes_the_nsg_into_its_satellite(ran):
    assert "nsg-key" not in ran["later"]["stars"]


def test_the_satellite_s_core_says_the_nsg_s_card_in_the_tone_of_any_body(ran):
    """M9059 (Jonathan 02/12, « son cœur »): blue a verdict waits, purple another card; its module's colour at rest."""
    assert ran["rg"]["core"] == "blue"
    assert ran["card"]["core"] == "purple"
    assert ran["calm"]["core"] == "orange"
    assert ran["unknown"]["core"] == "orange"          # a planet of its own: the satellite says nothing of it
    # M9067 (the relecture of Driver): the NSG's card on its own satellite only — DETECT's and RECOVER's keep theirs.
    assert ran["card"]["cores"] == {"nb-law": "blue", "nsg:web": "purple", "nb-rsv": "green"}


@pytest.mark.parametrize("view", ["rg", "subscription", "none"])
def test_detect_s_line_goes_to_the_satellite(ran, view):
    """M9060 (Jonathan 02/12, « vers le satellite aussi »): as a group's line goes to its sun — never to the centre."""
    d = ran[view]
    blue = [p for p in d["paths"] if p["stroke"] == "blue"]
    assert any(math.dist(p["end"], d["at"]) < 0.5 for p in blue), (blue, d["at"])


def test_no_line_from_the_nsg_s_satellite_to_itself(ran):
    """A block on the NSG: its line says it (« the NSG: 1 blocked »), never a line drawn from the satellite onto itself."""
    d = ran["blocked"]
    assert not [p for p in d["paths"] if math.dist(p["start"], d["at"]) < 0.5 and math.dist(p["end"], d["at"]) < 0.5]


def test_a_click_on_a_satellite_whose_nsg_waits_pins_the_nsg_a_calm_one_its_card(ran):
    """M9061: its bubble, as a click on the sun of a group that waits (SKY11); Enter as the click."""
    assert ran["rg"]["clicked"] == [{"a": "nsg-key"}, {"a": "nsg-key"}]
    assert ran["calm"]["clicked"] == [{"b": "nsg:web"}, {"b": "nsg:web"}]
    assert ran["rg"]["lawClick"] == {"b": "nb-law"}       # another satellite: its own card, never the NSG's


def test_the_nsg_pinned_is_drawn_on_its_satellite(ran):
    """Its bubble beside the satellite, the keyboard's focus given back to it (a line of To judge pins it)."""
    assert ran["rg"]["focus"] == "nsg:web"
    assert ran["unknown"]["focus"] == "nsg-key"


def test_a_plus_n_says_the_nsg_that_asks_the_most(ran):
    assert ran["plus"] == ["n-wait", "n-wait"]
    assert ran["none_of_its"] is None
