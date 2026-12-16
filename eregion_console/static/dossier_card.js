// DOS6 (#1320): the dossier of an isolation on its cards — the facts the human reads before judging (the decision
// noted, the cycle's local facts, the reads of Azure, the facts of KQL), never a verdict. The server composes it
// (eregion_console/dossier_view.py): its line at a glance, one segment per family with its state; its reads; each
// fact, its sentence, source, query, author, state, time of reading, « to measure » when it is. Here, it is drawn:
// the line on a card folded, the detail on a card unfolded (judge_card.js's « ▸ more »), in a card's body in its
// VM's window, and a chip on the ISOLATED badge. A card without a dossier (`dossier` null, absent, of another
// shape) draws nothing and never breaks. Each state said as it is: an unreadable fact, or a state this page does
// not know, is never drawn as empty. Everything from the store goes through _attr — a fact's sentence holds what
// Azure or the guest wrote; the counts through Number. No button: the dossier is not an action.

const _DOSSIER_COLORS = { lu: 'var(--green)', vide: 'var(--dim)', sans_objet: 'var(--dim)', illisible: 'var(--yellow)',
  en_attente: 'var(--cyan)', non_compose: 'var(--orange)' };
// A state the page does not know: unreadable — never empty, never left out.
const _DOSSIER_UNKNOWN = 'unreadable';

function _dossierOf(x) {
  const d = x && x.dossier;
  return d && typeof d === 'object' && !Array.isArray(d) ? d : null;
}
function _dossierColor(state) {
  return Object.hasOwn(_DOSSIER_COLORS, state) ? _DOSSIER_COLORS[state] : 'var(--yellow)';
}
function _dossierWord(f) {
  return Object.hasOwn(_DOSSIER_COLORS, f.state) && f.word ? String(f.word) : _DOSSIER_UNKNOWN;
}
function _dossierSegments(d) {
  return (Array.isArray(d.glance) ? d.glance : []).filter(s => s && typeof s === 'object').slice(0, 8);
}
// DOS11 (Jonathan 16/12): a family's lead fact speaks first — read, in green; empty, in the text's color: « no job
// of the vault » is a fact, never dimmed — then what the family lacks, in the color of its worst state.
const _DOSSIER_LEAD_COLORS = { lu: 'var(--green)', vide: 'var(--text)' };
function _dossierLeads(s) {
  return Object.hasOwn(_DOSSIER_LEAD_COLORS, s.lead);
}
// The line at a glance, as text (a chip's title, the folded card's line): « Platform: … · 1 of 10 unreadable (…) ».
function _dossierText(d) {
  const segs = _dossierSegments(d).map(s => String(s.label || '?') + ': ' + String(s.said || _DOSSIER_UNKNOWN)
    + (_dossierLeads(s) && s.missing ? ' · ' + String(s.missing) : ''));
  return segs.length ? segs.join(' · ') : String(d.said || _DOSSIER_UNKNOWN);
}
// The line at a glance, drawn: each segment in its state's color; a lead in its own, what lacks after it in its state's.
function _dossierSegment(s) {
  const head = `${_attr(s.label || '?')}: ${_attr(s.said || _DOSSIER_UNKNOWN)}`;
  if (!_dossierLeads(s)) return `<span style="color:${_dossierColor(s.state)}">${head}</span>`;
  const missing = s.missing ? `<span style="color:${_dossierColor(s.state)}"> · ${_attr(s.missing)}</span>` : '';
  return `<span style="color:${_DOSSIER_LEAD_COLORS[s.lead]}">${head}</span>${missing}`;
}
function _dossierGlance(d) {
  const segs = _dossierSegments(d);
  if (!segs.length) return `<span style="color:${d.status === 'composed' ? 'var(--dim)' : 'var(--yellow)'}">${_attr(d.said || _DOSSIER_UNKNOWN)}</span>`;
  return segs.map(_dossierSegment).join('<span style="color:var(--dim)"> · </span>');
}
// DOS11: since the decision — beside each read the card's enquiry left open, what the dossier read of the same
// source since (the server pairs them: dossier_view.since). The watch's words stay as written, above it.
const _DOSSIER_SINCE_COLORS = { lu: 'var(--text)', vide: 'var(--text)', en_attente: 'var(--cyan)', sans_objet: 'var(--dim)' };
function _dossierSince(c) {
  const s = c && c.since_decision;
  const rows = s && typeof s === 'object' && Array.isArray(s.rows) ? s.rows.filter(r => r && typeof r === 'object').slice(0, 10) : [];
  if (!rows.length) return '';
  const said = r => {
    const color = Object.hasOwn(_DOSSIER_SINCE_COLORS, r.state) ? _DOSSIER_SINCE_COLORS[r.state] : r.state ? 'var(--yellow)' : 'var(--dim)';
    return `<span style="color:${color}">${_attr(r.said || _DOSSIER_UNKNOWN)}</span>`;
  };
  return `<div class="dossier-since"><div class="dossier-since-h">${_attr(s.head || 'since the decision')}</div>`
    + rows.map(r => `<div class="dossier-since-r"><span class="dossier-since-id">${_attr(r.id || '?')}</span>`
      + `<span><span style="color:var(--dim)">${_attr(r.was || '')} →</span> ${said(r)}</span></div>`).join('')
    + '</div>';
}
function _dossierFact(f) {
  const meta = [f.source, f.author ? 'by ' + f.author : '', f.read_at ? 'read ' + f.read_at : '', f.read_state ? 'read state ' + f.read_state : '']
    .filter(Boolean).map(w => _attr(w)).join(' · ');
  const measure = f.to_measure ? ` <span class="jc-hint" style="color:var(--orange)" title="Not measured at the bench yet: a hypothesis">${_attr(f.measure || 'to measure')}</span>` : '';
  const why = f.why ? `<div style="color:var(--yellow);padding-left:10px">why: ${_attr(f.why)}</div>` : '';
  const query = f.query ? `<pre class="dossier-query">${_attr(f.query)}</pre>` : '';
  return `<div class="dossier-fact" data-state="${_attr(_dossierWord(f))}">`
    + `<div><b>${_attr(f.code || '?')}</b> <span style="color:var(--dim)">${_attr(f.id || '')}</span> `
    + `<span style="color:${_dossierColor(f.state)}">[${_attr(_dossierWord(f))}]</span>${measure} ${_attr(f.said || '')}</div>`
    + `${why}${meta ? `<div style="color:var(--dim);padding-left:10px">${meta}</div>` : ''}${query}</div>`;
}
// The folded card's line: the dossier at a glance, on one line, the whole in its title.
function _dossierLine(e) {
  const d = _dossierOf(e);
  if (!d) return '';
  return `<div class="judge-why dossier-line" style="-webkit-line-clamp:1" title="${_attr('Dossier, for information: ' + _dossierText(d))}">▤ ${_dossierGlance(d)}</div>`;
}
// The detail: its reads, then each fact. Folded in a <details> where the card has no « ▸ more » of its own.
function _dossierDetail(d) {
  const reads = d.reads && typeof d.reads === 'object' ? d.reads : {};
  const head = [d.T ? 'signal at ' + d.T + (d.T_from ? ' (' + d.T_from + ')' : '') : '', d.step !== undefined && d.step !== '' ? 'step ' + d.step : '',
    d.settled_at ? 'settled ' + d.settled_at : '', d.exercise ? 'exercise' : '', d.file || ''].filter(Boolean).map(w => _attr(w)).join(' · ');
  const facts = (Array.isArray(d.facts) ? d.facts : []).filter(f => f && typeof f === 'object').slice(0, 80);
  return `<div style="color:var(--dim)">${_attr(reads.said || d.said || '')}${reads.why ? ' — ' + _attr(reads.why) : ''}</div>`
    + (head ? `<div style="color:var(--dim)">${head}</div>` : '')
    + (facts.length ? facts.map(_dossierFact).join('') : `<div style="color:var(--dim)">${_attr(d.said || 'no fact')}</div>`);
}
// A card unfolded (judge_card.js), or a card's body in its VM's window: the line at a glance, then the detail.
// Folded, its unfolding is kept across the page's redraws (the state's, every 5 s; its VM's window redrawn with
// it), as _jcOpen keeps a card's: by the card's id, set by its summary's click (dossierFold, glorfindel.js's
// ACTIONS), drawn back as `open`.
const _dossierOpen = new Set();
// JUG12 (the relecture of DPL1): set to what the click makes it, read from the page — its <details> open or not
// before the click (the page's actions run in capture, before the browser folds it) — never a flip of the set's: a
// set and a page that disagreed (a click lost in a redraw) stayed crossed. Without the page's word (a test), flipped.
function _dossierFold(id, open) {
  const k = String(id);
  if (typeof open === 'boolean' ? open : !_dossierOpen.has(k)) _dossierOpen.add(k); else _dossierOpen.delete(k);
}
function _dossierNote(e, folded) {
  const d = _dossierOf(e);
  if (!d) return '';
  const line = `<span>▤ dossier — ${_dossierGlance(d)}</span>`;
  const id = String(e.id || '');
  if (folded) return `<details class="esc-context dossier"${_dossierOpen.has(id) ? ' open' : ''} ${_on('click', 'stop')}><summary style="cursor:pointer" ${_on('click', 'dossierFold', id)}>${line}</summary>${_dossierDetail(d)}</details>`;
  return `<div class="esc-context dossier">${line}${_dossierDetail(d)}</div>`;
}
// The ISOLATED badge: the dossier there, its unreadable and waiting facts counted, the line in its title.
function _dossierChip(s) {
  const d = _dossierOf(s);
  if (!d) return '';
  const c = d.counts && typeof d.counts === 'object' ? d.counts : {};
  const bad = Number(c.illisible || 0) + Number(c.non_compose || 0), waiting = Number(c.en_attente || 0);
  const color = d.status !== 'composed' || bad ? 'var(--yellow)' : waiting ? 'var(--cyan)' : 'var(--dim)';
  const words = d.status !== 'composed' ? ' · ' + (d.status === 'unreadable' ? 'unreadable' : 'not composed')
    : (bad ? ` · ${bad} unreadable` : '') + (waiting ? ` · ${waiting} waiting` : '');
  const base = 'font-size:8px;font-weight:600;padding:0 4px;border-radius:3px;flex-shrink:0;border:1px solid var(--border)';
  return ` <span style="${base};color:${color}" title="${_attr('Dossier, for information: ' + _dossierText(d) + '\n' + String((d.reads && d.reads.said) || d.said || ''))}">▤ dossier${_attr(words)}</span>`;
}
