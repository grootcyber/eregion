"""JUG6 (#1304; Jonathan 29/11, on a mockup, one question at a time): a card to judge, drawn one way wherever it is
judged — its VM's window (« details ») and the To judge list (« La même carte partout »).

What helps the operator answer, the four aids taken (« Les quatre »): the card's question in plain words, by what
Glorfindel did on it; a « Glorfindel » line even when it did nothing; under each answer's name what it means for this
card (a phone has no hover); its rule's record, as the report counts it. Its answers in one row: the verdicts, then
past a rule what does not judge now — Ack (seen, judged later: it stays to judge) and Skip (never judged, never a
verdict). Folded, its head, its question and its answers; « ▸ more » unfolds Happened, Glorfindel, To check, Helps.
Everything from the store through _attr (#254). « Ça fait toute la différence sur l'adoption » (Jonathan, 29/11).

Run as it is, in Node or a headless Chromium (tests/unit/js_engine.py): judge_card.js on the page's own helpers.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JC = (STATIC / "judge_card.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")

_HELPERS = js_engine.take(JS, "_attr", "_on", "ACTION_LABELS", "ACTION_LABELS_VERB", "actionLabelVerb", "ESC_LABELS",
                          "escLabel", "_heldWord", "_isExecuted", "_executedDetail", "_ceilingOf", "_ceilingNote",
                          "_cardSteps", "_looseSteps", "_cardQuery", "_proposedLine", "_UNTIMED") + r"""
const _relTime = iso => 'at ' + iso, escTitle = c => c.title || 'Detection';
const _unattributed = c => null, _unattributedTxt = u => 'not attributed', _targetOf = c => c.target || null;
const _TARGET_KINDS = { control_plane: 'control plane', identity: 'identity' }, _isAnchored = c => false;
const _DETECTION_ONLY = new Set(['control_plane_change']), _FILED_BEFORE = 'filed before AL1c';
const _targetNote = (c, vm) => '', _enquiryNote = c => '', _identityPlan = c => '<i>plan</i>';
"""


def _run(body: str):
    return json.loads(js_engine.run(_HELPERS + JC + "\n" + body))


# What a card's answers are, as a click reads them: [action, args, label, meaning].
_ANSWERS = r"""
const answers = html => [...html.matchAll(/<button[^>]*data-on-click="(\w+)" data-click-args="([^"]*)">([^<]*)<small>([^<]*)<\/small>/g)]
  .map(m => [m[1], JSON.parse(m[2].replace(/&quot;/g, '"')), m[3], m[4].replace(/&#39;/g, "'")]);
"""


def test_each_card_asks_its_question_by_what_glorfindel_did_on_it():
    """M8354: the question that never says what was done — an isolation taken alone asked « a real threat? »."""
    got = _run("emit(JSON.stringify([" + ", ".join([
        "_jcQuestion({ escalation_type: 'autonomous_action', action: 'isolate_vm' })",
        "_jcQuestion({ escalation_type: 'autonomous_action', action: 'block_suspicious_ip' })",
        "_jcQuestion({ escalation_type: 'autonomous_action', action: 'snapshot' })",
        "_jcQuestion({ escalation_type: 'mode_hold', action: 'isolate_vm' })",
        "_jcQuestion({ escalation_type: 'control_plane_change', action: '' })",
        "_jcQuestion({ escalation_type: 'autonomous_action', action: '__proto__' })"]) + "]));")
    assert got == ["Was isolating it right?", "Was blocking it right?", "Was acting alone right?",
                   "Was “Isolate VM” the right recommendation?", "Was this a real threat, worth a card?",
                   "Was acting alone right?"]


def test_the_answers_in_one_row_each_saying_what_it_means_ack_and_skip_past_the_rule():
    """M8355: an answer without its meaning under its name. M8356: the Ack taken out of the row. M8357: the Skip that
    sends a verdict. The verdicts keep their names (Discord, the CLI, the report)."""
    got = _run(_ANSWERS + r"""
const detected = _jcAnswers({ id: 'd1', action: '' }, 'w'), done = _jcAnswers({ id: 'x1', escalation_type: 'autonomous_action', action: 'isolate_vm', gesture: true }, 'list');
emit(JSON.stringify({ detected: answers(detected), done: answers(done),
  sep: detected.indexOf('jc-sep') > detected.indexOf('? Unsure') && detected.indexOf('jc-sep') < detected.indexOf('⏸ Ack'),
  notes: [detected.match(/<input id="([^"]+)"/)[1], done.match(/<input id="([^"]+)"/)[1]] }));""")
    assert got["detected"] == [
        ["judgeIn", ["w", "d1", "right"], "✓ Right", "real threat"],
        ["judgeIn", ["w", "d1", "wrong", "false_alarm"], "✗ False alarm", "nothing happened"],
        ["judgeIn", ["w", "d1", "unsure"], "? Unsure", "can't tell"],
        ["ackIn", ["w", "d1"], "⏸ Ack", "seen, judge later"],
        ["skipIn", ["w", "d1"], "↷ Skip", "won't judge"]]
    assert [a[2:] for a in got["done"]] == [
        ["✓ Right", "good call"], ["✗ False alarm", "nothing happened"], ["✗ Too strong", "real, but too much"],
        ["? Unsure", "can't tell"], ["⏸ Ack", "seen, judge later"], ["↷ Skip", "won't judge"]]
    assert got["sep"] is True
    assert got["notes"] == ["judge-note-w-d1", "judge-note-x1"]           # the list's note keeps its id of before (JUG3)


def test_a_card_acknowledged_says_so_in_its_acks_place():
    """M8358: an acknowledged card offered its Ack again — the operator unsure it was seen."""
    got = _run(_ANSWERS + r"""
const html = _jcAnswers({ id: 'a1', status: 'resolved' }, 'w');
emit(JSON.stringify([answers(html).map(a => a[0]), html.includes('✓ Acknowledged<small>still to judge</small>')]));""")
    assert got == [["judgeIn", "judgeIn", "judgeIn", "skipIn"], True]


def test_the_rules_record_said_as_the_report_counts_it_never_judged_for_the_operator():
    """M8359: the record that adds the unjudged to the verdicts — « 8 right » of five."""
    got = _run("emit(JSON.stringify([" + ", ".join([
        "_jcRecord({ right: 5, wrong: 1, unsure: 0, unjudged: 3 })",
        "_jcRecord({ right: 0, wrong: 0, unsure: 0, unjudged: 2 })",
        "_jcRecord(null)", "_jcRecord('5 right')",
        "_jcRecord({ right: '<b>9</b>', wrong: 1, unsure: 0 })"]) + "]));")
    strip = [re.sub(r"<[^>]+>", "", g) for g in got]
    assert strip == ["this rule so far: 5 right · 1 wrong · 0 unsure", "this rule: never judged yet", "", "",
                     "this rule: never judged yet"]
    assert "<b>9" not in got[4]                                         # a count is a number, never a text


def test_glorfindel_says_what_it_did_even_nothing():
    """M8360: a detection that says nothing of Glorfindel — the operator left to guess whether it acted."""
    got = _run(r"""emit(JSON.stringify([
  _jcGlorfindel({ action: '', escalation_type: 'control_plane_change' }, false),
  _jcGlorfindel({ action: 'isolate_vm', escalation_type: 'mode_hold', confidence: 0.88 }, false),
  _jcGlorfindel({ action: 'isolate_vm', escalation_type: 'mode_hold' }, true),
  _jcGlorfindel({ action: 'isolate_vm', escalation_type: 'autonomous_action', executed: { mode: 'non_disruptive', verification: { verified: true, method: 'nsg_check' } } }, false)]));""")
    assert got[0] == "Did nothing: this card only detects — no action taken, none proposed."
    assert got[1] == "Recommended “Isolate VM” (88%) — not done: pending approval."
    assert got[2] == "Recommended “Isolate VM” — not done: out of reach: detect only."
    assert "✓ done alone · mode non_disruptive · verified · nsg_check" in got[3]


def test_folded_the_head_the_question_and_the_answers_unfolded_what_is_known_ranged():
    """M8361: « ▸ more » that unfolds nothing. Unfolded: Happened, Glorfindel, To check (its steps), Helps."""
    got = _run(r"""
const c = { id: 'c1', action: '', title: 'Run Command by another caller', reason: 'a Run Command ran', explanation: 'by another caller',
            suggested_steps: ['who ran it, in the activity log'], exercise: true, exercise_run: 'run-1',
            recurrence: { previous: 2, last_seen: 'yesterday', last_verdict: 'right' }, rule_record: { right: 5, wrong: 1, unsure: 0, unjudged: 1 } };
const folded = _jcHtml(c, 'w', {});
_jcOpen.add('w|c1');
const open = _jcHtml(c, 'w', {});
const dts = html => [...html.matchAll(/<dt>([^<]+)<\/dt>/g)].map(m => m[1]);
emit(JSON.stringify({ folded: [dts(folded), folded.includes('▸ more'), folded.includes('jc-gist'), folded.includes('Was this a real threat, worth a card?')],
  open: [dts(open), open.includes('▾ less'), open.includes('• who ran it, in the activity log'), open.includes('↻ same IP seen 2× in 7 days, last at yesterday, judged right'),
         open.includes('this rule so far: 5 right · 1 wrong · 0 unsure'), open.includes('run <a href="/runs/run-1"'), open.includes('Was this a real threat, worth a card?')] }));""")
    assert got["folded"] == [[], True, True, True]
    assert got["open"] == [["Happened", "Glorfindel", "To check", "Helps"], True, True, True, True, True, True]


def test_the_list_line_opens_its_vms_window_the_windows_card_does_not():
    """The list's card keeps its id (judge-<id>: ?card=, JUG3) and its target under its head; a click on it opens its
    VM's window (openJudgeLine). In the window, the card is jc-<id>, and opens nothing."""
    got = _run(r"""
const c = { id: 'l1', action: 'block_suspicious_ip', action_params: { ip: '203.0.113.7', port: 22 }, confidence: 0.9, rule_name: 'ssh-brute-force', ttp: 'T1110', resource_id: '/x/vm-web' };
const line = _jcHtml(c, 'list', { line: true, pick: 'pickJudge', picked: true }), win = _jcHtml(c, 'w', { pick: 'pickGroup' });
emit(JSON.stringify({ line: [line.startsWith('<div class="judge-item jc disruptive picked" id="judge-l1" data-on-click="openJudgeLine"'), line.includes('judge-target'),
                             line.includes('data-on-change="pickJudge"'), line.includes('Block suspicious IP 203.0.113.7:22 90%')],
                      win: [win.includes('id="jc-l1">'), win.includes('openJudgeLine'), win.includes('judge-target'), win.includes('data-on-change="pickGroup"'), win.includes('T1110')] }));""")
    assert got["line"] == [True, True, True, True]
    assert got["win"] == [True, False, False, True, True]


def test_a_card_out_of_to_judge_says_why_in_place_of_its_answers():
    got = _run(r"""
const pending = _jcHtml({ id: 'p1', status: 'pending', verdict: 'right' }, 'w', { judged: 'judged: right' });
const done = _jcHtml({ id: 'p2', status: 'resolved' }, 'w', { judged: 'skipped — never judged' });
emit(JSON.stringify([pending.includes('judged: right <button'), pending.includes('data-on-click="ackIn"'), pending.includes('judgeIn'),
                     done.includes('skipped — never judged</div>'), done.includes('ackIn')]));""")
    assert got == [True, True, False, True, False]


def test_a_proposed_verdict_on_its_card_confirms_with_that_places_note():
    """VP1: the verdict a drill proposes, above the question; its Confirm takes the note of the place it is drawn in."""
    got = _run(r"""
const c = { id: 'v1', exercise: true, proposed_verdict: { verdict: 'right', drill: 'drill-ssh', rule: 'ssh-brute-force', after_s: 12, within_s: 60 } };
const html = _jcHtml(c, 'w', {});
emit(JSON.stringify([html.indexOf('⚖ proposed') < html.indexOf('jc-q'), (html.match(/data-on-click="confirmProposedIn" data-click-args="([^"]*)"/) || [])[1],
                     html.includes('data-on-click="refuseProposed"'), html.includes('FromModal')]));""")
    assert got == [True, "[&quot;w&quot;,&quot;v1&quot;]", True, False]


def test_what_the_store_holds_is_never_written_raw():
    """#254: a name from outside — an Entra application's, a rule's, the model's words — never runs in the console."""
    bad = "<img src=x onerror=alert(1)>"
    got = _run(r"""
const bad = '""" + bad + r"""';
const c = { id: bad, action: '', title: bad, reason: bad, explanation: bad, suggested_steps: [bad], ttp: bad, severity: bad, exercise: true, exercise_run: bad,
            recurrence: { previous: bad, last_seen: bad, last_verdict: bad }, rule_name: bad, resource_id: bad, action_params: { ip: bad } };
_jcOpen.add('list|' + bad);
emit(JSON.stringify([_jcHtml(c, 'list', { line: true, pick: 'pickJudge' }), _jcHtml(c, 'w', { judged: bad })]));""")
    for html in got:
        assert "<img" not in html, html
        assert "&lt;img src=x onerror=alert(1)&gt;" in html


def test_a_card_whose_time_cannot_be_read_says_it_and_dates_nothing():
    """VP1c: a card's time without a time zone — never dated by a guess; said, to judge all the same."""
    got = _run(r"""
const html = _jcHtml({ id: 't1', time_unreadable: true, first_seen: '2026-11-19T10:00:00' }, 'list', { line: true });
emit(JSON.stringify([html.includes('⚠ time unreadable — judge it all the same'), html.includes('at 2026-11-19')]));""")
    assert got == [True, False]


def test_a_groups_gesture_only_while_one_of_its_cards_waits_aimed_at_it():
    """JUG6 review: a group made only of acknowledged cards, still to judge, offered its Snapshot — which would really
    run. Its gesture only while a card of it still waits (the state's), aimed at that card; its Cmd too."""
    got = json.loads(js_engine.run(js_engine.take(JS, "_attr", "_on", "_escGroupGestures") + r"""
const _escById = { p1: { id: 'p1' } }, _isDecisionCard = e => true, _isHeld = e => e.held, _isSnapshotPending = e => e.snap;
const acked = { id: 'a1', snap: true }, waiting = { id: 'p1', held: true };
emit(JSON.stringify({ acked: _escGroupGestures([acked], 'k', 'vm-1'),
                      mixed: [..._escGroupGestures([{ id: 'a1', held: true }, waiting], 'k', 'vm-1').matchAll(/data-on-click="(\w+)" data-click-args="([^"]*)"/g)].map(m => [m[1], m[2].replace(/&quot;/g, '"')]) }));"""))
    assert got["acked"] == ""                                        # no Snapshot, no Cmd: nothing waits there
    assert got["mixed"] == [["approveActionAndClose", '["p1","vm-1"]'], ["openCommandModal", '["p1","k"]']]



# ── JUG9: Happened says a detection's words once ─────────────────────────────────────────────────────────────────────
_SAID_TWICE = r"""
const what = 'Rule deny-inbound on nsg-web written by user@example.com from 203.0.113.7.';
const cp = { id: 'cp1', action: '', escalation_type: 'control_plane_change', title: 'NSG changed outside Glorfindel',
             explanation: what, reason: what + ' Severity: high. Detection only: no autonomous action on the control plane — a decision of the code, with no call to the model; human review.' };
const other = { id: 'm1', action: 'isolate_vm', confidence: 0.9, title: 'Ransomware', reason: 'Massive disk writes on vm-web.',
                explanation: 'The model: writes of 74 MB/s, three times the week before.' };
const same = { id: 's1', action: '', title: 'Run Command', reason: 'a Run Command ran', explanation: 'a Run Command ran' };
const happened = html => html.split('<dt>Happened</dt><dd>')[1].split('</dd>')[0];
const count = (html, text) => happened(html).split(text).length - 1;
"""


def test_happened_says_a_detections_words_once():
    """JUG9 (Jonathan 16/12, « NSG changed outside Glorfindel »): the reason holds the explanation and adds its
    severity — the grey line goes; an explanation the reason does not hold stays; the same text, once (as before)."""
    got = _run(_SAID_TWICE + r"""
for (const c of [cp, other, same]) _jcOpen.add('w|' + c.id);
const [a, b, s] = [cp, other, same].map(c => _jcHtml(c, 'w', {}));
emit(JSON.stringify({ cp: [count(a, what), happened(a).includes('jc-dim')],
                      other: [count(b, other.explanation), happened(b).includes('<div class="jc-dim">The model: writes of 74 MB/s')],
                      same: [count(s, 'a Run Command ran'), happened(s).includes('jc-dim')] }));""")
    assert got["cp"] == [1, False]
    assert got["other"] == [1, True]
    assert got["same"] == [1, False]


def test_a_cards_body_in_its_window_says_them_once_too():
    """The same in a tile's details (`_cardBody`, glorfindel.js): a card of the control plane, its words once; a
    different explanation, under its reason."""
    body = js_engine.take(JS, "_attr", "_cardBody") + r"""
const _targetNote = () => '', _ceilingNote = () => '', _auditHintNote = () => '', _executedDetail = () => '';
""" + _SAID_TWICE + r"""
const n = (html, text) => html.split(text).length - 1;
emit(JSON.stringify([n(_cardBody(cp, 'vm-web'), what), n(_cardBody(other, 'vm-web'), other.explanation),
                     n(_cardBody(same, 'vm-web'), 'a Run Command ran')]));"""
    assert json.loads(js_engine.run(body)) == [1, 1, 1]
