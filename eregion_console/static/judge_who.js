// JUG8 (#1977; Jonathan 11/12, on a mockup, one question at a time, « La source en tête »): a card of the control
// plane says its source first. Folded, under its head: Who (the caller, its address, the operation's time), What (its
// status, what it is about), Does (nothing taken, nothing proposed); its head a « DETECT ONLY »; the Activity Log's
// phrase in « Line », unfolded. The caller is the watch's field `who` (WHO1, glorfindel/caller_who.py): the console
// reads no name to say who it is — `known` is the watch's, compared on the object id —, never the card's phrase.
//   « operator account »   blue, never green: a fact, not a verdict (`known: operator`)
//   « restore principal »  blue, never green: a fact, not a verdict (`known: restore`, WHO6) — one of
//                           GLORFINDEL_RESTORE_PRINCIPALS; which pair (the console's, the bot's, the workstation's), the
//                           watch does not know, nor does this page
//   « ⚠ Glorfindel's … »    red: its identity, or a rule it manages, written by another
//   amber                   what to look at: an address new for this caller (eregion_console/who_view.py: on none of
//                           its cards of the 30 days, the last 24 hours aside — a stolen token looks like its owner,
//                           its address does not), an unknown caller, a status read at « Start », several callers
//   « injector »            purple, never green: a fact, not a verdict (`known: injector`, WHO2). WHO5: which one,
//                           as the watch wrote it (`who.injector`, from the reading that gave `known`), never read in
//                           the phrase — « injector · Orodruin », « injector · Stratus engine »; a name this page does
//                           not know: « injector » and the name beside it, raw, grey, escaped; a card without it
//                           (before WHO5): « injector » alone, which one the Activity Log line says
//   a `known` or a mark this page does not know: shown raw, grey, escaped — never green
// WHO3 (#2063; Jonathan 17/12, on a mockup, « Qui a fait l'exercice », A): an exercise window that covered the
// operation, and why the card is real all the same — the marks named (« ⚠ not the injector », « ⚠ not the Stratus
// engine ») and, folded, a line Window under Who: the run (a link to its page) and the watch's phrase, as it wrote it
// (`who.window`, glorfindel/caller_who.py `with_window`). « ⚠ outside any window », amber: an injector made it, and
// the watch says no window covered it (`who_outside`, eregion_console/who_view.py) — an injector's identity used out
// of its window.
// To judge's group line (JUG7) says its authors, their addresses, « ⚠ N new address ». Display only: the question,
// the answers, the grouping by rule unchanged; a card without `who` (before WHO1) drawn as before. Everything from the
// store through _attr; the counts through Number. Plain functions on the page's globals (_attr, _relTime, _targetOf,
// _TARGET_KINDS), run as they are by tests/unit/test_console_judge_who.py.

const _WHO_ZONED = /(?:Z|[+-]\d{2}:?\d{2})$/i;
// The status of a row read at the operation's start (glorfindel/agent.py): it may have failed after.
const _WHO_START = new Set(['start', 'started', 'accept', 'accepted']);

// A card's caller: on a card of the control plane that only detects, its `who` — else null (drawn as before).
function _whoOf(c) {
  const w = c && c.escalation_type === 'control_plane_change' && !c.action ? c.who : null;
  return w && typeof w === 'object' && !Array.isArray(w) ? w : null;
}
function _whoText(v) { return typeof v === 'string' ? v.trim() : ''; }
function _whoMarks(w) { return Array.isArray(w.marks) ? w.marks.map(String) : []; }
// « HH:MM UTC » (« HH:MM:SS UTC » with seconds) of a time with its zone; '' else — never a guess (VP1c).
function _whoTime(at, seconds) {
  const s = _whoText(at), t = new Date(s);
  if (!s || !_WHO_ZONED.test(s) || Number.isNaN(t.getTime())) return '';
  return t.toISOString().slice(11, seconds ? 19 : 16) + ' UTC';
}

// Its badges: the graver first, each once — Glorfindel's identity (`known` or its mark), a rule it manages; the
// operator's account; several callers; telemetry incomplete; a `known` or a mark unknown here, raw.
const _WHO_MARKS = {
  glorfindel_identity: ['jw-grave', "⚠ Glorfindel's identity", 'Made under one of the identities Glorfindel acts with: not the operator — look at who holds it'],
  glorfindel_managed: ['jw-grave', '⚠ a rule Glorfindel manages', 'Written by another than Glorfindel: an isolation or a block of its own may be gone'],
  several_callers: ['jw-amb', '⚠ several callers', 'The lines of this operation name several callers: the one named is the last line\'s, perhaps not the one that succeeded'],
  incomplete: ['jw-raw', 'incomplete telemetry', 'The row did not say all the decision reads'],
  // WHO3: the watch's marks of WHO2 and WSUB1 — the line Window says the run and why.
  not_by_injector: ['jw-amb', '⚠ not the injector', "An exercise window covered it, but the injector did not make the operation: real — the line window says why"],
  not_stratus_exercise: ['jw-amb', '⚠ not the Stratus engine', "A window of the Stratus engine named this subscription, but the operation is no exercise of the engine: real — the line window says why"],
};
// WHO6 (#2158): a principal that restores, as the watch knows it (`known: restore`) — the same badge on a card and as
// a group's author, its title on a card only.
const _WHO_RESTORE = ['jw-me', 'restore principal', "Its object id is one of GLORFINDEL_RESTORE_PRINCIPALS, a principal that restores: a fact, not a verdict — which pair, the watch does not know"];
const _WHO_INJECTOR = ['jw-inj', 'injector', "One of an injector's ids (EREGION_INJECTOR_OBJECT_ID: Orodruin; EREGION_STRATUS_OBJECT_ID or _CLIENT_ID: the Stratus engine): a fact, not a verdict — which one, the Activity Log line says"];
// WHO5 (#2079): the injectors this page knows by the name the watch writes (glorfindel/injector_identity.py), each its title.
const _WHO_INJECTORS = {
  'Orodruin': "Orodruin's identity (EREGION_INJECTOR_OBJECT_ID), the injector host: a fact, not a verdict",
  'Stratus engine': "The Stratus engine's identity (EREGION_STRATUS_OBJECT_ID or _CLIENT_ID), on its dedicated subscription: a fact, not a verdict",
};
// WHO5: the injector's badge — its name when the watch wrote one this page knows; another, raw and grey beside « injector »;
// none (a card before WHO5): the badge of before. `titled`: a card's badge (a group's author has none).
function _whoInjector(w, titled) {
  const name = _whoText(w.injector), tip = t => (titled ? t : '');
  if (name && Object.hasOwn(_WHO_INJECTORS, name)) return _whoBadge('jw-inj', `injector · ${name}`, tip(_WHO_INJECTORS[name]));
  const badge = _whoBadge('jw-inj', 'injector', tip(_WHO_INJECTOR[2]));
  return name ? badge + _whoBadge('jw-raw', name, tip("An injector's name said by the watch, unknown to this page")) : badge;
}
const _WHO_OUTSIDE = ['jw-amb', '⚠ outside any window', "An injector made it, and the watch says no exercise window covered it: real — an injector's identity used out of its window"];
function _whoBadge(cls, label, title) {
  return `<span class="jw-badge ${cls}"${title ? ` title="${_attr(title)}"` : ''}>${_attr(label)}</span>`;
}
function _whoBadges(w, c) {
  const marks = _whoMarks(w), known = _whoText(w.known), out = [];
  const glorfindel = known === 'glorfindel' || marks.includes('glorfindel_identity');
  if (glorfindel) out.push(_whoBadge(..._WHO_MARKS.glorfindel_identity));
  if (marks.includes('glorfindel_managed')) out.push(_whoBadge(..._WHO_MARKS.glorfindel_managed));
  if (known === 'operator') out.push(_whoBadge('jw-me', 'operator account', "Its object id is the operator's (EREGION_OPERATOR_OBJECT_ID): a fact, not a verdict — a token of it, used elsewhere, would say the same"));
  else if (known === 'restore') out.push(_whoBadge(..._WHO_RESTORE));           // WHO6
  else if (known === 'injector') out.push(_whoInjector(w, true));                // WHO5: which one, when the watch says
  else if (known && known !== 'glorfindel') out.push(_whoBadge('jw-raw', known, 'Said by the watch, unknown to this page'));
  if (c && c.who_outside === true) out.push(_whoBadge(..._WHO_OUTSIDE));      // WHO3: who_view.outside's, never guessed here
  for (const m of marks) {
    if (m === 'glorfindel_identity' || m === 'glorfindel_managed') continue;
    out.push(Object.hasOwn(_WHO_MARKS, m) ? _whoBadge(..._WHO_MARKS[m]) : _whoBadge('jw-raw', m, 'A mark of the watch, unknown to this page'));
  }
  return out.join('');
}
// Its name, bold; without one, its ids, shortened; how it was read, in grey. Nothing at all: an unknown caller, amber.
function _whoName(w) {
  const name = _whoText(w.name), oid = _whoText(w.oid), app = _whoText(w.app);
  const short = id => (id.length > 8 ? id.slice(0, 8) + '…' : id);
  const extra = [name && app ? `application ${short(app)}` : '', _whoText(w.read_in) === 'claims' ? 'read in Claims' : ''].filter(Boolean);
  const said = name ? `<b class="jw-name" title="${_attr(name)}">${_attr(name)}</b>`
    : oid ? `<b class="jw-name" title="${_attr(oid)}">object ${_attr(short(oid))}</b>`
    : app ? `<b class="jw-name" title="${_attr(app)}">application ${_attr(short(app))}</b>` : '';
  if (!said) return '<span class="jw-amb" title="The row names no caller: neither its Caller nor its Claims">? unknown caller</span>';
  return said + (extra.length ? ` <span class="jw-dim">(${_attr(extra.join(', '))})</span>` : '');
}
// Its address: seen before on this caller's cards (grey), or new (amber); none on the row. Not compared (`who_seen`
// null: the card cannot be placed in time, or its lines name several callers): nothing said of it but its title —
// never the grey of an address seen (relecture 1).
function _whoFrom(c, w) {
  const ip = _whoText(w.ip), seen = c.who_seen && typeof c.who_seen === 'object' ? c.who_seen : null;
  if (!ip) return ' <span class="jw-dim">· no address on the row</span>';
  if (seen && seen.new_address === true) {
    return ' <span class="jw-amb">· from</span> <span class="jw-new" title="On none of this caller\'s cards of the 30 days, the last 24 hours aside">'
      + `${_attr(ip)} · new address</span>`;
  }
  const tip = seen && seen.new_address === false
    ? "Seen on this caller's cards of the 30 days, a day and more before this one"
    : "Not compared with this caller's other cards: this card cannot be placed in time, or its lines name several callers";
  return ` <span class="jw-dim${seen ? '' : ' jw-nc'}" title="${_attr(tip)}">· from ${_attr(ip)}</span>`;
}
// The line Who, under the head — kept in the sky's narrow list, as the target was (judge-target); WHO3: under it, the
// line Window when the watch wrote one.
function _whoLine(c) {
  const w = _whoOf(c);
  if (!w) return '';
  const at = _whoTime(w.at, true);
  return '<div class="judge-why judge-target jw-line jw-who"><span class="jw-lab">who</span>'
    + `${_whoBadges(w, c)}${_whoName(w)}${_whoFrom(c, w)}${at ? ` <span class="jw-dim">· ${_attr(at)}</span>` : ''}</div>`
    + _whoWindow(w);
}
// WHO3: the exercise window that covered the operation, and why the card is real all the same — its run, a link to its
// page, and the watch's phrase as it wrote it (`said`; else its key, raw). '' without one: no window, nothing said.
function _whoWindow(w) {
  const win = w.window && typeof w.window === 'object' && !Array.isArray(w.window) ? w.window : null;
  const run = win ? _whoText(win.run) : '', said = win ? _whoText(win.said) || _whoText(win.why) : '';
  if (!run && !said) return '';
  const parts = [run ? `run <a href="/runs/${encodeURIComponent(run)}" ${_on('click', 'stop')}>${_attr(run)}</a>` : '',
    said ? `<span class="jw-dim" title="${_attr(said)}">${run ? '— ' : ''}${_attr(said)}</span>` : ''];   // cut, whole in its title
  return `<div class="judge-why judge-target jw-line jw-win"><span class="jw-lab">window</span>${parts.filter(Boolean).join(' ')}</div>`;
}

// What it is about, named as To judge names it: « NSG nsg-web », « the control plane », « user alice ».
function _whoOn(c) {
  const t = _targetOf(c);
  if (!t) return '';
  if (t.kind === 'control_plane') return _TARGET_KINDS[t.kind];
  return `${t.kind === 'identity' ? (t.identity_type || 'identity') : _TARGET_KINDS[t.kind]} ${t.name || '?'}`;
}
// What: its status — read at « Start », amber, it may have failed after —, then what it is about (`on`; unfolded,
// the card's own target line says it, with the VMs it covers).
function _whoWhat(c, on) {
  const w = _whoOf(c) || {}, status = _whoText(w.status), about = on ? _whoOn(c) : '';
  const st = !status ? '<span class="jw-dim">no status on the row</span>'
    : _WHO_START.has(status.toLowerCase())
      ? `<span class="jw-amb" title="Read at the operation's start: it may have failed after">${_attr(status)} · may have failed after</span>`
      : `<span class="jw-dim">${_attr(status)}</span>`;
  return st + (about ? ` · on ${_attr(about)}` : '');
}
// Does: nothing — this card only detects; on a line of To judge its technique (its head has it in its window).
function _whoDoes(c, o) {
  return 'nothing taken, nothing proposed'
    + (o && o.line && c.ttp ? ` · ${_attr(c.ttp)}` : '')
    + (c.severity === 'critical' ? ' · <b class="jw-crit">critical</b>' : '')
    + (o && o.line && Number(c.occurrences) > 1 ? ` · ${Number(c.occurrences)}×` : '');
}
// `target`: a line of To judge's What — kept in the sky's narrow list, as the target was (judge-target).
function _whoRow(label, html, target) {
  return `<div class="judge-why${target ? ' judge-target' : ''} jw-line"><span class="jw-lab">${_attr(label)}</span>${html}</div>`;
}
// In Helps: this caller from this address, on its cards of the 30 days.
function _whoHelps(c) {
  const s = _whoOf(c) && c.who_seen && typeof c.who_seen === 'object' ? c.who_seen : null;
  if (!s) return '';
  const n = Number(s.address_cards) || 0, tip = "Its other cards of the 30 days, the same caller from the same address (exercises and the cards judged a real threat or unsure apart)";
  if (s.new_address === true) {
    return `<span class="jc-hint jw-amb" title="${_attr(tip)}">this caller, this address: new in 30 days${n ? ` · ${n}× in the last 24 h` : ''}</span>`;
  }
  return `<span class="jc-hint" title="${_attr(tip)}">this caller, this address: ${n}× in 30 days</span>`;
}
// Its head's time: the operation's (« 10:58 UTC · 27m ago »), else '' (the card's own, as before).
function _whoWhen(c) {
  const w = _whoOf(c), hm = w ? _whoTime(w.at, false) : '';
  return hm ? `${hm} · ${_relTime(_whoText(w.at))}` : '';
}
const _WHO_DETECT = '<span class="chip-detect" title="This card only detects: nothing taken, nothing proposed">DETECT ONLY</span>';

// To judge's group line (JUG7): its authors (a badge if the watch knows them, else their name) and their count, three
// at most; WHO3: « ⚠ N outside any window » in amber, its cards that say it (who_outside, as each card says it), right
// after the authors so that a loaded group's two lines never cut it (WHO4); its addresses; « ⚠ N new address » in
// amber, else « seen before » when each card says it; the cards from before WHO1 counted; its hours. null when none of
// its cards has `who`.
function _whoGroup(cs) {
  const ws = cs.map(c => [c, _whoOf(c)]).filter(([, w]) => w);
  if (!ws.length) return null;
  const by = new Map(), ips = new Set(), fresh = new Set();
  for (const [c, w] of ws) {
    const k = (_whoText(w.oid) || _whoText(w.app) || _whoText(w.name)).toLowerCase();
    const a = by.get(k) || { w, k, n: 0 };
    a.n += 1;
    by.set(k, a);
    const ip = _whoText(w.ip);
    if (ip) ips.add(ip);
    if (ip && c.who_seen && c.who_seen.new_address === true) fresh.add(k + '|' + ip);
  }
  const authors = [...by.values()].sort((x, y) => y.n - x.n);
  const named = authors.slice(0, 3).map(a => `${_whoAuthor(a.w, a.k)} ×${Number(a.n)}`).join(', ')
    + (authors.length > 3 ? ` <span class="jw-dim">and ${Number(authors.length - 3)} more</span>` : '');
  const seenAll = ws.every(([c, w]) => !_whoText(w.ip) || (c.who_seen && c.who_seen.new_address === false));
  const one = ips.size === 1 ? [...ips][0] : '';
  const from = one ? `from ${_attr(one)}` : ips.size ? `${Number(ips.size)} addresses` : 'no address on the rows';
  const news = fresh.size ? ` <span class="jw-new">⚠ ${Number(fresh.size)} new address${fresh.size > 1 ? 'es' : ''}</span>`
    : (ips.size && seenAll ? ', seen before' : '');
  const outside = ws.filter(([c]) => c.who_outside === true).length;
  const away = outside ? ` <span class="jw-new" title="${_attr(_WHO_OUTSIDE[2])}">⚠ ${Number(outside)} outside any window</span>` : '';
  const before = cs.length - ws.length;
  const line = `<div class="judge-why judge-target jw-line jw-who"><span class="jw-lab">who</span>${named}${away}`
    + ` <span class="jw-dim">· ${from}</span>${news}${before ? ` <span class="jw-dim">· ${Number(before)} from before</span>` : ''}</div>`;
  return { line, range: _whoRange(cs) };
}
// An author of a group: a badge if the watch knows it, else its name, else its key shortened, else unknown.
function _whoAuthor(w, k) {
  const known = _whoText(w.known), name = _whoText(w.name);
  if (known === 'operator') return _whoBadge('jw-me', 'operator account', '');
  if (known === 'glorfindel') return _whoBadge('jw-grave', "⚠ Glorfindel's identity", '');
  if (known === 'restore') return _whoBadge(_WHO_RESTORE[0], _WHO_RESTORE[1], '');   // WHO6
  if (known === 'injector') return _whoInjector(w, false);                        // WHO3, WHO5: which one
  if (known) return _whoBadge('jw-raw', known, '');
  if (name) return `<b class="jw-name" title="${_attr(name)}">${_attr(name)}</b>`;
  if (k) return `<b class="jw-name">${_attr(k.length > 8 ? k.slice(0, 8) + '…' : k)}</b>`;
  return '<span class="jw-amb">? unknown caller</span>';
}
// Its cards' hours: « 11:04–11:15 UTC » the same day, else with their dates; '' when none can be placed.
function _whoRange(cs) {
  const ts = cs.map(c => {
    const w = _whoOf(c), s = _whoText(w && w.at) || _whoText(c.first_seen), t = new Date(s);
    return s && _WHO_ZONED.test(s) && !Number.isNaN(t.getTime()) ? t : null;
  }).filter(Boolean).sort((a, b) => a - b);
  if (!ts.length) return '';
  const a = ts[0].toISOString(), b = ts[ts.length - 1].toISOString();
  if (a.slice(0, 16) === b.slice(0, 16)) return `${a.slice(11, 16)} UTC`;
  if (a.slice(0, 10) === b.slice(0, 10)) return `${a.slice(11, 16)}–${b.slice(11, 16)} UTC`;
  return `${a.slice(5, 10)} ${a.slice(11, 16)} – ${b.slice(5, 10)} ${b.slice(11, 16)} UTC`;
}
