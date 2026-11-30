"""GRD2 (#1365; Jonathan 30/11, on mockups, « E1 au repos, E′ au clic »): Glorfindel's health at the sky's centre, no
longer in a band over it.

At rest (E1): each module a fault of Glorfindel's own touches, its arc dashed in its own colour — DETECT inert (no
monitoring backend resolved, every rule off, or none reaching a backend), PROTECT and RECOVER for the readiness audit
not read —, and an orange badge « ⚠N » on the heart that counts the faults. Clicked (E′: the badge, or an arc touched):
the badge goes, each touched module's label carries its fault (« DETECT · ⚠ inert, no backend »), the module's card
opens — what, since when, how to fix it, its backends, its rules, what it reaches —; two modules touched, the centre's
card lists the faults. The heart's colour stays the watch's beat; a workspace silent (LOGF1) is its satellite's, never
the centre's.

The 360° mounted as it is (infra_sky.js, infra_sky_draw.js) on a DOM of the test's, a click given to its own listener;
the page's functions run as they are (tests/unit/js_engine.py). No browser, no network, no Azure, no model.
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
SKY = (STATIC / "infra_sky.js").read_text(encoding="utf-8")
DRAW = (STATIC / "infra_sky_draw.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")

# A DOM of the test's: what the drawing writes, read back; a listener kept, so that a click is the drawing's own.
_DOM = r"""
function El(tag) { this.tagName = tag; this.attrs = {}; this.children = []; this.parentNode = null; this.style = {}; this.dataset = {}; this.textContent = ''; this.on = {}; }
El.prototype.setAttribute = function (k, v) { v = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5)] = v; else this.attrs[k] = v; };
El.prototype.getAttribute = function (k) { const v = k.startsWith('data-') ? this.dataset[k.slice(5)] : this.attrs[k]; return v === undefined ? null : v; };
El.prototype.appendChild = function (c) { if (c.parentNode) c.remove(); c.parentNode = this; this.children.push(c); return c; };
El.prototype.remove = function () { const p = this.parentNode; if (p) { p.children = p.children.filter(x => x !== this); this.parentNode = null; } };
El.prototype.replaceChildren = function () { this.children.forEach(c => { c.parentNode = null; }); this.children = []; };
El.prototype.addEventListener = function (k, f) { (this.on[k] = this.on[k] || []).push(f); };
El.prototype.getBoundingClientRect = function () { return { x: 0, y: 0, width: 0, height: 0 }; };
El.prototype.all = function () { return this.children.flatMap(c => [c, ...c.all()]); };
El.prototype.contains = function (x) { for (let e = x; e; e = e.parentNode) if (e === this) return true; return false; };
El.prototype.querySelectorAll = function (sel) { const m = /^\[([\w-]+)\]$/.exec(sel); return this.all().filter(e => e.getAttribute(m[1]) !== null); };
El.prototype.querySelector = function (sel) { return this.querySelectorAll(sel)[0] || null; };
El.prototype.closest = function (sel) { const m = /^\[([\w-]+)\]$/.exec(sel); for (let e = this; e; e = e.parentNode) if (e.getAttribute(m[1]) !== null) return e; return null; };
const root = new El('div');
const fakeDoc = { createElementNS: (ns, tag) => new El(tag), documentElement: root };
const styleOf = () => ({ getPropertyValue: n => n.slice(2) });   // a tone's colour: its own name
"""

_RUN = _DOM + r"""
(function (document, getComputedStyle, requestAnimationFrame) {
  SKY_SRC
  DRAW_SRC
  const slot = new El('div'); root.appendChild(slot);
  const told = [];
  const model = { mode: 'none', tiles: [], lanes: [], sectors: {}, backends: { d: [], p: [], r: [] }, watch: 0, reduced: true,
                  heartOf: () => ({ tone: 'green', short: '4s ago', beat: '' }), faults: FAULTS };
  InfraSkyDraw.mount(slot, model, f => told.push(f));
  const svg = slot.children[0];
  const mod = m => svg.all().find(e => e.getAttribute('data-m') === m);
  const badge = svg.all().find(e => e.getAttribute('data-g') !== null);
  const core = svg.all().find(e => (e.attrs.class || '') === 'sky-heart');
  const look = () => ({
    dash: Object.fromEntries(['d', 'p', 'r'].map(m => [m, mod(m).children[1].attrs['stroke-dasharray']])),
    said: Object.fromEntries(['d', 'p', 'r'].map(m => [m, mod(m).children[3].textContent])),
    named: Object.fromEntries(['d', 'p', 'r'].map(m => [m, mod(m).children[2].style.display || 'shown'])),
    badge: [badge.style.display || 'shown', badge.all().find(e => e.tagName === 'text').textContent, badge.attrs['aria-label']],
    heart: core.attrs.fill,
  });
  const click = e => svg.on.click[0]({ target: e });
  const out = { rest: look() };
  click(badge.children[1]); out.badge = [told[told.length - 1], look()];
  click(badge.children[1]); out.again = [told[told.length - 1], look()];   // the same focus: let go (E1 again)
  click(mod('p').children[1]); out.arc_p = [told[told.length - 1], look()];
  emit(JSON.stringify(out));
})(fakeDoc, styleOf, () => 1);
"""

INERT = {"key": "inert", "mods": ["d"], "word": "inert, no backend"}
AUDIT = {"key": "audit", "mods": ["p", "r"], "word": "not audited"}


def _sky(faults: list) -> dict:
    src = _RUN.replace("SKY_SRC", SKY).replace("DRAW_SRC", DRAW).replace("FAULTS", json.dumps(faults))
    return json.loads(js_engine.run(src))


def test_at_rest_the_arc_touched_dashed_the_badge_counts_the_heart_keeps_the_beat():
    """M8728: an arc touched drawn whole. M8730: the badge that does not count. M8734: the heart in the fault's colour."""
    rest = _sky([INERT])["rest"]
    assert rest["dash"] == {"d": "9 7", "p": "none", "r": "none"}              # DETECT's, in its own colour (its stroke)
    assert rest["badge"] == ["shown", "⚠1", "1 fault of Glorfindel: open it"]
    assert rest["said"] == {"d": "", "p": "", "r": ""} and rest["named"] == {"d": "shown", "p": "shown", "r": "shown"}
    assert rest["heart"] == "green"                                            # the watch's beat, never the fault's
    two = _sky([INERT, AUDIT])["rest"]
    assert two["dash"] == {"d": "9 7", "p": "9 7", "r": "9 7"} and two["badge"][1] == "⚠2" and two["heart"] == "green"
    calm = _sky([])["rest"]
    assert calm["dash"] == {"d": "none", "p": "none", "r": "none"} and calm["badge"][0] == "none"


def test_a_click_on_the_badge_says_the_fault_on_its_module_s_label_and_opens_its_card():
    """M8729: the badge kept once its card is open. M8731: the label that does not carry the fault. M8733: one module
    touched, the badge opening the centre's card instead of the module's."""
    got = _sky([INERT])
    focus, look = got["badge"]
    assert focus == {"m": "d"}                                                 # the one module touched: its card
    assert look["badge"][0] == "none"                                          # E′: the badge gone
    assert look["said"]["d"] == "DETECT · ⚠ inert, no backend" and look["named"]["d"] == "none"   # one text, in its place
    assert look["dash"]["d"] == "9 7" and look["heart"] == "green"
    focus, again = got["again"]
    assert focus is None and again["badge"][0] == "shown" and again["said"]["d"] == "" and again["named"]["d"] == "shown"


def test_two_modules_touched_the_badge_opens_the_centre_s_card_and_each_label_says_its_fault():
    got = _sky([INERT, AUDIT])
    focus, look = got["badge"]
    assert focus == {"g": 1}
    assert look["said"] == {"d": "DETECT · ⚠ inert, no backend", "p": "⚠ not audited", "r": "⚠ not audited"}
    assert look["named"] == {"d": "none", "p": "shown", "r": "shown"}         # PROTECT's and RECOVER's under their name
    focus, look = got["arc_p"]                                                 # a click on an arc touched: E′ too
    assert focus == {"m": "p"} and look["badge"][0] == "none" and look["said"]["p"] == "⚠ not audited"
    # The audit alone touches two modules: the centre's card.
    assert _sky([AUDIT])["badge"][0] == {"g": 1}


def test_an_arc_without_a_fault_clicked_is_no_e_prime():
    focus, look = _sky([INERT])["arc_p"]
    assert focus == {"m": "p"} and look["badge"][0] == "shown" and look["said"] == {"d": "", "p": "", "r": ""}


# ── The page: Glorfindel's faults, its cards ───────────────────────────────────────────────────────────────────────

_PAGE = r"""
let _cfgData = CFG, _auditStale = STALE, _auditData = AUDIT, _auditLastRun = '2026-11-30T09:00:00.000Z';
let _moduleBlocks = { d: '<div class="topo-module">DETECT block</div>' }, _skyRest = '<div>modules</div>';
const _tiles = new Map(), _skyCtx = {};
const Console = { watchStatus: () => null, watchSaid: () => ({ text: 'watch · 4s ago' }) };
FNS
const m = { tiles: [{ key: 'a' }, { key: 'b' }, { key: 'c' }], lanes: [], backends: { d: BACKENDS, p: [], r: [] } };
const first = _glorfindelFaults();
const t0 = Date.now(); while (Date.now() - t0 < 5) {}           // the clock moves on: a « since » taken again would differ
const again = _glorfindelFaults();
emit(JSON.stringify({ faults: first, same_since: first.map(f => f.since).join() === again.map(f => f.since).join(),
                      d: _skyPanelHtml({ m: 'd' }, m), p: _skyPanelHtml({ m: 'p' }, m), g: _skyPanelHtml({ g: 1 }, m) }));
"""
_FNS = js_engine.take(JS, "_attr", "fmtTime", "_faultSeen", "_glorfindelFaults", "_FAULT_FIX", "_faultBlock", "_hmOf",
                      "_detectFacts", "_skyPanelHtml")


def _page(cfg=None, stale=None, audit=None, backends=()) -> dict:
    src = (_PAGE.replace("CFG", json.dumps(cfg)).replace("STALE", json.dumps(stale)).replace("AUDIT", json.dumps(audit))
           .replace("BACKENDS", json.dumps(list(backends))).replace("FNS", _FNS))
    return json.loads(js_engine.run(src))


_RULES = [{"name": "ssh-brute-force", "enabled": True, "last_poll": "", "last_error": ""},
          {"name": "sudo", "enabled": True, "last_poll": "not a time", "last_error": ""}]


def test_the_detection_inert_and_the_audit_not_read_are_glorfindel_s_faults():
    """M8735: the detection inert not a fault. M8736: the audit kept from before, its read failing, not said."""
    got = _page({"detection": {"inert": True, "rules": _RULES}, "monitoring_backends": []}, stale="timeout (20s)",
                audit={"audits": [{"vm": "x"}]})
    assert [(f["key"], f["mods"], f["word"]) for f in got["faults"]] == [
        ("inert", ["d"], "inert, no backend"), ("audit", ["p", "r"], "not audited")]
    off = _page({"detection": {"inert": True, "rules": [{**_RULES[0], "enabled": False}]}, "monitoring_backends": [{"name": "law-a"}]})
    assert off["faults"][0]["word"] == "inert, every rule off"
    unresolved = _page({"detection": {"inert": True, "rules": _RULES}, "monitoring_backends": [{"name": "law-a"}]})
    assert unresolved["faults"][0]["word"] == "inert, no rule reaches a backend"
    never = _page({"detection": {"inert": False}}, audit={"audits": [], "error": "HTTP 502"})
    assert [f["key"] for f in never["faults"]] == ["audit"]


def test_a_silent_workspace_is_its_satellite_s_never_the_centre_s():
    """LOGF1: a log source silent or unreachable is said on its satellite (its ring red), never a fault of Glorfindel."""
    got = _page({"detection": {"inert": False, "rules": _RULES}, "monitoring_backends": [{"name": "law-dev", "reachable": False}]})
    assert got["faults"] == []
    assert "nothing wrong with Glorfindel itself" in got["g"]


def test_a_fault_s_since_is_when_this_page_first_saw_it():
    """M8737: the « since » taken again at each read: always « now »."""
    got = _page({"detection": {"inert": True, "rules": _RULES}, "monitoring_backends": []})
    assert got["same_since"] and got["faults"][0]["since"].endswith("Z")


def test_the_module_s_card_says_what_since_when_how_to_fix_and_what_it_reaches():
    """M8738: DETECT's card without its fault."""
    got = _page({"detection": {"inert": True, "rules": _RULES}, "monitoring_backends": []})
    d = got["d"]
    assert '<div class="sky-fault d"><b>⚠ Inert — no monitoring backend resolved</b>' in d
    assert "No rule can poll: nothing is detected, on any resource · seen by this page since " in d
    assert "To fix: a monitoring backend in glorfindel-config.yaml" in d and "then restart the watch." in d
    assert ("<span>Backends</span><span>none resolved</span><span>Rules</span><span>2 loaded · none can poll</span>"
            "<span>Last poll</span><span>?</span><span>Reaches</span><span>0 of 3 resources — nothing watched</span>") in d
    assert d.index("sky-fault") < d.index("DETECT block")                     # the fault first, the block under it
    assert "sky-fault" not in got["p"]                                         # PROTECT untouched: no fault on its card


def test_two_faults_the_centre_s_card_lists_them():
    """M8739: the centre's card without the faults."""
    got = _page({"detection": {"inert": True, "rules": _RULES}, "monitoring_backends": []}, stale="timeout (20s)",
                audit={"audits": [{"vm": "x"}]})
    g = got["g"]
    assert '<div class="sky-panel-name">GLORFINDEL</div><div class="sky-panel-dim">watch · 4s ago · 2 to look at</div>' in g
    assert g.index("⚠ Inert") < g.index("⚠ Readiness audit not read")
    assert "timeout (20s) — the cards show the read of 09:00:00 UTC" in g and "Next try within 5 min" in g
    assert "⚠ Readiness audit not read" in got["p"]                            # PROTECT's card says it too


def test_what_comes_from_outside_is_never_written_raw():
    """M8732: the audit's reason written raw — it comes from the server, or a proxy's answer."""
    bad = "<img src=x onerror=alert(1)>"
    got = _page({"detection": {"inert": True, "rules": [{**_RULES[0], "last_poll": bad}]}, "monitoring_backends": []},
                audit={"audits": [], "error": bad}, backends=[{"id": "nb-x", "name": bad}])
    for card in (got["d"], got["p"], got["g"]):
        assert "<img" not in card
    assert "&lt;img src=x onerror=alert(1)&gt;" in got["g"]


def test_the_sky_carries_the_faults_and_the_table_keeps_its_band():
    model = JS.split("\nfunction _skyModel(", 1)[1].split("\n}\n", 1)[0]
    assert "faults: _glorfindelFaults().map(f => ({ key: f.key, mods: f.mods, word: f.word })),   // GRD2: at the centre" in model
    # The table has no centre: DETECT's block there keeps its band; the sky's card says the fault above its block.
    mods = JS.split("\nfunction _renderModules(", 1)[1].split("\n}\n", 1)[0]
    assert "    d: detect(''),  " in mods and "    ${detect(inertBanner)}\n" in mods
    assert "      ${_auditBand()}\n\n      <!-- Layer 3 — Assets -->\n" in JS
