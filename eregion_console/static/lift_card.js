// ── The lift after a restore and the probation, as a human sees them (LEV5, #1655) ─────────────────
// docs/design/levee-probation.md §3, §4.4, §4.6, §6. Loaded before glorfindel.js, whose helpers it uses at
// call time (_attr, _on, _post, _seg, _settled, openModal, closeModal, toast, refreshState, _guardReadOnly,
// _escById, _pendingActions, renderInfra, _cliTail).
//
// The page decides nothing: the SERVER reads the door (GET /api/lift/<vm>) and says it; a lift whose door
// reads open or unreadable is never one click (Codex 9) — the human types the state the server read, the lift
// carries it back, and the server refuses it if the door no longer reads so. A button only adds a guard
// (« Keep in quarantine »); « Release hold » takes the VM's name typed. Every text from the cloud goes
// through _attr (#254); no inline handler (#257): _on and the page's ACTIONS.

const _LIFT_DOOR_CHIP = {
  open: { color: 'var(--red)', label: 'door open' },
  unreadable: { color: 'var(--orange)', label: 'door unreadable' },
  closed: { color: 'var(--green)', label: 'door closed' },
};
const _LIFT_NOT_ONE_CLICK = new Set(['open', 'unreadable']);
// The cards of the lift (glorfindel/response/lift.py CARDS) and of the probation (LEV4, LEV5).
const _LIFT_CARDS = new Set(['release_hold', 'lift_signal_after_restore', 'lift_human', 'lift_door_open',
  'lift_reinfection', 'lift_ports_open']);
const _LIFT_WORDS = { open: 'held', closed: 'not held', unreadable: 'unreadable', not_read: 'not read' };
const _LIFT_CSS = 'font-size:8px;font-weight:600;padding:0 4px;border-radius:3px;flex-shrink:0;border:1px solid var(--border)';

// « PROBATION · until HH:MM UTC (date) », what suspends or ends it in its title.
function _probationBadge(s) {
  if (!s || s.type !== 'probation') return '';
  const title = [s.next, s.ports, s.reisolations ? `reisolated ${Number(s.reisolations)} time(s)` : '']
    .filter(Boolean).join('\n');
  return `<span class="badge probation" style="font-size:9px;cursor:default;color:var(--cyan);border:1px solid color-mix(in srgb,var(--cyan) 45%,transparent)" title="${_attr(title)}">${_attr(s.said || 'PROBATION')}</span>`;
}
// The same, unfolded on the tile: the badge and, beside it, what suspends or ends it.
function _probationRow(s) {
  const b = _probationBadge(s);
  return b ? `<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">${b}<span style="color:var(--dim);font-size:9px">${_attr(s.next || '')}</span></div>` : '';
}

// An isolated VM's lift: its door as the server read it (a chip), its hold; `buttons`: « Keep in quarantine »,
// or « Release hold » when one holds it.
function _liftChip(s, vmName, buttons) {
  const l = s && s.lift;
  if (!l || typeof l !== 'object') return '';
  const chip = _LIFT_DOOR_CHIP[l.door];
  const door = chip ? ` <span style="${_LIFT_CSS};color:${chip.color}" title="${_attr(l.said || '')}">⚿ ${chip.label}</span>` : '';
  const h = l.hold && typeof l.hold === 'object' ? l.hold : null;
  const held = h ? ` <span style="${_LIFT_CSS};color:var(--yellow)" title="${_attr('Kept in quarantine by ' + (h.by || '?') + (h.at ? ' at ' + h.at : '') + (h.why ? ': ' + h.why : '') + '. The watch never lifts this VM alone while it holds; a human\'s lift still passes, with a warning, and the hold stays.')}">HELD</span>` : '';
  if (!buttons) return door + held;
  const btn = h
    ? `<button class="action" style="font-size:8px;padding:0 5px" ${_on('click', 'confirmReleaseHold', vmName)}>Release hold</button>`
    : `<button class="action" style="font-size:8px;padding:0 5px" ${_on('click', 'confirmKeepInQuarantine', vmName)} title="A guard only: the watch never lifts this VM alone while it holds; a human's lift passes with a warning">Keep in quarantine</button>`;
  return `${door}${held} ${btn}`;
}

// A card of the lift: the door the watch noted on it (or the VM's), « Verify » on a door's card, « Lift into
// probation » (the confirmation tied to the door), and what lift_human lacks in the console.
function _liftNote(e, vmName) {
  if (!e || !_LIFT_CARDS.has(e.escalation_type) || e.status === 'resolved') return '';
  const vm = vmName || String(e.resource_id || '').split('/').pop();
  const read = e.door_read && typeof e.door_read === 'object' ? e.door_read : null;
  const lines = [];
  if (read) {
    const chip = _LIFT_DOOR_CHIP[read.verdict] || _LIFT_DOOR_CHIP.unreadable;
    const why = (Array.isArray(read.why) ? read.why : []).slice(0, 4).map(w => _attr(w)).join(' · ');
    lines.push(`<div class="esc-context" style="color:${chip.color}">⚿ ${chip.label} — rights ${_attr(_LIFT_WORDS[read.verdict] || read.verdict)} · read ${_attr(String(read.read_at || '?').slice(0, 19).replace('T', ' '))} UTC${why ? ` — ${why}` : ''}</div>`);
  }
  if (e.door_check_requested) lines.push(`<div class="esc-context" style="color:var(--dim)">Verify asked ${_attr(String(e.door_check_requested).slice(11, 19))} UTC: the watch reads the door at its next pass.</div>`);
  if (e.escalation_type === 'lift_human') lines.push(`<div class="esc-context" style="color:var(--dim)">Marked &quot;human lift after a restore&quot; (assets.lift_human): set in glorfindel-config.yaml only — no operation of the console's configuration carries it yet.</div>`);
  const verify = e.escalation_type === 'lift_door_open'
    ? `<button class="action" ${_on('click', 'verifyDoor', e.id)} title="The watch reads the door now (read only): nothing lifted">🔎 Verify</button>` : '';
  const lift = `<button class="action danger" ${_on('click', 'liftAsk', vm, 'release')} title="The door read by the server first; never one click when it reads open or unreadable">↩️ Lift into probation</button>`;
  return `${lines.join('')}<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px">${verify}${lift}</div>`;
}

// The confirmation of a lift (Release, Reset), tied to the door's state the server read (Codex 9).
async function liftAsk(vmName, gesture) {
  if (_guardReadOnly()) return;
  let l;
  try { l = await (await fetch(`/api/lift/${_seg(vmName)}`)).json(); }
  catch (err) { toast('✗ ' + err.message); return; }
  if (!l || l.error) { toast('✗ ' + ((l && l.error) || 'the lift could not be read'), 8000); return; }
  const revert = gesture === 'revert';
  const lines = [revert ? 'Remove isolation AND all IP blocks in one operation.'
                        : 'Remove the NSG isolation rule. IP blocks (if any) remain active.',
    'The door, as the server read it: ' + String(l.said || '?') + '.'];
  if (l.hold) lines.push('Kept in quarantine by ' + String(l.hold.by || '?') + ': the watch never lifts it alone; a human\'s lift passes with a warning, and the hold stays until released.');
  if (l.lift_human && l.lift_human.marked) lines.push('Marked "human lift after a restore": only a human lifts it. ' + String(l.lift_human.missing || ''));
  if (l.probation && l.probation.said) lines.push('Probation: ' + String(l.probation.said));
  const title = (revert ? 'Reset ' : 'Release isolation — ') + vmName;
  const cmd = `glorfindel ${revert ? 'reset' : 'release'} ${vmName} --yes` + (_LIFT_NOT_ONE_CLICK.has(l.door) ? ' --door ' + l.door : '');
  const run = door => (revert ? doRevert(vmName, door) : doRelease(vmName, door));
  if (!_LIFT_NOT_ONE_CLICK.has(l.door)) {
    openModal(title, lines.join('\n'), cmd, revert ? '⟳ Reset' : '↩️ Release', 'danger', () => run(''));
    return;
  }
  lines.push(`Never one click: type "${l.door}" — the door's state you read — to lift. The server refuses the lift if the door no longer reads so.`);
  _typedModal(title, lines.join('\n'), cmd, revert ? '⟳ Reset' : '↩️ Lift into probation', l.door, () => run(l.door));
}

// A confirmation that takes a word typed: the modal's body as text, an input made by the DOM (never HTML).
function _typedModal(title, body, cmd, label, want, fn) {
  openModal(title, body, cmd, label, 'danger', () => {});
  const input = document.createElement('input');
  input.type = 'text'; input.id = 'lift-typed'; input.autocomplete = 'off';
  input.placeholder = want; input.style.cssText = 'display:block;margin-top:8px;width:100%';
  document.getElementById('modal-body').appendChild(input);
  document.getElementById('modal-confirm').onclick = () => {
    if (input.value.trim() !== want) { toast('✗ Type "' + want + '" to confirm', 5000); return; }
    closeModal(); fn();
  };
  input.focus();
}

// « Keep in quarantine » (Q12): a guard only — the lift after a restore held.
function confirmKeepInQuarantine(vmName) {
  if (_guardReadOnly()) return;
  openModal('Keep in quarantine — ' + vmName,
    'The lift after a restore is held until a human releases the hold: the watch never lifts this VM alone. A human\'s lift still passes, with a warning, and the hold stays. Nothing changes on Azure.',
    `glorfindel lift-hold set ${vmName} --yes`, 'Keep in quarantine', 'action', () => _liftHold(vmName, 'hold_lift', ''));
}

// « Release hold » (Q15): a human's gesture, the VM's name typed, traced.
function confirmReleaseHold(vmName) {
  if (_guardReadOnly()) return;
  _typedModal('Release hold — ' + vmName,
    'The hold taken off: the lift after a restore follows its rule again (the watch may lift the VM into probation). Type the VM\'s name to release it.',
    `glorfindel lift-hold clear ${vmName} --yes`, 'Release hold', vmName, () => _liftHold(vmName, 'clear_lift_hold', vmName));
}

async function _liftHold(vmName, route, confirm) {
  try {
    const q = confirm ? `?confirm=${encodeURIComponent(confirm)}` : '';
    const d = await _settled(await (await _post(`/api/action/${route}/${_seg(vmName)}${q}`)).json());
    if (d.ok) toast(route === 'hold_lift' ? '✓ Kept in quarantine — ' + vmName : '✓ Hold released — ' + vmName);
    else toast('✗ ' + (d.error || _cliTail(d.stdout) || d.stderr || '?'), 10000);
  } catch (err) { toast('✗ ' + err.message); }
  finally { refreshState(); }
}

// « Verify » on a card lift_door_open (§4.6): asked to the watch, which reads the door at once and notes it on
// the card. The page waits a minute for it, then says it did not come.
async function verifyDoor(escId) {
  const before = String(((_escById[escId] || {}).door_read || {}).read_at || '');
  let d;
  try { d = await (await _post(`/api/lift/verify/${_seg(escId)}`)).json(); }
  catch (err) { toast('✗ ' + err.message); return; }
  if (d.error) { toast('✗ ' + d.error); return; }
  toast('🔎 Asked to the watch — it reads the door and notes it on the card');
  for (let n = 0; n < 12; n++) {
    await new Promise(r => setTimeout(r, 5000));
    await refreshState();
    const read = ((_escById[escId] || {}).door_read) || {};
    if (String(read.read_at || '') > before) {
      toast('Verify: the door reads ' + String(read.verdict) + ' — rights ' + (_LIFT_WORDS[read.verdict] || read.verdict), 6000);
      return;
    }
  }
  toast('Verify: no reading from the watch in a minute — the door is read once the restore\'s job is judged. The request stays on the card.', 8000);
}
