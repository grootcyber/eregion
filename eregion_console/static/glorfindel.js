// ── The console's header (console.js) ─────────────────────────────────────────
// This page is Glorfindel's section (/glorfindel), or its configuration (/config). The live
// feed's dot belongs to this page: it sits on the LIVE FEED column, not in the shared header.
const _IS_CONFIG = location.pathname.replace(/\/+$/, '') === '/config';
// MBV1: the header's « ⚡ model breaker » opens the watch's cards here, without leaving the page.
Console.init(_IS_CONFIG ? 'config' : 'glorfindel', { onBreaker: () => openWatchCards() });
if (_IS_CONFIG) document.title = 'Eregion — Config';
// ?card=<id> (a link from Annatar's or Gothmog's page): that card, highlighted in TO JUDGE.
let _focusCard = new URLSearchParams(location.search).get('card');

// ── Label maps (mirrors escalations.py) ────────────────────────────────────────

const ACTION_LABELS = {
  isolate_vm:           'VM isolated from network',
  release_isolation:    'Isolation lifted',
  snapshot:             'Forensic snapshot created',
  block_suspicious_ip:  'Suspicious IP blocked',
  revoke_temp_access:   'Temporary access revoked',
  restore_from_backup:  'Restore from backup',
  delete_resource:      'Resource deleted',
  wipe_storage:         'Storage wiped',
  modify_network_rule:  'Network rule modified',
  escalate_permissions: 'Permissions escalated',
  activate_autonomy:    'Autonomous response held',
  review_isolation:     'Isolation to review (TTL)',
  review_bypass:        'Bypass to review (someone else\'s rule)',
  repair_local_state:   'Local state to repair',
  review_left_rule:     'Rule left to review (it aims at another VM)',
  review_unverified:    'Isolation or block not verified (the check fails)',
  review_gone_vm:       'VM deleted: isolation or block to lift (nothing written)',
  review_drain:         'Session cut pending (Run Command still running on Azure)',
  review_dormant_isolation: 'Possible older isolation to check (nothing taken off)',
  review_recovery:      'Recovery to review (restore read on Azure, release held)',
  review_door:          'Door to review (a third party may keep its rights; never lifted in one click)',   // LEV5
};

// Verb forms — used for actions not yet executed (mode_hold: recommended, pending approval)
const ACTION_LABELS_VERB = {
  isolate_vm:          'Isolate VM',
  release_isolation:   'Release isolation',
  snapshot:            'Create forensic snapshot',
  block_suspicious_ip: 'Block suspicious IP',
  revoke_temp_access:  'Revoke temporary access',
};

function actionLabelVerb(action) {
  return ACTION_LABELS_VERB[action] || ACTION_LABELS[action] || action;
}

const ESC_LABELS = {
  low_confidence:      'low confidence',
  destructive_action:  'destructive action',
  proposed_action:     'unknown action',
  verification_failed: 'verification failed',
  proposed_rule:       'proposed rule',
  posture_gap:         'posture gap',
  mode_hold:           'mode human-only',
  write_blocked:       'write blocked',
  action_failed:       'action failed',
  cycle_failed:        'signal not processed',
  uncharacterized_signal: 'uncharacterized signal',
  release_hold:        'release held',
  detection_blocked:   'detection prevented (rule in place)',
  unattributed_signal: 'not attributed to this VM',
  telemetry_gap:       'telemetry incomplete',
  unstable_decision:   'decision unstable (draws disagree)',
  corroboration_pending: 'awaiting corroboration (the proof from another source not there yet, or not read)',
  uncorroborated_signal: 'not corroborated (a source the VM does not write shows nothing), never in one click',
  floor_proposal:      'isolation proposed by a floor of the code (brute force then root, or a grave technique the decision does not contain), never run alone',
  ceiling_proposal:    'isolation proposed under the rule\'s ceiling (its evidence alone is not enough), never run alone',
  ttl_exceeded:        'TTL exceeded',
  readiness_hold:      'reserves to confirm',
  orphan_rule:         'orphan rule (NIC gone)',
  dormant_isolation:   'possible older Glorfindel isolation (fixed names, never taken off alone)',
  quarantine_altered:  'quarantine NSG altered',
  vm_gone:             'VM deleted (isolation or block still recorded)',
  perimeter_off:       'perimeter rule on an NSG taken off its subnet',
  control_plane_change: 'control plane, detection only',
  identity_change:     'Entra ID, detection only',
  protected_address:   'protected address (never blocked)',
  protected_block:     'block held on an address now protected (the protection never lifts it: unblock by hand)',   // ISO9
  grouped_migrated:    'blocks per address moved into the grouped pair (the form only, never a block)',   // BLK2b4
  lateral_source:      'isolation of the source VM proposed (a brute force from the client\'s network), never run alone',
  lateral_unknown_source: 'brute force from the client\'s network, no monitored VM to isolate (to examine)',
  client_network_unreadable: 'client network unreliable (blocks outside the Internet refused)',
  network_changed:     'named network changed (what its name designates)',
  exposed_block_lifted: 'exposed zone block lifted by Glorfindel (24 h, or the address now another VM\'s)',
  exposed_block_lift_failed: 'exposed zone block: its lift failed (tried again every pass)',
  uncontained_detection: 'detection not contained (snapshot only)',
  bypassed:            'bypassed (an allow before our deny)',
  state_unreadable:    'local state unreadable',
  memory_fallback:     'memory by keys not opened (the watch falls back on the distance)',
  rule_left:           'block rule left (turned, it aims at another VM)',
  unverified:          'not verified (the check fails)',
  account_compromised: 'account maybe compromised (brute force, then a login)',
  compromise_unchecked: 'login after a brute force not checked',
  queue_tampered:      'action queue: a request its service did not write',
  queue_unavailable:   'action queue: the watch\'s register unreadable',
  identity_held:       'identity verb held by the rate (one per card, one an hour for the test tenant)',   // IR1cf
  identity_uncertain:  'identity verb\'s outcome uncertain (Graph may have acted: check the principal by hand)',   // IR1cf r1
  undecided_detection: 'not decided by the model (deduplicated, ceiling, queue full, budget)',
  model_budget_tripped: 'model breaker tripped (the day\'s budget, or the provider\'s limit)',
  action_breaker:      'held: action breaker (beyond 5 isolations or blocks alone in 15 min on the fleet)',
  action_breaker_tripped: 'action breaker tripped (the disruptive autonomy suspended on the whole fleet)',
  logs_silent:         'logs silent (a table the rules read receives nothing)',
  essential_priority_lost: 'essential priority lost outside the queue',
  probation_signal:    'signal during the probation (reisolation proposed)',
  probation_reisolated: 'reisolated during the probation (reinfection?)',
  probation_ended:     'probation ended (ports rule taken off)',
  // LEV5 (#1655): the lift after a restore held by its rule (glorfindel/response/lift.py), the probation begun.
  lift_signal_after_restore: 'lift held: a detection on the VM after the restore',
  lift_human:          'lift held: the VM is marked "human lift after a restore"',
  lift_door_open:      'lift held: a third party may keep its rights on the VM (the door open or unreadable)',
  lift_reinfection:    'lift held: the VM was reisolated during an earlier probation',
  lift_ports_open:     'lift held: an administration port open from the Internet',
  probation_started:   'lifted into probation (information)',
  drain_pending:       'session cut pending (the isolation holds, the cut is followed)',
  autonomous_action:   'taken alone and verified (to judge)',
  gate_exception_proposed: 'exception proposed after three false alarms (accept or refuse)',
  gate_exception_broken: 'accepted exception broken (grave technique, other motif or volume)',
  lesson_proposal:     'a lesson that relaxes, proper to this VM (to accept, narrow and dated)',   // ENQ6a
  threshold_proposal:  'a lower confidence threshold the verdicts hold (to accept, never applied alone)',   // CAL1
};

// Cards anchored on a VM the detection does not name (an Activity Log row, an identity,
// an unattributed detection — glorfindel/bot.py _ANCHORED_TYPES): no button nor command
// aimed at that VM. Detection only (AL1, C2): decided by the code, nothing recommended.
// Not decisions: the cards TO JUDGE leaves out (escalations._NOT_DECISIONS).
const _ANCHORED_TYPES = new Set(['control_plane_change', 'identity_change', 'unattributed_signal']);
const _DETECTION_ONLY = new Set(['control_plane_change', 'identity_change']);
// RTT1 (#1174; Jonathan 25/11, on a mockup): a detection-only card is titled by its rule — `rule_title`,
// written by the rule alone (RTT1a), carried on the card, read again as the Python reads it
// (Console.ruleTitle, console.js). Unreadable or absent (a card from before), the family's neutral title.
// Never from the signal nor the model; the type and its guards do not change.
function _ruleTitle(e) { return Console.ruleTitle(e); }
const _NOT_DECISIONS = new Set(['posture_gap', 'orphan_rule', 'quarantine_altered', 'proposed_rule',
  'readiness_hold', 'ttl_exceeded', 'detection_blocked', 'bypassed', 'state_unreadable', 'rule_left',
  'unverified', 'queue_tampered', 'queue_unavailable', 'drain_pending', 'identity_held', 'identity_uncertain',
  'client_network_unreadable', 'network_changed', 'exposed_block_lifted', 'exposed_block_lift_failed', 'protected_block', 'grouped_migrated',
  'dormant_isolation', 'model_budget_tripped', 'memory_fallback', 'logs_silent', 'action_breaker_tripped', 'essential_priority_lost',
  'lesson_proposal', 'threshold_proposal', 'gate_exception_proposed', 'gate_exception_broken']);   // PRT3: answered or said, never judged
function _isAnchored(e) { return _ANCHORED_TYPES.has(e.escalation_type); }
// A card on an NSG (a quarantine altered, an orphan rule no VM holds) gets an NSG tile.
function _isNsgId(rid) { return /\/providers\/microsoft\.network\/networksecuritygroups\//i.test(rid || ''); }
// A card about Glorfindel's local state (SEC4b: `~/.glorfindel`, no cloud resource) gets
// no tile: it was a phantom VM, counted among the unprotected ones. It stays in the feed.
function _isLocalState(rid) { return /^~\//.test(rid || ''); }

// An autonomous action a gate held back: recommended, NOT executed. It used to read
// "VM isolated from network" as if done, with only an Ack (third review, T14). Say it
// is held, and why, with the one-click approve path every held type deserves.
// Not unattributed_signal: its card is anchored on a VM the detection did not name, and
// the server refuses to execute it (fourth review, Q4).
// SEC-A3b (Q8): corroboration_pending is approved in one click, never uncorroborated_signal (a live source said no).
const _HELD_TYPES = new Set(['mode_hold', 'low_confidence', 'uncharacterized_signal', 'release_hold', 'telemetry_gap', 'unstable_decision', 'floor_proposal', 'ceiling_proposal', 'lateral_source', 'action_breaker', 'corroboration_pending']);
const _APPROVABLE = new Set(['isolate_vm', 'block_suspicious_ip', 'release_isolation', 'snapshot']);
// ATT1 (#936): the actions aimed at the card's VM (eregion_core/action_queue.py VM_AIMED_ACTIONS).
// On a card that says it is unattributed, whatever its type, never an « Approve & execute »: the VM
// is the one the card is filed on, not one the detection names — the server refuses it too.
// SEC-Ed (#954): the snapshot too — the human chooses the VM to snapshot, whatever the card's type.
const _VM_AIMED = new Set(['isolate_vm', 'block_suspicious_ip', 'release_isolation', 'revoke_temp_access', 'snapshot']);
function _aimsLoose(e) { return !!_unattributed(e) && _VM_AIMED.has(e.action); }
function _isHeld(e) {
  return _HELD_TYPES.has(e.escalation_type) && _APPROVABLE.has(e.action)
    && !(e.action === 'snapshot' && e.escalation_type === 'low_confidence')
    && !_aimsLoose(e);
}
// A held snapshot to take by hand (« 📸 Snapshot ») — never on an unattributed card (ATT1): it would
// snapshot the VM the card is filed on, which the detection does not name.
function _looseSnapshot(e) { return e.action === 'snapshot' && !!_unattributed(e); }
// SEC-Ed (#954): what such a card says — the human chooses the VM (a constant, nothing from outside).
const _LOOSE_SNAPSHOT_SAID = 'the detection names no VM: choose the VM to snapshot';
function _isSnapshotPending(e) {
  return e.action === 'snapshot' && e.escalation_type === 'low_confidence' && !_unattributed(e);
}
// JUG1 (#760): a disruptive action Glorfindel took alone, its check held — done, to judge after
// the fact. Nothing to approve on it: it is undone, if judged wrong, by the usual paths.
function _isExecuted(e) { return e.escalation_type === 'autonomous_action'; }

// LEG1 (#1181; Jonathan 25/11, on a mockup): a line from a module says an action by its colour, and
// where it stands by its stroke — dotted and flowing toward the tile while a human must act, solid once
// done. An action Glorfindel took alone draws no dotted line: nothing to approve, only its verdict
// waits. One table for what the map draws and what its legend says: a mark drawn is a mark said. OCT1 (#1240): the
// tiles' view and its lines gone, the 360° draws the lines — LEG2 brings them to these colours.
const _ACTION_MARKS = [
  { key: 'isolate', color: 'var(--red)',    wait: 'isolate · check failed',             done: 'isolated' },
  { key: 'block',   color: 'var(--orange)', wait: 'block',                              done: 'blocked' },
  { key: 'restore', color: 'var(--green)',  wait: 'restore',                            done: 'restoring' },
  { key: 'detect',  color: 'var(--blue)',   wait: 'detection to judge · rule proposed', done: '' },
  { key: 'other',   color: 'var(--purple)', wait: 'other card',                         done: '' },
];
// The legend under the map: five lines, read from _ACTION_MARKS and the tiles' own marks (LEG1). The table draws no
// line: its legend says the dots and the tiles only (OCT1).
function _legend(view) {
  const ln = (color, cls = '', width = 2.5, op = 1) =>
    `<svg class="lg-ln" viewBox="0 0 26 8" aria-hidden="true"><path d="M0 4 H26" stroke="${color}" stroke-width="${width}" opacity="${op}"${cls ? ` class="${cls}"` : ''}/></svg>`;
  const sw = (mark, label) => `<span class="lg-sw">${mark}${label}</span>`;
  const dot = (color, label, cls = '') => sw(`<span class="${cls}" style="color:${color}">●</span>`, label);
  const box = (color, cls, label) => sw(`<span class="lg-box ${cls}" style="color:${color}"></span>`, label);
  const lines = view === 'table' ? '' : `
        <div class="lg-row lg-lines"><span class="lg-h">MODULES</span>${sw(ln('var(--blue)', '', 1.5, 0.45), 'detect')}${sw(ln('var(--orange)', '', 1.5, 0.45), 'protect')}${sw(ln('var(--green)', '', 1.5, 0.45), 'recover')}</div>
        <div class="lg-row lg-lines"><span class="lg-h">WAITING</span>${_ACTION_MARKS.map(m => sw(ln(m.color, 'edge-wait'), m.wait)).join('')}</div>
        <div class="lg-row lg-lines"><span class="lg-h">DONE</span>${_ACTION_MARKS.filter(m => m.done).map(m => sw(ln(m.color), m.done)).join('')}</div>`;
  return `<div class="legend">${lines}
        <div class="lg-row"><span class="lg-h">DOTS</span>${dot('var(--green)', 'clean')}${dot('var(--purple)', 'a card waits')}${dot('var(--blue)', 'a verdict waits')}${dot('var(--red)', 'isolated')}${dot('var(--orange)', 'blocked')}${dot('var(--green)', 'restoring', 'dot-pulse')}</div>
        <div class="lg-row"><span class="lg-h">TILES</span>${dot('var(--dim)', 'unverifiable · maybe off · logs silent')}${dot('var(--red)', "a rule or its logs' read in error (Entra ID, control plane)")}${box('var(--green)', 'dot-pulse', 'restoring')}${box('var(--orange)', 'dot-pulse', 'lifting')}${box('var(--dim)', 'lg-dash', 'excluded · out of reach')}</div>
      </div>`;
}
// GRP1 (Jonathan, 25/11): on a tile of another subscription than the watch's, nothing to approve here. Judged by
// the tile the card is shown on (OOR1), as its buttons are taken off: a card whose id is a bare name, on a tile
// out of reach, never « pending approval » beside no button.
function _heldWord(e, oor) {
  if (oor) return 'out of reach: detect only';
  return e.escalation_type === 'mode_hold' ? 'pending approval' : 'held: ' + escLabel(e.escalation_type);
}

function actionLabel(action) {
  return ACTION_LABELS[action] || action;
}

function escLabel(type) {
  return ESC_LABELS[type] || type;
}

// Readable titles for escalation types that are NOT tied to a real remediation action
// (the card would otherwise show the raw type, e.g. "posture_gap").
const _ESC_TITLES = {
  posture_gap:    'Posture gap',
  orphan_rule:    'Orphan Glorfindel rule',
  dormant_isolation:    'Possible older Glorfindel isolation — said, never taken off',
  proposed_rule:  'Detection rule proposed',
  ttl_exceeded:   'Isolation TTL exceeded',
  proposed_action:'Unknown action proposed',
  cycle_failed:   'Signal not processed — triage by hand',
  quarantine_altered:   'Quarantine NSG altered',
  bypassed:             'Isolation or block bypassed',
  state_unreadable:     'Local state unreadable',
  rule_left:            'Block rule left as it was',
  unverified:           'Isolation or block not verified',
  drain_pending:        'Session cut pending — followed on Azure (DRN1)',
  control_plane_change: 'Control-plane detection',   // RTT1: the neutral title, a rule's own before it
  identity_change:      'Entra ID detection',
  action_breaker_tripped: 'Action breaker tripped',
  account_compromised:  'Account maybe compromised — always to a human (COR1)',
  compromise_unchecked: 'Login after a brute force not checked (COR1)',
  undecided_detection:  'Detection not decided by the model — triage by hand',
  gate_exception_proposed: 'Exception proposed — three false alarms (PRT3)',
  gate_exception_broken: 'Exception broken — the detections go to the model again (PRT3)',
  lesson_proposal:      'A lesson that relaxes, to accept — never applied alone (ENQ6a)',
  threshold_proposal:   'A lower confidence threshold, to accept — never applied alone (CAL1)',
};

// What a card is about, on one line: technique, confidence, severity (critical stands
// out), type. A detection-only card also names its rule: it recommends nothing.
function _escCtx(e, pct, lean, title, manyRules) {
  const sev = e.severity === 'critical' ? '<b style="color:var(--red)">critical</b>' : _attr(e.severity || '');
  // A group of several rules (manyRules) never names its first card's rule for all.
  const rule = _DETECTION_ONLY.has(e.escalation_type) && e.rule_name && !manyRules ? 'rule ' + _attr(e.rule_name) : '';
  const ttp = _attr(e.ttp || '');
  return (lean ? [ttp, sev] : [ttp, pct, sev, rule, _attr(_escSaid(e, title))])
    .filter(Boolean).join(' · ');
}
const _BREAKER_EXERCISES_SAID = 'action breaker of the exercises tripped (the disruptive autonomy of the exercises suspended: campaigns, drills, faults)';
// RTT1: what a detection-only card is, said by its rule's title; else its type. `title`, a group's: the
// rule's title its cards share, '' when they share none — the type then, never one card's for all.
function _escSaid(e, title) {
  // DJA1b (#1386): the action breaker's alert says its perimeter — the exercises' never « the whole fleet ».
  if (e.escalation_type === 'action_breaker_tripped' && e.source === 'exercise') return _BREAKER_EXERCISES_SAID;
  const t = _DETECTION_ONLY.has(e.escalation_type) && (title === undefined ? _ruleTitle(e) : title);
  // The neutral title (RTT1a writes it for a rule without one) says no more than the type's own words.
  return t && t !== _ESC_TITLES[e.escalation_type] ? `${t} (detection only)` : escLabel(e.escalation_type);
}
// What the command said when a restore of this card was refused or failed (SEC4c): on the
// card, never silence.
function _restoreFailure(e) {
  const f = (_state?.restore_failures || {})[e.id];
  if (!f) return '';
  return `<div class="esc-context" style="color:var(--red)" title="${_attr(f.at)}">✗ Restore refused or failed: ${_attr(f.error)}</div>`;
}
// ISO10c (#1698): an isolation proposed whose signal's source is (or may be) a declared forensic source says it
// before the click — read by the watch from its config, written on the card (forensic_note). Once per text.
function _forensicNote(cards) {
  const notes = [...new Set((cards || []).map(c => c && c.forensic_note ? String(c.forensic_note) : '').filter(Boolean))];
  return notes.map(n => `<div class="esc-context esc-forensic" style="color:var(--red)">⚠ ${_attr(n)}</div>`).join('');
}
// AL1c (#597): what a card of the control plane or of an identity is about — its `target`, read
// by the watch in the row (glorfindel/card_target.py): an NSG and the VMs it covers, a disk's VM,
// a role's scope, the group, the control plane as a whole, an identity. A card from before AL1c
// has none: it stays on the VM it was anchored on, and says so.
const _TARGET_KINDS = { vm: 'VM', nsg: 'NSG', resource_group: 'resource group',
  control_plane: 'the control plane', identity: 'identity' };
function _targetOf(e) {
  const t = e && e.target;
  return (t && typeof t === 'object' && Object.prototype.hasOwnProperty.call(_TARGET_KINDS, t.kind)) ? t : null;
}
// Every identity card on one tile, never a VM's (the bot's one thread, the same way).
// A tile of its own — the identities', a group's, the control plane's — is named with a « : »,
// which no VM's name holds: never one tile with a VM of the same name (review, AL1c).
const _IDENTITY_TILE = 'entra:identities';
function _isIdentityCard(e) { const t = _targetOf(e); return !!t && t.kind === 'identity'; }
// IDT1 (#1182; Jonathan 25/11, on a mockup): Entra ID and the control plane on the map as a VM is — always
// there while their rules run (a rule of their source, enabled and bound to a backend), not only when a
// card calls them. Their health by their dot: green, their rules poll and their logs come (LOGF1); grey,
// one of their tables without a log for `silent_after_hours` (the watch's, never a threshold of the
// page's) — as the watch's card `logs_silent` opens for that table (Jonathan, 25/11: a fresh table never
// hides a silent one); red, a poll or a read of their logs in error. Their tables: the field's of their
// plane (`plane`, LOGF1b), or, from a watch before it, the tables of their logs by name.
const _ENTRA_TABLES = ['AuditLogs', 'AADServicePrincipalSignInLogs', 'SigninLogs', 'AADNonInteractiveUserSignInLogs',
                       'AADManagedIdentitySignInLogs'];
const _WATCHED = {
  identity:      { tile: 'entra:identities', label: 'Entra ID — identities', source: 'azure_entra', plane: 'identity',
                   tables: _ENTRA_TABLES, resource_id: 'entra:identities',
                   setting: "the tenant's diagnostic setting" },
  control_plane: { tile: 'plane:control', label: 'the control plane', source: 'azure_activity', plane: 'control',
                   tables: ['AzureActivity'], resource_id: 'control-plane',
                   setting: "the subscription's diagnostic setting (Administrative)" },
};
function _watchedRules(kind) {
  const w = _WATCHED[kind];
  // SKY12 (the relecture of Driver): a rule of a dedicated backend (TEN3: another tenant's directory) is that
  // directory's, never the watch's — its health, its block and its tile's being there stay out, as the watch's own
  // freshness leaves it out (glorfindel/log_freshness.py).
  const dedicated = new Set((_cfgData?.monitoring_backends || []).filter(b => b.dedicated === true).map(b => b.name));
  return w ? (_cfgData?.detection?.rules || []).filter(r => r.source === w.source && r.enabled !== false
    && !dedicated.has(r.monitoring_backend_name)) : [];
}
const _LOGS_READ_STALE_MS = 2 * 15 * 60e3;   // IDT1: twice LOGF1's reading period
function _isWatched(kind) { return _watchedRules(kind).some(r => r.monitoring_backend_name); }
function _ageSaid(iso) { return iso ? _relTime(iso) : ''; }
// Its tables in the field, or null when the field is absent (a watch before LOGF1). An entry not of the
// field's form (an object with `last`) is left out, never read as a silent table. A table the budget put
// off (`deferred`, LOGF1b) keeps its last log and is no read in error: its `error` says the delay.
function _watchedLogs(kind, lf) {
  if (!lf || typeof lf !== 'object' || !lf.tables || typeof lf.tables !== 'object') return null;
  const w = _WATCHED[kind];
  return Object.entries(lf.tables)
    .filter(([name, e]) => e && typeof e === 'object' && Object.hasOwn(e, 'last')
      && (typeof e.plane === 'string' ? e.plane === w.plane : w.tables.includes(name)))
    .map(([name, e]) => ({ name, last: e.last || null, deferred: e.deferred === true,
                           // LOGF2: a table of Entra judged by the watch, on Graph (or its 7-day fallback).
                           silent: typeof e.silent === 'boolean' ? e.silent : null, judged: e.judged || '',
                           entraLast: e.entra_last || null, graphError: e.graph_error || '',
                           error: e.deferred === true ? null : (e.error || null) }));
}
// A table's last log as a time: 0 for none in the window read — older than any.
function _logAt(l) { return l.last ? Date.parse(l.last) : 0; }
// The tables silent past the threshold, the one silent the longest first: the one the tile names. A table
// put off and never read yet is not judged; a time the page cannot read neither.
function _silentLogs(logs, hours) {
  // LOGF2: a table the watch judged (Entra, by Graph) keeps the watch's verdict, never the page's threshold.
  const judged = logs.filter(l => l.silent === true);
  logs = logs.filter(l => l.silent === null);
  return logs.filter(l => !(l.deferred && !l.last) && Number.isFinite(_logAt(l)))
    .filter(l => !l.last || Date.now() - _logAt(l) > hours * 3600e3)
    .concat(judged)
    .sort((a, b) => _logAt(a) - _logAt(b));
}
// What the tile says of itself: { state: ok | silent | error, short, said, logs: [{name, last, error,
// deferred}] | null (the field absent only), readAt }. Its logs read first: the block says them whatever
// the dot says.
function _watchedHealth(kind) {
  const w = _WATCHED[kind];
  const lf = Console.watchStatus()?.log_freshness;
  const logs = _watchedLogs(kind, lf);
  const readAt = logs ? String(lf.read_at || '') : '';
  const bound = _watchedRules(kind).filter(r => r.monitoring_backend_name);
  const failing = bound.find(r => r.last_error);
  if (failing) return { state: 'error', short: `rule ${failing.name} in error`, said: `rule ${failing.name} in error: ${String(failing.last_error).slice(0, 160)}`, logs, readAt };
  // A watch before LOGF1: its rules poll, its logs not read — green, never grey.
  if (!logs) return { state: 'ok', said: '', logs: null, readAt };
  // A read that hangs: `read_at` stops moving — what it said is no longer known, never kept green.
  // Twice the watch's reading period (LOGF1: every 15 min).
  const read = Date.parse(readAt);
  if (Number.isFinite(read) && Date.now() - read > _LOGS_READ_STALE_MS)
    return { state: 'silent', short: 'its logs not read for 30 min', said: `its logs' freshness not read since ${_relTime(readAt)}: the watch's read hangs?`, logs, readAt };
  const failed = logs.find(l => l.error);
  if (failed) return { state: 'error', short: `${failed.name} not read`, said: `${failed.name} not read: ${String(failed.error).slice(0, 160)}`, logs, readAt };
  const hours = Number(lf.silent_after_hours);
  const silent = hours > 0 ? _silentLogs(logs, hours) : [];
  if (!silent.length) return { state: 'ok', said: '', logs, readAt };
  const s = silent[0];
  const since = s.judged === 'entra' ? `Entra ID's last event ${_relTime(s.entraLast)}, not received`
    : s.last ? `its last log ${_relTime(s.last)}` : `no log for ${s.judged === 'fallback' ? '7 days' : `${hours} h`} or more`;
  const more = silent.length > 1 ? ` (and ${silent.length - 1} more table${silent.length > 2 ? 's' : ''})` : '';
  return { state: 'silent', short: `${s.name}: ${since}`, said: `${s.name} silent: ${since}${more} — does ${w.setting} still send it?`, logs, readAt };
}
// A tile's health, if the watch watches it (IDT1): its own tile (Entra ID, the control plane), the watch's rules bound
// on it, not a dedicated directory (SKY12) — else null. SKY16 (#1854): one reading, the table's dot and the sky's core.
function _tileHealth(r) {
  const watched = Object.hasOwn(_WATCHED, (r && r.kind) || '') && _isWatched(r.kind) && !r.backend;
  return watched ? _watchedHealth(r.kind) : null;
}
// The folded line of a watched tile: its rules, its last match, its oldest log's age — or what is wrong.
function _watchedLine(kind, health) {
  // Short on the folded tile, whole on its hover and in its unfolded block.
  if (health.state !== 'ok') return `<span style="font-size:9px;color:${health.state === 'error' ? 'var(--red)' : 'var(--yellow)'}" title="${_attr(health.said)}">${health.state === 'error' ? '✗' : '⚠'} ${_attr(health.short)}</span>`;
  const rules = _watchedRules(kind);
  const last = rules.map(r => r.last_match || '').filter(Boolean).sort().pop();
  const oldest = (health.logs || []).filter(l => l.last && Number.isFinite(_logAt(l))).sort((a, b) => _logAt(a) - _logAt(b))[0];
  return `<span style="font-size:9px;color:var(--dim)">${Number(rules.length)} rule${rules.length === 1 ? '' : 's'}${last ? ` · last match ${_attr(_ageSaid(last))}` : ''}${oldest ? ` · logs ${_attr(_ageSaid(oldest.last))}` : ''}</span>`;
}
// Unfolded: as a VM's identity block (VMI1) — where it is read, its logs, its rules, what is set aside.
function _watchedBlock(kind, health) {
  const w = _WATCHED[kind];
  const rules = _watchedRules(kind);
  const az = _cfgData?.azure || {};
  const hours = Number(Console.watchStatus()?.log_freshness?.silent_after_hours);
  const k = (key, val, cls = '') => val ? `<span class="vm-id-k">${key}</span><span class="${cls}">${val}</span>` : '';
  const ws = [...new Set(rules.map(r => r.monitoring_backend_name).filter(Boolean))].map(x => _attr(x)).join(', ');
  const old = l => l.silent !== null ? l.silent : hours > 0 && (!l.last || Date.now() - _logAt(l) > hours * 3600e3);
  const judged = l => l.judged === 'entra' ? ` · Entra ID ${l.entraLast ? _attr(_ageSaid(l.entraLast)) : 'no event'}`
    : l.judged === 'fallback' ? ` · Graph unread: ${_attr(l.graphError.slice(0, 100))} — threshold 7 days` : '';
  const read = Date.parse(health.readAt || '');
  const logs = health.logs === null ? '<span class="dim">not read by this watch (a watch before LOGF1)</span>'
    : k('read', Number.isFinite(read) ? _attr(_relTime(health.readAt)) : '', Date.now() - read > _LOGS_READ_STALE_MS ? 'warn' : 'dim')
      + (health.logs.length ? '' : '<span class="dim">none of its tables followed by the watch</span>')
      + health.logs.map(l => k(_attr(l.name), l.error ? `✗ ${_attr(String(l.error).slice(0, 120))}`
        : l.deferred && !l.last ? 'not read yet'
        : `${l.last ? `${_attr(_ageSaid(l.last))}${l.deferred ? ' · read again soon' : ''}` : 'none in the window read'}${judged(l)}`,
        l.error ? 'bad' : l.deferred && !l.last ? 'dim' : old(l) ? 'warn' : '')).join('');
  const rows = rules.map(r => k(_attr(r.name), `${r.title ? `${_attr(r.title)} · ` : ''}${r.last_error ? `✗ ${_attr(String(r.last_error).slice(0, 120))}`
      : !r.monitoring_backend_name ? 'bound to no backend'
      : `polling${r.last_match ? ` · last match ${_attr(_ageSaid(r.last_match))}` : ' · never matched'}`}`,
    r.last_error ? 'bad' : !r.monitoring_backend_name ? 'warn' : '')).join('');
  const msi = rules.reduce((n, r) => n + (Number(r.msi_certificate_count) || 0), 0);
  return `<div class="vm-id watched">
      ${health.state !== 'ok' ? `<span class="vm-id-h ${health.state === 'error' ? 'bad' : 'warn'}">${_attr(health.said)}</span>` : ''}
      ${kind === 'identity' ? k('tenant', _attr(az.tenant_id || '')) : k('subscription', _attr(az.subscription_id || ''))}
      ${k('workspace', ws)}
      <span class="vm-id-h">LOGS</span>${logs}
      <span class="vm-id-h">RULES</span>${rows}
      ${kind === 'identity' && msi ? `<span class="vm-id-h">SET ASIDE</span>${k('MSI certificates', `${Number(msi)} (Azure's own, MID1)`, 'dim')}` : ''}
    </div>`;
}
function _isIdentityId(rid) { return /^entra:/.test(rid || ''); }
// SKY12 (#1456; Jonathan 02/12, on a mockup): the dedicated backend (TEN3: another tenant's directory) whose rule
// wrote a card, or ''. Its identity cards are on a tile of their own, « Entra ID — dir_tenant », drawn from it; the
// watch's « Entra ID — identities » says its own directory only.
// SKY17 (#1857): its plan says it first (IR1ca: `identity_plan.tenant`, the dedicated backend it was read in, "" the
// watch's own) — with or without its rule in the config, before /api/config is loaded. Its rule's backend only for a
// card written before IR1ca, whose plan says no tenant. The plan says it in lower case (a dedicated backend is read
// by its name, case and blanks ignored): named as the config writes it, its tile and its satellite are one name.
function _dedicatedOf(e) {
  const tenant = e && e.identity_plan ? e.identity_plan.tenant : undefined;
  if (typeof tenant === 'string') {
    const b = tenant && (_cfgData?.monitoring_backends || []).find(x => String(x.name || '').trim().toLowerCase() === tenant);
    return b ? String(b.name) : tenant;
  }
  const name = String((e && e.rule_name) || '');
  const rule = name ? (_cfgData?.detection?.rules || []).find(r => r.name === name) : null;
  const b = rule && rule.monitoring_backend_name ? (_cfgData?.monitoring_backends || []).find(x => x.name === rule.monitoring_backend_name) : null;
  return b && b.dedicated === true ? String(b.name) : '';
}
// The tile of its own a card is filed on (its name), or '' for a VM's or an NSG's.
function _ownTile(e) {
  const t = _targetOf(e);
  if (!t) return '';
  if (t.kind === 'identity') return _dedicatedOf(e) ? 'entra:' + _dedicatedOf(e) : _IDENTITY_TILE;
  if (t.kind === 'resource_group') return 'group:' + String(e.resource_id || '').toLowerCase();
  if (t.kind === 'control_plane') return 'plane:control';
  return '';
}
// RTT1b: what a title names for a card on a tile of its own — the tile's label (« Entra ID — identities »,
// « the control plane »), never its key (`entra:identities`, `plane:control`), as showEscModal does.
function _tileSaid(e) {
  const own = _ownTile(e);
  return own ? ((_tiles.get(own) || {}).label || own) : '';
}
// The cards a tile shows: its own; on the identities' tile, every identity card; on a VM's, the
// cards about an NSG that covers it too. A card on a tile of its own is on that tile only —
// never matched by the last segment of its id.
function _onTile(e, r) {
  if (r.kind === 'identity') return _isIdentityCard(e) && _ownTile(e) === r.vm_name;   // SKY12: its directory's tile
  if (_isIdentityCard(e)) return false;
  const own = _ownTile(e);
  if (own || r.kind) return own === r.vm_name;
  // TRID1: by its asset — a card of another subscription's VM of the same name is never this tile's.
  return e.resource_id === r.resource_id || _sameAsset(r, e.resource_id, e.resource_id.split('/').pop())
    || (!r.is_nsg && !r.is_cluster && _coversVm(e, r.resource_id));
}
let _tiles = new Map();   // vm_name → the tile rendered (renderInfra): what a modal of it shows
// A card about an NSG is shown on each VM it covers, the same card (one Ack).
function _coversVm(e, rid) {
  const t = _targetOf(e);
  const id = String(rid || '').toLowerCase();
  return !!t && t.kind === 'nsg' && Array.isArray(t.vms) && !!id
    && t.vms.some(v => String(v).toLowerCase() === id);
}
const _VMS_SHOWN = 8;
function _targetNote(e, vmName) {
  const t = _targetOf(e);
  if (t) {
    const named = t.kind === 'control_plane' ? '' : ' ' + _attr(t.name || '?');
    const kind = t.kind === 'identity' ? _attr(t.identity_type || 'identity') : _TARGET_KINDS[t.kind];
    const via = t.via ? ` · ${_attr(t.via)}` : '';
    // The VMs an NSG covers: named up to _VMS_SHOWN, the rest counted (the bot's way).
    const vms = Array.isArray(t.vm_names) ? t.vm_names : [];
    const more = vms.length > _VMS_SHOWN ? ` and ${vms.length - _VMS_SHOWN} more` : '';
    const covers = vms.length
      ? ` · covers ${vms.slice(0, _VMS_SHOWN).map(v => _attr(v)).join(', ')}${more}` : '';
    const limit = t.limit
      ? `<div class="esc-context" style="color:var(--dim)" title="What the row, and Azure, could not say">limit: ${_attr(t.limit)}</div>` : '';
    return `<div class="esc-context" title="What the detection is about, read in its row">🎯 about ${kind}${named}${via}${covers}</div>${limit}`;
  }
  // SLF1 (#929): a detection attributed to no VM — « not attributed », its candidates; never the
  // name of the VM it is filed on.
  const loose = _unattributed(e);
  if (loose) {
    const choose = _looseSnapshot(e) ? ` · ${_attr(_LOOSE_SNAPSHOT_SAID)}` : '';
    return `<div class="esc-context" title="${_attr(_LOOSE_TITLE)}">⚓ ${_attr(_unattributedTxt(loose))}${choose}</div>`;
  }
  if (!_isAnchored(e) || e.escalation_type === 'unattributed_signal') return '';
  // Filed before AL1c: on the first VM online, or on the VM itself (a role on the VM, a signal of
  // `respond`) — the card cannot tell which.
  return `<div class="esc-context" title="${_attr(_FILED_BEFORE)}">⚓ filed on ${_attr(vmName)}, may not be about it</div>`;
}
const _FILED_BEFORE = 'Filed before AL1c, without its target: the detection may not be about this VM';
// SLF1 (#929): what a card on a detection attributed to no VM says in place of its resource
// (glorfindel/escalations.py `unattributed`): its candidates, or the appliance it came through. A
// card recorded so (`attribution`), or held by the attribution guard (its candidates not kept);
// never a card filed on its target (AL1c).
const _LOOSE_TITLE = 'The detection names no VM, and no watched VM made the call: the card is only filed on this tile. Check which VM it is about before acting.';
function _unattributed(e) {
  if (!e || _targetOf(e)) return null;
  const a = e.attribution;
  if (a && typeof a === 'object' && a.state === 'unattributed') {
    return { candidates: Array.isArray(a.candidates) ? a.candidates.filter(c => typeof c === 'string') : [],
             appliance: typeof a.appliance === 'string' ? a.appliance : '' };
  }
  return e.escalation_type === 'unattributed_signal' ? { candidates: [], appliance: '' } : null;
}
function _unattributedTxt(u) {
  if (u.appliance) return `not attributed — the call came from ${u.appliance}, which forwards packets: the source VM is behind it`;
  if (!u.candidates.length) return 'not attributed — the detection names no VM';
  const more = u.candidates.length > _VMS_SHOWN ? ` and ${u.candidates.length - _VMS_SHOWN} more` : '';
  return `not attributed — candidates: ${u.candidates.slice(0, _VMS_SHOWN).join(', ')}${more}`;
}
// ATT1 (#936): a card on a detection attributed to no VM holds an action nothing ran — never its
// past label (« VM isolated from network »): its verb, held, not attributed. Not a card whose action
// did run (taken alone, a failed check, a write refused or failed).
const _RAN_TYPES = new Set(['autonomous_action', 'verification_failed', 'write_blocked', 'action_failed']);
function _looseTitle(e) {
  if (!_unattributed(e) || !ACTION_LABELS_VERB[e.action] || _RAN_TYPES.has(e.escalation_type)) return '';
  return `${ACTION_LABELS_VERB[e.action]} — held: not attributed`;
}
// HLD1 (#1486): ACTION_LABELS are past participles, for what ran. A decision's card whose action did not run
// (awaiting its proof, held by a mode or a guard) says its verb, held — « — not done » for a write refused or
// failed: never « Suspicious IP blocked ×3 » over blocks that never left (escalations.action_label). « held »
// only while the card waits: closed by its action run on approval, the past label; closed otherwise, the verb.
const _DID_RUN = new Set(['autonomous_action', 'verification_failed', 'probation_reisolated']);
const _TRIED = new Set(['write_blocked', 'action_failed']);
const _NOT_DECISION_SIDS = ['reassert-', 'ttl-', 'posture-'];
function _decisionCard(e) {
  const sid = String(e.signal_id || '');
  return !_NOT_DECISIONS.has(e.escalation_type) && !_NOT_DECISION_SIDS.some(p => sid.startsWith(p));
}
function _closed(e) { return String(e.status || 'pending') !== 'pending'; }
function _ranOnApproval(e) { return _closed(e) && String(e.resolution || '').startsWith('executed '); }
function _heldTitle(e) {
  const verb = ACTION_LABELS_VERB[e.action];
  if (!verb || _DID_RUN.has(e.escalation_type) || !_decisionCard(e) || _ranOnApproval(e)) return '';
  if (_TRIED.has(e.escalation_type)) return `${verb} — not done`;
  return _closed(e) ? verb : `${verb} — held`;
}
function escTitle(e) {
  const loose = _looseTitle(e);
  if (loose) return loose;
  if (_DETECTION_ONLY.has(e.escalation_type)) return _ruleTitle(e) || _ESC_TITLES[e.escalation_type];   // RTT1
  const held = _heldTitle(e);
  if (held) return held;
  // Real remediation action → its label; otherwise a readable type title.
  if (e.action && ACTION_LABELS[e.action]) return ACTION_LABELS[e.action];
  return e.title || _ESC_TITLES[e.escalation_type] || escLabel(e.escalation_type) || e.action || '?';
}

// RTT1: a group (_groupEscs) folds the cards of one action — detection-only cards of several rules fold
// together. Titled by its rule when all its cards share that title; else the family's neutral title, with
// how many rules.
function _sharedRuleTitle(group) {
  const titles = new Set(group.map(x => _ruleTitle(x)));
  return titles.size === 1 ? [...titles][0] : '';
}
function _sharedTitle(group) {
  const e = group[0];
  if (!_DETECTION_ONLY.has(e.escalation_type)) return escTitle(e);
  const shared = _sharedRuleTitle(group);
  if (shared) return shared;
  const rules = _groupRules(group).size;
  return `${_ESC_TITLES[e.escalation_type] || escLabel(e.escalation_type)}${rules > 1 ? ` · ${rules} rules` : ''}`;
}
// The rules a group's detection-only cards come from — a card of another type, or without a rule, counts none.
function _groupRules(group) {
  return new Set(group.filter(x => _DETECTION_ONLY.has(x.escalation_type)).map(x => x.rule_name || _ruleTitle(x)).filter(Boolean));
}

// NSG scope chip for a block/isolation — makes "VM NSG vs subnet NSG" explicit.
// VM NSG (NIC) = rule on the VM's own NSG, affects this VM only (neutral).
// subnet NSG = rule on the SHARED subnet NSG; new rules are scoped to this VM's IP
// (safe), but a legacy any-rule would hit the whole subnet → faint amber border as a
// "shared resource, be aware" cue (not an alarm — the common scoped case is safe).
// A real blast-radius ⚠ is reserved for when the backend flags a rule as unscoped.
function _scopeNote(s) {
  if (!s || !s.nsg_scope) return '';
  return _scopeChip(s) + _healthNote(s) + _freshNote(s);
}

// When Glorfindel last re-read Azure and found the isolation / block in place (the watch
// re-checks every minute). Older than 5 min = its knowledge of the real state is stale.
function _freshNote(s) {
  if (!s || !s.verified_at) return '';
  const stale = (Date.now() - new Date(s.verified_at).getTime()) > 5 * 60 * 1000;
  const color = stale ? 'var(--orange)' : 'var(--dim)';
  const title = stale
    ? 'Not re-verified for more than 5 minutes — is the watch running? The real state on Azure may differ.'
    : 'Last time Glorfindel re-read Azure and found it in place (checked every minute).';
  return ` <span style="font-size:8px;color:${color};flex-shrink:0" title="${title}">✓ ${age(s.verified_at)}</span>`;
}

function _scopeChip(s) {
  const base = 'font-size:8px;font-weight:600;padding:0 4px;border-radius:3px;color:var(--dim);flex-shrink:0';
  if (s.nsg_scope === 'quarantine')
    return ` <span style="${base};border:1px solid var(--border)" title="Glorfindel's quarantine NSG attached to the NIC (it had no NSG of its own). No customer rule touched; detached on release.">quarantine NSG</span>`;
  if (s.nsg_scope === 'subnet') {
    if (s.blast_radius || s.scoped === false)
      return ` <span style="${base};color:var(--orange);background:color-mix(in srgb,var(--orange) 12%,transparent);border:1px solid color-mix(in srgb,var(--orange) 40%,transparent)" title="Rule on the shared subnet NSG and NOT scoped to this VM — affects the WHOLE subnet.">⚠ subnet-wide</span>`;
    return ` <span style="${base};border:1px solid color-mix(in srgb,var(--orange) 28%,var(--border))" title="Rule on the shared SUBNET NSG, scoped to this VM's IP. The NSG is shared with other subnet VMs; a legacy any-rule here would cover the whole subnet.">subnet NSG</span>`;
  }
  if (s.shared)
    return ` <span style="${base};border:1px solid color-mix(in srgb,var(--orange) 28%,var(--border))" title="NIC-level NSG shared with other NICs (other VMs or a subnet): the rule is scoped to this VM's IP so the other VMs are untouched.">shared NSG</span>`;
  return ` <span style="${base};border:1px solid var(--border)" title="Rule on the VM's own NIC NSG — affects this VM only.">VM NSG</span>`;
}

// Health chips that must never hide behind a plain ISOLATED / BLOCKED badge:
//   partial  — some NICs only, or a release/unblock that left rules in place
//   bypassed — an ALLOW rule is evaluated before our deny (its traffic still passes)
function _healthNote(s) {
  const base = 'font-size:8px;font-weight:700;padding:0 4px;border-radius:3px;flex-shrink:0;color:var(--red);border:1px solid color-mix(in srgb,var(--red) 45%,transparent);background:color-mix(in srgb,var(--red) 10%,transparent)';
  let out = '';
  const leftovers = [...(s.release_failed || []), ...(s.unblock_failed || [])];
  if (s.partial || leftovers.length) {
    const why = leftovers.length
      ? 'Rules could not be removed:\n' + leftovers.join('\n')
      : `Placed on some NICs only — failed on ${s.failed_nic || 'a NIC'}. The placed rules are recorded; Reset removes them.`;
    out += ` <span style="${base}" title="${_attr(why)}">⚠ partial</span>`;
  }
  if (Array.isArray(s.shadowed) && s.shadowed.length) {
    const why = 'ALLOW rule(s) evaluated BEFORE the Glorfindel deny — their traffic still passes:\n'
      + s.shadowed.map(x => `${x.rule} (priority ${x.priority}, ${x.direction}, ports ${x.ports})`).join('\n');
    out += ` <span style="${base}" title="${_attr(why)}">⚠ bypassed</span>`;
  }
  // ISO4b: an ALLOW by service tag before the deny, the tag's membership not read — the block may be passed,
  // or not: orange, never « bypassed ».
  if (Array.isArray(s.precedence_unknown) && s.precedence_unknown.length) {
    const warn = 'font-size:8px;font-weight:700;padding:0 4px;border-radius:3px;flex-shrink:0;color:var(--orange);border:1px solid color-mix(in srgb,var(--orange) 45%,transparent);background:color-mix(in srgb,var(--orange) 10%,transparent)';
    const why = 'ALLOW rule(s) by service tag evaluated BEFORE the Glorfindel deny — whether the tag holds the attacker\'s address is not read: the block may be passed:\n'
      + s.precedence_unknown.map(x => `${x.rule} (priority ${x.priority}, ${x.direction}, ports ${x.ports})`).join('\n');
    out += ` <span style="${warn}" title="${_attr(why)}">⚠ precedence unknown</span>`;
  }
  // Isolated by rules (the quarantine NSG was refused or is off): a known limit, not a
  // failure — orange. Azure only lets a rule deny its DNS and IMDS for every NIC behind an
  // NSG, so they stay reachable from this VM (measured; sixth review, S7).
  if (Array.isArray(s.platform_open) && s.platform_open.length) {
    const warn = 'font-size:8px;font-weight:700;padding:0 4px;border-radius:3px;flex-shrink:0;color:var(--orange);border:1px solid color-mix(in srgb,var(--orange) 45%,transparent);background:color-mix(in srgb,var(--orange) 10%,transparent)';
    const why = 'Isolated by rules, not the quarantine NSG, on ' + s.platform_open.join(', ')
      + ':\nAzure DNS and IMDS stay reachable (a rule can only deny them for every NIC behind an NSG).'
      + '\nA DNS tunnel or a managed-identity token remains possible. The quarantine NSG closes both.';
    out += ` <span style="${warn}" title="${_attr(why)}">⚠ DNS/IMDS</span>`;
  }
  // In our quarantine, its original NSG unknown (SEC4b): the release, autonomous too,
  // stops until the operator sets our tag — said on the card now, not first at the release.
  if (Array.isArray(s.original_unknown) && s.original_unknown.length) {
    const warn = 'font-size:8px;font-weight:700;padding:0 4px;border-radius:3px;flex-shrink:0;color:var(--orange);border:1px solid color-mix(in srgb,var(--orange) 45%,transparent);background:color-mix(in srgb,var(--orange) 10%,transparent)';
    const why = 'Original NSG unknown for ' + s.original_unknown.join(', ')
      + ':\nthe release will ask for the tag glorfindel-orig-<hash> on the quarantine NSG'
      + ' (=<NSG id>, or =none).';
    out += ` <span style="${warn}" title="${_attr(why)}">⚠ original unknown</span>`;
  }
  // ISO28 (R-A08): the fallback's deny bounded to this VM's addresses cuts a VM of another VNet that carries
  // the same address behind the same NSG (or whether it does is not known) — kept in the isolation's state,
  // said in ISO7a's words. Every word from the watch through _attr.
  if (s.same_address_note) {
    const warn = 'font-size:8px;font-weight:700;padding:0 4px;border-radius:3px;flex-shrink:0;color:var(--orange);border:1px solid color-mix(in srgb,var(--orange) 45%,transparent);background:color-mix(in srgb,var(--orange) 10%,transparent)';
    out += ` <span style="${warn}" title="${_attr(String(s.same_address_note))}">⚠ same address</span>`;
  }
  return out + _drainNote(s);
}

// DRN2 (#754): the session cut, as the isolation card says it — pending while it runs on Azure,
// then its outcome, what it says in the title (from the isolation's state alone, DRN2 review). Every
// word from the watch goes through _attr.
const _DRAIN_CHIP = {
  pending: ['var(--orange)', 'cut pending'],
  drained: ['var(--dim)', 'host TCP cut'],
  refused: ['var(--red)', '⚠ cut refused'],
  open: ['var(--red)', '⚠ sessions open'],
  never: ['var(--orange)', '⚠ cut never ended'],
};
function _drainNote(s) {
  const d = s && s.drain_view;
  const chip = d && _DRAIN_CHIP[d.case];
  if (!chip) return '';
  const n = Number(d.after_s);
  const after = d.after_s != null && Number.isFinite(n) ? ` · ${n} s` : '';
  const why = d.case === 'pending'
    ? 'Session cut (Run Command) still running on Azure: the isolation holds on the NSG; the cut is read again at each pass of the reassertion, and its outcome said once.'
    : String(d.said || '') + (d.ended_at ? '\nRead ' + String(d.ended_at) : '');
  return ` <span style="font-size:8px;font-weight:600;padding:0 4px;border-radius:3px;flex-shrink:0;color:${chip[0]};border:1px solid color-mix(in srgb,${chip[0]} 40%,transparent)" title="${_attr(why)}">${chip[1]}${after}</span>`;
}

// LEV2 (#690): who acted on the VM by the control plane, and whether they keep their rights —
// read by the watch, FOR INFORMATION only (the lift does not read it yet). Every text from Azure
// goes through _attr; the chip's words are the page's own.
const _DOOR_CHIP = {
  none: { color: 'var(--dim)', label: 'no actor seen' },
  seen: { color: 'var(--orange)', label: 'actors seen' },
  unreadable: { color: 'var(--orange)', label: 'actors unreadable' },
};
function _doorNote(s) {
  const d = s && s.door;
  if (!d) return '';
  const chip = _DOOR_CHIP[d.verdict] || _DOOR_CHIP.unreadable;
  const n = Array.isArray(d.actors) ? Number(d.actors.length) : 0;
  const lines = ['For information: who acted, and their rights (the lift reads its own door: the ⚿ chip).',
    'Read ' + (d.read_at || '?') + ', since ' + (d.since || '?') + '.'];
  for (const w of d.unreadable || []) lines.push('Unreadable: ' + w);
  for (const a of d.actors || []) {
    lines.push((a.role ? a.role + ' ' : '') + (a.ids || []).join(', ') + ' — rights ' + (a.rights || '?'));
    for (const g of a.gestures || []) lines.push('  ' + g.at + ' ' + g.operation + ' (' + g.kind + ', ' + g.status + ')' + (g.why ? ' — ' + g.why : ''));
    for (const h of a.held || []) lines.push('  held: ' + h);
    for (const w of a.why || []) lines.push('  ' + w);
  }
  if (Array.isArray(s.disks_at_isolation) && s.disks_at_isolation.length)
    lines.push('Disks at the isolation (evidence, never deleted): ' + s.disks_at_isolation.join(', '));
  const base = 'font-size:8px;font-weight:600;padding:0 4px;border-radius:3px;flex-shrink:0;border:1px solid var(--border)';
  return ` <span style="${base};color:${chip.color}" title="${_attr(lines.join('\n'))}">⚑ ${chip.label}${n ? ' · ' + n : ''}</span>`;
}
// DOS6 (#1320): the dossier of the isolation, its line at a glance in the title of a chip (dossier_card.js).
function _dossierBadge(s) {
  return typeof _dossierChip === 'function' ? _dossierChip(s) : '';
}

// Last meaningful lines of a CLI run (release / reset print the rules still in place).
function _cliTail(text, n = 4) {
  return (text || '').split('\n').map(l => l.trim()).filter(Boolean).slice(-n).join(' · ');
}

// Multi-NIC coverage chip — a VM can have several NICs, each behind its own NSG.
// isolate_vm/block place one deny per NIC (placements[]); show "N NICs" so the operator
// sees full coverage (a one-NSG badge could read as if only the primary NIC were covered).
// Only shown when >1 NIC; single-NIC keeps the badge clean.
function _nicNote(s, vmName) {
  const n = Array.isArray(s?.placements) ? Number(s.placements.length) : 0;
  if (n <= 1) return '';
  const nsgs = new Set(s.placements.map(p => p.nsg || `${p.nsg_rg}/${p.nsg_name}`)).size;
  const idx = _coverageCache.push({ vmName, type: s.type, ip: s.ip || '', placements: s.placements }) - 1;
  const base = 'font-size:8px;font-weight:600;padding:0 4px;border-radius:3px;flex-shrink:0;cursor:pointer';
  return ` <span style="${base};color:var(--cyan);border:1px solid color-mix(in srgb,var(--cyan) 35%,var(--border))"
    ${_on('click', 'showCoverageModal', idx)}
    title="Click for per-NIC coverage — deny placed on all ${n} NICs (${nsgs} NSG${nsgs>1?'s':''}).">${n} NICs ▸</span>`;
}

// Per-NIC coverage detail for a multi-NIC isolate/block. Lists each placement
// (NIC → NSG · scope · rule) so the operator sees exactly where each deny landed.
function showCoverageModal(idx) {
  const c = _coverageCache[idx];
  if (!c) return;
  const verb = c.type === 'isolated' ? 'Isolation' : c.type === 'nsg' ? 'NSG' : 'Block';
  const rows = (c.placements || []).map((p, i) => {
    const nsg   = (p.nsg || `${p.nsg_rg || ''}/${p.nsg_name || ''}`).split('/').pop();
    // A NIC without NSG, nor on its subnet (`scope: "none"`, `nsg: ""`): said so, never « NIC NSG » (IPS2).
    const scope = p.scope === 'subnet' ? 'subnet NSG (shared)' : p.scope === 'none' ? 'no NSG' : 'NIC NSG (this VM)';
    const scopeCol = p.scope === 'subnet' ? 'var(--orange)' : p.scope === 'none' ? 'var(--red)' : 'var(--dim)';
    const nic   = p.nic_id ? p.nic_id.split('/').pop() : `NIC ${i + 1}`;
    const ips   = Array.isArray(p.ips) && p.ips.length ? p.ips.join(', ') : '';
    const rules = p.rule_in || p.rule_out
      ? [p.rule_in, p.rule_out].filter(Boolean).join(' · ')
      : (p.rule || '');
    return `<div style="padding:6px 0;border-top:1px solid var(--border)">
      <div style="display:flex;gap:8px;align-items:baseline">
        <span style="color:var(--cyan);font-weight:600;font-size:11px;flex:1">${_attr(nic)}</span>
        <span style="color:${scopeCol};font-size:9px">${scope}</span>
      </div>
      <div style="color:var(--dim);font-size:10px;margin-top:2px">🛡 ${_attr(nsg || '—')}${ips ? ` · ${_attr(ips)}` : ''}</div>
      ${rules ? `<div style="color:var(--dim);font-size:9px;margin-top:1px">rule: ${_attr(rules)}</div>` : ''}
    </div>`;
  }).join('');
  document.getElementById('modal-title').textContent =
    `${verb} coverage — ${c.vmName}${c.ip ? ` (${c.ip})` : ''}`;
  const body = document.getElementById('modal-body');
  const subtitle = c.type === 'nsg'
    ? `${Number((c.placements || []).length)} NICs — NSG on each`
    : `${Number((c.placements || []).length)} NICs covered — one deny placement each`;
  body.innerHTML = `<div style="font-size:10px;color:var(--dim);margin-bottom:4px">${subtitle}</div>${rows}`;
  document.getElementById('modal-cmd').style.display = 'none';
  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close'; btn.className = 'action'; btn.onclick = closeModal;
  document.getElementById('modal-cancel').style.display = 'none';
  document.getElementById('modal').classList.add('open');
}

// "Extend to subnet" affordance for an existing VM-scoped block (operator decision), on ITS IP:
// never the VM's first block (CON-K). Hidden once the block is already subnet-wide (scoped === false).
function _extendBtn(s, vmName) {
  if (!s || s.scoped === false) return '';
  return `<button class="action" ${_on('click', 'confirmExtendSubnet', vmName, s.ip)} style="font-size:9px;padding:2px 7px;color:var(--orange)" title="Block this IP for every VM on the subnet">⚠ Extend to subnet</button>`;
}

// A VM's blocks, newest first (CON-K). A subnet-wide one lives on the PROTECT card.
function _blocksOf(states) {
  const t = s => new Date(s.since || 0).getTime() || 0;
  return (states || []).filter(s => s.type === 'blocked' && s.scoped !== false).sort((a, b) => t(b) - t(a));
}

function _ageShort(ts) {
  const s = ts ? Math.floor((Date.now() - new Date(ts).getTime()) / 1000) : NaN;
  if (!(s >= 0)) return '?';
  return s < 3600 ? Math.max(1, Math.floor(s / 60)) + 'm' : s < 172800 ? Math.floor(s / 3600) + 'h' : Math.floor(s / 86400) + 'd';
}

// Several blocks: one line says them all, the card keeps its height whatever their number; the
// list, filterable, each with its buttons, is in its window (decision A of 03/11, showBlocks).
// The window finds its VM by its resource id: two VMs of one name never mixed up.
function _blocksSummary(bs, resourceId) {
  const n = Number(bs.length);
  return `<span class="badge blocked" style="font-size:9px;cursor:pointer" ${_on('click', 'showBlocks', resourceId)}
    title="Every block of this VM, newest first">BLOCKED ×${n} IPs · newest ${_ageShort(bs[0].since)} · oldest ${_ageShort(bs[n - 1].since)}</span>`;
}

function _manageBtn(bs, resourceId) {
  return `<button class="action" ${_on('click', 'showBlocks', resourceId)} style="font-size:9px;padding:2px 7px">Manage the ${Number(bs.length)} blocks ▸</button>`;
}

function _blockBadge(s, vmName) {
  return `<span class="badge blocked" style="font-size:9px;cursor:default">BLOCKED ${_attr(s.ip)} · ${age(s.since)}</span>${_scopeNote(s)}${_nicNote(s, vmName)}`;
}

// One block's own buttons: each acts on its IP alone — Unblock takes off that block, the VM's
// other blocks and its isolation stay (it was a reset of them all).
function _blockBtns(s, vmName) {
  return `${_extendBtn(s, vmName)}<button class="action danger" ${_on('click', 'confirmUnblockIp', vmName, s.ip, s.scoped === false, s.nsg || '')} style="font-size:9px;padding:2px 7px" title="Remove the block of this IP only">↩️ Unblock</button>`;
}

// What a command to copy names a VM by: « <groupe>/<nom> » (MSK3b, #787 — glorfindel/vm_command.py,
// the bot's and the CLI's form), never its name alone nor its full id: copied to another terminal, or
// with a VM of that name in another group, the name alone could take that one (`--yes` asks nothing).
// `glorfindel` resolves it on its own host, the group and the name matching, or refuses. Quoted for
// the shell when the group holds one of its characters (Azure allows « ( ) »). Not a VM's own id (an
// extension, a NSG), or no group: « <id: glorfindel list --ids> ».
function _vmArg(rid) {
  const parts = String(rid || '').trim().replace(/\/+$/, '').split('/');
  const low = parts.map(p => p.toLowerCase());
  const i = low.slice(0, -1).indexOf('resourcegroups');
  if (i >= 0 && low.length >= 2 && low[low.length - 2] === 'virtualmachines'
      && i + 1 < parts.length - 1 && parts[i + 1] && parts[parts.length - 1]) {
    const pair = `${parts[i + 1]}/${parts[parts.length - 1]}`;
    return /^[A-Za-z0-9_@%+=:,.\/-]+$/.test(pair) ? pair : `'${pair.replace(/'/g, `'"'"'`)}'`;
  }
  return '<id: glorfindel list --ids>';
}

// RTZ1 (#923): a card's time without its zone is no moment to copy — never guessed, the CLI refuses it.
const _ZONED_TIME = /\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d(:?\d\d)?)$/;
function _zonedOr(t, otherwise) {
  const text = String(t || '').trim();
  return _ZONED_TIME.test(text) ? text : otherwise;
}

// OOR1: a card on a tile out of reach — no command that acts: aimed by its name, it would reach a VM of the
// watch's subscription bearing the same one, or be refused. Its acknowledgement only.
function _oorCommand(esc) {
  return `# out of reach, detect only: this VM is in another subscription than the watch's, which acts only in its own\n`
    + `# act from a watch configured for its subscription\nglorfindel ack ${String(esc.id).slice(0, 8)}`;
}
function cliCommand(esc) {
  const rid = esc.resource_id;
  const id  = esc.id.slice(0, 8);
  // Never a command aimed at the anchor VM (AL1): acknowledge, act from what the card says.
  // ATT1 (#936): nor on a card that says it is unattributed, whatever its type — it says so, and its
  // candidates, and sends the judgement to the CLI.
  const loose = _unattributed(esc);
  if (loose) {
    // A name from the store on one line (a newline would start a command of its own).
    const said = _unattributedTxt(loose).replace(/[\u0000-\u001f\u007f]/g, ' ');
    // SEC-Ed (#954): a snapshot there — the human chooses the VM, never the one the card is filed on.
    const choose = _looseSnapshot(esc)
      ? `# ${_LOOSE_SNAPSHOT_SAID}, then glorfindel snapshot <group>/<name> --yes on that one\n` : '';
    return `# ${said}\n# judge which VM it is about from the CLI (glorfindel pending, the detection's row), then act on that VM\n${choose}glorfindel ack ${id}`;
  }
  if (_isAnchored(esc)) return `glorfindel ack ${id}`;
  // RDW1: the gesture the rule's ceiling left to a human (the model's isolation), before the card's
  // own commands — a held snapshot, or the card of the snapshot run alone.
  const ceiling = _ceilingCommand(esc);
  if (_isHeld(esc)) {
    const vm = _vmArg(rid);
    const ip = esc.ip || (esc.action_params && esc.action_params.ip) || '<ip>';
    const actionMap = {
      isolate_vm:          `glorfindel isolate ${vm} --yes`,
      snapshot:            `glorfindel snapshot ${vm} --yes`,
      block_suspicious_ip: `glorfindel block ${ip} ${vm} --yes`,
      release_isolation:   `glorfindel release ${vm} --yes`,
      revoke_temp_access:  `glorfindel ack ${id}  # revoke_temp_access — manual`,
    };
    return ceiling + (actionMap[esc.action] || `glorfindel ack ${id}`) + `\nglorfindel ack ${id}`;
  }
  if (esc.action === 'restore_from_backup') {
    // The moment is asked (SEC4c): the plan's, served by the API (ISO3) — never the card's own date.
    return `# --before: an instant before the attack began (the start of the incident here — go back if it began earlier)\n`
      + `glorfindel restore ${_vmArg(rid)} --yes --before ${_zonedOr(esc.restore_before, '<ISO8601>')}\nglorfindel ack ${id}`;
  }
  if (esc.escalation_type === 'readiness_hold') {
    return `# Shows the reserves, then asks you to accept them\nglorfindel activate ${_vmArg(rid)}`;
  }
  if (esc.escalation_type === 'verification_failed') {
    return `glorfindel revert ${_vmArg(rid)} --yes\nglorfindel ack ${id}`;
  }
  if (_isExecuted(esc)) {
    // JUG1: an action taken alone — judged; undone, if judged wrong, by the usual path (the bot's words).
    const vm = _vmArg(rid);
    const ip = (esc.action_params && esc.action_params.ip) || '<ip>';
    const undo = esc.action === 'isolate_vm' ? `glorfindel release ${vm} --yes` : `glorfindel unblock ${ip} ${vm} --yes`;
    return `glorfindel verdict ${id} right|wrong|unsure\n# judged wrong: undo it by the usual path\n${undo}\nglorfindel ack ${id}`;
  }
  // No restore here: a held snapshot never ran — restoring would overwrite the very
  // disk the model wanted preserved (fourth review, Q16).
  return ceiling + `glorfindel ack ${id}`;
}

// ── Utilities ──────────────────────────────────────────────────────────────────

function age(ts) {
  if (!ts) return '';
  const s = Math.floor((Date.now() - new Date(ts).getTime()) / 1000);
  if (s < 60)   return s + 's ago';
  if (s < 3600) return Math.floor(s / 60) + 'm ago';
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h + 'h ' + m + 'm ago';
}

function fmtTime(ts) {
  if (!ts) return '';
  return new Date(ts).toISOString().slice(11, 19) + ' UTC';
}

function toast(msg, ms = 3000) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove('show'), ms);
}

function closeModal() {
  document.getElementById('modal').classList.remove('open');
  document.querySelector('.modal').classList.remove('wide');
  Object.assign(document.querySelector('.modal').style, { zoom: '', maxHeight: '' });   // SKY17: the details' zoom
  delete document.querySelector('.modal').dataset.lists;                                 // SKY23: no longer followed
  document.getElementById('modal-confirm').style.display = '';  // restore (block-scope modal hides it)
  document.getElementById('modal-confirm').disabled = false;    // the restore's, while it reads
  document.getElementById('modal').dataset.owner = '';           // the restore's window token
}

function openModal(title, body, cmd, confirmLabel, confirmClass, onConfirm) {
  document.getElementById('modal').dataset.owner = '';
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-body').textContent = body;
  document.getElementById('modal-confirm').style.display = '';
  const cmdEl = document.getElementById('modal-cmd');
  if (cmd) { cmdEl.textContent = cmd; cmdEl.style.display = ''; }
  else cmdEl.style.display = 'none';
  const btn = document.getElementById('modal-confirm');
  btn.textContent = confirmLabel;
  btn.className = confirmClass;
  btn.onclick = () => { closeModal(); onConfirm(); };
  document.getElementById('modal').classList.add('open');
}

function showReasoning(vmName, idx) {
  const cached = _actionsCache[vmName];
  if (!cached) return;
  const a = cached.actions[idx];
  if (!a) return;

  const pct  = a.confidence ? ` · ${Math.round(a.confidence * 100)}%` : '';
  const title = `${actionLabel(a.action)}${pct} — ${a.ttp || ''} — ${a.timestamp ? new Date(a.timestamp).toISOString().slice(11,19) + ' UTC' : ''}`;
  const text  = a.full_reasoning || a.reasoning || '(no justification available)';

  document.getElementById('modal-title').textContent = title;
  // A justification; an old cycle's step-by-step text keeps its step headers highlighted (RSN1)
  const formatted = text
    .replace(/^(Étape\s+\d+\s*[–\-:].*)/gim, '\n$1\n')
    .replace(/^(Step\s+\d+\s*[–\-:].*)/gim, '\n$1\n')
    .trim();
  const bodyEl = document.getElementById('modal-body');
  bodyEl.textContent = formatted;

  const cmdEl = document.getElementById('modal-cmd');
  cmdEl.style.display = 'none';

  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close';
  btn.className = 'action';
  btn.onclick = closeModal;

  document.getElementById('modal').classList.add('open');
}

function openCommandModal(escId, tileKey) {
  const esc = _escById[escId];
  if (!esc) return;
  const oor = _isOor(_tiles.get(tileKey));       // OOR1: the tile the card was opened from (TRID1: by its key)
  const cmd = oor ? _oorCommand(esc) : cliCommand(esc);
  const isSnapshotPending = _isSnapshotPending(esc);
  const isCmdModeHold = _isHeld(esc);
  const label = isCmdModeHold ? actionLabelVerb(esc.action) + ' — ' + _heldWord(esc, oor)
              : isSnapshotPending ? 'Snapshot recommended' : (_looseTitle(esc) || actionLabel(esc.action));
  document.getElementById('modal-title').textContent = '📋 ' + label;
  document.getElementById('modal-body').textContent = 'CLI command to run for this escalation:';
  const cmdEl = document.getElementById('modal-cmd');
  cmdEl.textContent = cmd;
  cmdEl.style.display = '';
  document.getElementById('modal-cancel').style.display = 'none';
  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close';
  btn.className = 'action';
  btn.onclick = () => {
    closeModal();
    document.getElementById('modal-cancel').style.display = '';
  };
  document.getElementById('modal').classList.add('open');
}

// ── State ──────────────────────────────────────────────────────────────────────

let _state      = { resources: [], escalations: [] };
let _escById    = {};
let _cfgData    = null;
let _cfgFailed  = false;   // OOR1: /api/config could not be read (null data: not read yet)
let _auditData     = null;   // null=never loaded, {audits:[]} = loaded (possibly empty)
let _auditLoading  = false;
let _auditLastRun  = null;   // ISO timestamp of last successful fetch
let _backupItems   = null;   // null=never loaded, {vault, items[], error?} = loaded — vault inventory for RECOVER
let _backupLoading = false;
let _nsgItems      = null;   // null=never loaded, {nsgs[], error?} = loaded — full NSG inventory for PROTECT
let _nsgLoading    = false;
let _auditStale    = null;   // error string when a refresh failed but last-good data is kept
let _backupStale   = null;   // idem for /api/backups — resilience: never wipe cards on a transient timeout
let _nsgStale      = null;   // idem for /api/nsgs
let _actionsCache = {};   // vm_name → {actions, fetchedAt}
let _autoScroll = true;

// ── Infrastructure cards ───────────────────────────────────────────────────────

// A vault item is named 'VM;iaasvmcontainerv2;<rg>;<vm>': the VM is its last segment.
function _backupVmName(it) {
  const raw = it.name || (it.resource_id || '').split('/').pop() || '';
  return raw.split(';').pop();
}

// A rule match is news for half an hour, then history.
function _matchColor(ts) {
  const t = Date.parse(ts);
  return (t && Date.now() - t < 30 * 60 * 1000) ? 'var(--orange)' : 'var(--dim)';
}

// I3G (#446): the cards the reassertion writes — their signal ids, whatever their case, as the
// store tells them (escalations._reassertion). Never grouped with a card of another origin: the
// graph's card and the reassertion's alert on one VM made one group, under the first one's
// title, and one Ack acknowledged both — the alert silenced unread.
const _REASSERTION = ['reassert-', 'state-unreadable-'];
function _fromReassertion(e) {
  const sid = String(e.signal_id || '').toLowerCase();
  return _REASSERTION.some(p => sid.startsWith(p));
}

// DRN1 (#677): the cards of the session cut followed on Azure (escalations._DRAIN_FOLLOW) — an origin
// of their own: never grouped with another card of the reassertion on the VM (one title, one Ack).
const _DRAIN_FOLLOW = 'reassert-drain:';
function _fromDrain(e) {
  return String(e.signal_id || '').toLowerCase().startsWith(_DRAIN_FOLLOW);
}

// Group escalations by action and origin, render each group as one item (N dupes = single Ack All)
function _groupEscs(escs) {
  const map = new Map();
  escs.forEach(e => {
    const key = e.action === 'improve_detection' ? e.id   // rules stay separate
      : `${_fromReassertion(e) ? 'reassertion' : 'other'}|${e.action}`;
    const origin = _fromDrain(e) ? `drain|${key}` : key;   // DRN1: the cut's cards, apart
    // JUG1: an action taken alone is never grouped with a card of another type on the same action
    // (a held isolation): the group's Ack would acknowledge it unread.
    const kind = _isExecuted(e) ? `executed|${origin}` : origin;
    // HLD1: nor what holds its action with what ran — the group is titled by its first card (_sharedTitle).
    const held = _heldTitle(e);
    const group = held ? `held:${held}|${kind}` : kind;
    if (!map.has(group)) map.set(group, []);
    map.get(group).push(e);
  });
  return [...map.values()];
}

function _renderEscGroup(group, tile) {
  const e     = group[0]; // most recent / representative
  const oor   = _isOor(tile);                   // OOR1: the tile it is shown on
  const isSnapshotPending = _isSnapshotPending(e);
  const isModeHold        = _isHeld(e);
  const isWriteBlocked    = e.escalation_type === 'write_blocked';
  const isActionFailed    = e.escalation_type === 'action_failed';
  const pct    = e.confidence ? Math.round(e.confidence * 100) + '%' : '';
  const label  = isModeHold
    ? `${actionLabelVerb(e.action)}${pct ? ` (${pct})` : ''} — ${_heldWord(e, oor)}`
    : _isExecuted(e)     ? `${actionLabel(e.action)} — done alone, to judge`
    : isSnapshotPending  ? 'Snapshot recommended'
    : isWriteBlocked     ? `${actionLabelVerb(e.action) || e.action || '?'} — write blocked`
    : isActionFailed     ? `${actionLabelVerb(e.action) || e.action || '?'} — failed`
    : _sharedTitle(group);
  const count = Number(group.length);
  const ids   = group.map(g => g.id).join(','); // CSV — one string argument of the button's action (_on)
  const isRule = e.action === 'improve_detection' && e.proposal_id;
  // proposed rule: Approve/Reject cover the decision — Ack is redundant
  const ruleButtons = isRule ? `
    <button class="action ok" ${_on('click', 'doApproveRule', e.proposal_id, e.id)} style="font-size:9px;padding:2px 7px">✓ Approve</button>
    <button class="action" ${_on('click', 'doRejectRule', e.proposal_id, e.id)} style="font-size:9px;padding:2px 7px;color:var(--red)">✗ Reject</button>` : '';
  // A card on a tile of its own opens that tile's cards (AL1c); a VM's, its VM's.
  const vmName = _ownTile(e) || e.resource_id.split('/').pop();
  const countBadge = count > 1
    ? `<span style="font-size:9px;font-weight:700;padding:1px 4px;border-radius:3px;
                    background:color-mix(in srgb,var(--purple) 15%,transparent);
                    color:var(--purple)">×${count}</span>` : '';
  // Recurrence (commit 87c066d): a persistent escalation stays ONE card but counts its
  // re-fires (occurrences) since first_seen → "this is lasting / repeating". Old
  // escalations without the field fall back to 1 (no badge).
  const occ = Number(e.occurrences) || 1;
  const recurBadge = occ > 1
    ? `<span title="${_attr(`Re-fired ${occ}× since ${e.first_seen || '?'}${e.last_seen ? ` (last ${e.last_seen})` : ''}`)}" style="font-size:9px;font-weight:700;padding:1px 4px;border-radius:3px;background:color-mix(in srgb,var(--orange) 15%,transparent);color:var(--orange);flex-shrink:0">↻ ${occ}×${e.first_seen ? ` · ${_relTime(e.first_seen)}` : ''}</span>`
    : '';
  // No Restore on an anchored card: it would restore a VM the detection does not name.
  const isRestore = e.action === 'restore_from_backup' && !_isAnchored(e);
  // ATT1 (#936): nor on a card that says it is unattributed, whatever its type.
  const restoreOffered = isRestore && !_unattributed(e);
  const isReadinessHold = e.escalation_type === 'readiness_hold';
  // PRT3 (#1308): an exception proposed after three false alarms — the human accepts it (seven days) or refuses it;
  // never a verdict. Its motif comes from a log line: written through _attr, like every text from outside.
  const isGateException = e.escalation_type === 'gate_exception_proposed' && e.gate_exception && !e.gate_exception.answer;
  const actionBtns = isRule
    ? ruleButtons
    : isGateException
    ? `<button class="action ok" ${_on('click', 'answerException', e.id, 'accept')} style="font-size:9px;padding:2px 7px" title="Seven days from the watch's next pass: a detection of this rule, VM and motif is set aside — counted, never a grave technique">✓ Accept 7 days</button>
       <button class="action" ${_on('click', 'answerException', e.id, 'refuse')} style="font-size:9px;padding:2px 7px;color:var(--red)" title="Nothing changes; proposed again only after three new false alarms">✗ Refuse</button>`
    : isReadinessHold
    ? `<button class="action primary" ${_on('click', 'openActivation', vmName)} style="font-size:9px;padding:2px 7px">⚡ Review & turn on</button>
       <button class="action" ${_on('click', 'doAckAll', ids)} style="font-size:9px;padding:2px 7px">✓ Ack</button>
       <button class="action" ${_on('click', 'openCommandModal', e.id, tile ? tile.key : '')} style="font-size:9px;padding:2px 7px">📋 Cmd</button>`
    : isModeHold
    ? `<button class="action primary" ${_on('click', 'doApproveAction', e.id, vmName)} style="font-size:9px;padding:2px 7px">▶ Approve & execute</button>
       <button class="action" ${_on('click', 'doAckAll', ids)} style="font-size:9px;padding:2px 7px">✓ Ack</button>
       <button class="action" ${_on('click', 'openCommandModal', e.id, tile ? tile.key : '')} style="font-size:9px;padding:2px 7px">📋 Cmd</button>`
    : restoreOffered
    ? `<button class="action primary" ${_on('click', 'confirmRestore', vmName, e.id)} style="font-size:9px;padding:2px 7px">🔄 Restore</button>
       <button class="action" ${_on('click', 'doAckAll', ids)} style="font-size:9px;padding:2px 7px">✓ Ack</button>
       <button class="action" ${_on('click', 'openCommandModal', e.id, tile ? tile.key : '')} style="font-size:9px;padding:2px 7px">📋 Cmd</button>`
    : isSnapshotPending
    ? `<button class="action" ${_on('click', 'doSnapshot', vmName)} style="font-size:9px;padding:2px 7px">📸 Snapshot</button>
       <button class="action" ${_on('click', 'doAckAll', ids)} style="font-size:9px;padding:2px 7px">✓ Ack</button>
       <button class="action" ${_on('click', 'openCommandModal', e.id, tile ? tile.key : '')} style="font-size:9px;padding:2px 7px">📋 Cmd</button>`
    : `<button class="action" ${_on('click', 'doAckAll', ids)} style="font-size:9px;padding:2px 7px">✓ Ack</button>
       <button class="action" ${_on('click', 'openCommandModal', e.id, tile ? tile.key : '')} style="font-size:9px;padding:2px 7px">📋 Cmd</button>`;
  // Observation (docs/observation.md): was this recommendation right? Decision cards only.
  const isDecision = !isRule && !_NOT_DECISIONS.has(e.escalation_type)
    && !String(e.signal_id || '').startsWith('reassert-');
  // JUG6 (Jonathan 29/11, « Une seule fenêtre »): its cards to judge open its VM's window — « details » —, on the first
  // one, each card there with its answers; never a window of their own (« to judge ×N », JUG3's, is gone).
  const toJudgeHere = group.filter(x => !x.verdict && _toJudge.some(c => c.id === x.id));
  const verdictBtns = isDecision
    ? (toJudgeHere.length
      ? `<a class="judge-link" ${_on('click', 'showEscModal', tile ? tile.key : vmName, toJudgeHere[0].id)} title="Its details: each card with its question and its answers">${toJudgeHere.length > 1 ? `${Number(toJudgeHere.length)} to judge` : 'to judge'} ▸</a>`
      : e.verdict
      ? `<span style="font-size:9px;color:var(--dim);margin-left:auto">judged: ${_attr(_verdictSaid(e))}</span>`
      : '')
    : '';
  // mode_hold/write_blocked/action_failed: type already encoded in title, keep ctx lean
  const ctxParts = _escCtx(e, pct, isModeHold || isWriteBlocked || isActionFailed, _sharedRuleTitle(group), _groupRules(group).size > 1);
  return `<div class="esc-item section-group s-escalation" style="margin-top:5px" ${_on('click', 'showEscModal', tile ? tile.key : vmName)}>
    <div style="display:flex;align-items:flex-start;gap:5px;margin-bottom:3px">
      <span class="esc-action-label">${_attr(label)}</span>${e.source === 'exercise' ? `<span class="chip-exercise" title="An injector's exercise window covered this VM (run ${_attr(e.exercise_run || '?')}) — left out of the observation report">EXERCISE</span>` : ''}
      ${countBadge}
      ${recurBadge}
      <span style="color:var(--blue);font-size:10px;margin-left:auto;padding-top:1px;flex-shrink:0">▸ details</span>
    </div>
    ${ctxParts ? `<div class="esc-context">${ctxParts}</div>` : ''}
    ${_targetNote(e, vmName)}
    ${_restoreFailure(e)}
    ${_forensicNote(group)}
    <div style="display:flex;gap:5px;margin-top:6px;flex-wrap:wrap" ${_on('click', 'stop')}>${actionBtns}${verdictBtns}</div>
  </div>`;
}

// FS1i r1: one after the other, as a batch (_runBatch) — never all at once: the console's gestures in flight are
// bounded (GESTURES_IN_FLIGHT), and each is a request the watch takes in turn.
async function doAckAll(ids) {
  if (typeof ids === 'string') ids = ids.split(',').filter(Boolean);
  try {
    const said = [], noted = [];
    for (const id of ids) {
      const d = await _asked(`/api/action/ack/${_seg(id)}`);
      if (d.error) said.push(d);
      else if (d.receipt_note) noted.push(d);
    }
    toast(said.length ? `⚠ ${ids.length - said.length} of ${ids.length} acknowledged — ${said[0].error}`
                      : _stateSaid(`✓ Acknowledged (${ids.length})`, noted[0]), said.length || noted.length ? 8000 : 3000);
    refreshState();
  } catch (e) {
    toast('✗ ' + e.message);
  }
}

// ── Topology rendering ─────────────────────────────────────────────────────────

let _expandedVms      = new Set();
let _collapsedVms     = new Set(); // user explicitly collapsed — immune to auto-expand
let _expandedBackends = new Set();
let _rulesCache       = [];   // flat array: a button's action takes the index, never the rule itself
let _coverageCache    = [];   // per-render {vmName, type, ip, placements} — index used by the N-NICs chip
let _nsgGlowCache     = [];   // per-render [vm_name,...] per NSG row — index used to glow governed VM cards on hover
let _pendingActions   = new Set(); // vm_names with in-flight release/unblock actions
// GRP1 (#1189): the tiles grouped by subscription or resource group — this browser's choice, none by default
// (infra_groups.js decides; this page draws). A tile of another subscription than the watch's: out of reach.
let _groupBy = InfraGroups.load(() => localStorage);
function setGroupBy(g) {
  if (!InfraGroups.MODES.includes(g)) return;
  _groupBy = g;
  InfraGroups.save(() => localStorage, g);   // a storage refused: the choice kept for this page only
  renderInfra();
}
// TBL1 (#1230; Jonathan 26/11, on a mockup): the map as a table beside the tiles — a row per tile, its modules
// as pills, rows that open each on its own and several at once, the tile in full under its row (infra_table.js
// decides; this page draws). The choice kept in this browser; on a phone, the table by default (Jonathan, 26/11).
let _viewPicked = null;                   // a choice made here: kept for this page when the storage refuses it
const _tableRows = InfraTable.rows();     // the rows opened and folded by the operator, across the refreshes
let _tableFilter = '';
let _tableSums = [];                      // the last render's summaries: what the gestures act on
function _isPhone() { return !!window.matchMedia && window.matchMedia('(max-width: 759px)').matches; }
function _infraView() { return _viewPicked || InfraTable.view(() => localStorage, _isPhone()); }
function setInfraView(v) {
  if (!InfraTable.VIEWS.includes(v)) return;
  _viewPicked = v;
  InfraTable.save(() => localStorage, v);
  renderInfra();
}
function toggleRow(key) {
  const s = _tableSums.find(x => x.key === key);
  if (!s) return;
  InfraTable.toggle(s, _tableRows);
  renderInfra();
}
function setTableFilter(k) {
  if (!Object.hasOwn(InfraTable.FILTERS, k)) return;
  _tableFilter = _tableFilter === k ? '' : k;
  renderInfra();
}
function clearTableFilter() { _tableFilter = ''; renderInfra(); }
function tableAll(open) {
  const shown = InfraTable.filtered(_tableSums, _tableFilter);
  if (open === true) InfraTable.openAll(shown, _tableRows); else InfraTable.foldAll(shown, _tableRows);
  renderInfra();
}
function _watchSub() { return String(_cfgData?.azure?.subscription_id || ''); }
function _isOor(r) { return !!r && InfraGroups.outOfReach(r, _watchSub()); }
const _OOR_TIP = "Out of reach, detect only: in another subscription than the watch's, which acts only in its own. Its cards are judged; nothing here isolates, blocks, restores or snapshots it.";
function _oorChip(oor) { return oor ? `<span class="oor-chip" title="${_attr(_OOR_TIP)}">OUT OF REACH · DETECT ONLY</span>` : ''; }
const _GROUP_SAID = { none: 'none', subscription: 'subscription', rg: 'resource group' };
const _VIEW_SAID = { sky: '360°', table: 'table' };
// The watch's subscription unknown (no /api/config, or no subscription in it): nothing is said out of reach —
// a VM of the watch never loses its actions on a datum missing, the server stays the guard (Driver, on the
// relecture of GRP1) — and the bar says so.
const _SUB_UNKNOWN = "the watch's subscription unknown: nothing said out of reach";
function _groupBar(view) {
  // OOR1: said once /api/config was read without a subscription, or could not be read — never before its
  // first answer (the bar flashed at each load).
  const unknown = (_cfgData ? _watchSub() : !_cfgFailed) ? '' : `<span class="grp-unknown" title="/api/config gives no subscription: every tile keeps its actions, the server refuses a write outside the watch's subscription">${_attr(_SUB_UNKNOWN)}</span>`;
  const views = InfraTable.VIEWS.map(v =>
    `<button type="button" data-view="${_attr(v)}" aria-pressed="${v === view ? 'true' : 'false'}" ${_on('click', 'setInfraView', v)}>${_attr(_VIEW_SAID[v] || v)}</button>`).join('');
  return `<div class="grp-bar" role="group" aria-label="Show and group the map">${unknown}<span class="grp-h">VIEW</span>${views}<span class="grp-h grp-sep">GROUP BY</span>${InfraGroups.MODES.map(g =>
    `<button type="button" data-grp="${_attr(g)}" aria-pressed="${g === _groupBy ? 'true' : 'false'}" ${_on('click', 'setGroupBy', g)}>${_attr(_GROUP_SAID[g])}</button>`).join('')}</div>`;
}
// TBL1: what a row says of its tile — read as the tile reads it (_renderAssetNode, _renderNsgNode): its cards,
// its states (a subnet-wide block on its NSG's tile, not on the VM's), an action held to approve, its restore.
// LEG2 (#1244): what a card waiting on a tile asks, by LEG1's rule — the colour says the action: isolate (or a check
// that failed), block, restore, a detection (a verdict, a rule proposed), another card. An action Glorfindel took
// alone waits for no one: none. Out of reach, a card is a detection's only: nothing here acts there (GRP1).
function _waitKind(e, oor) {
  if (_isExecuted(e)) return null;
  if (oor) return 'detect';
  return e.action === 'restore_from_backup' ? 'restore'
    : (e.action === 'isolate_vm' || e.escalation_type === 'verification_failed') ? 'isolate'
    : e.action === 'block_suspicious_ip' ? 'block'
    : (e.action === 'improve_detection' || _DETECTION_ONLY.has(e.escalation_type)) ? 'detect'
    : 'other';
}
function _tileSummary(r, ctx) {
  const oor = _isOor(r), own = !!r.kind, vm = !own && !r.is_nsg && !r.is_cluster;
  const cards = ctx.vmEscs.filter(e => _onTile(e, r)).concat(vm
    ? (ctx.detEscs || []).filter(e => _sameAsset(r, e.resource_id, String(e.resource_id || '').split('/').pop())) : []);
  // SKY12 (#1456; Jonathan 02/12, on a mockup): a card acknowledged without a verdict still waits for one — counted
  // on its tile until judged, as To judge counts it; it waits for a verdict only (blue, never to approve) — one done
  // alone draws no line, as when it was pending (the relecture).
  const acked = (ctx.judged || []).filter(c => _onTile(c, r));
  const states = (r.states || []).filter(s => r.is_nsg || !(s.type === 'blocked' && s.scoped === false));
  const iso = states.some(s => s.type === 'isolated'), blk = states.some(s => s.type === 'blocked');
  const restore = vm && !oor ? ctx.restoreByVm[r.vm_name] : null;
  const restoring = !!restore && (!_fullId(restore.resource_id) || _sameAsset(r, restore.resource_id, r.vm_name));
  return {
    key: r.key,
    d: acked.length || cards.some(e => !_NOT_DECISIONS.has(e.escalation_type)) ? 'judge' : cards.length ? 'card' : r.is_nsg ? null : 'watched',
    p: oor || own ? null : iso && blk ? 'both' : iso ? 'isolated' : blk ? 'blocked' : 'ready',
    a: !oor && cards.some(_isHeld),
    w: [...new Set(cards.map(e => _waitKind(e, oor)).concat(acked.some(c => !_isExecuted(c)) ? ['detect'] : []).filter(Boolean))],   // LEG2: what waits, by kind
    // RECOVER: a vault's inventory not read yet is said so, never taken for a VM no vault holds.
    r: !vm || oor || !(_cfgData?.assets || []).some(x => x.type === 'azure_backup_vault') ? null
      : restoring ? 'restoring' : { true: 'protected', false: null }[String(_vmProtected(r.vm_name))] ?? 'unread',
  };
}
// At every render, whatever the view: each tile's summary, and the table's folds settled — a fold made in the
// table lasts while its incident does, and forgets it when it passes, even while the tiles are shown.
function _settleTable(tiles, ctx) {
  _tableSums = tiles.map(r => _tileSummary(r, ctx));
  InfraTable.settle(_tableSums, _tableRows);
  // A filter whose total fell to 0 has no button left: it would hide every row, an isolated VM with them.
  if (_tableFilter && !InfraTable.totals(_tableSums)[_tableFilter]) _tableFilter = '';
}
// The table: its totals (each a filter), « open all · fold all », the modules' heads, then a row per tile in
// the lanes of « group by » — an open row shows its tile in full, unfolded, as the map does.
function _tableHtml(tiles, ctx) {
  const known = new Map(_tableSums.map(s => [s.key, s]));
  const sums = tiles.map(r => known.get(r.key) || _tileSummary(r, ctx));
  const byKey = new Map(sums.map(s => [s.key, s]));
  const shown = new Set(InfraTable.filtered(sums, _tableFilter).map(s => s.key));
  const totals = InfraTable.totals(sums);
  const nOpen = sums.filter(s => shown.has(s.key) && InfraTable.isOpen(s, _tableRows)).length;
  const tot = (k, word, tone) => totals[k] ? `<button type="button" class="tbl-tot t-${_attr(tone)}" aria-pressed="${_tableFilter === k ? 'true' : 'false'}" ${_on('click', 'setTableFilter', k)}>${Number(totals[k])} ${_attr(word)}</button>` : '';
  const bar = `<div class="tbl-bar">${tot('judge', 'to judge', 'wait')}${tot('approve', 'to approve', 'wait')}${tot('isolated', 'isolated', 'red')}${tot('blocked', 'blocked', 'orange')}${tot('restoring', 'restoring', 'green')}<span class="tbl-sp"></span>`
    + `<button type="button" ${_on('click', 'tableAll', true)}>▾ Open all</button><button type="button" ${_on('click', 'tableAll', false)}>▸ Fold all</button>`
    + `<span class="tbl-n">${Number(nOpen)} open${_tableFilter ? ' · filtered' : ''}</span></div>`;
  const head = `<div class="tbl-head" aria-hidden="true"><span>RESOURCE</span><span class="d"><span class="lg">DETECT</span><span class="sh">D</span></span><span class="p"><span class="lg">PROTECT</span><span class="sh">P</span></span><span class="r"><span class="lg">RECOVER</span><span class="sh">R</span></span></div>`;
  const lanes = _groupBy === 'none' ? [{ label: '', tiles }]
    : InfraGroups.lanes(tiles, _groupBy, _watchSub(), Console.watchStatus()?.subscriptions?.names);
  const rows = lanes.map(l => {
    const mine = l.tiles.filter(r => shown.has(r.key));
    if (!mine.length) return '';
    const label = l.label ? `<div class="tbl-lane${l.own ? ' own' : ''}${l.out ? ' out' : ''}" title="${_attr(l.title || '')}">${_attr(l.label)}</div>` : '';
    return label + mine.map(r => _tableRow(r, byKey.get(r.key), ctx)).join('');
  }).join('');
  const empty = `<div class="tbl-empty">No resource under this filter <button type="button" ${_on('click', 'clearTableFilter')}>show all</button></div>`;
  return `<div class="infra-table" id="infra-table">${bar}${head}${rows || empty}</div>`;
}
function _tableRow(r, s, ctx) {
  const open = InfraTable.isOpen(s, _tableRows), c = InfraTable.cells(s), oor = _isOor(r);
  // CRT1: a VM's priority beside its name, as on its tile (never out of reach: the watch does not rank it).
  const prio = !r.kind && !r.is_nsg && !r.is_cluster && !oor ? _priorityOf(_state?.priority_levels, r.vm_name) : 'standard';
  const mark = prio === 'standard' ? '' : `<span class="prio-mark ${_attr(prio)}" title="${_attr(_PRIORITY_TIP[prio])}">${prio === 'essential' ? 'ESSENTIAL' : 'quiet'}</span>`;
  const pill = (m, [text, tone]) => `<span class="tbl-pill ${_attr(m)} t-${_attr(tone)}">${_attr(text)}</span>`;
  const row = `<button type="button" class="tbl-row${open ? ' open' : ''}${oor ? ' oor' : ''}" data-row="${_attr(r.key)}" aria-expanded="${open ? 'true' : 'false'}" ${_on('click', 'toggleRow', r.key)}>`
    + `<span class="tbl-nm"><span class="tbl-caret" aria-hidden="true">${open ? '▾' : '▸'}</span><span class="tbl-dot t-${_attr(oor ? 'none' : c.dot)}">●</span><span class="tbl-name">${_attr(r.label || r.vm_name || r.key)}</span>${mark}${_askRowMark(r.vm_name)}</span>`
    + `${pill('d', c.d)}${pill('p', c.p)}${pill('r', c.r)}</button>`;
  return open ? `${row}<div class="tbl-open">${_unfolded(r, ctx)}</div>` : row;
}
// An open row shows its tile unfolded — its mode, its Release, its cards (Jonathan's condition) —, whatever the tile
// view's fold; that fold is left as it was.
function _unfolded(r, ctx) {
  const was = _expandedVms.has(r.key);
  _expandedVms.add(r.key);
  try { return _tileHtml(r, ctx); } finally { if (!was) _expandedVms.delete(r.key); }
}
// ── SKY1 (#1236; Jonathan 26/11, on a mockup): the map at 360° ──────────────────────────────────────────────
// Glorfindel at the centre, its ring in three arcs, the backends as satellites (the workspaces, the NSGs of /api/nsgs,
// the vaults), the estate around in systems that follow « group by » (infra_sky.js decides, infra_sky_draw.js draws).
// Its card (SKY4, #1249; Jonathan 26/11, on the mockup): closed at rest — the sky takes the whole width, each satellite
// says under its name what its module's block says of it —, opened by a click (a pin) beside what was clicked: the tile
// itself, unfolded as in the table; a system; a satellite; a module and its whole block.
let _skyCtx = null, _skyModelLast = null, _skyRest = '', _moduleBlocks = {};
function _skyModel(tiles) {
  const watch = _watchSub(), names = Console.watchStatus()?.subscriptions?.names;
  const disc = _state?.discovered_assets || [], dets = _cfgData?.monitoring_backends || [];
  const vaults = (_cfgData?.assets || []).filter(a => a.type === 'azure_backup_vault');
  const nsgs = (_nsgItems && Array.isArray(_nsgItems.nsgs)) ? _nsgItems.nsgs : [];
  const sums = new Map(_tableSums.map(s => [s.key, s]));
  const nsgById = new Map(nsgs.map(n => [String(n.id || '').toLowerCase(), 'nsg:' + n.nsg]));   // an NSG's tile: by its id
  const governs = new Map();                     // a VM's id, in lower case → the NSG that governs it, first named
  for (const n of nsgs) for (const v of (n.vms || [])) { const id = String(v || '').toLowerCase(); if (id && !governs.has(id)) governs.set(id, 'nsg:' + n.nsg); }
  const held = (_backupItems && vaults.some(v => v.name === _backupItems.vault)) ? _backupItems.vault : (vaults[0] || {}).name;
  // SKY13 (#1483; Jonathan 02/12, on a mockup): an NSG's own tile — a card filed on the NSG — is its satellite of
  // PROTECT, never a second body: an NSG of the inventory that governs a VM (a satellite), in reach. One the inventory
  // does not know (not read, or governing no VM) keeps its body. Its cards to judge, said on its line, counted as To judge
  // and its bubble count them (the relecture of Driver): an acknowledged one without a verdict in, one judged out.
  const satIds = new Set(nsgs.filter(n => (n.vms || []).length).map(n => 'nsg:' + n.nsg));
  const satOf = r => { const id = r.is_nsg && !_isOor(r) ? nsgById.get(String(r.resource_id || '').toLowerCase()) || '' : ''; return satIds.has(id) ? id : ''; };
  const judgeOn = r => (_toJudge || []).filter(c => _onTile(c, r)).length;
  const sky = tiles.map(r => {
    const p = InfraGroups.place(r, watch), own = r.kind && !r.is_nsg ? r.kind : '', oor = _isOor(r);
    const d = own ? null : disc.find(x => _sameAsset(r, x.resource_id, x.name));
    // SKY16 (#1854): its health, as its dot in the table (IDT1) — a tile of Entra ID whose logs are silent is never green.
    const h = _tileHealth(r);
    return { key: r.key, name: r.label || r.vm_name || r.key, own, sub: p.sub, tenant: p.tenant, out: oor, vm: !r.kind && !r.is_nsg,
             health: h && h.state !== 'ok' ? h.state : '',
             law: r.backend ? 'nb-' + r.backend                                // SKY12: a dedicated directory, from its backend
               : d && d.monitoring_backend ? 'nb-' + d.monitoring_backend : dets.length ? 'nb-' + dets[0].name : '',
             // Out of reach: no NSG, no vault of the watch's — a namesake in another subscription is never the watch's VM.
             nsg: !oor && r.is_nsg ? nsgById.get(String(r.resource_id || '').toLowerCase()) || ''
               : !oor ? governs.get(String(r.resource_id || '').toLowerCase()) || '' : '',
             vault: !oor && !own && !r.is_nsg && held && _vmProtected(r.vm_name) === true ? 'nb-' + held : '',
             sat: satOf(r), judge: satOf(r) ? judgeOn(r) : 0,
             s: sums.get(r.key) || {} };
  });
  const byKey = new Map(sky.map(t => [t.key, t]));
  const lanes = _groupBy === 'none' ? null
    : InfraGroups.lanes(tiles, _groupBy, watch, names).map(l => ({ ...l, tiles: l.tiles.map(t => byKey.get(t.key)) }));
  const sectors = {};
  for (const l of InfraGroups.lanes(tiles, 'subscription', watch, names)) sectors[l.key] = { label: l.label, out: !!l.out, own: !!l.own };
  // SKY4: what a satellite says under its name — what it serves, and what is in course on it.
  // SKY5 (Jonathan, 27/11): short words that count what the modules' blocks count — « 8 VMs · 4 to judge », « 13 VMs ·
  // 2 acted », « 13 kept · 1 restoring »; VMs counted as VMs, never as rules.
  const subOf = (m, id) => {
    if (m === 'r' && _vaultUnread()) return _vaultUnread();          // SAT1: its inventory not read — never « 0 kept »
    const mine = sky.filter(t => (m === 'd' ? t.law : m === 'p' ? t.nsg : t.vault) === id), vms = mine.filter(t => t.vm).length;
    const k = mine.filter(t => (m === 'd' ? t.s.d === 'judge' : m === 'p' ? ['isolated', 'blocked', 'both'].includes(t.s.p) && !t.sat : t.s.r === 'restoring')).length;
    const n = m === 'r' ? `${Number(mine.length)} kept` : vms ? `${Number(vms)} VM${vms > 1 ? 's' : ''}` : `${Number(mine.length)} watched`;
    // SKY13: and what waits on the NSG itself when its tile is this satellite (« the NSG: 4 to judge »).
    const self = m === 'p' ? sky.find(t => t.sat === id) : null;
    const own = self ? [self.judge ? `${Number(self.judge)} to judge` : '', ...InfraSky.said([self]).filter(w => !w.endsWith(' to judge'))].filter(Boolean) : [];
    return n + (k ? ` · ${Number(k)} ${{ d: 'to judge', p: 'acted', r: 'restoring' }[m]}` : '') + (own.length ? ` · the NSG: ${own.join(' · ')}` : '');
  };
  return {
    mode: _groupBy, tiles: sky, lanes, sectors,
    backends: {
      d: dets.map(b => ({ id: 'nb-' + b.name, name: b.name, err: b.reachable === false, sub: subOf('d', 'nb-' + b.name) })),
      p: nsgs.filter(n => (n.vms || []).length).map(n => ({ id: 'nsg:' + n.nsg, name: String(n.nsg || '').split('/').pop(), sub: subOf('p', 'nsg:' + n.nsg) })),
      r: vaults.map(v => ({ id: 'nb-' + v.name, name: v.name, sub: subOf('r', 'nb-' + v.name) })),
    },
    watch: _watchCards().length,
    faults: _glorfindelFaults().map(f => ({ key: f.key, mods: f.mods, word: f.word })),   // GRD2: at the centre
    // SKY2: the watch's beat at the heart — read when drawn, so that its age goes on between two renders.
    heartOf: () => Console.watchSaid(Console.watchStatus(), Date.now()),
    watchOpen: () => openWatchCards(),                                // SKY16: the watch's words open its cards
    reduced: !!window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  };
}
function _renderSky(body, resourceMap, ctx, modulesHtml) {
  _skyCtx = ctx;
  _skyRest = modulesHtml;
  if (!body.querySelector('#sky-wrap'))
    body.innerHTML = '<div id="sky-top"></div><div class="sky-wrap" id="sky-wrap">'
      + '<aside class="sky-bubble" id="sky-bubble" aria-label="What waits on what was clicked" hidden></aside>'   // first: Tab reaches it before the bodies
      + '<div class="sky-slot" id="sky-slot"></div>'
      + '<section class="sky-list" id="sky-feed" aria-label="The live feed"></section>'
      + '<section class="sky-list" id="sky-judge" aria-label="To judge"></section>'
      + '<section class="sky-list" id="sky-guard" aria-label="Guardrails"></section>'   // GRD1
      + '<aside class="sky-panel" id="sky-panel" aria-label="The card of what was clicked" hidden></aside></div>'
      + '<div class="sky-scrim" id="sky-scrim" hidden></div>'
      + '<div class="sky-hint"><span class="sky-hint-desk">Click a planet, a satellite or an arc: its card opens beside it · Esc or a click elsewhere closes it</span>'
      + '<span class="sky-hint-phone">Tap a planet, a satellite or an arc: its tile rises from the bottom · swipe it down to close</span></div>'
      + '<div id="sky-legend"></div>';
  // SKY6: on a desktop, in the sky — « group by » in the column's header. No band over the sky any more: the breakers,
  // the gate and exceptions[] said in GUARDRAILS (GRD1); the detection inert and the audit not read at its centre (GRD2).
  const full = _skyFull();
  _skyFullOn(full);
  _infraTools(full ? _groupBar('sky') : '');
  _skyWrite(document.getElementById('sky-top'), full ? '' : _groupBar('sky'));
  if (full) _skyWrite(document.getElementById('sky-legend'), _skyLegendHtml());
  else { document.getElementById('sky-legend').innerHTML = _legend(); document.getElementById('sky-legend').dataset.sig = ''; }
  document.getElementById('sky-legend').classList.toggle('folded', full && !_skyLegendOpen);
  _skyModelLast = { ..._skyModel([...resourceMap.values()]), watchSaid: _watchNames(_watchCards()), keepOff: _skyKeepOff };   // SKY12: the band names them; SKY25: the lists it keeps off
  _skyAsks(ctx);
  _skyLists();
  InfraSkyDraw.mount(document.getElementById('sky-slot'), _skyModelLast, _skyPanel, _skyPlaceCard);
  _skyDrawn();
  _sheetListen(document.getElementById('sky-panel'));
  // The column scrolls (#topo-graph, kept across renders: TOPO1): the card placed again within what is seen.
  const col = document.getElementById('topo-graph');
  if (col && !col.dataset.skyScroll) { col.dataset.skyScroll = '1'; col.addEventListener('scroll', () => _skyPlaceCard(), { passive: true }); }
  _skyBubbleListen(document.getElementById('sky-bubble'));
  _skyPanel();
}
// ── SKY6 (#1268; Jonathan 27/11, on the mockup v26): the lists in the sky ──────────────────────────────────────────
// On a desktop, the 360° without the column: To judge, the feed and the legend in the room the circle leaves, the sky
// fitted to the window — the feed at the top left, To judge at the top right, the legend at the bottom left (in a box
// nearly square, the circle at the right and the three at the left, SKY7; in a tall one, under the circle:
// InfraSky.skyLists). The column's own nodes are moved
// into the sky, never copied: their ids, their listeners, JUG3's boxes and its bar go with them; back in the column
// for the table, a phone, the configuration. A phone and the table: as before.
function _skyFull() { return _infraView() === 'sky' && !_isPhone() && !_configMode; }
const _COL_NODES = ['judge-head', 'judge-list', 'guard-head', 'guard-list', 'feed-head', 'feed-list'];   // GRD1: Guardrails between
function _skyFullOn(on) {
  const col = document.getElementById('feed-col'), judge = document.getElementById('sky-judge'), feed = document.getElementById('sky-feed');
  const guard = document.getElementById('sky-guard');
  const legend = document.getElementById('sky-legend'), wrap = document.getElementById('sky-wrap');
  const nodes = _COL_NODES.map(id => document.getElementById(id));
  if (on && judge && feed && guard && nodes.every(Boolean)) {
    if (nodes[0].parentElement !== judge) judge.append(nodes[0], nodes[1]);
    if (nodes[2].parentElement !== guard) guard.append(nodes[2], nodes[3]);
    if (nodes[4].parentElement !== feed) feed.append(nodes[4], nodes[5]);
    if (legend && wrap && legend.parentElement !== wrap) wrap.append(legend);
  } else {
    if (col && nodes.some(n => n && n.parentElement !== col)) col.append(...nodes.filter(Boolean));   // in their order
    const after = legend && wrap && legend.parentElement === wrap ? wrap.parentElement : null;
    if (after) after.append(legend);                                                                    // under the sky, as before
    // Their places in the sky let go (the relecture: a desktop then a phone, the legend kept its 620 px).
    [legend, judge, feed, guard].forEach(e => { if (e && e.hasAttribute && e.hasAttribute('style')) e.removeAttribute('style'); });
    document.querySelectorAll('#feed-list .feed-entry').forEach(r => { if (r.style.maxWidth) r.style.maxWidth = ''; });   // SKY7
    _skyFeedClip = '';                                                          // its clip gone with its style
    if (typeof InfraSkyDraw !== 'undefined') InfraSkyDraw.align('xMidYMid', 0);  // the drawing centred, at its size
    on = false;
  }
  document.body.classList.toggle('sky-full', !!on);
}
// Written only when what it says changed — nothing rewritten at rest (a button's focus kept).
function _skyWrite(el, html) { if (el && el.dataset.sig !== html) { el.innerHTML = html; el.dataset.sig = html; } }
// « group by » in the column's header (SKY6), its focus given back when it is written again (its pressed button).
function _infraTools(html) {
  const head = document.getElementById('right-col-header');
  if (!head) return;
  let tools = document.getElementById('infra-tools');
  if (!tools) { tools = document.createElement('span'); tools.id = 'infra-tools'; head.insertBefore(tools, document.getElementById('right-col-label')?.nextSibling || null); }
  if (tools.dataset.sig === html) return;
  const a = document.activeElement, kept = a && tools.contains(a) ? [a.dataset.grp, a.dataset.view] : null;
  tools.innerHTML = html; tools.dataset.sig = html;
  if (kept) [...tools.querySelectorAll('button')].find(b => (kept[0] && b.dataset.grp === kept[0]) || (kept[1] && b.dataset.view === kept[1]))?.focus({ preventScroll: true });
}
// The legend in the sky: its name, « more » beside it — its two lines of lines folded, all five open (kept per browser).
let _skyLegendOpen = (() => { try { return localStorage.getItem('eregion.skyLegend') === 'open'; } catch (e) { return false; } })();
function _skyLegendHtml() {
  return `<div class="sky-lg-h">LEGEND <button type="button" class="sky-lg-more" aria-expanded="${_skyLegendOpen ? 'true' : 'false'}" ${_on('click', 'skyLegend')}>${_skyLegendOpen ? 'less ▴' : 'more ▸'}</button></div>`
    + _legend() + '<div class="sky-lg-hint">Click a line or a target: its bubble opens where it is · Esc closes</div>';
}
function _skyLegendToggle() {
  _skyLegendOpen = !_skyLegendOpen;
  try { localStorage.setItem('eregion.skyLegend', _skyLegendOpen ? 'open' : 'folded'); } catch (e) { /* a private window: this page only */ }
  const el = document.getElementById('sky-legend');
  if (el) { _skyWrite(el, _skyLegendHtml()); el.classList.toggle('folded', !_skyLegendOpen); el.querySelector('.sky-lg-more')?.focus({ preventScroll: true }); }
  _skyLists(); _skyPlaceAll();
}
// Where each list goes (InfraSky.skyLists), its height read at its width; the svg drawn to its box (« meet »).
function _skyLists() {
  if (!_skyFull()) return;
  const wrap = document.getElementById('sky-wrap'), els = { feed: document.getElementById('sky-feed'), judge: document.getElementById('sky-judge'), legend: document.getElementById('sky-legend'),
    guard: document.getElementById('sky-guard') };                                     // GRD1: its fourth list
  if (!wrap || !els.feed || !els.judge || !els.legend || !els.guard) return;
  const box = { w: wrap.clientWidth, h: wrap.clientHeight };
  if (!box.w || !box.h) return;
  // Measured without their maxHeight, the lists would scroll back to their top (the relecture: To judge, 300 → 0 at
  // each refresh): where each was read, given back.
  const kept = ['judge-list', 'feed-list', 'guard-list'].map(id => document.getElementById(id)).filter(Boolean).map(e => [e, e.scrollTop]);
  // SKY15 (Jonathan 07/12, on the mockup): the four lists' text at one zoom, as the room beside the circle grows (×1.5
  // at most, 1 under 440 px of it: InfraSky.listZoom). Their places read and written in the box's px: a width or a
  // place written in their own (÷ z), a height read as drawn (getBoundingClientRect, the zoom in it).
  const z = InfraSky.listZoom(box), zs = z === 1 ? '' : String(z);
  for (const e of Object.values(els)) if (e.style.zoom !== zs) e.style.zoom = zs;
  const heightOf = (name, width) => {
    const e = els[name]; e.style.maxHeight = ''; e.style.width = width / z + 'px';
    return z === 1 ? e.offsetHeight : e.getBoundingClientRect().height;
  };
  const L = InfraSky.skyLists(box, heightOf, { ..._skyFeedWidths(z), arc: InfraSky.arcR() });   // the arc the sky draws (SKY8: one)
  _skyLayout = L;
  const px = v => (v == null ? '' : (z === 1 ? Math.round(v) : Math.round(v / z * 10) / 10) + 'px');
  for (const [name, e] of Object.entries(els)) {
    const r = L[name] || {};
    e.style.left = px(r.left); e.style.right = px(r.right); e.style.top = px(r.top); e.style.bottom = px(r.bottom);
    e.style.width = px(r.width); e.style.maxHeight = px(r.maxH);
  }
  if (wrap.dataset.arr !== L.arr) wrap.dataset.arr = L.arr;
  if (typeof InfraSkyDraw !== 'undefined') InfraSkyDraw.align(L.align, L.padY);   // SKY7: a little smaller, at the right
  kept.forEach(([e, top]) => { if (e.scrollTop !== top) e.scrollTop = top; });
  _skyFeedLines();
}
// SKY7 (#1282; Jonathan 27/11, « Jusqu'à l'anneau »): the feed as wide as its lines, each kept off the arc at its own
// height and off the labels the sky draws there — no longer its corner kept off the orbit's outermost labels for the
// whole list. A line still too long ends on its name's ellipsis.
let _skyLayout = null, _skyFeedRaf = 0, _skyFeedAll = false, _skyFeedClip = '';
// Its widest line drawn whole (natural): each line's spans at their own width (a name's ellipsis undone: its
// scrollWidth), their gaps, the line's paddings, and the list's either side of it; and the most a line needs, from the
// list's left, without its name (least: its time, its action, its share). NaN without a line.
function _skyFeedWidths(z = 1) {
  const feed = document.getElementById('sky-feed'), rows = [...document.querySelectorAll('#feed-list .feed-entry')];
  if (!feed || !rows.length) return { natural: NaN, least: NaN };
  const cs = getComputedStyle(rows[0]), gap = parseFloat(cs.columnGap) || 0, pad = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
  const inset = Math.max(0, rows[0].getBoundingClientRect().left - feed.getBoundingClientRect().left);
  let most = 0, least = 0;
  for (const r of rows) {
    const kids = [...r.children], gaps = gap * Math.max(0, kids.length - 1) + pad;
    most = Math.max(most, kids.reduce((a, k) => a + k.scrollWidth, 0) + gaps);
    least = Math.max(least, kids.reduce((a, k) => a + (k.classList.contains('feed-meta') ? 0 : k.scrollWidth), 0) + gaps);
  }
  most *= z; least *= z;                                                        // SKY15: its spans in the box's px
  return { natural: most + 2 * inset + 2, least: least + inset + 2 };          // 2: the spans' widths rounded down
}
// The labels the sky draws, in its box's px: what a line of the feed keeps off.
function _skyLabelRects(wr) {
  const out = [];
  for (const t of document.querySelectorAll('#sky-wrap svg text')) {
    const o = t.getBoundingClientRect();
    if (o.width && o.height) out.push({ left: o.left - wr.left, right: o.right - wr.left, top: o.top - wr.top, bottom: o.bottom - wr.top });
  }
  return out;
}
// Each line as wide as the arc and the labels let it at its height (InfraSky.lineRight); the list's own box clipped
// where it would cross the arc (its background, its scrollbar: InfraSky.arcClip) — out of the sky, as wide as its list
// again, unclipped. Written only when it changes.
function _skyFeedLines() {
  const rows = document.querySelectorAll('#feed-list .feed-entry'), wrap = document.getElementById('sky-wrap'), L = _skyLayout;
  const feed = document.getElementById('sky-feed');
  const on = _skyFull() && !!wrap && !!L && !!L.feed && Number.isFinite(L.feed.arc);
  const wr = on ? wrap.getBoundingClientRect() : null, keep = on ? _skyLabelRects(wr) : [];
  const z = (L && L.zoom) || 1;                    // SKY15: read in the box's px, written in the list's own (÷ z)
  rows.forEach(r => {
    let v = '';
    if (on) {
      const o = r.getBoundingClientRect(), line = { top: o.top - wr.top, bottom: o.bottom - wr.top, left: o.left - wr.left };
      const right = InfraSky.lineRight(L.c, L.feed.arc, line, keep);
      if (Number.isFinite(right)) v = Math.max(0, Math.floor((right - line.left) / z)) + 'px';
    }
    if (r.style.maxWidth !== v) r.style.maxWidth = v;
  });
  if (!feed) return;
  const f = on ? feed.getBoundingClientRect() : null;
  const clip = on ? InfraSky.arcClip({ x: L.c.x / z, y: L.c.y / z }, L.feed.arc / z,
    { left: (f.left - wr.left) / z, top: (f.top - wr.top) / z, width: f.width / z, height: f.height / z }) : '';
  if (clip !== _skyFeedClip) { feed.style.clipPath = clip; _skyFeedClip = clip; }
}
// At the next frame: the lists placed again (a line added: the feed's width may change), or its lines alone (scrolled).
// The relecture: the lists are placed before the drawing (the card keeps off them); at the first drawing, or the
// drawing of another « group by », its alignment and the labels its lines keep off are read again once it is drawn.
function _skyDrawn() {
  if (!_skyFull() || !_skyLayout) return;
  InfraSkyDraw.align(_skyLayout.align, _skyLayout.padY);
  _skyFeedLines();
}
function _skyFeedSoon(all) {
  _skyFeedAll = _skyFeedAll || all;
  cancelAnimationFrame(_skyFeedRaf);
  _skyFeedRaf = requestAnimationFrame(() => { const again = _skyFeedAll; _skyFeedAll = false; if (again) _skyLists(); else _skyFeedLines(); });
}
// The lists' rects in the sky's box: what the card and the bubble keep off.
function _skyListRects(w) {
  return ['sky-feed', 'sky-judge', 'sky-legend', 'sky-guard'].map(id => document.getElementById(id))
    .filter(e => e && e.offsetParent && e.offsetHeight)
    .map(e => { const o = e.getBoundingClientRect(); return { x: o.left - w.left, y: o.top - w.top, w: o.width, h: o.height }; });
}
// SKY25 (#2189): the lists over the sky, on the screen — nothing of the sky drawn under them (InfraSkyDraw cuts a name
// there, moves a sector's words off). The feed laid along the arc (SKY13) is clipped at it: inside, the sky shows.
function _skyKeepOff() {
  if (!_skyFull()) return [];
  return ['sky-feed', 'sky-judge', 'sky-legend', 'sky-guard'].map(id => document.getElementById(id))
    .filter(e => e && e.offsetParent && e.offsetHeight)
    .map(e => { const o = e.getBoundingClientRect();
      return { left: o.left, top: o.top, right: o.right, bottom: o.bottom, arc: e.id === 'sky-feed' && Number.isFinite(_skyLayout?.feed?.arc) }; });
}
function _skyPlaceAll() { _skyPlaceCard(); _skyPlaceBubble(); }

// ── The bubble (SKY6): a click on a line (To judge, the feed) or on a target opens it where the target is — its state,
// what waits on it with its buttons (the tile's own: _renderEscGroup, its guards), « open its card ▸ » to the card of
// SKY4. A satellite, a sun or a module opens its card at once. It opens by itself for an event that leaves a card to
// judge or to approve (InfraSky.BUBBLE_MS), never while something is pinned, kept while the pointer is on it.
let _skyCardFull = false, _skyPinWas = 'null', _skyAuto = null, _skyAutoT = 0, _skySeen = null;
let _skyBubbleLast = '', _skyBubbleGuard = '', _skyBubbleOf = null;
function _skyBubbleKey() {
  const f = InfraSkyDraw.pinned();
  if (f) return f.a && !_skyCardFull ? f.a : null;
  return _skyAuto && (Date.now() < _skyAuto.until || _skyAuto.held) ? _skyAuto.key : null;
}
function _skyBubbleHtml(r) {
  const t = ((_skyModelLast && _skyModelLast.tiles) || []).find(x => x.key === r.key), s = (t && t.s) || {};
  const state = s.p === 'both' ? ['ISOLATED · BLOCKED', 'red'] : s.p === 'isolated' ? ['ISOLATED', 'red'] : s.p === 'blocked' ? ['BLOCKED', 'orange']
    : s.r === 'restoring' ? ['RESTORING', 'green'] : null;
  const mine = ((_skyCtx && _skyCtx.vmEscs) || []).filter(e => _onTile(e, r));
  // JUG6 (Jonathan 29/11): the tile's cards to judge — an acknowledged one too — counted, one way to them: its VM's
  // window, on the first; never verdicts of the bubble's own (one card, drawn one way, judge_card.js).
  const judge = (_toJudge || []).filter(c => _onTile(c, r));
  const judgeLink = judge.length ? `<button type="button" class="sky-bubble-judge-link" ${_on('click', 'showEscModal', r.key, judge[0].id)}>⚖ ${Number(judge.length)} to judge · details ▸</button>` : '';
  // SKY16 (#1854): a watched tile's health, its table named — never « nothing waits here » over silent logs.
  const h = _tileHealth(r), ill = h && h.state !== 'ok' ? h : null;
  const health = ill ? `<div class="sky-bubble-health t-${ill.state === 'error' ? 'red' : 'yellow'}">${ill.state === 'error' ? '✗' : '⚠'} ${_attr(ill.said)}</div>` : '';
  return `<div class="sky-bubble-head"><span class="sky-bubble-name">${_attr(r.label || r.vm_name || r.key)}</span>`
    + `<button type="button" class="sky-bubble-open" ${_on('click', 'skyOpenCard')}>open its card ▸</button>`
    + `<button type="button" class="sky-card-x" ${_on('click', 'skyBubbleClose')} title="Close (Esc)" aria-label="Close the bubble">✕</button></div>`
    + (state ? `<div class="sky-bubble-state t-${state[1]}">${state[0]}</div>` : '')
    + health
    + (mine.length ? `<div class="sky-bubble-cards">${_groupEscs(mine).map(g => _renderEscGroup(g, r)).join('')}</div>` : '')
    + judgeLink
    + (mine.length || judgeLink || health ? '' : '<div class="sky-bubble-calm">nothing waits here</div>');
}
function _skyBubble() {
  const el = document.getElementById('sky-bubble');
  if (!el || typeof InfraSkyDraw === 'undefined') return;
  const key = _skyFull() ? _skyBubbleKey() : null, r = key ? _tiles.get(key) : null;
  if (!r) {
    if (!el.hidden) {
      const inside = el.contains(document.activeElement), was = _skyBubbleOf;
      el.hidden = true; el.replaceChildren(); el.dataset.auto = '';
      if (inside && was) InfraSkyDraw.focusOn({ a: was });       // closed from within: the focus back on what it was on
    }
    _skyBubbleLast = _skyBubbleGuard = ''; _skyBubbleOf = null;
    return;
  }
  const html = _skyBubbleHtml(r), oor = _isOor(r), guard = JSON.stringify([!!_writesBlocked(), oor]), sig = html + '\u0000' + guard;
  const a = document.activeElement, inField = a && el.contains(a) && /^(SELECT|INPUT|TEXTAREA)$/.test(a.tagName);
  if (sig !== _skyBubbleLast || !el.childElementCount) {
    if (!(inField && guard === _skyBubbleGuard)) {
      const was = a && el.contains(a) ? _skyFocusSig(a) : '';
      el.innerHTML = html;
      if (oor) _dropWrites(el);                                    // out of reach, nothing written (GRP1)
      _applyReadOnlyGuards(el);
      _skyBubbleLast = sig; _skyBubbleGuard = guard;
      if (was) [...el.querySelectorAll('button, select, input, [tabindex]')].find(e => _skyFocusSig(e) === was)?.focus({ preventScroll: true });
    }
  }
  _skyBubbleOf = key;
  if (el.dataset.key !== key) el.dataset.key = key;               // nothing written at rest, an attribute neither
  const auto = InfraSkyDraw.pinned() ? '' : '1';
  if (el.dataset.auto !== auto) el.dataset.auto = auto;
  if (el.hidden) el.hidden = false;
  _skyPlaceBubble();
}
function _skyPlaceBubble() {
  const el = document.getElementById('sky-bubble'), wrap = document.getElementById('sky-wrap');
  if (!el || el.hidden || !wrap || typeof InfraSkyDraw === 'undefined') return;
  const key = el.dataset.key, t = InfraSkyDraw.rectOf({ a: key });
  if (!t) return;
  const sys = InfraSkyDraw.systemOf ? InfraSkyDraw.systemOf(key) : null, u = sys ? InfraSkyDraw.rectOf({ s: sys }) : null;
  const L0 = Math.min(t.left, u ? u.left : t.left), T0 = Math.min(t.top, u ? u.top : t.top);
  const R0 = Math.max(t.right, u ? u.right : t.right), B0 = Math.max(t.bottom, u ? u.bottom : t.bottom);
  const w = wrap.getBoundingClientRect(), c = InfraSkyDraw.centre(), lists = _skyListRects(w);
  // As tall as its content wants, at most 60 % of the sky — shorter where the room beside its target is, its content
  // scrolling (InfraSky.bubbleAt), in every arrangement: never over a list (the relecture, twice: over the legend in a
  // tall window, then over To judge and the feed in the corners once it carried its verdicts).
  const want = Math.max(120, Math.min(Math.round(w.height * 0.6), (el.scrollHeight || el.offsetHeight) + 2));
  const at = InfraSky.bubbleAt({ w: w.width, h: w.height }, { x: L0 - w.left, y: T0 - w.top, w: R0 - L0, h: B0 - T0 },
                               { w: el.offsetWidth, h: want }, { x: c.x - w.left, y: c.y - w.top, r: c.r }, lists);   // SKY11: off the disc
  // Opened by itself, with no room off the lists: none — the line of the feed says it.
  if (!at.clear && el.dataset.auto) { _skyAuto = null; el.hidden = true; el.replaceChildren(); el.dataset.auto = ''; _skyBubbleLast = _skyBubbleGuard = ''; return; }
  const most = at.h + 'px';
  if (el.style.maxHeight !== most) el.style.maxHeight = most;
  if (el.style.left !== at.left + 'px') el.style.left = at.left + 'px';
  if (el.style.top !== at.top + 'px') el.style.top = at.top + 'px';
}
// A card that came to judge or to approve: its bubble, by itself — news only once, and only within its minute (the
// cards a page finds when it loads are no news, whenever they arrive); nothing while something is pinned.
function _skyNew(e, now) {
  const t = Date.parse(e.created_at || e.first_seen || e.timestamp || '');
  return Number.isFinite(t) && now - t < InfraSky.BUBBLE_MS;
}
function _skyAsks(ctx) {
  // The server's clock, its cards' own (the relecture: the browser's may be minutes away); the first state read, its
  // cards seen — what a page finds when it loads is no news, however young.
  const now = Date.parse((_state && _state.now) || '') || Date.now();
  const asks = ((ctx && ctx.vmEscs) || []).filter(e => !e.verdict && (_isHeld(e) || _toJudge.some(c => c.id === e.id)));
  if (_skySeen === null) { if (_state && _state.now) _skySeen = new Set(asks.map(e => e.id)); return; }
  const seen = _skySeen, fresh = asks.filter(e => !seen.has(e.id) && _skyNew(e, now));
  asks.forEach(e => seen.add(e.id));
  // Nothing while something is pinned, nor under a window open (a card's, a confirmation).
  if (!fresh.length || !_skyFull() || InfraSkyDraw.pinned() || document.getElementById('modal')?.classList.contains('open')) return;
  const e = fresh[fresh.length - 1], r = [..._tiles.values()].find(t => _onTile(e, t));
  if (!r) return;
  _skyAuto = { key: r.key, until: Date.now() + InfraSky.BUBBLE_MS, held: false };
  clearTimeout(_skyAutoT); _skyAutoT = setTimeout(_skyAutoEnd, InfraSky.BUBBLE_MS + 50);
}
function _skyAutoEnd() {
  if (!_skyAuto) return;
  if (_skyAuto.held || Date.now() < _skyAuto.until) { _skyAutoT = setTimeout(_skyAutoEnd, 1000); return; }
  _skyAuto = null; _skyBubble();
}
function _skyBubbleListen(el) {
  if (!el || el.dataset.listened) return;
  el.dataset.listened = '1';
  el.addEventListener('mouseenter', () => { if (_skyAuto) _skyAuto.held = true; });
  el.addEventListener('mouseleave', () => { if (_skyAuto) { _skyAuto.held = false; _skyAuto.until = Math.max(_skyAuto.until, Date.now() + 4000); } });
  // A bubble opened by itself, clicked (not one of its buttons): pinned, as a click on its target.
  el.addEventListener('click', ev => {
    if (!_skyAuto || InfraSkyDraw.pinned() || (ev.target.closest && ev.target.closest('button, a, input, select'))) return;
    const key = _skyAuto.key; _skyAuto = null; InfraSkyDraw.pinTo({ a: key });
  });
}
function _skyBubbleEscape(ev) {
  if (ev.key !== 'Escape' || !_skyAuto || (typeof InfraSkyDraw !== 'undefined' && InfraSkyDraw.pinned())) return;
  _skyAuto = null; _skyBubble();
}
// A line of To judge or of the feed: its tile, as the page knows it.
function _tileOfCard(id) {
  const e = _escById[id] || _toJudge.find(c => c.id === id);
  return e ? [..._tiles.values()].find(r => _onTile(e, r)) || null : null;
}
function _tileOfVm(vm) {
  const n = String(vm || '').toLowerCase();
  return n ? [..._tiles.values()].find(r => String(r.vm_name || '').toLowerCase() === n) || null : null;
}
// SKY3 (#1246; Jonathan 26/11, on Imladris): what is pinned in the 360° lets go on a click elsewhere — outside the sky
// and its panel, a window aside — or on Escape, unless a window is open (its Escape is its own). Read on the event's
// path, as it was dispatched: a button of the panel redrawn by its own click is still the panel's.
function _skyClickAway(ev) {
  if (typeof InfraSkyDraw === 'undefined' || !InfraSkyDraw.pinned()) return;
  const path = typeof ev.composedPath === 'function' ? ev.composedPath() : [];
  if (path.some(n => n && (n.id === 'sky-wrap' || n.id === 'modal' || n.id === 'cap-popover'))) return;   // SKY4: a mode's capabilities too
  InfraSkyDraw.unpin();
}
function _skyEscape(ev) {
  if (ev.key !== 'Escape' || typeof InfraSkyDraw === 'undefined' || !InfraSkyDraw.pinned()) return;
  if (document.getElementById('modal')?.classList.contains('open')) return;
  // SKY4: a mode's capabilities open, its Escape is its own; in a field of the card, the field's (a note typed).
  if (document.getElementById('cap-popover')?.style.display === 'block') return;
  const t = ev.target;
  if (t && typeof t.closest === 'function' && t.closest('#sky-panel') && /^(SELECT|INPUT|TEXTAREA)$/.test(t.tagName || '')) return;
  InfraSkyDraw.unpin();
}
// The whole document listens: a click or a key anywhere on the page (SKY4: one place, run by the suite).
function _skyListen(doc) {
  doc.addEventListener('click', _skyClickAway);
  doc.addEventListener('keydown', _skyEscape);
  doc.addEventListener('keydown', _skyBubbleEscape);       // SKY6: a bubble opened by itself
}
_skyListen(document);
// SKY6: a window resized, the lists placed again; the phone's width crossed, the infra drawn again — the column's
// nodes back in it for a phone, in the sky for a desktop.
let _skyResizeRaf = 0;
// SKY23: the details window open, its zoom taken again after the lists' — out of the full sky too (1 there).
window.addEventListener('resize', () => {
  cancelAnimationFrame(_skyResizeRaf);
  _skyResizeRaf = requestAnimationFrame(() => { if (_skyFull()) { _skyLists(); _skyPlaceAll(); } _detailsRezoom(); });
});
if (window.matchMedia) {
  const mq = window.matchMedia('(max-width: 759px)'), again = () => renderInfra();
  if (mq.addEventListener) mq.addEventListener('change', again); else if (mq.addListener) mq.addListener(again);
}
// The panel: what the focus is on — the tile itself, a system, a satellite, a module; at rest, the modules. Written
// again only when what it says changed — its text, or its guards: the read-only one, and its tile out of reach —;
// while the operator is in one of its fields (a select open, a note typed), only when a guard changed. A button's
// focus (in its own tile) and the panel's scroll, and the NSG list's, given back.
let _skyPanelLast = '', _skyGuardLast = '';
function _skyFocusSig(e) {
  return [e.tagName, e.getAttribute('data-on-click') || e.getAttribute('data-on-change') || '',
          e.getAttribute('data-click-args') || e.getAttribute('data-change-args') || '', e.id || '',
          (e.closest && e.closest('[id^="asset-"]')?.id) || ''].join('|');
}
function _skyPanel() {
  const box = document.getElementById('sky-panel');
  if (!box || !_skyModelLast) return;
  // SKY4: the card is the pin's — a hover only lights. Nothing pinned: closed, nothing written; closed from within (its
  // ✕, Escape), the keyboard's focus back on what was pinned (its relecture).
  const f = InfraSkyDraw.pinned();
  // SKY6: a new pin opens its bubble first (a tile, in the sky); « open its card ▸ » the card.
  const pinSig = JSON.stringify(f || null);
  if (pinSig !== _skyPinWas) { _skyPinWas = pinSig; _skyCardFull = false; if (f) _skyAuto = null; }
  _skyBubble();
  if (!f || (f.a && _skyFull() && !_skyCardFull)) {
    if (!box.hidden) {
      const inside = box.contains(document.activeElement), was = _skyCardOf;
      box.hidden = true; box.replaceChildren();
      _sheetShow(box, false);
      if (inside && was) InfraSkyDraw.focusOn(was);
    }
    _skyPanelLast = _skyGuardLast = ''; _skyCardOf = null;
    return;
  }
  const opening = box.hidden || JSON.stringify(_skyCardOf) !== JSON.stringify(f);   // a new pin decides its place again
  _skyCardOf = f;
  // SKY5: a head — the phone's handle, the name, its ✕ — and a body that scrolls (on a phone, inside the sheet).
  const html = `<div class="sky-card-head"><span class="sky-handle" aria-hidden="true"></span><span class="sky-card-name">${_attr(_skyCardName(f, _skyModelLast))}</span>${_SKY_CARD_X}</div>`
    + `<div class="sky-card-body">${_skyPanelHtml(f, _skyModelLast)}</div>`, a = document.activeElement;
  const pinned = f && f.a ? _tiles.get(f.a) : null;
  if (box.classList) box.classList.toggle('is-tile', !!pinned);         // SKY10: the tile is the card
  // Whether writes are blocked, not why: a queue gone stale says its age, new at each refresh (its words stay
  // current through _applyReadOnlyGuards at each render).
  const guard = JSON.stringify([!!_writesBlocked(), !!(pinned && _isOor(pinned))]);
  const sig = html + '\u0000' + guard;
  if (sig === _skyPanelLast && box.childElementCount) return;                  // unchanged: nothing rewritten
  const inField = a && box.contains(a) && /^(SELECT|INPUT|TEXTAREA)$/.test(a.tagName);
  if (inField && guard === _skyGuardLast) return;                               // the operator is in a field
  const was = a && box.contains(a) ? _skyFocusSig(a) : '', top = box.scrollTop, bodyTop = (box.querySelector('.sky-card-body') || {}).scrollTop || 0;
  const nsgTop = (box.querySelector('#nsg-scroll') || {}).scrollTop || 0;
  _skyPanelLast = sig; _skyGuardLast = guard;
  box.innerHTML = html;
  box.querySelectorAll('.node-asset.oor').forEach(_dropWrites);   // out of reach, nothing written
  _applyReadOnlyGuards(box);
  box.hidden = false;
  box.scrollTop = top;
  const body = box.querySelector('.sky-card-body'); if (body && bodyTop) body.scrollTop = bodyTop;
  const nsg = box.querySelector('#nsg-scroll'); if (nsg && nsgTop) nsg.scrollTop = nsgTop;
  if (was) [...box.querySelectorAll('button, select, input, [tabindex]')].find(e => _skyFocusSig(e) === was)?.focus({ preventScroll: true });
  _skyPlaceCard(opening);
  if (opening && _isPhone()) { _sheetShow(box, true); box.querySelector('.sky-card-x')?.focus({ preventScroll: true }); }
}
// SKY5: what the card is of, in its head — the tile, the system, the satellite, the module.
function _skyCardName(f, m) {
  if (f.a) { const r = _tiles.get(f.a); return (r && (r.label || r.vm_name)) || f.a; }
  if (f.s) { const l = (m.lanes || []).find(x => 'sys:' + x.key === f.s); return l ? l.label : 'the system'; }
  if (f.b) {
    if (f.b.startsWith('more:')) return `${f.b.slice(5).split('|').length} more`;
    const b = ['d', 'p', 'r'].flatMap(k => m.backends[k] || []).find(x => x.id === f.b);
    return b ? b.name : f.b;
  }
  return { d: 'DETECT', p: 'PROTECT', r: 'RECOVER' }[f.m] || 'Glorfindel';
}
// SKY5 (#1257; Jonathan 27/11, on the mockup): on a phone, the card is a sheet that rises from the bottom — to half the
// screen, then nearly all of it (InfraSky.SHEET_RESTS). Its height is what is seen of it, so that its content scrolls
// to its very end (Jonathan, on the mockup: a taller sheet pushed down left its last lines under the screen). Its head
// is dragged: down past a third, or a quick swipe, closed; up, the next rest. A tap on the dimmed sky closes it.
// Its height in dvh, never in px (the relecture): what is seen of the screen as it is now — a screen that grows shorter
// or turns keeps the sheet within it, its ✕ in reach.
let _sheetH = 0, _sheetMq = false;
const _sheetLen = f => (f * 100).toFixed(1) + 'dvh';
function _sheetShow(box, on) {
  const scrim = document.getElementById('sky-scrim');
  if (scrim && scrim.hidden === on) scrim.hidden = !on;
  if (!on) { _sheetH = 0; box.classList.remove('anim'); if (box.style.height) box.style.height = ''; return; }
  _sheetH = InfraSky.SHEET_RESTS[0];
  box.classList.remove('anim'); box.style.height = '0px'; void box.offsetHeight;   // from the bottom edge
  box.classList.add('anim'); box.style.height = _sheetLen(_sheetH);
}
function _sheetListen(box) {
  // The width of a phone crossed (a phone turned, a window narrowed): the card placed again at once — a sheet's height
  // let go, its rest taken from what it shows —, never at the next render (the second relecture). Listened once.
  if (!_sheetMq && window.matchMedia) {
    const mq = window.matchMedia('(max-width: 759px)'), again = () => _skyPlaceCard();
    _sheetMq = true;
    if (mq.addEventListener) mq.addEventListener('change', again); else if (mq.addListener) mq.addListener(again);
  }
  if (!box || box.dataset.sheet) return;
  box.dataset.sheet = '1';
  let drag = null;
  box.addEventListener('pointerdown', ev => {
    if (!_isPhone() || box.hidden || !_sheetH) return;
    const head = ev.target && ev.target.closest ? ev.target.closest('.sky-card-head') : null;
    if (!head || ev.target.closest('button')) return;
    drag = { y: ev.clientY, frac: _sheetH, now: _sheetH, lastY: ev.clientY, t: ev.timeStamp, speed: 0 };
    if (head.setPointerCapture) head.setPointerCapture(ev.pointerId);
    box.classList.remove('anim');
  });
  box.addEventListener('pointermove', ev => {
    if (!drag) return;
    drag.speed = (ev.clientY - drag.lastY) / Math.max(1, ev.timeStamp - drag.t); drag.lastY = ev.clientY; drag.t = ev.timeStamp;
    const top = InfraSky.SHEET_RESTS[InfraSky.SHEET_RESTS.length - 1];
    drag.now = Math.max(0.05, Math.min(top, drag.frac - (ev.clientY - drag.y) / window.innerHeight));
    box.style.height = _sheetLen(drag.now);
  });
  const up = () => {
    if (!drag) return;
    const d = drag; drag = null;
    const rest = InfraSky.sheetRest(d.now, d.speed, InfraSky.SHEET_RESTS);
    box.classList.add('anim');
    if (!rest) { InfraSkyDraw.unpin(); return; }
    _sheetH = rest; box.style.height = _sheetLen(rest);
  };
  box.addEventListener('pointerup', up);
  box.addEventListener('pointercancel', up);
}
let _skyCardOf = null;                 // what the open card is of: the focus given back to it when it closes
// SKY4: the card's ✕, as Escape.
const _SKY_CARD_X = `<button type="button" class="sky-card-x" ${_on('click', 'skyUnpin')} title="Close (Esc)" aria-label="Close the card">✕</button>`;
// SKY4: the card beside what was clicked, away from the centre, never over Glorfindel nor over what was clicked when it
// can be helped (InfraSky.placeCard); on a phone, under the circle (its CSS). Again when the bodies move.
let _skyDock = { w: -1, docked: false };   // where the card was last decided: the frame's width, under the circle or not
function _skyPlaceCard(reveal) {
  const box = document.getElementById('sky-panel'), wrap = document.getElementById('sky-wrap');
  if (!box || !wrap || box.hidden || typeof InfraSkyDraw === 'undefined') return;
  // SKY5: a phone's sheet is dragged from what it shows — half the screen when it becomes one (its CSS), whatever it was
  // before (the relecture: left at 92 %, a drag of 10 px jumped back there).
  if (_isPhone()) { box.style.left = box.style.top = ''; if (!_sheetH) _sheetH = InfraSky.SHEET_RESTS[0]; return; }
  if (box.style.height) box.style.height = '';                  // SKY5: a sheet's height, left by a phone's width
  _sheetH = 0;
  const f = InfraSkyDraw.pinned();
  if (!f) return;
  // Decided when it opens (a new pin too) and when the frame's width changes; under the circle meanwhile, it stays.
  // Measured floating, never at the frame's width (`.docked` is width: auto — measured so, it never floated again:
  // the second relecture of SKY4); its class written only when it changes (nothing rewritten at rest).
  const width = Math.round(wrap.getBoundingClientRect().width), decide = reveal || width !== _skyDock.w;
  if (!decide && _skyDock.docked) return;
  if (box.classList.contains('docked')) box.classList.remove('docked');
  // The frame read after: under the circle, the card made it taller (the third relecture).
  const w = wrap.getBoundingClientRect(), c = InfraSkyDraw.centre(), t = InfraSkyDraw.rectOf(f);
  if (!t) return;
  // Held within what is seen of the frame: the window, and the column that scrolls (#topo-graph: its top under the
  // column's header) — the relecture: the window alone let the card's ✕ pass under the header.
  const col = document.getElementById('topo-graph'), sr = col ? col.getBoundingClientRect() : null;
  const y0 = Math.max(0, sr ? sr.top : 0) - w.top, y1 = Math.min(window.innerHeight, sr ? sr.bottom : window.innerHeight) - w.top;
  // Nowhere off Glorfindel (a narrow frame, a small estate's larger centre): under the circle, as on a phone
  // (`.docked`), brought into view when it opens.
  const full = _skyFull(), avoid = full ? _skyListRects(w) : null;
  // A tall window (the lists under the circle): the card held above them — never laid over the feed (the relecture).
  const under = full && wrap.dataset.arr === 'below' && avoid && avoid.length ? Math.min(...avoid.filter(o => o.y > w.height / 2).map(o => o.y), y1) : y1;
  const frame = { w: w.width, h: w.height }, target = { x: t.left - w.left, y: t.top - w.top, w: t.width, h: t.height }, card = { w: box.offsetWidth, h: box.offsetHeight };
  // SKY6: in the sky, never under the circle — the sky fills the window: over the disc's edge, then, off the lists.
  const band = { y0, y1: under };
  const p = InfraSky.placeCard(frame, target, card, { x: c.x - w.left, y: c.y - w.top, r: c.r }, band, avoid)
    || (full ? InfraSky.placeCard(frame, target, card, { x: c.x - w.left, y: c.y - w.top, r: 0 }, band, avoid) : null);
  _skyDock = { w: width, docked: !p };
  box.classList.toggle('docked', !p);
  if (!p) {
    box.style.left = box.style.top = '';
    if (reveal) box.scrollIntoView({ block: 'nearest' });
    return;
  }
  box.style.left = p.left + 'px'; box.style.top = p.top + 'px';
}
function _skyPanelHtml(f, m) {
  const head = s => `<div class="sky-panel-h">${_attr(s)}</div>`;
  const chips = list => `<div class="sky-chips">${list.map(t => `<span class="sky-chip t-${_attr(InfraSky.TONE(t.s || {}))}">${_attr(t.name)}</span>`).join('')}</div>`;
  if (f && f.a) {
    const r = _tiles.get(f.a);
    if (r) return _unfolded(r, _skyCtx);                       // SKY10: the tile is the card, no head of its own
  }
  if (f && f.s) {
    const l = (m.lanes || []).find(x => 'sys:' + x.key === f.s);
    if (l) {
      // SKY11 (the relecture): what the sun's line says — its resources, the group itself apart when it is the sun.
      const planets = l.tiles.filter(t => !t.own), self = InfraSky.selfOf(l, m.mode);
      const words = InfraSky.said(planets);
      if (self && InfraSky.said([self]).length) words.push('the group: ' + InfraSky.said([self]).join(' · '));
      return head('the system') + `<div class="sky-panel-name">${_attr(l.label)}</div>`
        + `<div class="sky-panel-dim">${Number(planets.length)} resource${planets.length > 1 ? 's' : ''} · ${_attr(words.join(' · ')) || 'all calm'}</div>` + chips(l.tiles);
    }
  }
  if (f && f.b) {
    const all = ['d', 'p', 'r'].flatMap(k => m.backends[k].map(b => ({ ...b, k })));
    const satIds = f.b.startsWith('more:') ? f.b.slice(5).split('|') : [f.b];      // a « +N »: the backends it holds
    const list = m.tiles.filter(t => satIds.some(id => [t.law, t.nsg, t.vault].includes(id)));
    const what = { d: 'a log source', p: 'an NSG', r: 'a vault' }[(all.find(b => b.id === satIds[0]) || {}).k] || 'a backend';
    const name = satIds.length > 1 ? `${Number(satIds.length)} more` : (all.find(b => b.id === satIds[0]) || {}).name || satIds[0];
    // SAT1: a vault whose inventory is not read says so, its error with it — never « 0 resource ».
    const unread = satIds.length === 1 && (all.find(b => b.id === satIds[0]) || {}).k === 'r' ? _vaultUnread() : '';
    const said = unread === 'read error' ? `its inventory could not be read — ${_attr(String((_backupItems && _backupItems.error) || '').slice(0, 120))}`
      : unread ? 'its inventory not read yet' : `${Number(list.length)} resource${list.length > 1 ? 's' : ''}`;
    return head(what) + `<div class="sky-panel-name">${_attr(name)}</div>`
      + `<div class="sky-panel-dim">${said}</div>` + chips(list);
  }
  if (f && f.m && Object.hasOwn(m.backends, f.m)) {
    const name = { d: 'DETECT', p: 'PROTECT', r: 'RECOVER' }[f.m];
    const rows = m.backends[f.m].map(b => {
      const n = m.tiles.filter(t => [t.law, t.nsg, t.vault].includes(b.id)).length;
      return `<div class="sky-panel-row"><span>${_attr(b.name)}</span><span>${Number(n)} resource${n > 1 ? 's' : ''}</span></div>`;
    }).join('');
    const mine = _glorfindelFaults().filter(x => x.mods.includes(f.m));        // GRD2: its fault first, what it is and how to fix it
    return head('the module') + `<div class="sky-panel-name">${_attr(name)}</div>` + mine.map(_faultBlock).join('')
      + (f.m === 'd' && mine.length ? _detectFacts(m) : '')
      + (rows || '<div class="sky-panel-dim">no backend</div>')
      + `<div class="topo-modules">${Object.hasOwn(_moduleBlocks, f.m) ? _moduleBlocks[f.m] : ''}</div>`;   // SKY4: its whole block
  }
  if (f && f.g === 1) {
    // GRD2: the centre's card — Glorfindel's faults, each; its heart's beat said as the heart says it.
    const h = Console.watchSaid(Console.watchStatus(), Date.now()), faults = _glorfindelFaults();
    // SKY16 (#1854; Jonathan 07/12, « le libellé et le cœur »): the watch's cards listed under its faults, each named,
    // and one way to them — counted apart, never in « to look at » (none of them is a fault of the drawing's centre).
    const cards = _watchCards(), names = _watchNameList(cards);
    return head('Glorfindel') + `<div class="sky-panel-name">GLORFINDEL</div>`
      + `<div class="sky-panel-dim">${_attr(h.text)} · ${faults.length ? `${Number(faults.length)} to look at` : 'nothing wrong with Glorfindel itself'}`
      + `${cards.length ? ` · the watch: ${Number(cards.length)} card${cards.length > 1 ? 's' : ''}` : ''}</div>`
      + faults.map(_faultBlock).join('')
      + (cards.length ? head("the watch's cards") + names.map(n => `<div class="sky-panel-row"><span>⚠ ${_attr(n)}</span></div>`).join('')
        + `<button type="button" class="action sky-panel-watch" ${_on('click', 'openWatchCards')}>the watch's cards ▸</button>` : '');
  }
  return head('Glorfindel') + _skyRest;
}

// A tile, by its sort: a cluster, an NSG or a tile of its own (Entra ID, the control plane, a group), a VM.
function _tileHtml(r, ctx) {
  return r.is_cluster ? _renderClusterNode(r)
    : (r.is_nsg || r.kind) ? _renderNsgNode(r, ctx.vmEscs)
    : _renderAssetNode(r, ctx.vmEscs, ctx.detEscs, ctx.restoreByVm);
}
// Out of reach: the buttons that write in Azure taken off its tile and its windows — never only disabled —, and
// the activation of a mode it cannot act in (_OOR_DROPS, by the read-only guard's list).
function _dropWrites(root) {
  root.querySelectorAll('button').forEach(b => { if (_OOR_DROPS.includes(b.getAttribute('data-on-click') || '')) b.remove(); });
}
let _cardVmNames    = new Set(); // lowercased vm_names of the cards actually shown — the
                                 // honest denominator for "unprotected" (deduped like the cards)

// TRID1 (#1203): a tile is its asset, never its name — two VMs of one name in two subscriptions make two tiles
// (before, the second folded into the first: one tile, its cards and its actions mixed). A tile's key (`key`)
// is the one the map files it under: its resource id, or, without one, the name it is filed by
// (`discovered:<name>`, `entra:identities`, `plane:control`, `group:<id>`). Two full ids say one asset without
// their case (Azure's); a full id and a bare name, by the name — as before.
function _fullId(s) { return /^\/subscriptions\//i.test(String(s || '')); }
// A tile's key, canonical: a full id in lower case — the same VM read with `RG-A` and `rg-a` (a state file, the
// discovery) one key, its place and its fold kept. Any other key as it is.
function _keyOf(rid) { return _fullId(rid) ? String(rid).toLowerCase() : String(rid || ''); }
function _sameAsset(r, rid, name) {
  if (_fullId(r.resource_id) && _fullId(rid)) return String(r.resource_id).toLowerCase() === String(rid).toLowerCase();
  return r.vm_name === name;
}
// The tile a card is shown on: its own tile (an identity, a group, the control plane), else its asset's.
function _cardTile(e) {
  const own = _ownTile(e);
  if (own) return _tiles.get(own) || null;
  const rid = String(e.resource_id || '');
  return [..._tiles.values()].find(t => !t.kind && _sameAsset(t, rid, rid.split('/').pop())) || null;
}


function toggleBackend(name) {
  if (_expandedBackends.has(name)) _expandedBackends.delete(name);
  else _expandedBackends.add(name);
  renderInfra();
}

function toggleAsset(vmName) {
  if (_expandedVms.has(vmName)) {
    _expandedVms.delete(vmName);
    _collapsedVms.add(vmName);
  } else {
    _expandedVms.add(vmName);
    _collapsedVms.delete(vmName);
  }
  renderInfra();
}

function _dot(color) {
  return `<span style="color:${color};font-size:10px">●</span>`;
}

// Cluster grouping key for an AKS node, from the explicit backend `parent` when present,
// else derived from the resource_id SHAPE (robust to a discovery that predates kind/parent).
// Two real-world shapes seen in the field:
//   - VMSS instance: .../virtualMachineScaleSets/<vmss>/virtualMachines/<n>  → parent VMSS id
//   - managed cluster: .../Microsoft.ContainerService/managedClusters/<name> → the cluster id
//     (AKS node heartbeats report the managedClusters id; all nodes share it = natural key)
// "" = not a cluster member. Single source of truth for folding nodes into one cluster card
// across discovered assets AND escalations (a posture_gap on a node must fold too).
// Glow the VM cards governed by a hovered NSG (PROTECT detail row → its `vms`).
function _glowNsgVms(idx, on) {
  (_nsgGlowCache[idx] || []).forEach(id => {
    [..._tiles.values()].filter(t => !t.kind && (t.key === id || _sameAsset(t, id, id.split('/').pop()))).forEach(t => {
      const el = document.getElementById(`asset-${t.key}`);
      if (el) el.classList.toggle('nsg-glow', on);
    });
  });
}

function _clusterKey(rid, parent) {
  if (parent) return parent;
  rid = rid || '';
  const vmss = rid.match(/^(.*\/virtualMachineScaleSets\/[^/]+)\/virtualMachines\//i);
  if (vmss) return vmss[1];
  if (/\/Microsoft\.ContainerService\/managedClusters\/[^/]+$/i.test(rid)) return rid;
  return '';
}



async function refreshActionsData() {
  const { resources = [] } = _state;
  const toFetch = resources
    .map(r => r.vm_name)
    .filter(vm => {
      const cached = _actionsCache[vm];
      return !cached || (Date.now() - cached.fetchedAt > 30000);
    });

  if (!toFetch.length) return;
  await Promise.all(toFetch.map(async vm => {
    try {
      const r = await fetch(`/api/actions/${_seg(vm)}?limit=15`);
      const d = await r.json();
      _actionsCache[vm] = { actions: d.actions || [], fetchedAt: Date.now() };
    } catch (e) {}
  }));
  renderInfra();
}

// The map's tiles, one per asset (TRID1, #1203): its configured resources, their states, the discovery, the
// cards, the watched tiles (first), what Glorfindel closed itself — a Map key → tile, each tile carrying its
// key. Taken out of renderInfra: the suite runs it as it is (tests/unit/test_console_tile_ids.py).
function _tileMap(knownResources, resources, discovered, vmEscs, handled) {
  const resourceMap = new Map();
  // Get-or-create the synthetic cluster card for a VMSS parent id. AKS nodes (VMSS
  // instances) fold into ONE cluster card per parent — see project_aks_display.
  const _getCluster = (parentId) => {
    let cl = resourceMap.get(_keyOf(parentId));
    if (!cl || !cl.is_cluster) {
      cl = { resource_id: parentId, vm_name: parentId.split('/').pop(),
             is_cluster: true, states: [], nodes: [], last_seen: null };
      resourceMap.set(_keyOf(parentId), cl);
    }
    return cl;
  };
  const _addClusterNode = (parentId, name, last_seen) => {
    const cl = _getCluster(parentId);
    // The managed-cluster resource itself is NOT one of its member nodes: an escalation
    // (e.g. a posture_gap) or a discovered entry keyed on the cluster id would otherwise
    // fold in as a phantom "<cluster> · no heartbeat" node (name === cluster short name).
    // Skip it as a node, but still let its last_seen refresh the cluster aggregate.
    if (name && name !== cl.vm_name && !cl.nodes.some(n => n.name === name))
      cl.nodes.push({ name, last_seen: last_seen || null });
    if (last_seen && (!cl.last_seen || last_seen > cl.last_seen)) cl.last_seen = last_seen;
  };
  knownResources.forEach(r => resourceMap.set(_keyOf(r.resource_id), { ...r, states: [] }));
  resources.forEach(r => {
    // A node with an ACTIVE state (isolated/blocked) keeps its own card — the incident +
    // its action buttons must stay visible, never hidden inside the cluster.
    // TRID1: by its canonical key — an isolated VM's state, read with another case, keeps its tile.
    if (resourceMap.has(_keyOf(r.resource_id))) resourceMap.get(_keyOf(r.resource_id)).states = r.states;
    else resourceMap.set(_keyOf(r.resource_id), r);
  });
  // Discovered assets — 1:1 cards for standalone VMs; VMSS instances (AKS nodes) FOLD
  // into a cluster card. Membership is decided by _clusterKey (resource_id SHAPE: VMSS
  // with the explicit `parent`/`kind` as a hint — robust to a discovery cache that
  // predates those fields (that mismatch was making a cluster flip to a lone node card).
  // Carry last_seen so a powered-off VM (retained up to 8h) shows grayed, not vanishes.
  discovered.forEach(d => {
    const parentId = _clusterKey(d.resource_id, d.parent);
    if (parentId) { _addClusterNode(parentId, d.name, d.last_seen); return; }
    const existing = [...resourceMap.values()].find(r => _sameAsset(r, d.resource_id, d.name));   // TRID1
    if (existing) {
      if (d.last_seen) existing.last_seen = d.last_seen;
      if (d.monitoring_backend) existing.monitoring_backend = d.monitoring_backend;
    } else {
      const key = d.resource_id || `discovered:${d.name}`;
      resourceMap.set(_keyOf(key), { resource_id: key, vm_name: d.name, states: [], last_seen: d.last_seen, monitoring_backend: d.monitoring_backend });
    }
  });
  vmEscs.forEach(e => {
    if (_isLocalState(e.resource_id)) return;
    if (_isWatchCard(e)) return;           // MBV1: on the GLORFINDEL node, never a tile without a name
    // AL1c: an identity card is on the identities' tile; a card about a group or the control
    // plane as a whole on a tile of its own — never a VM's, whatever its name.
    const own = _ownTile(e);
    if (own) {
      const t = _targetOf(e);
      if (!resourceMap.has(own))
        resourceMap.set(own, t.kind === 'identity'
          ? (own === _IDENTITY_TILE ? { resource_id: _IDENTITY_TILE, vm_name: own, label: 'Entra ID — identities', states: [], kind: 'identity' }
            : { resource_id: own, vm_name: own, label: 'Entra ID — ' + _dedicatedOf(e), states: [], kind: 'identity', backend: _dedicatedOf(e) })
          : { resource_id: e.resource_id, vm_name: own, states: [], kind: t.kind,
              label: t.kind === 'control_plane' ? 'the control plane' : (t.name || e.resource_id.split('/').pop()) });
      return;
    }
    // An escalation on an AKS node (e.g. a stale posture_gap) folds into its cluster —
    // it must not spawn a bare node card. Actionable node states come via `resources`.
    const parentId = _clusterKey(e.resource_id, '');
    if (parentId) { _addClusterNode(parentId, e.resource_id.split('/').pop(), null); return; }
    const vmName = e.resource_id.split('/').pop();
    const exists = [...resourceMap.values()].some(r => _sameAsset(r, e.resource_id, vmName));   // TRID1
    if (!exists)
      resourceMap.set(_keyOf(e.resource_id), {
        resource_id: e.resource_id,
        vm_name: vmName, states: [], is_nsg: _isNsgId(e.resource_id) });
  });
  // IDT1: Entra ID and the control plane always there while their rules run — not only with a card;
  // first in the row.
  for (const kind of Object.keys(_WATCHED)) {
    const w = _WATCHED[kind];
    if (!resourceMap.has(w.tile) && _isWatched(kind))
      resourceMap.set(w.tile, { resource_id: w.resource_id, vm_name: w.tile, label: w.label, states: [], kind });
  }
  const _watchedFirst = [...resourceMap.entries()].sort(([, a], [, b]) => Number(Object.hasOwn(_WATCHED, b.kind || '')) - Number(Object.hasOwn(_WATCHED, a.kind || '')));
  resourceMap.clear(); _watchedFirst.forEach(([key, r]) => resourceMap.set(key, r));
  // What Glorfindel closed itself in the last day keeps its tile, VM or NSG.
  (handled || []).forEach(h => {
    const name = (h.resource_id || '').split('/').pop();
    if (name && !_isLocalState(h.resource_id) && !_isIdentityId(h.resource_id) && !_clusterKey(h.resource_id, '') && ![...resourceMap.values()].some(r => _sameAsset(r, h.resource_id, name)))
      resourceMap.set(_keyOf(h.resource_id), { resource_id: h.resource_id, vm_name: name, states: [],
                                       is_nsg: _isNsgId(h.resource_id) });
  });
  resourceMap.forEach((r, key) => { r.key = key; });          // TRID1: the tile's key, its asset's
  return resourceMap;
}

function renderInfra() {
  if (_configMode) return;
  const list           = document.getElementById('incidents-list');
  // The scroll container (#topo-graph) and #topo-body outlive a refresh: only the content of #topo-body is
  // replaced, never an element of the shell. Replaced every 5 s with the rest, the container cut a scroll in
  // progress (wheel, momentum, the scrollbar held) and its position had to be put back by hand (TOPO1 #927).
  // Built once, again only if one of the two is missing — something else emptied the list (TOPO1b #949).
  // OCT1: the edges' layer (its svg) gone with the tiles' view.
  let graph = document.getElementById('topo-graph');
  let body  = graph && graph.querySelector('#topo-body');
  if (!graph || !list.contains(graph) || !body) {
    _skyFullOn(false);                                   // SKY6: the column's nodes out before the list is written over
    list.innerHTML = `<div class="topo-graph" id="topo-graph"><div class="topo-body" id="topo-body"></div></div>`;
    graph = document.getElementById('topo-graph');
    body  = document.getElementById('topo-body');
  }
  // The PROTECT NSG list's own inner scroll is inside #topo-body: recreated, put back.
  const _prevNsg = document.getElementById('nsg-scroll');
  const _savedNsgScroll = _prevNsg ? _prevNsg.scrollTop : 0;
  const rules          = _cfgData?.detection?.rules     || [];
  const detectBackends  = _cfgData?.monitoring_backends  || [];
  const recoverBackends = (_cfgData?.assets || []).filter(a => a.type === 'azure_backup_vault');
  const discovered     = _state?.discovered_assets      || [];
  const knownResources = _cfgData?.known_resources      || [];
  const { resources = [], escalations = [], restores = [] } = _state;

  _escById = {};
  escalations.forEach(e => { _escById[e.id] = e; });
  _rulesCache = rules.slice(); // refresh index cache each render
  _coverageCache = [];         // rebuilt by _nicNote() during this render
  _nsgGlowCache  = [];         // rebuilt by the PROTECT NSG list during this render
  const restoreByVm = {};
  restores.forEach(r => { restoreByVm[r.vm_name] = r; });

  const detEscs = escalations.filter(e => e.action === 'improve_detection');
  const vmEscs  = escalations.filter(e => e.action !== 'improve_detection');
  // SKY12: the cards To judge keeps that are no longer pending (acknowledged, no verdict yet): their tiles stay.
  const judged  = (_toJudge || []).filter(c => c.status && c.status !== 'pending' && !escalations.some(e => e.id === c.id));

  const resourceMap = _tileMap(knownResources, resources, discovered, vmEscs.concat(judged), _state.handled);
  _tiles = new Map([...resourceMap.values()].map(r => [r.key, r]));

  // Card name set (deduped exactly like the rendered cards) — RECOVER uses this as the
  // "unprotected" denominator so the count always matches what the operator sees on
  // screen (e.g. an AKS cluster = one card, not its N node heartbeats).
  _cardVmNames = new Set(
    [...resourceMap.values()].filter(r => !r.is_nsg && !r.kind && !_isOor(r))   // an NSG, a group, an identity, out of reach: no vault
      .map(r => (r.vm_name || '').toLowerCase()).filter(Boolean));

  // Auto-expand VMs with active incidents, unless user explicitly collapsed them
  // When incident clears, reset the collapsed preference so next incident re-expands
  [...resourceMap.values()].forEach(r => {
    const hasIncident = (r.states||[]).length > 0
      || vmEscs.some(e => _onTile(e, r));
    if (hasIncident && !_collapsedVms.has(r.key)) _expandedVms.add(r.key);
    if (!hasIncident) _collapsedVms.delete(r.key); // allow re-expand on next incident; don't force-collapse user-expanded clean cards
  });

  // GRP1: the selector rebuilt with the map — its button keeps the focus a keyboard gave it (TBL1: the view's
  // buttons and a row's too).
  // SKY5: given back without a scroll — Jonathan, on Imladris: the button of « table » kept the focus, and each refresh
  // scrolled the column back up to it (focus() scrolls an element into view).
  const _grpFocus = document.activeElement?.dataset?.grp;
  const _viewFocus = document.activeElement?.dataset?.view, _rowFocus = document.activeElement?.dataset?.row;
  const view = _infraView();
  _settleTable([...resourceMap.values()], { vmEscs, detEscs, restoreByVm, judged });   // TBL1: whatever the view
  if (view === 'sky') {                                // SKY1: the map at 360°, its SVG kept from one render to the next
    _renderSky(body, resourceMap, { vmEscs, detEscs, restoreByVm, judged }, _renderModules(rules, detectBackends, recoverBackends, resources));
    if (_savedNsgScroll) { const n = document.getElementById('nsg-scroll'); if (n) n.scrollTop = _savedNsgScroll; }   // its NSG list, as before
    if (_grpFocus) [...body.querySelectorAll('[data-grp]')].find(b => b.dataset.grp === _grpFocus)?.focus({ preventScroll: true });
    if (_viewFocus) [...body.querySelectorAll('[data-view]')].find(b => b.dataset.view === _viewFocus)?.focus({ preventScroll: true });
    body.querySelectorAll('.node-asset.oor').forEach(_dropWrites);   // GRP1: out of reach, nothing written (its panel)
    _applyReadOnlyGuards(list);
    return;
  }
  // OCT1 (#1240): else the table — the map's other view, at every width. SKY6: the column's nodes back in it first
  // (written over, the sky's body would take them with it), « group by » back in the table's own bar.
  _skyFullOn(false); _infraTools('');
  body.innerHTML = `
      ${_groupBar(view)}
      <!-- Layer 1 — Agent -->
      <div class="topo-layer">
        ${_renderAgentNode(rules, detectBackends, recoverBackends, discovered)}
      </div>

      <div class="topo-spacer"></div>

      <!-- Layer 2 — Modules -->
      <div class="topo-layer">
        ${_renderModules(rules, detectBackends, recoverBackends, resources)}
      </div>

      <div class="topo-spacer"></div>

      ${_auditBand()}

      <!-- Layer 3 — Assets -->
      <div class="topo-assets as-table" id="topo-assets">
        ${_assetsHtml([...resourceMap.values()], { vmEscs, detEscs, restoreByVm, judged }, detectBackends.length > 0)}
      </div>


      ${_legend('table')}`;

  if (_savedNsgScroll) {
    const _newNsg = document.getElementById('nsg-scroll');
    if (_newNsg) _newNsg.scrollTop = _savedNsgScroll;
  }
  if (_grpFocus) [...body.querySelectorAll('[data-grp]')].find(b => b.dataset.grp === _grpFocus)?.focus({ preventScroll: true });
  if (_viewFocus) [...body.querySelectorAll('[data-view]')].find(b => b.dataset.view === _viewFocus)?.focus({ preventScroll: true });
  if (_rowFocus) [...body.querySelectorAll('[data-row]')].find(b => b.dataset.row === _rowFocus)?.focus({ preventScroll: true });
  list.querySelectorAll('.node-asset.oor').forEach(_dropWrites);   // GRP1: out of reach, nothing written
  _applyReadOnlyGuards(list);
}

// OCT1 (#1240): the map's layer of resources under the modules — the table, every tile a row, in the tiles' order;
// no tile: what is missing, said.
function _assetsHtml(tiles, ctx, hasBackends) {
  if (!tiles.length) {
    const msg = hasBackends
      ? 'No assets to show yet — powered-on VMs appear here once they emit a heartbeat'
      : 'No monitoring backends configured — add one in detection_rules.yaml';
    return `<div style="color:var(--dim);font-size:11px;padding:24px;text-align:center;width:100%">${msg}</div>`;
  }
  return _tableHtml(tiles, ctx);
}

// The readiness audit not read, said once above the cards (TOPO1b #949, Jonathan 19/11 on a
// mockup; « ip ? » on every card set aside). Before, the cards lost their checks and their
// addresses in silence, and only the dot of the GLORFINDEL node went red. The last good audit
// kept: the band says when it was read. The reason comes from the browser or the server: escaped.
function _auditBand() {
  if (_auditStale) {
    const when = _auditLastRun ? `cards show the read of ${_attr(fmtTime(_auditLastRun))}` : 'cards show the last read';
    return `<div class="topo-band" role="status">⚠ Readiness audit not read: ${_attr(_auditStale)} <span class="topo-band-dim">· ${when}</span></div>`;
  }
  if (_auditData?.error)
    return `<div class="topo-band" role="status">⚠ Readiness audit not read: ${_attr(_auditData.error)} <span class="topo-band-dim">· checks and addresses unknown on every card · next try within 5 min</span></div>`;
  return '';
}

function renderIncidents() { renderInfra(); }

// ── Agent node ─────────────────────────────────────────────────────────────────

function _renderAgentNode(rules, detectBackends, recoverBackends, discovered) {
  const moduleCount = Number(detectBackends.length) + Number(recoverBackends.length) + 1;
  // Parent node summarises its children: aggregate health of DETECT (rule polling)
  // and RECOVER (backup audit). Distinct from the watch's beat (the engine's heartbeat, said under it: HRT1) and
  // `live` (UI freshness) — three different questions, no redundancy.
  const ruleErr      = rules.some(r => r.last_error);
  const rulesPolling = rules.length && rules.every(r => r.last_poll && !r.last_error);
  const restoreByVm  = (_auditData?.audits || []).map(a =>
    (a.checks || []).filter(c => c.action === 'restore_from_backup'));
  const auditChecks  = restoreByVm.flat();
  // The audit failing to run is a module error. A VM without a usable backup is the
  // fleet's posture, not a Glorfindel breakdown: orange, said as posture (seventh review, P3).
  const auditErr    = !!_auditData?.error;
  const postureGaps = restoreByVm.filter(cs => cs.some(c => c.status === 'fail')).length;
  const degraded    = auditChecks.some(c => c.status === 'warn') || (rules.length && !rulesPolling);
  const health = (ruleErr || auditErr)                    ? 'err'
               : (postureGaps || degraded)                ? 'warn'
               : (rules.length || auditChecks.length)     ? 'ok'
               :                                            'idle';
  const warnTitle = [
    postureGaps ? `Posture: ${postureGaps} VM${postureGaps > 1 ? 's' : ''} without a usable backup — the fleet, not Glorfindel` : '',
    degraded    ? 'A module is degraded' : '',
  ].filter(Boolean).join(' · ');
  const [dotColor, dotTitle] =
      health === 'err'  ? ['var(--red)',    'A module is in error']
    : health === 'warn' ? ['var(--orange)', warnTitle]
    : health === 'ok'   ? ['var(--green)',  'All modules healthy']
    :                     ['var(--dim)',    'Awaiting data'];
  const dot = `<span style="color:${dotColor}" title="${dotTitle}">●</span>`;

  return `<div class="node-agent" id="node-agent">
    <div class="node-agent-header">
      <span class="node-agent-title">GLORFINDEL</span>
      ${dot}
    </div>
    <div class="node-agent-stats">
      <span>${moduleCount} modules</span>
    </div>
    ${_agentWatch()}
    ${(_auditStale || _backupStale) ? `<div class="node-agent-stats" style="color:var(--orange);font-size:9px" title="A readiness fetch timed out — showing last known data">⚠ data stale</div>` : ''}
    ${_watchBand()}
  </div>`;
}

// HRT1 (#1272; Jonathan 27/11): the watch's beat under GLORFINDEL in the table, as at the 360°'s heart — the header
// no longer says it. One reading (Console.watchSaid), the same second as every other place (Console.onWatch).
function _agentWatch() {
  const s = Console.watchSaid(Console.watchStatus(), Date.now());
  return `<div class="node-agent-stats node-agent-watch" title="The watch's heartbeat (~/.glorfindel/watch_heartbeat)"><span id="agent-watch" style="color:var(--${_attr(s.tone)})">● ${_attr(s.text)}</span></div>`;
}
function _agentWatchListen() { Console.onWatch(s => Console.paintWatch(document.getElementById('agent-watch'), s)); }
_agentWatchListen();

// ── The watch's own cards (MBV1, #1175; Jonathan 25/11, on a mockup) ─────────────────────────
// A card about no resource is the watch's: the model breaker's (`model_budget_tripped`, PRT2, written with
// `resource_id: ""`), or any other one to come. It was given a tile without a name, never drawn: nowhere
// on the page. Now on the GLORFINDEL node, a red band that opens them, each with its reason, its steps and
// its Ack; the header says the breaker's on every page (console.js). A card the page cannot place is
// never lost: whatever its type.
function _isWatchCard(e) { return !String((e && e.resource_id) || '').trim(); }
function _watchCards() { return (_state?.escalations || []).filter(_isWatchCard); }
// SKY12 (#1456; Jonathan 02/12, on a mockup): the band names the watch's cards, never only counts them — a count beside
// To judge read as one to compare with it, though none of them is ever to judge. Each by its title's head (« logs
// silent », « model breaker tripped »), the same ones once with ×N; a card without a title, by its type.
function _watchNameList(cards) {
  const names = cards.map(e => { const t = String(escTitle(e) || e.escalation_type || 'card').split(/ — | \(/)[0].trim();
                                 return t.charAt(0).toLowerCase() + t.slice(1); });
  return [...new Set(names)].map(n => { const k = names.filter(x => x === n).length; return k > 1 ? `${n} ×${k}` : n; });
}
function _watchNames(cards) { return _watchNameList(cards).join(' · '); }
// SEC-M (V-18): the cards' store refused by its reader (a pipe, a link, past its ceiling) — said on the node, never
// read as « no card ».
function _storeRefused() {
  const why = String(_state?.escalations_unreadable || '');
  return why ? `<div class="node-watch" id="cards-unreadable" title="The cards' store, refused by its reader"><span>⚠ <b>cards unreadable</b> · ${_attr(why)}</span></div>` : '';
}
function _watchBand() {
  const cards = _watchCards(), refused = _storeRefused();
  if (!cards.length) return refused;
  const breakers = cards.filter(e => e.escalation_type === 'model_budget_tripped').length;
  const others = cards.filter(e => e.escalation_type !== 'model_budget_tripped');
  const last = cards.map(e => e.last_seen || e.first_seen || '').sort().pop();
  const what = [breakers ? `MODEL BREAKER ×${Number(breakers)}` : '',
                others.length ? `the watch: ${_watchNames(others)}` : ''].filter(Boolean).join(' · ');
  // A button: a key opens it too (the page's dispatch reads no key).
  return refused + `<button type="button" class="node-watch" ${_on('click', 'openWatchCards')} title="Cards about the watch itself: open them">
      <span>${breakers ? '⚡' : '⚠'} <b>${_attr(what)}</b>${last ? ` · last ${_attr(Console.hms(last))} UTC` : ''}</span>
      <span class="node-watch-lnk">details ▸</span></button>`;
}
function openWatchCards() {
  const m = document.getElementById('modal');
  m.dataset.owner = 'watch-cards';
  document.getElementById('modal-cmd').style.display = 'none';
  document.getElementById('modal-cancel').style.display = 'none';
  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close';
  btn.className = 'action';
  btn.onclick = () => { closeModal(); document.getElementById('modal-cancel').style.display = ''; };
  _renderWatchCards();
  document.querySelector('.modal').classList.add('wide');
  m.classList.add('open');
}
function _watchCardsOpen() {
  const m = document.getElementById('modal');
  return !!m && m.classList.contains('open') && m.dataset.owner === 'watch-cards';
}
// Each card whole: its reason is never cut (a breaker's says what stops and until when), its steps listed.
function _renderWatchCards() {
  const cards = _watchCards();
  document.getElementById('modal-title').textContent = `The watch — ${cards.length} card${cards.length === 1 ? '' : 's'}`;
  const body = document.getElementById('modal-body');
  body.innerHTML = !cards.length ? '<div class="watch-none">No card of the watch is open.</div>'
    : cards.map(e => {
      const steps = Array.isArray(e.suggested_steps) ? e.suggested_steps.filter(x => typeof x === 'string' && x.trim()) : [];
      return `<div class="watch-card">
        <div class="watch-card-t">${e.escalation_type === 'model_budget_tripped' ? '⚡' : '⚠'} ${_attr(escTitle(e))}
          <span class="judge-ts">${e.first_seen ? _relTime(e.first_seen) : ''}</span></div>
        <div class="watch-card-why">${_attr(e.reason || '')}</div>
        ${steps.length ? `<ol class="watch-card-steps">${steps.map(x => `<li>${_attr(x)}</li>`).join('')}</ol>` : ''}
        <div><button class="action" ${_on('click', 'ackWatchCards', e.id)}>✓ Ack</button></div>
      </div>`;
    }).join('') + (cards.length > 1
      ? `<div class="watch-all"><button class="action" ${_on('click', 'ackWatchCards', cards.map(e => e.id).join(','))}>✓ Ack all ${Number(cards.length)}</button></div>` : '')
    + (cards.some(e => e.escalation_type === 'model_budget_tripped') ? `<div class="watch-note">${_BREAKER_ACK}</div>` : '');
}
// The relecture of MBV1: an Ack closes the card, never the breaker — never told otherwise (a constant).
const _BREAKER_ACK = 'An Ack closes the card, not the breaker: the model comes back at 00:00 UTC (a provider\'s limit: once a call is served).';
// The Ack of the watch's cards: each answer read, a refusal said — never told done.
async function ackWatchCards(idsCsv) {
  const wanted = String(idsCsv || '').split(',').filter(id => _watchCards().some(e => e.id === id));
  if (!wanted.length) { toast('Already closed'); await refreshState(); return; }
  let ok = 0; const refused = [], noted = [];
  for (const id of wanted) {
    try {
      const d = await _asked(`/api/action/ack/${_seg(id)}`);
      if (d.error) refused.push(String(d.error));
      else { ok++; if (d.receipt_note) noted.push(d); }
    } catch (e) { refused.push(String(e.message || e)); }
  }
  toast(refused.length ? `⚠ ${ok} of ${wanted.length} acknowledged — ${refused[0]}`
                       : _stateSaid(`✓ Acknowledged (${ok})`, noted[0]), refused.length || noted.length ? 8000 : 3000);
  await refreshState();               // the node's band, and the window, read again
}

// ── Module nodes ───────────────────────────────────────────────────────────────

function _renderModules(rules, detectBackends, recoverBackends, resources) {
  // DETECT
  // A rule renders one of two ways: bound + polling (live coverage) or enabled===false
  // (couldn't resolve a backend, doesn't poll — 90a0b09). Disabled rules are grayed
  // with an "⚠ unbound" badge and excluded from the backend health dot, so they never
  // read as live coverage. Orphaned disabled rules (matching no backend) get their own
  // node below — invisible would be a false sense of coverage.
  const _ruleRow = (r) => {
    const idx = _rulesCache.indexOf(r);
    if (r.enabled === false) {
      return `<div class="row rule-item" ${_on('click', 'showRuleByIdx', idx)}
        style="padding:3px 4px;font-size:10px;opacity:.55">
        <span style="color:var(--dim);font-size:9px">●</span>
        <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${_attr(r.name)}">${_attr(r.name)}</span>
        ${r.ttp ? `<span style="color:var(--dim);font-size:9px">${_attr(r.ttp)}</span>` : ''}
        <span style="color:var(--orange);font-size:9px;margin-left:auto">⚠ unbound</span>
        <span style="color:var(--dim);font-size:9px">▸</span>
      </div>`;
    }
    const dc  = r.last_error ? 'var(--red)' : r.last_poll ? 'var(--green)' : 'var(--dim)';
    const mt  = r.last_match ? `<span style="color:${_matchColor(r.last_match)};font-size:9px;margin-left:auto;flex-shrink:0">${_relTime(r.last_match)}</span>` : '';
    // ADM1: the administrators' expected sudo set aside — counted here, never silent.
    // COR1: of them, the root shells whose every SSH session came from an expected origin.
    const exOrigin = r.origin_count > 0 ? `, ${r.origin_count} root shell(s) from an expected origin (COR1, ${_originProofTxt(r)})` : '';
    const ex  = r.expected_count > 0 ? `<span style="color:var(--dim);font-size:9px;flex-shrink:0" title="${_attr(`${r.expected_count} expected sudo set aside, no card (ADM1)${exOrigin} — glorfindel report`)}">${_attr(r.expected_count)} expected</span>` : '';
    // SLF1 (#929): the watch's own writes in its return channel, set aside — counted, never silent.
    const own = r.own_channel_count > 0 ? `<span style="color:var(--dim);font-size:9px;flex-shrink:0" title="${_attr(_ownChannelTxt(r))}">${_attr(r.own_channel_count)} own</span>` : '';
    // SLF2 (#1010): Orodruin's writes in its exercise channel, set aside — counted, never silent; its
    // identity unset or no object id, said on the line.
    const oro = Number(r.exercise_channel_count) > 0 || r.exercise_channel_config
      ? `<span style="color:${r.exercise_channel_config ? 'var(--orange)' : 'var(--dim)'};font-size:9px;flex-shrink:0" title="${_attr(_exerciseChannelTxt(r))}">${r.exercise_channel_config ? '⚠ Orodruin id' : `${_attr(Number(r.exercise_channel_count))} Orodruin`}</span>`
      : '';
    // MID1 (#981): the certificates Azure puts on the managed identities it creates, set aside —
    // counted, never silent; an id that is no object id, said on the line.
    const msi = Number(r.msi_certificate_count) > 0 || r.msi_certificate_config === 'malformed'
      ? `<span style="color:${r.msi_certificate_config === 'malformed' ? 'var(--orange)' : 'var(--dim)'};font-size:9px;flex-shrink:0" title="${_attr(_msiCertificateTxt(r))}">${r.msi_certificate_config === 'malformed' ? '⚠ MSI id' : `${_attr(Number(r.msi_certificate_count))} MSI`}</span>`
      : '';
    // SEC2d (#1147): the detections from an expected origin set aside (network_zones.expected_origins) —
    // counted, never silent.
    const eo = Number(r.expected_origin_count) > 0
      ? `<span style="color:var(--dim);font-size:9px;flex-shrink:0" title="${_attr(`${Number(r.expected_origin_count)} detection(s) from an expected origin set aside, no card (network_zones.expected_origins, SEC2d)`)}">${_attr(Number(r.expected_origin_count))} expected</span>`
      : '';
    return `<div class="row rule-item" ${_on('click', 'showRuleByIdx', idx)}
      style="padding:3px 4px;font-size:10px">
      <span style="color:${dc};font-size:9px">●</span>
      <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${_attr(r.name)}">${_attr(r.name)}</span>
      ${r.ttp ? `<span style="color:var(--dim);font-size:9px">${_attr(r.ttp)}</span>` : ''}
      ${ex}
      ${own}
      ${msi}
      ${eo}
      ${oro}
      ${mt}
      <span style="color:var(--dim);font-size:9px">▸</span>
    </div>`;
  };
  const detectNodes = detectBackends.map(b => {
    const bRules   = rules.filter(r => r.monitoring_backend_name === b.name);
    const liveRules = bRules.filter(r => r.enabled !== false);
    const unboundN  = bRules.length - liveRules.length;
    const hasErr   = liveRules.some(r => r.last_error);
    const allPoll  = liveRules.length && liveRules.every(r => r.last_poll && !r.last_error);
    const lastMatch = liveRules.reduce((m, r) => r.last_match && r.last_match > (m||'') ? r.last_match : m, null);
    // Backend-level reachability (commit 8b099de): reachable===false means the LAW is
    // gone/IAM-revoked/wrong-GUID → detection is BLIND. Authoritative over rule status;
    // null falls back to the rules. Kills the "green DETECT while the LAW is dead" lie.
    const unreachable = b.reachable === false;
    const backendErr  = b.last_error || '';
    const dot = unreachable          ? `<span style="color:var(--red)" title="${_attr(backendErr || 'backend unreachable')}">●</span>`
              : b.reachable === true ? `<span style="color:var(--green)">●</span>`
              : hasErr               ? `<span style="color:var(--red)">●</span>`
              : allPoll              ? `<span style="color:var(--green)">●</span>`
              : `<span style="color:var(--dim)">●</span>`;
    const expandId  = `rules-${b.name.replace(/[^a-z0-9]/gi,'-')}`;
    const isExpanded = _expandedBackends.has(b.name);
    const ruleRows  = bRules.map(_ruleRow).join('');
    return `<div class="node-backend detect ${unreachable ? 'state-error' : ''}" id="nb-${_attr(b.name)}" style="cursor:pointer;max-width:320px"
      ${_on('click', 'toggleBackend', b.name)}>
      <div class="node-backend-name">${dot} ${_attr(b.name)}</div>
      <div class="node-backend-type">${_attr(b.type)}</div>
      <div class="node-backend-row" style="justify-content:space-between">
        <span>${liveRules.length} rule${liveRules.length>1?'s':''}${unboundN ? ` <span style="color:var(--orange)">· ${unboundN} unbound</span>` : ''}</span>
        ${lastMatch ? `<span style="color:${_matchColor(lastMatch)};font-size:9px">match ${_relTime(lastMatch)}</span>` : ''}
        <span style="color:var(--blue);font-size:9px">${isExpanded ? '▾' : '▸'}</span>
      </div>
      ${unreachable ? `<div class="node-backend-row" style="color:var(--red);font-size:9px" title="${_attr(backendErr)}">⚠ unreachable — detection blind</div>`
        : hasErr ? `<div class="node-backend-row" style="color:var(--red);font-size:9px">⚠ error</div>` : ''}
      ${isExpanded ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:6px">${ruleRows}</div>` : ''}
    </div>`;
  }).join('') || `<div style="color:var(--dim);font-size:10px">No monitoring backends</div>`;

  // Disabled rules bound to no known backend would otherwise vanish — surface them
  // in a dim "unbound rules" node so the gap is visible (no false coverage).
  const _backendNames = new Set(detectBackends.map(b => b.name));
  const orphanRules = rules.filter(r => r.enabled === false && !_backendNames.has(r.monitoring_backend_name));
  const orphanExpanded = _expandedBackends.has('__unbound__');
  const orphanNode = orphanRules.length
    ? `<div class="node-backend detect state-warn" id="nb-__unbound__" style="cursor:pointer;max-width:320px;opacity:.85"
        ${_on('click', 'toggleBackend', '__unbound__')}>
        <div class="node-backend-name"><span style="color:var(--orange)">●</span> unbound rules</div>
        <div class="node-backend-type">no backend resolved</div>
        <div class="node-backend-row" style="justify-content:space-between">
          <span style="color:var(--orange)">${orphanRules.length} rule${orphanRules.length>1?'s':''} not polling</span>
          <span style="color:var(--blue);font-size:9px">${orphanExpanded ? '▾' : '▸'}</span>
        </div>
        ${orphanExpanded ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:6px">${orphanRules.map(_ruleRow).join('')}</div>` : ''}
      </div>`
    : '';

  // PROTECT — capacité de réaction du provider (pas un backend configuré)
  const isIsolated  = resources.some(r => r.states?.some(s => s.type === 'isolated'));
  const isBlocked   = resources.some(r => r.states?.some(s => s.type === 'blocked'));
  const isolCount   = resources.filter(r => r.states?.some(s => s.type === 'isolated')).length;
  const blockCount  = resources.reduce((n, r) =>
    n + (r.states||[]).filter(s => s.type === 'blocked').length, 0);
  const protectDot  = isIsolated ? `<span style="color:var(--red)">●</span>`
                    : isBlocked  ? `<span style="color:var(--orange)">●</span>`
                    :              `<span style="color:var(--green)">●</span>`;
  // PROTECT = the NSG layer. Subnet NSGs + their subnet-wide blocks live here;
  // VM-scoped blocks stay on the VM cards. Expandable: compact = NSG/action counts,
  // expanded = the subnet NSG(s) with their blocks.
  const subnetGroups = new Map();   // nsg → [{ip, since, vm_name}]
  const nsgKeys = new Set();
  resources.forEach(r => (r.states || []).forEach(s => {
    if ((s.type === 'blocked' || s.type === 'isolated') && s.nsg) nsgKeys.add(s.nsg);
    if (s.type === 'blocked' && s.scoped === false) {
      const key = s.nsg || 'subnet';
      if (!subnetGroups.has(key)) subnetGroups.set(key, []);
      subnetGroups.get(key).push({ ip: s.ip, since: s.since, vm_name: r.vm_name, nsg: s.nsg || '' });
    }
  }));
  // Full NSG landscape. Prefer the real NSG inventory (/api/nsgs, list_nsgs) — it counts
  // EVERY NSG as a resource (incl. subnet NSGs shared with a NIC's own, AKS subnet NSGs,
  // off-VM NSGs) which the per-VM audit under-counts. Fall back to the audit/state NSG
  // keys when the inventory hasn't loaded.
  const nsgInv = (_nsgItems && Array.isArray(_nsgItems.nsgs)) ? _nsgItems.nsgs : null;
  (_auditData?.audits || []).forEach(a => (a.checks || []).forEach(c => {
    if (c.status !== 'ok') return;             // a failed check names no NSG (IPS2)
    if (c.data && c.data.nsg) nsgKeys.add(c.data.nsg);
    (c.data?.nsgs || []).forEach(x => x.nsg && nsgKeys.add(x.nsg));
  }));
  const actionCount    = blockCount + isolCount;
  const protectExpanded = _expandedBackends.has('__protect__');
  const nsgN           = nsgInv ? Number(nsgInv.length) : (nsgKeys.size || subnetGroups.size);
  const restrictedN    = nsgInv ? nsgInv.filter(n => n.restricted).length : actionCount;
  // "Monitored" = an NSG governs ≥1 VM that LAW sees (discovered_assets). An NSG that
  // governs ONLY out-of-LAW VMs is a blind spot — Glorfindel can't detect/act there.
  const _discRids = new Set((_state?.discovered_assets || []).map(d => (d.resource_id || '').toLowerCase()).filter(Boolean));
  const _nsgMon   = n => (n.vms || []).some(v => _discRids.has((v || '').toLowerCase()));
  const blindN    = nsgInv ? nsgInv.filter(n => (n.vms || []).length && !_nsgMon(n)).length : 0;
  const blindSuffix = blindN ? ` · <span style="color:var(--red)" title="NSG(s) governing only VMs not in Log Analytics — Glorfindel is blind there">${blindN} blind-spot</span>` : '';
  const protectSummary = nsgInv
    ? `${nsgN} NSG${nsgN > 1 ? 's' : ''} · ${restrictedN ? `${restrictedN} carrying a Glorfindel action` : 'no Glorfindel action'}${blindSuffix}${_nsgStale ? ' · stale' : ''}`
    : (nsgN
        ? `${nsgN} NSG · ${actionCount ? actionCount + ' action' + (actionCount > 1 ? 's' : '') : 'no restrictions'}`
        : (actionCount ? `${actionCount} action${actionCount > 1 ? 's' : ''}` : 'no restrictions'));
  // Expanded: the full NSG list (associations + governed VMs + which carry a Glorfindel
  // rule). Hovering a row glows the VM card(s) it governs. Then the subnet-wide blocks.
  // Alphabetical order; the list is capped in height and scrolls (22 NSGs would make the
  // card endless otherwise). blind/restricted chips flag what needs attention in place.
  const nsgListDetail = nsgInv
    ? (nsgInv.length
        ? `<div id="nsg-scroll" style="max-height:240px;overflow-y:auto">${nsgInv.slice().sort((a, b) => (a.nsg || '').localeCompare(b.nsg || '')).map(n => {
            const sub = Number((n.subnets || []).length), nic = Number((n.nics || []).length);
            const govVms = n.vms || [];
            const assoc = [sub ? `${sub} subnet${sub > 1 ? 's' : ''}` : '', nic ? `${nic} NIC${nic > 1 ? 's' : ''}` : '', govVms.length ? `${Number(govVms.length)} VM${govVms.length > 1 ? 's' : ''}` : '']
              .filter(Boolean).join(' · ') || 'unassociated';
            const blind = govVms.length && !_nsgMon(n);
            const glowNames = [];
            govVms.forEach(v => {
              glowNames.push(String(v || ''));                    // TRID1: by its id, never its name alone
              const ck = _clusterKey(v, ''); if (ck) glowNames.push(ck);
            });
            const gi = _nsgGlowCache.push(glowNames) - 1;
            // Two lines so the NSG NAME gets the full width (it's what matters): name +
            // chips on top, the associations/rules metadata dimmed underneath.
            return `<div style="padding:4px;cursor:default"
              ${_on('mouseenter', '_glowNsgVms', gi, true)} ${_on('mouseleave', '_glowNsgVms', gi, false)}>
              <div style="display:flex;align-items:center;gap:6px;font-size:10px">
                <span style="color:${n.restricted ? 'var(--orange)' : 'var(--dim)'};font-size:9px">●</span>
                <span style="flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600" title="${_attr(n.nsg)}">${_attr((n.nsg || '').split('/').pop())}</span>
                ${blind ? `<span style="color:var(--red);font-size:9px;flex-shrink:0" title="Governs only VMs not in Log Analytics — blind spot">⚠ blind</span>` : ''}
                ${n.quarantine
                  ? (n.restricted
                      ? `<span style="color:var(--orange);font-size:9px;flex-shrink:0" title="Glorfindel's quarantine NSG, attached: a VM is isolated">quarantine · active</span>`
                      : `<span style="color:var(--dim);font-size:9px;flex-shrink:0" title="Glorfindel's quarantine NSG, declared once and attached only to isolate a VM">quarantine · standby</span>`)
                  : n.restricted ? `<span style="color:var(--orange);font-size:9px;flex-shrink:0" title="Carries ${_attr(n.glorfindel_rules)} Glorfindel rule(s) — active isolation/block">restricted</span>` : ''}
              </div>
              <div style="color:var(--dim);font-size:9px;margin-left:15px">${assoc} · ${_attr(n.rules)} rule${n.rules > 1 ? 's' : ''}</div>
            </div>`;
          }).join('')}</div>`
        : `<div class="node-backend-row" style="color:var(--dim);font-size:9px">${_nsgItems.error ? 'NSG inventory error: ' + _attr(String(_nsgItems.error).slice(0, 80)) : 'No NSGs found'}</div>`)
    : '';
  const subnetDetail = [...subnetGroups.entries()].map(([nsg, ips]) => `
      <div style="margin-top:5px">
        <div style="font-size:9px;color:var(--orange);font-weight:600">🌐 ${_attr(nsg.split('/').pop())} · subnet-wide</div>
        ${ips.map(b => `
          <div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin-top:3px">
            <span class="badge blocked" style="font-size:9px;cursor:default">⚠ ${_attr(b.ip)} · ${age(b.since)}</span>
            <button class="action danger" ${_on('click', 'confirmUnblockIp', b.vm_name, b.ip, true, b.nsg)} style="font-size:9px;padding:1px 6px;margin-left:auto">↩️ Unblock</button>
          </div>`).join('')}
      </div>`).join('');
  const protectBody = protectExpanded
    ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:6px">
         ${nsgListDetail}
         ${subnetGroups.size ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:6px">${subnetDetail}</div>` : ''}
         ${!nsgInv && !subnetGroups.size ? '<div class="node-backend-row" style="color:var(--dim);font-size:9px">No subnet-wide blocks. VM-scoped blocks appear on each VM card.</div>' : ''}
       </div>`
    : '';
  const protectNode = `<div class="node-backend protect ${isIsolated ? 'state-error' : isBlocked ? 'state-warn' : ''}" id="module-protect"
      style="cursor:pointer" ${_on('click', 'toggleBackend', '__protect__')}>
    <div class="node-backend-name">${protectDot} network control</div>
    <div class="node-backend-type">cloud provider · NSG</div>
    <div class="node-backend-row" style="justify-content:space-between">
      <span style="color:${actionCount ? 'var(--orange)' : 'var(--green)'}">${protectSummary}</span>
      <span style="color:var(--blue);font-size:9px">${protectExpanded ? '▾' : '▸'}</span>
    </div>
    ${protectBody}
  </div>`;

  // RECOVER — sourced from the vault inventory (_backupItems), the RSV's protected
  // items, independent of VM discovery/power state. Expandable: compact = N protected
  // · oldest age; expanded = the list of items + last backup each.
  const recoverNodes = recoverBackends.map(b => {
    const inv   = _backupItems;                       // {vault, items, error} | null
    const invOk = inv && !inv.error && Array.isArray(inv.items);
    const items = invOk ? inv.items : [];
    const expanded = _expandedBackends.has(b.name);

    let pendingN = 0, oldest = 0, stoppedN = 0;
    items.forEach(it => {
      const st = (it.protection_state || '').toLowerCase();
      if (st.includes('stop') || st.includes('paus')) stoppedN++;
      if (it.latest_recovery_point == null) pendingN++;
      else if (typeof it.latest_age_h === 'number') oldest = Math.max(oldest, it.latest_age_h);
    });
    const worst = (inv && inv.error)        ? 'error'
                : (inv === null)            ? 'loading'
                : (items.length === 0)      ? 'empty'
                : (stoppedN || oldest > 48) ? 'warn'
                : (pendingN)                ? 'pending'
                :                             'ok';
    const [dotCol, sumCol] =
        worst === 'ok'                       ? ['var(--green)',  'var(--green)']
      : worst === 'warn' || worst === 'pending' ? ['var(--orange)', 'var(--orange)']
      : worst === 'error' || worst === 'empty' ? ['var(--red)',    'var(--red)']
      :                                        ['var(--dim)',    'var(--dim)'];
    // Cross-reference the VM cards on screen against the vault's protected items =
    // cards with NO backup. The count operators most want — "how many are NOT covered".
    // Denominator is _cardVmNames (deduped like the cards) so it matches the visible
    // card count, not the raw heartbeat count (AKS = 1 card, not N nodes).
    const _protectedNames = new Set(items.map(it => _backupVmName(it).toLowerCase()).filter(Boolean));
    let unprotectedN = 0;
    _cardVmNames.forEach(n => { if (!_protectedNames.has(n)) unprotectedN++; });
    const staleSfx = _backupStale ? ` · <span style="color:var(--orange)">stale</span>` : '';
    const summary = worst === 'error'   ? 'vault read error'
                  : worst === 'loading' ? 'loading…'
                  : worst === 'empty'   ? `no protected items${unprotectedN ? ` · <span style="color:var(--red)">${unprotectedN} unprotected</span>` : ''}`
                  : `${Number(items.length)} protected${unprotectedN ? ` · <span style="color:var(--red)">${unprotectedN} unprotected</span>` : ''}${oldest ? ` · oldest ${oldest}h` : ''}${pendingN ? ` · ${pendingN} pending` : ''}${stoppedN ? ` · ${stoppedN} stopped` : ''}${staleSfx}`;
    const itemRows = items.map(it => {
      const hasRP = it.latest_recovery_point != null;
      const age = hasRP ? _relTime(it.latest_recovery_point) : 'first backup pending';
      const col = !hasRP ? 'var(--orange)' : (it.latest_age_h > 48 ? 'var(--orange)' : 'var(--dim)');
      const st  = (it.protection_state || '').toLowerCase();
      const stopBadge = (st.includes('stop') || st.includes('paus'))
        ? ' <span style="color:var(--red);font-size:9px">⚠ stopped</span>' : '';
      return `<div class="row" style="padding:3px 4px;font-size:10px;display:flex;gap:6px;align-items:center">
        <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${_attr(it.name || '')}">${_attr(_backupVmName(it))}</span>${stopBadge}
        <span style="color:${col};font-size:9px;flex-shrink:0;white-space:nowrap">${age}</span>
      </div>`;
    }).join('');
    const body = expanded
      ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:6px">
           ${items.length ? itemRows
              : `<div class="node-backend-row" style="color:var(--dim);font-size:9px">${inv && inv.error ? 'Vault read error: ' + _attr(String(inv.error).slice(0, 80)) : 'No protected items in this vault — nothing is backed up'}</div>`}
           <div class="node-backend-row" style="margin-top:4px">
             <button class="action" style="font-size:9px;padding:1px 5px" ${_on('click', 'refreshBackups')}>↺ refresh</button>
           </div>
         </div>`
      : '';
    return `<div class="node-backend recover ${worst==='error'||worst==='empty'?'state-error':worst==='warn'||worst==='pending'?'state-warn':''}" id="nb-${_attr(b.name)}"
        style="cursor:pointer" ${_on('click', 'toggleBackend', b.name)}>
      <div class="node-backend-name"><span style="color:${dotCol}">●</span> ${_attr(b.name)}</div>
      <div class="node-backend-type">backup vault</div>
      <div class="node-backend-row" style="justify-content:space-between">
        <span style="color:${sumCol}">${summary}</span>
        <span style="color:var(--blue);font-size:9px">${expanded ? '▾' : '▸'}</span>
      </div>
      ${body}
    </div>`;
  }).join('') || `<div style="color:var(--dim);font-size:10px">No action backends</div>`;

  // Detection inert = no rule can poll a backend (no monitoring backend resolved, or
  // all rules disabled) → the system detects NOTHING. Honest signal > silence: shout it
  // above DETECT so an inert deployment never looks healthy. Pendant UI de la bannière CLI.
  const inertBanner = _inertBanner();
  // SKY4: each module's block kept apart too — the 360°'s card shows the one of the arc clicked.
  const detect = banner => `<div class="topo-module">
      <div class="topo-module-label detect">DETECT</div>
      <div class="topo-module-nodes">${banner}${detectNodes}${orphanNode}</div>
    </div>`;
  _moduleBlocks = {
    d: detect(''),                               // GRD2: in the sky's card, the fault said above it (_faultBlock)
    p: `<div class="topo-module">
      <div class="topo-module-label protect">PROTECT</div>
      <div class="topo-module-nodes">${protectNode}</div>
    </div>`,
    r: `<div class="topo-module">
      <div class="topo-module-label recover">RECOVER</div>
      <div class="topo-module-nodes">${recoverNodes}</div>
    </div>`,
  };
  return `<div class="topo-modules">
    ${detect(inertBanner)}
    ${_moduleBlocks.p}
    ${_moduleBlocks.r}
  </div>`;
}
// GRD2 (#1365; Jonathan 30/11, on mockups, « E1 au repos, E′ au clic »): Glorfindel's own faults, said at the sky's
// centre — never in a band over it: the detection inert (DETECT's), the readiness audit not read (PROTECT's and
// RECOVER's: their checks and addresses). Each: the modules it touches (their arcs dashed), its word on their label once
// clicked, its block in the card. The heart says the watch's beat alone; a workspace silent is its satellite's (LOGF1).
// Its « since »: when this page first saw it — the server dates neither.
const _faultSeen = new Map();
function _glorfindelFaults() {
  const out = [], det = _cfgData && _cfgData.detection;
  if (det && det.inert) {
    // The server's reason (detection_rules.inert_reason): a rule loaded and off is one whose backend resolved no
    // workspace, never one turned off in the file — the page never guesses it from `enabled`.
    const why = Object.hasOwn(_INERT_WHY, det.inert_reason) ? det.inert_reason : '';
    out.push({ key: 'inert', mods: ['d'], word: `inert, ${_INERT_WHY[why][0]}`, why });
  }
  const audit = _auditStale || (_auditData && _auditData.error);
  if (audit) out.push({ key: 'audit', mods: ['p', 'r'], word: 'not audited', why: String(audit) });
  for (const k of [..._faultSeen.keys()]) if (!out.some(x => x.key === k)) _faultSeen.delete(k);
  const now = new Date().toISOString();
  for (const x of out) { if (!_faultSeen.has(x.key)) _faultSeen.set(x.key, now); x.since = _faultSeen.get(x.key); }
  return out;
}
// Each reason the server gives: its word on the label, its head in the card, what to fix — the keys as the config has
// them (`monitoring_backends`, a section of glorfindel-config.yaml: a key it does not know is refused).
const _INERT_WHY = {
  no_backend: ['no backend', 'no monitoring backend resolved',
    'a monitoring backend in glorfindel-config.yaml — a Log Analytics workspace the watch can read, under monitoring_backends —, then restart the watch.'],
  no_rule: ['no rule loaded', 'no rule loaded',
    'turn a rule back on in detection_rules.yaml (enabled: true, or out of its layer\'s disable), then restart the watch.'],
  no_rule_reaches_a_backend: ['no rule reaches a backend', 'no rule reaches a backend',
    'give each rule a backend of monitoring_backends in glorfindel-config.yaml whose workspace resolves (a rule whose backend resolves none is turned off as it loads), then restart the watch.'],
  '': ['no rule can poll', 'no rule can poll',
    'a monitoring backend under monitoring_backends in glorfindel-config.yaml, and a rule that reaches it, then restart the watch.'],
};
function _faultBlock(x) {
  const seen = `seen by this page since ${_attr(fmtTime(x.since))}`;
  if (x.key === 'inert') {
    const [, what, fix] = _INERT_WHY[Object.hasOwn(_INERT_WHY, x.why) ? x.why : ''];
    return `<div class="sky-fault d"><b>⚠ Inert — ${_attr(what)}</b><span class="sky-fault-x">No rule can poll: nothing is detected, on any resource · ${seen}.</span>`
      + `<span>To fix: ${_attr(fix)}</span></div>`;
  }
  const kept = _auditStale ? `the cards show the read of ${_attr(fmtTime(_auditLastRun))}` : 'every card\'s checks and addresses unknown';
  return `<div class="sky-fault o"><b>⚠ Readiness audit not read</b><span class="sky-fault-x">${_attr(x.why)} — ${kept} · ${seen}.</span>`
    + '<span>Next try within 5 min; until then a Backup, an NSG or a Compute check is “not read”, never “ok”.</span></div>';
}
// A time from the watch's files, said — one not read, « ? », never a throw that empties the card.
const _hmOf = ts => { const d = new Date(ts); return Number.isNaN(d.getTime()) ? '?' : d.toISOString().slice(11, 19) + ' UTC'; };
// DETECT's card, inert: what it has, what it reaches — its rules loaded, none can poll (a last poll read is of before).
function _detectFacts(m) {
  const rules = Array.isArray(_cfgData?.detection?.rules) ? _cfgData.detection.rules : [];
  const last = rules.map(r => String(r.last_poll || '')).filter(Boolean).sort().pop();
  const n = (m.tiles || []).length;
  return '<div class="sky-facts">'
    + `<span>Backends</span><span>${(m.backends.d || []).length ? (m.backends.d || []).map(b => _attr(b.name)).join(', ') : 'none resolved'}</span>`
    + `<span>Rules</span><span>${Number(rules.length)} loaded · none can poll</span>`
    + `<span>Last poll</span><span>${last ? _attr(_hmOf(last)) : 'never'}</span>`
    + `<span>Reaches</span><span>0 of ${Number(n)} resource${n === 1 ? '' : 's'} — nothing watched</span></div>`;
}
// Detection inert: no monitoring backend resolved — said in DETECT's block of the table (the sky says it at its centre, GRD2).
function _inertBanner() {
  return _cfgData?.detection?.inert
    ? `<div style="margin-bottom:6px;padding:5px 8px;border:1px solid var(--red);border-radius:5px;
         background:color-mix(in srgb, var(--red) 12%, transparent);color:var(--red);
         font-size:10px;font-weight:700;line-height:1.4">
         ⚠ DETECTION INERT — no monitoring backend resolved
         <div style="font-weight:400;color:var(--text);font-size:9px;margin-top:2px">
           No rule can poll — nothing is being detected. Configure a monitoring backend in glorfindel-config.yaml.
         </div>
       </div>`
    : '';
}

// ── Cluster node (AKS / VMSS — N nodes folded into one card) ────────────────────
// Glorfindel groups VMSS instances by `parent`; here we render one card per cluster
// with an aggregate (N nodes · X offline) and an expandable node list. Health is
// aggregated UI-side (a node is "offline" if its heartbeat is >15min stale, same
// threshold as VM cards). See project_aks_display.
function _renderClusterNode(cluster) {
  const { vm_name, nodes = [] } = cluster;
  const key = cluster.key || vm_name;                // TRID1
  const isExpanded = _expandedVms.has(key);
  const _nodeOffline = n =>
    !n.last_seen || (Date.now() - new Date(n.last_seen).getTime()) / 60000 > 15;
  const offlineN = nodes.filter(_nodeOffline).length;
  const dotCol = offlineN === nodes.length && nodes.length ? 'var(--dim)'
               : offlineN ? 'var(--orange)' : 'var(--cyan)';
  const summary = `${Number(nodes.length)} node${nodes.length > 1 ? 's' : ''}${offlineN ? ` · ${offlineN} offline` : ''}`;
  const oor = _isOor(cluster);                      // GRP1
  const nodeRows = nodes
    .slice()
    .sort((a, b) => (a.name || '').localeCompare(b.name || ''))
    .map(n => {
      const off = _nodeOffline(n);
      const short = (n.name || '').split('/').pop();
      return `<div style="display:flex;align-items:center;gap:6px;padding:3px 4px;font-size:10px">
        <span style="color:${off ? 'var(--dim)' : 'var(--green)'};font-size:9px">●</span>
        <span title="${_attr(n.name || short)}" style="flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${_attr(short)}</span>
        ${off
          ? `<span style="color:var(--dim);font-size:9px" title="${n.last_seen ? `last heartbeat ${_relTime(n.last_seen)}` : 'no recent heartbeat'}">${n.last_seen ? 'OFFLINE' : 'no heartbeat'}</span>`
          : `<span style="color:var(--green);font-size:9px">online</span>`}
      </div>`;
    }).join('');
  return `<div class="node-asset s-clean ${isExpanded ? 'expanded' : ''}${oor ? ' oor' : ''}"
    id="asset-${_attr(key)}"${oor ? ' data-oor="1"' : ''}>
    <div class="node-asset-header" ${_on('click', 'toggleAsset', key)}>
      <div style="display:flex;align-items:center;gap:6px">
        <span style="color:${dotCol};font-size:10px">●</span>
        <span class="node-asset-name" title="${_attr(vm_name)}">🎛 ${_attr(vm_name)}</span>
        <span style="font-size:8px;font-weight:700;padding:1px 5px;border-radius:3px;background:color-mix(in srgb,var(--cyan) 14%,transparent);color:var(--cyan);border:1px solid color-mix(in srgb,var(--cyan) 35%,var(--border));letter-spacing:.5px;flex-shrink:0">CLUSTER</span>
        <span style="color:var(--dim);font-size:9px;margin-left:auto;flex-shrink:0">${isExpanded ? '▾' : '▸'}</span>
      </div>
      <div style="display:flex;align-items:center;gap:6px;margin-top:5px">
        <span style="font-size:9px;color:${offlineN ? 'var(--orange)' : 'var(--dim)'}">${summary}</span>
        ${_oorChip(oor)}
      </div>
    </div>
    ${isExpanded ? `<div style="margin-top:6px;border-top:1px solid var(--border);padding-top:4px">${nodeRows}</div>` : ''}
  </div>`;
}

// What Glorfindel closed itself on this resource in the last day (/api/state `handled`).
function _handledLines(resource_id, name) {
  // TRID1: by its asset — what Glorfindel closed on a namesake of another subscription is never this tile's.
  const tile = { resource_id, vm_name: name };
  const mine = (_state.handled || []).filter(h =>
    h.resource_id === resource_id || _sameAsset(tile, h.resource_id, (h.resource_id || '').split('/').pop()));
  return mine.map(h => `<div style="font-size:9px;color:var(--green);margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"
      title="${_attr(h.resolution)}">✓ ${h.resolved_at ? `${_relTime(h.resolved_at)} · ` : ''}${_attr(h.resolution)}</div>`).join('');
}

// CFG2 (#1128): a VM exceptions[] takes never vanishes in silence. Its card stays, greyed, with a chip
// and a band: what is taken from it, why, by which pattern, and the rules written for it that still
// watch it — the sentence of glorfindel/exclusions.py (`said`), from the configuration the watch applies.
// A reason is the operator's text: written through _attr, like everything from outside (#254). EXC2 (#1626):
// the tip says what an exclusion does, and when — read again by the watch without a restart (CFG5), the posture
// checks too since EXC3 (#1633): the PostureChecker reloads the applied configuration as the RulePoller does.
const _EXCL_TIP = 'Read from exceptions[] in glorfindel-config.yaml. An exclusion takes the VM out of the rules applied to every VM, never out of a rule written for it: that rule still watches it. The watch reads a change at its next pass (every minute), without a restart; the posture checks with it. Behind the configuration queue, an exclusion added is held until confirmed.';
function _exclusionOf(name) {
  const vms = (_state?.exclusions || {}).vms || {};
  return Object.hasOwn(vms, name) ? vms[name] : null;
}
// EXC4 (#1634): an entry that takes nothing from the VM (a name of no rule, a rule written for it) — its card is
// never greyed as excluded; its chip and band say the entry without effect.
function _exclusionTakes(name) {
  const x = _exclusionOf(name);
  return !!x && x.effect !== false;
}
// EXC4 (r1): the chip of an entry without effect never takes the glyph nor the tip of an exclusion.
const _EXCL_NONE_TIP = 'Read from exceptions[] in glorfindel-config.yaml. This entry names the VM but takes nothing from it: every rule applied to every VM still watches it. Its band says why (a name no rule bears, a rule written for a VM, disabled, or of another backend).';
function _exclusionChip(name) {
  const x = _exclusionOf(name);
  if (!x) return '';
  const word = x.effect === false ? 'ENTRY WITHOUT EFFECT' : x.all ? 'EXCLUDED' : 'PARTLY EXCLUDED';
  const [glyph, tip] = x.effect === false ? ['⚠', _EXCL_NONE_TIP] : ['⊘', _EXCL_TIP];
  return `<span class="excl-chip" title="${_attr(tip)}">${glyph} ${word}</span>`;
}
function _exclusionBand(name) {
  const x = _exclusionOf(name);
  if (!x) return '';
  return `<div class="excl-band" role="status" title="${_attr(_EXCL_TIP)}">${_attr(x.said)}</div>`;
}
// The exclusions not read (a config or rules the console can't read): said once above the cards —
// never a map that reads as « nothing excluded ».

// PRT3 (#1308): the detections an accepted exception of the gate set aside — never silent. On its VM's card, a band:
// each exception (its rule, its motif, until when) and its count, the sentence of glorfindel/gate_exceptions.py
// (`said`); above the cards, the watch's total, or why the state was not read. Texts from log lines: through _attr.
const _GATE_TIP = 'Accepted on a card after three false alarms; seven days, broken by a grave technique, another motif or a jump of volume. The watch writes it; the console reads it.';
function _setAsideBand(resourceId) {         // by the VM's full id: two VMs of one name never share a band
  const vms = (_state?.gate || {}).vms || {}, key = String(resourceId || '').replace(/\/+$/, '').toLowerCase();
  const x = Object.hasOwn(vms, key) ? vms[key] : null;
  return x ? `<div class="excl-band" role="status" title="${_attr(_GATE_TIP)}">${_attr(x.said)}</div>` : '';
}
async function answerException(escId, answer) {
  if (answer !== 'accept' && answer !== 'refuse') return;
  try {
    const d = await _asked(`/api/escalations/${_seg(escId)}/exception`, { answer });
    if (d.error) { toast('✗ ' + d.error); return; }
    toast(_stateSaid(answer === 'accept' ? '✓ Exception accepted — the watch takes it within a minute, for seven days'
                                         : 'Exception refused — proposed again only after three new false alarms', d),
          d.receipt_note ? 8000 : 3000);
    refreshState();
  } catch (e) {
    toast('✗ ' + e.message);
  }
}

// DJA1 (#1307): the breaker of the actions, said on the page — GRD1 (#1364): in the section GUARDRAILS (guardrails.js).

// A card on an NSG (I1F: a quarantine altered; A3: an orphan rule no VM holds): an NSG
// tile — its cards, nothing a VM has (mode, backup, snapshot, heartbeat). AL1c: the same tile
// for a card about a resource group, the control plane as a whole, or the identities.
const _TILE_BADGES = { nsg: ['🛡', 'NSG'], resource_group: ['▦', 'GROUP'],
  control_plane: ['☁', 'CONTROL PLANE'], identity: ['🪪', 'IDENTITIES'] };
function _renderNsgNode(resource, vmEscs) {
  const { resource_id, vm_name } = resource;
  const badge = _TILE_BADGES[resource.kind] || _TILE_BADGES.nsg;
  const shown = resource.label || vm_name;
  const myEscs = vmEscs.filter(e => _onTile(e, resource));
  const key = resource.key || vm_name;              // TRID1
  const isExpanded = _expandedVms.has(key);
  const oor = _isOor(resource);                     // GRP1
  const rg = (/\/resourcegroups\/([^/]+)/i.exec(resource_id || '') || [])[1] || '';
  // LEG1: only detections to judge on it (Entra ID, the control plane, a group): blue, as the line from
  // DETECT; any other card, purple.
  const judgeOnly = myEscs.length > 0 && myEscs.every(e => _DETECTION_ONLY.has(e.escalation_type));
  // IDT1: a watched tile says its health first on its dot — red a poll in error, grey its logs silent.
  const health = _tileHealth(resource), watched = !!health;                       // SKY12: the watch's; SKY16: one reading
  const dotColor = health && health.state === 'error' ? 'var(--red)' : health && health.state === 'silent' ? 'var(--dim)'
    : judgeOnly ? 'var(--blue)' : myEscs.length ? 'var(--purple)' : 'var(--green)';
  const dot = `<span style="color:${dotColor};font-size:10px"${health && health.said ? ` title="${_attr(health.said)}"` : ''}>●</span>`;
  const summary = myEscs.length
    ? `<span style="font-size:9px;color:${judgeOnly ? 'var(--blue)' : 'var(--purple)'}">${myEscs.length} card${myEscs.length > 1 ? 's' : ''}</span>`
    : `<span style="font-size:9px;color:var(--dim)">no open card</span>`;
  const cards = myEscs.length
    ? `<div class="vm-escalations" style="margin:8px 0 0;padding:8px 0 0;border-top:1px solid var(--border)">
        ${_groupEscs(myEscs).map(g => _renderEscGroup(g, resource)).join('')}</div>` : '';
  return `<div class="node-asset ${judgeOnly ? 's-judge' : myEscs.length ? 's-incident' : 's-clean'} ${isExpanded ? 'expanded' : ''}${oor ? ' oor' : ''}"
    id="asset-${_attr(key)}" data-kind="${_attr(resource.kind || 'nsg')}"${oor ? ' data-oor="1"' : ''}>
    <div class="node-asset-header" ${_on('click', 'toggleAsset', key)}>
      <div style="display:flex;align-items:center;gap:6px">
        ${dot}
        <span class="node-asset-name" title="${_attr(resource_id)}">${badge[0]} ${_attr(shown)}</span>
        <span style="font-size:8px;font-weight:700;padding:1px 5px;border-radius:3px;background:color-mix(in srgb,var(--orange) 14%,transparent);color:var(--orange);border:1px solid color-mix(in srgb,var(--orange) 35%,var(--border));letter-spacing:.5px;flex-shrink:0">${badge[1]}</span>
        <span style="color:var(--dim);font-size:9px;margin-left:auto;flex-shrink:0">${isExpanded ? '▾' : '▸'}</span>
      </div>
      <div style="display:flex;align-items:center;gap:6px;margin-top:5px">
        ${rg ? `<span style="font-size:9px;color:var(--dim)">${_attr(rg)}</span>` : ''}
        ${summary}
        ${_oorChip(oor)}
      </div>
      ${watched ? `<div style="margin-top:4px;overflow-wrap:anywhere">${_watchedLine(resource.kind, health)}</div>` : ''}
      ${_handledLines(resource_id, vm_name)}
    </div>
    ${isExpanded && watched ? _watchedBlock(resource.kind, health) : ''}
    ${isExpanded ? cards : ''}
  </div>`;
}

// ── Asset nodes ────────────────────────────────────────────────────────────────

// ── A VM's own addresses (IPS1, #931) ──────────────────────────────────────────
// Read by the NSG audit, NIC by NIC: `ips` (its private addresses) and `public_ips` (IPS1a: each
// `{address}`, or `{address: null, error}` when its read failed). On the card folded and unfolded
// (Jonathan, 19/11, option A): Ctrl+F finds the VM of an address without opening a card, and a
// public address shows a VM the Internet can reach. Never an attacker's address: those are the
// BLOCKED badges, below. Everything here comes from Azure: escaped, never written raw (#254).
const _ADDR_FOLDED = 4;   // private addresses on the folded line, then « +N »
// IPS2 (#950, Jonathan 19/11 on a mockup): a VM without an NSG on its NIC nor on its subnet shows its
// addresses all the same — IPS2a: its « NSG access » check stays `fail` but carries `data.nsgs`, a NIC
// without NSG at `nsg_scope: "none"`. A failed check is never read as a good one: its addresses are
// shown, its checks and buttons stay those of a failure (`failed`, the ✗ of the readiness).
function _vmNet(auditEntry) {
  if (!auditEntry) return null;                       // not audited (yet): nothing said
  const check = (auditEntry.checks || []).find(c => c.name === 'NSG access');
  const nsgs = Array.isArray(check?.data?.nsgs) ? check.data.nsgs : [];
  const failed = !check || check.status !== 'ok';
  if (failed && !nsgs.length) return { unread: (check && check.message) || 'no NSG audit for this VM' };
  return {
    at: auditEntry.timestamp,
    failed: failed ? String(check.message || 'NSG audit failed') : '',
    nics: nsgs.map(x => ({
      nic: String(x?.nic_id || '').split('/').pop(),
      bare: x?.nsg_scope === 'none',                  // nothing filters this NIC (IPS2)
      ips: (Array.isArray(x?.ips) ? x.ips : []).filter(Boolean).map(String),
      pubs: (Array.isArray(x?.public_ips) ? x.public_ips : []).filter(p => p && typeof p === 'object'),
      nsg: String(x?.nsg || '').split('/').pop(), scope: String(x?.nsg_scope || ''),   // SKY10: its NSG, where it sits
    })),
  };
}
// A NIC without NSG, nor on its subnet: said once on the card, in the row of its mode (IPS2).
function _bareChip(net) {
  const bare = (net && net.nics || []).filter(n => n.bare);
  if (!bare.length) return '';
  return `<span class="vm-bare" title="${_attr('No NSG on ' + bare.map(n => n.nic || 'a NIC').join(', ') + ' nor on its subnet: nothing filters its traffic')}">NO NSG</span>`;
}
function _addrBtn(a, pub) {
  return `<button type="button" class="vm-ip${pub ? ' pub' : ''}" ${_on('click', 'copyAddr', String(a))} title="${_attr('Copy ' + a)}">${_attr(a)}</button>`;
}
// Why a public IP did not read, in the page's language: IPS2a gives a code beside its own words
// (French, free text, never matched). A code the page does not know: the words as they are.
const _PUB_REASONS = {
  forbidden: 'access denied (Reader missing on its resource group?)',
  not_found: 'not found (deleted?)',
  not_allocated: 'no address allocated (a dynamic IP on a stopped VM?)',
  unreadable: 'unreadable',
};
function _pubReason(p) {
  const words = String(p.error || 'unknown');
  const said = Object.prototype.hasOwnProperty.call(_PUB_REASONS, p.code) ? _PUB_REASONS[p.code] : '';
  return { said: said || words, words: said ? words : '' };
}
// A public IP whose address did not read is said, never left out: the VM is still exposed. On a NIC
// without NSG (`bare`), the address in red: nothing filters it (IPS2).
function _pubAddr(p, unfolded, bare) {
  if (p.address) {
    const a = String(p.address);
    if (bare) return `<span class="vm-pub bare" title="${_attr('No NSG on the NIC nor on its subnet: nothing filters ' + a)}">🌐 ${_addrBtn(a, true)}${unfolded ? ' <span class="vm-pubtag">PUBLIC</span>' : ''}</span>`;
    return `<span class="vm-pub">🌐 ${_addrBtn(a, true)}${unfolded ? ' <span class="vm-pubtag">PUBLIC</span>' : ''}</span>`;
  }
  const why = _pubReason(p);
  return unfolded
    ? `<span class="vm-pub unread"${why.words ? ` title="${_attr(why.words)}"` : ''}>🌐 public IP not read: ${_attr(why.said)}</span>`
    : `<span class="vm-pub unread" title="${_attr('Public IP not read: ' + why.said)}">🌐 ?</span>`;
}
function _addrLine(net) {
  if (!net) return '';
  if (net.unread) return `<div class="vm-addr" title="${_attr('Addresses not read: ' + net.unread)}">ip —</div>`;
  const priv = [...new Set(net.nics.flatMap(n => n.ips))];
  const pubs = net.nics.flatMap(n => n.pubs.map(p => [p, n.bare]));
  if (!priv.length && !pubs.length) return `<div class="vm-addr" title="No address on the VM's NICs">ip —</div>`;
  const more = priv.length > _ADDR_FOLDED ? `<span title="Unfold the card for every address">+${Number(priv.length - _ADDR_FOLDED)}</span>` : '';
  return `<div class="vm-addr">${priv.slice(0, _ADDR_FOLDED).map(a => _addrBtn(a, false)).join('')}${more}${pubs.map(([p, bare]) => _pubAddr(p, false, bare)).join('')}</div>`;
}
// ── A VM's identity (VMI1, #971, Jonathan 20/11 on a mockup, option A) ─────────────
// What the page knows of the VM already — its id, where its subscription and its group are read,
// the backend that discovered it, its last heartbeat — said on hover of its name, and on the
// unfolded card in a block where each field is copied in one click. The name still unfolds the
// card. A phone has no hover: there, the block. Everything comes from Azure or the discovery: escaped.
function _vmIdentity(resource) {
  const id = String(resource.resource_id || '');
  const m = /\/subscriptions\/([^/]+)\/resourceGroups\/([^/]+)\//i.exec(id);
  return {
    name: String(resource.vm_name || id.split('/').pop() || ''),
    rg: m ? m[2] : '', sub: m ? m[1] : '',
    id: id.startsWith('/subscriptions/') ? id : '',   // a discovered name without its id: no id said
    ws: String(resource.monitoring_backend || ''),
    seen: resource.last_seen ? _relTime(resource.last_seen) : '',
  };
}
// The name's tooltip, one field a line (the browser's own: no copy from it; the block copies).
function _identityTip(v) {
  const detected = v.ws ? `${v.ws}${v.seen ? ' · heartbeat ' + v.seen : ''}` : (v.seen ? 'heartbeat ' + v.seen : '');
  return [v.name, v.rg && `resource group  ${v.rg}`, v.sub && `subscription    ${v.sub}`,
          detected && `detected by     ${detected}`, v.id].filter(Boolean).join('\n');
}
// The value is the button: a copy outside a secure context selects the button's own text (copyAddr).

// A copy by the clipboard where the page may write it (a secure context: the loopback, the SSH
// tunnel). Elsewhere (a plain http address of the tailnet), the address selected and copied by the
// browser at once, during the click: a selection left for Ctrl+C would go with the next refresh,
// 5 s at most. The address is selectable (`.vm-ip`: user-select — a draggable card set none, before
// OCT1; kept). The toast says what happened, never a copy that did not (review of IPS1b, measured).
function copyAddr(a) {
  const el = _target;
  const text = String(a);
  // A long value (a resource id, VMI1) shortened in the toast only: its start and its end. The copy is whole.
  const shown = text.length > 48 ? `${text.slice(0, 18)}…${text.slice(-26)}` : text;
  const byBrowser = () => {
    const r = document.createRange(); r.selectNodeContents(el);
    const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    let copied = false;
    try { copied = String(s) === text && document.execCommand('copy'); } catch (e) { copied = false; }
    s.removeAllRanges();
    toast(copied ? `✓ ${shown} copied` : `✗ ${shown} not copied — select it and copy it by hand`);
  };
  if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(() => toast(`✓ ${shown} copied`), byBrowser);
  else byBrowser();
}

function _renderAssetNode(resource, vmEscs, detEscs, restoreByVm) {
  const { resource_id, vm_name, states: _rawStates = [], last_seen, monitoring_backend } = resource;
  // Subnet-wide blocks live on the shared subnet NSG, not on this VM — they're shown
  // on a dedicated subnet NSG card, so exclude them from every VM-card view here.
  const states = _rawStates.filter(s => !(s.type === 'blocked' && s.scoped === false));
  const isIsolated  = states.some(s => s.type === 'isolated');
  const isBlocked   = states.some(s => s.type === 'blocked');
  // TRID1: a restore is read by name (the watch's subscription): never on a tile out of reach, nor on a namesake
  // when it gives its id.
  const _restore    = _isOor(resource) ? null : restoreByVm[vm_name];
  const restoreInfo = _restore && (!_fullId(_restore.resource_id) || _sameAsset(resource, _restore.resource_id, vm_name)) ? _restore : null;
  const myEscs      = vmEscs.filter(e => _onTile(e, resource));
  const myDetEscs   = (detEscs||[]).filter(e => _sameAsset(resource, e.resource_id, e.resource_id.split('/').pop()));
  const totalEscs   = myEscs.length + myDetEscs.length;
  const key         = resource.key || vm_name;      // TRID1: its asset, never its name alone
  const isExpanded  = _expandedVms.has(key);
  const oor         = _isOor(resource);            // GRP1: another subscription than the watch's

  // "Possibly offline": no heartbeat. Backend retains a VM in discovery up to 8h, then
  // evicts it (last_seen gone). Two offline signals, both excluding states that
  // legitimately stop the heartbeat without the VM being down — isolation (NSG deny-all
  // cuts AMA) and an in-flight restore (VM deallocated):
  //   (a) still in discovery but heartbeat stale (>15 min), OR
  //   (b) evicted from discovery (no last_seen) yet still rendered because it has an
  //       active state — a block (incl. a subnet-wide one filtered off the VM view)
  //       doesn't cut AMA, so absence from discovery means it stopped reporting >8h ago.
  // Three mutually-exclusive "monitoring blindness" states, in precedence order (most
  // blind first) so a card shows exactly ONE — no OFFLINE+STALE doublon:
  //   UNMONITORED — never in discovery, card exists only from an escalation → not monitored
  //   STALE       — monitoring backend (LAW) unreachable → last_seen frozen, unverifiable
  //   OFFLINE     — in discovery but heartbeat stale (>15m) / evicted (>8h) → silent (off?)
  const _gapMin   = last_seen ? (Date.now() - new Date(last_seen).getTime()) / 60000 : null;
  const _evicted  = _gapMin === null && _rawStates.length > 0;
  // (a) UNMONITORED — no discovery, no active state, only an escalation references it.
  const isUnmonitored = _gapMin === null && _rawStates.length === 0
                        && myEscs.length > 0 && !isIsolated && !restoreInfo;
  // (b) STALE — the backend that would heartbeat this VM is down; discovery keeps the
  // cache on a backend failure (by contract), so a "fresh" last_seen is a lie here.
  const _vmBackend = monitoring_backend
    ? (_cfgData?.monitoring_backends || []).find(b => b.name === monitoring_backend) : null;
  // !isUnmonitored makes the precedence explicit: UNMONITORED always wins over STALE
  // (guaranteed exclusive, not just relying on the discovery data invariant).
  const isStale = _vmBackend && _vmBackend.reachable === false
                  && !isUnmonitored && !isIsolated && !restoreInfo;
  // (c) OFFLINE — only when neither more-blind state holds (a dead backend can't tell us
  // the VM is silent; an escalation-only card was never heartbeating).
  const isOffline = !isIsolated && !restoreInfo && !isStale && !isUnmonitored
                    && ((_gapMin !== null && _gapMin > 15) || _evicted);

  // LEG1: a VM's cards all detections to judge (the control plane's, filed on it: a disk's access, a role
  // on it — card_target.py): blue, as their line from DETECT.
  const judgeOnly = myEscs.length > 0 && myEscs.every(e => _DETECTION_ONLY.has(e.escalation_type));
  const stateClass = (_pendingActions.has(vm_name) && !oor) ? 's-releasing'
                   : restoreInfo    ? 's-restoring'
                   : (isIsolated && isBlocked) ? 's-both'
                   : isIsolated     ? 's-isolated'
                   : isBlocked      ? 's-blocked'
                   : myEscs.length  ? (judgeOnly ? 's-judge' : 's-incident')   // LEG1: detections to judge, blue
                   : 's-clean';

  const dot = restoreInfo   ? `<span class="dot-pulse" style="color:var(--green)">●</span>`
            : isIsolated    ? `<span style="color:var(--red)">●</span>`
            : isBlocked     ? `<span style="color:var(--orange)">●</span>`
            : myEscs.length ? `<span style="color:${judgeOnly ? 'var(--blue)' : 'var(--purple)'}">●</span>`
            : isStale       ? `<span style="color:var(--dim)" title="monitoring backend unreachable — state unverifiable">●</span>`
            : isOffline     ? `<span style="color:var(--dim)" title="possibly offline">●</span>`
            :                 `<span style="color:var(--green)">●</span>`;

  const _offlineTitle = last_seen
    ? `No heartbeat for ${_relTime(last_seen)} — possibly powered off`
    : `No recent heartbeat — dropped from discovery (off > retention window), kept visible by an active block`;
  const offlineBadge = isOffline
    ? `<span title="${_offlineTitle}" style="font-size:8px;font-weight:700;padding:1px 5px;border-radius:3px;background:color-mix(in srgb,var(--dim) 14%,transparent);color:var(--dim);border:1px solid var(--border);letter-spacing:.5px;flex-shrink:0">OFFLINE</span>`
    : '';
  const unmonitoredBadge = isUnmonitored
    ? `<span title="No Log Analytics heartbeat and not in discovery — this card exists only from an escalation. Glorfindel isn't monitoring this resource." style="font-size:8px;font-weight:700;padding:1px 5px;border-radius:3px;background:color-mix(in srgb,var(--dim) 14%,transparent);color:var(--dim);border:1px solid var(--border);letter-spacing:.5px;flex-shrink:0">UNMONITORED</span>`
    : '';
  const staleBadge = isStale
    ? `<span title="${_attr(`Monitoring backend '${monitoring_backend}' unreachable${_vmBackend.last_error ? ' — ' + _vmBackend.last_error : ''}. last_seen is frozen — VM state cannot be verified.`)}" style="font-size:8px;font-weight:700;padding:1px 5px;border-radius:3px;background:color-mix(in srgb,var(--orange) 14%,transparent);color:var(--orange);border:1px solid color-mix(in srgb,var(--orange) 35%,var(--border));letter-spacing:.5px;flex-shrink:0">STALE</span>`
    : '';

  // Badges are clickable in compact mode only — expanded mode uses dec-row / esc-items
  const escBadge = totalEscs
    ? `<span ${!isExpanded ? `${_on('click', 'showEscModal', key)}` : ''}
        style="font-size:9px;font-weight:700;padding:2px 7px;border-radius:4px;
               ${!isExpanded ? 'cursor:pointer;' : ''}
               background:color-mix(in srgb,var(--purple) 18%,transparent);
               color:var(--purple);border:1px solid color-mix(in srgb,var(--purple) 45%,transparent)">
        ${totalEscs} escalation${totalEscs > 1 ? 's' : ''}${!isExpanded ? ' ▸' : ''}</span>`
    : '';

  // Several blocks: one summary line, the list in its window (CON-K) — one badge per IP made the
  // card as long as the list.
  const blocks = _blocksOf(states);
  const stateBadges = [
    restoreInfo ? `<span class="badge restoring" style="font-size:9px">🔄 RESTORING · ${_attr(restoreInfo.elapsed_label)}</span>` : '',
    ...states.filter(s => s.type === 'isolated').map(s =>
      `<span class="badge isolated" style="font-size:9px${!isExpanded ? ';cursor:pointer' : ''}"
           ${!isExpanded ? `${_on('click', 'showIsolationModal', vm_name)}` : ''}>ISOLATED · ${age(s.since)}</span>${_scopeNote(s)}${_nicNote(s, vm_name)}${_doorNote(s)}${_dossierBadge(s)}${_liftChip(s, vm_name)}`),
    ...states.filter(s => s.type === 'probation').map(_probationBadge),   // LEV5 (lift_card.js)
    ...(blocks.length > 1 ? [_blocksSummary(blocks, resource_id)] : blocks.map(s =>
      `<span class="badge blocked" style="font-size:9px${!isExpanded ? ';cursor:pointer' : ''}"
           ${!isExpanded ? `${_on('click', 'showIsolationModal', vm_name)}` : ''}>BLOCKED ${_attr(s.ip)} · ${age(s.since)}</span>${_scopeNote(s)}${_nicNote(s, vm_name)}`)),
    escBadge,
  ].filter(Boolean).join('');

  const auditEntry = (_auditData?.audits || []).find(a => a.resource_id === resource_id);
  const net        = _vmNet(auditEntry);              // its addresses (IPS1)
  const ident      = _vmIdentity(resource);           // its id, group, subscription (VMI1)
  const readiness  = auditEntry
    ? ACTION_GROUPS.map(g => {
        const st = _worstStatus(auditEntry.checks, g.actions);
        const [ic, col] = st==='ok' ? ['✓','var(--green)'] : st==='warn' ? ['⚠','var(--orange)']
                        : st==='fail' ? ['✗','var(--red)'] : ['—','var(--dim)'];
        const detail = _groupDetail(auditEntry.checks, g.actions);
        return `<span style="font-size:11px;color:${col}" title="${_attr(`${g.label}: ${st}${detail ? '\n' + detail : ''}`)}">${ic}</span>`;
      }).join(' ')
    : '';

  const cached = oor ? null : _actionsCache[vm_name];   // TRID1: the decisions, read by name — the watch's VM's
  const escalatedActions = new Set(myEscs.map(e => e.action));
  const seenDecActions   = new Set();

  // Build dec-rows: autonomous actions only, deduplicated, state badge + correction button merged in
  const filteredDecs = (cached?.actions || [])
    .map((a, realIdx) => ({ a, realIdx }))
    .filter(({ a }) => {
      if (a.action === 'improve_detection')                return false;
      if (escalatedActions.has(a.action))                  return false;
      if (seenDecActions.has(a.action))                    return false;
      // Hide state-coupled actions when state is no longer active
      if (a.action === 'isolate_vm'          && !isIsolated) return false;
      if (a.action === 'block_suspicious_ip' && !isBlocked)  return false;
      // Admin/recovery/destructive actions — noise once resolved, handled via esc-item when pending
      if (['release_isolation', 'revoke_temp_access',
           'restore_from_backup', 'delete_resource',
           'wipe_storage', 'modify_network_rule', 'escalate_permissions'].includes(a.action)) return false;
      seenDecActions.add(a.action);
      return true;
    })
    .slice(0, 2);

  const coveredByDec = new Set(filteredDecs.map(({ a }) => a.action));

  const decisionHtml = filteredDecs.map(({ a, realIdx }) => {
    const pct = a.confidence ? Math.round(a.confidence * 100) + '%' : '';
    const hasDetail = !!a.full_reasoning;

    // State badge + correction button for matching autonomous actions
    let badge = '';
    let corrBtn = '';
    if (a.action === 'isolate_vm' && isIsolated) {
      const s = states.find(s => s.type === 'isolated');
      badge   = s ? `<span class="badge isolated" style="font-size:9px;cursor:default">ISOLATED · ${age(s.since)}</span>${_scopeNote(s)}${_nicNote(s, vm_name)}${_doorNote(s)}${_dossierBadge(s)}${_liftChip(s, vm_name, true)}` : '';
      corrBtn = `<button class="action danger" ${_on('click', 'confirmRelease', vm_name)} style="font-size:9px;padding:2px 7px;margin-left:auto">↩️ Release</button>`;
    } else if (a.action === 'block_suspicious_ip' && isBlocked) {
      // The latest decision keeps its row; the blocks are all said, never the first one alone
      // (CON-K: it hid the others) — one shown with its buttons, several in their window.
      badge   = blocks.length > 1 ? _blocksSummary(blocks, resource_id) : _blockBadge(blocks[0], vm_name);
      corrBtn = blocks.length > 1 ? _manageBtn(blocks, resource_id) : _blockBtns(blocks[0], vm_name);
    }

    const meta = [
      pct   ? `<span class="dec-conf">${pct}</span>` : '',
      a.ttp ? `<span class="dec-ttp">${_attr(a.ttp)}</span>` : '',
    ].filter(Boolean).join('');

    const sectionClass = corrBtn ? 's-protect' : '';
    return `<div class="section-group ${sectionClass}" style="margin-top:5px">
      ${badge ? `<div style="margin-bottom:3px">${badge}</div>` : ''}
      <div class="dec-row ${hasDetail ? 'dec-clickable' : ''}"
        ${hasDetail ? `${_on('click', 'showReasoning', vm_name, Number(realIdx))}` : ''}>
        <div class="dec-header">
          <span class="dec-action">${_attr(actionLabel(a.action))}</span>
          ${hasDetail ? `<span style="color:var(--blue);font-size:10px;margin-left:6px">▸ justification</span>` : ''}
        </div>
        ${meta ? `<div class="dec-meta">${meta}</div>` : ''}
      </div>
      ${corrBtn ? `<div style="margin-top:5px;display:flex;gap:6px;flex-wrap:wrap;align-items:center">${corrBtn}</div>` : ''}
    </div>`;
  }).join('');

  // Fallback: states with no matching dec-row (cache miss) — show badge + button standalone
  const fallbackRows = [];
  if (restoreInfo) fallbackRows.push(
    `<span class="badge restoring" style="font-size:9px">🔄 RESTORING · ${_attr(restoreInfo.elapsed_label)}</span>`);
  if (isIsolated && !coveredByDec.has('isolate_vm')) {
    const s = states.find(s => s.type === 'isolated');
    fallbackRows.push(`<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
      <span class="badge isolated" style="font-size:9px;cursor:default">ISOLATED · ${age(s?.since)}</span>${_scopeNote(s)}${_nicNote(s, vm_name)}${_doorNote(s)}${_dossierBadge(s)}${_liftChip(s, vm_name, true)}
      <button class="action danger" ${_on('click', 'confirmRelease', vm_name)} style="font-size:9px;padding:2px 7px">↩️ Release</button>
    </div>`);
  }
  if (isBlocked && !coveredByDec.has('block_suspicious_ip')) {
    fallbackRows.push(`<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
        ${blocks.length > 1 ? _blocksSummary(blocks, resource_id) + _manageBtn(blocks, resource_id)
                            : _blockBadge(blocks[0], vm_name) + _blockBtns(blocks[0], vm_name)}
      </div>`);
  }
  states.filter(s => s.type === 'probation').forEach(s => fallbackRows.push(_probationRow(s)));   // LEV5
  if (isIsolated && isBlocked) fallbackRows.push(
    `<button class="action danger" ${_on('click', 'confirmReset', vm_name)} style="font-size:9px;padding:2px 7px">⟳ Reset</button>`);

  const isClean = !isIsolated && !isBlocked && !restoreInfo && !myEscs.length;

  const globalDefault = _state?.autonomy_default || 'human_only';
  const autonomyMode  = (_state?.autonomy_modes || {})[vm_name] || globalDefault;
  // The mode is ALWAYS shown (per-VM visibility). At the global default it's discreet
  // (neutral/dim); a per-asset override is highlighted in the posture colour — orange =
  // can act (non_disruptive), blue = observe (human_only) — so exceptions pop out.
  const modeDeviates = autonomyMode !== globalDefault;
  const modeIsAct    = autonomyMode === 'non_disruptive';
  // Full-text badge on its own row (below the name) — discreet at the global default,
  // tinted (orange=act, blue=observe) on a per-asset override. Click → capability popover.
  const modeTxt   = `${modeIsAct ? '⚡' : '👁'} ${modeIsAct ? 'NON-DISRUPTIVE' : 'HUMAN-ONLY'}`;
  const _defLabel = globalDefault === 'non_disruptive' ? 'non-disruptive' : 'human-only';
  const _modeBase = 'font-size:8px;font-weight:700;padding:1px 5px;border-radius:3px;letter-spacing:.5px;flex-shrink:0;cursor:pointer';
  const _modeClick = `${_on('click', 'capability', autonomyMode)}`;
  // Configured autonomous but held in human-only by its readiness (L6 gate): say why,
  // and one click opens the activation screen.
  const modeHold = (_state?.autonomy_holds || {})[vm_name];
  const holdChip = modeHold
    ? `<span ${_on('click', 'openActivation', vm_name)} title="${_attr(`Configured ${modeHold.configured}, held in human-only: ${modeHold.message}. Click to review and turn on.`)}" style="${_modeBase};background:color-mix(in srgb,var(--orange) 12%,transparent);color:var(--orange);border:1px dashed color-mix(in srgb,var(--orange) 45%,transparent)">⏸ ${modeHold.reason === 'not_checked' ? 'CHECKING' : modeHold.reason === 'not_ready' ? 'NOT READY' : 'CONFIRM'}</span>`
    : '';
  // CRT1: the VM's priority, as the server read it (`level_of`), its mark beside the mode (priorities.js).
  const priority = _priorityOf(_state?.priority_levels, vm_name);
  const modeBadge = oor ? _oorChip(oor) : _askChip(vm_name) || holdChip + (modeHold
    ? `<span ${_modeClick} title="Held in human-only until its readiness allows (configured: ${_attr(modeHold.configured)}) · click for capability" style="${_modeBase};background:transparent;color:var(--dim);border:1px solid var(--border)">${modeTxt}</span>`
    : !modeDeviates
    ? `<span ${_modeClick} title="Autonomy — matches global default · click for capability" style="${_modeBase};background:transparent;color:var(--dim);border:1px solid var(--border)">${modeTxt}</span>`
    : modeIsAct
    ? `<span ${_modeClick} title="Override — acts autonomously (global default: ${_defLabel}) · click for capability" style="${_modeBase};background:color-mix(in srgb,var(--orange) 16%,transparent);color:var(--orange);border:1px solid color-mix(in srgb,var(--orange) 35%,transparent)">${modeTxt}</span>`
    : `<span ${_modeClick} title="Override — recommend only (global default: ${_defLabel}) · click for capability" style="${_modeBase};background:color-mix(in srgb,var(--blue) 14%,transparent);color:var(--blue);border:1px solid color-mix(in srgb,var(--blue) 30%,transparent)">${modeTxt}</span>`);

  // Backup section — from audit data (refreshed every 5 min or on user click)
  const backupCheck = (auditEntry?.checks || []).find(c => c.action === 'restore_from_backup');
  const backupMsg = backupCheck?.message || '';
  // Extract "latest Xh ago" from message like "Vault 'rsv-annatar': 5 point(s), latest 2h ago"
  const bMatch = backupMsg.match(/(\d+)\s*point[^,]*,\s*latest\s+(.+)/);
  const backupFix = backupCheck?.fix ? `\nFix: ${backupCheck.fix}` : '';
  const backupSummary = bMatch
    ? `<span style="color:var(--green)">${_attr(bMatch[1])} RP</span> <span style="color:var(--dim)">· last ${_attr(bMatch[2])}</span>`
    : backupCheck
      ? `<span style="color:var(--dim);font-size:9px" title="${_attr(backupMsg + backupFix)}">${_attr(backupMsg || 'checking…')}</span>`
      : `<span style="color:var(--dim)">—</span>`;

  const activeJob = (_state?.active_jobs || []).find(
    j => _sameAsset(resource, j.resource_id, String(j.resource_id || '').split('/').pop()));
  const snapshotInProgress = activeJob?.type === 'snapshot' && activeJob?.status === 'InProgress';
  const snapshotFailed     = activeJob?.type === 'snapshot' && activeJob?.status === 'Failed';
  // Stale (commit c514596): InProgress >24h with no terminal Azure state → zombie job.
  // Yellow, distinct from Failed (red) — it may still be running, just unverified.
  const snapshotStale      = activeJob?.type === 'snapshot' && activeJob?.status === 'Stale';
  // Escalade snapshot pending : bouton déjà dans la carte d'escalade — ne pas doubler dans BACKUP
  // ATT1: nor while an unattributed snapshot's card waits on this tile — the detection does not name
  // this VM, its card has no Snapshot: the tile's own button would take it back.
  const hasSnapshotEsc = myEscs.some(e => _isSnapshotPending(e) || _looseSnapshot(e));
  const snapshotBtn = snapshotInProgress
    ? `<button class="action" disabled style="margin-left:auto;font-size:9px;padding:2px 7px;opacity:.5;cursor:default">⏳ Snapshot…</button>`
    : snapshotStale
      ? `<button class="action" ${_on('click', 'doSnapshot', vm_name)} style="margin-left:auto;font-size:9px;padding:2px 7px;background:color-mix(in srgb,var(--yellow) 20%,transparent);color:var(--yellow);border-color:var(--yellow)" title="Snapshot job stale — InProgress >24h with no terminal state. Re-check Azure or relaunch.">⏱ Stale</button>`
    : snapshotFailed
      ? `<button class="action" ${_on('click', 'doSnapshot', vm_name)} style="margin-left:auto;font-size:9px;padding:2px 7px;background:color-mix(in srgb,var(--red) 20%,transparent);color:var(--red);border-color:var(--red)" title="${_attr(activeJob?.error || 'Snapshot failed')}">✗ Retry</button>`
      : hasSnapshotEsc
        ? ''
        : `<button class="action" ${_on('click', 'doSnapshot', vm_name)} style="margin-left:auto;font-size:9px;padding:2px 7px">📸 Snapshot</button>`;

  // SKY10 (#1290; Jonathan 27/11, on a mockup): read from the top — the priority and the mode (menus), the identity
  // (one click copies), the checks in this order, the network summed up on the NSG row and unfolded in a table, then,
  // after a rule, what waits on the VM. The checks' icons and their detail on hover, as before (ACTION_GROUPS).
  const _st = label => {
    const g = ACTION_GROUPS.find(x => x.label === label);
    return auditEntry && g ? [_worstStatus(auditEntry.checks, g.actions), _groupDetail(auditEntry.checks, g.actions)] : ['', ''];
  };
  const _word = st => ({ ok: 'ready', warn: 'with reserves', fail: 'not ready' }[st] || 'not read yet');
  const [bSt, bDet] = _st('Backup'), [cSt, cDet] = _st('Compute'), [dSt, dDet] = _st('Detection'), [nSt, nDet] = _st('NSG');
  const refreshBtn = `<button type="button" class="vm-refresh" ${_on('click', 'refreshAuditVm', vm_name)} title="Refresh backup info">↺</button>`;
  const detected = ident.ws ? `${_attr(ident.ws)}${ident.seen ? ' · ' + _attr(ident.seen) : ''}` : _word(dSt);
  const netOpen = !_vmNetFolded.has(key), netTable = netOpen ? _vmNetTable(net) : '';
  const checkRows = _vmCheckRow('Backup', bSt, bDet, `${backupSummary} ${refreshBtn}`, snapshotBtn)
    + _vmCheckRow('Compute', cSt, cDet, _word(cSt), '')
    + _vmCheckRow('Detection', dSt, dDet, detected, '')
    + _vmCheckRow('NSG', nSt, nDet, _vmNetSaid(net) || _word(nSt), net && !net.unread && net.nics.length ? _vmNetToggle(key, netOpen) : '');
  const idRows = _vmIdRows(ident);
  const waits = `${fallbackRows.length ? `<div style="display:flex;flex-direction:column;gap:5px;margin-top:6px">${fallbackRows.join('')}</div>` : ''}
    ${decisionHtml || ''}
    ${myEscs.length ? `<div class="vm-escalations" style="margin:8px 0 0">
      ${_groupEscs(myEscs).map(g => _renderEscGroup(g, resource)).join('')}
    </div>` : ''}
    ${myDetEscs.length ? `<div class="vm-escalations" style="margin:8px 0 0">
      ${_groupEscs(myDetEscs).map(g => _renderEscGroup(g, resource)).join('')}
    </div>` : ''}`;
  const expandedBody = `
    ${oor ? '' : _vmCtl(vm_name, priority, autonomyMode, !!_state?.read_only, _askChip(vm_name) || holdChip, _askPending(vm_name))}
    ${_priorityLine(priority)}
    <div class="vm-ckl">${idRows}${idRows ? '<span class="vm-sep"></span>' : ''}${checkRows}${netTable ? `<div class="vm-net-row">${netTable}</div>` : ''}</div>
    ${waits.trim() ? `<hr class="vm-rule">${waits}` : ''}`;

  // Compact clean: backup age + snapshot button (always visible without expanding)
  const backupCompact = bMatch
    ? `<span style="font-size:9px;color:var(--green)">${_attr(bMatch[1])} RP</span><span style="font-size:9px;color:var(--dim)"> · ${_attr(bMatch[2])}</span>`
    : `<span style="font-size:9px;color:var(--dim)">—</span>`;

  const compactSnapshotBtn = snapshotInProgress
    ? `<button class="action" disabled style="margin-left:auto;font-size:9px;padding:1px 6px;opacity:.5;cursor:default">⏳ Snapshot…</button>`
    : snapshotStale
      ? `<button class="action" ${_on('click', 'doSnapshot', vm_name)} style="margin-left:auto;font-size:9px;padding:1px 6px;background:color-mix(in srgb,var(--yellow) 20%,transparent);color:var(--yellow);border-color:var(--yellow)" title="Snapshot job stale — InProgress >24h with no terminal state. Re-check Azure or relaunch.">⏱ Stale</button>`
    : snapshotFailed
      ? `<button class="action" ${_on('click', 'doSnapshot', vm_name)} style="margin-left:auto;font-size:9px;padding:1px 6px;background:color-mix(in srgb,var(--red) 20%,transparent);color:var(--red);border-color:var(--red)" title="${_attr(activeJob?.error || 'Snapshot failed')}">✗ Retry</button>`
      : hasSnapshotEsc
        ? ''
        : `<button class="action" ${_on('click', 'doSnapshot', vm_name)} style="margin-left:auto;font-size:9px;padding:1px 6px">📸 Snapshot</button>`;

  const compactBody = isClean
    ? `<div style="margin-top:5px;display:flex;align-items:center;gap:6px">
        ${backupCompact}
        ${escBadge}
        ${compactSnapshotBtn}
      </div>`
    : `<div class="node-asset-states" style="margin-top:6px">${stateBadges}</div>`;

  // SKY10: unfolded, the priority and the mode go to the menus under the head (out of reach: its chip stays).
  const headBadges = `${offlineBadge}${unmonitoredBadge}${staleBadge}${_exclusionChip(vm_name)}`
    + `${isExpanded && !oor ? '' : _priorityMark(priority, modeBadge)}${_bareChip(net)}`
    + `${readiness && !isExpanded ? `<span style="color:var(--dim);font-size:9px;margin-left:auto">${readiness}</span>` : ''}`;
  return `<div class="node-asset ${stateClass}${oor ? ' oor' : ''} ${isExpanded ? 'expanded' : ''}${_exclusionTakes(vm_name) ? ' excluded' : ''}"
    id="asset-${_attr(key)}"${oor ? ' data-oor="1"' : ''}>
    <div class="node-asset-header" ${_on('click', 'toggleAsset', key)}>
      <div style="display:flex;align-items:center;gap:6px">
        ${dot}
        <span class="node-asset-name" title="${_attr(_identityTip(ident))}">${_attr(vm_name)}</span>
        <span class="vm-fold" style="color:var(--dim);font-size:9px;margin-left:auto;flex-shrink:0">${isExpanded ? '▾' : '▸'}</span>
      </div>
      ${headBadges.trim() ? `
      <div style="display:flex;align-items:center;gap:6px;margin-top:5px;flex-wrap:wrap">${headBadges}</div>` : ''}
      ${isExpanded ? '' : _addrLine(net)}
      ${_exclusionBand(vm_name)}
      ${_setAsideBand(resource_id)}
      ${_handledLines(resource_id, vm_name)}
      ${_askLine(vm_name)}
    </div>
    ${isExpanded ? expandedBody : compactBody}
  </div>`;
}

// ── Topology edge drawing ──────────────────────────────────────────────────────

// Is a VM actually protected by the RSV (vs merely discovered)? From the audit's
// backup check — data.protected when present, else status != fail. null = unknown.
// Is this asset actually protected? Ground truth = the vault inventory (_backupItems),
// the same source the RECOVER node and the "unprotected" count use. Returns true (in the
// vault), false (loaded, not in vault), or null (inventory not loaded yet → unknown).
// Per-VM audit was unreliable here: an AKS node errors (BMSUserErrorDataSourceObjectNotFound)
// and its card name flips, so an audit miss read as "unknown" → spurious recover link.
// SAT1 (#1271; Jonathan on Imladris: the vault's satellite said « 0 protected », the RECOVER block « 2 protected »): an
// item's name read as the block reads it (_backupVmName — Azure's « VM;iaasvmcontainerv2;<rg>;<vm> », its last part);
// an inventory not read, not yet or in error, says nothing: null, never false.
function _vmProtected(vmName) {
  const items = (_backupItems && Array.isArray(_backupItems.items)) ? _backupItems.items : null;
  if (!items || _vaultUnread()) return null;
  const n = (vmName || '').toLowerCase();
  return items.some(it => _backupVmName(it).toLowerCase() === n);
}
// SAT1: the vault's inventory not read — not yet (its first answer to come), or in error with nothing good kept (a
// timeout keeps the last good one: _backupStale) — never said 0: the satellite and its card say so.
function _vaultUnread() {
  if (_backupItems === null) return 'not read yet';
  return _backupItems && _backupItems.error && !(Array.isArray(_backupItems.items) && _backupItems.items.length) ? 'read error' : '';
}

// FS1i r2: the rule's answer is said with the card's acknowledgement, in one toast (doAck) — never written over by
// « ✓ Acknowledged »: a refusal of the rule stays readable, 8 s, and the ack's own refusal is said after it.
async function doApproveRule(proposalId, escId) {
  try {
    const d = await _asked(`/api/action/approve-rule/${_seg(proposalId)}`);
    // P1: an approved rule goes to the client's layer, never into the shipped base.
    const said = d.ok && d.rule_bound === false ? `⚠ Rule '${d.rule_name}' written to ${d.rules_file || "the client's layer"} but not bound (${d.rule_unbound_reason || 'no backend'}): it applies to no discovered VM — bind it there (monitoring_backends, assets: [auto])`
      : d.ok ? `✓ Rule '${d.rule_name}' ${d.rule_write === 'same' ? 'already in' : d.rule_write === 'replaced' ? 'replaced in' : 'added to'} the client's layer${d.rules_file ? ' (' + d.rules_file + ')' : ''} — restart watch to activate`
      : 'Error: ' + (d.error || 'unknown');
    // Always ack the escalation — rule may already be approved via CLI
    await doAck(escId, _stateSaid(said, d), !d.ok || d.rule_bound === false || !!d.receipt_note);
    refreshState();
  } catch (e) { toast('Error: ' + e.message, 8000); }
}

async function doRejectRule(proposalId, escId) {
  try {
    const d = await _asked(`/api/action/reject-rule/${_seg(proposalId)}`);
    const said = d.ok ? `✗ Rule '${d.rule_name}' rejected` : d.error ? '✗ ' + d.error : '';
    // Always ack the escalation — rule may already be rejected via CLI
    await doAck(escId, _stateSaid(said, d), (!d.ok && !!d.error) || !!d.receipt_note);
    refreshState();
  } catch (e) { toast('Error: ' + e.message, 8000); }
}

// ── Actions ────────────────────────────────────────────────────────────────────

// LEV5: the confirmation tied to the door the server read (lift_card.js, Codex 9).
function confirmRelease(vmName) { liftAsk(vmName, 'release'); }

// ISO23c: what the watch's receipt of a lift says (the server's `said`: the plan — « VM deleted: no
// probation » —, the rules a deleted VM's release took off or left, what stays in place, the probation), one
// line each under the toast's head — text only (the toast writes textContent, #254). A failure whose reason
// the lines repeat (« released in part — », « reset incomplete — ») keeps its head; any other, whole.
function _liftSaid(d) {
  const lines = Array.isArray(d && d.said) ? d.said.filter(x => typeof x === 'string' && x) : [];
  return lines.length ? '\n' + lines.map(x => '• ' + x).join('\n') : '';
}

function _liftFailed(d) {
  const said = _liftSaid(d);
  const why = String(d.error || _cliTail(d.stdout) || d.stderr || '?');
  return (said && /^(?:released in part|reset incomplete)[^—]*(?= — )/.exec(why) || [why])[0] + said;
}

async function doRelease(vmName, door = '') {
  if (_guardReadOnly()) return;
  toast('↩️ Releasing isolation on ' + vmName + '…');
  _pendingActions.add(vmName); renderInfra();
  try {
    const r = await _post(`/api/action/release/${_seg(vmName)}${door ? '?door=' + encodeURIComponent(door) : ''}`);
    const d = await _settled(await r.json());
    if (d.ok) toast((d.gone ? '✓ Isolation lifted — ' + vmName + ' is deleted'
                            : '✓ Isolation released — ' + vmName + ' is back online') + _liftSaid(d),
                    d.said ? 12000 : 3000);
    else if (d.capability_gap) toast('✗ ' + d.error, 8000);
    else toast('✗ Release failed: ' + _liftFailed(d), d.said ? 15000 : 10000);
  } catch (e) { toast('✗ ' + e.message); }
  finally { _pendingActions.delete(vmName); refreshState(); }
}

// A confirmation opened from the blocks' window: a plain modal again (its Cancel, its width).
function _plainModal() {
  document.getElementById('modal-cancel').style.display = '';
  document.querySelector('.modal').classList.remove('wide');
}

// Unblock ONE IP (CON-K): its block alone goes; the VM's other blocks and its isolation stay.
// Its reach said as it is: a block extended to the subnet (`wide`) goes from the subnet's NSG,
// every VM there reachable from the IP again — never said « on this VM ».
function confirmUnblockIp(vmName, ip, wide, nsg) {
  _plainModal();
  openModal(
    wide ? `Unblock ${ip} subnet-wide — ${nsg || vmName}` : `Unblock ${ip} — ${vmName}`,
    wide ? `Remove the subnet-wide block of ${ip} (NSG ${nsg || '?'}): every VM on the subnet is reachable from ${ip} again.`
         : `Remove the block of ${ip} on this VM. Its other blocks, and its isolation if any, stay.`,
    `glorfindel unblock --yes -- ${ip} ${vmName}`,
    '↩️ Unblock',
    'danger',
    () => doUnblockIp(vmName, ip),
  );
}

async function doUnblockIp(vmName, ip) {
  if (_guardReadOnly()) return;
  toast(`↩️ Unblocking ${ip} on ${vmName}…`);
  _pendingActions.add(vmName); renderInfra();
  try {
    const r = await _post(`/api/action/unblock/${_seg(vmName)}?${new URLSearchParams({ ip })}`);
    const d = await _settled(await r.json());
    if (d.ok && d.not_found) toast(`? No block rule of ${ip} found on ${vmName} — already removed?`, 8000);
    else if (d.ok) toast(`✓ ${ip} unblocked on ${vmName}`);
    else if (d.capability_gap) toast('✗ ' + d.error, 8000);
    else toast(`✗ Unblock of ${ip} failed: ` + (d.error || _cliTail(d.stdout) || d.stderr || '?'), 10000);
  } catch (e) { toast('✗ ' + e.message); }
  finally { _pendingActions.delete(vmName); refreshState(); }
}

// Promote ONE VM-scoped block, the row's, to the whole subnet (operator decision).
function confirmExtendSubnet(vmName, ip) {
  _plainModal();
  openModal(
    `Extend the block of ${ip} to the subnet — ${vmName}`,
    `This blocks ${ip} for EVERY VM on the subnet (and future ones), replacing the `
      + 'VM-scoped rule with one subnet-wide rule. The subnet rule is placed before the '
      + 'VM rule is removed — no protection gap.',
    '',
    '⚠ Extend to subnet',
    'danger',
    () => doBlockPromote(vmName, ip),
  );
}

async function doBlockPromote(vmName, ip) {
  if (_guardReadOnly()) return;
  toast(`▶ Extending the block of ${ip} to the subnet…`);
  try {
    const r = await _post(`/api/action/block-promote/${_seg(vmName)}?${new URLSearchParams({ ip })}`);
    const d = await _settled(await r.json());
    if (d.permission_denied) { toast('✗ Cannot execute: read-only credentials'); return; }
    if (d.capability_gap) { toast('✗ ' + d.error, 8000); return; }
    if (d.error) { toast('✗ ' + d.error, 6000); return; }
    // « The whole subnet » only when the outcome says the subnet rule holds whole: a NIC on another
    // subnet, a rule kept, an allow before the deny are said, by name (CON-K).
    if (d.whole === true) toast(`✓ Block of ${d.ip} extended to the whole subnet`);
    else _showPromotionSaid(vmName, d);
    refreshState();
  } catch (e) { toast('✗ ' + e.message); }
}

function _showPromotionSaid(vmName, d) {
  const said = Array.isArray(d.said) && d.said.length ? d.said : ['The outcome could not be read: check the subnet NSG.'];
  document.getElementById('modal').dataset.owner = '';
  // Never told short of the subnet: other ports still reachable (exposure) leave the subnet covered.
  document.getElementById('modal-title').textContent = `⚠ Block of ${d.ip} extended — what it leaves out`;
  document.getElementById('modal-body').innerHTML =
    `<div style="margin-bottom:6px">${_attr(vmName)}: the subnet rule is in place; what it leaves out:</div>`
    + said.map(x => `<div style="color:var(--orange);margin:4px 0 4px 8px">• ${_attr(x)}</div>`).join('');
  document.getElementById('modal-cmd').style.display = 'none';
  document.getElementById('modal-cancel').style.display = 'none';
  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close'; btn.className = 'action';
  btn.onclick = () => { closeModal(); document.getElementById('modal-cancel').style.display = ''; };
  document.getElementById('modal').classList.add('open');
}

// Every block of a VM, newest first, filterable, each row with its own buttons (decision A of
// 03/11). A snapshot of the state when opened: a row's button opens its confirmation in its place.
function showBlocks(resourceId) {
  const want = String(resourceId || '').toLowerCase();
  const r = (_state?.resources || []).find(x => String(x.resource_id || '').toLowerCase() === want);
  const vmName = r?.vm_name || want.split('/').pop();
  const bs = _blocksOf(r?.states);
  document.getElementById('modal').dataset.owner = '';
  document.getElementById('modal-title').textContent = `Blocks — ${vmName}`;
  document.getElementById('modal-cmd').style.display = 'none';
  document.getElementById('modal-cancel').style.display = 'none';
  const body = document.getElementById('modal-body');
  body.innerHTML = `<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap">
      <span>${Number(bs.length)} blocked IP${bs.length === 1 ? '' : 's'}, newest first</span>
      <input id="blocks-filter" type="search" placeholder="filter: IP, NSG…" aria-label="Filter the blocks"
        style="margin-left:auto;background:var(--bg2);color:var(--text);border:1px solid var(--border);border-radius:4px;padding:3px 7px;font:inherit"
        ${_on('input', 'filterBlocks')}>
    </div>
    <table style="width:100%;border-collapse:collapse;font-size:11px">
      <thead><tr style="text-align:left;color:var(--dim)"><th>IP</th><th>since</th><th>where</th><th></th></tr></thead>
      <tbody>${bs.map(s => `<tr data-filter="${_attr(`${s.ip} ${s.nsg || ''} ${s.nsg_scope || ''}`.toLowerCase())}" style="border-top:1px solid var(--border)">
        <td style="padding:5px 6px 5px 0;color:var(--text)">${_attr(s.ip)}</td>
        <td style="padding:5px 6px 5px 0;white-space:nowrap">${age(s.since)}</td>
        <td style="padding:5px 6px 5px 0">${_scopeNote(s)}${_nicNote(s, vmName)}</td>
        <td style="padding:5px 0;text-align:right;white-space:nowrap">${_blockBtns(s, vmName)}</td>
      </tr>`).join('')}</tbody>
    </table>
    <div id="blocks-none" style="display:${bs.length ? 'none' : 'block'};margin-top:6px">${bs.length ? 'Nothing matches.' : 'No active block on this VM.'}</div>`;
  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close'; btn.className = 'action';
  btn.onclick = () => { closeModal(); document.getElementById('modal-cancel').style.display = ''; };
  document.querySelector('.modal').classList.add('wide');
  document.getElementById('modal').classList.add('open');
  if (_isOor(r || { resource_id: want })) _dropWrites(body);   // GRP1
  _applyReadOnlyGuards(body);
}

function filterBlocks() {
  if (!(_target instanceof HTMLInputElement)) return;
  const q = _target.value.trim().toLowerCase();
  let shown = 0;
  document.querySelectorAll('#modal-body tr[data-filter]').forEach(tr => {
    const hit = !q || tr.dataset.filter.includes(q);
    tr.style.display = hit ? '' : 'none';
    shown += hit ? 1 : 0;
  });
  const none = document.getElementById('blocks-none');
  if (none) none.style.display = shown ? 'none' : 'block';
}

function confirmReset(vmName) { liftAsk(vmName, 'revert'); }   // LEV5: a reset lifts too

function confirmRevert(vmName) {
  // kept for backward compat (called from escalation cards, bot, etc.)
  confirmReset(vmName);
}

// A restore asks for its moment (SEC4c): the newest recovery point from before the attack
// began. The field is filled with what the server proposes (an exercise's attack_started for
// this VM, else the card's first detection); the points before it are shown, read only; the
// operator confirms, and the restore runs with --before.
let _restoreWindow = 0;     // the restore window's token: another window opened meanwhile wins
async function confirmRestore(vmName, escId) {
  const mine = String(++_restoreWindow);
  const modal = document.getElementById('modal');
  modal.dataset.owner = 'restore-' + mine;
  const title = 'Restore ' + vmName + ' from backup';
  // Ours while open, under our token and our title — a window opened meanwhile by any other
  // path (it sets its own title) is never overwritten.
  const _stillMine = () => modal.dataset.owner === 'restore-' + mine && modal.classList.contains('open')
    && document.getElementById('modal-title').textContent === title;
  document.getElementById('modal-title').textContent = title;
  const body = document.getElementById('modal-body');
  body.innerHTML = '<div style="color:var(--dim)">Reading what the restore would take (nothing is changed)…</div>';
  document.getElementById('modal-cmd').style.display = 'none';
  document.getElementById('modal-cancel').style.display = '';
  const btn = document.getElementById('modal-confirm');
  btn.style.display = '';
  btn.textContent = '🔄 Restore';
  btn.className = 'primary';
  btn.disabled = true;
  document.getElementById('modal').classList.add('open');
  let d;
  try {
    d = await (await fetch(`/api/restore/plan/${_seg(vmName)}?escalation=${_seg(escId)}`)).json();
  } catch (e) { if (_stillMine()) body.textContent = '✗ ' + e.message; return; }
  // Closed, or another window opened while the plan was read: it is not this one's to fill.
  if (!_stillMine()) return;
  if (d.error && !d.why) { body.textContent = '✗ ' + d.error; return; }
  body.innerHTML = `
    <div style="margin-bottom:6px;color:var(--text)">Restore to the newest recovery point from before…</div>
    <input id="restore-before" type="text" value="${_attr(d.before)}" placeholder="2026-10-29T08:00:00+00:00"
      style="width:100%;font-family:var(--font);background:var(--bg2);color:var(--text);border:1px solid var(--border);padding:4px 6px">
    <div id="restore-why" style="color:var(--dim);font-size:11px;margin-top:4px">${_attr(d.why)}</div>
    <div id="restore-warning" style="color:var(--orange);font-size:11px;margin-top:4px">${d.warning ? '⚠ ' + _attr(d.warning) : ''}</div>
    ${d.bounds ? `<div id="restore-bounds" style="color:var(--dim);font-size:11px;margin-top:4px">${_attr(d.bounds)}</div>` : ''}
    <div style="margin-top:6px"><button class="action" ${_on('click', 'restorePoints', vmName, escId)} style="font-size:10px;padding:2px 7px">↺ Points before this moment</button></div>
    <div id="restore-points" style="margin-top:8px;font-size:11px"></div>
    <div style="color:var(--dim);font-size:11px;margin-top:8px">~20 min, the VM offline meanwhile. Glorfindel releases the isolation once the restore is done.</div>
    ${d.code_asked ? `<div style="margin-top:10px;color:var(--text)">Type the VM's name, then the one-time code your app shows (TOT1). The restore executor checks them — never this page.</div>
    <input id="restore-vm" type="text" autocomplete="off" spellcheck="false" aria-label="The VM's name"
      style="width:100%;margin-top:4px;font-family:var(--font);background:var(--bg2);color:var(--text);border:1px solid var(--border);padding:4px 6px">
    <input id="restore-code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="6 digits" aria-label="The one-time code"
      style="width:8em;margin-top:4px;font-family:var(--font);background:var(--bg2);color:var(--text);border:1px solid var(--border);padding:4px 6px">` : ''}`;
  _renderRestorePoints(d);
  btn.disabled = false;
  btn.onclick = () => {
    const before = document.getElementById('restore-before').value.trim();
    if (!before) { toast('✗ Give the moment to restore before'); return; }
    // TOT1: the name and the code typed, carried as typed — the executor alone judges them.
    const typed = d.code_asked ? { vm: document.getElementById('restore-vm').value.trim(),
                                   code: document.getElementById('restore-code').value.trim() } : {};
    if (d.code_asked && (!typed.vm || !typed.code)) { toast("✗ Type the VM's name and the one-time code"); return; }
    closeModal();
    doRestore(vmName, escId, before, typed);
  };
}

function _renderRestorePoints(d) {
  const el = document.getElementById('restore-points');
  if (!el) return;
  if (d.error) { el.innerHTML = `<div style="color:var(--red)">✗ ${_attr(d.error)}</div>`; return; }
  if (d.points_error) { el.innerHTML = `<div style="color:var(--orange)">Recovery points unreadable: ${_attr(d.points_error)}</div>`; return; }
  const points = Array.isArray(d.points) ? d.points : [];
  if (!d.moment) { el.innerHTML = '<div style="color:var(--dim)">Give a moment to see the points before it.</div>'; return; }
  if (!points.length) { el.innerHTML = `<div style="color:var(--red)">No recovery point before ${_attr(d.moment)}: the restore would be refused.</div>`; return; }
  el.innerHTML = `<div style="color:var(--dim);margin-bottom:3px">Recovery points before ${_attr(d.moment)} (read only):</div>`
    + points.slice(0, 8).map((p, i) => `<div style="color:${i === 0 ? 'var(--green)' : 'var(--text)'}">${_attr(p.time)}${p.vault_tier ? ' · vault tier' : ''}${p.during_incident ? ' · <span style="color:var(--orange)">taken during the incident</span>' : ''}${i === 0 ? ' ← restored' : ''}</div>`).join('');
  const w = document.getElementById('restore-warning');
  if (w) w.textContent = d.warning ? '⚠ ' + d.warning : '';
}

async function restorePoints(vmName, escId) {
  const input = document.getElementById('restore-before');
  if (!(input instanceof HTMLInputElement)) return;
  const el = document.getElementById('restore-points');
  if (el) el.textContent = 'Reading…';
  try {
    const d = await (await fetch(`/api/restore/plan/${_seg(vmName)}?escalation=${_seg(escId)}&before=${encodeURIComponent(input.value.trim())}`)).json();
    _renderRestorePoints(d);
  } catch (e) { if (el) el.textContent = '✗ ' + e.message; }
}

function confirmAck(escId) {
  openModal(
    'Acknowledge escalation',
    'Mark this escalation as resolved. No action will be taken on Azure.',
    `glorfindel ack ${escId.slice(0, 8)}`,
    '✓ Acknowledge',
    'action',
    () => doAck(escId),
  );
}

async function doRevert(vmName, door = '') {
  if (_guardReadOnly()) return;
  toast('↩️ Reverting ' + vmName + '…');
  _pendingActions.add(vmName); renderInfra();
  try {
    const r = await _post(`/api/action/revert/${_seg(vmName)}${door ? '?door=' + encodeURIComponent(door) : ''}`);
    const d = await _settled(await r.json());
    if (d.ok) toast('✓ Revert complete — ' + vmName + (d.gone ? ' (VM deleted)' : d.left ?': the rules said stay in place' : ' is clean') + _liftSaid(d),
                    d.said ? 12000 : 3000);
    else if (d.capability_gap) toast('✗ ' + d.error, 8000);
    else toast('✗ Revert failed: ' + _liftFailed(d), d.said ? 15000 : 10000);
  } catch (e) { toast('✗ ' + e.message); }
  finally { _pendingActions.delete(vmName); refreshState(); }
}

async function doSnapshot(vmName) {
  if (_guardReadOnly()) return;
  toast('📸 Snapshot started for ' + vmName + ' — check RSV for job status');
  try {
    const r = await _post(`/api/action/snapshot/${_seg(vmName)}`);
    const d = await _settled(await r.json());
    if (d.error) toast('✗ Snapshot failed: ' + d.error);
    else refreshState();  // triggers re-render with snapshotInProgress badge
  } catch (e) { toast('✗ ' + e.message); }
}

async function refreshAuditVm(vmName) {
  toast('↺ Refreshing backup info…');
  try {
    const r = await fetch(`/api/audit/${_seg(vmName)}`);
    const d = await r.json();
    if (d.error) { toast('✗ ' + d.error); return; }
    if (!_auditData) _auditData = { audits: [] };
    const idx = (_auditData.audits || []).findIndex(
      a => a.resource_id === d.resource_id || a.asset_name === vmName);
    if (idx >= 0) _auditData.audits[idx] = d;
    else { _auditData.audits = _auditData.audits || []; _auditData.audits.push(d); }
    renderInfra();
    toast('✓ Backup info updated');
  } catch (e) { toast('✗ ' + e.message); }
}

async function doRestore(vmName, escId, before, typed = {}) {
  if (_guardReadOnly('confirmRestore')) return;
  try {
    // The card's restore (SEC1): the server checks the card — never an anchored one — and
    // the moment (SEC4c). A refusal of the command itself comes back on the card.
    const d = await (await _post(`/api/action/restore/${_seg(vmName)}`, { escalation: escId, before, ...typed })).json();
    if (d.error) { toast('✗ Restore refused: ' + d.error, 8000); return; }
    toast('🔄 Restore requested for ' + vmName + ' before ' + d.before + (typed.code ? ' — the executor checks the code;' : ' —') + ' a refusal shows on the card', 8000);
  } catch (e) {
    toast('✗ ' + e.message);
  }
}

// ── Observation: what to judge, and the week's count ───────────────────────────
// The operator's daily task during an observation (docs/observation.md): give each
// decision card a verdict. The list holds the last 7 days' cards without one — pending
// or acknowledged —, exercises marked (H-1); the tab's badge counts them, the overview
// shows what `glorfindel report` counts.

let _toJudge = [];

async function refreshObservation() {
  const cards = await _toJudgeNow();
  if (cards) _takeToJudge(cards);
}
// The cards to judge as the server says them now, or null: an error, a refusal, an answer without
// its cards — never the list read before taken for it (JUG3: a batch writes only on a list read again).
async function _toJudgeNow() {
  try {
    const r = await fetch('/api/to-judge?since=7d');
    if (!r.ok) return null;
    const q = await r.json();
    return q && Array.isArray(q.cards) ? q.cards : null;
  } catch (e) { return null; }
}
function _takeToJudge(cards) {
  _toJudge = cards; renderToJudge(); _escWindowAgain(); Console.setJudgeCount(cards.length);
}

// VP1c (#920): the card's time carries no time zone, or cannot be read — kept in the list whatever the
// period, never dated by a guess (escalations.to_judge, `time_unreadable`).
const _UNTIMED = 'The card\'s time carries no time zone, or cannot be read: when it fired is not known, and never guessed. It stays here, whatever the period, for you to judge.';
// JUG3: the list redraws every 30 s (refreshObservation): what is being typed stays, and where.
// A note to a card keeps its text; the field the operator is in keeps the focus and the caret — on a
// phone, a field redrawn under the finger closes the keyboard. The batch's note keeps its text by
// itself (_batch.<where>.note): only its focus is put back, never an old text.
function _typed(root) {
  const a = document.activeElement;
  const into = a instanceof HTMLInputElement && a.type !== 'checkbox' && a.id && root.contains(a)
    ? [a.id, a.selectionStart, a.selectionEnd] : null;
  const notes = [...root.querySelectorAll('input[id^="judge-note-"]')].filter(i => i.value).map(i => [i.id, i.value]);
  return { into, notes };
}
function _retype(root, typed) {
  for (const [id, v] of typed.notes) {
    const i = document.getElementById(id);
    if (i && root.contains(i)) i.value = v;
  }
  const i = typed.into && document.getElementById(typed.into[0]);
  if (i && root.contains(i)) {
    i.focus({ preventScroll: true });
    try { i.setSelectionRange(typed.into[1], typed.into[2]); } catch (e) {}
  }
}

// GRD1 (review of Driver): TO JUDGE on the cards the action breaker held, from its line in GUARDRAILS —
// those of its envelope (the fleet's, the exercises'); « show all ✕ » lets go. The count, the phone's badge and
// the default tab stay on the whole list: a filter hides nothing from what waits.
let _judgeHeld = '';
function _judgeShown() {
  if (!_judgeHeld) return _toJudge;
  // DJA1b: the count that held it (`breaker_envelope`: an exercise on the sentinel of production, the real's).
  return _toJudge.filter(c => c.escalation_type === 'action_breaker'
    && (c.breaker_envelope || (c.exercise ? 'exercise' : 'real')) === _judgeHeld);
}
function showHeld(envelope) {
  if (envelope !== 'real' && envelope !== 'exercise') return;
  _judgeHeld = envelope;
  for (const id of [..._batch.list.picked]) if (!_judgeShown().some(c => c.id === id)) _batch.list.picked.delete(id);
  renderToJudge();
  mobileTab('judge');                            // a phone: its tab To judge
  document.getElementById('judge-head')?.scrollIntoView({ block: 'nearest' });
}
function clearJudgeFilter() { _judgeHeld = ''; renderToJudge(); }
function _judgeFilterChip(n) {
  if (!_judgeHeld) return '';
  return `<div class="judge-filter">held by the action breaker${_judgeHeld === 'exercise' ? ' (exercises)' : ''} · ${Number(n)} of ${Number(_toJudge.length)} <button type="button" class="action" ${_on('click', 'clearJudgeFilter')}>show all ✕</button></div>`;
}

function renderToJudge() {
  const list = document.getElementById('judge-list');
  const typed = list ? _typed(list) : null;
  const count = document.getElementById('judge-count');
  if (!list) return;
  if (count) count.textContent = _toJudge.length ? `· ${_toJudge.length}` : '';
  _showMobileTab();                              // the phone's default tab and its badge (MOB4)
  const shown = _judgeShown();
  if (!shown.length) {
    list.innerHTML = _judgeFilterChip(0) + (_judgeHeld
      ? '<div class="judge-empty">No card the action breaker held is still to judge.</div>'
      : '<div class="judge-empty">Nothing to judge — every recommendation of the last 7 days has a verdict.</div>') + _batchPanel('list');
    _retype(list, typed);
    return;
  }
  // JUG3: a card checked and gone from the list (judged elsewhere, older than 7 days) is let go.
  for (const id of [..._batch.list.picked]) if (!shown.some(c => c.id === id)) _batch.list.picked.delete(id);
  const allPicked = _batch.list.picked.size === shown.length;
  // JUG7: the repeated cards on one line (judge_group.js) — a group where its first card is, its cards under it if
  // unfolded, a card alone as it is; ?card= unfolds its group.
  _judgeGroupFocus(shown, _focusCard);
  list.innerHTML = _judgeFilterChip(shown.length) + `<label class="judge-all" ${_on('click', 'stop')}><input type="checkbox"${allPicked ? ' checked' : ''} ${_on('change', 'pickAllJudge')}> select all</label>`
    + _judgeGroups(shown).map(([k, cs]) => _judgeGroupHead(k, cs, _batch.list.picked) + _judgeGroupIn(k, cs.length, cs.map(c => {
      // JUG6 (« La même carte partout »): the card as its VM's window draws it (judge_card.js) — its question, its
      // answers, « ▸ more » for the rest; a click on the line opens that window, on it (openJudgeLine).
      return _jcHtml(c, 'list', { line: true, pick: 'pickJudge', picked: _batch.list.picked.has(c.id),
        focus: c.id === _focusCard, vmName: _ownTile(c) || String(c.resource_id || '').split('/').pop() });
    }).join(''))).join('') + _batchPanel('list');
  list.querySelectorAll('input[data-some]').forEach(i => { i.indeterminate = true; });   // a group's box, half checked
  _retype(list, typed);
  // ?card=<id>: scrolled to once, the first time it is in the list.
  if (_focusCard && document.getElementById('judge-' + _focusCard)) {
    document.getElementById('judge-' + _focusCard).scrollIntoView({ block: 'nearest' });
    _focusCard = null;
  }
}

// ── Judging several cards at once (JUG3, #980, Jonathan 20/11 on a mockup) ─────────────────
// Cards checked in TO JUDGE, or in a VM's window (« details », JUG6), then one verdict and one note for
// all — or, JUG6, one Ack (seen, judged later) or one Skip (never judged) for all. Each card gets exactly what its own button gives it — its verdict and the note, then its
// acknowledgement (16/10) —, one card after the other: its own verdict, so the precision, the rate
// of wrong isolations and the memory stay true. Never an action: no « Approve & execute », never a
// verdict proposed (VP1) confirmed in the operator's place. Before anything is written, a summary
// (the count by rule, the note); a card that fails is said, card by card, and the others go on: it
// stays checked, to try again (decisions 1 and 4 of 20/11).
const _VERDICTS = ['right', 'wrong', 'unsure'];
// JUG6: what a batch may give besides a verdict — never one: an Ack keeps the card to judge, a Skip takes it out.
const _BATCH_GESTURES = [..._VERDICTS, 'ack', 'skip'];
function _batchSaid(verdict, cause) {
  return verdict === 'ack' ? 'acknowledged' : verdict === 'skip' ? 'skipped' : _verdictSaid({ verdict, verdict_cause: cause });
}
// VRD1: why a « wrong », for each card — « too strong » only when every card checked made a gesture.
const _CAUSES = ['false_alarm', 'too_strong'];
const _batch = {
  list:  { picked: new Set(), ask: null, result: null, note: '', running: '' },
  // A VM's window (« details », JUG6): its cards checked — what each became is the window's own (_escWin.given).
  group: { picked: new Set(), ask: null, result: null, note: '', running: '' },
};
// JUG4 (Jonathan 29/11, « Seul après 10 s, toujours »): a batch's outcome leaves by itself after _BATCH_SHOWN_MS,
// whatever it says (a card not judged stays checked in the list), or at its ✕ — never an outcome of before over a new
// one: the timer clears only the outcome it was set for.
const _BATCH_SHOWN_MS = 10000;
function _batchShow(where, result) {
  const B = _batch[where];
  B.result = result;
  setTimeout(() => { if (B.result === result) { B.result = null; _batchRender(where); } }, _BATCH_SHOWN_MS);
}
// One batch at a time for the page: the list's and the group's window never judge at once (the same
// cards could be in both).
function _batchRunning() { return !!(_batch.list.running || _batch.group.running); }
function _batchCard(id) { return _toJudge.find(c => c.id === id) || _escById[id] || null; }
function _batchRule(c) { return String((c && (c.rule_name || c.action || c.escalation_type)) || 'no rule'); }
function _batchLabel(c) {
  if (!c) return '?';
  const t = _targetOf(c);
  const on = t ? (t.name || _TARGET_KINDS[t.kind] || '') : (c.resource_id || '').split('/').pop();
  // The id's first 8 characters (as `glorfindel pending` shows them): two cards of one action on one VM
  // told apart in the outcome.
  return `${c.action ? actionLabelVerb(c.action) : escTitle(c)}${on ? ' — ' + on : ''} · ${String(c.id || '').slice(0, 8)}`;
}
// The VM's window only while it is the one open: closed during a batch, another window is never written.
function _batchRender(where) { where === 'group' ? _escWindowAgain() : renderToJudge(); }
function _batchPanel(where) {
  const B = _batch[where];
  const parts = [];
  if (B.result) {
    const v = _batchSaid(B.result.verdict, B.result.cause), how = B.result.verdict;
    parts.push(`<div class="judge-batch-result"><button type="button" class="judge-result-x" ${_on('click', 'closeBatchResult', where)} title="Close" aria-label="Close">✕</button>${B.result.lines.map(l => l.state === 'ok'
      ? (how === 'ack' ? `<div class="r-ok">✓ ${_attr(l.label)}: acknowledged · still to judge</div>`
        : how === 'skip' ? `<div class="r-ok">↷ ${_attr(l.label)}: skipped · no verdict${l.note ? ' · note kept' : ''}</div>`
        : `<div class="r-ok">✓ ${_attr(l.label)}: ${_attr(v)}${l.note ? ' · note kept' : ''} · acknowledged</div>`)
      : l.state === 'unacked'
      ? `<div class="r-warn">⚠ ${_attr(l.label)}: judged ${_attr(v)}, not acknowledged — ${_attr(l.why)} (Ack it on its tile)</div>`
      : l.state === 'noted'
      ? `<div class="r-warn">⚠ ${_attr(l.label)}: ${how === 'ack' ? 'acknowledged' : how === 'skip' ? 'skipped' : 'judged ' + _attr(v)} — the watch says: ${_attr(l.why)}</div>`
      : l.state === 'gone'
      ? `<div class="r-warn">↷ ${_attr(l.label)}: left as it was — no longer to judge (judged elsewhere since the summary?)</div>`
      : `<div class="r-bad">✗ ${_attr(l.label)}: not ${how === 'ack' ? 'acknowledged' : how === 'skip' ? 'skipped' : 'judged'} — ${_attr(l.why)} (still checked)</div>`).join('')}</div>`);
  }
  if (B.running) parts.push(`<div class="judge-bar" ${_on('click', 'stop')}><b>${_attr(B.running)}</b></div>`);
  else if (B.ask) {
    const n = B.ask.ids.length, byRule = new Map();             // a Map: any rule's name a key (__proto__ too)
    B.ask.ids.forEach(id => { const r = _batchRule(_batchCard(id)); byRule.set(r, (byRule.get(r) || 0) + 1); });
    // JUG6: what each gesture does, said before anything is written — an Ack and a Skip are never a verdict.
    const k = B.ask.verdict, cards = `${Number(n)} card${n > 1 ? 's' : ''}`;
    const ask = k === 'ack' ? `Acknowledge ${cards}? Seen, never judged: they stay to judge.`
      : k === 'skip' ? `Skip ${cards}? Never judged: they leave To judge, counted not judged.`
      : `Judge ${cards} ${_batchSaid(k, B.ask.cause)}?`;
    const go = k === 'ack' ? `Acknowledge ${Number(n)}` : k === 'skip' ? `Skip ${Number(n)}` : `Judge ${Number(n)} ${_batchSaid(k, B.ask.cause)}`;
    parts.push(`<div class="judge-confirm" ${_on('click', 'stop')}>
      <div class="judge-confirm-t">${_attr(ask)}</div>
      <div>${[...byRule.entries()].map(([r, k]) => `${Number(k)} × ${_attr(r)}`).join(' · ')}</div>
      <div class="judge-confirm-note">${k === 'ack' ? 'an Ack keeps no note' : B.ask.note ? 'note: ' + _attr(B.ask.note) : 'no note'}</div>
      <div class="judge-confirm-row"><button class="action" ${_on('click', 'runBatch', where)}>${_attr(go)}</button><button class="action" ${_on('click', 'cancelBatch', where)}>Cancel</button></div>
    </div>`);
  } else if (B.picked.size) {
    const rules = new Set([...B.picked].map(id => _batchRule(_batchCard(id))));
    parts.push(`<div class="judge-bar" ${_on('click', 'stop')}>
      ${rules.size > 1 ? `<div class="judge-mixed">⚠ ${Number(rules.size)} rules in the selection</div>` : ''}
      <b>${Number(B.picked.size)} selected</b>
      <input id="judge-batch-note-${where}" placeholder="one note for all (optional)" maxlength="300" value="${_attr(B.note)}" ${_on('input', 'batchNote', where)}>
      <button class="action judge-clear" ${_on('click', 'clearBatch', where)}>clear</button>
      <div class="judge-bar-acts"><span class="jb-grp">
        <button class="action" title="The recommendation was right, for each" ${_on('click', 'askBatch', where, 'right')}>✓ Right</button>
        <button class="action" style="color:var(--red)" title="Wrong: a false alarm — nothing happened, for each" ${_on('click', 'askBatch', where, 'wrong', 'false_alarm')}>✗ False alarm</button>
        ${[...B.picked].every(id => (_batchCard(id) || {}).gesture) ? `<button class="action" style="color:var(--red)" title="Wrong: the signal was real, the action too strong, for each" ${_on('click', 'askBatch', where, 'wrong', 'too_strong')}>✗ Too strong</button>` : ''}
        <button class="action" style="color:var(--dim)" title="Can't tell with what is known, for each" ${_on('click', 'askBatch', where, 'unsure')}>? Unsure</button>
      </span><span class="jb-grp">
        <button class="action" title="Acknowledged, never judged: they stay to judge" ${_on('click', 'askBatch', where, 'ack')}>⏸ Ack</button>
        <button class="action jc-skip" title="Never judged: they leave To judge, counted not judged — never a verdict" ${_on('click', 'askBatch', where, 'skip')}>↷ Skip</button>
      </span></div>
    </div>`);
  }
  return parts.join('');
}
// One card, as its own button does it (judgeCard): its verdict, the note and its acknowledgement in one request
// (FS1i r1: one request a card, never two) — its answer read, a refusal said; the watch's failure to acknowledge
// a card it judged said apart (`unacked`), never told done.
async function _judgeOne(id, verdict, note, cause) {
  try {
    const d = await _asked(`/api/escalations/${_seg(id)}/verdict`, { verdict, note, cause: cause || '', ack: true });
    if (d.error) return { state: 'fail', why: String(d.error) };
    if (d.unacked) return { state: 'unacked', why: String(d.unacked) };
    if (d.receipt_note) return { state: 'noted', why: String(d.receipt_note) };
  } catch (e) { return { state: 'fail', why: String(e.message || e) }; }
  return { state: 'ok' };
}
// JUG6: one card by the batch's gesture — a verdict (_judgeOne), an Ack, or a Skip (its note with it).
async function _gestureOne(id, how, note, cause) {
  if (_VERDICTS.includes(how)) return _judgeOne(id, how, note, cause);
  try {
    const d = how === 'skip' ? await _asked(`/api/escalations/${_seg(id)}/skip`, { note }) : await _asked(`/api/action/ack/${_seg(id)}`);
    if (d.error) return { state: 'fail', why: String(d.error) };
    if (d.receipt_note) return { state: 'noted', why: String(d.receipt_note) };
  } catch (e) { return { state: 'fail', why: String(e.message || e) }; }
  return { state: 'ok' };
}
async function _runBatch(where) {
  const B = _batch[where];
  if (!B.ask) return;
  if (_batchRunning()) { toast('⏳ A batch is being judged: wait for its end'); return; }
  const { verdict, note, ids, cause } = B.ask;
  B.ask = null;
  // The list read again first: a verdict given since the summary (the bot, another tab) is never
  // written over — the server takes a second verdict, as a card's own button does. Not read again
  // (an error, a refusal): nothing is written, each card said and left checked.
  B.running = 'Reading the list again…';
  _batchRender(where);
  const fresh = await _toJudgeNow();
  if (fresh) _takeToJudge(fresh);
  const lines = [];
  for (const [k, id] of ids.entries()) {                         // one after the other, never at once
    B.running = `Judging ${k + 1} of ${ids.length}…`;
    _batchRender(where);
    const label = _batchLabel(_batchCard(id));
    if (!fresh) { lines.push({ id, label, note: !!note, state: 'fail', why: 'the list could not be read again' }); continue; }
    if (!_toJudge.some(c => c.id === id)) { lines.push({ id, label, note: !!note, state: 'gone' }); continue; }
    lines.push({ id, label, note: !!note && verdict !== 'ack', ...(await _gestureOne(id, verdict, note, cause)) });
  }
  B.running = '';
  B.picked = new Set(lines.filter(l => l.state === 'fail').map(l => l.id));   // the failed ones, to try again
  // The note goes with this batch only: kept for a retry of the failed ones, never for the next batch.
  if (!B.picked.size) B.note = '';
  const said = _batchSaid(verdict, cause), done = verdict === 'ack' || verdict === 'skip' ? said : 'judged ' + said;
  if (where === 'group') for (const l of lines) if (['ok', 'unacked', 'noted'].includes(l.state)) _escWin.given[l.id] = done;
  _batchShow(where, { verdict, cause, lines });                  // JUG4: shown, then gone by itself
  const ok = lines.filter(l => ['ok', 'unacked', 'noted'].includes(l.state)).length;
  const warned = lines.some(l => l.state === 'noted');      // FS1i r3: the watch's note, never a ✓ alone
  toast(ok === lines.length && !warned ? `✓ ${ok} card${ok > 1 ? 's' : ''} ${done}` : ok === lines.length
        ? `⚠ ${ok} card${ok > 1 ? 's' : ''} ${done} — the watch says more: see the list` : `⚠ ${ok} of ${lines.length} ${done} — see the list`);
  _batchRender(where);
  await refreshState();                 // the verdicts given, on the tiles (and the window's lines)
  await refreshObservation();           // the list, and the window of the group redrawn on it
}

// VP1 (#615): the verdict proposed on an exercise card — the detection the drill expected
// (its rule, on its target, within its delay after T0). Never a verdict given: the card stays to judge
// until the operator confirms it (it becomes their verdict) or refuses it (gone, never proposed again).
// An exercise card without one says why. On the detection only: the decision stays to judge.
// Its Confirm and Refuse sit under the line, never in it: the line is cut at two lines, and a
// proposal of an ordinary length put them below the cut — hidden in the list, at any width (MOB5).
function _proposedLine(c, where) {
  where = where === 'w' ? 'w' : 'list';                  // JUG6: the card's place, its note's field
  if (!c || !c.exercise) return '';
  const p = c.proposed_verdict;
  if (p && typeof p === 'object') {
    const after = Number(p.after_s), within = Number(p.within_s);
    return `<div class="judge-why" style="-webkit-line-clamp:2;color:var(--green)" title="The drill ${_attr(p.drill)} expected this detection: rule ${_attr(p.rule)}, on its target, within ${within} s of the run's T0. Only the detection is compared: confirm only if the action was proportionate too.">⚖ proposed: <b>${_attr(p.verdict)}</b> — the detection the drill ${_attr(p.drill)} expected (rule ${_attr(p.rule)}, its target, ${after} s after T0 ≤ ${within} s); the decision stays yours</div>
      <div class="judge-proposed" ${_on('click', 'stop')}><button class="action" style="color:var(--green)" title="It becomes your verdict" ${_on('click', 'confirmProposedIn', where, c.id)}>✓ Confirm ${_attr(p.verdict)}</button>
      <button class="action" style="color:var(--dim)" title="The proposal is erased, never made again; the card stays to judge" ${_on('click', 'refuseProposed', c.id)}>✗ Refuse</button></div>`;
  }
  if (c.proposed_refused && typeof c.proposed_refused === 'object') {
    return `<div class="judge-why" style="-webkit-line-clamp:1;color:var(--dim)">⚖ proposed verdict refused — yours to judge</div>`;
  }
  const w = c.proposed_why;
  if (w && typeof w === 'object') {
    return `<div class="judge-why" style="-webkit-line-clamp:1;color:var(--dim)" title="${_attr(w.code)}">⚖ no proposed verdict: ${_attr(w.said)}</div>`;
  }
  return '';
}

async function confirmProposed(escId, noteId) {
  const note = (document.getElementById(noteId || 'judge-note-' + escId)?.value || '').trim();
  try {
    // As any verdict: one click, the card acknowledged — in the same request (FS1i r1).
    const d = await _asked(`/api/escalations/${_seg(escId)}/proposed/confirm`, { note, ack: true });
    if (d.error) { toast('✗ ' + d.error); return; }
    toast(_stateSaid(`✓ Proposed verdict confirmed (${d.verdict})` + (d.unacked ? ` — ⚠ not acknowledged: ${d.unacked}` : ''), d),
          d.unacked || d.receipt_note ? 8000 : 3000);
    refreshObservation();
    refreshState();
  } catch (e) {
    toast('✗ ' + e.message);
  }
}

async function refuseProposed(escId) {
  try {
    const d = await _asked(`/api/escalations/${_seg(escId)}/proposed/refuse`, {});
    if (d.error) { toast('✗ ' + d.error); return; }
    toast(_stateSaid('Proposed verdict refused — the card stays to judge', d), d.receipt_note ? 8000 : 3000);
    refreshObservation();
  } catch (e) {
    toast('✗ ' + e.message);
  }
}

// VRD1 (#1285): a « wrong » says why — a false alarm (nothing happened), or an action too strong (the signal was real,
// the gesture too strong), offered only on a card that made a gesture (`gesture`, escalations.to_judge: the store
// refuses it on any other). The same answers wherever a card is judged — JUG6: one card, drawn one way
// (judge_card.js, _jcAnswers) —, each sending the card's id, the verdict and the cause.
const _CAUSE_SAID = { false_alarm: 'false alarm', too_strong: 'too strong' };
// The verdict as a card says it once judged: « wrong · false alarm », else the verdict alone (a wrong of before
// VRD1 has no cause, and reads as it did).
function _verdictSaid(e) {
  const cause = e.verdict === 'wrong' && Object.hasOwn(_CAUSE_SAID, e.verdict_cause || '') ? _CAUSE_SAID[e.verdict_cause] : '';
  return String(e.verdict || '') + (cause ? ' · ' + cause : '');
}

async function judgeCard(escId, verdict, cause, noteId) {
  const note = (document.getElementById(noteId || 'judge-note-' + escId)?.value || '').trim();
  try {
    // One click: a judged card is also acknowledged, so the next detection opens a new
    // card to judge instead of piling onto this one (Jonathan, 16/10) — in the same request (FS1i r1).
    const d = await _asked(`/api/escalations/${_seg(escId)}/verdict`, { verdict, note, cause: cause || '', ack: true });
    if (d.error) { toast('✗ ' + d.error); return; }
    toast(_stateSaid(({ right: '✓ Marked right', wrong: '✗ Marked wrong', unsure: '? Marked unsure' }[verdict] || '✓') + (Object.hasOwn(_CAUSE_SAID, cause || '') ? ' · ' + _CAUSE_SAID[cause] : '')
          + (d.unacked ? ` — ⚠ not acknowledged: ${d.unacked}` : ''), d), d.unacked || d.receipt_note ? 8000 : 3000);
    refreshObservation();
    refreshState();
  } catch (e) {
    toast('✗ ' + e.message);
  }
}

// The toast's second argument is how long it stays, in ms — never a flag (FS1i r2: `true` was 1 ms, the refusal of
// the watch gone before it was painted). A refusal stays 8 s. `said`: a gesture's own answer (a rule approved or
// rejected) said first, the ack after it only when the watch refuses it; `bad`: that answer is a refusal, 8 s too.
async function doAck(escId, said = '', bad = false) {
  try {
    const d = await _asked(`/api/action/ack/${_seg(escId)}`);
    // FS1i r3 (XR): done with the watch's note on its receipt — a warning with its words, never ✓ alone.
    const ack = d.error ? (said ? ` — ⚠ not acknowledged: ${d.error}` : '✗ ' + d.error)
      : said ? (d.receipt_note ? ` — ⚠ acknowledged, the watch says: ${d.receipt_note}` : '') : _stateSaid('✓ Acknowledged', d);
    toast(said + ack, d.error || bad || d.receipt_note ? 8000 : 3000);
    refreshState();
  } catch (e) {
    toast('✗ ' + e.message);
  }
}

// Why the console's write buttons are greyed, or '' — read-only credentials, or (FS1c, the queue
// on, its default) the watch not taking the console's gestures now: its signed status
// missing, stale, read-only, or pinning another key than the console's. FS1e: or the queue off
// (EREGION_ACTION_QUEUE=0) — no gesture from the console then, never a direct call. Said as the server says it.
// FSD1, XR: `action`, the button's — Restore never goes through the queue (its own path): read-only
// credentials alone grey it. No action: the widest reason, any write's.
function _writesBlocked(action) {
  if (_state?.read_only) return 'Read-only credentials (observe-only) — write actions disabled';
  const q = _state?.queue;
  if (q && !q.ok && action !== 'confirmRestore') return 'Action queue: ' + String(q.why || 'the watch does not take the console\'s gestures');
  return '';
}

function _guardReadOnly(action) {
  const why = _writesBlocked(action);
  if (why) {
    toast('✗ ' + why, 8000);
    return true;
  }
  return false;
}

// FS1c: a write route of the queue answers at once with its request (`pending`); its receipt is
// followed here — received, accepted, then the answer the route gave before (ok, error, refused).
const _QUEUE_SAID = { waiting: 'deposited', received: 'received by the watch', accepted: 'accepted — the watch runs it' };
// every: between two reads of its receipt; span: how long, then said — ACT1b: `timeout`, no receipt yet, never a
// refusal: the watch may still apply it.
async function _settled(d, every = 1000, span = 750 * 1000) {
  if (!d || !d.pending || !d.request) return d;
  let said = '';
  // The request's life and the run's (action_queue TAKE_S + RUN_S): past it, said, never a hang.
  const until = Date.now() + span;
  for (;;) {
    if (Date.now() > until) {
      return { ...d, pending: false, timeout: true, error: `request ${String(d.request).slice(0, 8)} still ${said || 'pending'}: its receipt will say it (GET /api/queue/${String(d.request)})` };
    }
    await new Promise(res => setTimeout(res, every));
    let f;
    try { f = await (await fetch(`/api/queue/${_seg(d.request)}`)).json(); }
    catch (e) { continue; }
    // FS1f r1: the route's own note kept when the receipt says none (« Ready VMs act alone… »); the watch's,
    // kept apart too (`receipt_note`): what it could not do once the change written, said as a warning.
    if (!f.pending) return { ...d, ...f, pending: false, note: f.note || d.note || '', receipt_note: f.note || '' };
    const now = _QUEUE_SAID[f.state] || String(f.state || '');
    if (now && now !== said) { said = now; toast('⏳ Request ' + String(d.request).slice(0, 8) + ': ' + now, 4000); }
  }
}

// FS1i r3 (XR): a gesture of the local state done, with the watch's note on its receipt (`receipt_note`, what it
// could not do once the change written — as FS1f's `_modeSaid`): a warning with the watch's words, never ✓ alone.
// No note, or a refusal (its own words, said by the caller): the text as it is.
function _stateSaid(text, d) {
  const note = d && !d.error ? String(d.receipt_note || '') : '';
  return note ? '⚠ ' + String(text).replace(/^[✓✗?⚠]\s*/u, '') + ' — the watch says: ' + note : text;
}

// FS1i (#1770): a gesture on the local state — a verdict, the ack, the Skip, a rule… — asked of the watch, which
// writes it (the console mounts ~/.glorfindel read-only): the route's answer, then its receipt followed — the watch
// takes a request every second; what it answers is what the route answered before, or its refusal with its reason.
// An HTTP error said as one. `_asked` gives the answer, never the response.
async function _asked(url, body) {
  const r = await _post(url, body);
  const d = await r.json().catch(() => ({}));
  if (!r.ok && !d.error) d.error = String(d.detail || `HTTP ${r.status}`);
  return _settled(d, 500, 60 * 1000);
}

// Preventive read-only guard: disable every button that triggers an Azure write,
// named by its action (data-on-click, #257), exactly. Ack, Cmd and the rule's Approve / Reject stay active: no
// Azure write — Ack and the rule's answer are requests of the local state (FS1i), the watch writes them and its
// refusal is said in the toast; Cmd only shows a command.
const _WRITE_HANDLERS = [
  'doApproveAction', 'confirmRestore', 'doSnapshot',
  'confirmRelease', 'confirmUnblockIp', 'confirmReset', 'confirmExtendSubnet',
  'liftAsk', 'confirmKeepInQuarantine', 'confirmReleaseHold',   // LEV5: a lift, a hold, its release
  // The modals' own buttons that run the same writes.
  'approveActionAndClose', 'approveScoped', 'snapshotAndClose',
];
// GRP1: off a tile out of reach, the writes and « Review & turn on » (a mode it cannot act in) — never in the
// list above, which the read-only guard serves.
const _OOR_DROPS = [..._WRITE_HANDLERS, 'openActivation'];
function _applyReadOnlyGuards(root) {
  if (!_writesBlocked()) return;
  (root || document).querySelectorAll('button').forEach(b => {
    const action = b.getAttribute('data-on-click') || '';
    if (_WRITE_HANDLERS.includes(action)) {
      const why = _writesBlocked(action);      // FSD1, XR: each button its own path
      if (why) {
        b.disabled = true;
        b.title = why;
      }
    }
  });
}

async function doApproveAction(escId, vmName, opts) {
  if (_guardReadOnly()) return;
  opts = opts || {};
  // Block action: let the operator pick the blast radius first (this VM vs whole subnet).
  const esc = _escById[escId];
  if (esc && esc.action === 'block_suspicious_ip' && !opts.scope) {
    return showBlockScopeModal(escId, vmName, opts.ip || '');
  }
  toast('▶ Approving…');
  try {
    const qs = new URLSearchParams();
    if (opts.ip)    qs.set('ip', opts.ip);
    if (opts.scope) qs.set('scope', opts.scope);
    const url = `/api/action/approve/${_seg(escId)}` + (qs.toString() ? `?${qs}` : '');
    const r = await _post(url);
    const d = await _settled(await r.json());
    if (d.permission_denied) { toast('✗ Cannot execute: read-only credentials'); return; }
    // Parameterised action whose param is missing (e.g. pre-fix escalation with no IP) —
    // ask the operator for it and retry, preserving the chosen scope.
    if (d.needs_ip) {
      const entered = prompt(`IP to block for ${vmName}:`, '');
      if (entered && entered.trim()) return doApproveAction(escId, vmName, { ...opts, ip: entered.trim() });
      return;
    }
    if (d.capability_gap) { toast('✗ ' + d.error, 8000); return; }
    if (d.error) { toast('✗ ' + d.error, 6000); return; }
    const scopeNote = d.scope === 'subnet' ? ' — whole subnet' : '';
    // DJA1b: what the action breaker said of the approval (its incident given back, or not: an earlier trip's card).
    // ISO28 (R-A08): the VM of another VNet the bounded deny cuts too, in ISO7a's words (a toast: text, never HTML).
    const said = d.verification ? [d.verification.breaker, d.verification.same_address_note].filter(Boolean).map(String) : [];
    if (d.cli_instruction) { toast('✓ Approved — run: ' + d.cli_instruction, 5000); }
    else if (said.length) toast('✓ Action approved and executed' + scopeNote + ' — ' + said.join(' — '), 12000);
    else toast('✓ Action approved and executed' + scopeNote);
    refreshState();
  } catch (e) { toast('✗ ' + e.message); }
}

// Block blast-radius choice — operator decision at click time (not stored in the
// escalation). "vm" scopes the rule to this VM's IP; "subnet" puts one any-rule on
// the subnet NSG → blocks the IP for every VM on the subnet.
function showBlockScopeModal(escId, vmName, ip) {
  document.getElementById('modal-title').textContent = `Block scope — ${vmName}`;
  document.getElementById('modal-body').innerHTML = `
    <div style="margin-bottom:12px;color:var(--text)">Where should this IP block apply?</div>
    <div style="display:flex;flex-direction:column;gap:8px">
      <button class="action" ${_on('click', 'approveScoped', escId, vmName, 'vm', ip)}
        style="text-align:left;padding:9px 11px">
        <div style="font-weight:700;color:var(--text)">🔒 This VM only <span style="color:var(--dim);font-weight:400;font-size:10px">· default</span></div>
        <div style="color:var(--dim);font-size:11px;margin-top:2px">Rule scoped to this VM's IP — other subnet VMs are untouched.</div>
      </button>
      <button class="action" ${_on('click', 'approveScoped', escId, vmName, 'subnet', ip)}
        style="text-align:left;padding:9px 11px;border-color:color-mix(in srgb,var(--orange) 45%,var(--border))">
        <div style="font-weight:700;color:var(--orange)">⚠ Whole subnet — all VMs</div>
        <div style="color:var(--dim);font-size:11px;margin-top:2px">One any-rule on the subnet NSG — blocks this IP for every VM on the subnet, incl. future ones.</div>
      </button>
    </div>`;
  document.getElementById('modal-cmd').style.display = 'none';
  document.getElementById('modal-cancel').style.display = '';
  document.getElementById('modal-confirm').style.display = 'none';
  document.getElementById('modal').classList.add('open');
}

// ── ACT1 (#1377; Jonathan 30/11, on a mockup, « B+ »): a mode asked, said at once ─────────────────────────────
// A mode goes through the signed queue (CFG5): the watch applies it in a few seconds. Before, the window stayed open
// and silent meanwhile — « did I click? » —, and a second click deposited a second request. Now the window closes on
// the click; a toast and the tile say it is under way (« ⏳ TURNING ON »), its outcome a toast; one not applied stays
// written on the tile — the server's reason and its time — until asked again or let go (✕). One request at a time a
// VM ('' : the default mode). The decision stays the queue's: nothing changes on the watch's side.
const _modeAsk = new Map();        // a VM's name ('' the default mode) → { what, at, pending, why }
const _ASK_WORDS = {               // its pill while it goes, its toast on the click, its line when not applied
  activation: ['TURNING ON', 'Turning on autonomous response', 'Not turned on'],
  human_only: ['SETTING HUMAN-ONLY', 'Setting human-only', 'Human-only not set'],
  non_disruptive: ['SETTING NON-DISRUPTIVE', 'Setting non-disruptive', 'Non-disruptive not set'],
};
const _askWords = what => _ASK_WORDS[Object.hasOwn(_ASK_WORDS, what) ? what : 'human_only'];
function _askPending(vm) { const a = _modeAsk.get(vm); return !!(a && a.pending); }
// send(): the request's first answer (its JSON); said(d): [the toast of its outcome, how long it stays].
// ACT1b (#1381, review of Driver): no receipt in its span is no refusal — the watch may still apply it: the request
// stays under way, its pill says « NO RECEIPT YET », its lock held, its receipt read on, slower, until it comes. And
// the request is let go whatever throws (a paint, a toast): never under way until the page is reloaded.
const _ASK_AGAIN_MS = 15000;                       // past its span, a read of its receipt every 15 s
async function _askMode(vm, what, send, said) {
  if (_askPending(vm)) { toast(`⏳ ${vm || 'The default mode'}: a change is already under way — the watch applies it`); return; }
  const asked = new Date().toISOString();
  _modeAsk.set(vm, { what, at: asked, pending: true, why: '' });
  let d = null;
  try {
    toast(`⏳ ${_askWords(what)[1]} ${vm ? `for ${vm}` : 'as the default mode'} — the watch applies it`, 4000);
    _askPaint(vm);
    try { d = await _settled(await send()); }      // CFG5: through the signed queue, its receipt followed
    catch (e) { d = { error: e.message }; }
    if (d.timeout) {
      _modeAsk.set(vm, { what, at: asked, pending: true, stale: true, why: '' });
      toast(`⏳ No receipt yet for ${vm || 'the default mode'}: the watch may still apply it — ${vm ? 'its tile' : 'Config'} says it when its receipt comes`, 7000);
      _askPaint(vm);
    }
    while (d.timeout) d = await _settled({ pending: true, request: d.request }, _ASK_AGAIN_MS, Infinity);
    if (d.error) toast('✗ ' + d.error, 6000);
    else { const [text, ms] = said(d); toast(text, ms); }
    await refreshState();                          // the mode as the server says it now, before the pill goes
  } finally {
    if (!d || d.error) _modeAsk.set(vm, { what, at: new Date().toISOString(), pending: false,
                                          why: d ? String(d.error) : 'the page stopped before the watch answered — reload it to see the mode' });
    else _modeAsk.delete(vm);
    try { _askPaint(vm); } catch (e) { /* the paint that threw already said nothing more */ }
  }
}
function _askPaint(vm) { if (vm) renderInfra(); else _defaultAskPaint(); }
// The tile's pill while its request goes; the line of one not applied, its reason the server's.
function _askChip(vm) {
  const a = _modeAsk.get(vm);
  if (!a || !a.pending) return '';
  const [word, tip] = a.stale
    ? ['NO RECEIPT YET', `Asked at ${fmtTime(a.at)} — no receipt from the watch yet: it may still apply it; its receipt will say it`]
    : [_askWords(a.what)[0], `Asked at ${fmtTime(a.at)} — the watch applies it`];
  return `<span class="mode-asking${a.stale ? ' stale' : ''}" title="${_attr(tip)}"><span class="spinner" aria-hidden="true"></span>${_attr(word)}</span>`;
}
function _askLine(vm) {
  const a = _modeAsk.get(vm);
  if (!a || a.pending) return '';
  const again = vm && a.what === 'activation' ? `<button type="button" class="action" ${_on('click', 'openActivation', vm)}>Review & turn on ▸</button>` : '';
  return `<div class="mode-refused" role="status">✗ ${_attr(_askWords(a.what)[2])} (${_attr(fmtTime(a.at))}): ${_attr(a.why)}${again}`
    + `<button type="button" class="action" ${_on('click', 'letAskGo', vm)} title="Let it go" aria-label="Let it go">✕</button></div>`;
}
// A table's row, folded (a button: nothing to press within): the pill while it goes, a mark when not applied — its
// reason in its title, and in full on the tile, the row opened.
function _askRowMark(vm) {
  const a = vm ? _modeAsk.get(vm) : null;
  if (!a) return '';
  if (a.pending) return _askChip(vm);
  return `<span class="mode-refused-mark" title="${_attr(`✗ ${_askWords(a.what)[2]} (${fmtTime(a.at)}): ${a.why} — open the row`)}">✗ ${_attr(_askWords(a.what)[2].toUpperCase())}</span>`;
}
// The default mode, in Config: its menu locked while its request goes, back to the real default after; its line.
// FS1f (#1600): the default is asked through the queue whatever CFG5 — locked too while the watch does not take the
// console's gestures, or the queue off (FS1e), the server's reason in its title; the console never writes it.
function _defaultAskPaint() {
  const sel = document.getElementById('default-mode'), out = document.getElementById('default-ask');
  if (!sel || !out) return;
  const why = !_state?.read_only ? _writesBlocked() : '';
  sel.disabled = !!_state?.read_only || _askPending('') || !!why;
  if (!_state?.read_only) sel.title = why;          // read-only: its own title, from the page
  if (!_askPending('') && _state) sel.value = _state.autonomy_default || 'human_only';   // never the one not applied
  out.innerHTML = _askChip('') || _askLine('');
}

function setAutonomyMode(vmName, mode) {
  return _askMode(vmName, mode, async () => (await _post(`/api/autonomy/${_seg(vmName)}`, { mode })).json(),
                  d => [_modeSaid(d, `Mode ${mode} set for ${vmName}`), d.receipt_note ? 9000 : undefined]);
}

// ── Activation (L6): no VM leaves human-only without its readiness being shown ──
const _VERDICT = {
  ready:     ['Ready', 'var(--green)', 'The autonomous response will run as designed.'],
  reserve:   ['Ready with reserves', 'var(--orange)', 'It will run, with the limitations below. Confirm you have read them.'],
  not_ready: ['Not ready', 'var(--red)', 'Glorfindel cannot act on this VM yet. Fix the points below first.'],
};

async function openActivation(vmName) {
  if (_askPending(vmName)) { toast(`⏳ ${vmName}: a change is already under way — the watch applies it`); return; }   // ACT1
  document.getElementById('modal-title').textContent = `Autonomous response for ${vmName}`;
  const body = document.getElementById('modal-body');
  body.innerHTML = '<div style="color:var(--dim)">Checking rights and network on Azure (nothing is changed)…</div>';
  document.getElementById('modal-cmd').style.display = 'none';
  document.getElementById('modal-cancel').style.display = '';
  const confirm = document.getElementById('modal-confirm');
  confirm.style.display = 'none';
  document.getElementById('modal').classList.add('open');
  let a;
  try { a = await (await fetch(`/api/readiness/${_seg(vmName)}`)).json(); }
  catch (e) { body.textContent = '✗ ' + e.message; refreshState(); return; }
  if (a.error) { body.textContent = '✗ ' + a.error; refreshState(); return; }
  const [label, color, lead] = _VERDICT[a.verdict] || _VERDICT.not_ready;
  const rows = (a.reasons || []).map(r => {
    const c = r.level === 'not_ready' ? 'var(--red)' : r.level === 'reserve' ? 'var(--orange)' : 'var(--dim)';
    return `<li style="margin:6px 0"><span style="color:${c};font-weight:700">${r.level === 'info' ? 'Not checked' : r.level === 'reserve' ? 'Reserve' : 'Blocking'}</span> — ${_attr(r.message)}${r.fix ? `<div style="color:var(--dim);font-size:11px">Fix: ${_attr(r.fix)}</div>` : ''}</li>`;
  }).join('');
  const ack = a.verdict === 'reserve'
    ? `<label style="display:flex;gap:6px;align-items:flex-start;margin-top:8px"><input type="checkbox" id="activation-ack"> I have read the reserves and accept them for this VM.</label>` : '';
  body.innerHTML = `<div style="font-weight:700;color:${color}">${label}</div><div style="margin:4px 0 8px">${lead}</div><ul style="margin:0;padding-left:18px">${rows}</ul>${ack}`;
  if (a.verdict === 'not_ready') { refreshState(); return; }
  confirm.style.display = '';
  confirm.textContent = 'Turn on autonomous response';
  confirm.onclick = () => {
    if (a.verdict === 'reserve' && !document.getElementById('activation-ack')?.checked) {
      toast('Confirm the reserves first'); return;
    }
    closeModal();                                  // ACT1: at once — the tile says the rest
    _askMode(vmName, 'activation', async () => (await _post(`/api/activate/${_seg(vmName)}`,
                                                          { acknowledged: a.reserve_codes || [] })).json(),
             d => [_modeSaid(d, `Autonomous response on for ${vmName}`), d.receipt_note ? 9000 : undefined]);
  };
  // Cancel or click outside: the selector re-renders from the real mode.
  document.getElementById('modal-cancel').onclick = () => { closeModal(); refreshState(); };
}

function setDefaultMode(mode) {
  return _askMode('', mode, async () => (await _post('/api/config/autonomy/default', { mode }, 'PATCH')).json(),
                  d => [_modeSaid(d, `Default mode set to ${mode}`) + (d.note ? ` — ${d.note}` : ''), d.note ? 7000 : undefined]);
}

// ── Feed ───────────────────────────────────────────────────────────────────────

// Dedup escalate feed entries with same action+vm within 5s — same underlying event
const _feedDedup = new Map(); // key → {el, count, ts}
const _FEED_DEDUP_MS = 5000;
// The gate that held a decision with no action (debug line `held_by`, agent.py).
// CPT1b: a card of incomplete telemetry (CPT1) says so in the feed, never « review ».
const _HELD_BY_WORDS = { control_plane: 'control plane (detection only)', identity: 'identity (detection only)',
  // CPT1c: a reply of the journal out of the rule's schema.
  control_plane_unreadable: 'control plane, unreadable reply (detection only)',
  control_plane_incomplete: 'control plane, incomplete telemetry (detection only)' };

// CON-D: a line that is not of today, in UTC, says its day — « yesterday », or its date (10/11,
// and its year when it is not this one); a line of today, its time alone. The day and the time
// are the server's, in UTC (api.py `_feed_when`); the page compares them to its own day.
const _FEED_DAY_MS = 86400000;
function _feedWhen(entry, now) {
  const day = String(entry.day || ''), time = String(entry.time || '');
  if (!day) return '';
  const today = new Date(now).toISOString().slice(0, 10);
  const yesterday = new Date(now - _FEED_DAY_MS).toISOString().slice(0, 10);
  if (day === today) return time + ' UTC';
  if (day === yesterday) return 'yesterday ' + time;
  const year = day.slice(0, 4) === today.slice(0, 4) ? '' : '/' + day.slice(0, 4);
  return day.slice(8, 10) + '/' + day.slice(5, 7) + year + ' ' + time;
}

// CON-D: the latest on top, each line in its place by its full moment (`at`, seconds since the
// epoch): a line that arrives late — a signal pulled from Orodruin, a file read after another —
// goes below the newer ones; of two at the same moment, the one that arrived last on top. A line
// whose moment does not read goes to the bottom. Says whether the line went on top.
function _feedPlace(list, el, entry) {
  const at = Number(entry.at);
  el._at = entry.at != null && Number.isFinite(at) ? at : -Infinity;
  el._when = { day: entry.day, time: entry.time };
  for (const row of list.children) {
    if (row._at <= el._at) { list.insertBefore(el, row); return list.firstElementChild === el; }
  }
  list.appendChild(el);
  return list.firstElementChild === el;
}

// Past midnight UTC, the lines of the page say their day again: today's become yesterday's.
let _feedDay = new Date().toISOString().slice(0, 10);
function _feedRelabel() {
  const now = Date.now(), day = new Date(now).toISOString().slice(0, 10);
  if (day === _feedDay) return;
  _feedDay = day;
  for (const row of document.getElementById('feed-list').children) {
    const ts = row.querySelector('.feed-ts');
    if (ts && row._when) ts.textContent = _feedWhen(row._when, now);
  }
}
setInterval(_feedRelabel, 60000);

function appendFeedEntry(entry) {
  const list = document.getElementById('feed-list');
  const el = document.createElement('div');
  el.className = 'feed-entry';

  const ts = _feedWhen(entry, Date.now());
  const full = entry.day ? `${String(entry.day)} ${String(entry.time)} UTC` : String(entry.timestamp || '');

  if (entry.escalate) {
    const key = `${entry.action || entry.held_by || ''}|${entry.vm || ''}`;
    const now = Date.now();
    const hit = _feedDedup.get(key);
    if (hit && (now - hit.ts) < _FEED_DEDUP_MS) {
      hit.count++;
      hit.ts = now;
      const pctEl = hit.el.querySelector('.feed-pct');
      if (pctEl) {
        const pct = entry.confidence ? Math.round(entry.confidence * 100) + '%' : '';
        pctEl.textContent = pct ? `${pct} ×${hit.count}` : `×${hit.count}`;
      }
      return; // suppress duplicate row
    }
    _feedDedup.set(key, { el, count: 1, ts: now });
    // prune stale keys
    for (const [k, v] of _feedDedup) {
      if (now - v.ts > _FEED_DEDUP_MS * 4) _feedDedup.delete(k);
    }
  }

  if (entry.type === 'signal') {
    const cls = 'ev-' + entry.event;
    const icons = {
      attack_started: '▶',
      detection: '✓',
      detection_timeout: '⚠',
      recovery_complete: '↺',
      recovery_failed: '✗',
    };
    const icon = icons[entry.event] || '·';
    el.innerHTML = `
      <span class="feed-ts" title="${_attr(full)}">${_attr(ts)}</span>
      <span class="feed-event ${_attr(cls)}">${icon} ${_attr(entry.event)}</span>
      <span class="feed-meta">${_attr(entry.ttp || '')} ${_attr(entry.vm || '')}</span>`;
  } else {
    const icon = entry.escalate ? '🚨' : entry.verified ? '✓' : entry.verified === false ? '✗' : '⚡';
    // Red for a recommendation to isolate or block; a snapshot or a hold is not an alarm.
    const disruptive = ['isolate_vm', 'block_suspicious_ip'].includes(entry.action);
    const cls  = entry.escalate ? (disruptive ? 'act-esc' : 'act-warn')
               : entry.verified ? 'act-ok' : entry.verified === false ? 'act-err' : 'act-run';
    // A detection-only decision (AL1, C2) has no action: say what held it.
    const label = entry.escalate
      ? 'escalate → ' + (entry.action || _HELD_BY_WORDS[entry.held_by] || 'review')
      : entry.action;
    const pct = entry.confidence ? Math.round(entry.confidence * 100) + '%' : '';
    el.innerHTML = `
      <span class="feed-ts" title="${_attr(full)}">${_attr(ts)}</span>
      <span class="feed-event ${cls}">${icon} ${_attr(label)}</span>
      <span class="feed-meta">${_attr(entry.ttp || '')} ${_attr(entry.vm || '')}</span>
      <span class="feed-pct">${pct}</span>`;
  }

  if (entry.vm) el.dataset.vm = String(entry.vm);       // SKY6: in the sky, its line opens its tile's bubble
  const onTop = _feedPlace(list, el, entry);
  if (_skyFull()) _skyFeedSoon(true);                  // SKY7: the feed as wide as its lines, each off the arc

  // The latest is on top (CON-D): the feed stays there while the operator reads its head — moved
  // only by a line put on top, never by a late one placed further down.
  if (_autoScroll && onTop) {
    list.scrollTop = 0;
  }
}

// SKY6: in the sky, a line of the feed opens its tile's bubble, where the tile is (a line of no VM of the map: nothing).
function _feedLineClick(ev) {
  if (!_skyFull() || typeof InfraSkyDraw === 'undefined') return;
  const row = ev.target && ev.target.closest ? ev.target.closest('.feed-entry') : null, r = row ? _tileOfVm(row.dataset.vm) : null;
  if (r) InfraSkyDraw.pinTo({ a: r.key });
}
document.getElementById('feed-list').addEventListener('click', _feedLineClick);
// SKY7: scrolled, each line meets the arc at another height.
document.getElementById('feed-list').addEventListener('scroll', () => { if (_skyFull()) _skyFeedSoon(false); }, { passive: true });
document.getElementById('feed-list').addEventListener('scroll', function () {
  _autoScroll = this.scrollTop <= 40;
});

// ── State polling ──────────────────────────────────────────────────────────────

async function refreshState() {
  try {
    const r = await fetch('/api/state');
    const data = await r.json();
    // Resilience: only adopt a well-formed payload. A FastAPI error body ({detail:…})
    // or partial response would otherwise blank every card — keep the last good state.
    if (data && Array.isArray(data.resources)) _state = data;
    else return;
    _updatePosture();
    _autoFetchAuditOnNewVm();
    renderInfra();
    renderGuardrails();                           // GRD1: what bounds Glorfindel, what was relaxed
    _defaultAskPaint();                           // FSD1, XR: the default's menu follows the queue's posture
    _escWindowAgain();                            // JUG6: a VM's window, open, on its cards as they are now
    if (_watchCardsOpen()) _renderWatchCards();   // MBV1: an Ack, or a card come, said in the open window
    Console.setBreakers(_watchCards().filter(e => e.escalation_type === 'model_budget_tripped').length);   // the header, at once
    await refreshActionsData();  // parallel fetch, re-renders when ready
  } catch (e) {}
}

// Auto-fetch the readiness audit as soon as a new VM shows up (don't wait for the
// 5-min poll or a click) — the audit backend is parallel/fast now, the perceived
// delay was the UI fetch timing.
let _seenVmNames = new Set();
function _autoFetchAuditOnNewVm() {
  const names = new Set();
  (_state?.resources || []).forEach(r => r.vm_name && names.add(r.vm_name));
  (_state?.discovered_assets || []).forEach(d => d.name && names.add(d.name));
  (_state?.escalations || []).forEach(e => {
    const v = (e.resource_id || '').split('/').pop();
    if (v) names.add(v);
  });
  let hasNew = false;
  names.forEach(n => { if (!_seenVmNames.has(n)) hasNew = true; });
  _seenVmNames = names;
  if (hasNew && !_auditLoading) refreshAuditData();
}

// Posture panel — two orthogonal axes, always visible (symmetric: no "absence = active" trap).
// Colour language shared with the VM cards: blue = observe/recommend, orange = can act.
// PST1 (#1798): what the observe banner adds of the action queue — '' while its verdicts, acks and Skip pass
// (`state_ok`, the watch's signed status: read-only, the console's key pinned); else why they do not, the server's
// words. The queue off says nothing here (its own path). Read-only greys the actions all the same (_writesBlocked).
function _queueStateSaid() {
  const q = _state?.queue;
  if (!q || !q.on || q.state_ok !== false) return '';
  return '⚠ Action queue: ' + String(q.why || 'the watch does not take the console\'s gestures')
    + ' — verdicts, acknowledgements and Skip do not pass until then.';
}

function _updatePosture() {
  const ro = !!_state?.read_only;
  const banner = document.getElementById('observe-banner');
  if (banner) banner.style.display = ro ? 'block' : 'none';
  const queueSaid = document.getElementById('observe-queue');
  if (queueSaid) {
    const said = _queueStateSaid();
    queueSaid.textContent = said;
    queueSaid.hidden = !said;
  }
  const regime = document.getElementById('regime-badge');
  if (regime) {
    regime.textContent = ro ? '👁 OBSERVE-ONLY' : '⚡ ACTIVE';
    regime.style.color = ro ? 'var(--blue)' : 'var(--orange)';
    regime.title = ro
      ? 'Read-only credentials — Glorfindel observes and recommends, executes nothing'
      : 'Read-write credentials — Glorfindel can execute actions on Azure';
  }
  const def = _state?.autonomy_default === 'non_disruptive' ? 'non_disruptive' : 'human_only';
  const ad = document.getElementById('autonomy-default');
  if (ad) {
    const act = def === 'non_disruptive';
    // Header-only icon: ⚡ = can act, 👁 = observe — same vocabulary as the regime badge.
    ad.innerHTML = `<span style="color:var(--dim)">autonomy</span> `
      + `<span style="color:${act ? 'var(--orange)' : 'var(--blue)'};font-weight:600">`
      + `${act ? '⚡' : '👁'} ${act ? 'non-disruptive' : 'human-only'}</span>`
      + ` <span style="color:var(--dim);font-size:9px">ⓘ</span>`;
    ad.style.cursor = 'pointer';
    ad.title = 'Click — what Glorfindel can do on its own in this mode';
    ad.onclick = (e) => showCapabilityPopover(e, def);
  }
}

// ── Autonomy capability popover ──────────────────────────────────────────────────
// Surfaces what a given mode lets Glorfindel do alone (autonomous / always-gated /
// confidence gate), built from /api/state `capability`. Mode is resolved per badge.

function _capActionLabel(a) {
  return ACTION_LABELS_VERB[a]
    || a.replace(/_/g, ' ').replace(/^\w/, c => c.toUpperCase());
}

function _capabilityHtml(mode) {
  const cap = _state?.capability;
  if (!cap || !cap.autonomous_actions) {
    return `<div class="cap-line">Capability data unavailable.</div>`;
  }
  const allow = new Set(cap.allow_destructive || []);
  const auto  = [...(cap.autonomous_actions || []), ...(cap.allow_destructive || [])];
  const gated = (cap.gated_actions || []).filter(a => !allow.has(a));
  const pct   = Math.round((cap.confidence_threshold ?? 0.7) * 100);
  const ro    = !!_state?.read_only;

  if (mode === 'human_only') {
    return `
      <div class="cap-title" style="color:var(--blue)">👁 HUMAN-ONLY — recommends only</div>
      <div class="cap-line">Executes nothing on its own — every action is escalated for your approval, including reversible ones.</div>
      <div class="cap-group">
        <div class="cap-head" style="color:var(--blue)">Would recommend, then wait</div>
        ${auto.map(a => `<div class="cap-item">👁 ${_attr(_capActionLabel(a))}</div>`).join('')}
      </div>`;
  }
  return `
    <div class="cap-title" style="color:var(--orange)">⚡ NON-DISRUPTIVE — acts alone</div>
    <div class="cap-group">
      <div class="cap-head" style="color:var(--green)">Runs autonomously · reversible</div>
      ${auto.map(a => `<div class="cap-item">✅ ${_attr(_capActionLabel(a))}</div>`).join('')}
    </div>
    <div class="cap-group">
      <div class="cap-head" style="color:var(--orange)">Always asks first · irreversible</div>
      ${gated.map(a => `<div class="cap-item">🔒 ${_attr(_capActionLabel(a))}</div>`).join('')}
    </div>
    <div class="cap-line" style="color:var(--orange);margin-top:8px">⚠ Any action below ${pct}% confidence is escalated anyway — or below its learned threshold:</div>
    ${typeof _thresholdCapHtml === 'function' ? _thresholdCapHtml() : ''}
    ${ro ? `<div class="cap-line" style="color:var(--blue)">👁 Observe-only credentials: autonomous actions are recommended but won't actually execute.</div>` : ''}`;
}

function showCapabilityPopover(evt, mode) {
  evt.stopPropagation();
  const pop = document.getElementById('cap-popover');
  if (!pop) return;
  pop.innerHTML = _capabilityHtml(mode);
  pop.style.display = 'block';
  const pad = 8;
  const r = pop.getBoundingClientRect();
  let x = evt.clientX;
  let y = evt.clientY + 14;
  if (x + r.width + pad > window.innerWidth)  x = window.innerWidth - r.width - pad;
  if (y + r.height + pad > window.innerHeight) y = evt.clientY - r.height - 14;
  pop.style.left = Math.max(pad, x) + 'px';
  pop.style.top  = Math.max(pad, y) + 'px';
}

function hideCapabilityPopover() {
  const pop = document.getElementById('cap-popover');
  if (pop) pop.style.display = 'none';
}

document.addEventListener('click', (e) => {
  const pop = document.getElementById('cap-popover');
  if (pop && pop.style.display === 'block' && !pop.contains(e.target)) hideCapabilityPopover();
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hideCapabilityPopover(); });

setInterval(refreshState, 5000);

// ── WebSocket ──────────────────────────────────────────────────────────────────

let _ws = null;
let _wsRetry = 1000;

function connectWS() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  _ws = new WebSocket(`${proto}://${location.host}/api/feed`);

  _ws.onopen = () => {
    _wsRetry = 1000;
    document.getElementById('live-dot').classList.remove('disconnected');
    document.getElementById('live-label').textContent = 'live';
    document.getElementById('feed-list').innerHTML = '';
  };

  _ws.onmessage = (evt) => {
    try {
      const entry = JSON.parse(evt.data);
      appendFeedEntry(entry);
      if (entry.type === 'action' || entry.escalate) {
        refreshState();
      }
    } catch (e) {}
  };

  _ws.onclose = () => {
    document.getElementById('live-dot').classList.add('disconnected');
    document.getElementById('live-label').textContent = 'reconnecting…';
    setTimeout(connectWS, _wsRetry);
    _wsRetry = Math.min(_wsRetry * 2, 10000);
  };

  _ws.onerror = () => _ws.close();
}

// ── Config panel ───────────────────────────────────────────────────────────────

let _configMode = false;

function toggleConfig() {
  _configMode = !_configMode;
  if (_configMode) { _skyFullOn(false); _infraTools(''); }   // SKY6: the configuration over the infra — the column back
  document.getElementById('incidents-list').style.display = _configMode ? 'none' : '';
  const cfgPanel = document.getElementById('config-panel');
  cfgPanel.style.display = _configMode ? 'flex' : 'none';
  document.getElementById('right-col-label').textContent = _configMode ? 'CONFIGURATION' : 'INFRASTRUCTURE';
  if (_configMode) refreshConfig();
  if (_configMode) _mobileTab = 'infra';   // a phone opens the configuration in the infra's tab (MOB4)
  _showMobileTab();
  if (!_configMode) renderInfra();          // SKY6: back to the infra, the sky takes its lists again
}

// ── On a phone (MOB4, #972, Jonathan 20/11 on a mockup, option A) ──────────────────
// Under 760 px, one section at a time — To judge, Infra, Feed —, the one body[data-m] names (the CSS
// shows it). By default To judge when cards wait, else the infra, until the operator picks a tab:
// then theirs. The configuration opens in the infra's tab, and the other tabs still answer while it
// is open (review of MOB4: they did not). Above 760 px the attribute changes nothing.
const _MOBILE_TABS = ['judge', 'infra', 'feed', 'guard'];   // GRD1 (Jonathan 30/11): « Un quatrième onglet »
let _mobileTab = null;                     // the tab the operator picked; null: the default
function mobileTab(which) {
  if (!_MOBILE_TABS.includes(which)) return;
  _mobileTab = which;
  _showMobileTab();
}
function _showMobileTab() {
  const tab = _mobileTab || (_toJudge.length ? 'judge' : 'infra');
  document.body.dataset.m = tab;
  for (const t of _MOBILE_TABS) {
    const b = document.getElementById('m-tab-' + t);
    if (b) b.ariaSelected = String(t === tab);
  }
  const badge = document.getElementById('m-judge-badge');
  if (badge) { badge.textContent = _toJudge.length ? String(Number(_toJudge.length)) : ''; badge.hidden = !_toJudge.length; }
  const tripped = document.getElementById('m-guard-badge');                        // GRD1: a guardrail tripped, in red
  if (tripped) { tripped.textContent = _guardBad ? String(Number(_guardBad)) : ''; tripped.hidden = !_guardBad; }
}

// GRD1 (#1364): the section GUARDRAILS from /api/state (guardrails.js): its word in its head, coloured; its lines in
// the column — the table and a phone's own tab — or in the sky, where they are moved (_skyFullOn); written only when
// what it says changed (a details' state, a scroll kept); the phone's badge when a guardrail trips.
let _guardBad = 0;
function renderGuardrails() {
  const list = document.getElementById('guard-list'), word = document.getElementById('guard-word');
  if (!list || !word) return;
  // SKY14 (the relecture): GUARDRAILS' own height places To judge (InfraSky.skyLists) — a row opened or closed at a click
  // places the lists again at once, never at the next refresh (5 s, never while /api/state fails). `toggle` does not
  // bubble: caught on its way down, set once (the list is moved, never made again).
  if (!list.dataset.skyToggle) { list.dataset.skyToggle = '1'; list.addEventListener('toggle', () => { if (_skyFull()) { _skyLists(); _skyPlaceAll(); } }, true); }
  const g = _grSection(_state || {});
  _guardBad = Number(g.bad) || 0;
  if (word.textContent !== `· ${g.word}`) word.textContent = `· ${g.word}`;
  word.className = g.cls;
  const open = list.querySelector('details.gr-what')?.open;
  // GRD3: a row the operator opened stays open across a rewrite — by its name; a line not green is never a row.
  const opened = new Set([...list.querySelectorAll('details.gr-row')].filter(d => d.open).map(d => d.dataset.k));
  _skyWrite(list, g.html);
  if (open) list.querySelector('details.gr-what')?.setAttribute('open', '');
  for (const d of list.querySelectorAll('details.gr-row')) if (opened.has(d.dataset.k)) d.open = true;
  _showMobileTab();
  if (_skyFull()) _skyLists();                     // its height changed: the lists placed again
}

// The server sends identifiers masked already (SEC1): its first 8 and last 4 characters.
function mask(s) {
  return s || '—';
}

function ttpStatus(c) {
  if (c.detected && c.timeout) return ['⚠ partial', 'warn'];
  if (c.detected)  return ['✓ detected', 'ok'];
  if (c.timeout)   return ['✗ timeout', 'err'];
  return ['— unknown', 'dim'];
}

// VP1c (#920): a time without a zone is never dated by a guess — a browser would take it for its own
// local time. Said unreadable, as a time that cannot be read.
const _ZONED = /(?:Z|[+-]\d{2}:?\d{2})$/i;
function _relTime(iso) {
  if (!iso) return '—';
  const t = new Date(iso).getTime();
  if (!_ZONED.test(String(iso).trim()) || Number.isNaN(t)) return 'time unreadable';
  const age = Math.floor((Date.now() - t) / 1000);
  if (age < 60) return `${age}s ago`;
  if (age < 3600) return `${Math.floor(age / 60)}m ago`;
  return `${Math.floor(age / 3600)}h ago`;
}

// COR2 (#427): how far the origins of the root shells set aside are proven — confirmed outside
// the VM (Bastion, flows), or read in the VM only (COR1, a noise reducer).
function _originProofTxt(r) {
  const n = Number(r.origin_count) || 0;
  const ok = Number(r.origin_confirmed) || 0;
  if (ok <= 0) return 'origin read in the VM only';
  if (ok >= n) return 'every one confirmed outside the VM, COR2';
  return `${ok} confirmed outside the VM (COR2), ${n - ok} read in the VM only`;
}
// SLF1 (#929): the writes of the watch's own return channel a rule set aside — how many, why —, and
// its identity not read (nothing set aside), said.
function _ownChannelTxt(r) {
  const n = Number(r.own_channel_count) || 0;
  const rows = Number(r.own_channel_rows) || 0;
  const said = n > 0
    ? `${n} write(s) of the watch's own return channel set aside (${rows} row(s) left without a card) — its identity, the container of EREGION_WATCH_CHANNEL, the objects it writes there (SLF1)${r.own_channel_last ? ' · last ' + _relTime(r.own_channel_last) : ''}`
    : '';
  const unread = r.own_channel_unread
    ? `return channel configured, the watch's identity not read (${_relTime(r.own_channel_unread)}): none of its writes set aside`
    : '';
  // SLF1b (#976): rows whose BlobWriters column could not be read — nothing set aside of them.
  const bad = Number(r.own_channel_unparsed) || 0;
  const unparsed = bad > 0
    ? `${bad} row(s) whose BlobWriters column could not be read: nothing set aside of them (SLF1b)${r.own_channel_unparsed_last ? ' · last ' + _relTime(r.own_channel_unparsed_last) : ''}`
    : '';
  return [said, unread, unparsed].filter(Boolean).join(' · ');
}

// SLF2 (#1010): Orodruin's writes in its exercise channel a rule set aside — how many, why —, and why
// nothing can be (its identity unset or no object id, the channel unset), said.
function _exerciseChannelTxt(r) {
  const n = Number(r.exercise_channel_count) || 0;
  const rows = Number(r.exercise_channel_rows) || 0;
  const said = n > 0
    ? `${n} write(s) of Orodruin in its exercise channel set aside (${rows} row(s) left without a card) — its identity (EREGION_ORODRUIN_PRINCIPAL_ID), the container of EREGION_EXERCISE_CHANNEL, its account (SLF2)${r.exercise_channel_last ? ' · last ' + _relTime(r.exercise_channel_last) : ''}`
    : '';
  const config = {
    'unset': 'exercise channel configured, EREGION_ORODRUIN_PRINCIPAL_ID unset: none of its writes set aside, every row a card (SLF2)',
    'malformed': 'EREGION_ORODRUIN_PRINCIPAL_ID is no object id: none of its writes set aside, every row a card (SLF2)',
    'no channel': 'EREGION_EXERCISE_CHANNEL unset or refused (its URL not one container of a storage account): none of Orodruin\'s writes set aside (SLF2)',
  }[r.exercise_channel_config] || '';
  return [said, config].filter(Boolean).join(' · ');
}

// MID1 (#981): the rows of entra-credential-added set aside as the certificate Azure puts on a managed
// identity it creates — how many, why —, and the id of the tenant's principal unset or no object id
// (nothing set aside), said.
function _msiCertificateTxt(r) {
  const n = Number(r.msi_certificate_count) || 0;
  const said = n > 0
    ? `${n} row(s) set aside, no card: the certificate Azure puts on a managed identity it creates — by the tenant's « Managed Service Identity » principal (EREGION_ENTRA_MSI_ACTOR_ID), « Add service principal » on a ServicePrincipal, every credential an AsymmetricX509Cert of usage Verify (MID1)${r.msi_certificate_last ? ' · last ' + _relTime(r.msi_certificate_last) : ''}`
    : '';
  const config = r.msi_certificate_config === 'malformed'
    ? 'EREGION_ENTRA_MSI_ACTOR_ID is no object id: nothing set aside, every row a card (MID1)'
    : r.msi_certificate_config === 'unset'
      ? 'EREGION_ENTRA_MSI_ACTOR_ID unset: nothing set aside, every row a card (MID1)'
      : '';
  return [said, config].filter(Boolean).join(' · ');
}

function showRuleDetail(rule) {
  const statusTxt = rule.last_error
    ? `⚠ error: ${rule.last_error}`
    : rule.last_match
      ? `✓ last match ${_relTime(rule.last_match)} · ${rule.match_count} total`
      : rule.last_poll
        ? `polled ${_relTime(rule.last_poll)} · no match yet`
        : 'not polled yet';
  // ADM1: the sudo set aside as the administrators' expected ones (no card), counted.
  const expectedTxt = rule.expected_count > 0
    ? `${rule.expected_count} expected sudo set aside, no card${rule.origin_count > 0 ? ` (${rule.origin_count} root shell(s) from an expected origin, COR1 — ${_originProofTxt(rule)})` : ''} · last ${_relTime(rule.expected_last)} — glorfindel report lists them`
    : '';
  // COR1: the correlation's queries, what they decided, what they could not read; COR2: the
  // origins confirmed outside the VM, and those left a card for want of a trace there.
  const co = rule.correlation || {};
  // SEC-A3b: the lines that needed a proof from another source (the corroboration), and what became of them.
  const corroTxt = Number(rule.corroboration_required) > 0
    ? `corroboration (SEC-A3): ${Number(rule.corroboration_required)} line(s) needed a proof from another source · ${Number(rule.corroboration_corroborated) || 0} corroborated · ${Number(rule.corroboration_uncorroborated) || 0} not corroborated (card) · ${Number(rule.corroboration_pending) || 0} awaiting · ${Number(rule.corroboration_unknown) || 0} not read (card) · ${Number(rule.corroboration_reads) || 0} read(s)`
    : '';
  const corrTxt = co.queries > 0
    ? `correlation (COR1): ${co.queries} quer${co.queries > 1 ? 'ies' : 'y'} · ${co.origin || 0} root shell(s) set aside by origin · ${co.card || 0} carded by origin · ${co.unknown || 0} unknown (card)${co.confirmed ? ` · ${co.confirmed} confirmed outside the VM (COR2)` : ''}${co.unconfirmed ? ` · ${co.unconfirmed} without a trace outside the VM (card)` : ''}${co.compromised ? ` · ${co.compromised} login(s) after brute force (critical)` : ''}${co.unchecked ? ` · ${co.unchecked} not checked` : ''}`
    : '';

  document.getElementById('modal-title').textContent =
    `${rule.name}${rule.ttp ? '  ·  ' + rule.ttp : ''}`;

  const bodyEl = document.getElementById('modal-body');
  bodyEl.innerHTML = `
    <div style="margin-bottom:8px;color:var(--text)">${_attr(rule.description || '—')}</div>
    <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px">
      <span class="cfg-badge dim">${_attr(rule.source)}</span>
      <span class="cfg-badge dim">backend: ${_attr(rule.monitoring_backend_name || '—')}</span>
      <span class="cfg-badge dim">every ${_attr(rule.interval_s)}s</span>
      ${rule.last_error
        ? '<span class="cfg-badge err">error</span>'
        : rule.last_match
          ? '<span class="cfg-badge ok">matched</span>'
          : '<span class="cfg-badge dim">no match</span>'}
    </div>
    <div style="font-size:10px;color:var(--dim);margin-bottom:8px">${_attr(statusTxt)}</div>
    ${expectedTxt ? `<div style="font-size:10px;color:var(--dim);margin-bottom:8px">${_attr(expectedTxt)}</div>` : ''}
    ${corrTxt ? `<div style="font-size:10px;color:var(--dim);margin-bottom:8px">${_attr(corrTxt)}</div>` : ''}
    ${corroTxt ? `<div style="font-size:10px;color:var(--dim);margin-bottom:8px">${_attr(corroTxt)}</div>` : ''}
    ${_ownChannelTxt(rule) ? `<div style="font-size:10px;color:var(--dim);margin-bottom:8px">${_attr(_ownChannelTxt(rule))}</div>` : ''}
    ${_exerciseChannelTxt(rule) ? `<div style="font-size:10px;color:var(--dim);margin-bottom:8px">${_attr(_exerciseChannelTxt(rule))}</div>` : ''}
    ${_msiCertificateTxt(rule) ? `<div style="font-size:10px;color:var(--dim);margin-bottom:8px">${_attr(_msiCertificateTxt(rule))}</div>` : ''}
    <div style="font-size:10px;color:var(--dim);margin-bottom:4px;text-transform:uppercase;letter-spacing:1px">Query</div>
    <div class="modal-query">${_attr((rule.query || '').trim())}</div>`;

  document.getElementById('modal-cmd').style.display = 'none';
  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close';
  btn.className = 'action';
  btn.onclick = closeModal;
  document.querySelector('.modal').classList.add('wide');
  document.getElementById('modal').classList.add('open');
}

function showRuleByIdx(idx) {
  const rule = _rulesCache[idx];
  if (rule) showRuleDetail(rule);
}

async function showIsolationModal(vmName) {
  const _tryShow = () => {
    const actions = (_actionsCache[vmName]?.actions || []);
    const idx = actions.findIndex(a =>
      ['isolate_vm', 'block_suspicious_ip', 'release_isolation', 'revoke_temp_access'].includes(a.action));
    return idx;
  };

  let idx = _tryShow();
  if (idx >= 0) { showReasoning(vmName, idx); return; }

  // Cache stale or not yet populated — force-fetch then retry
  document.getElementById('modal-title').textContent = 'Decision — ' + vmName;
  document.getElementById('modal-body').textContent = 'Loading the justification…';
  document.getElementById('modal-cmd').style.display = 'none';
  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close';
  btn.className = 'action';
  btn.onclick = closeModal;
  document.getElementById('modal').classList.add('open');

  try {
    const r = await fetch(`/api/actions/${_seg(vmName)}?limit=15`);
    const d = await r.json();
    _actionsCache[vmName] = { actions: d.actions || [], fetchedAt: Date.now() };
  } catch (e) {}

  idx = _tryShow();
  if (idx >= 0) { closeModal(); showReasoning(vmName, idx); return; }

  // Still nothing
  document.getElementById('modal-body').textContent =
    'No justification available yet.\nThe remediation cycle may still be running — retry in a few seconds.';
}

// ── The plan of an identity card (IR1a) ─────────────────────────────────────────────
// Written by the watch's code from the row of Entra's log, its ids read on Graph (read only):
// the verbs in their order, then the steps for a human, each with its complete command, what
// was not read (never invented), its side effect and its way back. « Verify » asks the watch to
// read Graph again: held, not held or unreadable, noted on the card's thread. Every field is
// text from the outside (an application's name chosen by an attacker): _attr, always.
const _CHECK_WORDS  = { held: 'held', not_held: 'NOT held', unreadable: 'unreadable (never « held »)' };
const _CHECK_COLORS = { held: 'var(--green)', not_held: 'var(--red)', unreadable: 'var(--yellow)' };
// VRF1 (#1894): what Verify's answer means, under it and in its toast — a reading, never a verdict (the card is
// judged by its answers). « NOT held » is the expected answer on a credential the operator keeps, legitimate.
const _CHECK_MEANS = {
  held: 'the plan below is applied',
  not_held: 'the plan below is not applied yet — expected if this identity is legitimate and kept',
  unreadable: 'cannot tell whether the plan below is applied',
};
// The watch's own words when it has no reader of the card's tenant (graph.reader_for, dir_reader.reader; the test
// ties them to its text): said in plain words, ahead of the variables its reason names.
const _NO_READER = ["Graph of the card's tenant (", "the test tenant's reader is not configured"];
// Its bubble, as the lift's (lift_card.js): what it reads, and that it changes nothing and judges nothing.
const _VERIFY_TIP = 'The watch reads Entra again (read only): is the plan below applied? Nothing changed, nothing judged — the verdict stays with the card\'s answers';
function _checkMeaning(c) {
  const means = _CHECK_MEANS[c.verdict] || '';
  const none = c.verdict === 'unreadable' && (c.items || [])
    .some(x => x.state === 'unreadable' && _NO_READER.some(p => String(x.why || '').startsWith(p)));
  return none ? means + ': the watch is not connected to this card\'s tenant yet (no reader of its Graph), so it cannot answer'
    : means;
}
function _planLine(label, value, code) {
  if (!value) return '';
  const v = code ? `<code style="color:var(--blue)">${_attr(value)}</code>` : _attr(value);
  return `<div style="font-size:10px;padding-left:10px"><span style="color:var(--dim)">${_attr(label)}</span> ${v}</div>`;
}
function _planItem(i) {
  const verb = i.verb ? `<code style="color:var(--cyan)">${_attr(i.verb)}</code> ` : '';
  const unread = (i.params || []).filter(p => !p.read)
    .map(p => `<div style="font-size:10px;padding-left:10px;color:var(--yellow)">not read: ${_attr(p.name)} — ${_attr(p.why || '')}</div>`).join('');
  return `<div style="padding:3px 0 3px 8px;border-left:1px solid var(--border);margin:4px 0">
      <div style="font-size:11px">${Number(i.n)}. ${verb}${_attr(i.what)}${i.optional ? ' <span style="color:var(--dim)">(if the author is not expected)</span>' : ''}</div>
      ${i.why_human ? `<div style="color:var(--dim);font-size:10px;padding-left:10px">${_attr(i.why_human)}</div>` : ''}
      ${_planLine('command', i.command, true)}${unread}${_planLine('approval', i.weight_said, false)}
      ${_planLine('to find it', i.find, true)}${_planLine('before', i.before, true)}
      ${_planLine('side effect', i.side_effect, false)}${_planLine('way back', i.rollback, false)}
    </div>`;
}
function _planCheck(c) {
  const items = (c.items || []).map(x => `<div style="font-size:10px;padding-left:10px">
      <span style="color:${_CHECK_COLORS[x.state] || 'var(--dim)'}">${_attr(_CHECK_WORDS[x.state] || x.state)}</span>
      ${Number(x.n)}. ${_attr(x.why)}${x.optional ? ' <span style="color:var(--dim)">(not counted)</span>' : ''}</div>`).join('');
  return `<div style="margin:4px 0"><span style="color:${_CHECK_COLORS[c.verdict] || 'var(--dim)'};font-weight:700">
      ${_attr(_CHECK_WORDS[c.verdict] || c.verdict)}</span> <span style="color:var(--dim);font-size:10px">${_attr(c.at)}
      ${c.why ? ' — ' + _attr(c.why) : ''}</span>
      <div class="vrf-means" style="color:var(--dim);font-size:10px">${_attr(_checkMeaning(c))}</div>${items}</div>`;
}
function _identityPlan(e) {
  const plan = e.identity_plan;
  if (!plan || typeof plan !== 'object') return '';
  const items = plan.items || [];
  const verbs = items.filter(i => i.by === 'executor').map(_planItem).join('');
  const steps = items.filter(i => i.by !== 'executor').map(_planItem).join('');
  const graph = plan.graph || {};
  const checks = (e.identity_checks || []).slice(-3).reverse().map(_planCheck).join('');
  const asked = e.identity_check_requested
    ? `<div style="color:var(--dim);font-size:10px">Verify asked at ${_attr(e.identity_check_requested)} — the watch answers at its next pass</div>` : '';
  const canCheck = items.some(i => i.verifiable);
  // IR1f: an identity of the defense in the finding, an author never_target lists, an hour not
  // read — said ahead of the steps (the watch's French, as the plan's other words).
  const notes = (Array.isArray(plan.protected) ? plan.protected : []).concat(plan.event_at_why ? [plan.event_at_why] : []);
  // « An identity of the defense » for Glorfindel's alone; any other never_target protects, « Protected ».
  const title = plan.defense === 'glorfindel' ? 'An identity of the defense'
    : (plan.defense || (Array.isArray(plan.protected) && plan.protected.length) ? 'Protected' : 'Note');
  const said = notes.length ? `<div style="color:var(--yellow);font-size:10px;margin:4px 0">
      <span style="font-weight:700">${_attr(title)}</span>
      ${notes.map(x => `<div style="padding-left:10px">⚠ ${_attr(x)}</div>`).join('')}</div>` : '';
  return `<div style="margin-top:8px;border-top:1px solid var(--border);padding-top:6px">
      <div style="display:flex;align-items:center;gap:6px">
        <span style="font-weight:700;font-size:11px">Plan</span>
        <span style="color:var(--dim);font-size:10px">written by the code, never the model · ${(e.identity_queue || {}).read_only
          ? 'read-only deployment: every item by hand, with your account'
          : (e.identity_queue || {}).on
          ? 'a verb asked below, identity executes it; every step by hand, with your account'
          : 'identity queue off: every item by hand, with your account'}</span>
        ${canCheck ? `<button class="action" style="margin-left:auto" ${_on('click', 'verifyIdentity', e.id)} title="${_attr(_VERIFY_TIP)}">🔎 Verify</button>` : ''}
      </div>
      ${plan.window ? `<div style="color:var(--red);font-size:10px;font-weight:700;margin:4px 0">⚠ ${_attr(plan.window)}</div>` : ''}
      ${graph.read ? '' : `<div style="color:var(--yellow);font-size:10px">Graph not read: ${_attr(graph.why || '')} — each parameter not read is marked, never invented</div>`}
      <div style="color:var(--text);font-size:10px;margin:4px 0">${_attr(plan.confirm || '')}</div>
      ${said}
      ${verbs ? `<div style="color:var(--dim);font-size:10px;margin-top:4px">Verbs (the identity executor's, IR1c)</div>${verbs}` : ''}
      ${_identityQueue(e)}
      ${steps ? `<div style="color:var(--dim);font-size:10px;margin-top:4px">Steps for a human</div>${steps}` : ''}
      ${plan.note ? `<div style="color:var(--dim);font-size:10px">${_attr(plan.note)}</div>` : ''}
      ${asked}${checks}
    </div>`;
}
// IR1ce (#1652): the identity queue on the card — each proposal of the watch with its button, which deposits
// a request for identity (the console signs no approval and acts on nothing); each request with what identity
// said of it (its receipt: state, code, reason — the server's words, as they are); for a heavy verb, the
// command the operator types on the workstation, where the signature stays. Every field from the outside
// (a principal's name chosen by an attacker, a reason): _attr, always.
const _IDQ_COLORS = { asked: 'var(--dim)', received: 'var(--cyan)', done: 'var(--green)', refused: 'var(--yellow)',
                      failed: 'var(--red)', not_taken: 'var(--yellow)' };
function _identityRequest(q) {
  const reason = q.reason ? ` — ${_attr(q.reason)}` : '';
  const code = q.code ? ` <code>${_attr(q.code)}</code>` : '';
  const cmd = q.command
    ? `<div style="padding-left:10px">on the workstation: <code style="color:var(--blue)">${_attr(q.command)}</code></div>` : '';
  return `<div style="font-size:10px;padding-left:10px">
      <span style="color:${_IDQ_COLORS[q.state] || 'var(--dim)'}">${_attr(q.state || '?')}</span>
      <code>${_attr(q.verb || '?')}</code> · ${_attr(String(q.id || '').slice(0, 8))}${code}${reason}${cmd}</div>`;
}
function _identityQueue(e) {
  const qv = e.identity_queue;
  if (!qv || typeof qv !== 'object' || !Array.isArray(qv.proposals) || !qv.proposals.length) return '';
  if (!qv.on) return `<div style="color:var(--dim);font-size:10px;margin-top:4px">Identity queue off (EREGION_IDENTITY_QUEUE): no verb asked from here</div>`;
  const requests = Array.isArray(qv.requests) ? qv.requests : [];
  // IR1cp (#1825): a read-only deployment executes nothing — every button greyed, the server's reason on hover
  // (it refuses the click too); a button that names no action.
  const ro = qv.read_only ? String(qv.read_only) : '';
  const button = (digest, verb, label) => ro
    ? `<button class="action" disabled title="${_attr(ro)}">${label}</button>`
    : `<button class="action" ${_on('click', 'askIdentity', e.id, digest, verb)}>${label}</button>`;
  const rows = qv.proposals.map(p => {
    const id = String(p.target_id || '');
    const who = `${p.target_name ? _attr(p.target_name) + ' ' : ''}<code title="${_attr(id)}">${_attr(id.slice(0, 8))}</code>`;
    const mine = requests.filter(q => q.proposal === p.digest || !q.proposal);
    // As identity counts: a request of the card that waits holds every button of the card (qv.waits); a verb
    // taken on the card (done, or failed once claimed: p.taken) holds its verb, the way back apart.
    const waits = !!qv.waits;
    // IR1cq r1: a way back identity would refuse (not held, or its evidence no longer read): the server's reason
    // in place of the button.
    const back = p.undo_why
      ? `<span style="color:var(--yellow);font-size:10px">↩ ${_attr(p.undo_why)}</span>`
      : (!waits ? button(p.digest, p.undo, `↩ Ask ${_attr(p.undo)}`) : '');
    const ask = p.done
      ? (p.undo && !p.undone ? back : '')
      : p.taken
        ? `<span style="color:var(--dim);font-size:10px">${_attr(p.taken)} taken on this card — one verb per card</span>`
        : (!waits ? button(p.digest, '', `Ask ${_attr(p.verb)}`) : '');
    return `<div style="padding:3px 0 3px 8px;border-left:1px solid var(--border);margin:4px 0">
        <div style="font-size:11px;display:flex;align-items:center;gap:6px">
          <code style="color:var(--cyan)">${_attr(p.verb)}</code> ${who}
          <span style="color:var(--dim);font-size:10px">${_attr(p.weight || '')}</span>
          <span style="margin-left:auto">${ask}</span></div>
        ${mine.map(_identityRequest).join('')}</div>`;
  }).join('');
  const blind = qv.receipts ? ''
    : `<div style="color:var(--yellow);font-size:10px">identity's receipts not read here (EREGION_IDENTITY_KEY empty): what came of a request is not said</div>`;
  // Said above the buttons too, seen without a hover nor a click (IR1cp).
  const head = ro ? `<span style="color:var(--blue)">${_attr(ro)}: no verb asked from here</span>`
    : 'the console deposits, identity executes';
  return `<div style="color:var(--dim);font-size:10px;margin-top:4px">Identity queue — ${head}</div>${blind}${rows}`;
}
// The click: the request deposited, never awaited; refused, the server's reason as it is. A heavy verb: the
// command to type on the workstation, said and left on the card.
async function askIdentity(escId, digest, verb) {
  let d;
  try {
    d = await (await _post(`/api/identity/request/${_seg(escId)}`, { proposal: digest, verb })).json();
  } catch (err) { toast('✗ ' + err.message); return; }
  if (d.error) { toast('✗ ' + d.error, 8000); return; }
  toast(d.command ? `Deposited — on the workstation: ${d.command}` : `Deposited — ${d.said || 'identity takes it'}`, 10000);
  await refreshState();
  const e = _escById[escId];
  const t = e && _cardTile(e);
  if (e && t && document.getElementById('modal').classList.contains('open')) showEscModal(t.key);
}
// « Verify »: the request written on the card; the watch reads Graph and notes the result. The
// page waits a minute for it, then says it did not come (a watch stopped answers nothing).
async function verifyIdentity(escId) {
  const before = ((_escById[escId] || {}).identity_checks || []).length;
  let d;
  try {
    d = await _asked(`/api/identity/verify/${_seg(escId)}`);
  } catch (err) { toast('✗ ' + err.message); return; }
  if (d.error) { toast('✗ ' + d.error); return; }
  toast('🔎 Asked to the watch — it reads Graph and notes the result on the card');
  for (let n = 0; n < 12; n++) {
    await new Promise(r => setTimeout(r, 5000));
    await refreshState();
    const e = _escById[escId];
    const checks = (e && e.identity_checks) || [];
    if (checks.length > before) {
      const last = checks[checks.length - 1];
      const means = _checkMeaning(last);           // VRF1: what it means, never a verdict
      toast('Verify: ' + (_CHECK_WORDS[last.verdict] || last.verdict) + (means ? ' — ' + means : ''), 10000);
      const t = _cardTile(e);                     // TRID1: its tile, by its key
      if (document.getElementById('modal').classList.contains('open') && t) showEscModal(t.key);
      return;
    }
  }
  toast('Verify: no answer from the watch in a minute — is it running? The request stays on the card.', 8000);
}

// JUG1 (#760): one card's details — its own, never its group's first: what it is about, its
// reason, the model's explanation, what an action taken alone did and how it was checked, and the
// way to its verdict (TO JUDGE: the one place a card is judged). `own`: a card among several, its
// head said (title, when, id), its steps with it.
function _isDecisionCard(e) {
  return !(e.action === 'improve_detection' && e.proposal_id) && !_NOT_DECISIONS.has(e.escalation_type)
    && !String(e.signal_id || '').startsWith('reassert-');
}
function _executedDetail(e) {
  const x = e && e.executed;
  if (!_isExecuted(e) || !x || typeof x !== 'object') return '';
  const v = (x.verification && typeof x.verification === 'object') ? x.verification : {};
  const check = [v.verified === true ? 'verified' : '', v.method || '',
    v.nics_covered ? `${Number(v.nics_covered)} NIC(s)` : '', v.nsg || '', v.drain ? 'host TCP cut: ' + v.drain : '',
    v.verified_at ? String(v.verified_at).slice(0, 19).replace('T', ' ') + ' UTC' : '']
    .filter(Boolean).map(w => _attr(w)).join(' · ');
  const evidence = (Array.isArray(x.evidence) ? x.evidence : []).slice(0, 8)
    .map(w => `<div style="color:var(--dim);font-size:10px;padding:1px 0 1px 8px">• ${_attr(w)}</div>`).join('');
  return `<div class="esc-context" style="color:var(--green)" title="It ran alone, and Azure read it back: undo it, if judged wrong, by the usual paths">✓ done alone · mode ${_attr(x.mode || '?')}${check ? ` · ${check}` : ''}</div>
    ${x.note ? `<div class="esc-context" style="color:var(--yellow)">⚠ ${_attr(x.note)}</div>` : ''}
    ${evidence ? `<div style="color:var(--dim);font-size:10px;margin-top:4px">evidence (the detection's row):</div>${evidence}` : ''}`;
}
// JUG6: a card with nothing to judge (posture, housekeeping, a proposed rule), in its VM's window: its head (title,
// when, id), what it says, its steps — or an identity card's plan, with its Verify (IR1a) — and its proposed query.
function _cardDetail(e, vmName) {
  const head = `<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:8px;padding-top:6px;border-top:1px dashed var(--border);font-size:10px">
        <span style="color:var(--text);font-weight:700">${_attr(escTitle(e))}</span>
        <span style="color:var(--dim)">${_attr(e.first_seen ? _relTime(e.first_seen) : '')} · ${_attr(String(e.id || '').slice(0, 8))}</span>
      </div>
      <div style="color:var(--dim);font-size:10px">${_escCtx(e, e.confidence ? Math.round(e.confidence * 100) + '%' : '', false)}</div>`;
  return `${head}${_cardBody(e, vmName)}${e.identity_plan ? _identityPlan(e) : _cardSteps(e)}${_cardQuery(e)}`;
}
function _cardQuery(e) {
  return e.proposed_query
    ? `<pre style="background:var(--bg2);border-left:2px solid var(--cyan);padding:8px;font-size:10px;
         color:var(--blue);white-space:pre-wrap;overflow-x:auto;margin:6px 0;border-radius:0 4px 4px 0">${_attr(e.proposed_query.trim())}</pre>`
    : '';
}
// What a card says, the same wherever it is opened (a tile's details, TO JUDGE): what it is about,
// its reason, the model's explanation, what an action taken alone did.
function _cardBody(e, vmName) {
  // JUG9: the explanation shown apart only when the reason does not already hold it (_jcFact, judge_card.js), its
  // spaces on its edges aside (JUG11).
  const explanation = e.explanation && !String(e.reason || '').includes(String(e.explanation).trim())
    ? `<div style="color:var(--dim);font-size:10px;line-height:1.5;margin-top:3px">${_attr(e.explanation)}</div>` : '';
  // ENQ5b: the enquiry's hypotheses (enquiry_card.js), when the cycle had one.
  const enquiry = typeof _enquiryNote === 'function' ? _enquiryNote(e) : '';
  const threshold = typeof _thresholdNote === 'function' ? _thresholdNote(e) : '';   // CAL1 (threshold_card.js)
  // DOS6: the dossier of its isolation (dossier_card.js), its line at a glance, its facts folded under it.
  const dossier = typeof _dossierNote === 'function' ? _dossierNote(e, true) : '';
  const corro = typeof _corroborationNote === 'function' ? _corroborationNote(e) : '';   // SEC-A3b
  const lift = typeof _liftNote === 'function' ? _liftNote(e, vmName) : '';   // LEV5 (lift_card.js)
  return `${_targetNote(e, vmName)}${_ceilingNote(e)}
    <div style="color:var(--text);font-size:11px;line-height:1.6">${_attr(e.reason || '')}</div>
    ${corro}${_auditHintNote(e)}${lift}${typeof _refusalNote === 'function' ? _refusalNote(e) : ''}${explanation}${enquiry}${threshold}${dossier}${_executedDetail(e)}`;
}
// SEC-A3b (#1391): the corroboration's verdict on the card — its status, the source it read, the address it
// proves, why. A card « uncorroborated_signal » is never approved in one click (a source the VM does not
// write showed nothing); « corroboration_pending » is (the proof not there yet, or not read). Nothing raw.
const _CORRO_SAID = {corroborated: 'corroborated', uncorroborated: 'not corroborated', pending: 'awaiting its proof',
  unknown: 'not read (fail closed)', not_required: 'no proof needed'};
function _corroborationNote(e) {
  const c = e && e.corroboration;
  if (!c || typeof c !== 'object' || !c.required) return '';
  const status = String(c.status || '');
  const color = status === 'corroborated' ? 'var(--green)' : status === 'uncorroborated' ? 'var(--red)' : 'var(--yellow)';
  // SEC-A3c (#1399): a proof awaited says until when — past it, the card turns « uncorroborated_signal ».
  const until = status === 'pending' && c.until ? ` · until ${_attr(String(c.until).slice(11, 16))} UTC` : '';
  return `<div class="esc-context" style="color:${color}" title="A line a local user of the VM can write never makes Glorfindel act alone: a source it does not write must prove it">corroboration · ${_attr(_CORRO_SAID[status] || status)}${until}${c.source && c.source !== 'none' ? ` · ${_attr(c.source)}` : ''}${c.ip ? ` · ${_attr(c.ip)}` : ''}${c.why ? ` — ${_attr(c.why)}` : ''}</div>`;
}
// RFS1 (#2183): the model refused this decision — which model decided in its place, or that none did. Nothing
// without a refusal; every byte through _attr.
function _refusalNote(e) {
  const r = e && e.refusal;
  if (!r || typeof r !== 'object' || !r.said) return '';
  return `<div class="esc-context" style="color:var(--yellow)" title="The model's provider refused to answer: a refused answer is never read as a decision, and the same question goes once to the fallback model — the same gates, never a looser threshold">model · ${_attr(String(r.said))}</div>`;
}
// SEC-A3e (#1699): what the audit channel's table found for this card — a hint, never a proof (CR17: a local
// account can write that table). Nothing without a hint (the card as it was); every byte through _attr.
function _auditHintNote(e) {
  const h = e && e.audit_hint;
  if (!h || typeof h !== 'object' || !h.said) return '';
  return `<div class="esc-context" style="color:var(--dim)" title="The audit channel's table is written on the VM: what it shows is a hint, never a proof — nothing runs on it">${_attr(String(h.said))}</div>`;
}
// RDW1 (#994): the rule's ceiling brought the model's decision back — both said, the one the card holds
// (or that ran alone) and the model's own, with its confidence and the rule's reason. The isolation stays
// a human's gesture, from the card (cliCommand). Nothing raw: every field through _attr.
function _ceilingOf(e) {
  const c = e && e.ceiling;
  return c && typeof c === 'object' && c.proposed ? c : null;
}
function _ceilingNote(e) {
  const c = _ceilingOf(e);
  if (!c) return '';
  const pct = Number(c.confidence) > 0 ? ` (${Math.round(Number(c.confidence) * 100)}%)` : '';
  return `<div class="esc-context" style="color:var(--yellow)" title="The rule caps what its detection may lead to, whatever the model's confidence: the model's proposal is kept here, never run alone">⛔ rule ceiling${c.rule ? ` · ${_attr(c.rule)}` : ''} — model proposed: ${_attr(actionLabelVerb(c.proposed))}${pct} · brought back to: ${_attr(actionLabelVerb(c.lowered || 'snapshot'))}${c.why ? ` · ${_attr(c.why)}` : ''}</div>`;
}
// The gesture the ceiling leaves to a human (RDW1), on a card that holds another action (the snapshot):
// the model's isolation, a comment only — the block is run as a whole, and its snapshot must never isolate
// too. The ceiling's own card proposes it (approvable in one click). Never on a card that names no VM
// (cliCommand returns before, ATT1).
function _ceilingCommand(e) {
  const c = _ceilingOf(e);
  if (!c || c.proposed !== 'isolate_vm' || e.action === 'isolate_vm') return '';
  return `# rule ceiling: the model proposed to isolate — its own card proposes it; only after judging: glorfindel isolate ${_vmArg(e.resource_id)} --yes\n`;
}
function _cardSteps(e) {
  return _looseSteps(e) + (e.suggested_steps || [])
    .map(st => `<div style="color:var(--dim);font-size:10px;padding:2px 0 2px 8px">• ${_attr(st)}</div>`).join('');
}
// ATT1 (#936): the model's steps of an unattributed card may name the VM it is filed on, which the
// detection does not name — said before them, by the page, never by the model.
function _looseSteps(e) {
  const loose = _unattributed(e);
  if (!loose || !(e.suggested_steps || []).length) return '';
  return `<div style="color:var(--yellow);font-size:10px;padding:2px 0 2px 8px">⚓ ${_attr(_unattributedTxt(loose))}; judge from the CLI — these steps aim at the VM the card is filed on</div>`;
}

// ── A VM's window, « details » (JUG6, #1304; Jonathan 29/11, on a mockup: « Une seule fenêtre ») ───────────
// The one way to a VM's cards: « details ▸ » on its tile and in its bubble, a line of To judge — opened on the card
// clicked. Its cards by group, as its tile shows them (_groupEscs): each group its own gesture (Approve & execute,
// Restore's way, Snapshot, Review & turn on, a rule's Approve and Reject) and its Cmd; each card to judge drawn as the
// To judge list draws it (judge_card.js: its question, its answers — the verdicts, Ack, Skip —, « ▸ more »); a card
// with nothing to judge, read whole, the group's Ack its one gesture. Cards checked, one gesture for all (JUG3's batch,
// at the top). A card handled here stays said at the bottom until the window closes (« Done in this window »). Redrawn
// with the list and the state, what is being typed kept (_typed); only while it is the one open.
const _escWin = { key: null, focus: '', title: '', seen: new Map(), given: {} };
function _escWinOpen() {
  const m = document.getElementById('modal');
  return !!m && m.classList.contains('open') && m.dataset.owner === 'esc-window'
    && document.getElementById('modal-title').textContent === _escWin.title;
}
function _escWindowAgain() { if (_escWinOpen()) _renderEscWindow(); }
// Its cards: those waiting on its tile (the state's), and those of the tile still to judge, an acknowledged one too
// (TO JUDGE's) — one card for both, TO JUDGE's fields under the state's. Without a tile, the card clicked alone.
function _escWinCards() {
  const tile = _escWin.key ? _tiles.get(_escWin.key) : null, vm = _escWin.key;
  const on = e => tile ? _onTile(e, tile)
    : vm ? (String(e.resource_id || '').split('/').pop() === vm || e.resource_id === vm) : e.id === _escWin.focus;
  const listed = new Map((_toJudge || []).filter(on).map(c => [c.id, c]));
  const out = Object.values(_escById).filter(on).map(e => Object.assign({}, listed.get(e.id) || {}, e));
  for (const [id, c] of listed) if (!Object.hasOwn(_escById, id)) out.push(c);
  return out;
}
function _escWinJudgeable(cards) { return cards.filter(c => _toJudge.some(x => x.id === c.id)).map(c => c.id); }
// A group's title, as its tile titles it (RTT1b).
function _escGroupLabel(group, oor) {
  const e = group[0], pct = e.confidence ? Math.round(e.confidence * 100) + '%' : '';
  return _isHeld(e) ? `${actionLabelVerb(e.action)}${pct ? ` (${pct})` : ''} — ${_heldWord(e, oor)}`
    : _isExecuted(e) ? `${actionLabel(e.action)} — done alone, to judge`
    : _isSnapshotPending(e) ? 'Snapshot recommended'
    : e.escalation_type === 'write_blocked' ? `${actionLabelVerb(e.action) || e.action || '?'} — write blocked`
    : e.escalation_type === 'action_failed' ? `${actionLabelVerb(e.action) || e.action || '?'} — failed`
    : _sharedTitle(group);
}
// A group's own gesture and its Cmd; its Ack only where nothing is to judge — a card to judge has its own. Its gesture
// only while a card of the group still waits (the state's), aimed at that card: a group of acknowledged cards, still to
// judge, offers no Approve nor Snapshot (JUG6 review — « Snapshot » would really run).
function _escGroupGestures(group, key, vmName) {
  const ids = group.map(g => g.id).join(',');
  const e = group.find(g => Object.hasOwn(_escById, g.id));
  if (!e) return '';
  if (e.action === 'improve_detection' && e.proposal_id) {
    return `<button class="action" style="color:var(--green)" ${_on('click', 'approveRuleAndClose', e.proposal_id, e.id)}>✓ Approve</button>
       <button class="action" style="color:var(--red)" ${_on('click', 'rejectRuleAndClose', e.proposal_id, e.id)}>✗ Reject</button>`;
  }
  const own = e.escalation_type === 'readiness_hold' ? `<button class="action primary" ${_on('click', 'openActivation', vmName)}>⚡ Review & turn on</button>`
    : _isHeld(e) ? `<button class="action primary" ${_on('click', 'approveActionAndClose', e.id, vmName)}>▶ Approve & execute</button>`
    : _isSnapshotPending(e) ? `<button class="action" ${_on('click', 'snapshotAndClose', vmName)}>📸 Snapshot</button>` : '';
  const ack = group.some(_isDecisionCard) ? '' : `<button class="action" ${_on('click', 'ackAllAndClose', ids)}>✓ Ack</button>`;
  return `${own}${ack}<button class="action" ${_on('click', 'openCommandModal', e.id, key)}>📋 Cmd</button>`;
}
// What a card out of To judge says in place of its answers: judged, skipped, or older than its 7 days.
function _escWinJudged(c) {
  if (c.verdict) return `judged: ${_verdictSaid(c)}`;
  if (c.skipped) return 'skipped — never judged';
  return `not in TO JUDGE (older than 7 days?) — glorfindel verdict ${String(c.id || '').slice(0, 8)} right|wrong|unsure`;
}
function _escWindowGroup(group, tile, judgeable) {
  const key = _escWin.key, vmName = tile ? tile.vm_name : (key || '');
  const e = group[0], count = Number(group.length), B = _batch.group;
  const mine = group.filter(g => judgeable.includes(g.id)).map(g => g.id);
  const all = mine.length > 0 && mine.every(id => B.picked.has(id));
  const box = mine.length ? `<label class="judge-pick" ${_on('click', 'stop')} title="Check its cards to judge"><input type="checkbox" aria-label="Check this group"${all ? ' checked' : ''} ${_on('change', 'pickGroupOf', mine.join(','))}></label>` : '';
  const ctx = _escCtx(e, '', _isHeld(e) || ['write_blocked', 'action_failed'].includes(e.escalation_type), _sharedRuleTitle(group), _groupRules(group).size > 1);
  const cards = group.map(g => !_isDecisionCard(g) ? _cardDetail(g, vmName)
    : _jcHtml(g, 'w', { vmName, oor: _isOor(tile), pick: judgeable.includes(g.id) ? 'pickGroup' : '', picked: B.picked.has(g.id),
                        focus: g.id === _escWin.focus, judged: judgeable.includes(g.id) ? '' : _escWinJudged(g) })).join('');
  return `<div class="esc-win-group">
      <div class="esc-win-h">${box}<span class="esc-win-t">${_attr(_escGroupLabel(group, _isOor(tile)))}</span>${e.source === 'exercise' ? '<span class="chip-exercise">EXERCISE</span>' : ''}${count > 1 ? `<span class="esc-win-n">×${count}</span>` : ''}
        <span class="esc-win-g">${_escGroupGestures(group, key, vmName)}</span></div>
      ${ctx ? `<div class="esc-win-ctx">${ctx}</div>` : ''}${_forensicNote(group)}${cards}
    </div>`;
}
function _renderEscWindow() {
  const body = document.getElementById('modal-body');
  if (!body) return;
  const typed = _typed(body), scroll = body.scrollTop, B = _batch.group;
  const tile = _escWin.key ? _tiles.get(_escWin.key) : null;
  const cards = _escWinCards(), judgeable = _escWinJudgeable(cards), now = new Set(cards.map(c => c.id));
  for (const id of [...B.picked]) if (!judgeable.includes(id)) B.picked.delete(id);
  for (const c of cards) _escWin.seen.set(c.id, c);
  const gone = [..._escWin.seen.values()].filter(c => !now.has(c.id));
  const all = judgeable.length > 0 && judgeable.every(id => B.picked.has(id));
  body.innerHTML = `<div class="esc-win">
      <div class="esc-win-top" ${_on('click', 'stop')}>${judgeable.length ? `<label class="judge-all"><input type="checkbox"${all ? ' checked' : ''} ${_on('change', 'pickGroupAll')}> select all ${Number(judgeable.length)}</label>` : ''}
        <span class="jc-dim">${Number(cards.length)} card${cards.length === 1 ? '' : 's'} · ${Number(judgeable.length)} to judge</span>
        ${_batchPanel('group')}</div>
      ${_groupEscs(cards).map(g => _escWindowGroup(g, tile, judgeable)).join('')}
      ${gone.length ? `<div class="esc-win-gone"><div class="jc-dim">Done in this window</div>${gone.map(c => `<div class="jc-gone">✓ ${_attr(c.action ? actionLabelVerb(c.action) : escTitle(c))} · ${_attr(String(c.id || '').slice(0, 8))} — ${_attr(_escWin.given[c.id] || 'handled')}</div>`).join('')}</div>` : ''}
      ${cards.length ? '' : '<div class="jc-dim">Nothing waits here any more.</div>'}
    </div>`;
  _retype(body, typed);
  body.scrollTop = scroll;
  if (_isOor(tile)) _dropWrites(body);   // GRP1: its cards judged, nothing written in Azure
  _applyReadOnlyGuards(body);
}
// SKY17 (#1857; Jonathan 07/12, on a mockup): in the sky, the details window at the lists' zoom (SKY15: up to ×1.5 on
// a wide screen, 1 in FHD), its bound on the screen the wide window's own (92vh). The bubble stays at ×1: larger, it
// goes under its VM and scrolls (measured at 34″). Any other window as it is; closed, at ×1 again (closeModal).
function _detailsZoom(m) {
  const z = _skyFull() && _skyLayout ? _skyLayout.zoom || 1 : 1;
  m.style.zoom = z === 1 ? '' : String(z);
  m.style.maxHeight = z === 1 ? '' : 92 / z + 'vh';
  m.dataset.lists = '1';
}
// SKY23 (Jonathan 16/12, from the 34″ to half of it and back, the details window open: « pas de rescaling des
// modales ? »): at each resize, the details window open — or a window opened from it, which keeps its zoom — takes the
// lists' zoom again, its bound with it; out of the full sky, 1. Before, its zoom was read at its opening only: opened
// at ×1.5, it covered the half screen; opened there at 1, it stayed small on the 34″. Its mark (`data-lists`) set at
// its zoom, taken off by closeModal, the one way a window closes.
function _detailsRezoom() {
  const m = document.querySelector('.modal');
  if (m && m.dataset.lists) _detailsZoom(m);
}
// `focusId`: the card it opens on — unfolded, unless the operator folded it (JUG10), and scrolled to.
function showEscModal(key, focusId) {
  const tile = key ? _tiles.get(key) : null, B = _batch.group;
  const again = _escWinOpen() && _escWin.key === (key || null);
  if (!again) {
    Object.assign(_escWin, { key: key || null, focus: focusId || '', seen: new Map(), given: {} });
    if (!B.running) Object.assign(B, { picked: new Set(), ask: null, result: null, note: '' });
  } else if (focusId) _escWin.focus = focusId;
  if (!_escWinCards().length) { toast('Nothing waits on ' + ((tile && tile.label) || key || 'this card')); return; }
  if (focusId) _jcFocus(focusId);
  // Named by its tile; a card on none by what it is about — SLF1: a detection attributed to no VM never by its anchor.
  const card = focusId ? (_escById[focusId] || _toJudge.find(c => c.id === focusId)) : null;
  const said = tile ? (tile.label || tile.vm_name) : card ? (_unattributed(card) ? 'not attributed' : (_tileSaid(card) || String(card.resource_id || '').split('/').pop())) : key;
  _escWin.title = `Details — ${said || 'a card'}`;
  const m = document.getElementById('modal');
  document.getElementById('modal-title').textContent = _escWin.title;
  m.dataset.owner = 'esc-window';
  document.getElementById('modal-cmd').style.display = 'none';
  document.getElementById('modal-cancel').style.display = 'none';
  const btn = document.getElementById('modal-confirm');
  btn.textContent = 'Close';
  btn.className = 'action';
  btn.onclick = () => { closeModal(); document.getElementById('modal-cancel').style.display = ''; };
  document.querySelector('.modal').classList.add('wide');
  _detailsZoom(document.querySelector('.modal'));
  m.classList.add('open');
  _renderEscWindow();
  const at = focusId && document.getElementById('jc-' + focusId);
  if (at) at.scrollIntoView({ block: 'nearest' });
}
// JUG5, JUG6: a line of To judge opens its VM's window, on its card — in the sky, its tile pinned behind it.
function openJudgeLine(escId) {
  const r = _tileOfCard(escId);
  if (r && _skyFull() && typeof InfraSkyDraw !== 'undefined') InfraSkyDraw.pinTo({ a: r.key });
  showEscModal(r ? r.key : null, escId);
}
// JUG6: a card's Skip — never judged, out of To judge, its note with it (escalations.skip).
async function skipCard(escId, noteId) {
  const note = (document.getElementById(noteId)?.value || '').trim();
  try {
    const d = await _asked(`/api/escalations/${_seg(escId)}/skip`, { note });
    if (d.error) { toast('✗ ' + d.error); return; }
    toast('↷ Skipped — never judged, out of To judge');
    refreshObservation();
    refreshState();
  } catch (e) {
    toast('✗ ' + e.message);
  }
}

// The console's sections (/api/sections): Glorfindel always, each injector active or greyed.
function _sectionsConfig() {
  const d = _sectionsSeen;
  if (!d) return '';
  const rows = (d.sections || []).map(x => `<div class="cfg-row">
      <span class="cfg-key">${_attr(x.label)}</span>
      <span class="cfg-val">${x.always ? 'always on — the product'
        : x.active ? `<span class="cfg-badge ok">active</span> <span style="color:var(--dim)">${_attr(x.why)}</span>`
        : `<span class="cfg-badge">not set up</span> <span style="color:var(--dim)">${_attr(x.why)}</span>`}</span>
    </div>`).join('');
  return `<div class="cfg-section">
      <div class="cfg-section-title">Sections</div>${rows}
      <div style="color:var(--dim);font-size:10px;padding:4px 0 0">
        ${d.override ? 'Chosen at start (<code>--sections</code>).' : 'Detected from this host\'s runs.'}
        Annatar and Gothmog require Glorfindel; to choose them: <code>eregion console --sections annatar,gothmog</code>
        (or <code>EREGION_CONSOLE_SECTIONS</code>).
      </div>
    </div>`;
}
let _sectionsSeen = null;
Console.onSections(d => { _sectionsSeen = d; if (_configMode) refreshConfig(); });

// CFG3 (#1139): the view « Relaxed » (/api/config/relaxed) — what glorfindel-config.yaml relaxes, computed by
// the watch in its own directory (runs/glorfindel/config/relaxed.json); read here, never computed nor written.
// A view absent, unreadable, old, or a file refused: said, never shown as « nothing relaxed ».
let _relaxedSeen = null;
const _RELAXED_KIND = {
  default_mode: 'default mode', mode: 'mode', exclusion: 'exclusion', never_block: 'never_block',
  expected_admins: 'expected admins', forensic_access: 'investigation access', exposed_zone: 'exposed zone',
  named_network: 'named network', discovery_off: 'discovery off', expected_origin: 'expected origin',
  priority: 'priority level',   // CRT1: an entry of assets.list giving a priority only (PRI2a); its text, the watch's
};
const _LATENT_TIP = 'Changes nothing today: it screens the VM from the pattern and the default, or another entry '
  + 'gives the same — the day those go back to human-only or away, this one still relaxes.';
// CFG3c (#1154): an expected origin is in force only while the watch reads GLORFINDEL_LATERAL on — the state the
// watch wrote in the line (`in_force`), never guessed here: an expected origin without `in_force: true` is
// shown without effect, never as active.
const _OFF_TIP = 'Written, without effect: the watch reads GLORFINDEL_LATERAL off — nothing is set aside until it is on.';
const _ON_TIP = 'In force: the watch reads GLORFINDEL_LATERAL on — a detection from it is set aside, said and counted.';

function _forceBadge(e) {
  if (e.kind !== 'expected_origin' && e.in_force !== false) return '';
  return e.in_force === true
    ? ` <span class="cfg-badge warn" title="${_attr(_ON_TIP)}">in force</span>`
    : ` <span class="cfg-badge dim" title="${_attr(_OFF_TIP)}">without effect</span>`;
}

function _relaxedRow(e) {
  const reason = e.reason ? `« ${_attr(e.reason)} »` : '<span style="color:var(--dim)">no reason</span>';
  return `<div class="cfg-row relaxed-row" title="${_attr((Array.isArray(e.why) ? e.why : []).join(' ; '))}">
      <span class="cfg-key">${_attr(e.object)}</span>
      <span class="cfg-val">${_attr(_RELAXED_KIND[e.kind] || e.kind)} · ${_attr(e.what)}${e.latent
        ? ` <span class="cfg-badge warn" title="${_attr(_LATENT_TIP)}">latent</span>` : ''}${_forceBadge(e)} · ${reason}
        <span style="color:var(--dim)">· ${_attr((e.designates || {}).said || '')} · by ${_attr(e.by)}${e.since
          ? ' · since ' + _attr(e.since) : ''} · ${_attr(e.where)}</span></span>
    </div>`;
}

function _relaxedConfig() {
  const d = _relaxedSeen;
  if (!d) return '';
  const view = d.view || {};
  const entries = Array.isArray(view.entries) ? view.entries : null;
  const disc = view.discovery || {};
  const warns = [d.said, (view.override || {}).said || '', (view.lateral || {}).said || '',
    d.file_changed ? 'glorfindel-config.yaml changed since the watch computed this view: it computes it again within a minute' : '',
    entries && disc.state && disc.state !== 'read' ? `discovery not read (${disc.error || 'unknown'}): what a pattern designates is not known` : '',
  ].filter(Boolean).map(w => `<div class="relaxed-warn">⚠ ${_attr(w)}</div>`).join('');
  const none = entries && !entries.length
    ? '<div style="color:var(--dim);font-size:11px">Nothing relaxed in glorfindel-config.yaml.</div>' : '';
  return `<div class="cfg-section">
      <div class="cfg-section-title">Relaxed${entries ? ' · ' + Number(entries.length) : ''}</div>
      ${warns}${(entries || []).map(_relaxedRow).join('')}${none}
      <div style="color:var(--dim);font-size:10px;padding:4px 0 0">
        Read-only: computed by the watch from glorfindel-config.yaml (runs/glorfindel/config/relaxed.json), each
        entry classed as the watch classes a change. Who and when: the history below (Changes).
      </div>
    </div>`;
}

async function _fetchRelaxed() {
  try {
    const r = await fetch('/api/config/relaxed');
    _relaxedSeen = r.ok ? await r.json() : { said: `the view could not be read (HTTP ${Number(r.status)})`, view: null };
  } catch (e) {
    _relaxedSeen = { said: `the view could not be read (${e.message})`, view: null };
  }
}

async function refreshConfig() {
  const panel = document.getElementById('config-panel');
  try {
    const [cfgResp] = await Promise.all([fetch('/api/config'), _fetchRelaxed(), _fetchConfigHistory()]);
    const d  = await cfgResp.json();
    const az = d.azure;

    // No service-principal variables = a managed identity (the hosted VM) or az login:
    // judge by what Azure answered to this console's own reads (NSG inventory, vault),
    // not by the presence of AZURE_CLIENT_ID (a hosted Glorfindel showed "missing").
    const keyless  = !az.client_id;
    const readOk   = (_nsgItems && !_nsgItems.error) || (_backupItems && !_backupItems.error);
    const readErr  = (_nsgItems && _nsgItems.error) || (_backupItems && _backupItems.error) || '';
    const azBadge = !az.subscription_id ? '<span class="cfg-badge err">✗ AZURE_SUBSCRIPTION_ID not set</span>'
      : readOk  ? '<span class="cfg-badge ok">✓ connected</span>'
      : readErr ? `<span class="cfg-badge err" title="${_attr(String(readErr))}">✗ Azure read failed</span>`
      :           '<span class="cfg-badge">… checking</span>';

    panel.innerHTML = `${_assetsNotes(d.glorfindel_config)}
      <div class="cfg-section">
        <div class="cfg-section-title">Azure</div>
        <div class="cfg-row">
          <span class="cfg-key">status</span><span class="cfg-val">${azBadge}</span>
        </div>
        <div class="cfg-row">
          <span class="cfg-key">subscription</span><span class="cfg-val">${_attr(mask(az.subscription_id))}</span>
        </div>
        <div class="cfg-row">
          <span class="cfg-key">access</span><span class="cfg-val">${_state?.read_only
            ? '<span class="cfg-badge">👁 read-only</span> <span style="color:var(--dim)">GLORFINDEL_READ_ONLY=1</span>'
            : 'read &amp; write'}</span>
        </div>
        <div class="cfg-row">
          <span class="cfg-key">identity</span><span class="cfg-val">${keyless
            ? 'no secret — managed identity or az login'
            : 'service principal ' + _attr(mask(az.client_id)) + ' · tenant ' + _attr(mask(az.tenant_id))}</span>
        </div>
      </div>

      <div class="cfg-section">
        <div class="cfg-section-title">LLM</div>
        <div class="cfg-row">
          <span class="cfg-key">provider</span><span class="cfg-val">${_attr(d.llm.provider)}</span>
        </div>
        <div class="cfg-row">
          <span class="cfg-key">model</span><span class="cfg-val">${_attr(d.llm.model)} <span style="color:var(--dim)">${d.llm.source === 'deployment'
            ? '— set at deployment (GLORFINDEL_LLM_MODEL)'
            : '— code default (eregion_core/models.py)'}</span></span>
        </div>
        <div style="color:var(--dim);font-size:10px;padding:2px 0 4px">
          Not a setting of this page: changing the model changes who decides. Compare it first
          (<code>make llm-compare</code>), run it end to end on the bench, then set
          <code>GLORFINDEL_LLM_MODEL</code> in the deployment's environment and restart.
        </div>
        ${d.llm.base_url ? `<div class="cfg-row">
          <span class="cfg-key">base_url</span>
          <span class="cfg-val" style="color:var(--dim)">${_attr(d.llm.base_url)}</span>
        </div>` : ''}
      </div>

      <div class="cfg-section">
        <div class="cfg-section-title">Autonomy</div>
        <div class="cfg-row">
          <span class="cfg-key">default mode</span>
          <span class="cfg-val">
            <select id="default-mode" ${_on('change', 'defaultMode')}${_state?.read_only ? ' disabled title="Observe-only (read-only credentials): human-only is locked"' : ''}
              style="font-size:11px;background:var(--bg2);border:1px solid var(--border);color:var(--text);padding:2px 6px;border-radius:3px;cursor:pointer">
              <option value="human_only"${(_state?.autonomy_default||'human_only') === 'human_only' ? ' selected' : ''}>human-only (recommend)</option>
              <option value="non_disruptive"${(_state?.autonomy_default) === 'non_disruptive' ? ' selected' : ''}>non-disruptive (execute)</option>
            </select>
            <span id="default-ask"></span>
          </span>
        </div>
        ${_state?.read_only ? `<div style="color:var(--blue);font-size:10px;padding:4px 0 6px">
          🔒 Locked to human-only. This console runs with read-only credentials
          (<code>GLORFINDEL_READ_ONLY=1</code> in its environment, read-only Azure rights), set when
          it was deployed for the observation. To let Glorfindel act, the deployment changes —
          write rights on the monitored resources and that variable removed — not this page.
        </div>` : ''}
        ${_state?.read_only ? '' : `<div style="color:var(--dim);font-size:10px;padding:4px 0 0">
          Per-asset overrides are set from each VM card. In non-disruptive, each VM is
          checked first: a ready VM acts alone, a VM with reserves stays in human-only
          until you confirm them.
        </div>`}
      </div>

      ${_prioritiesConfig(d.glorfindel_config)}

      ${_relaxedConfig()}

      ${_changesConfig()}

      ${_sectionsConfig()}

      <div style="padding:12px 0 0;color:var(--dim);font-size:11px">
        Monitoring backends, detection rules and action backends are visible on Glorfindel's infrastructure map.
      </div>`;
    _defaultAskPaint();                            // ACT1: a default asked, still going or not applied

  } catch (e) {
    panel.innerHTML = `<div style="color:var(--red);padding:16px">Failed to load config: ${_attr(e.message)}</div>`;
  }
}

// ── Data constants (used by infra cards) ──────────────────────────────────────

const ACTION_GROUPS = [
  { label: 'NSG',    actions: ['isolate_vm', 'block_suspicious_ip'] },
  { label: 'Backup', actions: ['restore_from_backup'] },
  { label: 'Compute',actions: ['snapshot'] },
  // P4: can the rules see this VM? Disk write counter and its cadence, Syslog, and each
  // rule that covers it — a blind VM no longer looks normal.
  { label: 'Detection', actions: ['detection'] },
];

function _worstStatus(checks, actions) {
  const relevant = checks.filter(c =>
    actions.some(a => c.action.split(/,\s*/).includes(a)));
  if (!relevant.length) return 'skip';
  if (relevant.some(c => c.status === 'fail'))  return 'fail';
  if (relevant.some(c => c.status === 'warn'))  return 'warn';
  if (relevant.every(c => c.status === 'ok'))   return 'ok';
  return 'skip';
}

// Escape what the page did not write itself — a card, a rule, a feed entry, an error:
// text from Azure, the model or a rule (#254) — for the page's text or a double-quoted
// attribute (title). Newlines → &#10; so tooltips wrap. Not a number nor a string: as text.
function _attr(s) {
  return String(s ?? '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/'/g, '&#39;')
    .replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n/g, '&#10;');
}
// A segment of a route's path, from a name the page did not choose (a VM, a card's id): a `?`,
// `#` or `/` in it would change the route (SEC1).
function _seg(s) { return encodeURIComponent(String(s ?? '')); }
// A change sent to the console (SEC1): always a JSON object — the server refuses a change
// without one, or of another type; the browser adds the page's Origin, which it checks.
function _post(url, body, method = 'POST') {
  return fetch(url, { method, headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify(body ?? {}) });
}
// What an element does on an event, without an inline handler (#257: script-src 'self' refuses
// them): `data-on-click="showEscModal"`, and its arguments as JSON in `data-click-args`, escaped
// like any attribute. _dispatch reads them back; the action is looked up in ACTIONS.
function _on(event, action, ...args) {
  return `data-on-${event}="${action}"` + (args.length ? ` data-${event}-args="${_attr(JSON.stringify(args))}"` : '');
}

// Full audit detail (message + fix) for a readiness group — surfaced as a tooltip
// so ✗ NSG / ✗ Backup explain WHY without going to the CLI.
function _groupDetail(checks, actions) {
  const relevant = checks.filter(c =>
    actions.some(a => c.action.split(/,\s*/).includes(a)));
  if (!relevant.length) return '';
  return relevant.map(c => {
    let s = `${c.message || c.status}`;
    if (c.fix) s += `\nFix: ${c.fix}`;
    return s;
  }).join('\n');
}

// ── Config + audit data refresh ────────────────────────────────────────────────

async function refreshCfgData() {
  try {
    const r = await fetch('/api/config');
    if (!r.ok) throw new Error(String(r.status));   // an error's body is never the config
    _cfgData = await r.json();
    _cfgFailed = false;
    renderInfra();
  } catch (e) { _cfgFailed = true; renderInfra(); }
}

async function refreshAuditData() {
  if (_auditLoading) return;
  _auditLoading = true;
  renderInfra();
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 20000);
  try {
    const r = await fetch('/api/audit', { signal: ctrl.signal });
    // An answer that is not an audit is a failure, said as one (TOPO1b #949): before, an HTTP error
    // with a JSON body (a 404 or a 422 `{detail}`, a proxy's) was read as an audit without VMs, every
    // card silent. A body that is not JSON (Starlette's 500) already failed at r.json().
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const d = await r.json();
    if (!Array.isArray(d?.audits)) throw new Error('the answer holds no audit');
    _auditData    = d;
    _auditLastRun = new Date().toISOString();
    _auditStale   = null;
  } catch (e) {
    const msg = e.name === 'AbortError' ? 'timeout (20s)' : e.message;
    // Resilience: keep the last good audit so a transient RSV timeout (likely with
    // 15 VMs × 3 checks) doesn't wipe every card — just flag the data stale.
    if (_auditData && Array.isArray(_auditData.audits) && _auditData.audits.length) _auditStale = msg;
    else _auditData = { audits: [], error: msg };
  } finally {
    clearTimeout(timer);
    _auditLoading = false;
    renderInfra();
  }
}

async function refreshBackups() {
  if (_backupLoading) return;
  _backupLoading = true;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 20000);
  try {
    const r = await fetch('/api/backups', { signal: ctrl.signal });
    _backupItems = await r.json();   // {vault, items[], error?}
    _backupStale = null;
  } catch (e) {
    const msg = e.name === 'AbortError' ? 'timeout (20s)' : e.message;
    // Keep last good inventory on a transient failure; flag stale instead of wiping.
    if (_backupItems && Array.isArray(_backupItems.items) && _backupItems.items.length) _backupStale = msg;
    else _backupItems = { vault: null, items: [], error: msg };
  } finally {
    clearTimeout(timer);
    _backupLoading = false;
    renderInfra();
  }
}

async function refreshNsgs() {
  if (_nsgLoading) return;
  _nsgLoading = true;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 20000);
  try {
    const r = await fetch('/api/nsgs', { signal: ctrl.signal });
    _nsgItems = await r.json();   // {nsgs[], error?}
    _nsgStale = null;
  } catch (e) {
    const msg = e.name === 'AbortError' ? 'timeout (20s)' : e.message;
    if (_nsgItems && Array.isArray(_nsgItems.nsgs) && _nsgItems.nsgs.length) _nsgStale = msg;
    else _nsgItems = { nsgs: [], error: msg };
  } finally {
    clearTimeout(timer);
    _nsgLoading = false;
    renderInfra();
  }
}

// ── Events (#257) ──────────────────────────────────────────────────────────────
// No handler is written into the page: an element names its action (_on), and one listener per
// event, on the document, calls it. The nearest element with an action takes the event, as the
// inline handlers' stopPropagation() did for a button inside a card. Capture phase: an action
// that stops the event (the capability popover) stops it before the document's other listeners.
// The table is closed: a name that is not in it does nothing — never a global found by its name.
let _event = null, _target = null;     // the event an action runs for, and its element
// JUG12: what a <summary>'s click makes its <details> — the page's actions run in capture, before the browser folds it.
function _foldTo() { const d = _target && _target.parentElement; return d && d.tagName === 'DETAILS' ? !d.open : undefined; }

const ACTIONS = {
  confirmExtendSubnet, confirmRelease, confirmReset, confirmRestore, confirmUnblockIp, doAckAll,
  doApproveAction, doApproveRule, doRejectRule, doSnapshot, openActivation,
  openCommandModal, refreshAuditVm, refreshBackups, restorePoints, showCoverageModal, showEscModal,
  showIsolationModal, showReasoning, showRuleByIdx, toggleAsset, toggleBackend, closeModal,
  filterBlocks, showBlocks,                       // a VM's blocks, in their window (CON-K)
  verifyIdentity,                                 // an identity card's plan, read again on Graph by the watch (IR1a)
  askIdentity,                                    // an identity card's verb, deposited for identity (IR1ce)
  liftAsk, confirmKeepInQuarantine, confirmReleaseHold, verifyDoor,   // LEV5: the lift and its door (lift_card.js)
  openJudgeLine,                                  // a line of TO JUDGE: its VM's window, on its card (JUG5, JUG6)
  // JUG6: a card's answers, where it is drawn ('list': To judge; 'w': its VM's window) — its note that place's.
  judgeIn(where, id, verdict, cause) { if (where !== 'list' && where !== 'w') return; if (where === 'w') _escWin.given[id] = 'judged ' + _verdictSaid({ verdict, verdict_cause: cause }); judgeCard(id, verdict, cause, _jcNote(where, id)); },
  ackIn(where, id) { if (where === 'w') _escWin.given[id] = 'acknowledged'; doAck(id).then(refreshObservation); },
  skipIn(where, id) { if (where !== 'list' && where !== 'w') return; if (where === 'w') _escWin.given[id] = 'skipped — never judged'; skipCard(id, _jcNote(where, id)); },
  judgeMore(where, id) { _jcFold(where, id); if (where === 'list') renderToJudge(); else _escWindowAgain(); },   // the fold kept (JUG10)
  judgeNotes(id) { if (typeof id !== 'string') return; _jcNotesFold(id); renderToJudge(); _escWindowAgain(); },   // its notes in full, wherever drawn (JUG10)
  confirmProposedIn(where, id) { if (where === 'list' || where === 'w') confirmProposed(id, _jcNote(where, id)); },
  copyAddr,                                       // a VM's address, copied from its card (IPS1)
  toggleNet(key) { if (_vmNetFolded.has(key)) _vmNetFolded.delete(key); else _vmNetFolded.add(key); renderInfra(); },   // SKY10
  mobileTab,                                      // a phone's section, picked in its tab bar (MOB4)
  setGroupBy,                                     // the tiles grouped, this browser's choice (GRP1)
  setInfraView, toggleRow, setTableFilter, clearTableFilter, tableAll,   // the map as a table (TBL1)
  // JUG3: several cards judged at once — a box read only from the page's own checkbox.
  // JUG7: a group of To judge unfolded or folded — in the sky, the lists placed again at once (its height changed);
  // its box checks or lets go its cards among those shown.
  foldJudgeGroup(k) { const fromFold = !!_target?.classList?.contains('grp-fold'); _judgeGroupOpen.has(k) ? _judgeGroupOpen.delete(k) : _judgeGroupOpen.add(k); renderToJudge(); if (_skyFull()) { _skyLists(); _skyPlaceAll(); } if (fromFold) _judgeGroupRefocus(document.getElementById('judge-list'), k); },
  pickJudgeGroup(k) { if (_target instanceof HTMLInputElement && _target.type === 'checkbox') { for (const c of _judgeGroupCards(_judgeShown(), k)) _target.checked ? _batch.list.picked.add(c.id) : _batch.list.picked.delete(c.id); _batch.list.ask = null; _batch.list.result = null; renderToJudge(); } },
  pickJudge(id) { if (_target instanceof HTMLInputElement && _target.type === 'checkbox') { _target.checked ? _batch.list.picked.add(id) : _batch.list.picked.delete(id); _batch.list.ask = null; _batch.list.result = null; renderToJudge(); } },
  pickAllJudge() { if (_target instanceof HTMLInputElement && _target.type === 'checkbox') { _batch.list.picked = new Set(_target.checked ? _judgeShown().map(c => c.id) : []); _batch.list.ask = null; _batch.list.result = null; renderToJudge(); } },
  // JUG6: in a VM's window — a card, a group's cards to judge, all of them; only cards still to judge.
  pickGroup(id) { if (_target instanceof HTMLInputElement && _target.type === 'checkbox') { _target.checked ? _batch.group.picked.add(id) : _batch.group.picked.delete(id); _batch.group.ask = null; _batch.group.result = null; _escWindowAgain(); } },
  pickGroupOf(ids) { if (_target instanceof HTMLInputElement && _target.type === 'checkbox') { const on = _target.checked, open = _escWinJudgeable(_escWinCards()); String(ids || '').split(',').filter(id => open.includes(id)).forEach(id => on ? _batch.group.picked.add(id) : _batch.group.picked.delete(id)); _batch.group.ask = null; _batch.group.result = null; _escWindowAgain(); } },
  pickGroupAll() { if (_target instanceof HTMLInputElement && _target.type === 'checkbox') { _batch.group.picked = new Set(_target.checked ? _escWinJudgeable(_escWinCards()) : []); _batch.group.ask = null; _batch.group.result = null; _escWindowAgain(); } },
  batchNote(where) { if (Object.hasOwn(_batch, where) && _target instanceof HTMLInputElement) _batch[where].note = _target.value.slice(0, 300); },
  askBatch(where, verdict, cause) { if (!Object.hasOwn(_batch, where) || !_BATCH_GESTURES.includes(verdict) || (cause !== undefined && !_CAUSES.includes(cause))) return; const B = _batch[where]; if (!B.picked.size) return; if (_batchRunning()) { toast('⏳ A batch is being judged: wait for its end'); return; } B.ask = { verdict, cause: cause || '', note: B.note.trim(), ids: [...B.picked] }; B.result = null; _batchRender(where); },
  runBatch(where) { if (Object.hasOwn(_batch, where)) _runBatch(where); },
  cancelBatch(where) { if (Object.hasOwn(_batch, where)) { _batch[where].ask = null; _batchRender(where); } },
  closeBatchResult(where) { if (Object.hasOwn(_batch, where) && _batch[where].result) { _batch[where].result = null; _batchRender(where); } },   // JUG4
  clearBatch(where) { if (Object.hasOwn(_batch, where)) { Object.assign(_batch[where], { picked: new Set(), ask: null, result: null }); _batchRender(where); } },
  openWatchCards, ackWatchCards,                  // the watch's own cards, from its node (MBV1)
  showHeld, clearJudgeFilter,                     // TO JUDGE on the cards the action breaker held (GRD1)
  refuseProposed,                                 // VP1: a verdict proposed on an exercise card refused (its Confirm: confirmProposedIn)
  answerException,                                // PRT3: an exception of the gate accepted or refused
  judgeHypothesis, acceptLesson,                  // ENQ6a: a verdict on a hypothesis, a lesson of the client's layer (enquiry_card.js)
  acceptThreshold,                                // CAL1: a lower threshold the verdicts hold, accepted (threshold_card.js)
  _glowNsgVms,
  stop() {},                                      // only keeps the click from the element around
  dossierFold(id) { if (typeof id === 'string' && typeof _dossierFold === 'function') _dossierFold(id, _foldTo()); },   // DOS6, JUG12
  enquiryFold(id) { if (typeof id === 'string' && typeof _enquiryFold === 'function') _enquiryFold(id, _foldTo()); },   // DPL1, JUG12
  ackAllAndClose(ids) { doAckAll(ids); closeModal(); },
  snapshotAndClose(vm) { doSnapshot(vm); closeModal(); },
  approveRuleAndClose(pid, id) { doApproveRule(pid, id); closeModal(); },
  rejectRuleAndClose(pid, id) { doRejectRule(pid, id); closeModal(); },
  // APR1 (#1480): the window closed first — a block's approval opens its scope's choice in this same window,
  // which closing after would shut at once: nothing deposited, nothing said.
  approveActionAndClose(id, vm) { closeModal(); doApproveAction(id, vm); },
  approveScoped(escId, vm, scope, ip) { closeModal(); doApproveAction(escId, vm, ip ? { scope, ip } : { scope }); },
  capability(mode) { showCapabilityPopover(_event, mode); },
  // A mode is read from the page's own <select>: an element that only carries a value (an injected
  // <button value="non_disruptive">) changes nothing.
  modeChange(vm) {
    if (!(_target instanceof HTMLSelectElement)) return;
    if (_target.value === 'non_disruptive') openActivation(vm);
    else setAutonomyMode(vm, _target.value);
  },
  defaultMode() { if (_target instanceof HTMLSelectElement) setDefaultMode(_target.value); },
  letAskGo(vm) { _modeAsk.delete(String(vm || '')); _askPaint(String(vm || '')); },   // ACT1: a line not applied, let go
  skyUnpin() { if (typeof InfraSkyDraw !== 'undefined') InfraSkyDraw.unpin(); },   // SKY4: the card's ✕
  // SKY6: the bubble's ✕ (pinned: let go; opened by itself: closed), its « open its card ▸ », the legend's « more ».
  skyBubbleClose() { if (typeof InfraSkyDraw === 'undefined') return; if (InfraSkyDraw.pinned()) InfraSkyDraw.unpin(); else { _skyAuto = null; _skyBubble(); } },
  skyOpenCard() {
    if (typeof InfraSkyDraw === 'undefined') return;
    const key = _skyBubbleKey(), inside = document.getElementById('sky-bubble')?.contains(document.activeElement);
    if (!key) return;
    if (!InfraSkyDraw.pinned()) { _skyAuto = null; InfraSkyDraw.pinTo({ a: key }); }
    _skyCardFull = true; _skyPanel();
    if (inside) document.querySelector('#sky-panel .sky-card-x')?.focus({ preventScroll: true });   // the keyboard follows it
  },
  skyLegend() { _skyLegendToggle(); },
};

// mouseenter and mouseleave do not bubble: read from mouseover and mouseout, the move from one
// child to another left out.
const _EVENTS = { click: 'click', change: 'change', input: 'input',
                  mouseover: 'mouseenter', mouseout: 'mouseleave' };

function _dispatch(ev, name) {
  const el = ev.target instanceof Element ? ev.target.closest(`[data-on-${name}]`) : null;
  if (!el || ((name === 'mouseenter' || name === 'mouseleave') && el.contains(ev.relatedTarget))) return;
  const action = el.getAttribute(`data-on-${name}`);
  if (!Object.hasOwn(ACTIONS, action)) return;
  let args = [];
  try { args = JSON.parse(el.getAttribute(`data-${name}-args`) || '[]'); } catch (e) { return; }
  // Names, ids, indexes, a flag: never an object (doApproveAction's scope would skip its window).
  if (!Array.isArray(args) || !args.every(a => a === null || ['string', 'number', 'boolean'].includes(typeof a))) return;
  _event = ev; _target = el;
  try { ACTIONS[action](...args); } finally { _event = _target = null; }
}

for (const [type, name] of Object.entries(_EVENTS)) document.addEventListener(type, ev => _dispatch(ev, name), true);
// The modal's Cancel closes it, unless a screen gives it its own action (openActivation).
document.getElementById('modal-cancel').onclick = closeModal;

// ── Init ───────────────────────────────────────────────────────────────────────

(async function init() {
  _showMobileTab();          // a phone: the infra until the cards to judge are read (MOB4)
  await refreshCfgData();     // detection rules + known resources → renderInfra
  await refreshState();       // active incidents → renderInfra
  if (_IS_CONFIG) toggleConfig();   // /config: this page, opened on its configuration
  else if (new URLSearchParams(location.search).has('watch')) openWatchCards();   // MBV1: from the header's pill
  await refreshObservation();
  connectWS();
  setInterval(refreshObservation, 30000);  // cards to judge + the week's count
  setInterval(refreshCfgData,   30000);  // rules polling status
  setInterval(refreshAuditData, 300000); // backup/compute readiness (slow, Azure API)
  setInterval(refreshBackups,   300000); // vault inventory for RECOVER (slow, Azure API)
  setInterval(refreshNsgs,      300000); // NSG inventory for PROTECT (slow, Azure API)
  refreshAuditData();                    // first audit in background
  refreshBackups();                      // first vault inventory in background
  refreshNsgs();                         // first NSG inventory in background
})();
