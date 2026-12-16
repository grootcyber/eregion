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
    """M8361: « ▸ more » that unfolds nothing. Unfolded: Glorfindel, Happened (JUG10: Glorfindel first), To check (its
    steps), Helps."""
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
    assert got["open"] == [["Glorfindel", "Happened", "To check", "Helps"], True, True, True, True, True, True]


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
    severity — the grey line goes; an explanation the reason does not hold stays (JUG10: first, the fact); the same
    text, once (as before)."""
    got = _run(_SAID_TWICE + r"""
for (const c of [cp, other, same]) _jcOpen.add('w|' + c.id);
const [a, b, s] = [cp, other, same].map(c => _jcHtml(c, 'w', {}));
emit(JSON.stringify({ cp: [count(a, what), happened(a).includes('jc-fact')],
                      other: [count(b, other.explanation), happened(b).startsWith('<div class="jc-fact">The model: writes of 74 MB/s')],
                      same: [count(s, 'a Run Command ran'), happened(s).includes('jc-fact')] }));""")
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


# ── JUG10: a card that reads ─────────────────────────────────────────────────────────────────────────────────────────
# The card of ephemeral-b (Jonathan 16/12), its names generic: a rule's ceiling, an enquiry unfinished, a grave
# technique, a low confidence — four notes the watch glued (« . — »), one « — » inside a note; the fact apart.
_HELD = r"""
const notes = [
  "Plafond de la règle « ransomware-disk-write » : elle ne prouve qu'un débit d'écriture soutenu. Ramené à 'snapshot' — 'isolate_vm' reste un choix humain.",
  "Enquête incomplète : 2 lecture(s) encore en attente (vault_jobs (en_attente)) — rien n'en est dit. Relire ces lectures avant d'agir.",
  "Technique grave (T1486) : la décision ne contient pas ('snapshot') — la carte propose 'isolate_vm'.",
  "Low confidence (62%) — human review required"];
const held = { id: 'h1', action: 'snapshot', escalation_type: 'mode_hold', confidence: 0.62, ttp: 'T1486',
               reason: notes.join(' — '),
               explanation: "Le débit disque est passé de ~0,2 Mo/s à un pic de 66,4 Mo/s sur vm-web. Ni confirmé ni écarté." };
const happened = html => html.split('<dt>Happened</dt><dd>')[1].split('</dd>')[0];
const texts = (html, cls) => [...html.matchAll(new RegExp(`<div class="${cls}">([^<]*)</div>`, 'g'))].map(m => m[1].replace(/&#39;/g, "'"));
"""


def test_the_watchs_notes_one_by_one_where_it_glued_them():
    """M2258: a reason of four notes, one block again. A « — » inside a note never cuts it; a reason without the glue
    (or after it, a lower case) is one note."""
    got = _run(_HELD + r"""emit(JSON.stringify([_jcNotes(held.reason), _jcNotes('One thing. — then a lower case'),
  _jcNotes('NSG changed — by a user'), _jcNotes(''), _jcNotes(undefined)]));""")
    assert got[0] == [
        "Plafond de la règle « ransomware-disk-write » : elle ne prouve qu'un débit d'écriture soutenu. Ramené à 'snapshot' — 'isolate_vm' reste un choix humain.",
        "Enquête incomplète : 2 lecture(s) encore en attente (vault_jobs (en_attente)) — rien n'en est dit. Relire ces lectures avant d'agir.",
        "Technique grave (T1486) : la décision ne contient pas ('snapshot') — la carte propose 'isolate_vm'.",
        "Low confidence (62%) — human review required"]
    assert got[1:] == [["One thing. — then a lower case"], ["NSG changed — by a user"], [], []]


def test_unfolded_glorfindel_first_happened_the_fact_then_the_notes_the_dossier_folded():
    """JUG10 (Jonathan 16/12, « sections happened illisible », and Glorfindel under it). M2252: Happened above
    Glorfindel again. Happened: the fact first, then the watch's notes, one a line, counted; « ▸ all » shows them in
    full, wherever the card is drawn (_jcNotesOpen, by its id)."""
    got = _run(_HELD + r"""
_jcOpen.add('w|h1');
const before = _jcHtml(held, 'w', {});
_jcNotesFold('h1');
const all = _jcHtml(held, 'w', {});
_jcOpen.add('list|h1');
const list = _jcHtml(held, 'list', { line: true });
emit(JSON.stringify({ order: [before.indexOf('<dt>Glorfindel</dt>') < before.indexOf('<dt>Happened</dt>')],
  fact: [happened(before).startsWith('<div class="jc-fact">Le débit disque est passé'), texts(happened(before), 'jc-note')],
  head: [happened(before).includes("the watch's notes · 4<button"), happened(before).includes('data-on-click="judgeNotes" data-click-args="[&quot;h1&quot;]"'),
         happened(before).includes('▸ all'), happened(before).includes('jc-notes full')],
  all: [happened(all).includes('<div class="jc-notes full">'), happened(all).includes('▾ shorter'), happened(list).includes('<div class="jc-notes full">')] }));""")
    assert got["order"] == [True]
    assert got["fact"][0] is True
    assert len(got["fact"][1]) == 4 and got["fact"][1][3] == "Low confidence (62%) — human review required"
    assert got["head"] == [True, True, True, False]
    assert got["all"] == [True, True, True]


def test_a_reason_without_a_fact_apart_stays_as_it_is_a_single_note_counted_as_one():
    """A card of the control plane (its reason holds its explanation, JUG9) and a card without explanation: the reason
    as before, no notes. A fact with a one-note reason: « the watch's note · 1 »."""
    got = _run(_HELD + _SAID_TWICE.replace("const happened", "const _h") + r"""
for (const c of [cp, same]) _jcOpen.add('w|' + c.id);
const one = { id: 'o1', action: '', reason: 'Low confidence (40%) — human review required', explanation: 'A shell ran as root.' };
_jcOpen.add('w|o1');
emit(JSON.stringify([happened(_jcHtml(cp, 'w', {})), happened(_jcHtml(same, 'w', {})), happened(_jcHtml(one, 'w', {}))]));""")
    assert got[0] == "<div>" + "Rule deny-inbound on nsg-web written by user@example.com from 203.0.113.7. Severity: high. Detection only: no autonomous action on the control plane — a decision of the code, with no call to the model; human review." + "</div>"
    assert got[1] == "<div>a Run Command ran</div>"
    assert "the watch's note · 1<button" in got[2] and got[2].startswith('<div class="jc-fact">A shell ran as root.</div>')


def test_folded_the_card_says_the_fact_not_the_first_note():
    """M2259: folded, the card said the watch's first note — a rule's ceiling — and the fact only in its title. The
    fact when said apart, the reason in its title; else the reason, as before."""
    got = _run(_HELD + _SAID_TWICE.replace("const happened", "const _h") + r"""
const gist = html => html.match(/<div class="judge-why jc-gist" title="([^"]*)">([^<]*)<\/div>/).slice(1).map(t => t.replace(/&#39;/g, "'"));
emit(JSON.stringify([gist(_jcHtml(held, 'w', {})), gist(_jcHtml(cp, 'list', { line: true }))]));""")
    assert got[0][1].startswith("Le débit disque est passé") and got[0][0].startswith("Plafond de la règle")
    assert got[1][1].startswith("Rule deny-inbound") and "Severity: high" in got[1][1]


def test_less_at_the_top_too_and_the_operators_fold_kept_whatever_the_way():
    """JUG10 (Jonathan 16/12: « le bouton less est tout en bas » ; folded, closed, opened again by Details it stayed
    folded, by To judge it unfolded again). M2254: « ▾ less » at the bottom only. M2255: a line of To judge unfolds a
    card the operator folded. M2256: « ▾ less » that forgets it was the operator's. A card never opened, unfolded by
    To judge (decision 2)."""
    got = _run(_HELD + r"""
const open = id => _jcOpen.has('w|' + id);
_jcFocus('h1'); const first = open('h1');
const html = _jcHtml(held, 'w', {});
_jcFold('w', 'h1'); const folded = open('h1'), foldedHtml = _jcHtml(held, 'w', {});
_jcFocus('h1'); const byToJudge = open('h1');
_jcFold('w', 'h1'); _jcFocus('h1'); const again = open('h1');
_jcFocus('n1'); const never = open('n1');
_jcOpen.add('list|t1'); const line = _jcHtml({ id: 't1', reason: 'r' }, 'list', { line: true });
emit(JSON.stringify({ path: [first, folded, byToJudge, again, never],
  less: [html.split('▾ less').length - 1, html.indexOf('▾ less') < html.indexOf('<dl class="jc-kv">'),
         line.indexOf('judge-target') < line.indexOf('▾ less'), line.indexOf('▾ less') < line.indexOf('<dl class="jc-kv">')],
  folded: [foldedHtml.split('▾ less').length - 1, foldedHtml.includes('▸ more')] }));""")
    assert got["path"] == [True, False, False, True, True]
    assert got["less"] == [2, True, True, True]
    assert got["folded"] == [0, True]


def test_the_page_opens_its_window_by_the_operators_fold_and_shows_the_notes_in_full():
    """M2257: showEscModal unfolding the card it opens on, whatever the operator folded. The page's actions: « ▸ more »
    / « ▾ less » by _jcFold, « ▸ all » by _jcNotesFold, both lists redrawn."""
    assert "  if (focusId) _jcFocus(focusId);\n" in JS and "_jcOpen.add('w|' + focusId)" not in JS
    assert "  judgeMore(where, id) { _jcFold(where, id); if (where === 'list') renderToJudge(); else _escWindowAgain(); }," in JS
    assert "  judgeNotes(id) { if (typeof id !== 'string') return; _jcNotesFold(id); renderToJudge(); _escWindowAgain(); }," in JS


# ── JUG11: the relectures' remarks of JUG9 and JUG10 ─────────────────────────────────────────────────────────────────
def test_an_explanation_with_spaces_on_its_edges_is_still_said_once():
    """M1602 (the card), M1604 (a tile's details, `_cardBody`): an explanation the reason holds, but with a space or a
    line feed on its edges, said twice again. The fact said apart is trimmed; an explanation of spaces only, nothing."""
    got = _run(_SAID_TWICE + r"""
const padded = Object.assign({}, cp, { id: 'p1', explanation: '  ' + what + '\n' });
const spaced = Object.assign({}, other, { id: 'p2', explanation: ' ' + other.explanation + ' ' });
const blank = Object.assign({}, other, { id: 'p3', explanation: '   ' });
for (const c of [padded, spaced, blank]) _jcOpen.add('w|' + c.id);
const [a, b, z] = [padded, spaced, blank].map(c => happened(_jcHtml(c, 'w', {})));
emit(JSON.stringify({ padded: [a.split(what).length - 1, a.includes('jc-fact')],
                      spaced: b.startsWith('<div class="jc-fact">The model: writes of 74 MB/s, three times the week before.</div>'),
                      blank: z }));""")
    assert got["padded"] == [1, False]
    assert got["spaced"] is True
    assert got["blank"] == "<div>Massive disk writes on vm-web.</div>"
    body = js_engine.take(JS, "_attr", "_cardBody") + r"""
const _targetNote = () => '', _ceilingNote = () => '', _auditHintNote = () => '', _executedDetail = () => '';
""" + _SAID_TWICE + r"""
emit(JSON.stringify(_cardBody(Object.assign({}, cp, { explanation: '  ' + what + '\n' }), 'vm-web').split(what).length - 1));"""
    assert json.loads(js_engine.run(body)) == 1


def test_a_quotation_holding_the_glue_is_cut_there_too_its_text_whole_and_in_order():
    """A limit kept (the relecture of JUG10): the reason is cut wherever « . — » then a capital stands, a quotation's
    inside too — never rewritten: its notes joined again give it back, in its order."""
    reason = ("Le modèle cite « Le disque s'emballe. — Écrit par l'agent » ici. — "
              "Low confidence (40%) — human review required")
    got = _run(f"emit(JSON.stringify(_jcNotes({json.dumps(reason)})));")
    assert got == ["Le modèle cite « Le disque s'emballe.", "Écrit par l'agent » ici.",
                   "Low confidence (40%) — human review required"]
    assert " — ".join(got) == reason


# The notes of a card as the page lays them out: a box, its « ▸ all », its notes' heights (shown, whole).
_FIT = r"""
const box = (full, hs) => {
  const more = { hidden: 'as drawn' }, notes = hs.map(([c, s]) => ({ clientHeight: c, scrollHeight: s }));
  return { more, notes, classList: { contains: k => k === 'full' && full },
           querySelector: q => (q === '.jc-notes-h .jc-more' ? more : null),
           querySelectorAll: q => (q === '.jc-note' ? notes : []) };
};
const boxes = { holds: box(false, [[30, 30], [15, 15]]), cut: box(false, [[30, 30], [30, 62]]),
                subpixel: box(false, [[30, 30.5]]), full: box(true, [[60, 60]]), unlaid: box(false, [[0, 0], [0, 0]]),
                empty: box(false, []) };
const root = { querySelectorAll: q => (q === '.jc-notes' ? Object.values(boxes) : []) };
const shown = () => Object.fromEntries(Object.entries(boxes).map(([k, b]) => [k, b.more.hidden]));
"""


def test_all_only_where_a_note_is_cut_measured_once_drawn():
    """JUG11 (the relecture of JUG10: « ▸ all » on notes that all held in their two lines showed nothing more). M1605:
    « ▸ all » always shown. Measured in the page, two lines depending on its width: hidden where every note holds,
    shown again where one is cut (a window narrowed); in full, not laid out (a tab hidden), as drawn."""
    got = _run(_FIT + r"""
_jcNotesFit(root); const first = shown();
boxes.holds.notes[1].scrollHeight = 45; _jcNotesFit(root); const narrowed = shown();
_jcNotesFit(null); _jcNotesFit({});
emit(JSON.stringify({ first, narrowed }));""")
    assert got["first"] == {"holds": True, "cut": False, "subpixel": True, "full": "as drawn", "unlaid": "as drawn",
                            "empty": "as drawn"}
    assert got["narrowed"]["holds"] is False


def test_notes_drawn_are_measured_once_a_frame_and_again_on_a_resize():
    """Whichever way a card is drawn (To judge, its VM's window), its notes ask to be measured once the page drew them:
    one frame for all the cards drawn together; none for a card without notes."""
    got = _run(_HELD + _SAID_TWICE.replace("const happened", "const _h") + r"""
const frames = [];
globalThis.requestAnimationFrame = f => { frames.push(f); return frames.length; };
_jcOpen.add('w|h1'); _jcOpen.add('list|h1');
_jcHtml(held, 'w', {}); _jcHtml(held, 'list', { line: true }); const together = frames.length;
frames[0](); _jcHtml(held, 'w', {}); const next = frames.length;
frames[1](); _jcOpen.add('w|cp1'); _jcHtml(cp, 'w', {}); const without = frames.length;
emit(JSON.stringify([together, next, without]));""")
    assert got == [1, 2, 2]
    assert "  window.addEventListener('resize', _jcFitSoon);\n" in JC


def test_every_box_read_before_any_all_is_written():
    """M4558 (JUG12, the relecture of JUG11): a write between two reads lays the page out again, box by box, in a long To
    judge list. Each read of a note's height and each write of a « ▸ all » noted in order: every read comes first."""
    got = _run(r"""
const log = [];
const note = (c, s) => ({ get clientHeight() { log.push('r'); return c; }, get scrollHeight() { log.push('r'); return s; } });
const box = hs => {
  const more = {}; Object.defineProperty(more, 'hidden', { set(v) { log.push('w'); }, get() { return false; } });
  const notes = hs.map(([c, s]) => note(c, s));
  return { classList: { contains: () => false }, querySelector: () => more, querySelectorAll: () => notes };
};
const boxes = [box([[30, 30]]), box([[30, 62]]), box([[15, 15], [30, 30]])];
_jcNotesFit({ querySelectorAll: () => boxes });
emit(JSON.stringify(log.join('')));""")
    assert got.count("w") == 3 and got.rstrip("w") == got.replace("w", "")


def test_the_list_and_the_vms_window_observed_a_width_changed_measures_again():
    """M4559 (JUG12): a width that changes without the window's (the VM's window zoomed, a scroll bar) measured again: the two
    places that draw the cards observed, one frame asked on a change; without ResizeObserver, nothing observed."""
    # The page's script in a scope of the test's: Chromium's own document and ResizeObserver are not replaceable.
    def run(observer: str) -> dict:
        return json.loads(js_engine.run(_HELPERS + r"""
const observed = [], frames = [];
let callback = null;
class FakeObserver { constructor(cb) { callback = cb; } observe(el) { observed.push(el.id); } }
const fakeDoc = { getElementById: id => ({ id }), querySelectorAll: () => [] };
(function (document, ResizeObserver, requestAnimationFrame) {
""" + JC + r"""
if (callback) { callback([]); callback([]); }
const one = frames.length;
if (callback) { frames[0](); callback([]); }
emit(JSON.stringify({ observed, one, two: frames.length }));
})(fakeDoc, """ + observer + """, f => { frames.push(f); return frames.length; });"""))

    assert run("FakeObserver") == {"observed": ["judge-list", "modal-body"], "one": 1, "two": 2}
    assert run("undefined") == {"observed": [], "one": 0, "two": 0}
