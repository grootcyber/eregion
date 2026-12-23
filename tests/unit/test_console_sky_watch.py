"""SKY16 (#1854; Jonathan 07/12, « le libellé et le cœur »): the watch's cards, from the sky.

- The watch's words over the centre (« ⚠ the watch: logs silent », SKY12) are a button: a click, Enter or Space opens
  the watch's cards (the page's « The watch », MBV1) — never a pin, the focus kept; without a card, neither a word nor
  a target the keyboard reaches. A satellite's words keep clear of them (SKY17's way: they are one more box).
- The centre's card (GLORFINDEL) lists the watch's cards under its faults, each named, and one way to them; counted
  apart, never among the faults « to look at ».
- A tile the watch watches (Entra ID, the control plane) says its health in the sky as its dot does in the table
  (IDT1): its core grey its logs silent, red a read in error — before, the sky drew it green, its bubble saying
  « nothing waits here » while the watch's card said a table of Entra ID silent (the page's, never the watch's: the
  sky never read the tile's health). Its bubble names the table.

Run as it is (glorfindel.js, infra_sky.js, infra_sky_draw.js) on DOMs of the test's (tests/unit/js_engine.py). No
browser, no network, no Azure, no model.
"""
from __future__ import annotations

import html as _html
import json
import re
from pathlib import Path

import pytest

from tests.unit import js_engine
from tests.unit import test_console_sky_health as health
from tests.unit import test_console_sky_labels as labels
from tests.unit import test_console_watched_tiles as wtiles

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
DRAW = (STATIC / "infra_sky_draw.js").read_text(encoding="utf-8")
GROUPS = (STATIC / "infra_groups.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")


# ── The watch's words, a button ───────────────────────────────────────────────────────────────────────────────────
_BUTTON = health._DOM + r"""
(function (document, getComputedStyle, requestAnimationFrame) {
  SKY_SRC
  DRAW_SRC
  const slot = new El('div'); root.appendChild(slot);
  const told = [], opened = [];
  const T = (key, s, more = {}) => ({ key, name: key, own: '', sub: 's', tenant: false, out: false, law: '', nsg: '', vault: '', s, ...more });
  const tiles = [T('vm-a', {}), T('entra:identities', { d: 'watched' }, { own: 'identity', health: 'silent' }),
                 T('plane:control', { d: 'watched' }, { own: 'control_plane', health: 'error' }),
                 T('vm-red', { p: 'isolated' }, { health: 'silent' }), T('vm-out', {}, { out: true })];
  const model = (watch, said, open) => ({ mode: 'none', tiles, lanes: null, sectors: {}, backends: { d: [], p: [], r: [] }, reduced: true,
    heartOf: () => ({ tone: 'green', short: '4s ago', beat: '' }), faults: [], watch, watchSaid: said, ...(open ? { watchOpen: open } : {}) });
  const open = () => opened.push(1);
  InfraSkyDraw.mount(slot, model(2, 'logs silent ×2', open), f => told.push(f));
  const svg = slot.children[0];
  const label = svg.all().find(e => e.getAttribute('data-w') !== null);
  const star = k => svg.all().find(e => e.getAttribute('data-a') === k);
  const looks = () => ({ text: label.textContent, tabindex: label.getAttribute('tabindex'), role: label.getAttribute('role'),
                         aria: label.getAttribute('aria-label') });
  const click = e => svg.on.click[0]({ target: e });
  let prevented = 0;
  const key = (e, k) => svg.on.keydown[0]({ key: k, target: e, preventDefault: () => { prevented++; } });
  const out = { said: looks() };
  out.cores = Object.fromEntries(tiles.map(t => [t.key, star(t.key).querySelector('[data-core]').getAttribute('fill')]));
  click(star('vm-a').children[0]); const pinned = InfraSkyDraw.pinned(), toldN = told.length;
  click(label); out.click = [opened.length, InfraSkyDraw.pinned(), told.length - toldN];
  key(label, 'Enter'); key(label, ' '); out.keys = [opened.length, prevented, InfraSkyDraw.pinned()];
  key(label, 'a'); out.other_key = opened.length;
  out.pinned = pinned;
  InfraSkyDraw.mount(slot, model(0, '', open));                                     // no card: nothing to reach
  out.none = looks(); click(label); key(label, 'Enter'); out.none_open = [opened.length, prevented];
  InfraSkyDraw.mount(slot, model(1, '', open));                                     // a card without a name yet: counted
  out.counted = looks();
  InfraSkyDraw.mount(slot, model(1, 'logs silent', null));                          // a page without the way: nothing thrown
  click(label); out.no_way = opened.length;
  emit(JSON.stringify(out));
})(fakeDoc, styleOf, () => 1);
"""


@pytest.fixture(scope="module")
def button() -> dict:
    return json.loads(js_engine.run(_BUTTON.replace("SKY_SRC", SKY).replace("DRAW_SRC", DRAW)))


def test_the_watch_s_words_are_a_button_that_names_them(button):
    assert button["said"] == {"text": "⚠ the watch: logs silent ×2", "tabindex": "0", "role": "button",
                              "aria": "the watch: logs silent ×2: open the watch's cards"}
    assert button["counted"] == {"text": "⚠ 1 card of the watch", "tabindex": "0", "role": "button",
                                 "aria": "1 card of the watch: open the watch's cards"}


def test_a_click_enter_or_space_opens_the_watch_s_cards_never_a_pin(button):
    assert button["pinned"] == {"a": "vm-a"}                                    # a star pinned first
    assert button["click"] == [1, {"a": "vm-a"}, 0]                            # opened; the pin kept, no focus told
    assert button["keys"] == [3, 2, {"a": "vm-a"}]                             # Enter and Space, the page's scroll held
    assert button["other_key"] == 3


def test_without_a_card_neither_a_word_nor_a_target(button):
    assert button["none"] == {"text": "", "tabindex": "-1", "role": "presentation", "aria": ""}
    assert button["none_open"] == [3, 2]                                        # a click, Enter: nothing opened
    assert button["no_way"] == 3                                                # a model without watchOpen: nothing thrown


def test_a_watched_tile_s_core_says_its_health_first(button):
    """IDT1's dot, in the sky: grey its logs silent, red a read in error — before its cards' tone."""
    assert button["cores"] == {"vm-a": "green", "entra:identities": "dim", "plane:control": "red",
                               "vm-red": "dim", "vm-out": "dim"}


# ── A satellite's words keep clear of the watch's ─────────────────────────────────────────────────────────────────
_SAID = "logs silent · model breaker tripped · logs silent ×2"
_SCENE = labels._MEASURING + r"""
(function (document, getComputedStyle, requestAnimationFrame) {
  SKY_SRC
  DRAW_SRC
  const slot = new El('div'); root.appendChild(slot);
  const T = key => ({ key, name: key, own: '', sub: 's', tenant: false, out: false, law: 'nb-law0', nsg: 'nsg:web', vault: 'nb-rsv',
                      s: { d: 'watched', p: 'ready', a: false, r: 'protected', w: [] } });
  // Six workspaces on DETECT, the watch's words long: the arc's satellites reach up to the words over the centre.
  InfraSkyDraw.mount(slot, { mode: 'none', tiles: Array.from({ length: 4 }, (_, i) => T('vm-' + i)), lanes: null, sectors: {}, watch: 4,
    watchSaid: __SAID__, reduced: true, heartOf: () => null, watchOpen: () => {}, backends: {
      d: Array.from({ length: 6 }, (_, i) => ({ id: 'nb-law' + i, name: 'workspace-' + i, sub: '3 watched' })),
      p: [{ id: 'nsg:web', name: 'nsg-web', sub: '' }], r: [{ id: 'nb-rsv', name: 'rsv', sub: '' }] } });
  const svg = slot.children[0];
  const box = e => e.getBoundingClientRect(), touch = (a, b) => a.left < b.right + 3 && b.left < a.right + 3 && a.top < b.bottom + 1 && b.top < a.bottom + 1;
  const watch = svg.all().find(e => e.dataset.w);
  const clear = [...svg.all().filter(e => e.dataset.s).flatMap(g => g.children.filter(x => x.tagName === 'text' && x.textContent)),
                 ...svg.all().filter(e => e.dataset.a), ...svg.all().filter(e => e.dataset.ring)].map(box).filter(r => r.width);
  const words = svg.all().filter(e => e.dataset.b).flatMap(g => g.children.filter(x => x.tagName === 'text' && x.textContent).map(t => [g.dataset.b, t]));
  emit(JSON.stringify({ watch: watch.textContent,
    on_watch: words.filter(([, t]) => touch(box(t), box(watch))).map(([id, t]) => id + ': ' + t.textContent),
    elsewhere: words.filter(([, t]) => clear.some(c => touch(box(t), c))).map(([id, t]) => id + ': ' + t.textContent) }));
})({ createElementNS: (ns, tag) => new El(tag), documentElement: root }, () => ({ getPropertyValue: n => n.slice(2) }), () => 1);
"""


def _scene(draw: str) -> dict:
    src = _SCENE.replace("__SAID__", json.dumps(_SAID))           # first: the sources hold their own words
    return json.loads(js_engine.run(src.replace("SKY_SRC", SKY).replace("DRAW_SRC", draw)))


def test_the_scene_touches_the_watch_s_words_as_drawn():
    mounted = "paint(); place(); rings(); keepClear();"       # the mount's draw (SKY25: rings, the sectors' names)
    assert mounted in DRAW                                      # a replace that finds nothing would test nothing
    drawn = _scene(DRAW.replace(mounted, "paint(); place(); rings();"))
    assert drawn["watch"] == "⚠ the watch: " + _SAID
    assert drawn["on_watch"] == ["nb-law0: workspace-0", "nb-law0: 3 watched", "nb-law5: 3 watched"]


def test_a_satellite_s_words_keep_clear_of_the_watch_s():
    kept = _scene(DRAW)
    assert kept["on_watch"] == [] and kept["elsewhere"] == []


# ── The page: a tile's health in the sky, its bubble ──────────────────────────────────────────────────────────────
_BUBBLE = r"""
let _cfgData = null, WS = null;
const Console = { watchStatus: () => WS };
const iso = h => new Date(Date.now() - h * 3600e3).toISOString();
let _skyModelLast = { tiles: [] }, _toJudge = [];
const _skyCtx = { vmEscs: [] }, _onTile = () => false, _groupEscs = es => es.map(e => [e]), _renderEscGroup = () => '';
const ENTRA = { key: 'entra:identities', kind: 'identity', label: 'Entra ID — identities' };
const DIR = { key: 'entra:dir_tenant', kind: 'identity', label: 'Entra ID — dir_tenant', backend: 'dir_tenant' };
const VM = { key: 'vm', vm_name: 'web-1' };
const RULE = { name: 'entra-a', source: 'azure_entra', enabled: true, monitoring_backend_name: 'law' };
const look = (tables, rules) => {
  _cfgData = { detection: { rules: rules || [RULE] }, azure: { tenant_id: 'abcd…1234' } };
  WS = { status: 'running', log_freshness: { read_at: iso(0.01), silent_after_hours: 24, tables } };
  const h = _tileHealth(ENTRA);
  return { state: h && h.state, bubble: _skyBubbleHtml(ENTRA), dir: _tileHealth(DIR), vm: _tileHealth(VM) };
};
emit(JSON.stringify({
  // The bench's (07/12): a table of Entra ID without an equivalent on Graph v1.0, past the watch's threshold.
  silent: look({ AuditLogs: { last: iso(1), error: null }, AADServicePrincipalSignInLogs: { last: iso(30), error: null } }),
  error: look({ AuditLogs: { last: iso(1), error: null } }, [{ ...RULE, last_error: 'HTTP 403 <forbidden>' }]),
  fresh: look({ AuditLogs: { last: iso(1), error: null } }),
  escaped: look({ '<img src=x>': { last: iso(40), error: null, plane: 'identity' } }),
}));
"""


@pytest.fixture(scope="module")
def bubble() -> dict:
    fns = js_engine.take(JS, *wtiles._TAKEN, "_tileHealth", "_on", "_skyBubbleHtml")
    return json.loads(js_engine.run(fns + _BUBBLE))


def _text(markup: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def test_a_silent_table_is_said_in_the_bubble_never_nothing_waits_here(bubble):
    got = bubble["silent"]
    assert got["state"] == "silent"
    assert 'class="sky-bubble-health t-yellow"' in got["bubble"] and "nothing waits here" not in got["bubble"]
    assert "⚠ AADServicePrincipalSignInLogs silent: its last log" in _text(got["bubble"])
    assert got["dir"] is None and got["vm"] is None                  # a dedicated directory's tile, a VM: not the watch's


def test_a_read_in_error_is_red_a_fresh_tile_waits_for_nothing(bubble):
    assert bubble["error"]["state"] == "error" and 'class="sky-bubble-health t-red"' in bubble["error"]["bubble"]
    assert "✗ rule entra-a in error: HTTP 403 <forbidden>" in _text(bubble["error"]["bubble"])
    assert "<forbidden>" not in bubble["error"]["bubble"]
    assert bubble["fresh"]["state"] == "ok"
    assert "sky-bubble-health" not in bubble["fresh"]["bubble"] and "nothing waits here" in bubble["fresh"]["bubble"]


def test_what_comes_from_outside_is_never_written_raw_in_the_bubble(bubble):
    assert "<img" not in bubble["escaped"]["bubble"] and "&lt;img src=x&gt; silent" in bubble["escaped"]["bubble"]


# SKY18 (#1888, the relecture of SKY16): the page's own reading, run — IDT1's `_tileHealth` on the watch's status and
# its rules, through `_skyModel` for the sky and `_renderNsgNode` for the table's dot, one state for both. Before, the
# sky's model ran on a health of the test's and the dot was looked for in the code.
_ONE_STATE = r"""
let _cfgData = null, WS = null;
const iso = h => new Date(Date.now() - h * 3600e3).toISOString();
const Console = { watchStatus: () => WS, watchSaid: () => ({}) };
let _groupBy = 'none', _tableSums = [], _auditStale = null, _auditData = null, _skyCtx = null, _toJudge = [];
const _watchSub = () => '00000000…0000', _state = { discovered_assets: [] };
const _nsgItems = { nsgs: [] }, _backupItems = null;
const _isOor = () => false, _vmProtected = () => null, _watchCards = () => [];
let opened = 0; const openWatchCards = () => { opened++; };
// The table's tile around its dot: folded, no card on it.
const _expandedVms = new Set(), _onTile = () => false, _groupEscs = es => es.map(e => [e]), _renderEscGroup = () => '';
const _oorChip = () => '', _handledLines = () => '';
const BACKENDS = [{ name: 'law', reachable: true }, { name: 'dir_tenant', reachable: true, dedicated: true }];
const RULE = (name, source, more) => ({ name, source, enabled: true, monitoring_backend_name: 'law', ...more });
// A dedicated directory's rule (SKY12): never the watch's, whatever its logs say.
const DIR_RULE = { ...RULE('dir-a', 'azure_entra'), monitoring_backend_name: 'dir_tenant' };
const TILES = [{ key: 'entra:identities', resource_id: 'entra:identities', kind: 'identity', label: 'Entra ID — identities' },
               { key: 'plane:control', resource_id: 'control-plane', kind: 'control_plane', label: 'the control plane' },
               { key: 'entra:dir_tenant', resource_id: 'entra:dir_tenant', kind: 'identity', label: 'Entra ID — dir_tenant',
                 backend: 'dir_tenant' },
               { key: 'vm', resource_id: 'vm', vm_name: 'vm' }];
const dotOf = html => (/<span style="color:([^;]+);font-size:10px"[^>]*>●<\/span>/.exec(html) || [])[1] || null;
const look = (tables, activity, rules) => {
  _cfgData = { monitoring_backends: BACKENDS, assets: [], azure: { tenant_id: 'abcd…1234' },
               detection: { rules: rules || [RULE('entra-a', 'azure_entra'), RULE('activity-a', 'azure_activity', activity), DIR_RULE] } };
  WS = { status: 'running', subscriptions: { names: {} },
         log_freshness: { read_at: iso(0.01), silent_after_hours: 24, tables } };
  const m = _skyModel(TILES);
  return { sky: m.tiles.map(t => [t.key, t.health]), model: m,
           dot: Object.fromEntries(TILES.filter(r => r.kind).map(r => [r.key, dotOf(_renderNsgNode(r, []))])) };
};
const fresh = { AuditLogs: { last: iso(1), error: null }, AADServicePrincipalSignInLogs: { last: iso(1), error: null },
                AzureActivity: { last: iso(1), error: null } };
// The bench's (07/12): a table of Entra ID silent past the watch's threshold; the control plane's rule in error.
const silent = { ...fresh, AADServicePrincipalSignInLogs: { last: iso(30), error: null } };
const bench = look(silent, { last_error: 'HTTP 403' });
bench.model.watchOpen();
const calm = look(fresh, {});
// SKY19: Entra ID's rule bound to no backend reads nothing — its tile (a card calls it) never says the watch's health,
// its logs silent all the same; no rule of the control plane. A state of transition (SKY20, the r1 of SKY19): the
// watch reads no table of a rule bound to no backend (glorfindel/log_freshness.py, `wanted`) — its silent table here
// is one read before the rule lost its backend, kept until the watch's next read.
const unbound = look(silent, {}, [{ ...RULE('entra-a', 'azure_entra'), monitoring_backend_name: '' }, DIR_RULE]);
const said = l => ({ sky: l.sky, dot: l.dot });
emit(JSON.stringify({ bench: said(bench), calm: said(calm), unbound: said(unbound), opened }));
"""


@pytest.fixture(scope="module")
def one_state() -> dict:
    fns = js_engine.take(JS, *wtiles._TAKEN, "_tileHealth", "_fullId", "_sameAsset", "_vaultUnread", "_faultSeen",
                         "_glorfindelFaults", "_skyModel", "_DETECTION_ONLY", "_TILE_BADGES", "_on", "_renderNsgNode")
    window = "{ matchMedia: () => ({ matches: true }) }"
    return json.loads(js_engine.run(GROUPS + SKY + f"(function (window) {{\n{fns}{_ONE_STATE}}})({window});\n"))


def test_the_sky_s_tile_carries_its_health_and_its_way_to_the_watch(one_state):
    """The page's `_tileHealth`, run: grey its logs silent, red a rule in error; fresh, nothing; a dedicated directory's
    tile, a VM and a tile whose rules are bound to no backend never the watch's."""
    assert one_state["bench"]["sky"] == [["entra:identities", "silent"], ["plane:control", "error"],
                                         ["entra:dir_tenant", ""], ["vm", ""]]
    nothing = [["entra:identities", ""], ["plane:control", ""], ["entra:dir_tenant", ""], ["vm", ""]]
    assert one_state["calm"]["sky"] == nothing
    assert one_state["unbound"]["sky"] == nothing                                 # SKY19: its logs silent, its rule unbound
    assert one_state["opened"] == 1


def test_the_table_s_dot_and_the_sky_s_core_one_reading(one_state):
    """The table's dot and the sky's core, one state: the dot says what the sky says (a dedicated directory's tile never
    the watch's)."""
    dot_of = {"silent": "var(--dim)", "error": "var(--red)", "": "var(--green)"}
    for when in ("bench", "calm", "unbound"):
        got = one_state[when]
        assert got["dot"] == {key: dot_of[health] for key, health in got["sky"] if key in got["dot"]}, when
    assert one_state["bench"]["dot"]["entra:identities"] == "var(--dim)"         # the bench's: grey, never green


# ── The centre's card: the watch's cards under its faults ─────────────────────────────────────────────────────────
_CENTRE = r"""
const escTitle = e => e.title;
let _state = { escalations: CARDS };
""" + health._PAGE.replace("const _tiles = new Map(), _skyCtx = {}, _state = null;              // SKY16: no card of the watch here\n",
                           "const _tiles = new Map(), _skyCtx = {};\n")


def _centre(cards: list) -> str:
    fns = health._FNS + js_engine.take(JS, "_on")
    src = (_CENTRE.replace("CARDS", json.dumps(cards)).replace("CFG", "null").replace("STALE", "null").replace("AUDIT", "null")
           .replace("BACKENDS", "[]").replace("FNS", fns))
    return json.loads(js_engine.run(src))["g"]


def test_the_centre_s_card_lists_the_watch_s_cards_and_opens_them():
    watch = lambda t, ty="logs_silent": {"resource_id": "", "title": t, "escalation_type": ty}   # noqa: E731
    g = _centre([watch("Logs silent — AADServicePrincipalSignInLogs"), watch("Logs silent — AuditLogs"),
                 watch("Model breaker tripped <img src=x> — y", "model_budget_tripped"),
                 {"resource_id": "/subscriptions/s/vm", "title": "not the watch's"}])
    text = _text(g)
    assert "the watch: 3 cards" in text and "the watch's cards" in text
    assert "⚠ logs silent ×2" in text and "⚠ model breaker tripped <img src=x>" in text
    assert "<img" not in g and "not the watch's" not in text
    assert re.search(r'<button type="button" class="action sky-panel-watch" data-on-click="openWatchCards"', g)
    calm = _centre([{"resource_id": "/subscriptions/s/vm", "title": "a VM's"}])
    assert "the watch's cards" not in calm and "openWatchCards" not in calm and "the watch:" not in calm
