// JUG7 (#1817, Jonathan 07/12 on a mockup): To judge's repeated cards on one line.
// The cards of one action, one kind of escalation and one rule — the real and the exercises apart — hold one line from
// 2 cards; a card alone is drawn as it is. A card without a rule is never grouped: two decisions of the model (two
// « Isolate VM » on two VMs) are two lines. SKY17 (#1857; Jonathan 07/12, on a mockup): but « Signal not processed »
// (cycle_failed: no action, no rule) says the same thing on each VM — those cards hold one line, « no rule ».
// Display only: nothing is written, each card keeps its verdict, the count counts cards. Folded at the opening; what
// is unfolded stays so across the redraws (this page's memory, never localStorage). Its box checks its cards for the
// batch bar (JUG3); its ▸ (a button: the keyboard reaches it) or a click on the line unfolds it, its cards drawn under
// it, in a margin, by judge_card.js as they are (their click opens their VM's window, their box checks them).
// JUG8 (#1977; Jonathan 11/12, on a mockup): a group of cards of the control plane says who made them (judge_who.js's
// _whoGroup): its authors and their count, their addresses, « ⚠ N new address »; « DETECT ONLY », its cards' hours,
// « nothing proposed ». Display only: grouped by rule still, each card its verdict.

const _judgeGroupOpen = new Set();

// One action, one kind, one rule, real or exercise; '' (never grouped) for a card without a rule — but the signals not
// processed, one key for all (SKY17). In JSON: no separator a rule's name could hold.
function _judgeGroupKey(c) {
  if (!c.rule_name && !c.action && c.escalation_type === 'cycle_failed')
    return JSON.stringify(['', 'cycle_failed', '', c.exercise || c.source === 'exercise' ? 'exercise' : 'real']);
  if (!c.rule_name) return '';
  return JSON.stringify([c.action || '', c.escalation_type || '', c.rule_name, c.exercise || c.source === 'exercise' ? 'exercise' : 'real']);
}

// The list's order kept (/api/to-judge: the newest first, the unreadable times at the head): a group where its first
// card is — its newest —, each card without a key on its own. [[key, cards], …]
function _judgeGroups(shown) {
  const out = [], at = new Map();
  for (const c of shown) {
    const k = _judgeGroupKey(c);
    if (k && at.has(k)) { at.get(k).push(c); continue; }
    const cs = [c];
    out.push([k, cs]);
    if (k) at.set(k, cs);
  }
  return out;
}

// ?card=<id>: the group that holds it unfolded, so that its card is there to scroll to.
function _judgeGroupFocus(shown, id) {
  if (!id) return;
  for (const [k, cs] of _judgeGroups(shown)) if (cs.length > 1 && cs.some(c => String(c.id) === String(id))) _judgeGroupOpen.add(k);
}

// The cards of a group among those shown (the filter of the action breaker, GRD1, applies).
function _judgeGroupCards(shown, k) {
  return k ? shown.filter(c => _judgeGroupKey(c) === k) : [];
}

// What a card is about, named as its own line names it (judge_card.js, _jcTarget): « VM vm1 », « user alice », the
// control plane; a card without a target (before AL1c), its resource's name, a VM if its id is one's. Its kind counts
// the group's targets.
const _JUDGE_GROUP_PLURAL = { vm: 'VMs', nsg: 'NSGs', resource_group: 'resource groups', identity: 'identities' };
function _judgeGroupTarget(c) {
  const t = _targetOf(c);
  if (!t) {
    const rid = String(c.resource_id || '');
    return { kind: /\/virtualMachines\//i.test(rid) ? 'vm' : '', name: rid.split('/').pop() };
  }
  return { kind: t.kind, name: t.kind === 'control_plane' ? _TARGET_KINDS[t.kind]
    : (t.kind === 'identity' ? (t.identity_type || 'identity') : _TARGET_KINDS[t.kind]) + ' ' + (t.name || '?') };
}

// One target: named; several of one kind: « 2 VMs », « 3 identities »; mixed, or without a kind: « N targets ».
function _judgeGroupTargets(cs) {
  const ts = new Map();
  for (const c of cs) { const t = _judgeGroupTarget(c); if (t.name) ts.set(t.name, t.kind); }
  if (ts.size < 2) return [...ts.keys()][0] || '';
  const kinds = [...new Set(ts.values())];
  return `${ts.size} ${(kinds.length === 1 && _JUDGE_GROUP_PLURAL[kinds[0]]) || 'targets'}`;
}

// The group's line. Its head: its box, its ▸, its action, its count and « critical » if one of its cards is — never
// at the end of a line cut (a narrow corner of the sky cuts the second) —, its time, its first card's. Its second
// line: « N checked » first when its box is half, then what its cards cover (addresses, targets, its rule or « no
// rule », its techniques). Its box full, half or empty. A card alone: no line.
function _judgeGroupHead(k, cs, picked) {
  if (cs.length < 2) return '';
  const c = cs[0], open = _judgeGroupOpen.has(k), n = cs.filter(x => picked.has(x.id)).length;
  const disruptive = ['isolate_vm', 'block_suspicious_ip'].includes(c.action);
  const title = c.action ? actionLabelVerb(c.action) : escTitle(c);
  const ips = [...new Set(cs.map(x => (x.action_params || {}).ip).filter(Boolean))];
  const ttps = [...new Set(cs.map(x => x.ttp).filter(Boolean))];
  const who = typeof _whoGroup === 'function' ? _whoGroup(cs) : null;      // JUG8: who made them
  const when = (who && who.range) || (c.time_unreadable ? '' : (c.first_seen ? _relTime(c.first_seen) : ''));
  const untimed = cs.filter(x => x.time_unreadable).length;
  const spread = [ips.length > 1 ? `${ips.length} addresses` : (ips[0] || ''), _judgeGroupTargets(cs),
    c.rule_name ? `rule ${c.rule_name}` : 'no rule', ttps.join(', '), who ? 'nothing proposed' : ''].filter(Boolean).join(' · ');
  const tip = [...new Set(cs.map(x => _judgeGroupTarget(x).name + ((x.action_params || {}).ip ? ' ← ' + x.action_params.ip : '')))].join('\n');
  const box = `<label class="judge-pick" ${_on('click', 'stop')} title="Check its ${Number(cs.length)} cards, to judge them at once">`
    + `<input type="checkbox" aria-label="Check the ${Number(cs.length)} cards of this group"${n === cs.length ? ' checked' : ''}${n && n < cs.length ? ' data-some="1"' : ''} ${_on('change', 'pickJudgeGroup', k)}></label>`;
  const fold = `<button type="button" class="grp-fold" aria-expanded="${open}" aria-label="${open ? 'Fold' : 'Unfold'} its ${Number(cs.length)} cards" ${_on('click', 'foldJudgeGroup', k)}>${open ? '▾' : '▸'}</button>`;
  return `<div class="judge-item judge-grp${disruptive ? ' disruptive' : ''}${n === cs.length ? ' picked' : ''}${open ? ' open' : ''}" ${_on('click', 'foldJudgeGroup', k)} title="${_attr(tip)}">`
    + `<div class="judge-head">${box}${fold}`
    + `<span class="judge-what" style="color:${disruptive ? 'var(--red)' : 'var(--orange)'}">${_attr(title)}</span>`
    + `<span class="grp-n">${Number(cs.length)} cards</span>`
    + (cs.some(x => x.severity === 'critical') ? '<span class="grp-crit">critical</span>' : '')
    + (c.exercise || c.source === 'exercise' ? '<span class="chip-exercise">EXERCISE</span>' : '')
    + (who ? _WHO_DETECT : '')
    + `<span style="flex:1"></span><span class="judge-ts">${_attr(when)}</span></div>`
    + (who ? who.line : '')
    + `<div class="judge-why judge-target" style="-webkit-line-clamp:1;color:var(--text)">`
    + (n && n < cs.length ? `<b style="color:var(--blue)">${Number(n)} checked</b> · ` : '') + _attr(spread)
    + (untimed ? ` · <span style="color:var(--yellow)">⚠ ${Number(untimed)} time unreadable</span>` : '') + '</div></div>';
}

// Its cards (`html`, drawn by judge_card.js): a card alone as it is; a group's in a margin under its line, if unfolded.
function _judgeGroupIn(k, n, html) {
  if (n < 2) return html;
  return _judgeGroupOpen.has(k) ? `<div class="judge-grp-in">${html}</div>` : '';
}

// After a fold from its ▸ (the keyboard's way): the focus back on the ▸ redrawn, never lost to the page's top.
function _judgeGroupRefocus(list, k) {
  const b = [...list.querySelectorAll('.grp-fold')].find(x => x.getAttribute('data-click-args') === JSON.stringify([k]));
  if (b) b.focus({ preventScroll: true });
}
