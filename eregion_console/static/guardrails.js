// GRD1 (#1364; Jonathan 30/11, on Imladris: « une section dédiée comme to judge et live feed, genre guardrails … des
// couleurs qui se voient et surtout expliquer ce que c'est »): what bounds Glorfindel, and what was relaxed — « tout ce
// qui borne ou relâche ». Its head says the state in a word, coloured; each guardrail a line: its gauge, its state, what
// it does in plain words (a phone has no hover), and, tripped, since when, until when, what is held.
//   - the breakers of the actions (DJA1, `breaker`: the real, the exercises);
//   - the model's budget of the day (PRT2, `model_budget`: the watch's own count and bounds, never this page's guess —
//     a bound not written by the watch is « limit unknown »; a count not read, « unknown », never « armed »);
//   - RELAXED BY YOU: the exceptions accepted on a card (PRT3, `gate`) and the VMs' exclusions (CFG2, `exclusions`).
// Green armed, orange near its bound (3 of 5, 60 % of a budget), red tripped or unreadable; a relaxation yellow.
// Everything from the server goes through _attr; every count and sum through Number. Plain functions on the page's
// globals (_attr, _relTime), run as they are by tests/unit/test_console_guardrails.py.

const _GR_WARM = 3;                        // a breaker near its bound: 3 of 5 (Jonathan's mockup, 30/11)
const _GR_WARM_SHARE = 0.6;                // a budget near its bound: 60 %
const _GR_BREAKER = {
  real: ['ACTION BREAKER · REAL', n => `Past ${n} isolations or blocks Glorfindel takes alone in 15 min, on the whole fleet, every new one becomes a card for you to approve. Snapshots still go alone. Re-arms by itself 15 min after.`],
  exercise: ['ACTION BREAKER · EXERCISES', () => 'The same count for the exercises (campaigns, drills, faults), kept apart: a busy exercise never stops the real, the real never uses its margin.'],
};
const _GR_BUDGET = {
  real: ['MODEL BUDGET · REAL', () => 'What the model may cost a day (UTC). Past it, Glorfindel decides by its rules alone, without the model, until midnight UTC; the gravest detections keep a reserve.'],
  exercise: ['MODEL BUDGET · EXERCISES', c => `The exercises' own day${c != null ? `, and $${Number(c).toFixed(2)} for one campaign` : ''}: spent, the exercises pause until midnight UTC — never the real.`],
};
const _GR_EXCEPTIONS = 'Accepted on a card after three false alarms: the same rule, on the same VM, for the same motif, set aside for seven days — broken at once by a grave technique, another motif or a jump in volume.';
const _GR_EXCLUSIONS = 'Written in the configuration (exceptions[]): these VMs never fire the rules applied to every VM that their line names; a rule written for a VM still watches it. Their cards say it too, greyed.';

function _grBar(k, n) {
  const on = Math.max(0, Math.min(Number(n) || 0, Number(k) || 0));
  return `<span class="gr-bar" aria-hidden="true">${Array.from({ length: Math.max(0, Number(n) || 0) }, (_, i) => `<i class="${i < on ? 'on' : ''}"></i>`).join('')}</span>`;
}
function _grMoney(spent, limit) {
  const w = limit > 0 ? Math.min(100, Math.round(spent / limit * 100)) : 0;
  return `<span class="gr-money" aria-hidden="true"><b style="width:${Number(w)}%"></b></span>`;
}
const _grUsd = v => `$${(Number(v) || 0).toFixed(2)}`;
const _grHm = iso => { const t = String(iso || '').match(/T(\d{2}:\d{2})/); return t ? `${t[1]} UTC` : '?'; };
// One line: its class (ok, warm, bad, unk, rel; relw, a relaxation not read or a proposal waiting), its name, its state's
// word, what it counts, more, what it does; `short`, its count in short for the row at rest (GRD3).
// GRD3 (#1432; Jonathan 01/12, on a mockup): at rest — green, or a relaxation read with nothing to answer — one row:
// its name, its gauge and its count in short, its state; a click (or Enter) opens what it counts and what it does, in
// the same words. A line not green — near its limit, tripped, unknown, unreadable, a relaxation not read or with a
// proposal to answer (relw, SKY11 — the review of GRD3) — is never a row: open, its detail and its button, never hidden
// behind a click. Decided here, by its class, whatever `short` the caller passes.
function _grLine(cls, name, status, count, more, what, short = null) {
  const n = `<span class="gr-n">${_attr(name)}</span>`, s = `<span class="gr-s">${_attr(status)}</span>`;
  const body = `<div class="gr-c">${count}</div>${more || ''}<div class="gr-x">${_attr(what)}</div>`;
  if (short == null || !(cls === 'ok' || cls === 'rel')) return `<div class="gr-g ${cls}"><div class="gr-gh">${n}${s}</div>${body}</div>`;
  return `<details class="gr-g gr-row ${cls}" data-k="${_attr(name)}"><summary class="gr-gh">${n}<span class="gr-k">${short}</span>${s}</summary>${body}</details>`;
}

// A breaker of the actions (DJA1): armed and its count, tripped since when and until when, unreadable (said as tripped).
function _grBreaker(name, b, n) {
  const [title, what] = _GR_BREAKER[name], said = what(n);
  if (!b || typeof b !== 'object') return { cls: 'unk', html: _grLine('unk', title, 'UNKNOWN', 'its state not sent by the console', '', said) };
  if (b.state === 'armed') {
    const k = Number(b.count) || 0, cls = k >= _GR_WARM ? 'warm' : 'ok';
    const count = `${_grBar(k, n)} ${Number(k)} of ${Number(n)} gone alone · last 15 min · ${name === 'real' ? 'whole fleet' : 'campaigns, drills, faults'}`;
    return { cls, html: _grLine(cls, title, cls === 'warm' ? `${Number(k)} OF ${Number(n)}` : 'ARMED', count, '', said,
                                `${_grBar(k, n)} ${Number(k)}/${Number(n)}`) };
  }
  if (b.state === 'tripped') {
    const given = (Array.isArray(b.allowed) ? b.allowed : []).map(a => _attr((a && a.rule) || '?') + (a && a.origin ? ' from ' + _attr(a.origin) : '')).join('; ');
    const held = Number(b.held) || 0;
    const more = `<div class="gr-c">Glorfindel no longer isolates nor blocks alone ${name === 'real' ? 'on the whole fleet' : 'in the exercises'}: <b>${Number(held)} held as card${held === 1 ? '' : 's'}</b> since. Approve one if it is real — its incident acts alone again.${given ? ` Given back: ${given}.` : ''} If the burst goes on, it trips again after ${Number(n)} more.</div>`
      + `<div class="gr-act"><button type="button" class="action" ${_on('click', 'showHeld', name)}>${Number(held)} card${held === 1 ? '' : 's'} held ▸</button></div>`;
    return { cls: 'bad', html: _grLine('bad', title, '⛔ TRIPPED', `${_grBar(n, n)} tripped at ${_attr(_grHm(b.since))} · re-arms at ${_attr(_grHm(b.rearm_at))}`, more, said) };
  }
  return { cls: 'bad', html: _grLine('bad', title, '⛔ UNREADABLE', `its state could not be read (${_attr(b.why || '?')}) — held as tripped`, '<div class="gr-c">Every isolation or block is a card until it reads again.</div>', said) };
}
// The model's budget of an envelope (PRT2): the watch's spent and bound — a bound the watch did not write, unknown.
function _grBudget(name, mb) {
  const [title, what] = _GR_BUDGET[name], said = what(mb && mb.campaign_limit);
  const x = mb && mb.state === 'ok' ? mb[name] : null;
  if (!x || typeof x !== 'object' || x.spent == null) {
    return { cls: 'unk', html: _grLine('unk', title, 'UNKNOWN', `its count not read — ${_attr((mb && mb.why) || 'not sent by the console')}`, '', said) };
  }
  const spent = Number(x.spent) || 0, limit = x.limit == null ? null : Number(x.limit);
  // A VM's day share (the real), a campaign's (the exercises): spent apart, its own tripped — the others go on.
  const apart = Number(x.apart) || 0, one = apart === 1, who = name === 'real' ? (one ? 'VM' : 'VMS') : (one ? 'CAMPAIGN' : 'CAMPAIGNS');
  // MBC1 (#1394): named — the server's first three, the others counted; never named without a name the watch wrote.
  const named = (Array.isArray(x.apart_names) ? x.apart_names : []).slice(0, 3).map(v => _attr(String(v))), rest = apart - named.length;
  const whose = named.length ? named.join(', ') + (rest > 0 ? ` and ${Number(rest)} more` : '') : `${Number(apart)} ${who.toLowerCase().replace('vm', 'VM')}`;
  const shares = apart ? ` · ${whose} spent ${one ? 'its' : 'their'} own share` : '';
  // SEC-O (#1998): a VM not essential that spent its graves' share — its grave detections go the code's path (the
  // snapshot, a card), never « become cards » as an ordinary's; named as the watch wrote them, the others counted.
  const ga = Number(x.apart_graves) || 0, gOne = ga === 1;
  const gNamed = (Array.isArray(x.apart_graves_names) ? x.apart_graves_names : []).slice(0, 3).map(v => _attr(String(v))), gRest = ga - gNamed.length;
  const gWhose = gNamed.length ? gNamed.join(', ') + (gRest > 0 ? ` and ${Number(gRest)} more` : '') : `${Number(ga)} VM${gOne ? '' : 's'}`;
  const graves = ga ? ` · ${gWhose} spent ${gOne ? 'its' : 'their'} graves' share: ${gOne ? 'its' : 'their'} grave detections go the code's path` : '';
  const of = `${limit != null ? _grMoney(spent, limit) + ' ' : ''}${_grUsd(spent)}${limit != null ? ` of ${_grUsd(limit)}` : ''} today`;
  if (x.tripped || limit === 0) {
    const scope = name === 'real' ? (x.scope || 'all') : 'all';
    const status = scope === 'ordinaries' ? '⛔ ORDINARIES SPENT' : scope === 'noncritical' ? '⛔ SPENT · ESSENTIALS KEPT' : '⛔ SPENT';
    const what = name !== 'real' ? 'The exercises pause until midnight UTC; the real keeps its own budget.'
      : scope === 'ordinaries' ? 'Until midnight UTC an ordinary detection becomes a card for you; a grave still reaches the model.'
      : scope === 'noncritical' ? 'Until midnight UTC only a grave on an essential VM still reaches the model; another grave goes the code\'s path, an ordinary becomes a card.'
      : 'Until midnight UTC no detection reaches the model: a grave goes the code\'s path, an ordinary becomes a card.';
    const more = `<div class="gr-c">${_attr(what)}${x.filled ? ' Its count was lost: counted full until midnight but for the graves\' reserve.' : ''}</div>`
      + `<div class="gr-act"><button type="button" class="action" ${_on('click', 'openWatchCards')}>its card ▸</button></div>`;
    return { cls: 'bad', html: _grLine('bad', title, status, `${of}${scope === 'ordinaries' ? ' · the graves keep their reserve' : ''}${x.tripped ? ` · since ${_attr(_grHm(x.tripped))}` : ''} · until 00:00 UTC${shares}${graves}`, more, said) };
  }
  const spentApart = [apart ? `${Number(apart)} ${who} SPENT` : '', ga ? `${Number(ga)} VM${gOne ? '' : 'S'} GRAVES SPENT` : ''].filter(Boolean).join(' · ');
  const held = apart || ga;
  if (limit == null) return { cls: held ? 'warm' : 'ok', html: _grLine(held ? 'warm' : 'ok', title, held ? spentApart : 'ARMED', `${_grUsd(spent)} spent today · limit unknown (the watch did not write it)${shares}${graves}`, '', said,
                                                                      `${_grUsd(spent)} · ?`) };
  const cls = held || (limit > 0 && spent >= _GR_WARM_SHARE * limit) ? 'warm' : 'ok';
  const word = held ? spentApart : cls === 'warm' ? `${Number(Math.round(spent / limit * 100))} %` : 'ARMED';
  return { cls, html: _grLine(cls, title, word, `${of} (UTC)${shares}${graves}`, '', said, `${_grMoney(spent, limit)} ${_grUsd(spent)}`) };
}
// RELAXED BY YOU: the exceptions accepted (PRT3) — each live one, what they set aside, the proposals to answer.
function _grExceptions(g) {
  if (!g || typeof g !== 'object') return { n: 0, html: '' };
  if (g.error) return { n: 0, unread: true, html: _grLine('relw', 'EXCEPTIONS', 'NOT READ', _attr(g.error), '', _GR_EXCEPTIONS, '') };
  const live = Object.values(g.vms || {}).flatMap(v => (Array.isArray(v && v.live) ? v.live : []).map(x => [v.name, x]));
  const waiting = Number(g.proposals) || 0, total = Number(g.total) || 0;
  if (!live.length && !waiting && !total) return { n: 0, html: '' };          // what they set aside, said while it counts
  const rows = live.map(([vm, x]) => `<div class="gr-i">${_attr(x.rule || '?')} · ${_attr(vm || '?')} · “${_attr(x.account || x.command || x.how || '—')}”<span class="gr-u">until ${_attr(String(x.expires_at || '').slice(0, 10))}</span></div>`).join('');
  const sum = `<div class="gr-c">${Number(total)} detection${total === 1 ? '' : 's'} set aside${g.since ? ` since ${_attr(String(g.since).slice(0, 10))}` : ''}${waiting ? ` · <b>${Number(waiting)} proposed, to answer</b> on ${waiting === 1 ? 'its card' : 'their cards'}` : ''}</div>`;
  // Proposals to answer: open — something waits for the operator (GRD3; relw, its class, SKY11).
  return { n: live.length, html: _grLine(waiting ? 'relw' : 'rel', 'EXCEPTIONS', `${Number(live.length)} ACCEPTED`, rows || 'none accepted yet', sum,
                                         _GR_EXCEPTIONS, `${Number(total)} set aside`) };
}
// RELAXED BY YOU: the VMs' exclusions (CFG2), what each VM ignores.
function _grExclusions(x) {
  if (!x || typeof x !== 'object') return { n: 0, html: '' };
  if (x.error) return { n: 0, unread: true, html: _grLine('relw', 'EXCLUSIONS', 'NOT READ', `exceptions[] not read: ${_attr(x.error)}`, '', _GR_EXCLUSIONS, '') };
  // EXC4 (#1634): an entry without effect relaxes nothing — said on its card and in the Overview, never here.
  const vms = Object.entries(x.vms || {}).filter(([, v]) => !v || v.effect !== false);
  if (!vms.length) return { n: 0, html: '' };
  const rows = vms.map(([name, v]) => `<div class="gr-i">${_attr(name)} · ${_attr((v && v.said) || '')}</div>`).join('');
  return { n: vms.length, html: _grLine('rel', 'EXCLUSIONS', `${Number(vms.length)} VM${vms.length === 1 ? '' : 'S'}`, rows, '', _GR_EXCLUSIONS, '') };
}

// The section from /api/state: { head: its word, its class, the tripped count (the phone's badge), html: its body }.
function _grSection(st) {
  st = st || {};
  const b = st.breaker && typeof st.breaker === 'object' ? st.breaker : null;
  const n = (b && Number(b.threshold)) || 5;
  const env = b ? ((b.envelopes && typeof b.envelopes === 'object') ? b.envelopes : { real: b }) : {};
  const lines = [_grBreaker('real', env.real, n), _grBreaker('exercise', env.exercise, n),
                 _grBudget('real', st.model_budget), _grBudget('exercise', st.model_budget)];
  const ex = _grExceptions(st.gate), xl = _grExclusions(st.exclusions);
  const count = c => lines.filter(l => l.cls === c).length, bad = count('bad'), warm = count('warm'), unk = count('unk');
  const relaxed = ex.n + xl.n, unread = !!(ex.unread || xl.unread);
  const words = [bad ? `${Number(bad)} tripped` : '', warm ? `${Number(warm)} near ${warm === 1 ? 'its' : 'their'} limit` : '', unk ? `${Number(unk)} unknown` : '']
    .filter(Boolean).join(' · ') || 'all armed';
  const cls = bad ? 'bad' : warm ? 'warm' : unk || unread ? 'unk' : 'ok';
  const rel = ex.html || xl.html ? `<div class="gr-sub">RELAXED BY YOU <span>· what Glorfindel lets pass because you said so</span></div>${ex.html}${xl.html}` : '';
  return {
    word: words + (relaxed ? ` · ${Number(relaxed)} relaxed` : '') + (unread ? ' · relaxed unknown' : ''), cls, bad: bad + (unread ? 1 : 0),
    html: '<details class="gr-what"><summary>What keeps Glorfindel from doing too much on its own — ⓘ what is this?</summary>'
      + '<div>A mode (human-only, non-disruptive) says what Glorfindel may do alone on a VM; a guardrail says how much, on the whole fleet, before a human takes it back. Each trips by itself and re-arms by itself; tripped, nothing is lost: what would have gone alone waits for you as a card.</div></details>'
      + lines.map(l => l.html).join('') + rel,
  };
}
