"""JUG4: a batch's outcome in To judge leaves by itself, never over a card (Jonathan, 29/11, on Imladris).

After several cards judged at once (JUG3), the outcome — « ✓ … right · acknowledged », card by card — stayed until the
next batch, a box ticked, or the page loaded again; and in the sky (SKY6) it sat at the list's foot over its cards
(sticky). Jonathan's choice, « Seul après 10 s, toujours »: it leaves by itself after 10 s, whatever it says (a card not
judged stays checked in the list), or at its ✕; a timer clears only the outcome it was set for. In the sky, in the
list's flow, as in the column.

Run as it is, in Node or a headless Chromium (tests/unit/js_engine.py), on neighbours of the test's.
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")
STYLE = HTML.split("<style>", 1)[1].split("</style>", 1)[0]

_SHOW = r"""
const timers = [], renders = [];
const setTimeout = (fn, ms) => { timers.push([fn, ms]); return timers.length; };
const _batch = { list: { result: null }, group: { result: null } };
const _batchRender = where => renders.push(where);
FNS
const first = { lines: ['a'] }, second = { lines: ['b'] };
_batchShow('list', first);
const out = { shown: _batch.list.result === first, ms: timers[0][1] };
_batchShow('list', second);                       // a new batch before the first's 10 s
timers[0][0]();                                   // the first's timer: never the new outcome
out.keptNew = _batch.list.result === second; out.rendersAfterOld = renders.length;
timers[1][0]();                                   // the second's: gone, drawn again
out.gone = _batch.list.result === null; out.renders = renders;
emit(JSON.stringify(out));
"""


def test_an_outcome_leaves_by_itself_after_10_s_never_a_newer_one():
    got = json.loads(js_engine.run(_SHOW.replace("FNS", js_engine.take(JS, "_BATCH_SHOWN_MS", "_batchShow"))))
    assert got["shown"] and got["ms"] == 10000
    assert got["keptNew"] and got["rendersAfterOld"] == 0     # an old timer leaves a newer outcome as it is
    assert got["gone"] and got["renders"] == ["list"]
    run = JS.split("async function _runBatch(where) {", 1)[1].split("\n}\n", 1)[0]
    assert "  _batchShow(where, { verdict, cause, lines });" in run and "  B.result = { verdict, cause, lines };" not in JS


_CLOSE = r"""
const renders = [];
const _batch = { list: { result: { lines: [] } }, group: { result: null } };
const _batchRender = where => renders.push(where);
const ACTIONS = { CLOSE };
ACTIONS.closeBatchResult('list'); ACTIONS.closeBatchResult('group'); ACTIONS.closeBatchResult('__proto__');
emit(JSON.stringify({ list: _batch.list.result, renders }));
"""


def test_its_close_takes_it_away_at_once():
    close = JS.split("  closeBatchResult(where) {", 1)[1].split("},", 1)[0]
    got = json.loads(js_engine.run(_CLOSE.replace("CLOSE", "closeBatchResult(where) {" + close + "}")))
    assert got == {"list": None, "renders": ["list"]}         # the group had none: nothing drawn; a foreign key: nothing
    panel = JS.split("function _batchPanel(where) {", 1)[1].split("\n}\n", 1)[0]
    assert ("<div class=\"judge-batch-result\"><button type=\"button\" class=\"judge-result-x\" "
            "${_on('click', 'closeBatchResult', where)} title=\"Close\" aria-label=\"Close\">✕</button>") in panel


def test_in_the_sky_the_outcome_stays_in_the_list_s_flow():
    assert ("  body.sky-full #judge-list .judge-bar, body.sky-full #judge-list .judge-confirm {\n"
            "    position: sticky; bottom: 0; background: var(--bg1); }") in STYLE      # the bar and the summary kept at the foot
    assert "  body.sky-full #judge-list .judge-batch-result { position: relative; background: var(--bg1); }" in STYLE
    assert "  .judge-batch-result { position: relative;" in STYLE and "padding-right: 26px; }" in STYLE
    assert ".judge-result-x { position: absolute; top: 4px; right: 4px;" in STYLE
