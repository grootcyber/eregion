"""ACT1 (#1377; Jonathan 30/11, on a mockup, « B+ »): the console answers on the click — a mode asked of the watch.

A mode goes through the signed queue (CFG5): the watch applies it in a few seconds. Before, « Turn on autonomous
response » left its window open and silent meanwhile (« did I click? »), and a second click deposited a second request;
a VM's mode and the default mode were as silent. Now the window closes on the click; a toast and the tile say it is
under way (« ⏳ TURNING ON »), its outcome a toast; one not applied stays written on the tile — the server's reason and
its time — until asked again or let go (✕). One request at a time a VM. Nothing changes on the watch's side.

The page's functions run as they are (tests/unit/js_engine.py), with a request, a receipt and a state of the test's.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
CARD = (STATIC / "vm_card.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")
_FNS = js_engine.take(JS, "_attr", "_on", "fmtTime", "_modeAsk", "_ASK_WORDS", "_askWords", "_askPending", "_ASK_AGAIN_MS", "_askMode",
                      "_askPaint", "_askChip", "_askLine")


def body(head: str) -> str:
    assert head in JS, head
    return JS.split(head, 1)[1].split("\n}\n", 1)[0]


# A request of the test's: its answer when the watch has taken it, a receipt that waits; what the page said, in order.
_RUN = r"""
const said = [], sends = [], painted = [];
const toast = (t, ms) => said.push([t, ms === undefined ? null : ms]);
const renderInfra = () => painted.push(['infra', _askPending('vm-a'), _askChip('vm-a') ? 'chip' : _askLine('vm-a') ? 'line' : '']);
const _defaultAskPaint = () => painted.push(['default', _askPending(''), '']);
let release, answer = ANSWER;
const _settled = d => new Promise(res => { release = () => res(d); });
const refreshState = async () => { painted.push(['state', _askPending('vm-a'), '']); };
const _modeSaid = (d, what) => (d.error ? '✗ ' + d.error : '✓ ' + what);
FNS
(async () => {
  const send = async () => { sends.push(1); if (answer === 'throw') throw new Error('HTTP 502'); return answer; };
  const going = _askMode('vm-a', 'activation', send, d => [_modeSaid(d, 'Autonomous response on for vm-a')]);
  const at_once = { said: said.slice(), pending: _askPending('vm-a'), chip: _askChip('vm-a') };
  await _askMode('vm-a', 'activation', send, d => ['again']);           // a second click while it goes
  const second = { said: said.slice(), sends: sends.length };
  await null; await null;
  if (release) release();
  await going;
  emit(JSON.stringify({ at_once, second, said, painted, sends: sends.length, line: _askLine('vm-a'),
                        kept: _modeAsk.get('vm-a') || null }));
})();
"""


def _ask(answer) -> dict:
    return json.loads(js_engine.run(_RUN.replace("ANSWER", json.dumps(answer)).replace("FNS", _FNS)))


def test_the_click_is_said_at_once_and_a_second_click_sends_nothing():
    """M8801: the toast of the click gone — nothing said until the watch's receipt. M8802: a second click deposits a
    second request. M8803: the tile without its pill while the request goes."""
    got = _ask({"via": "queue", "result": {"applied": True}})
    assert got["at_once"]["said"] == [["⏳ Turning on autonomous response for vm-a — the watch applies it", 4000]]
    assert got["at_once"]["pending"] is True and "TURNING ON" in got["at_once"]["chip"]
    assert got["second"]["sends"] == 1                                         # one request deposited, not two
    assert got["second"]["said"][-1][0] == "⏳ vm-a: a change is already under way — the watch applies it"
    assert got["sends"] == 1


def test_applied_the_pill_goes_once_the_state_is_read_again():
    """M8804: the pill taken off before the state is read again — the tile said the old mode a moment."""
    got = _ask({"via": "queue", "result": {"applied": True}})
    assert got["said"][-1] == ["✓ Autonomous response on for vm-a", None]
    assert ["state", True, ""] in got["painted"]                                # still going while the state is read
    assert got["painted"][-1] == ["infra", False, ""] and got["kept"] is None and got["line"] == ""


def test_not_applied_its_reason_the_server_s_stays_on_the_tile():
    """M8805: a refusal said in a toast only, gone after 6 s. M8806: its reason not the server's."""
    why = "the VM's NSG changed since the check: review it again"
    got = _ask({"error": why})
    assert got["said"][-1] == ["✗ " + why, 6000]
    assert got["kept"]["pending"] is False and got["kept"]["why"] == why and got["painted"][-1] == ["infra", False, "line"]
    line = html.unescape(got["line"])
    assert line.startswith('<div class="mode-refused" role="status">✗ Not turned on (')
    assert f"UTC): {why}" in line
    assert 'data-on-click="openActivation" data-click-args="[&quot;vm-a&quot;]">Review & turn on ▸</button>' in got["line"]
    assert 'data-on-click="letAskGo"' in got["line"]
    # A request that failed before the queue (the network, a proxy): said the same way, its own words.
    thrown = _ask("throw")
    assert thrown["kept"]["why"] == "HTTP 502" and thrown["said"][-1] == ["✗ HTTP 502", 6000]


_LINES = r"""
FNS
_modeAsk.set('vm-a', { what: 'human_only', at: '2026-11-30T14:02:00.000Z', pending: false, why: BAD });
_modeAsk.set('', { what: 'non_disruptive', at: '2026-11-30T14:03:00.000Z', pending: true, why: '' });
emit(JSON.stringify([_askLine('vm-a'), _askChip(''), _askLine(''), _askChip('vm-a')]));
"""


def test_what_comes_from_outside_is_never_written_raw_and_each_says_its_own():
    """M8807: the server's reason written raw in the tile."""
    bad = "<img src=x onerror=alert(1)>"
    line, chip, none, no_chip = json.loads(js_engine.run(_LINES.replace("BAD", json.dumps(bad)).replace("FNS", _FNS)))
    assert "<img" not in line and "&lt;img src=x onerror=alert(1)&gt;" in line
    assert "✗ Human-only not set (14:02:00 UTC)" in line and "Review & turn on" not in line   # a mode: no turn-on again
    assert "SETTING NON-DISRUPTIVE" in chip and "Asked at 14:03:00 UTC — the watch applies it" in chip
    assert none == "" and no_chip == ""


def test_the_three_requests_go_through_it():
    """M8808: the window left open until the watch's receipt."""
    confirm = JS.split("  confirm.onclick = () => {", 1)[1].split("\n  };\n", 1)[0]
    assert "    closeModal();                                  // ACT1: at once — the tile says the rest\n    _askMode(vmName, 'activation'," in confirm
    assert "_settled" not in confirm and "await" not in confirm.split("_askMode(", 1)[0]
    assert "  return _askMode(vmName, mode, async () => (await _post(`/api/autonomy/${_seg(vmName)}`, { mode })).json()," in body("function setAutonomyMode(vmName, mode) {")
    assert "  return _askMode('', mode, async () => (await _post('/api/config/autonomy/default', { mode }, 'PATCH')).json()," in body("function setDefaultMode(mode) {")


def test_activation_is_not_opened_again_while_it_goes():
    """M8809: the window opened again on the tile's « ⏸ CONFIRM » while its request goes — a second one possible."""
    head = body("async function openActivation(vmName) {")
    assert head.lstrip().startswith("if (_askPending(vmName)) { toast(")


def test_the_tile_says_it_folded_and_unfolded():
    """M8810: the line of a request not applied left off the tile. M8811: the unfolded menu open while it goes."""
    tile = body("function _renderAssetNode(")
    assert "  const modeBadge = oor ? _oorChip(oor) : _askChip(vm_name) || holdChip + (modeHold" in tile
    assert "_vmCtl(vm_name, priority, autonomyMode, !!_state?.read_only, _askChip(vm_name) || holdChip, _askPending(vm_name))" in tile
    assert "      ${_handledLines(resource_id, vm_name)}\n      ${_askLine(vm_name)}\n    </div>" in tile
    ctl = js_engine.take(CARD, "_vmCtl")
    run = lambda busy: js_engine.run(js_engine.take(JS, "_attr", "_on") + "const _PRIORITY_TIP = {}, _PRIORITY_CFG_NOTE = '';\n"   # noqa: E731
                                     + ctl + f"\nemit(_vmCtl('vm-a', 'standard', 'human_only', false, '', {json.dumps(busy)}));")
    busy, free = run(True), run(False)
    assert 'aria-label="Mode" data-on-change="modeChange"' in busy and "A mode asked of the watch is under way" in busy
    assert busy.split('class="vm-mode"', 1)[1].split(">", 1)[0].endswith(" disabled title=\"A mode asked of the watch is under way: it applies it in a few seconds\"")
    assert "disabled" not in free.split('class="vm-mode"', 1)[1].split(">", 1)[0]


_DEFAULT = r"""
const els = { 'default-mode': { disabled: false, value: 'non_disruptive' }, 'default-ask': { innerHTML: '' } };
(function (document) {
FNS
let _state = { autonomy_default: 'human_only', read_only: false };
const out = [];
_modeAsk.set('', { what: 'non_disruptive', at: '2026-11-30T14:03:00.000Z', pending: true, why: '' });
PAINT
_defaultAskPaint(); out.push([els['default-mode'].disabled, els['default-mode'].value, els['default-ask'].innerHTML.includes('SETTING')]);
_modeAsk.set('', { what: 'non_disruptive', at: '2026-11-30T14:03:00.000Z', pending: false, why: 'held: the gate refused' });
_defaultAskPaint(); out.push([els['default-mode'].disabled, els['default-mode'].value, els['default-ask'].innerHTML.includes('Non-disruptive not set')]);
emit(JSON.stringify(out));
})({ getElementById: id => els[id] || null });
"""


def test_the_default_mode_locked_while_it_goes_then_back_to_the_real_one():
    """M8812: the default's menu left on the mode not applied — the page said a default the watch never took."""
    paint = js_engine.take(JS, "_writesBlocked", "_defaultAskPaint")
    going, refused = json.loads(js_engine.run(_DEFAULT.replace("FNS", _FNS).replace("PAINT", paint)))
    assert going == [True, "non_disruptive", True]                              # locked, as the operator chose it
    assert refused == [False, "human_only", True]                               # the real default, the line said
    cfg = JS.split("async function refreshConfig() {", 1)[1].split("\n  } catch (e) {", 1)[0]
    assert '<select id="default-mode" ' in cfg and '<span id="default-ask"></span>' in cfg
    assert cfg.rstrip().endswith("_defaultAskPaint();                            // ACT1: a default asked, still going or not applied")


def test_a_line_is_let_go_and_the_page_s_css():
    actions = JS.split("const ACTIONS = {", 1)[1].split("\n};\n", 1)[0]
    assert "  letAskGo(vm) { _modeAsk.delete(String(vm || '')); _askPaint(String(vm || '')); }," in actions
    style = HTML.split("<style>", 1)[1].split("</style>", 1)[0]
    assert "  .mode-refused { display: flex;" in style and "  .mode-asking { font-size: 8px;" in style
    assert "    .mode-asking .spinner { animation: none; }\n" in style                    # less motion: the pill still


_ROW = r"""
FNS
_modeAsk.set('vm-a', { what: 'activation', at: '2026-11-30T14:02:00.000Z', pending: true, why: '' });
const going = _askRowMark('vm-a');
_modeAsk.set('vm-a', { what: 'activation', at: '2026-11-30T14:02:00.000Z', pending: false, why: BAD });
emit(JSON.stringify([going, _askRowMark('vm-a'), _askRowMark(undefined), _askRowMark('vm-b')]));
"""


def test_a_folded_row_says_it_too():
    """M8813: the table's row, folded — the console's tile now —, silent while its request goes and once refused."""
    bad = "<b>NSG</b> changed"
    going, refused, nsg, other = json.loads(js_engine.run(_ROW.replace("BAD", json.dumps(bad))
                                                          .replace("FNS", _FNS + js_engine.take(JS, "_askRowMark"))))
    assert "TURNING ON" in going and 'class="mode-asking"' in going
    assert refused.startswith('<span class="mode-refused-mark" title="') and refused.endswith(">✗ NOT TURNED ON</span>")
    assert "&lt;b&gt;NSG&lt;/b&gt; changed — open the row" in refused and "<b>" not in refused
    assert nsg == "" and other == ""                                             # an NSG's row, a VM without a request
    assert "${mark}${_askRowMark(r.vm_name)}</span>" in body("function _tableRow(r, s, ctx) {")


# ── ACT1b (#1381, review of Driver): no receipt in its span is no refusal; the request always let go ─────────────

_WAIT = r"""
const said = [];
const toast = (t, ms) => said.push(t);
let reads = 0, receipt = RECEIPT, t = 1000;
// A clock and timers of the test's: a tick a read of the clock, a wait a microtask — never the machine's millisecond,
// nor a Chromium's dump that comes before a real timer (review of Driver: red once under load).
(function (fetch, setTimeout, Date) {
SETTLED
(async () => {
  const got = await _settled({ pending: true, request: 'abcd1234ef' }, 0, SPAN);
  emit(JSON.stringify({ got, reads, said }));
})();
})(async () => ({ json: async () => { reads++; return receipt; } }), fn => { Promise.resolve().then(fn); }, { now: () => (t += 1) });
"""


def _wait(receipt: dict, span: int) -> dict:
    src = js_engine.take(JS, "_seg", "_QUEUE_SAID", "_settled")
    return json.loads(js_engine.run(_WAIT.replace("RECEIPT", json.dumps(receipt)).replace("SPAN", str(span)).replace("SETTLED", src)))


def test_past_its_span_the_receipt_s_wait_says_no_receipt_never_a_refusal():
    """M8816: past its span, the wait said as any error — the page took « no receipt yet » for a refusal."""
    at_once = _wait({"pending": True, "state": "received"}, 0)                     # a span of 0: past it before any read
    assert at_once["reads"] == 0 and at_once["got"]["timeout"] is True
    assert at_once["got"]["error"] == "request abcd1234 still pending: its receipt will say it (GET /api/queue/abcd1234ef)"
    read = _wait({"pending": True, "state": "received"}, 2)                        # two ticks: its receipt read, then past
    got = read["got"]
    assert read["reads"] == 2 and read["said"] == ["⏳ Request abcd1234: received by the watch"]
    assert got["timeout"] is True and got["error"].startswith("request abcd1234 still received by the watch: its receipt will say it")
    came = _wait({"pending": False, "via": "queue", "result": {"applied": True}}, 2)["got"]       # read within its span
    assert "timeout" not in came and came["via"] == "queue"
    head = JS.split("async function _settled(d, every = 1000, span = 750 * 1000) {", 1)[1].split("\n}\n", 1)[0]
    assert "const until = Date.now() + span;" in head and "setTimeout(res, every)" in head


_LATE = r"""
const said = [], sends = [], waits = [];
const toast = (t, ms) => said.push(t);
const renderInfra = () => {}, _defaultAskPaint = () => {};
const refreshState = async () => {};
const _modeSaid = (d, what) => '✓ ' + what;
let release;
const _settled = (d, every, span) => {
  waits.push([every === undefined ? null : every, span === undefined ? null : String(span)]);
  if (waits.length === 1) return Promise.resolve({ ...d, pending: false, timeout: true, request: 'r1', error: 'request r1 still received by the watch' });
  return new Promise(res => { release = () => res({ via: 'queue', result: { applied: true } }); });
};
FNS
(async () => {
  const going = _askMode('vm-a', 'activation', async () => { sends.push(1); return { pending: true, request: 'r1' }; }, d => [_modeSaid(d, 'on')]);
  for (let i = 0; i < 6; i++) await null;
  const late = { pending: _askPending('vm-a'), stale: !!(_modeAsk.get('vm-a') || {}).stale, chip: _askChip('vm-a'), line: _askLine('vm-a'), said: said.slice() };
  await _askMode('vm-a', 'activation', async () => { sends.push(1); return {}; }, d => ['again']);
  late.sends = sends.length;
  release(); await going;
  emit(JSON.stringify({ late, waits, said, after: _modeAsk.get('vm-a') || null }));
})();
"""


def test_no_receipt_yet_keeps_the_request_under_way_until_its_receipt_comes():
    """M8817: the wait not read on past its span — the request said refused, its lock gone. M8818: the lock let go
    meanwhile — a second request possible while the watch may still apply the first. M8819: the pill still « TURNING
    ON » — never said that no receipt came."""
    got = json.loads(js_engine.run(_LATE.replace("FNS", _FNS)))
    late = got["late"]
    assert late["pending"] is True and late["stale"] is True and late["line"] == ""
    assert "NO RECEIPT YET" in late["chip"] and "no receipt from the watch yet: it may still apply it" in late["chip"]
    assert late["said"][-1] == "⏳ No receipt yet for vm-a: the watch may still apply it — its tile says it when its receipt comes"
    assert not any(s.startswith("✗") for s in late["said"]) and late["sends"] == 1
    assert got["waits"] == [[None, None], [15000, "Infinity"]]                     # then read every 15 s, until it comes
    assert got["said"][-1] == "✓ on" and got["after"] is None


_THROWS = r"""
const said = [];
const toast = t => said.push(t);
let paints = 0;
const renderInfra = () => { paints++; if (paints === 1) throw new Error('a paint that broke'); };
const _defaultAskPaint = () => {}, refreshState = async () => {};
const _settled = d => Promise.resolve(d);
FNS
(async () => {
  let threw = '';
  try { await _askMode('vm-a', 'human_only', async () => ({ via: 'queue' }), () => ['✓']); } catch (e) { threw = e.message; }
  emit(JSON.stringify({ threw, pending: _askPending('vm-a'), kept: _modeAsk.get('vm-a') || null, paints }));
})();
"""


def test_the_request_is_let_go_whatever_throws():
    """M8820: no `finally` — a paint that throws left the request under way, its VM locked until the page reloads."""
    got = json.loads(js_engine.run(_THROWS.replace("FNS", _FNS)))
    assert got["threw"] == "a paint that broke"                                    # said in the console, never swallowed
    assert got["pending"] is False and got["paints"] == 2                          # let go, and painted again
    assert got["kept"]["why"] == "the page stopped before the watch answered — reload it to see the mode"
