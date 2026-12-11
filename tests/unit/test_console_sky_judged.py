"""SKY12 (#1456; Jonathan 02/12, on a mockup, the three answers recommended): what the watch's band says, where a
dedicated directory's cards go, and one meaning of « to judge » everywhere.

On the bench (01/12), the band said « ⚠ 1 card of the watch » while To judge showed two cards of the rule
`entra-credential-added-dir-tenant`: two lists with nothing in common — the band counts the watch's own cards (no
resource: a table gone silent, the model breaker), never a decision; an identity card carries an `entra:…` id.

- The band names the watch's cards, never only counts them (« ⚠ the watch: logs silent »), in the sky and on the
  GLORFINDEL node: a count beside To judge read as one to compare with it.
- An identity card of a rule that reads a dedicated backend (TEN3: another tenant's directory, `dir_tenant`) is on a
  tile of its own, « Entra ID — dir_tenant », drawn from that backend; the watch's « Entra ID — identities » says its
  own directory only.
- A card acknowledged without a verdict still waits for one: To judge keeps it, and so does the sky — its tile stays,
  blue (« a verdict waits »), never to approve, until its verdict.

Run as it is (glorfindel.js, infra_sky.js, infra_sky_draw.js), in Node or a headless Chromium (tests/unit/js_engine.py),
on neighbours of the test's.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.unit import js_engine
from tests.unit import test_console_sky_sheet as sheet
from tests.unit import test_console_tile_ids as tids
from tests.unit import test_console_watched_tiles as wtiles

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
DRAW = (STATIC / "infra_sky_draw.js").read_text(encoding="utf-8")
GROUPS = (STATIC / "infra_groups.js").read_text(encoding="utf-8")


def _body(head: str) -> str:
    return JS.split(head, 1)[1].split("\n}\n", 1)[0]


# ── The band of the watch ─────────────────────────────────────────────────────────────────────────────────────────
_BAND = r"""
let _state = { escalations: [] };
const escTitle = e => e.t;
const _on = () => '', _attr = x => String(x);
const Console = { hms: () => '10:00:00' };
const watch = (t, type = 'logs_silent') => ({ resource_id: '', t, escalation_type: type, first_seen: '2026-12-01T10:00:00Z' });
const out = {};
out.names = _watchNames([watch('Logs silent — a table the rules read receives nothing'), watch('Logs silent — a table the rules read receives nothing'),
                         watch('Action breaker tripped (the disruptive autonomy suspended)'), watch('')]);
_state.escalations = [watch('Logs silent — x'), { resource_id: '/subscriptions/s/rg/vm', t: 'not the watch\'s' }];
out.band = (/<b>([^<]*)<\/b>/.exec(_watchBand()) || [])[1];
_state.escalations = [watch('Model breaker tripped — y', 'model_budget_tripped'), watch('Logs silent — x')];
out.breaker = (/<b>([^<]*)<\/b>/.exec(_watchBand()) || [])[1];
emit(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def band() -> dict:
    fns = js_engine.take(JS, "_isWatchCard", "_watchCards", "_watchNameList", "_watchNames", "_storeRefused", "_watchBand")
    return json.loads(js_engine.run(fns + _BAND))


def test_the_band_names_the_watch_s_cards_each_once(band):
    """The same ones once with ×N; by their title's head; a card without a title by its type."""
    assert band["names"] == "logs silent ×2 · action breaker tripped · logs_silent"


def test_the_glorfindel_node_names_them_too_the_breaker_first(band):
    """M9107: on the GLORFINDEL node, « the watch: logs silent », never « 1 card of the watch »."""
    assert band["band"] == "the watch: logs silent"
    assert band["breaker"] == "MODEL BREAKER ×1 · the watch: logs silent"


def test_the_sky_s_model_carries_the_names():
    """M9105: the model the sky draws carries the names, the page's own (the band of the GLORFINDEL node's words)."""
    sky = _body("function _renderSky(")
    assert "watchSaid: _watchNames(_watchCards())" in sky


_DRAW = r"""
function El(tag) { this.tagName = tag; this.attrs = {}; this.children = []; this.parentNode = null; this.style = {}; this.dataset = {}; this.textContent = ''; }
El.prototype.setAttribute = function (k, v) { v = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5)] = v; else this.attrs[k] = v; };
El.prototype.getAttribute = function (k) { const v = k.startsWith('data-') ? this.dataset[k.slice(5)] : this.attrs[k]; return v === undefined ? null : v; };
El.prototype.appendChild = function (c) { c.parentNode = this; this.children.push(c); return c; };
El.prototype.remove = function () { const p = this.parentNode; if (p) { p.children = p.children.filter(x => x !== this); this.parentNode = null; } };
El.prototype.replaceChildren = function () { this.children = []; };
El.prototype.addEventListener = function () {};
El.prototype.getBoundingClientRect = function () { return { left: 0, top: 0, width: 0, height: 0 }; };
El.prototype.all = function () { return this.children.flatMap(c => [c, ...c.all()]); };
El.prototype.querySelectorAll = function (sel) { const m = /^\[([\w-]+)\]$/.exec(sel); return this.all().filter(e => e.getAttribute(m[1]) !== null); };
El.prototype.querySelector = function (sel) { return this.querySelectorAll(sel)[0] || null; };
Object.defineProperty(El.prototype, 'isConnected', { get() { return true; } });
(function (document, getComputedStyle, requestAnimationFrame) {
  SKY_SRC
  const said = watchSaid => { DRAW_SRC
    const slot = new El('div');
    InfraSkyDraw.mount(slot, { mode: 'none', tiles: [], lanes: null, sectors: {}, watch: 2, watchSaid, reduced: true, heartOf: () => null,
                              backends: { d: [], p: [], r: [] } });
    return slot.children[0].all().filter(e => e.tagName === 'text' && e.textContent.startsWith('⚠ ')).map(e => e.textContent); };
  emit(JSON.stringify({ named: said('logs silent · model breaker tripped'), counted: said('') }));
})({ createElementNS: (ns, tag) => new El(tag), documentElement: new El('html') }, () => ({ getPropertyValue: n => n.slice(2) }), () => 1);
"""


def test_the_sky_s_band_says_the_names_above_the_ring():
    """M9104 (Jonathan 02/12, « il les nomme »): never a count to compare with To judge; without names, the count."""
    got = json.loads(js_engine.run(_DRAW.replace("SKY_SRC", SKY).replace("DRAW_SRC", DRAW)))
    assert got["named"] == ["⚠ the watch: logs silent · model breaker tripped"]
    assert got["counted"] == ["⚠ 2 cards of the watch"]


# ── A dedicated directory's tile ──────────────────────────────────────────────────────────────────────────────────
_DIR = r"""
let _cfgData = { detection: { rules: [
    { name: 'entra-own', source: 'azure_entra', enabled: true, monitoring_backend_name: 'law' },
    { name: 'entra-credential-added-dir-tenant', source: 'azure_entra', enabled: true, monitoring_backend_name: 'dir_tenant' },
    { name: 'entra-loose', source: 'azure_entra', enabled: true, monitoring_backend_name: 'law-x' } ] },
  monitoring_backends: [{ name: 'law', dedicated: false }, { name: 'dir_tenant', dedicated: true }, { name: 'law-x', dedicated: 'true' }] };
let _tiles = new Map(), _state = { handled: [] }, _nsgGlowCache = [];
const ident = (id, rule) => ({ id, resource_id: 'entra:serviceprincipal:' + id, action: '', escalation_type: 'identity_change', rule_name: rule,
                               target: { kind: 'identity', identity_type: 'ServicePrincipal', name: id, id: 'entra:serviceprincipal:' + id } });
const escs = [ident('own-1', 'entra-own'), ident('dir-1', 'entra-credential-added-dir-tenant'), ident('dir-2', 'entra-credential-added-dir-tenant'),
              ident('loose-1', 'entra-loose'), ident('none-1', '')];
const map = _tileMap([], [], [], escs, []);
const out = { dedicated: escs.map(e => _dedicatedOf(e)), own: escs.map(e => _ownTile(e)) };
out.tiles = [...map.values()].filter(r => r.kind === 'identity').map(r => [r.key, r.label, r.backend || '', escs.filter(e => _onTile(e, r)).map(e => e.id)]);
emit(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def directory() -> dict:
    return json.loads(js_engine.run(js_engine.take(JS, *tids._TAKEN) + _DIR))


def test_a_card_of_a_dedicated_backend_s_rule_is_of_that_directory(directory):
    """M9108: only a backend the config says dedicated — never one merely bound, nor one said so loosely."""
    assert directory["dedicated"] == ["", "dir_tenant", "dir_tenant", "", ""]
    assert directory["own"] == ["entra:identities", "entra:dir_tenant", "entra:dir_tenant", "entra:identities", "entra:identities"]


def test_a_dedicated_directory_has_a_tile_of_its_own_the_watch_s_its_own_cards(directory):
    """M9109, M9110 (Jonathan 02/12, « une tuile à elles »): the watch's tile never holds the other directory's cards,
    nor the other's the watch's; the dedicated one named by its backend, never the watch's health."""
    tiles = {k: (label, backend, cards) for k, label, backend, cards in directory["tiles"]}
    assert tiles["entra:dir_tenant"] == ("Entra ID — dir_tenant", "dir_tenant", ["dir-1", "dir-2"])
    assert tiles["entra:identities"] == ("Entra ID — identities", "", ["own-1", "loose-1", "none-1"])


_PLAN_FIRST = r"""
let _cfgData = { detection: { rules: [
    { name: 'entra-credential-added-dir-tenant', source: 'azure_entra', enabled: true, monitoring_backend_name: 'dir_tenant' } ] },
  monitoring_backends: [{ name: 'dir_tenant', dedicated: true }] };
const card = (rule, plan) => ({ rule_name: rule, ...(plan === undefined ? {} : { identity_plan: plan }),
  target: { kind: 'identity', identity_type: 'user', name: 'u1', id: 'entra:user:u1' } });
const say = e => [_dedicatedOf(e), _ownTile(e)];
const loaded = {
  unknown: say(card('entra-new', { tenant: 'dir_tenant' })),                         // its rule not in the config
  watch: say(card('entra-credential-added-dir-tenant', { tenant: '' })),             // the plan says the watch's
  old: say(card('entra-credential-added-dir-tenant', { verb: 'disable' })),          // before IR1ca: its rule's
  odd: say(card('entra-credential-added-dir-tenant', { tenant: null })),             // not a name: its rule's
  none: say(card('entra-credential-added-dir-tenant')) };
_cfgData = { detection: { rules: [] }, monitoring_backends: [{ name: ' DIR_Tenant', dedicated: true }] };
const cased = say(card('entra-new', { tenant: 'dir_tenant' }));                     // the config's own name
_cfgData = null;                                                                     // before /api/config
emit(JSON.stringify({ loaded, cased, early: say(card('entra-credential-added-dir-tenant', { tenant: 'dir_tenant' })),
  earlyOld: say(card('entra-credential-added-dir-tenant', {})) }));
"""


def test_a_card_s_plan_says_its_directory_first():
    """SKY17 (#1857): the plan's tenant (IR1ca, the dedicated backend it was read in, "" the watch's) says the card's
    directory — whatever its rule says, before the config is loaded; its rule's backend only for a plan without one."""
    got = json.loads(js_engine.run(js_engine.take(JS, *tids._TAKEN) + _PLAN_FIRST))
    assert got["loaded"] == {"unknown": ["dir_tenant", "entra:dir_tenant"], "watch": ["", "entra:identities"],
                             "old": ["dir_tenant", "entra:dir_tenant"], "odd": ["dir_tenant", "entra:dir_tenant"],
                             "none": ["dir_tenant", "entra:dir_tenant"]}
    # The plan says it in lower case: named as the config writes it, its tile's line to its satellite (nb-<name>).
    assert got["cased"] == [" DIR_Tenant", "entra: DIR_Tenant"]
    assert got["early"] == ["dir_tenant", "entra:dir_tenant"]       # its tile from the first draw
    assert got["earlyOld"] == ["", "entra:identities"]              # nothing to read yet: the watch's, as before


_WATCH_TILE = r"""
const Console = { watchStatus: () => ({ status: 'running' }) };      // a watch before LOGF1: its rules say its health
const own = { name: 'entra-own', source: 'azure_entra', enabled: true, monitoring_backend_name: 'law' };
const ded = { name: 'entra-credential-added-dir-tenant', source: 'azure_entra', enabled: true, monitoring_backend_name: 'dir_tenant',
              last_error: 'poll_error: no delegation on the dedicated workspace' };
const backends = [{ name: 'law', dedicated: false }, { name: 'dir_tenant', dedicated: true }];
let _cfgData = { detection: { rules: [own, ded] }, monitoring_backends: backends, azure: { tenant_id: 'abcd…1234' } };
const h = _watchedHealth('identity'), block = _watchedBlock('identity', h);
const both = { rules: _watchedRules('identity').map(r => r.name), state: h.state, block };
_cfgData = { detection: { rules: [ded] }, monitoring_backends: backends };
const alone = _isWatched('identity');
_cfgData = { detection: { rules: [ded] }, monitoring_backends: [{ name: 'dir_tenant' }] };   // a config before SKY12
emit(JSON.stringify({ both, alone, before: _isWatched('identity') }));
"""


def test_the_watch_s_tile_never_says_a_dedicated_directory_s_rules():
    """M9136 (the relecture of Driver): the dedicated directory's poll in error never turns « Entra ID — identities »
    red, nor lists its workspace and its rule there; the dedicated rule alone never makes the watch's tile be."""
    got = json.loads(js_engine.run(js_engine.take(JS, *wtiles._TAKEN) + _WATCH_TILE))
    assert got["both"]["rules"] == ["entra-own"]
    assert got["both"]["state"] == "ok"
    assert "dir_tenant" not in got["both"]["block"] and "entra-credential-added-dir-tenant" not in got["both"]["block"]
    assert got["alone"] is False
    assert got["before"] is True              # a backend not said dedicated: as before, the watch's


_LAW = r"""
let _groupBy = 'rg', _tableSums = [];
const _watchSub = () => '00000000…0000';
const Console = { watchStatus: () => ({ subscriptions: { names: {} } }), watchSaid: () => ({}) };
const _state = { discovered_assets: [] };
let _auditStale = null, _auditData = null, _skyCtx = null, _toJudge = [];
const _cfgData = { monitoring_backends: [{ name: 'law-prod', reachable: true }, { name: 'dir_tenant', reachable: true, dedicated: true }], assets: [] };
const _nsgItems = { nsgs: [] }, _backupItems = null;
const _isOor = () => false, _vmProtected = () => null, _watchCards = () => [], _tileHealth = () => null;
const TILES = [{ key: 'entra:identities', resource_id: 'entra:identities', vm_name: 'entra:identities', kind: 'identity', label: 'Entra ID — identities' },
               { key: 'entra:dir_tenant', resource_id: 'entra:dir_tenant', vm_name: 'entra:dir_tenant', kind: 'identity', label: 'Entra ID — dir_tenant', backend: 'dir_tenant' }];
const m = (function (window) { FNS; return _skyModel(TILES); })({ matchMedia: () => ({ matches: true }) });
emit(JSON.stringify(m.tiles.map(t => [t.name, t.law, t.tenant])));
"""


def test_a_dedicated_directory_s_tile_is_drawn_from_its_backend():
    """M9111: its line from dir_tenant, never from the watch's workspace; both in the tenant's sector."""
    fns = js_engine.take(JS, "_fullId", "_sameAsset", "_vaultUnread", "_faultSeen", "_glorfindelFaults", "_skyModel")
    got = json.loads(js_engine.run(GROUPS + SKY + _LAW.replace("FNS", fns)))
    assert got == [["Entra ID — identities", "nb-law-prod", True], ["Entra ID — dir_tenant", "nb-dir_tenant", True]]


# ── To judge, one meaning ─────────────────────────────────────────────────────────────────────────────────────────
_SUM = r"""
const _isOor = () => false, _vmProtected = () => true;
const _cfgData = { assets: [] };
const _onTile = (e, r) => e.resource_id === r.resource_id;
const _isHeld = e => e.escalation_type === 'mode_hold';                  // held: an action to approve
const card = (id, rid, type, action = '') => ({ id, resource_id: rid, escalation_type: type, action, status: 'pending' });
const VM = '/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-1', GRP = '/subscriptions/s/resourceGroups/rg';
const vm = { key: VM.toLowerCase(), resource_id: VM, vm_name: 'vm-1', states: [] };
const grp = { key: 'group:' + GRP.toLowerCase(), resource_id: GRP, vm_name: 'group:' + GRP.toLowerCase(), kind: 'resource_group', states: [] };
const sum = (r, pending, judged) => { const s = _tileSummary(r, { vmEscs: pending, detEscs: [], restoreByVm: {}, judged }); return { d: s.d, a: s.a, w: s.w }; };
emit(JSON.stringify({
  // The group's only card acknowledged, no verdict yet: it still waits for one.
  group_acked: sum(grp, [], [card('g1', GRP, 'control_plane_change')]),
  group_none: sum(grp, [], []),
  // A VM's isolation to approve, acknowledged: no longer to approve — a verdict waits, blue.
  vm_acked_hold: sum(vm, [], [card('v1', VM, 'mode_hold', 'isolate_vm')]),
  vm_pending_hold: sum(vm, [card('v1', VM, 'mode_hold', 'isolate_vm')], []),
  // Pending and acknowledged on one tile: both said.
  vm_both: sum(vm, [card('v2', VM, 'mode_hold', 'isolate_vm')], [card('v3', VM, 'control_plane_change')]),
  // A block done alone, its check held — to judge after the fact: no line waiting, acknowledged or not.
  vm_done_acked: sum(vm, [], [card('v4', VM, 'autonomous_action', 'block_suspicious_ip')]),
  vm_done_pending: sum(vm, [card('v4', VM, 'autonomous_action', 'block_suspicious_ip')], []),
}));
"""


@pytest.fixture(scope="module")
def judged() -> dict:
    fns = js_engine.take(JS, "_NOT_DECISIONS", "_DETECTION_ONLY", "_isExecuted", "_waitKind", "_fullId", "_sameAsset", "_tileSummary")
    return json.loads(js_engine.run(fns + _SUM))


def test_a_card_acknowledged_without_a_verdict_keeps_its_tile_to_judge(judged):
    """M9112 (Jonathan 02/12, « jusqu'à son verdict »): its tile says « to judge » until the verdict."""
    assert judged["group_acked"]["d"] == "judge"
    assert judged["group_none"]["d"] == "watched"


def test_an_acknowledged_card_waits_for_a_verdict_only_blue_never_to_approve(judged):
    """M9106: what waits on it is a verdict — the legend's blue —, never an approval: its Ack closed that."""
    assert judged["vm_acked_hold"] == {"d": "judge", "a": False, "w": ["detect"]}
    assert judged["vm_pending_hold"]["a"] is True and judged["vm_pending_hold"]["w"] == ["isolate"]
    assert judged["vm_both"] == {"d": "judge", "a": True, "w": ["isolate", "detect"]}
    # M9137 (the relecture): a card done alone draws no line, acknowledged as pending.
    assert judged["vm_done_acked"] == judged["vm_done_pending"] == {"d": "judge", "a": False, "w": []}


def test_the_page_gives_the_cards_to_judge_their_tiles_and_their_summaries():
    """M9113: the cards To judge keeps that are no longer pending make their tiles (a group's, an identity's) and are
    counted on them — the same list, To judge's own. The relecture: a card To judge has before the state does (two
    readings, 30 s and 5 s apart) is pending, never drawn as acknowledged."""
    harness = sheet._REFOCUS.replace(
        "let _configMode = false, _cfgData = {}, _state = { resources: [], escalations: [], restores: [], discovered_assets: [] };",
        "let _configMode = false, _cfgData = {}, _state = { resources: [], escalations: [{ id: 'p1', resource_id: 'r', action: '' }], restores: [], discovered_assets: [] };"
    ).replace("_toJudge = [];", "_toJudge = [{ id: 'p1', status: 'pending' }, { id: 'a1', status: 'resolved' }, { id: 'n1', status: 'pending' }, { id: 'x1' }];"
    ).replace("const _tileMap = () => new Map(),", "const seen = {}; const _tileMap = (k, r, d, escs) => { seen.tiles = escs.map(e => e.id); return new Map(); },"
    ).replace("const _settleTable = () => {},", "const _settleTable = (t, ctx) => { seen.judged = ctx.judged.map(e => e.id); },"
    ).replace("emit(JSON.stringify({ table, sky }));", "emit(JSON.stringify(seen));")
    got = json.loads(js_engine.run(harness.replace("RENDER", js_engine.take(JS, "renderInfra"))))
    assert got == {"tiles": ["p1", "a1"], "judged": ["a1"]}


def test_the_config_says_which_backend_is_dedicated(monkeypatch):
    """The page tells a dedicated directory's cards by their rule's backend, which the config says dedicated (TEN3's
    reserved name) — never by a name the page would guess."""
    import asyncio

    from eregion_console import api
    from glorfindel import config as gcfg
    parsed = gcfg._parse_config({"monitoring_backends": [
        {"name": "law-watch", "type": "azure_monitor", "workspace_id": "ws-watch"},
        {"name": "dir_tenant", "type": "azure_monitor", "workspace_id": "ws-dedicated"}]})
    monkeypatch.setattr(gcfg, "load_glorfindel_config", lambda *a, **k: parsed)
    got = {b["name"]: b["dedicated"] for b in asyncio.run(api.config())["monitoring_backends"]}
    assert got == {"law-watch": False, "dir_tenant": True}
