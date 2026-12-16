// ENQ5b (#1284): what a card says of its cycle's enquiry (GLORFINDEL_ENQUIRY=loop) — each hypothesis of the
// technique's sheet, its state in the base, its verdict on this cycle and what settled it (the code's predicate,
// the model's citation the code checked, or nothing); each read with its state (a read not served said so, never
// « empty »); the gaps that held a disruptive action. The card's `enquete` field is written by the watch
// (glorfindel/enquiry/decision.py, `carte`); a card without it (`fixed`) shows nothing here.
// Nothing from the outside is written raw: every field through _attr (glorfindel.js), the counts through Number.

function _enquiryOf(e) {
  const q = e && e.enquete;
  return q && typeof q === 'object' && Array.isArray(q.hypotheses) ? q : null;
}

function _enquiryVerdictColor(v) {
  return v === 'confirme' ? 'var(--red)' : v === 'infirme' ? 'var(--green)' : 'var(--dim)';
}

// ENQ6a (#1312): what the base learned — the human's alone (the model is shown the seed) — read from the console
// (/api/enquiry/learned, read only), else as the card was written; the verdict given on each hypothesis
// (`hypothesis_verdicts`) and the three words to give one, the same path as a card's verdict, never Azure.
let _enquiryLearned = { byId: {}, couche: [] };

async function _enquiryLearnedLoad() {
  try {
    const d = await (await fetch('/api/enquiry/learned')).json();
    if (!d || d.error || !Array.isArray(d.fiches)) return;
    const byId = {};
    d.fiches.forEach(f => (Array.isArray(f.hypotheses) ? f.hypotheses : []).forEach(h => { byId[String(h.id)] = h; }));
    _enquiryLearned = { byId, couche: Array.isArray(d.couche) ? d.couche : [] };
  } catch (e) { /* the base unread: the card says what it was written with */ }
}
if (typeof document !== 'undefined' && typeof fetch === 'function') {
  _enquiryLearnedLoad();
  setInterval(_enquiryLearnedLoad, 60000);
}

function _enquiryLearnedOf(h) {
  const live = Object.hasOwn(_enquiryLearned.byId, String(h.id)) ? _enquiryLearned.byId[String(h.id)] : null;
  const a = live || (h.appris && typeof h.appris === 'object' ? h.appris : null);
  if (!a) return '';
  const waits = Number(a.en_attente) > 0 ? ` · ${Number(a.en_attente)} lesson(s) that relax wait for a human` : '';
  return ` <span style="color:var(--dim)" title="What the base learned: shown to you only — the model is shown the seed">`
    + `· learned: ${_attr(a.etat)} (${Number(a.confirmations) || 0} for, ${Number(a.contradictions) || 0} against)${waits}</span>`;
}

const _HYP_WORDS = { right: '✓', wrong: '✗', unsure: '?' };

function _enquiryJudge(e, h) {
  const given = e && e.hypothesis_verdicts && typeof e.hypothesis_verdicts === 'object'
    && Object.hasOwn(e.hypothesis_verdicts, String(h.id)) ? e.hypothesis_verdicts[String(h.id)] : null;
  const said = given && Object.hasOwn(_HYP_WORDS, String(given.verdict))
    ? ` <span style="color:var(--blue)">· your verdict: ${_attr(given.verdict)}</span>` : '';
  if (!e || !e.id) return said;
  const btn = v => `<button class="action" style="font-size:9px;padding:0 4px" title="This hypothesis was ${_attr(v)} on this cycle — taught to the base, never to the model; a lesson that relaxes waits for a human" ${_on('click', 'judgeHypothesis', String(e.id), String(h.id), v)}>${_attr(_HYP_WORDS[v])} ${_attr(v)}</button>`;
  return `${said} <span ${_on('click', 'stop')}>${Object.keys(_HYP_WORDS).map(btn).join(' ')}</span>`;
}

function _enquiryHypothesis(h, e) {
  const reads = Array.isArray(h.lectures) && h.lectures.length
    ? ` · read in ${h.lectures.slice(0, 10).map(r => _attr(r)).join(', ')}` : '';
  return `<div style="font-size:10px;line-height:1.5;margin-top:2px" title="${_attr(h.enonce)}">`
    + `<b>${_attr(h.id)}</b> <span style="color:var(--dim)">[${_attr(h.etat)} · ${_attr(h.effet)}]</span> — `
    + `<span style="color:${_enquiryVerdictColor(String(h.verdict || ''))}">${_attr(h.verdict)}</span>`
    + ` <span style="color:var(--dim)">· settled by: ${_attr(h.par)}${reads}</span>${_enquiryLearnedOf(h)}${_enquiryJudge(e, h)}</div>`;
}

async function judgeHypothesis(escId, hid, verdict) {
  if (!Object.hasOwn(_HYP_WORDS, verdict)) return;
  try {
    const d = await _asked(`/api/escalations/${_seg(escId)}/hypotheses/${_seg(hid)}/verdict`, { verdict });
    if (d.error) { toast('✗ ' + d.error); return; }
    toast(`${_HYP_WORDS[verdict]} ${hid}: ${verdict}`);
    await _enquiryLearnedLoad();
    refreshState();
    refreshObservation();               // DOS12: TO JUDGE says « your verdict » too (/api/to-judge)
  } catch (e) { toast('✗ ' + e.message); }
}

// ENQ6a: the card of a lesson that relaxes, proper to this environment (the client's layer) — one VM, one rule, one
// hypothesis, with its sources; accepted for a deadline (7 days proposed, 30 at most), or acknowledged: nothing relaxes.
function _lessonNote(e) {
  const l = e && e.lecon;
  if (!l || typeof l !== 'object') return '';
  const sources = (Array.isArray(l.sources) ? l.sources : []).slice(0, 12)
    .map(s => `${_attr(s.genre)} ${Number(s.poids) || 0} · ${_attr(s.verdict)}`).join(' · ');
  const grave = l.grave ? `<div style="font-size:10px;color:var(--yellow)">grave technique: the card that proposes to contain stays — the lesson writes text only</div>` : '';
  const acc = l.acceptee && typeof l.acceptee === 'object'
    ? `<div style="font-size:10px;color:var(--green)">accepted until ${_attr(l.acceptee.echeance)}</div>`
    : e.status === 'pending'
      ? `<div style="display:flex;gap:5px;margin-top:4px" ${_on('click', 'stop')}>`
        + [Number(l.jours_proposes) || 7, Number(l.jours_max) || 30].map(n => `<button class="action" title="In force on this VM, this rule and this hypothesis only, until then" ${_on('click', 'acceptLesson', String(e.id), n)}>✓ Accept for ${Number(n)} days</button>`).join('')
        + `</div>` : `<div style="font-size:10px;color:var(--dim)">left: nothing relaxes</div>`;
  return `<div class="esc-context" style="margin:4px 0;font-size:10px">⚖ lesson that relaxes · <b>${_attr(l.hypothese)}</b> on rule ${_attr(l.regle)}`
    + `<div style="color:var(--dim)">${_attr(l.enonce)}</div><div style="color:var(--dim)">sources: ${sources || 'none'}</div>${grave}${acc}</div>`;
}

async function acceptLesson(escId, jours) {
  if (!Number.isInteger(jours)) return;
  try {
    const d = await _asked(`/api/escalations/${_seg(escId)}/lesson/accept`, { jours });
    if (d.error) { toast('✗ ' + d.error); return; }
    toast(`✓ Lesson accepted until ${String(d.echeance).slice(0, 10)}`);
    await _enquiryLearnedLoad();
    refreshState();
  } catch (e) { toast('✗ ' + e.message); }
}

function _enquiryRead(x) {
  const state = x.servie === false ? 'not served yet' : String(x.etat || '?');
  const who = x.d_office ? 'the code' : 'the model';
  return `<span title="${_attr(x.why)}">${_attr(x.id)}: ${_attr(state)} <span style="color:var(--dim)">(${_attr(who)})</span></span>`;
}

// DPL1 (#2046): unfolded, the enquiry stays so across the page's redraws (refreshObservation every 30 s and after a
// verdict, a hypothesis's included; the details window's every 5 s), as the dossier does (dossier_card.js,
// _dossierOpen): by the card's id, set by its summary's click alone (enquiryFold, glorfindel.js's ACTIONS), drawn back
// as `open` — in TO JUDGE as in the window « details », the same card's. Never unfolded, it is drawn folded.
const _enquiryOpen = new Set();
// JUG12: set to what the click makes it, read from the page (_foldTo, glorfindel.js), as the dossier's _dossierFold —
// never a flip of the set's, which a click lost in a redraw left crossed. Without the page's word (a test), flipped.
function _enquiryFold(id, open) {
  const k = String(id);
  if (typeof open === 'boolean' ? open : !_enquiryOpen.has(k)) _enquiryOpen.add(k); else _enquiryOpen.delete(k);
}
function _enquiryNote(e) {
  if (e && e.lecon) return _lessonNote(e);
  const q = _enquiryOf(e);
  if (!q) return '';
  // DOS12: an entry that is no object (a line of the store written by hand) is not drawn — never a throw that freezes
  // the list it is drawn in.
  const isObj = x => x && typeof x === 'object';
  const hyps = q.hypotheses.filter(isObj).slice(0, 12);
  const reads = (Array.isArray(q.lectures) ? q.lectures : []).filter(isObj).slice(0, 20);
  const gaps = Array.isArray(q.trous) && q.trous.length
    ? ` · gaps: ${q.trous.slice(0, 10).map(g => _attr(g)).join(', ')}` : '';
  const cited = q.citees ? '' : ' · the model cited no hypothesis';
  const floor = q.plancher
    ? `<div style="font-size:10px;color:var(--yellow);margin-top:3px">${_attr(q.plancher)}</div>` : '';
  const ref = q.reference && typeof q.reference === 'object'
    ? `<div style="font-size:10px;color:var(--dim);margin-top:3px">last enquiry on this VM and rule: ${_attr(q.reference.date)} · decision ${_attr(q.reference.decision || '—')} · human verdict ${_attr(q.reference.verdict_humain || 'none')} (history, never the VM's state)</div>` : '';
  // DOS12: unfolded in a line of TO JUDGE, never the line's own click (its VM's window) — as the dossier (dossier_card.js).
  const id = String((e && e.id) || '');
  const open = id && _enquiryOpen.has(id) ? ' open' : '';
  const fold = id ? ` ${_on('click', 'enquiryFold', id)}` : '';
  return `<details class="esc-context" style="margin:4px 0"${open} ${_on('click', 'stop')}>`
    + `<summary style="cursor:pointer"${fold}>🔎 enquiry ${_attr(q.fiche || 'base')} · ended ${_attr(q.fin || '?')}`
    + ` · ${Number(q.tours) || 0} turn(s) · ${Number(hyps.length)} hypothesis(es)${gaps}${cited}</summary>`
    + `${hyps.map(h => _enquiryHypothesis(h, e)).join('')}`
    + `<div style="font-size:10px;margin-top:3px">reads — ${reads.map(_enquiryRead).join(' · ') || 'none'}</div>`
    + `${floor}${ref}</details>`;
}
