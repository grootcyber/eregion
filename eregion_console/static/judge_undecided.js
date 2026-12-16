// UND2 (Jonathan 16/12, on a mockup, one question at a time, « Un doublon jugé seul »): a card « Detection not
// decided by the model » judged without opening it. The watch writes on it, for the console (UND1,
// glorfindel/card_rows.py): `rows`, one entry per source address — its source, its failed attempts, its VM, the login
// the correlation saw (`login`, written plain) —, the newest first, ten at most; `rows_omitted`, what that bound left
// out (it may count more, never less); `dedup_of`, the decision whose window held the latest duplicate (its signal,
// its time, its action, whether it ran, the address its row named); `rows_since`, when the watch began to keep them —
// after the card's first detection, the watch restarted during its life: « since … », never a total. Two lines under
// its head, folded and unfolded
// (Q1: A):
//   source    one address: it, its failed attempts, its login. Several (Q2: B): one line that sums them up — how
//             many, their attempts, the logins seen (red, their addresses named), not checked (amber, named), none
//             seen (grey, counted); unfolded, each address on its line in Happened, the graver first
//   decided   when, for which address, its action, done or not, « ▸ its card » (its VM's window, on it), its verdict
//             when it was judged; « another address » in amber: nothing was decided for this one
// Facts, never a verdict: the console never says « noise » nor « threat ». A login said only where the watch could
// check one (a row with its attempts, or a login it said): another rule's row says its address. The card decided,
// found by its signal among the page's cards, else in the store by the console's server (`dedup_card`,
// eregion_console/undecided_view.py); found nowhere — a decision without an action writes none, a card folded into an
// earlier one keeps that one's signal, a store purged — « its card: not found », grey, never a link. A card from
// before UND1 has none of these fields: drawn as before. Everything from the store through _attr; the counts through
// Number. Plain functions on the page's globals (_attr, _on, actionLabelVerb, _escById, _toJudge), run as they are by
// tests/unit/test_console_judge_undecided.py.

const _UND_ZONED = /(?:Z|[+-]\d{2}:?\d{2})$/i;
// How long before the card's latest detection a decision is still placed: its dedup's window is 300 s; past a day,
// the time is not trusted (a clock of another kind, a field forged) — never a number then.
const _UND_PLACED_MS = 24 * 3600 * 1000;
// Its entries' logins, the graver first: a login seen, then not checked (the watch could not, or never ran), then
// none seen; a state this page does not know sits with the not checked — shown raw, never green.
const _UND_RANK = { seen: 0, unchecked: 1, not_checked: 2, none_seen: 4 };

function _undText(v) { return typeof v === 'string' ? v.trim() : ''; }
// A card's entries: on a card `undecided_detection` that carries `rows` (UND1) — else null, drawn as before.
function _undOf(c) {
  if (!c || c.escalation_type !== 'undecided_detection' || !Array.isArray(c.rows)) return null;
  return c.rows.filter(r => r && typeof r === 'object' && !Array.isArray(r));
}
function _undOmitted(c) {
  const n = Number(c && c.rows_omitted);
  return Number.isInteger(n) && n > 0 ? n : 0;
}
// Its failed attempts: a whole number ≥ 0, else null (another rule's row).
function _undAttempts(r) {
  const n = r.attempts;
  return typeof n === 'number' && Number.isInteger(n) && n >= 0 ? n : null;
}
function _undLoginOf(r) { return _undText(r.login) || 'not_checked'; }
// A login is said where the watch could check one: a row with its attempts, or a login it said.
function _undSaid(r) { return _undAttempts(r) !== null || _undLoginOf(r) !== 'not_checked'; }
function _undRank(r) {
  const s = _undLoginOf(r);
  return Object.hasOwn(_UND_RANK, s) ? _UND_RANK[s] : 3;
}
function _undN(n, one, many) { return `${Number(n)} ${n === 1 ? one : many}`; }
// A login's time: « HH:MM:SS UTC » when it has its zone; else as written (the watch's text, bounded), never a guess.
function _undAt(at) {
  const s = _undText(at), t = new Date(s);
  if (s && _UND_ZONED.test(s) && !Number.isNaN(t.getTime())) return t.toISOString().slice(11, 19) + ' UTC';
  return s;
}
// When the watch began to keep the card's entries, if after its first detection (it restarted during the card's
// life): « since HH:MM:SS UTC », the line never a total then; a time unreadable on either side: not placed, never a
// total either. '' when the entries cover the whole card (or a card from before the field).
function _undSince(c) {
  const since = _undText(c.rows_since);
  if (!since) return '';
  const t = new Date(since), first = _undText(c.first_seen), u = new Date(first);
  const title = 'The watch restarted during this card\'s life: its addresses are kept since then — never a total';
  if (!_UND_ZONED.test(since) || Number.isNaN(t.getTime()) || !_UND_ZONED.test(first) || Number.isNaN(u.getTime())) {
    return `<span class="jw-dim" title="${title}">since a time not placed</span>`;
  }
  return t > u ? `<span class="jw-dim" title="${title}">since ${_attr(t.toISOString().slice(11, 19))} UTC</span>` : '';
}
function _undAddr(s) {
  return s ? `<b class="jw-name" title="${_attr(s)}">${_attr(s)}</b>` : '<span class="jw-dim">no address on the row</span>';
}

const _UND_COMPROMISED = '<span class="jw-badge jw-grave" title="A login from this address followed its failures, on this VM: look at the account">account maybe compromised</span>';
// What the login says, as the watch wrote it.
function _undLogin(r) {
  const s = _undLoginOf(r);
  if (s === 'seen') {
    const ls = Array.isArray(r.logins) ? r.logins.filter(l => l && typeof l === 'object') : [];
    const l = ls[0];
    const said = l ? [_undText(l.account) || '?', _undText(l.method), _undAt(l.at)].filter(Boolean).join(', ') : '';
    const more = ls.length > 1 ? ` <span class="jw-dim">+${Number(ls.length - 1)} more</span>` : '';
    return `<span class="jw-crit" title="The correlation saw a login from this address on its VM, after the failures">`
      + `${said ? 'logged in: ' + _attr(said) : 'logged in after the failures'}</span>${more} ${_UND_COMPROMISED}`;
  }
  if (s === 'none_seen') return '<span class="jw-dim" title="The watch read this VM\'s logins over the rule\'s window: none from this address">no login from it seen (checked)</span>';
  if (s === 'unchecked') return '<span class="jw-amb" title="The correlation tried and could not read the logins: a query failed, its cap of queries for a pass, or a row that names no VM">login not checked: the watch could not read the logins</span>';
  if (s === 'not_checked') return '<span class="jw-amb" title="The correlation never ran on this row: what nothing said checked is never said checked">login not checked by the watch</span>';
  return `<span class="jw-raw" title="Said by the watch, unknown to this page">${_attr(s)}</span>`;
}
// One entry: its address, its failed attempts, its login (where one is said); `vm`: its VM too (unfolded).
function _undOne(r, vm) {
  const n = _undAttempts(r), on = vm ? _undText(r.vm) : '';
  return _undAddr(_undText(r.source))
    + (n !== null ? ` · ${_undN(n, 'failed attempt', 'failed attempts')}` : '')
    + (_undSaid(r) ? ` · ${_undLogin(r)}` : '')
    + (on ? ` <span class="jw-dim">· on ${_attr(on)}</span>` : '');
}
// Up to two addresses named, the others in its title.
function _undNamed(rs) {
  const names = rs.map(r => _undText(r.source) || 'no address');
  const shown = names.slice(0, 2).map(s => _attr(s)).join(', ') + (names.length > 2 ? ', …' : '');
  return `<span title="${_attr(names.join(', '))}">(${shown})</span>`;
}
// Several entries (Q2: B): one line that sums them up — only the grave addresses named.
function _undSum(rows, omitted, since) {
  const without = rows.filter(r => !_undText(r.source)).length;
  const out = [(without ? `${_undN(rows.length, 'entry', 'entries')} <span class="jw-dim">(${Number(without)} without an address)</span>`
    : _undN(rows.length, 'address', 'addresses')) + (since ? ' ' + since : '')];
  if (omitted) out.push(`<span class="jw-dim" title="The card keeps ten addresses, the newest; this count may be more than were left out, never less">up to ${Number(omitted)} more not kept</span>`);
  const tries = rows.map(_undAttempts).filter(n => n !== null);
  if (tries.length) out.push(_undN(tries.reduce((a, b) => a + b, 0), 'failed attempt', 'failed attempts') + (omitted ? ` over these ${Number(rows.length)}` : ''));
  const said = rows.filter(_undSaid);
  const seen = said.filter(r => _undLoginOf(r) === 'seen');
  const open = said.filter(r => _undRank(r) > 0 && _undRank(r) < 4);
  const none = said.filter(r => _undLoginOf(r) === 'none_seen');
  if (seen.length) out.push(`<span class="jw-crit">${Number(seen.length)} logged in ${_undNamed(seen)}</span> ${_UND_COMPROMISED}`);
  if (open.length) out.push(`<span class="jw-amb" title="Not checked: the watch could not read the logins, or never ran on these rows">${_undN(open.length, 'login not checked', 'logins not checked')} ${_undNamed(open)}</span>`);
  if (none.length) out.push(`<span class="jw-dim">${Number(none.length)} with no login seen</span>`);
  return out.join(' · ');
}
// The line source, under its head — kept in the sky's narrow list, as the target was (judge-target). '' with no entry.
function _undSource(c) {
  const rows = _undOf(c);
  if (!rows || !rows.length) return '';
  const omitted = _undOmitted(c), since = _undSince(c);
  const said = rows.length === 1
    ? _undOne(rows[0], false) + (omitted ? ` <span class="jw-dim">· up to ${Number(omitted)} more not kept</span>` : '')
      + (since ? ' · ' + since : '')
    : _undSum(rows, omitted, since);
  return `<div class="judge-why judge-target jw-line und-line"><span class="jw-lab">source</span>${said}</div>`;
}
// Unfolded, in Happened: each address on its line, the graver first, then the newest (Q2: B, « le détail se lit en
// dépliant la carte »). '' for one entry: its line under the head says it all.
function _undDetail(c) {
  const rows = _undOf(c);
  if (!rows || rows.length < 2) return '';
  const ranked = rows.map((r, i) => [r, i]).sort((a, b) => _undRank(a[0]) - _undRank(b[0]) || a[1] - b[1]).map(x => x[0]);
  const omitted = _undOmitted(c), since = _undSince(c);
  return `<div class="und-rows"><div class="jc-notes-h">the addresses · ${Number(rows.length)}${since ? ' · ' + since : ''}${omitted ? ` · up to ${Number(omitted)} more not kept` : ''}</div>`
    + ranked.map(r => `<div class="und-row">${_undOne(r, true)}</div>`).join('') + '</div>';
}

// When it was decided: « 153 s before » (« 4 min before ») the card's latest detection, when that one was a
// duplicate and the decision falls in the day before it; else its time, else nothing placed.
function _undBefore(c, rows, d) {
  const at = _undText(d.at), t = new Date(at);
  if (!at || !_UND_ZONED.test(at) || Number.isNaN(t.getTime())) return '<span class="jw-dim">at a time not said</span>';
  const last = _undText(c.last_seen) || _undText(c.first_seen), u = new Date(last);
  if (!last || !_UND_ZONED.test(last) || Number.isNaN(u.getTime()) || u < t || u - t > _UND_PLACED_MS) {
    return '<span class="jw-dim" title="Its time does not fall in the day before this card\'s latest detection">at a time not placed</span>';
  }
  const s = Math.round((u - t) / 1000), dup = rows[0] && rows[0].kind === 'dedup';
  if (!dup) return `at ${_attr(t.toISOString().slice(11, 19))} UTC`;
  return `<span title="Before this card's latest detection, a duplicate">${s < 120 ? `${Number(s)} s` : `${Number(Math.round(s / 60))} min`} before</span>`;
}
// The card decided: as the server found it in the store (`dedup_card`); on the page, by its id, else by its signal
// among the cards this page holds (a decided card the page drew since) — never this card, never a duplicate's.
function _undCardOf(c, d) {
  const kept = c.dedup_card && typeof c.dedup_card === 'object' && !Array.isArray(c.dedup_card) && _undText(c.dedup_card.id) ? c.dedup_card : null;
  const held = [...Object.values(typeof _escById === 'object' && _escById ? _escById : {}), ...(Array.isArray(_toJudge) ? _toJudge : [])]
    .filter(x => x && typeof x === 'object' && x.id && x.id !== c.id && x.escalation_type !== 'undecided_detection');
  const sid = _undText(d.signal_id);
  const page = (kept && held.find(x => x.id === kept.id)) || (sid && held.find(x => x.signal_id === sid)) || null;
  return { page, kept };
}
const _UND_LOST = 'No card carries its signal: a decision without an action writes none, a card folded into an earlier one keeps that one\'s signal, a store purged lost it';
// « ▸ its card » when the page holds it (its VM's window, on it); its verdict when judged; else said, grey.
function _undLink(c, d) {
  const { page, kept } = _undCardOf(c, d);
  const verdict = _undText((page && page.verdict) || (kept && kept.verdict));
  const judged = verdict ? ` <span class="jw-dim">(judged ${_attr(verdict)})</span>` : '';
  if (page) {
    return ` · <button type="button" class="jc-more und-link" ${_on('click', 'openJudgeLine', String(page.id))} title="Open the card of that decision, in its VM's window">▸ its card</button>${judged}`;
  }
  if (kept) {
    const st = _undText(kept.status);
    return ` · <span class="jw-dim" title="Out of this page: judged, or resolved">its card: ${verdict ? 'judged ' + _attr(verdict) : _attr(st || 'resolved')}</span>`;
  }
  return ` · <span class="jw-dim" title="${_attr(_UND_LOST)}">its card: not found</span>`;
}
// The line decided: when, for which address, its action, done or not, its card; amber when it was about another.
const _UND_MAYBE = 'The card keeps ten entries, the newest: the address decided may be among those not kept, or every one not kept may be it — the rows kept cannot tell';
function _undDecided(c) {
  const rows = _undOf(c), d = c && c.dedup_of;
  if (!rows || !d || typeof d !== 'object' || Array.isArray(d)) return '';
  const addr = _undText(d.address), action = _undText(d.action), omitted = _undOmitted(c);
  const sources = [...new Set(rows.map(r => _undText(r.source)).filter(Boolean))];
  const covered = !!addr && sources.includes(addr);
  const whom = !addr ? '' : covered && sources.length === 1 && rows.length === 1 && !omitted ? ', for this address' : `, for ${_undAddr(addr)}`;
  const what = action ? `${_attr(actionLabelVerb(action))} — ${d.executed === true ? 'done' : 'not done'}` : 'no action';
  // JUG12 (UND2's relecture): with entries not kept, a badge says « maybe » where the rows kept cannot settle it — the
  // address decided may be among those left out (« another »), or all of those left out may be it (« others »).
  const chip = !addr || !sources.length ? ''
    : !covered ? (omitted ? `<span class="jw-badge jw-amb" title="${_UND_MAYBE}">maybe another address</span>`
      : '<span class="jw-badge jw-amb" title="The decision of before was about another address: nothing was decided for this one">another address</span>')
    : sources.length > 1 ? `<span class="jw-badge jw-amb" title="The decision of before was about one of these addresses: nothing was decided for the others">${omitted ? 'other addresses' : _undN(sources.length - 1, 'other address', 'other addresses')}</span>`
    : omitted ? `<span class="jw-badge jw-amb" title="${_UND_MAYBE}">maybe other addresses</span>`
    : '';
  return `<div class="judge-why jw-line und-line"><span class="jw-lab">decided</span>${_undBefore(c, rows, d)}${whom}: ${what}${_undLink(c, d)}${chip ? ' ' + chip : ''}</div>`;
}
// Both lines, under its head; '' for a card that carries neither.
function _undLines(c) { return _undSource(c) + _undDecided(c); }
