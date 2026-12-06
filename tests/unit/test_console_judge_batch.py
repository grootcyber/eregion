"""JUG3 (#980): judging several cards at once (Jonathan, 20/11, on a mockup, one question at a time).

Cards checked in TO JUDGE, or in a VM's window (« details », JUG6: « to judge ×N » and its window are
gone, Jonathan 29/11), then one verdict and one note for all — or, JUG6, one Ack (seen, judged later:
the cards stay to judge) or one Skip (never judged: they leave To judge), never a verdict:
  1. a summary before anything is written: the count by rule, the note;
  2. the group's window ranged by rule, « select this rule », « select all »;
  3. by the finger on a phone: a box of 20 px in a hit area of 44 × 44 px, the bar's verdicts 44 px
     high, its note in 16 px;
  4. a card that fails is said, card by card, and the others go on: it stays checked.
Each card gets exactly what its own button gives it — its verdict and the note, then its
acknowledgement —, one card after the other. Never an action, never a verdict proposed (VP1)
confirmed in the operator's place.

Found while measuring it in a headless Chromium, and held here:
  - the list redraws every 30 s: what is typed (a card's note, the batch's) and the focus stay;
  - the server takes a second verdict (as a card's own button does): the list is read again at
    the confirmation, and a card judged since the summary (the bot, another tab) is left as it was;
  - an acknowledged card leaves the state: the group's window keeps its cards from its opening;
  - the group's window is written only while it is the one open.

Measured at 1440 × 900 and at 390 × 844 with the touch (the PR says how); read here in the page's
text: no browser in the suite (as test_card_target.py does).
"""
from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
JC = (STATIC / "judge_card.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")
STYLE = HTML.split("<style>", 1)[1].split("</style>", 1)[0]
PHONE = STYLE.split("  @media (max-width: 759px) {\n", 1)[1].split("\n  }\n", 1)[0]


def _fn(name: str) -> str:
    """The body of a page function, by its declaration."""
    m = re.search(r"\n(?:async )?function " + re.escape(name) + r"\(", JS)
    assert m, name
    return JS[m.start():].split("\n}\n", 1)[0]


def _action(name: str) -> str:
    """One entry of the closed ACTIONS table."""
    table = JS.split("const ACTIONS = {", 1)[1].split("\n};\n", 1)[0]
    line = next((row for row in table.splitlines() if row.strip().startswith(name + "(")), None)
    assert line, name
    return line


def test_each_card_has_a_box_and_the_box_never_opens_the_card():
    body = _fn("renderToJudge")
    # The line opens its VM's window (JUG6): its box swallows the click, its change checks it — the card's box,
    # drawn by judge_card.js, its action and its state given by the list.
    assert ("<label class=\"judge-pick\" ${_on('click', 'stop')} title=\"Check it, to judge several cards at once\">"
            "<input type=\"checkbox\" aria-label=\"Check this card\"${o.picked ? ' checked' : ''} "
            "${pick}></label>") in JC
    assert "const pick = o.pick === 'pickGroup' ? _on('change', 'pickGroup', id) : _on('change', 'pickJudge', id);" in JC
    assert "pick: 'pickJudge', picked: _batch.list.picked.has(c.id)," in body
    assert "<label class=\"judge-all\" ${_on('click', 'stop')}><input type=\"checkbox\"" in body
    assert body.rstrip().count("_batchPanel('list')") == 2      # the bar, with cards and without
    # A checked card gone from the list (judged elsewhere, older than 7 days) is let go — or out of the shown ones (GRD1).
    assert "for (const id of [..._batch.list.picked]) if (!shown.some(c => c.id === id)) _batch.list.picked.delete(id);" in body


def test_a_box_is_read_only_from_a_checkbox():
    for name in ("pickJudge", "pickAllJudge", "pickGroup", "pickGroupOf", "pickGroupAll"):
        assert "if (_target instanceof HTMLInputElement && _target.type === 'checkbox')" in _action(name), name


def test_nothing_is_written_before_the_summary():
    ask = _action("askBatch")
    # The verdict, one of three — or JUG6's Ack or Skip, never a verdict — asked of the cards checked: the summary
    # drawn, nothing sent. VRD1: and the cause of a « wrong », one of two, or none.
    assert ("if (!Object.hasOwn(_batch, where) || !_BATCH_GESTURES.includes(verdict) || (cause !== undefined && "
            "!_CAUSES.includes(cause))) return;") in ask
    assert "const _VERDICTS = ['right', 'wrong', 'unsure'];" in JS and "const _CAUSES = ['false_alarm', 'too_strong'];" in JS
    assert "const _BATCH_GESTURES = [..._VERDICTS, 'ack', 'skip'];" in JS
    assert ("B.ask = { verdict, cause: cause || '', note: B.note.trim(), ids: [...B.picked] }; B.result = null; "
            "_batchRender(where); }") in ask
    assert "_runBatch" not in ask and "_post" not in ask
    # Only the summary's button runs it.
    panel = _fn("_batchPanel")
    assert panel.count("'runBatch'") == 1
    assert "<button class=\"action\" ${_on('click', 'runBatch', where)}>${_attr(go)}</button>" in panel
    assert ("const go = k === 'ack' ? `Acknowledge ${Number(n)}` : k === 'skip' ? `Skip ${Number(n)}` : "
            "`Judge ${Number(n)} ${_batchSaid(k, B.ask.cause)}`;") in panel
    assert "runBatch(where) { if (Object.hasOwn(_batch, where)) _runBatch(where); }," in JS


def test_the_summary_counts_by_rule_and_says_the_note():
    panel = _fn("_batchPanel")
    assert "B.ask.ids.forEach(id => { const r = _batchRule(_batchCard(id)); byRule.set(r, (byRule.get(r) || 0) + 1); });" in panel
    assert "${[...byRule.entries()].map(([r, k]) => `${Number(k)} × ${_attr(r)}`).join(' · ')}" in panel
    assert "${k === 'ack' ? 'an Ack keeps no note' : B.ask.note ? 'note: ' + _attr(B.ask.note) : 'no note'}" in panel


def test_cards_of_several_rules_in_one_selection_are_warned_of():
    panel = _fn("_batchPanel")
    assert "const rules = new Set([...B.picked].map(id => _batchRule(_batchCard(id))));" in panel
    assert "${rules.size > 1 ? `<div class=\"judge-mixed\">⚠ ${Number(rules.size)} rules in the selection</div>` : ''}" in panel


def test_each_card_gets_its_verdict_and_its_acknowledgement_in_one_request_its_answer_read():
    one = _fn("_judgeOne")
    # FS1i r1: one request a card — the verdict, the note and the acknowledgement asked together (``ack: true``),
    # never a second request that would cost the watch's queue twice a card (M6736, M6737).
    assert "_asked(`/api/escalations/${_seg(id)}/verdict`, { verdict, note, cause: cause || '', ack: true })" in one
    assert "/api/action/ack/" not in one
    # A verdict refused: never acknowledged. An ack that failed once judged: said, never told done (M6738). FS1i:
    # the answer is the watch's receipt (``_asked`` follows it), an HTTP error said as one.
    fail = one.index("if (d.error) return { state: 'fail', why: String(d.error) };")
    assert fail < one.index("if (d.unacked) return { state: 'unacked', why: String(d.unacked) };")
    assert one.rstrip().endswith("return { state: 'ok' };")
    # Nothing else: no action, no verdict proposed confirmed in the operator's place.
    assert one.count("_asked(") == 1 and "_post(" not in one
    asked = _fn("_asked")
    assert "if (!r.ok && !d.error) d.error = String(d.detail || `HTTP ${r.status}`);" in asked
    assert "return _settled(d, 500, 60 * 1000);" in asked
    batch = _fn("_runBatch") + _fn("_batchPanel")
    for never in ("/api/action/approve", "confirm-proposed", "confirmProposed", "/execute"):
        assert never not in batch, never


def test_the_ack_of_all_one_card_after_the_other_each_answer_read():
    """FS1i r1 (M718): « Ack all » asks one card after the other, as a batch — never all at once: the console's
    gestures in flight are bounded (GESTURES_IN_FLIGHT, a 503 beyond), each a request the watch takes in turn."""
    ack = _fn("doAckAll")
    assert "for (const id of ids) {" in ack
    assert "const d = await _asked(`/api/action/ack/${_seg(id)}`);" in ack and "if (d.error) said.push(d);" in ack
    assert "Promise.all" not in ack and ".map(" not in ack


def test_a_cards_own_buttons_judge_and_acknowledge_in_one_request():
    """FS1i r1: its verdict, the proposed verdict confirmed — one request each, the acknowledgement in it; its
    failure once judged said in the toast, never told done."""
    for name, asked in (("judgeCard", "{ verdict, note, cause: cause || '', ack: true }"),
                        ("confirmProposed", "{ note, ack: true }")):
        fn = _fn(name)
        assert asked in fn and fn.count("_asked(") == 1 and "/api/action/ack/" not in fn, name
        assert "d.unacked ? ` — ⚠ not acknowledged: ${d.unacked}` : ''" in fn, name


def test_one_card_after_the_other_never_at_once():
    run = _fn("_runBatch")
    assert "for (const [k, id] of ids.entries()) {" in run
    assert "lines.push({ id, label, note: !!note && verdict !== 'ack', ...(await _gestureOne(id, verdict, note, cause)) });" in run
    assert "Promise.all" not in run


def test_a_card_that_fails_is_said_and_stays_checked_the_note_goes_with_its_batch():
    run = _fn("_runBatch")
    assert "B.picked = new Set(lines.filter(l => l.state === 'fail').map(l => l.id));" in run
    assert "if (!B.picked.size) B.note = '';" in run
    panel = _fn("_batchPanel")
    assert "judged ${_attr(v)}, not acknowledged — ${_attr(l.why)} (Ack it on its tile)" in panel
    assert "not ${how === 'ack' ? 'acknowledged' : how === 'skip' ? 'skipped' : 'judged'} — ${_attr(l.why)} (still checked)" in panel


def test_a_card_judged_since_the_summary_is_left_as_it_was():
    run = _fn("_runBatch")
    # The list read again before the first card; a card no longer in it is never written.
    assert run.index("const fresh = await _toJudgeNow();") < run.index("for (const [k, id] of ids.entries()) {")
    assert "if (fresh) _takeToJudge(fresh);" in run
    assert "if (!_toJudge.some(c => c.id === id)) { lines.push({ id, label, note: !!note, state: 'gone' }); continue; }" in run
    assert "left as it was — no longer to judge (judged elsewhere since the summary?)" in _fn("_batchPanel")


def test_a_tile_opens_its_vms_window_on_its_first_card_to_judge():
    """JUG6: « to judge ×N » and its window are gone — the tile's cards to judge open its VM's window, on the first."""
    group = _fn("_renderEscGroup")
    assert "const toJudgeHere = group.filter(x => !x.verdict && _toJudge.some(c => c.id === x.id));" in group
    assert ("toJudgeHere.length\n      ? `<a class=\"judge-link\" ${_on('click', 'showEscModal', tile ? tile.key : vmName, "
            "toJudgeHere[0].id)}") in group
    assert "'openJudgeGroup'" not in JS and "to judge ×${" not in JS
    # Its window before « judged »: the card on top judged, others of the group still to judge.
    assert group.index("toJudgeHere.length\n") < group.index("judged: ${_attr(_verdictSaid(e))}")


def test_the_vms_window_holds_its_cards_and_says_what_was_done_in_it():
    """JUG6: the window's cards — its tile's pending ones and those still to judge, an acknowledged one too (it
    left the state) —, a box per card to judge and per group, « select all »; a card handled there said at the
    bottom until it closes."""
    cards = _fn("_escWinCards")
    assert "const listed = new Map((_toJudge || []).filter(on).map(c => [c.id, c]));" in cards
    assert "const out = Object.values(_escById).filter(on).map(e => Object.assign({}, listed.get(e.id) || {}, e));" in cards
    assert "for (const [id, c] of listed) if (!Object.hasOwn(_escById, id)) out.push(c);" in cards
    assert "m.dataset.owner = 'esc-window';" in _fn("showEscModal")
    win = _fn("_renderEscWindow")
    assert "for (const c of cards) _escWin.seen.set(c.id, c);" in win
    assert "const gone = [..._escWin.seen.values()].filter(c => !now.has(c.id));" in win
    assert "select all ${Number(judgeable.length)}</label>" in win and "${_on('change', 'pickGroupAll')}" in win
    assert "${_attr(_escWin.given[c.id] || 'handled')}" in win
    assert "${_on('change', 'pickGroupOf', mine.join(','))}" in _fn("_escWindowGroup")
    assert ("if (where === 'group') for (const l of lines) if (l.state === 'ok' || l.state === 'unacked') "
            "_escWin.given[l.id] = done;") in _fn("_runBatch")


def test_the_vms_window_is_written_only_while_it_is_the_one_open():
    assert "function _batchRender(where) { where === 'group' ? _escWindowAgain() : renderToJudge(); }" in JS
    assert "function _escWindowAgain() { if (_escWinOpen()) _renderEscWindow(); }" in JS
    opened = _fn("_escWinOpen")
    assert "m.classList.contains('open') && m.dataset.owner === 'esc-window'" in opened
    assert "document.getElementById('modal-title').textContent === _escWin.title;" in opened
    # Redrawn with the list and with the state: a card judged elsewhere loses its box, an Ack is said.
    assert "_toJudge = cards; renderToJudge(); _escWindowAgain(); Console.setJudgeCount(cards.length);" in _fn("_takeToJudge")
    assert "    renderInfra();\n    renderGuardrails();" in _fn("refreshState") and "    _escWindowAgain();" in _fn("refreshState")
    assert "if (cards) _takeToJudge(cards);" in _fn("refreshObservation")


def test_the_30_s_redraw_keeps_what_is_typed_and_where():
    body = _fn("renderToJudge")
    assert "const typed = list ? _typed(list) : null;" in body
    assert body.count("_retype(list, typed);") == 2
    assert "_retype(list, typed);\n  // ?card=<id>: scrolled to once" in body
    win = _fn("_renderEscWindow")
    assert "const typed = _typed(body), scroll = body.scrollTop" in win and "_retype(body, typed);" in win
    typed, retype = _fn("_typed"), _fn("_retype")
    assert "querySelectorAll('input[id^=\"judge-note-\"]')" in typed       # a card's note, its text
    assert "a.type !== 'checkbox'" in typed                                 # the field the operator is in
    assert "i.focus({ preventScroll: true });" in retype
    # The batch's note keeps its text by itself (_batch.<where>.note): never an old text put back.
    assert "value=\"${_attr(B.note)}\" ${_on('input', 'batchNote', where)}" in _fn("_batchPanel")


def test_on_a_phone_a_finger_hits_the_box():
    # Above the line's next rows: their bottom would take the area's last rows, and open the card
    # (the review measured 81 % of it; 100 % since).
    assert ("    .judge-pick { padding: 12px 16px 12px 8px; margin: -12px 0 -12px -8px; align-self: center; "
            "position: relative; z-index: 1; }") in PHONE
    assert "    .judge-pick input, .judge-all input { width: 20px; height: 20px; }" in PHONE
    assert "    .judge-all { font-size: 12px; min-height: 44px; }" in PHONE


def test_on_a_phone_the_bar_takes_a_finger_and_its_note_no_zoom():
    assert "    .judge-bar input { flex: 1 1 100%; font-size: 16px; padding: 8px 10px; }" in PHONE
    assert "    .judge-bar button, .judge-confirm-row button { flex: 1 1 0; min-height: 44px; font-size: 13px; }" in PHONE


def test_the_bar_stays_at_the_foot_of_the_list():
    base = STYLE.split("  @media (max-width: 759px) {\n", 1)[0]
    assert "  .judge-bar, .judge-confirm, .judge-batch-result { position: sticky; bottom: 0" in base


def test_a_list_not_read_again_writes_nothing():
    # The review: the GET refused, the list of the summary kept, a card judged elsewhere written over.
    now = _fn("_toJudgeNow")
    assert "if (!r.ok) return null;" in now
    assert "return q && Array.isArray(q.cards) ? q.cards : null;" in now
    assert "} catch (e) { return null; }" in now
    run = _fn("_runBatch")
    assert ("if (!fresh) { lines.push({ id, label, note: !!note, state: 'fail', why: 'the list could not be read again' }); "
            "continue; }") in run
    assert run.index("if (!fresh) {") < run.index("if (!_toJudge.some(c => c.id === id))") < run.index("await _gestureOne(")
    assert "refreshObservation" not in run.split("_batchRender(where);\n  await refreshState();", 1)[0]


def test_one_batch_at_a_time_for_the_page():
    assert "function _batchRunning() { return !!(_batch.list.running || _batch.group.running); }" in JS
    ask = _action("askBatch")
    assert "if (_batchRunning()) { toast('⏳ A batch is being judged: wait for its end'); return; } B.ask =" in ask
    run = _fn("_runBatch")
    assert "  if (!B.ask) return;\n  if (_batchRunning()) { toast('⏳ A batch is being judged: wait for its end'); return; }" in run
    # The VM's window opened again during its batch: as it is, never reset under it.
    opener = _fn("showEscModal")
    assert "    if (!B.running) Object.assign(B, { picked: new Set(), ask: null, result: null, note: '' });" in opener
    assert "running: ''" not in opener


def test_the_lines_of_the_outcome_are_told_apart():
    # Two cards of one action on one VM: the id's first 8 characters, as `glorfindel pending` shows them.
    assert "${on ? ' — ' + on : ''} · ${String(c.id || '').slice(0, 8)}`;" in _fn("_batchLabel")


def test_the_summary_counts_every_rule_name():
    # A Map: a rule named __proto__ counted too.
    panel = _fn("_batchPanel")
    assert "byRule = new Map();" in panel
    assert "byRule.set(r, (byRule.get(r) || 0) + 1);" in panel
    assert "byRule[" not in panel


def test_on_a_phone_a_tile_s_link_to_judge_takes_a_finger():
    assert ("    a.judge-link { position: relative; z-index: 1; padding: 14px 10px; margin: -14px -10px -14px auto; }"
            in PHONE)


def test_ack_and_skip_for_all_never_a_verdict():
    """JUG6: a batch's Ack posts the card's acknowledgement, its Skip the card's skip with the note — never a verdict;
    a verdict goes as its own button sends it (_judgeOne)."""
    one = _fn("_gestureOne")
    assert "if (_VERDICTS.includes(how)) return _judgeOne(id, how, note, cause);" in one
    assert ("const d = how === 'skip' ? await _asked(`/api/escalations/${_seg(id)}/skip`, { note, ack: true }) : "
            "await _asked(`/api/action/ack/${_seg(id)}`);") in one
    assert "if (d.error) return { state: 'fail', why: String(d.error) };" in one
    panel = _fn("_batchPanel")
    assert "${_on('click', 'askBatch', where, 'ack')}>⏸ Ack</button>" in panel and "${_on('click', 'askBatch', where, 'skip')}>↷ Skip</button>" in panel
    assert "Acknowledge ${cards}? Seen, never judged: they stay to judge." in panel
    assert "Skip ${cards}? Never judged: they leave To judge, counted not judged." in panel


def test_a_groups_ack_only_where_nothing_is_to_judge():
    """JUG6: in a VM's window a card to judge has its own Ack; a group's Ack would acknowledge it unread — it stays
    only on a group with nothing to judge (posture, housekeeping), its one gesture."""
    gestures = _fn("_escGroupGestures")
    assert "  const ack = group.some(_isDecisionCard) ? '' : `<button class=\"action\" ${_on('click', 'ackAllAndClose', ids)}>✓ Ack</button>`;" in gestures
    assert "return `${own}${ack}<button class=\"action\" ${_on('click', 'openCommandModal', e.id, key)}>📋 Cmd</button>`;" in gestures

