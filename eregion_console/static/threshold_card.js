// CAL1 (#1323): the confidence threshold learned per action (glorfindel/learned_threshold.py) — what the gate applies to
// each action (raised alone by the verdicts, lowered only as a human accepted, never for a grave technique), read
// only from the console (/api/thresholds); and the card of a lower threshold the verdicts hold, accepted in one click
// (the same path as a card's verdict, never Azure). Nothing from the outside is written raw: every field through
// _attr (glorfindel.js), the numbers through Number.
let _thresholdState = null;

async function _thresholdLoad() {
  try {
    const d = await (await fetch('/api/thresholds')).json();
    _thresholdState = d && typeof d === 'object' ? d : null;
  } catch (e) { _thresholdState = null; /* unread: the popover says so */ }
}
if (typeof document !== 'undefined' && typeof fetch === 'function') {
  _thresholdLoad();
  setInterval(_thresholdLoad, 60000);
}

function _thresholdPct(x) {
  const n = Number(x);
  if (!Number.isFinite(n)) return '—';
  return n > 1 ? 'none alone' : `${Math.round(n * 100)}%`;
}

// The capability popover's lines: each action's threshold, its source, the grave techniques', its target.
function _thresholdCapHtml() {
  const s = _thresholdState;
  if (!s || typeof s !== 'object') return `<div class="cap-line" style="color:var(--dim)">Learned thresholds: not read yet.</div>`;
  if (s.base === null || s.base === undefined) return `<div class="cap-line" style="color:var(--yellow)">${_attr(s.error || 'Learned thresholds unreadable')}</div>`;
  const acts = s.actions && typeof s.actions === 'object' ? Object.entries(s.actions).slice(0, 8) : [];
  const rows = acts.map(([a, x]) => {
    const src = String((x && x.source) || '');
    // CAL1b: a raise held while the store is unreadable is a raise; a lowering accepted lapses after 90 days.
    const color = src === 'raised' || src.startsWith('unreadable · held') ? 'var(--orange)' : src === 'lowered' ? 'var(--green)' : 'var(--dim)';
    const lowering = x && x.lowering !== null && x.lowering !== undefined && src !== 'lowered'
      ? ` · lowering to ${_attr(_thresholdPct(x.lowering))} on a card` : '';
    const lapsed = x && x.expired && typeof x.expired === 'object'
      ? ` · the lowering accepted to ${_attr(_thresholdPct(x.expired.to))} lapsed after 90 days` : '';
    return `<div class="cap-item" title="Target ${_attr(_thresholdPct(x && x.target))} of errors; a band needs ${Number(x && x.min_count) || 0} weighted verdicts (bench 1, human 0.8)">`
      + `${_attr(_capActionLabel(a))}: <b>${_attr(_thresholdPct(x && x.applied))}</b> <span style="color:${color}">(${_attr(src)})</span>`
      + ` · grave ${_attr(_thresholdPct(x && x.applied_grave))}${lowering}${lapsed}</div>`;
  }).join('');
  const err = s.error ? `<div class="cap-line" style="color:var(--yellow)">${_attr(s.error)}</div>` : '';
  return `<div class="cap-group"><div class="cap-head">Confidence threshold per action — base ${_attr(_thresholdPct(s.base))}, floor ${_attr(_thresholdPct(s.floor))}</div>`
    + `${err}${rows}<div class="cap-line" style="color:var(--dim)">Learned from your verdicts and the bench, never from the model's confidence: raising applies alone, lowering waits for your accept on a card; a grave detection and a release never read a lowered one.</div></div>`;
}

// The card of a lower threshold to accept: its action, the base it lowers, the bands behind it.
function _thresholdNote(e) {
  const t = e && e.threshold;
  if (!e || e.escalation_type !== 'threshold_proposal' || !t || typeof t !== 'object') return '';
  const bands = (Array.isArray(t.bands) ? t.bands : []).slice(0, 6)
    .map(b => `${_attr(b.band)}: ${Number(b.cards) || 0} card(s), ${Number(b.bench) || 0} of the bench, errors ${Number(b.errors) || 0} of ${Number(b.weight) || 0}`).join(' · ');
  const acc = t.acceptee && typeof t.acceptee === 'object'
    ? `<div style="font-size:10px;color:var(--green)">accepted ${_attr(String(t.acceptee.at || '').slice(0, 16))} — in force 90 days, while the base and the verdicts hold it</div>`
    : e.status === 'pending'
      ? `<div style="display:flex;gap:5px;margin-top:4px" ${_on('click', 'stop')}><button class="action" title="${_attr(t.action)} then acts alone from ${_attr(_thresholdPct(t.vers))}, never on a grave detection" ${_on('click', 'acceptThreshold', String(e.id))}>✓ Accept ${_attr(_thresholdPct(t.vers))}</button></div>`
      : `<div style="font-size:10px;color:var(--dim)">left: nothing is lowered</div>`;
  return `<div class="esc-context" style="margin:4px 0;font-size:10px">⚖ lower threshold · <b>${_attr(t.action)}</b> ${_attr(_thresholdPct(t.base))} → ${_attr(_thresholdPct(t.vers))}`
    + ` <span style="color:var(--dim)">(target ${_attr(_thresholdPct(t.target))}, ${Number(t.min_count) || 0} weighted verdicts a band, floor ${_attr(_thresholdPct(t.floor))})</span>`
    + `<div style="color:var(--dim)">${bands || 'no band'}</div>${acc}</div>`;
}

async function acceptThreshold(escId) {
  try {
    const d = await (await _post(`/api/escalations/${_seg(escId)}/threshold/accept`, {})).json();
    if (d.error) { toast('✗ ' + d.error); return; }
    toast(`✓ ${d.action}: threshold ${_thresholdPct(d.vers)} accepted`);
    await _thresholdLoad();
    refreshState();
  } catch (e) { toast('✗ ' + e.message); }
}
