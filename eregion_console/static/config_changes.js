// CFG5 (#1319; docs/design/configuration-console.md §3.3, §3.4): the page Configuration says what the watch applies
// and the last changes of glorfindel-config.yaml (/api/config/history) — read from the watch's own directory
// (runs/glorfindel/config/), never computed nor written here.
// - The queue: on (the console asks, the watch writes) or off (the console writes the mode itself); on and the
//   console still mounting the file writable: said.
// - What the watch applies: since when, what it holds until confirmed (a relaxation of the file it does not
//   apply yet: `glorfindel config confirm <unit> --reason <why>` on the host), the configuration lost, the file
//   changed and not applied yet.
// - Each change: when, who (the console's session, the CLI, outside), its operation, its class, what it says
//   loud, the backends it removed, its diff (shown, never applied).
// Everything from the server is written through `_attr` (glorfindel.js); numbers through `Number`.

let _configHistorySeen = null;
const _VIA_SAID = { 'console-token': 'console', cli: 'CLI', outside: 'outside', watch: 'watch' };
const _CLASS_TONE = { relax: 'warn', tighten: 'ok', neutral: 'dim', unknown: 'dim' };

async function _fetchConfigHistory() {
  try {
    const r = await fetch('/api/config/history?limit=30');
    _configHistorySeen = r.ok ? await r.json() : { said: `the history could not be read (HTTP ${Number(r.status)})`, lines: [] };
  } catch (e) {
    _configHistorySeen = { said: `the history could not be read (${e.message})`, lines: [] };
  }
}

function _changeRow(c) {
  const who = (_VIA_SAID[c.via] || c.via || '?') + (c.session ? ' · ' + c.session : '');
  const what = c.op || c.kind || 'change';
  const args = Object.entries(c.args || {}).map(([k, v]) => `${k}=${v}`).join(', ');
  const tone = _CLASS_TONE[c.class] || 'dim';
  const removed = (c.backends_removed || []).length
    ? ` · <span style="color:var(--yellow)">backends removed: ${_attr((c.backends_removed || []).join(', '))}</span>` : '';
  const loud = c.loud ? ` · <span style="color:var(--orange)">${_attr(c.loud)}</span>` : '';
  const diff = c.diff ? `<details><summary style="color:var(--dim);font-size:10px;cursor:pointer">diff (shown, never applied)</summary>`
    + `<pre style="font-size:10px;white-space:pre-wrap;margin:2px 0">${_attr(c.diff)}</pre></details>` : '';
  return `<div class="cfg-row" title="${_attr((c.reasons || []).join(' ; '))}">
      <span class="cfg-key">${_attr(String(c.at || '').slice(0, 16).replace('T', ' '))}</span>
      <span class="cfg-val">${_attr(who)} · ${_attr(what)}${args ? ' (' + _attr(args) + ')' : ''}
        · <span class="cfg-badge ${tone}">${_attr(c.class || '')}</span>${removed}${loud}${diff}</span>
    </div>`;
}

function _heldRow(h) {
  return `<div class="cfg-row relaxed-row" title="${_attr((h.reasons || []).join(' ; '))}">
      <span class="cfg-key">${_attr(h.object)}</span>
      <span class="cfg-val">held since ${_attr(String(h.since || '').slice(0, 16).replace('T', ' '))}
        <span style="color:var(--dim)">· confirm on the host: glorfindel config confirm ${_attr(h.unit)} --reason &lt;why&gt;</span></span>
    </div>`;
}

function _changesConfig() {
  const d = _configHistorySeen;
  if (!d) return '';
  const q = d.queue || {};
  const a = d.applied;
  const warns = [d.said, q.said, a && a.lost ? 'the applied configuration was lost: the prudent default applies, every relaxation held until confirmed' : '',
    d.file_changed ? 'glorfindel-config.yaml changed in the file, not applied yet: the watch reads it again within a minute' : '',
  ].filter(Boolean).map(w => `<div class="relaxed-warn">⚠ ${_attr(w)}</div>`).join('');
  const held = a && Array.isArray(a.held) ? a.held : [];
  const way = q.on
    ? 'Asked through the signed queue: the console deposits, the watch alone writes the file and its history.'
    : 'The queue is off: the console writes the mode itself; the watch sees each change and says it here.';
  const lines = Array.isArray(d.lines) ? d.lines : [];
  return `<div class="cfg-section">
      <div class="cfg-section-title">Changes${lines.length ? ' · ' + Number(lines.length) : ''}${held.length ? ' · ' + Number(held.length) + ' held' : ''}</div>
      ${warns}
      <div style="color:var(--dim);font-size:10px;padding:0 0 4px">${_attr(way)}${a ? ' Applied since ' + _attr(String(a.since || '').slice(0, 16).replace('T', ' ')) + '.' : ''}</div>
      ${held.map(_heldRow).join('')}
      ${lines.map(_changeRow).join('')}
      ${lines.length ? '' : '<div style="color:var(--dim);font-size:11px">No change written yet.</div>'}
    </div>`;
}

// The answer of a change of the mode, once its request settled (`_settled`, glorfindel.js): applied, held, or refused.
// FS1f r1: the mode written, what the watch could not do after it (its receipt's note: the readiness not noted —
// the VM stays in human_only) is a warning with the server's reason, never a « ✓ … on ».
function _modeSaid(d, what) {
  if (d.error) return '✗ ' + d.error;
  const r = d.result || {};
  if (d.via === 'queue' && r.applied === false) return `⏸ ${what}: written, held until confirmed`;
  if (d.via === 'queue' && d.receipt_note) return `⚠ ${what}: written by the watch, which says: ${d.receipt_note}`;
  return `✓ ${what}` + (d.via === 'queue' ? ' — applied by the watch' : '');
}
