"""UND2 (#2044; Jonathan 16/12, on a mockup, one question at a time, « Un doublon jugé seul »): a card « Detection not
decided by the model » judged without opening it.

  1. two lines under its head, folded and unfolded (Q1: A): source (its address, its failed attempts, its login) and
     decided (when, for which address, its action, done or not, « ▸ its card », its verdict); « another address » in
     amber when the decision was about another;
  2. several addresses (Q2: B): one line that sums them up — the logins seen in red, named; not checked in amber,
     named; none seen in grey, counted — and, unfolded, each address on its line in Happened, the graver first; a
     card opened after a judged one (same VM, rule and source) says its own entries only, never the judged card's;
  3. the card decided, found on the page (its id, else its signal) or by the server (`dedup_card`), else « its card:
     not found », never a link; a time that does not fall in the day before the card's latest detection (a clock of
     another kind: 1970) is « not placed », never a number.

A card from before UND1 (no `rows`) is drawn as before; everything from the store through _attr (#254, #257): a login
unknown here, shown raw, escaped, never green. judge_undecided.js and judge_card.js run as they are
(tests/unit/js_engine.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JU = (STATIC / "judge_undecided.js").read_text(encoding="utf-8")
JC = (STATIC / "judge_card.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")

_HELPERS = js_engine.take(JS, "_attr", "_on", "ACTION_LABELS", "ACTION_LABELS_VERB", "actionLabelVerb", "ESC_LABELS",
                          "escLabel", "_heldWord", "_isExecuted", "_executedDetail", "_ceilingOf", "_ceilingNote",
                          "_cardSteps", "_looseSteps", "_cardQuery", "_proposedLine", "_UNTIMED", "_TARGET_KINDS",
                          "_targetOf") + r"""
const _relTime = iso => 'at ' + iso, escTitle = c => c.title || 'Detection';
const _unattributed = c => null, _unattributedTxt = u => 'not attributed', _isAnchored = c => false;
const _DETECTION_ONLY = new Set(['control_plane_change']), _FILED_BEFORE = 'filed before AL1c';
const _targetNote = (c, vm) => '<i>target-note</i>', _enquiryNote = c => '', _identityPlan = c => '<i>plan</i>';
let _escById = {}, _toJudge = [];
const ROW = o => Object.assign({ source: '203.0.113.77', attempts: 37, vm: 'vm-web', login: 'none_seen', logins: [],
  kind: 'dedup' }, o || {});
const UND = (o, d) => Object.assign({ id: 'und00000-1', escalation_type: 'undecided_detection', action: '',
  title: 'Detection not decided by the model', reason: 'Duplicate of a detection decided 93 s before.',
  ttp: 'T1110.001', severity: 'high', rule_name: 'ssh-brute-force', vm_name: 'vm-web', signal_id: 'sig-und-1',
  first_seen: '2026-12-16T12:58:00+00:00', last_seen: '2026-12-16T13:02:33+00:00', rows: [ROW()], rows_omitted: 0,
  dedup_of: Object.assign({ signal_id: 'sig-dec-1', at: '2026-12-16T13:01:00+00:00', action: 'block_suspicious_ip',
    executed: true, address: '198.51.100.23' }, d || {}),
  dedup_card: { id: 'dec00000-1', verdict: null, status: 'pending' } }, o || {});
const DEC = o => Object.assign({ id: 'dec00000-1', escalation_type: 'mode_hold', signal_id: 'sig-dec-1',
  action: 'block_suspicious_ip', verdict: '' }, o || {});
const idx = (h, s) => h.indexOf(s);
const src = h => (h.match(/<div class="judge-why judge-target jw-line und-line"><span class="jw-lab">source<\/span>(.*?)<\/div>(?=<div class="judge-why jw-line und-line"|<button|<dl|<div class="jc-answers"|$)/s) || [, ''])[1];
const dec = h => (h.match(/<div class="judge-why jw-line und-line"><span class="jw-lab">decided<\/span>(.*?)<\/div>(?=<button|<dl|<div class="jc-answers"|<div class="judge-why|$)/s) || [, ''])[1];
"""
EVIL = "<img src=x onerror=alert(1)>"


def _run(body: str, *, und: bool = True):
    return json.loads(js_engine.run(_HELPERS + (JU if und else "") + JC + "\n" + body))


def test_source_and_decided_under_its_head_folded_and_unfolded():
    """M2378: the two lines taken from under the head — the duplicate judged only by opening it."""
    got = _run(r"""
const f = _jcHtml(UND(), 'list', { line: true });
_jcOpen.add('w|und00000-1'); const u = _jcHtml(UND(), 'w', {}); _jcOpen.clear();
emit(JSON.stringify({ f, u, src: src(f), dec: dec(f),
  order: [idx(f, 'judge-head'), idx(f, '>source<'), idx(f, '>decided<'), idx(f, 'jc-more')],
  uorder: [idx(u, 'judge-head'), idx(u, '>source<'), idx(u, '>decided<'), idx(u, '▾ less'), idx(u, '<dt>Happened')] }));""")
    assert got["order"] == sorted(got["order"]) and -1 not in got["order"]
    assert got["uorder"] == sorted(got["uorder"]) and -1 not in got["uorder"]
    assert got["src"] == ('<b class="jw-name" title="203.0.113.77">203.0.113.77</b> · 37 failed attempts · <span class="jw-dim" '
                          'title="The watch read this VM\'s logins over the rule\'s window: none from this address">'
                          'no login from it seen (checked)</span>')
    d = got["dec"]
    assert d.startswith('<span title="Before this card\'s latest detection, a duplicate">93 s before</span>, for '
                        '<b class="jw-name" title="198.51.100.23">198.51.100.23</b>: Block suspicious IP — done')
    assert "another address</span>" in d and "jw-badge jw-amb" in d
    assert "its card: pending" in d and "▸ its card" not in d                      # out of the page: said, no link
    # One entry: Happened says no list of addresses (its line under the head says it all).
    assert "und-rows" not in got["u"]
    said = got["src"] + got["dec"]
    assert "noise" not in said and "threat" not in said and "benign" not in said


def test_each_login_as_the_watch_wrote_it_a_state_unknown_raw_never_green():
    got = _run(r"""
const L = o => src(_jcHtml(UND({ rows: [ROW(o)] }), 'list', { line: true }));
emit(JSON.stringify({
  seen: L({ login: 'seen', logins: [{ account: 'root', method: 'publickey', at: '2026-12-16T13:01:02Z' },
                                    { account: 'admin', method: 'password', at: '2026-12-16T13:01:09Z' }] }),
  seenBare: L({ login: 'seen', logins: [] }),
  unzoned: L({ login: 'seen', logins: [{ account: 'root', method: 'password', at: '2026-12-16T13:01:02' }] }),
  unchecked: L({ login: 'unchecked' }), notChecked: L({ login: 'not_checked' }), missing: L({ login: undefined }),
  other: L({ login: 'maybe' }), noAttempts: L({ attempts: null, login: 'not_checked' }),
  noAttemptsSaid: L({ attempts: null, login: 'unchecked' }), one: L({ attempts: 1 }), noSource: L({ source: '' }),
  omitted: src(_jcHtml(UND({ rows_omitted: 4 }), 'list', { line: true })) }));""")
    s = got["seen"]
    assert ('<span class="jw-crit" title="The correlation saw a login from this address on its VM, after the failures">'
            'logged in: root, publickey, 13:01:02 UTC</span> <span class="jw-dim">+1 more</span> '
            '<span class="jw-badge jw-grave"') in s and ">account maybe compromised</span>" in s
    assert "logged in after the failures</span>" in got["seenBare"] and "jw-grave" in got["seenBare"]
    assert "logged in: root, password, 2026-12-16T13:01:02</span>" in got["unzoned"]     # no zone: as written
    assert '<span class="jw-amb"' in got["unchecked"] and "login not checked: the watch could not read the logins" in got["unchecked"]
    assert "login not checked by the watch</span>" in got["notChecked"] and "jw-amb" in got["notChecked"]
    assert got["missing"] == got["notChecked"]
    assert '<span class="jw-raw" title="Said by the watch, unknown to this page">maybe</span>' in got["other"]
    # Another rule's row (no attempts) says its address only; a login it said is said.
    assert got["noAttempts"] == '<b class="jw-name" title="203.0.113.77">203.0.113.77</b>'
    assert "failed attempt" not in got["noAttemptsSaid"] and "login not checked: the watch" in got["noAttemptsSaid"]
    assert "· 1 failed attempt ·" in got["one"]
    assert got["noSource"].startswith('<span class="jw-dim">no address on the row</span> · 37 failed attempts')
    assert got["omitted"].endswith('<span class="jw-dim">· up to 4 more not kept</span>')
    for k, h in got.items():
        assert "--green" not in h and "jw-ok" not in h, k


def test_several_addresses_one_line_that_sums_them_up():
    """M2379: several addresses (Q2: B) drawn as the first only — the logins of the others never said."""
    got = _run(r"""
const rows = [ROW({ source: '192.0.2.10', attempts: 12, login: 'none_seen' }),
              ROW({ source: '192.0.2.14', attempts: 30, login: 'unchecked' }),
              ROW({ source: '192.0.2.20', attempts: 22, login: 'seen', logins: [{ account: 'root', method: 'password', at: '2026-12-16T13:01:00Z' }] }),
              ROW({ source: '192.0.2.21', attempts: 0, login: 'none_seen' })];
const S = (rs, o) => src(_jcHtml(UND(Object.assign({ rows: rs }, o || {})), 'list', { line: true }));
emit(JSON.stringify({ all: S(rows), omitted: S(rows, { rows_omitted: 7 }),
  many: S([1, 2, 3].map(i => ROW({ source: '192.0.2.3' + i, login: 'not_checked' }))),
  bare: S([ROW({ source: '', attempts: null, login: 'not_checked' }), ROW({ source: '192.0.2.9', attempts: null, login: 'not_checked' })]) }));""")
    a = got["all"]
    assert a.startswith("4 addresses · 64 failed attempts · ")
    assert ('<span class="jw-crit">1 logged in <span title="192.0.2.20">(192.0.2.20)</span></span> '
            '<span class="jw-badge jw-grave"') in a
    assert ('<span class="jw-amb" title="Not checked: the watch could not read the logins, or never ran on these rows">'
            '1 login not checked <span title="192.0.2.14">(192.0.2.14)</span></span>') in a
    assert a.endswith('<span class="jw-dim">2 with no login seen</span>')
    assert "192.0.2.10" not in a and "192.0.2.21" not in a                         # the quiet ones counted, not named
    assert a.index("logged in") < a.index("login not checked") < a.index("no login seen")
    o = got["omitted"]
    assert o.startswith('4 addresses · <span class="jw-dim" title="The card keeps ten addresses, the newest; this count may be '
                        'more than were left out, never less">up to 7 more not kept</span> · 64 failed attempts over these 4 · ')
    assert ('3 logins not checked <span title="192.0.2.31, 192.0.2.32, 192.0.2.33">(192.0.2.31, 192.0.2.32, …)</span>'
            in got["many"])                                                        # JUG12: plural said
    assert got["bare"].startswith('2 entries <span class="jw-dim">(1 without an address)</span>')
    assert "failed attempt" not in got["bare"] and "login" not in got["bare"]


def test_a_card_reopened_after_a_judged_one_sums_up_its_own_addresses_only():
    """A card opened after a judged one, on the same VM, rule and source (UND1, r2): it says its own entries, never
    those of the card judged, on the page beside it — nor the judged one the new card's."""
    got = _run(r"""
const old = UND({ id: 'und00000-0', signal_id: 'sig-und-0', status: 'resolved', verdict: 'benign',
  first_seen: '2026-12-16T12:40:00+00:00', last_seen: '2026-12-16T12:44:00+00:00',
  rows: [ROW({ source: '203.0.113.77', attempts: 90, login: 'seen',
               logins: [{ account: 'root', method: 'password', at: '2026-12-16T12:43:00Z' }] }),
         ROW({ source: '192.0.2.50', attempts: 41, login: 'unchecked' })], rows_omitted: 3 });
const now = UND({ rows: [ROW({ source: '203.0.113.77', attempts: 5, login: 'none_seen' })] });
_toJudge = [old, now];
const n = _jcHtml(now, 'list', { line: true });
_jcOpen.add('w|und00000-1'); const nu = _jcHtml(now, 'w', {}); _jcOpen.clear();
const o = _jcHtml(old, 'list', { line: true });
emit(JSON.stringify({ n: src(n), nu, o: src(o) }));""")
    assert got["n"] == ('<b class="jw-name" title="203.0.113.77">203.0.113.77</b> · 5 failed attempts · <span class="jw-dim" '
                        'title="The watch read this VM\'s logins over the rule\'s window: none from this address">'
                        'no login from it seen (checked)</span>')
    for leaked in ("192.0.2.50", "90 failed", "41 failed", "logged in", "root", "not checked", "more not kept", "und-rows"):
        assert leaked not in got["n"] and leaked not in got["nu"], leaked
    o = got["o"]
    assert o.startswith("2 addresses · ") and "131 failed attempts" in o and "logged in" in o and "5 failed" not in o



def test_a_watch_restarted_during_the_card_says_since_never_a_total():
    """M2395: `rows_since` after the card's first detection (the watch restarted) — its entries said as the card's
    whole, a total never true."""
    got = _run(r"""
const two = [ROW({ source: '192.0.2.10' }), ROW({ source: '192.0.2.11', attempts: 5 })];
const S = o => src(_jcHtml(UND(o), 'list', { line: true }));
_jcOpen.add('w|und00000-1');
emit(JSON.stringify({
  one: S({ rows_since: '2026-12-16T13:00:05Z' }), two: S({ rows: two, rows_since: '2026-12-16T13:00:05+00:00', rows_omitted: 2 }),
  whole: S({ rows_since: '2026-12-16T12:58:00+00:00' }), before: S({ rows_since: '2026-12-16T12:00:00Z' }),
  absent: S({ rows_since: undefined }), nul: S({ rows_since: null }),
  unzoned: S({ rows_since: '2026-12-16T13:00:05' }), noFirst: S({ rows_since: '2026-12-16T13:00:05Z', first_seen: '' }),
  junk: S({ rows: two, rows_since: 'later' }),
  detail: _jcHtml(UND({ rows: two, rows_since: '2026-12-16T13:00:05Z', rows_omitted: 2 }), 'w', {}) }));""")
    since = ('<span class="jw-dim" title="The watch restarted during this card\'s life: its addresses are kept since then — '
             'never a total">since 13:00:05 UTC</span>')
    assert got["one"].endswith("no login from it seen (checked)</span> · " + since)
    assert got["two"].startswith("2 addresses " + since + " · ") and "42 failed attempts over these 2" in got["two"]
    for k in ("whole", "before", "absent", "nul"):
        assert "since" not in got[k], k
    for k in ("unzoned", "noFirst", "junk"):
        assert ">since a time not placed</span>" in got[k], k
    assert '<div class="jc-notes-h">the addresses · 2 · ' + since + ' · up to 2 more not kept</div>' in got["detail"]

def test_unfolded_each_address_on_its_line_in_happened_the_graver_first():
    """M2380: the detail in Happened kept in the store's order — the address logged in after the quiet ones."""
    got = _run(r"""
const rows = [ROW({ source: '192.0.2.10', login: 'none_seen' }), ROW({ source: '192.0.2.11', login: 'maybe' }),
              ROW({ source: '192.0.2.12', login: 'not_checked' }), ROW({ source: '192.0.2.13', login: 'unchecked' }),
              ROW({ source: '192.0.2.14', login: 'seen', logins: [], vm: 'vm-db' }), ROW({ source: '192.0.2.15', login: 'none_seen' })];
_jcOpen.add('w|und00000-1');
const u = _jcHtml(UND({ rows, rows_omitted: 2 }), 'w', {});
const hap = u.slice(u.indexOf('<dt>Happened</dt>'));
emit(JSON.stringify({ u, hap, rows: [...hap.matchAll(/<div class="und-row"><b class="jw-name" title="([^"]+)"/g)].map(m => m[1]),
  order: [idx(hap, 'target-note'), idx(hap, 'und-rows'), idx(hap, 'Duplicate of a detection')] }));""")
    assert got["rows"] == ["192.0.2.14", "192.0.2.13", "192.0.2.12", "192.0.2.11", "192.0.2.10", "192.0.2.15"]
    assert '<div class="jc-notes-h">the addresses · 6 · up to 2 more not kept</div>' in got["hap"]
    assert '<span class="jw-dim">· on vm-db</span>' in got["hap"] and "· on vm-web</span>" in got["hap"]
    assert got["order"] == sorted(got["order"]) and -1 not in got["order"]
    # The folded line under the head is kept unfolded too.
    assert '<span class="jw-lab">source</span>6 addresses' in got["u"]


def test_happened_says_together_and_in_order_the_addresses_the_notes_since_the_decision_and_the_enquiry():
    """JUG12 (UND2's relecture, with DOS12): in Happened, unfolded in To judge and in its VM's window, UND2's addresses,
    then the fact and the watch's notes, then the dossier's « since the decision » (DOS11, DOS12), then the enquiry —
    each once, never one in another's place. dossier_card.js and enquiry_card.js run as they are."""
    helpers = _HELPERS.replace("_enquiryNote = c => '', ", "")
    dossier = (STATIC / "dossier_card.js").read_text(encoding="utf-8")
    enquiry = (STATIC / "enquiry_card.js").read_text(encoding="utf-8")
    got = json.loads(js_engine.run(helpers + dossier + enquiry + JU + JC + "\n" + r"""
const c = UND({ rows: [ROW({ source: '192.0.2.10' }), ROW({ source: '192.0.2.14', login: 'unchecked' })],
  explanation: 'Two addresses kept failing on vm-web.',
  reason: 'Duplicate of a detection decided 93 s before. — Investigation incomplete: vault_jobs (en_attente).',
  since_decision: { head: 'since the decision · the dossier, settled 15 min later',
    rows: [{ id: 'vault_jobs', was: 'pending at the decision', said: 'no job of the vault', state: 'vide' }] },
  enquete: { fiche: 'T1110', fin: 'conclu', tours: 2, hypotheses: [], trous: ['vault_activity'], citees: true } });
const hap = h => h.slice(h.indexOf('<dt>Happened</dt>'), h.indexOf('</dd>', h.indexOf('<dt>Happened</dt>') + 1) + 5);
const at = h => ['class="und-rows"', 'class="jc-fact"', 'class="jc-notes"', 'class="dossier-since"', '🔎 enquiry']
  .map(k => [h.indexOf(k), h.split(k).length - 1]);
_jcOpen.add('list|und00000-1'); _jcOpen.add('w|und00000-1');
emit(JSON.stringify({ list: at(hap(_jcHtml(c, 'list', { line: true }))), w: at(hap(_jcHtml(c, 'w', {}))) }));"""))
    for where in ("list", "w"):
        places, counts = zip(*got[where])
        assert counts == (1, 1, 1, 1, 1), where                          # each once
        assert -1 not in places and list(places) == sorted(places), where


def test_decided_for_this_address_another_others_its_action_done_or_not():
    got = _run(r"""
const D = (o, d) => dec(_jcHtml(UND(o, d), 'list', { line: true }));
const two = [ROW({ source: '198.51.100.23' }), ROW({ source: '192.0.2.10' })];
emit(JSON.stringify({
  same: D({}, { address: '203.0.113.77' }), another: D(),
  others: D({ rows: two }), othersOmitted: D({ rows: two, rows_omitted: 3 }),
  sameOmitted: D({ rows_omitted: 1 }, { address: '203.0.113.77' }), anotherOmitted: D({ rows_omitted: 2 }),
  noAddr: D({}, { address: '' }), noAction: D({}, { action: '', executed: false }),
  notDone: D({}, { executed: false }), notDoneStr: D({}, { executed: 'true' }),
  noRows: D({ rows: [] }), none: D({ dedup_of: undefined }), arr: D({ dedup_of: ['x'] }) }));""")
    assert ", for this address: Block suspicious IP — done" in got["same"] and "jw-badge" not in got["same"]
    assert ('<span class="jw-badge jw-amb" title="The decision of before was about another address: nothing was decided '
            'for this one">another address</span>') in got["another"]
    assert ", for <b class=\"jw-name\" title=\"198.51.100.23\">198.51.100.23</b>: Block suspicious IP — done" in got["others"]
    assert ">1 other address</span>" in got["others"]
    assert ">other addresses</span>" in got["othersOmitted"]
    # JUG12 (M2989): entries not kept — « maybe » where the rows kept cannot settle it, never a badge that may be wrong.
    maybe = ('<span class="jw-badge jw-amb" title="The card keeps ten entries, the newest: the address decided may be '
             'among those not kept, or every one not kept may be it — the rows kept cannot tell">')
    assert ", for <b" in got["sameOmitted"] and maybe + "maybe other addresses</span>" in got["sameOmitted"]
    assert maybe + "maybe another address</span>" in got["anotherOmitted"]
    assert ">another address</span>" not in got["anotherOmitted"].replace("maybe another", "")
    assert "maybe" not in got["othersOmitted"] and "maybe" not in got["another"]
    assert "93 s before</span>: Block suspicious IP — done" in got["noAddr"] and "jw-badge" not in got["noAddr"]
    assert ": no action · " in got["noAction"] and "done" not in got["noAction"]
    assert "Block suspicious IP — not done" in got["notDone"] and "Block suspicious IP — not done" in got["notDoneStr"]
    assert got["noRows"].startswith("at 13:01:00 UTC, for <b class=\"jw-name\"") and "jw-badge" not in got["noRows"]
    assert got["none"] == "" and got["arr"] == ""


def test_its_card_on_the_page_judged_out_of_it_or_not_found():
    got = _run(r"""
const D = (o, d) => dec(_jcHtml(UND(o, d), 'list', { line: true }));
const out = {};
out.kept = D();
out.keptJudged = D({ dedup_card: { id: 'dec00000-1', verdict: 'benign', status: 'resolved' } });
out.keptBare = D({ dedup_card: { id: 'dec00000-1' } });
out.lost = D({ dedup_card: null });
out.forged = D({ dedup_card: ['dec00000-1'] });
_escById = { 'dec00000-1': DEC() }; out.byId = D();
_escById = {}; _toJudge = [DEC({ id: 'dec00000-9', verdict: 'true_positive' })]; out.bySignal = D({ dedup_card: null });
_toJudge = [UND({ id: 'und00000-2', signal_id: 'sig-dec-1' }), UND()]; out.neverADuplicate = D({ dedup_card: null });
_toJudge = [DEC({ id: 'und00000-1' })]; out.neverItself = D({ dedup_card: null });
emit(JSON.stringify(out));""")
    assert got["kept"].endswith('· <span class="jw-dim" title="Out of this page: judged, or resolved">its card: pending</span> '
                                '<span class="jw-badge jw-amb" title="The decision of before was about another address: '
                                'nothing was decided for this one">another address</span>')
    assert ">its card: judged benign</span>" in got["keptJudged"]
    assert ">its card: resolved</span>" in got["keptBare"]
    assert ('<span class="jw-dim" title="No card carries its signal: a decision without an action writes none, a card '
            'folded into an earlier one keeps that one&#39;s signal, a store purged lost it">its card: not found</span>'
            ) in got["lost"]
    assert "its card: not found" in got["forged"]
    assert ('<button type="button" class="jc-more und-link" data-on-click="openJudgeLine" data-click-args="[&quot;dec00000-1&quot;]" '
            'title="Open the card of that decision, in its VM\'s window">▸ its card</button>') in got["byId"]
    assert "its card: " not in got["byId"]
    assert '[&quot;dec00000-9&quot;]' in got["bySignal"] and "(judged true_positive)</span>" in got["bySignal"]
    assert "its card: not found" in got["neverADuplicate"] and "its card: not found" in got["neverItself"]


def test_a_time_not_placed_never_a_number():
    """M2381: a decision's time on another clock (1970, the monotonic one) said « … before » — a number never true."""
    got = _run(r"""
const D = (o, d) => dec(_jcHtml(UND(o, d), 'list', { line: true }));
emit(JSON.stringify({
  mono: D({}, { at: '1970-01-01T00:12:30+00:00' }), after: D({}, { at: '2026-12-16T13:05:00+00:00' }),
  dayOld: D({}, { at: '2026-12-15T13:00:00+00:00' }), noLast: D({ last_seen: '', first_seen: '' }),
  firstOnly: D({ last_seen: '' }, { at: '2026-12-16T12:57:00Z' }),
  unzoned: D({}, { at: '2026-12-16T13:00:00' }), empty: D({}, { at: '' }), junk: D({}, { at: 'yesterday' }),
  ceiling: D({ rows: [ROW({ kind: 'ceiling' })] }), minutes: D({}, { at: '2026-12-16T12:58:30Z' }),
  edge: D({}, { at: '2026-12-16T13:00:34Z' }) }));""")
    nope = '<span class="jw-dim" title="Its time does not fall in the day before this card\'s latest detection">at a time not placed</span>'
    for k in ("mono", "after", "dayOld", "noLast"):
        assert got[k].startswith(nope), k
        assert not re.search(r"\d+ (s|min) before", got[k]), k
    assert "60 s before" in got["firstOnly"]
    for k in ("unzoned", "empty", "junk"):
        assert got[k].startswith('<span class="jw-dim">at a time not said</span>'), k
    assert got["ceiling"].startswith("at 13:01:00 UTC, for")
    assert ">4 min before</span>" in got["minutes"] and ">119 s before</span>" in got["edge"]


def test_a_card_from_before_und1_or_of_another_kind_is_drawn_as_before():
    cards = ("UND({ rows: undefined, rows_omitted: undefined, dedup_of: undefined, dedup_card: undefined })",
             "UND({ rows: 'x' })", "UND({ escalation_type: 'mode_hold' })", "UND({ rows: undefined })")
    body = "const out = [];\n" + "".join(
        f"out.push(_jcHtml({c}, 'list', {{ line: true }})); _jcOpen.add('w|und00000-1'); out.push(_jcHtml({c}, 'w', {{}})); _jcOpen.clear();\n"
        for c in cards) + "emit(JSON.stringify(out));"
    with_und, without = _run(body), _run(body, und=False)
    assert with_und == without
    assert not any("und-" in h for h in with_und)


def test_everything_from_the_store_is_escaped():
    got = _run(r"""
const E = '""" + EVIL + r"""';
const rows = [ROW({ source: E, vm: E, login: 'seen', logins: [{ account: E, method: E, at: E }], attempts: E }),
              ROW({ source: '192.0.2.10', login: E })];
const c = UND({ rows, rows_omitted: E }, { address: E, action: E, at: E, signal_id: E });
c.dedup_card = { id: E, verdict: E, status: E };
_jcOpen.add('w|und00000-1');
emit(JSON.stringify([_jcHtml(c, 'list', { line: true }), _jcHtml(c, 'w', {}),
  _jcHtml(UND({ rows: [ROW({ source: E, login: E })] }, { address: E }), 'list', { line: true })]));""")
    for h in got:
        assert "<img" not in h and "onerror=alert(1)>" not in h.replace("&lt;img src=x onerror=alert(1)&gt;", "")


def test_the_sky_keeps_the_source_line_the_page_loads_its_script_before_the_card():
    """The sky's narrow list keeps a card's head and the lines judge-target: source, there; decided, in its window."""
    assert "body.sky-full #judge-list .judge-item > :not(.judge-head):not(.judge-target) { display: none; }" in HTML
    got = _run(r"""emit(JSON.stringify(_jcHtml(UND(), 'list', { line: true })));""")
    kept = re.findall(r'<div class="judge-why judge-target[^"]*"><span class="jw-lab">(\w+)</span>', got)
    assert kept == ["source"]
    i = {s: HTML.index(f'<script src="/static/{s}.js">') for s in ("judge_who", "judge_undecided", "judge_card")}
    assert i["judge_who"] < i["judge_undecided"] < i["judge_card"]
    for rule in (".und-line .jc-more", ".und-rows", ".und-row"):
        assert rule in HTML, rule
