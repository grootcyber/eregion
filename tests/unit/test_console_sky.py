"""SKY1 (#1236): the map at 360° (Jonathan, 26/11, on a mockup).

Glorfindel at the centre, one node, its ring in three arcs; the backends as satellites drawn from their arc — the
workspaces, the NSGs (from /api/nsgs), the vaults — sized by what they serve, the smallest beyond six into one « +N »;
the estate around in systems that follow « group by » (a sun per resource group or per subscription, one star per
resource without a grouping), Entra ID and the control plane lone bodies; a sector per subscription, the tenant's at
the top. A line lights only when something happens: flowing while a human must act, a pulse while a restore runs,
from the backend that acts — out of reach, DETECT's only. A line never crosses Glorfindel.

The logic (`infra_sky.js`) runs as it is, in Node or a headless Chromium (tests/unit/js_engine.py); what the page
gives it (`_skyModel`) is run on stubbed neighbours. The drawing (`infra_sky_draw.js`) is measured in Chromium
(docs/design/console.md, « La vue à 360° »).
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
GROUPS = (STATIC / "infra_groups.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")

def _T(key: str, **kw) -> dict:
    """A tile as the page gives it: a VM of Prod in reach, calm, its workspace, its NSG and its vault known."""
    return {"key": key, "name": key.split("/")[-1], "own": "", "sub": "s-prod", "tenant": False, "out": False,
            "law": "nb-law", "nsg": "nsg:web", "vault": "nb-rsv", "s": {"d": "watched", "p": "ready", "a": False, "r": "protected"}, **kw}
_TILES = [
    _T("entra:identities", own="identity", tenant=True, sub="", nsg="", vault="", s={"d": "watched", "p": None, "a": False, "r": None}),
    _T("plane:control", own="control_plane", nsg="", vault="", s={"d": "watched", "p": None, "a": False, "r": None}),
    _T("/s/prod/rg-web/web-1"), _T("/s/prod/rg-web/web-2"), _T("/s/prod/rg-web/web-3"),
    _T("/s/prod/rg-data/data-1", law="nb-law2", nsg="nsg:data"),
    _T("/s/dev/rg-dev/dev-1", sub="s-dev", out=True, nsg="", vault="", s={"d": "judge", "p": None, "a": False, "r": None}),
]
_HARNESS = r"""
const S = InfraSky, out = {};
const by = Object.fromEntries(TILES.map(t => [t.key, t]));
const lanes = [
  { key: 'tenant', label: 'tenant', tiles: [by['entra:identities']] },
  { key: 's-prod/rg-web', label: 'Prod / rg-web', own: true, tiles: [by['/s/prod/rg-web/web-1'], by['/s/prod/rg-web/web-2'], by['/s/prod/rg-web/web-3']] },
  { key: 's-prod/rg-data', label: 'Prod / rg-data', own: true, tiles: [by['/s/prod/rg-data/data-1']] },
  { key: 's-prod', label: 'Prod', own: true, tiles: [by['plane:control']] },
  { key: 's-dev/rg-dev', label: 'Dev / rg-dev', out: true, tiles: [by['/s/dev/rg-dev/dev-1']] },
];
const sys = S.bodies(TILES, lanes, 'rg');
out.systems = sys.map(b => [b.id.split(':')[0], b.planets.length, b.lone ? b.lone.split(/[/:]/).pop() : '', b.sector]);
out.stars = S.bodies(TILES, lanes, 'none').map(b => b.id.split(':')[0]);
const L = S.layout(sys);
out.sectors = L.sectors.map(s => s.key);
const deg = a => Math.round(((a * 180 / Math.PI) % 360 + 360) % 360);
out.tenant_at = deg(L.bodies.find(b => b.sector === 'tenant').ang);
// Given last, the tenant still at the top.
const late = S.layout(sys.slice(1).concat([sys[0]]));
out.late = [late.sectors.map(s => s.key), deg(late.bodies.find(b => b.sector === 'tenant').ang)];
out.radii = L.bodies.map(b => Math.round(Math.hypot(b.pos[0] - S.G.cx, b.pos[1] - S.G.cy)));
const lone = S.layout(S.bodies(TILES, lanes, 'none'));
out.lone_radius = Math.round(Math.hypot(lone.bodies[0].pos[0] - S.G.cx, lone.bodies[0].pos[1] - S.G.cy));
const web = L.bodies.find(b => b.id === 'sys:s-prod/rg-web');
const p0 = S.planetAt(web, 0, 0), p0b = S.planetAt(web, 0, 10), p1 = S.planetAt(web, 1, 0);
out.planet = [Math.round(Math.hypot(p0[0] - web.pos[0], p0[1] - web.pos[1])), Math.round(web.pr), p0b[0] !== p0[0], p1[0] !== p0[0]];
// The satellites: beyond six, the smallest in a « +N ».
const many = Array.from({ length: 8 }, (_, i) => ({ id: 'nsg:' + i, name: 'nsg-' + i }));
const sats = S.satellites(many, id => 10 - Number(id.split(':')[1]));
out.sats = sats.map(b => b.name);
const placed = S.placeSatellites({ d: [], p: sats, r: [] });
out.sat_of = [S.satOf('nsg:0', placed), S.satOf('nsg:7', placed).startsWith('more:'), S.satOf('nsg:x', placed)];
// SKY20: side by side as what each serves stands, seen from its arc — never by size; size still chooses the « +N »,
// which stands where its own stand; one that serves no body at the end, in the order given.
const bodyAt = deg => ({ ang: deg * Math.PI / 180 });
const where = new Map([['l', bodyAt(-150)], ['r', bodyAt(-30)], ['b', bodyAt(80)], ['t', bodyAt(-90)], ['bl', bodyAt(120)],
                       ['b100', bodyAt(100)], ['w170', bodyAt(170)], ['wm170', bodyAt(-170)],
                       ['b40', bodyAt(40)], ['tm100', bodyAt(-100)], ['e10', bodyAt(10)]]);
const W = (key, law) => ({ key, law });
const wTiles = [W('r', 'nb-big'), W('t', 'nb-big'), W('l', 'nb-small'), W('b', 'nb-far'), W('x', 'nb-big'), W('bl', 'nb-low')];
const wList = [{ id: 'nb-big' }, { id: 'nb-none' }, { id: 'nb-small' }, { id: 'nb-low' }, { id: 'more:nb-far', more: ['nb-far'] }];
out.facing = S.facing({ d: wList }, wTiles, where).d.map(b => b.id);
out.facing_p = S.facing({ p: [{ id: 'nsg:a' }, { id: 'nsg:b' }] }, [{ key: 'b', nsg: 'nsg:a' }, { key: 'r', nsg: 'nsg:b' }, { key: 'l', law: 'nsg:a' }], where).p.map(b => b.id);
out.facing_tie = S.facing({ r: [{ id: 'nb-1' }, { id: 'nb-2' }, { id: 'nb-3' }] }, [{ key: 'b', vault: 'nb-2' }, { key: 'b', vault: 'nb-3' }], where).r.map(b => b.id);
// SKY21: seen from RECOVER's arc (150°), a vault whose tiles stand past -180° (-150°, a turn round: 60°) and one at
// 100° (-50°); a pair at 170° and -170° (their circular mean 180°: 30°) and one at 120° (-30°).
out.facing_wrap = S.facing({ r: [{ id: 'nb-past' }, { id: 'nb-low' }] }, [{ key: 'l', vault: 'nb-past' }, { key: 'b100', vault: 'nb-low' }], where).r.map(b => b.id);
out.facing_mean = S.facing({ r: [{ id: 'nb-pair' }, { id: 'nb-one' }] },
  [{ key: 'w170', vault: 'nb-pair' }, { key: 'wm170', vault: 'nb-pair' }, { key: 'bl', vault: 'nb-one' }], where).r.map(b => b.id);
// SKY22: the capture of 16/12 — the watch's workspace serves four VMs low on the right (40°) and the control plane on
// the left (170°: -100° from the top), the directory none: the directory on the left, the side its lines leave free.
// As many tiles each way (-60° and 60°): at the end, as before. Each line where it goes, never its satellite's mean:
// one whose mean is on the right (-10°, -10° and 100° from the top: 13°) but two of its three lines on the left.
out.facing_free = S.facing({ d: [{ id: 'law' }, { id: 'dir' }] }, [W('b40', 'law'), W('b40', 'law'), W('b40', 'law'), W('b40', 'law'), W('w170', 'law')], where).d.map(b => b.id);
out.facing_even = S.facing({ d: [{ id: 'nb-a' }, { id: 'nb-z' }, { id: 'nb-c' }] }, [W('l', 'nb-a'), W('r', 'nb-c')], where).d.map(b => b.id);
out.facing_lines = S.facing({ d: [{ id: 'nb-idle' }, { id: 'nb-wide' }] }, [W('tm100', 'nb-wide'), W('tm100', 'nb-wide'), W('e10', 'nb-wide')], where).d.map(b => b.id);
// The lines of a tile.
const ln = (t, all) => S.linesOf(t, all).map(l => `${l.from}>${l.c}${l.wait ? '~' : ''}${l.pulse ? '*' : ''}${l.faint ? '.' : ''}`);
const T = s => ({ ...by['/s/prod/rg-web/web-1'], s: { d: 'watched', p: 'ready', a: false, r: 'protected', ...s } });
out.lines = {
  calm: ln(T({}), false), calm_all: ln(T({}), true),
  judge: ln(T({ d: 'judge', w: ['detect'] }), false), card: ln(T({ d: 'card', w: ['other'] }), false),
  isolated: ln(T({ p: 'isolated' }), false), both: ln(T({ p: 'both' }), false), approve: ln(T({ a: true, w: ['isolate'] }), false),
  restoring: ln(T({ r: 'restoring' }), false),
  out: ln({ ...by['/s/dev/rg-dev/dev-1'], s: { d: 'judge', p: 'isolated', a: true, r: 'restoring', w: ['detect', 'isolate', 'other'] } }, true),
  // LEG2: each kind waiting in its action's colour, from the backend that acts; an action taken alone waits for no one.
  block: ln(T({ a: true, w: ['block'] }), false), restore: ln(T({ a: true, w: ['restore'] }), false),
  alone: ln(T({ d: 'judge', p: 'isolated', w: [] }), false), many: ln(T({ d: 'judge', a: true, w: ['detect', 'isolate', 'block'] }), true),
  bogus: ln(T({ w: ['toString', 'constructor'] }), false),
  no_nsg: ln({ ...T({ p: 'isolated' }), nsg: '' }, false),
};
out.tones = [{ p: 'isolated' }, { p: 'blocked' }, { r: 'restoring' }, { d: 'judge' }, { a: true }, {}].map(s => S.TONE(s));
out.verdict = [{ d: 'judge', w: ['detect'] }, { d: 'judge', w: ['detect', 'other'] }, { d: 'judge', w: [] }, { a: true, w: ['isolate'] },
               { p: 'isolated', w: ['detect'] }].map(s => S.TONE(s));
// A line never crosses Glorfindel: across the circle, it keeps away from the ring.
const far = S.route(S.polar(-Math.PI / 2, S.G.RB), S.polar(Math.PI / 2, S.G.RS), S.laneOf(3, true), 0);
out.far_min = Math.round(Math.min(...far.map(q => Math.hypot(q[0] - S.G.cx, q[1] - S.G.cy))));
const near = S.route(S.polar(0, S.G.RB), S.polar(0.2, S.G.RS), S.laneOf(3, true), 0);
out.near = near.length;
const into = S.intoSystem(S.polar(0, S.G.RB), web.pos, web.pr, p0, S.laneOf(1, true), 0);
const end = into[into.length - 1];
out.into_end = Math.round(Math.hypot(end[0] - p0[0], end[1] - p0[1]));
out.into_jump = Math.round(Math.max(...into.slice(1).map((q, i) => Math.hypot(q[0] - into[i][0], q[1] - into[i][1]))));
// What a focus serves, out of reach: a namesake given an NSG and a vault by mistake is served by neither.
const oor = { ...by['/s/dev/rg-dev/dev-1'], nsg: 'nsg:web', vault: 'nb-rsv', s: { d: 'judge', p: 'ready', a: false, r: 'protected' } };
const pool = [by['/s/prod/rg-web/web-1'], oor], id = x => x, keys = s => [...s].map(k => k.split('/').pop()).sort();
out.served = { nsg: keys(S.served({ b: 'nsg:web' }, pool, sys, id)), vault: keys(S.served({ b: 'nb-rsv' }, pool, sys, id)),
               law: keys(S.served({ b: 'nb-law' }, pool, sys, id)), p: keys(S.served({ m: 'p' }, pool, sys, id)),
               r: keys(S.served({ m: 'r' }, pool, sys, id)), d: keys(S.served({ m: 'd' }, pool, sys, id)),
               sys: keys(S.served({ s: 'sys:s-prod/rg-web' }, TILES, sys, id)), none: S.served(null, pool, sys, id) };
out.lit = [S.lit(null, false, false, 'x', 'p'), S.lit({ a: 'k' }, true, false, 'x', 'p'), S.lit({ a: 'k' }, false, true, 'x', 'p'),
           S.lit({ b: 'nsg:web' }, false, false, 'nsg:web', 'p'), S.lit({ m: 'p' }, false, false, 'nsg:web', 'p'),
           S.lit({ m: 'p' }, false, false, 'p:arc', ''), S.lit({ m: 'r' }, false, false, 'nsg:web', 'p'), S.lit({ s: 'x' }, false, true, 'x', 'p')];
emit(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def ran() -> dict:
    return json.loads(js_engine.run(SKY + f"const TILES = {json.dumps(_TILES)};\n" + _HARNESS))


def test_the_systems_follow_the_grouping_and_a_tile_of_its_own_is_a_lone_body(ran):
    assert ran["systems"] == [["lone", 0, "identities", "tenant"], ["sys", 3, "", "s-prod"], ["sys", 1, "", "s-prod"],
                              ["lone", 0, "control", "s-prod"], ["sys", 1, "", "s-dev"]]
    assert ran["stars"] == ["star"] * 7                       # without a grouping: one star per resource


def test_a_sector_per_subscription_the_tenant_s_at_the_top(ran):
    assert ran["sectors"] == ["tenant", "s-prod", "s-dev"]
    assert ran["tenant_at"] == 270                              # straight up
    assert ran["late"] == [["tenant", "s-prod", "s-dev"], 270]   # given last, still first and at the top
    assert set(ran["radii"]) == {336} and ran["lone_radius"] == 372


def test_a_planet_turns_on_its_orbit_each_at_its_place(ran):
    distance, orbit, turned, apart = ran["planet"]
    assert distance == orbit and turned and apart


def test_beyond_six_the_smallest_satellites_go_into_one(ran):
    assert ran["sats"] == ["nsg-0", "nsg-1", "nsg-2", "nsg-3", "nsg-4", "+3"]
    assert ran["sat_of"] == ["nsg:0", True, ""]


def test_a_module_s_satellites_stand_as_what_they_serve(ran):
    """SKY20 (Jonathan 08/12, « les fils sont croisés »): DETECT at the top — its tiles on the left first, seen from
    its arc: one whose tile is low on the left (120°, the control plane's place on the capture) the furthest left —
    from the right, it would come last —, then the small one (-150°), before the big (-30° and -90°: the mean, -60°),
    the « +N » by its own (80°, round the right). Each module from its own arc and by its own field (PROTECT at 30°: -30° before
    80°; an NSG's tiles, never a workspace's); two at one place, and two that serve none, as given. SKY22: one that serves
    none on the side the others' lines leave free: here as many each way (two on the left, two on the right, one at the
    top), at the end; in RECOVER, both on the left, at the end."""
    assert ran["facing"] == ["nb-low", "nb-small", "nb-big", "more:nb-far", "nb-none"]
    assert ran["facing_p"] == ["nsg:b", "nsg:a"]
    assert ran["facing_tie"] == ["nb-2", "nb-3", "nb-1"]


def test_where_a_satellite_s_tiles_stand_is_a_turn_and_a_circular_mean(ran):
    """SKY21 (r1 of SKY20): seen from RECOVER's arc (150°), a vault whose tile stands at -150° is a turn round, 60° on
    its right — not -300°, on the left of one at 100° (-50°); a pair at 170° and -170° stands at 180° (30° on the
    right), their circular mean — not 0°, their arithmetic one, which would put it on the left of one at 120°."""
    assert ran["facing_wrap"] == ["nb-low", "nb-past"]
    assert ran["facing_mean"] == ["nb-one", "nb-pair"]


def test_a_satellite_that_serves_nothing_stands_where_the_others_lines_do_not_go(ran):
    """SKY22 (Jonathan 16/12, on the sky grouped by resource group: « ça passe au-dessus de l'autre nœud dir_tenant pour
    aller sur le système solaire associé »): the watch's workspace serves four VMs low on the right and the control plane
    on the left, the directory none (« 0 watched »). At the end always (SKY20), the directory stood on the right and
    pushed the workspace to the left, its lines over the directory to its VMs: now the directory on the left, the
    workspace on the right. As many tiles each way: at the end, as before. Counted by line, where each goes: a
    workspace whose mean stands on the right but two of its three lines on the left keeps the idle one at the end."""
    assert ran["facing_free"] == ["dir", "law"]
    assert ran["facing_even"] == ["nb-a", "nb-c", "nb-z"]
    assert ran["facing_lines"] == ["nb-wide", "nb-idle"]


def test_a_line_lights_only_when_something_happens_from_the_backend_that_acts(ran):
    ln = ran["lines"]
    assert ln["calm"] == []
    assert ln["calm_all"] == ["nb-law>blue.", "nsg:web>orange.", "nb-rsv>green."]
    # LEG2 (#1244): the colour says the action, the dotted flow that a human must act (LEG1's legend).
    assert ln["judge"] == ["nb-law>blue~"]                       # a verdict: blue, from the workspace
    assert ln["card"] == ["nsg:web>purple~"]                     # another card: purple, from PROTECT
    assert ln["isolated"] == ["nsg:web>red"] and ln["both"] == ["nsg:web>red", "nsg:web>orange"]
    assert ln["approve"] == ["nsg:web>red~"]                     # an isolation to approve: red, from its NSG
    assert ln["block"] == ["nsg:web>orange~"] and ln["restore"] == ["nb-rsv>green~"]   # a restore: from its vault
    assert ln["alone"] == ["nsg:web>red"]                        # an action taken alone: no dotted line
    assert ln["many"] == ["nb-law>blue~", "nsg:web>red~", "nsg:web>orange~", "nb-rsv>green."]   # a line each, no quiet one under them
    assert ln["bogus"] == []                                     # a kind not of the list: nothing
    assert ln["restoring"] == ["nb-rsv>green*"]
    assert ln["out"] == ["nb-law>blue~"]                         # out of reach: DETECT's only
    assert ln["no_nsg"] == ["p:arc>red"]                         # its NSG unknown: from the PROTECT arc


def test_a_system_s_sun_takes_the_colour_of_the_worst_on_it(ran):
    assert ran["tones"] == ["red", "orange", "green", "wait", "wait", "quiet"]
    # LEG2: only verdicts waiting, blue — the legend's « a verdict waits »; anything else waiting, purple.
    assert ran["verdict"] == ["verdict", "wait", "wait", "wait", "red"]


def test_a_line_never_crosses_glorfindel_and_reaches_its_planet_without_a_jump(ran):
    assert ran["far_min"] >= 160                                 # the ring is 72; a satellite at 172
    assert ran["near"] == 25                                     # a near target: one curve
    assert ran["into_end"] == 0 and ran["into_jump"] < 40


def test_out_of_reach_protect_and_recover_serve_nothing_detect_still_does(ran):
    s = ran["served"]
    assert s["nsg"] == ["web-1"] and s["vault"] == ["web-1"]          # the namesake: neither the NSG's nor the vault's
    assert s["law"] == ["dev-1", "web-1"] and s["d"] == ["dev-1", "web-1"]
    assert s["p"] == ["web-1"] and s["r"] == ["web-1"]
    assert s["sys"] == ["web-1", "web-2", "web-3"] and s["none"] is None


def test_a_line_under_a_focus_is_lit_when_the_focus_serves_it(ran):
    assert ran["lit"] == [True, True, False, True, True, True, False, True]


def test_the_keyboard_pins_as_a_click_and_sees_where_it_is():
    assert "svg.addEventListener('keydown', ev => {" in DRAW and "if (ev.key !== 'Enter' && ev.key !== ' ') return;" in DRAW
    assert ".sky-svg :focus-visible { outline: 2px solid var(--blue); outline-offset: 2px; }" in HTML


def test_the_logic_is_pure_and_the_drawing_writes_no_markup():
    body = SKY.split("const InfraSky", 1)[1]
    for word in ("document.", "window.", "fetch(", "localStorage", "innerHTML", "setTimeout"):
        assert word not in body, word
    assert "innerHTML" not in DRAW and "insertAdjacentHTML" not in DRAW
    names = re.findall(r"case '([^']+)': e\.setAttribute\('\1', v\); break;", DRAW)
    assert names and not [n for n in names if re.match(r"(on|href|src|style$|xlink)", n)], names


# ── What the page gives the sky (glorfindel.js `_skyModel`, run on stubbed neighbours) ─────────────────────────
_RID = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-web/providers/Microsoft.Compute/virtualMachines/"
_PAGE = r"""
let _groupBy = 'rg', _tableSums = [];
const _watchSub = () => '00000000…0000';
const Console = { watchStatus: () => ({ subscriptions: { names: { '00000000…0000': { name: 'Prod' } } }, status: 'running', age_s: 3 }),
                  watchSaid: (w, now) => ({ tone: w && w.status === 'running' ? 'green' : 'dim', short: `${w && w.age_s}s ago`, now: typeof now }) };
const _state = { discovered_assets: [{ name: 'web-2', resource_id: RID + 'web-2', monitoring_backend: 'law-web' }] };
let _auditStale = null, _auditData = null;            // GRD2: the audit read
const _cfgData = { monitoring_backends: [{ name: 'law-prod', reachable: true }, { name: 'law-web', reachable: false }],
                   assets: [{ type: 'azure_backup_vault', name: 'rsv-prod' }] };
const NSGX = RID.replace('Compute/virtualMachines', 'Network/networkSecurityGroups') + 'nsg-x';
const DEV = '/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-web/providers/Microsoft.Compute/virtualMachines/web-1';
const _nsgItems = { nsgs: [{ nsg: 'rg-web/nsg-web', id: 'x', vms: [RID.toUpperCase() + 'WEB-1', RID + 'web-2', DEV] },
                           { nsg: 'rg-web/nsg-x', id: NSGX.toUpperCase(), vms: [] }] };
const _backupItems = { vault: 'rsv-prod', items: [] };
const _isOor = r => /11111111/.test(r.resource_id || '');
const _vmProtected = n => (n === 'web-1' ? true : n === 'web-2' ? null : false);
const _watchCards = () => [{}, {}], _tileHealth = () => null;   // SKY16: no watched tile here
const TILES = [
  { key: (RID + 'web-1').toLowerCase(), resource_id: RID + 'web-1', vm_name: 'web-1', states: [] },
  { key: (RID + 'web-2').toLowerCase(), resource_id: RID + 'web-2', vm_name: 'web-2', states: [] },
  { key: 'entra:identities', vm_name: 'entra:identities', kind: 'identity', label: 'Entra ID — identities' },
  { key: 'nsg-x', vm_name: 'nsg-x', is_nsg: true, resource_id: NSGX },
  { key: DEV.toLowerCase(), resource_id: DEV, vm_name: 'web-1', states: [] },   // a namesake, in another subscription
];
// SKY4: what is in course, for the satellites' lines — web-1 isolated, restoring, a decision to judge; web-2 blocked.
_tableSums = [{ key: TILES[0].key, d: 'judge', p: 'isolated', r: 'restoring' }, { key: TILES[1].key, d: 'watched', p: 'blocked' }];
const m = (function (window) { SKY_MODEL; return _skyModel(TILES); })({ matchMedia: () => ({ matches: true }) });
const pick = t => [t.name, t.own, t.law, t.nsg, t.vault, t.tenant];
emit(JSON.stringify({ tiles: m.tiles.map(pick), lanes: (m.lanes || []).map(l => [l.label, l.tiles.length]),
  sectors: m.sectors, backends: m.backends, watch: m.watch, reduced: m.reduced, mode: m.mode, heart: m.heartOf() }));
"""


@pytest.fixture(scope="module")
def model() -> dict:
    taken = js_engine.take(JS, "_fullId", "_sameAsset", "_vaultUnread", "_faultSeen", "_glorfindelFaults", "_skyModel")
    script = GROUPS + SKY + f"const RID = {json.dumps(_RID)};\n" + _PAGE.replace("SKY_MODEL", taken)
    return json.loads(js_engine.run(script))


def test_the_page_gives_each_tile_its_log_source_its_nsg_and_its_vault(model):
    web1, web2, entra, nsg, namesake = model["tiles"]
    assert web1 == ["web-1", "", "nb-law-prod", "nsg:rg-web/nsg-web", "nb-rsv-prod", False]   # the NSG by its VM's id, any case
    assert web2 == ["web-2", "", "nb-law-web", "nsg:rg-web/nsg-web", "", False]               # its workspace: the discovery's
    assert entra == ["Entra ID — identities", "identity", "nb-law-prod", "", "", True]
    assert nsg[3] == "nsg:rg-web/nsg-x" and nsg[4] == ""                                       # an NSG's tile: by its id
    assert namesake[3:5] == ["", ""]                    # out of reach: neither the NSG nor the vault of the watch's


def test_the_page_gives_the_lanes_the_sectors_and_the_backends(model):
    assert model["mode"] == "rg" and model["watch"] == 2 and model["reduced"] is True
    assert model["heart"] == {"tone": "green", "short": "3s ago", "now": "number"}   # SKY2: the watch's beat, read when drawn
    assert ["tenant", 1] in model["lanes"]
    assert any(v["label"].startswith("Prod") and v["own"] for v in model["sectors"].values())
    # SKY4: each satellite says under its name what it serves and what is in course on it (the card is closed at rest).
    # SKY5 (Jonathan, 27/11): short words that count what the blocks count — VMs as VMs (Entra ID and an NSG's tile aside).
    assert model["backends"]["d"] == [{"id": "nb-law-prod", "name": "law-prod", "err": False, "sub": "2 VMs · 1 to judge"},
                                      {"id": "nb-law-web", "name": "law-web", "err": True, "sub": "1 VM"}]
    assert model["backends"]["p"] == [{"id": "nsg:rg-web/nsg-web", "name": "nsg-web", "sub": "2 VMs · 2 acted"}]   # one that governs nothing: none
    assert model["backends"]["r"] == [{"id": "nb-rsv-prod", "name": "rsv-prod", "sub": "1 kept · 1 restoring"}]


def test_the_page_draws_the_sky_in_its_own_place_kept_across_renders():
    render = re.search(r"^function renderInfra\(\) \{.*?\n\}\n", JS, re.S | re.M).group(0)
    assert "if (view === 'sky') {" in render and "_renderSky(body, resourceMap" in render
    assert "_applyFocus" not in JS                                           # OCT1: no tiles' focus left to take off
    sky = re.search(r"^function _renderSky\(.*?\n\}\n", JS, re.S | re.M).group(0)
    assert "if (!body.querySelector('#sky-wrap'))" in sky                    # the SVG kept: its motion never restarts
    assert "InfraSkyDraw.mount(document.getElementById('sky-slot'), _skyModelLast, _skyPanel, _skyPlaceCard);" in sky
    assert "if (r) return _unfolded(r, _skyCtx);                       // SKY10: the tile is the card, no head of its own" in JS                    # the panel: the tile itself, unfolded
    assert HTML.index('<script src="/static/infra_sky.js"></script>') < HTML.index('<script src="/static/glorfindel.js"></script>')
    assert HTML.index('<script src="/static/infra_sky_draw.js"></script>') < HTML.index('<script src="/static/glorfindel.js"></script>')


# ── The panel (glorfindel.js `_skyPanel`), on a panel of our own ───────────────────────────────────────────────
_PANEL = r"""
let writes = 0, html = '', active = null, focus = null, emptied = 0, placed = 0, tileText = 'OOR tile';
const tile = { removed: [], querySelectorAll: () => ['doSnapshot', 'judgeIn', 'skipIn', 'confirmRelease'].map(a => ({   // JUG6: a card's answers, never a write
  getAttribute: k => (k === 'data-on-click' ? a : null), remove() { tile.removed.push(a); } })) };
const box = { childElementCount: 0, scrollTop: 0, hidden: true, style: {},
  replaceChildren() { emptied++; html = ''; this.childElementCount = 0; },
  set innerHTML(v) { writes++; html = v; this.childElementCount = 1; }, get innerHTML() { return html; },
  contains: e => !!e && e.inside === true, querySelector: () => null,
  querySelectorAll: sel => (sel === '.node-asset.oor' && html.includes('OOR') ? [tile] : []) };
const doc = { getElementById: id => (id === 'sky-panel' ? box : null), get activeElement() { return active; } };
let hover = null;
const InfraSkyDraw = { focus: () => focus || hover, pinned: () => focus, focusOn() {} };   // SKY4: the card is the pin's
let _skyModelLast = { tiles: [], lanes: [], backends: { d: [], p: [], r: [] } }, _skyRest = '<div>modules</div>', _skyCtx = {};
const _currentVmNames = ['k'], _tiles = new Map([['k', { key: 'k', vm_name: 'dev' }]]);
const _unfolded = () => `<div class="node-asset oor">${tileText}</div>`;
const _applyReadOnlyGuards = () => {}, _skyPlaceCard = () => { placed++; };
const _writesBlocked = () => '', _isOor = r => false;   // the guards still: this test is the text's
const run = (function (document) { PANEL_FNS; return _skyPanel; })(doc);
const out = {};
run(); run(); out.rest = [writes, box.hidden];                    // at rest: closed, nothing written
hover = { a: 'k' }; run(); out.hover = [writes, box.hidden]; hover = null;   // a hover only lights: still closed
focus = { a: 'k' }; run(); run(); out.tile = writes; out.open = !box.hidden; out.dropped = tile.removed.slice().sort();
out.closer = html.includes("data-on-click=\"skyUnpin\""); out.placed = placed;
active = { inside: true, tagName: 'SELECT' }; tileText = 'OOR tile, changed'; run(); out.in_field = writes;   // in a field: never rewritten
active = null; focus = null; run(); out.closed = [writes, box.hidden, emptied];   // unpinned: closed, emptied, nothing written
emit(JSON.stringify(out));
"""


def test_the_panel_is_written_only_when_it_changes_never_under_a_field_and_out_of_reach_writes_nothing():
    fns = js_engine.take(JS, "_attr", "_on", "_WRITE_HANDLERS", "_OOR_DROPS", "_dropWrites", "_skyFocusSig", "_SKY_CARD_X",
                         "_skyCardName", "_faultSeen", "_glorfindelFaults", "_faultBlock", "_skyPanelHtml", "_skyPanel")
    got = json.loads(js_engine.run(SKY + _PANEL.replace("PANEL_FNS", "let _skyPanelLast = '', _skyGuardLast = '', _moduleBlocks = {}, _skyCardOf = null;\nlet _cfgData = null, _auditStale = null, _auditData = null;   // GRD2: no fault\nlet _skyPinWas = 'null', _skyCardFull = false, _skyAuto = null;\nconst _skyBubble = () => {}, _skyFull = () => false;\nconst _sheetShow = () => {}, _isPhone = () => false;\n" + fns)))
    assert got["rest"] == [0, True]                                     # SKY4: closed at rest, nothing written
    assert got["hover"] == [0, True]                                    # a hover opens nothing
    assert got["tile"] == 1 and got["open"] is True and got["dropped"] == ["confirmRelease", "doSnapshot"]   # the verdict stays
    assert got["closer"] is True and got["placed"] == 1                 # its ✕; placed beside what was clicked
    assert got["in_field"] == 1
    assert got["closed"] == [1, True, 1]



# ── Its guards: read-only, out of reach — rewritten when they change, even under a field ─────────────────────
_GUARDS = r"""
let writes = 0, html = '', active = null, focus = null, BLOCK = '', OOR = false, focused = '', restore = [];
const mk = (tile, name) => ({ tagName: 'BUTTON', id: '', inside: true,
  getAttribute: k => (k === 'data-on-click' ? 'confirmRelease' : k === 'data-click-args' ? '["web-1"]' : null),
  closest: s => ({ id: 'asset-' + tile }), focus() { focused = name; } });
const box = { childElementCount: 0, scrollTop: 0, hidden: true, style: {}, replaceChildren() {},
  set innerHTML(v) { writes++; html = v; this.childElementCount = 1; }, get innerHTML() { return html; },
  contains: e => !!e && e.inside === true, querySelector: () => null,
  querySelectorAll: sel => (sel.startsWith('button') ? restore : []) };
const doc = { getElementById: id => (id === 'sky-panel' ? box : null), get activeElement() { return active; } };
const InfraSkyDraw = { focus: () => focus, pinned: () => focus, focusOn() {} };
const _skyPlaceCard = () => {};
focus = { m: 'judge' };                 // pinned on no module (the page's <body> data-m, SKY3): the modules, never a crash
let _skyModelLast = { tiles: [], lanes: [], backends: { d: [], p: [], r: [] } }, _skyRest = '<div>modules</div>', _skyCtx = {};
const _currentVmNames = ['k'], _tiles = new Map([['k', { key: 'k' }]]);
const _unfolded = () => '<div class="node-asset">tile</div>';
const _applyReadOnlyGuards = () => {}, _writesBlocked = () => BLOCK, _isOor = () => OOR;
const run = (function (document) { PANEL_FNS; return _skyPanel; })(doc);
const out = {};
run(); out.first = writes;
BLOCK = 'Read-only'; run(); out.blocked = writes;                      // the same text, a guard raised: rewritten
BLOCK = "the watch's status of the queue is 12 s old"; run();
BLOCK = "the watch's status of the queue is 17 s old"; run(); out.reworded = writes;   // still blocked, other words: never
BLOCK = ''; run(); out.lifted = writes;                                 // and lifted: rewritten again
focus = { a: 'k' }; run(); const w = writes;
active = { tagName: 'SELECT', inside: true, id: '', getAttribute: () => null, closest: () => null };
run(); out.field_same = writes - w;                                     // under a field, nothing changed: figé
OOR = true; run(); out.field_oor = writes - w;                          // its tile out of reach: rewritten all the same
OOR = false; active = mk('A', 'a1'); restore = [mk('B', 'b'), mk('A', 'a2')]; BLOCK = 'x'; run(); out.refocus = focused;
emit(JSON.stringify(out));
"""


def test_the_panel_follows_its_guards_even_under_a_field_and_gives_the_focus_back_in_its_own_tile():
    fns = js_engine.take(JS, "_attr", "_on", "_WRITE_HANDLERS", "_OOR_DROPS", "_dropWrites", "_skyFocusSig", "_SKY_CARD_X",
                         "_skyCardName", "_faultSeen", "_glorfindelFaults", "_faultBlock", "_skyPanelHtml", "_skyPanel")
    got = json.loads(js_engine.run(SKY + _GUARDS.replace("PANEL_FNS", "let _skyPanelLast = '', _skyGuardLast = '', _moduleBlocks = {}, _skyCardOf = null;\nlet _cfgData = null, _auditStale = null, _auditData = null;   // GRD2: no fault\nlet _skyPinWas = 'null', _skyCardFull = false, _skyAuto = null;\nconst _skyBubble = () => {}, _skyFull = () => false;\nconst _sheetShow = () => {}, _isPhone = () => false;\n" + fns)))
    assert got["first"] == 1 and got["blocked"] == 2 and got["lifted"] == 3
    assert got["reworded"] == 2                      # a stale queue's age, new at each refresh: no rewrite
    assert got["field_same"] == 0 and got["field_oor"] == 1
    assert got["refocus"] == "a2"                                       # the Release of its own tile, not a namesake's
