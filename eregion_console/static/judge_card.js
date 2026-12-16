// JUG6 (#1304; Jonathan 29/11, on a mockup, one question at a time): a card to judge, drawn one way wherever it is
// judged — its VM's window (« details ») and the To judge list (« La même carte partout »). Its head; what is known,
// ranged: Happened, Glorfindel (what it did, or why nothing), To check, Helps (the exercise, the same IP seen again,
// its rule's record); its question in plain words; its answers in one row — the verdicts, each saying under its name
// what it means for this card (a phone has no hover), then, past a rule, what does not judge now: Ack (seen, judged
// later: it stays to judge) and Skip (never judged: it leaves To judge, never a verdict). Folded, the head, the
// question and the answers; « ▸ more » unfolds the rest. The verdicts keep their names everywhere (Discord, the CLI,
// the report): « Was this decision clear? » is the measure (Jonathan, 29/11: « ça fait toute la différence sur
// l'adoption »). Everything from the store goes through _attr; the counts through Number.
// Plain functions on the page's globals (_attr, _on, actionLabelVerb, escTitle, _relTime, _proposedLine, _cardSteps,
// _cardQuery, _identityPlan, _executedDetail, _ceilingNote, _targetNote, _enquiryNote, _dossierNote, _dossierLine,
// _heldWord), run as they are by tests/unit/test_console_judge_card.py.

const _jcOpen = new Set();      // « where|id »: the cards unfolded, kept across renders

// What Glorfindel did on the card: acted alone (JUG1), recommended an action, or only detected.
function _jcKind(c) {
  if (c.escalation_type === 'autonomous_action') return 'done';
  return c.action ? 'recommended' : 'detected';
}
const _JC_DONE_Q = { isolate_vm: 'Was isolating it right?', block_suspicious_ip: 'Was blocking it right?' };
// The question the card asks, in plain words — what its answers answer.
function _jcQuestion(c) {
  const k = _jcKind(c);
  if (k === 'done') return Object.hasOwn(_JC_DONE_Q, c.action) ? _JC_DONE_Q[c.action] : 'Was acting alone right?';
  if (k === 'recommended') return `Was “${actionLabelVerb(c.action)}” the right recommendation?`;
  return 'Was this a real threat, worth a card?';
}
// A note's field, one per card and place: the list's keeps its id of before (judge-note-<id>, JUG3's _typed).
function _jcNote(where, id) { return where === 'list' ? `judge-note-${id}` : `judge-note-${where}-${id}`; }

// The answers, in one row. A card already acknowledged says it in its Ack's place.
function _jcAnswers(c, where) {
  const id = String(c.id || ''), right = _jcKind(c) === 'detected' ? 'real threat' : 'good call';
  // Each button its action written out (_on, the guard of #254 reads it): `on` is _on's own text.
  const a = (cls, label, meaning, title, on) => `<button type="button" class="action jc-a${cls}" title="${_attr(title)}" ${on}>${label}<small>${_attr(meaning)}</small></button>`;
  const seen = c.status && c.status !== 'pending';
  return `<div class="judge-actions jc-answers" ${_on('click', 'stop')}>`
    + `<input id="${_attr(_jcNote(where, id))}" placeholder="note (optional): why" maxlength="300">`
    + a(' ok', '✓ Right', right, 'The recommendation was right', _on('click', 'judgeIn', where, id, 'right'))
    + a(' bad', '✗ False alarm', 'nothing happened', 'Wrong: a false alarm — nothing happened', _on('click', 'judgeIn', where, id, 'wrong', 'false_alarm'))
    + (c.gesture ? a(' bad', '✗ Too strong', 'real, but too much', 'Wrong: the signal was real, the action too strong', _on('click', 'judgeIn', where, id, 'wrong', 'too_strong')) : '')
    + a('', '? Unsure', "can't tell", "Can't tell with what is known", _on('click', 'judgeIn', where, id, 'unsure'))
    + '<span class="jc-sep" aria-hidden="true"></span>'
    + (seen ? '<span class="jc-a jc-seen" title="Acknowledged: it stays here until judged or skipped">✓ Acknowledged<small>still to judge</small></span>'
      : a('', '⏸ Ack', 'seen, judge later', 'Acknowledged, never judged: it stays to judge', _on('click', 'ackIn', where, id)))
    + a(' jc-skip', '↷ Skip', "won't judge", 'Never judged: it leaves To judge, counted not judged — never a verdict', _on('click', 'skipIn', where, id))
    + '</div>';
}

// Its rule's record, as the report counts it (escalations.rule_counts, over all time, exercises apart).
function _jcRecord(r) {
  if (!r || typeof r !== 'object') return '';
  const judged = Number(r.right) + Number(r.wrong) + Number(r.unsure);
  if (!(judged > 0)) return '<span class="jc-hint" title="As glorfindel report counts it, exercises apart">this rule: never judged yet</span>';
  return `<span class="jc-hint" title="As glorfindel report counts it, exercises apart">this rule so far: ${Number(r.right)} right · ${Number(r.wrong)} wrong · ${Number(r.unsure)} unsure</span>`;
}
// What helps answer — facts on the card, never a verdict given for the operator.
function _jcHelps(c) {
  const out = [];
  if (c.exercise) out.push(`<span class="jc-hint jc-ex" title="An injector's exercise window covered this VM at that time. A window is the injectors' claim: check the run before trusting it.">⚑ exercise${c.exercise_run ? ` · run <a href="/runs/${encodeURIComponent(c.exercise_run)}" ${_on('click', 'stop')}>${_attr(c.exercise_run)}</a> — check the run ▸` : ' — check the run'}</span>`);
  if (c.recurrence) out.push(`<span class="jc-hint" title="An earlier card on the same IP: in observation nothing is blocked, so a scanner comes back">↻ same IP seen ${Number(c.recurrence.previous)}× in 7 days${c.recurrence.last_seen ? ', last ' + _attr(_relTime(c.recurrence.last_seen)) : ''}${c.recurrence.last_verdict ? ', judged ' + _attr(c.recurrence.last_verdict) : ''}</span>`);
  if (Number(c.occurrences) > 1) out.push(`<span class="jc-hint">↻ fired ${Number(c.occurrences)}×</span>`);
  const rec = _jcRecord(c.rule_record);
  if (rec) out.push(rec);
  return out.join('');
}
// What Glorfindel did on it: its action alone and its check, the action it recommends and why it waits, or nothing.
function _jcGlorfindel(c, oor) {
  const k = _jcKind(c), ceiling = _ceilingNote(c);
  if (k === 'done') return (_executedDetail(c) || 'Acted alone.') + ceiling;
  if (k === 'recommended') {
    const pct = c.confidence ? ` (${Math.round(Number(c.confidence) * 100)}%)` : '';
    return `Recommended “${_attr(actionLabelVerb(c.action))}”${pct} — not done: ${_attr(_heldWord(c, oor))}.${ceiling}`;
  }
  return 'Did nothing: this card only detects — no action taken, none proposed.' + ceiling;
}
// JUG9 (Jonathan 16/12, « NSG changed outside Glorfindel »: HAPPENED said the same words twice, white then grey): a
// card of the control plane or of an identity writes its reason as its explanation followed by its severity
// (glorfindel/agent.py); the grey line goes when the reason already holds it, not only when it is the same text.
function _jcKnown(c, vmName, oor) {
  const explanation = c.explanation && !String(c.reason || '').includes(c.explanation)
    ? `<div class="jc-dim">${_attr(c.explanation)}</div>` : '';
  const enquiry = typeof _enquiryNote === 'function' ? _enquiryNote(c) : '';
  const check = `${c.identity_plan ? _identityPlan(c) : _cardSteps(c)}${_cardQuery(c)}`;
  const helps = _jcHelps(c);
  // DOS6: the dossier of its isolation (dossier_card.js), its line and each fact, when the cycle has one.
  const dossier = typeof _dossierNote === 'function' ? _dossierNote(c) : '';
  return '<dl class="jc-kv">'
    + `<dt>Happened</dt><dd>${_targetNote(c, vmName)}<div>${_attr(c.reason || '')}</div>${explanation}${enquiry}</dd>`
    + `<dt>Glorfindel</dt><dd>${_jcGlorfindel(c, oor)}</dd>`
    + (check.trim() ? `<dt>To check</dt><dd>${check}</dd>` : '')
    + (helps ? `<dt>Helps</dt><dd>${helps}</dd>` : '')
    + (dossier ? `<dt>Dossier</dt><dd>${dossier}</dd>` : '')
    + '</dl>';
}

// What a line of To judge is about, under its head (the sky's list shows these two only). AL1c: a card of the control
// plane or of an identity names what it is about, never a VM it was anchored on; one from before AL1c keeps its ⚓, and
// says it may not be about that VM. SLF1 (#929): a detection attributed to no VM says so, with its candidates.
function _jcTarget(c) {
  const t = _targetOf(c), loose = _unattributed(c);
  const vm = t ? (t.kind === 'control_plane' ? _TARGET_KINDS[t.kind]
    : (t.kind === 'identity' ? (t.identity_type || 'identity') : _TARGET_KINDS[t.kind]) + ' ' + (t.name || '?'))
    : loose ? _unattributedTxt(loose)
    : (c.resource_id || '').split('/').pop();
  const anchored = !t && (_isAnchored(c) || !!loose);
  const times = c.occurrences > 1 ? ` · ${Number(c.occurrences)}×` : '';
  const tip = anchored ? (_DETECTION_ONLY.has(c.escalation_type) ? _FILED_BEFORE : 'The detection does not name this VM: the card is only filed on it') : ((t && t.limit) || c.resource_id || '');
  return `<div class="judge-why judge-target" style="-webkit-line-clamp:1;color:var(--text)" title="${_attr(tip)}">${anchored ? '⚓ ' : (t ? '🎯 ' : '')}${_attr(vm)}${c.rule_name ? ` · rule ${_attr(c.rule_name)}` : ''}${c.ttp ? ` · ${_attr(c.ttp)}` : ''}${c.severity === 'critical' ? ' · <b style="color:var(--red)">critical</b>' : ''}${times}</div>`;
}

// The card. `where`: 'list' (To judge) or 'w' (its VM's window); `o`: { vmName, oor, pick (the box's action), picked,
// focus, line (a To judge line: a click opens its VM's window, JUG5's openJudgeLine, and its target is said under its
// head: _jcTarget), judged (said in place of the answers: a card judged, or out of To judge) }.
function _jcHtml(c, where, o) {
  o = o || {};
  const id = String(c.id || ''), open = _jcOpen.has(`${where}|${id}`);
  const disruptive = ['isolate_vm', 'block_suspicious_ip'].includes(c.action);
  const title = c.action ? actionLabelVerb(c.action) : escTitle(c);
  // Judge on the evidence (JUG1's line): the IP a block targets, the model's confidence.
  const ap = c.action_params || {}, target = ap.ip ? ` ${ap.ip}${ap.port ? ':' + ap.port : ''}` : '';
  const pct = c.confidence ? ` ${Math.round(Number(c.confidence) * 100)}%` : '';
  const when = c.time_unreadable ? '' : (c.first_seen ? _relTime(c.first_seen) : '');
  // Its box: the list's (pickJudge) or its VM's window's (pickGroup), each action written out.
  const pick = o.pick === 'pickGroup' ? _on('change', 'pickGroup', id) : _on('change', 'pickJudge', id);
  const box = o.pick ? `<label class="judge-pick" ${_on('click', 'stop')} title="Check it, to judge several cards at once"><input type="checkbox" aria-label="Check this card"${o.picked ? ' checked' : ''} ${pick}></label>` : '';
  // In its VM's window, its id's first 8 characters (as `glorfindel pending` shows them), its technique, its severity; a
  // line of To judge says them under its head (_jcTarget), its head its time only (the sky's narrow list, on one line).
  const meta = o.line ? '' : [String(id).slice(0, 8), c.ttp || '', c.severity || ''].filter(Boolean).map(w => _attr(w)).join(' · ');
  const head = `<div class="judge-head">${box}<span class="judge-what" style="color:${disruptive ? 'var(--red)' : 'var(--orange)'}">${_attr(title + target + pct)}</span>`
    + (c.exercise || c.source === 'exercise' ? '<span class="chip-exercise">EXERCISE</span>' : '')
    + `<span style="flex:1"></span><span class="judge-ts">${_attr(when)}${meta ? ' · ' + meta : ''}</span></div>`;
  const untimed = c.time_unreadable ? `<div class="judge-why judge-untimed" style="color:var(--yellow)" title="${_attr(_UNTIMED)}">⚠ time unreadable — judge it all the same</div>` : '';
  const body = open ? _jcKnown(c, o.vmName || '', !!o.oor)
    : `<div class="judge-why jc-gist" title="${_attr(c.explanation || c.reason || '')}">${_attr(c.reason || c.explanation || '')}</div>`
      + (typeof _dossierLine === 'function' ? _dossierLine(c) : '');     // DOS6: its dossier at a glance, folded
  // Out of To judge (judged, skipped, older than 7 days): said in place of the answers — its Ack still, while it waits.
  const answers = o.judged ? `<div class="jc-judged">${_attr(o.judged)}${c.status === 'pending' ? ` <button type="button" class="action" ${_on('click', 'ackIn', where, id)}>✓ Ack</button>` : ''}</div>`
    : `${_proposedLine(c, where)}<div class="jc-q">${_attr(_jcQuestion(c))}</div>${_jcAnswers(c, where)}`;
  const more = `<button type="button" class="jc-more" ${_on('click', 'judgeMore', where, id)} aria-expanded="${open}">${open ? '▾ less' : '▸ more'}</button>`;
  const line = o.line ? ` ${_on('click', 'openJudgeLine', id)} title="Open its VM's details, on this card"` : '';
  const cls = `judge-item jc${disruptive ? ' disruptive' : ''}${o.picked ? ' picked' : ''}${o.focus ? ' focus' : ''}`;
  return `<div class="${cls}" id="${where === 'list' ? 'judge-' : 'jc-'}${_attr(id)}"${line}>${head}${o.line ? _jcTarget(c) : ''}${untimed}${body}${more}${answers}</div>`;
}
