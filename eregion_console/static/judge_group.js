// JUG7 (#1817, Jonathan 07/12 on a mockup): To judge's repeated cards on one line.
// The cards of one action, one kind of escalation and one rule — the real and the exercises apart — hold one line from
// 2 cards; a card alone is drawn as it is. A card without a rule is never grouped: two decisions of the model (two
// « Isolate VM » on two VMs) are two lines. Display only: nothing is written, each card keeps its verdict, the count
// counts cards. Folded at the opening; what is unfolded stays so across the redraws (this page's memory, never
// localStorage). Its box checks its cards for the batch bar (JUG3); a click on the line unfolds it, its cards drawn
// under it, in a margin, by judge_card.js as they are (their click opens their VM's window, their box checks them).

const _judgeGroupOpen = new Set();

// One action, one kind, one rule, real or exercise; '' (never grouped) for a card without a rule.
function _judgeGroupKey(c) {
  if (!c.rule_name) return '';
  return [c.action || '', c.escalation_type || '', c.rule_name, c.exercise || c.source === 'exercise' ? 'exercise' : 'real'].join('|');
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

function _judgeGroupVm(c) {
  const t = _targetOf(c);
  return t ? (t.name || t.id || '') : (_ownTile(c) || String(c.resource_id || '').split('/').pop());
}

// The group's line: its action and its count, then what its cards cover (addresses, VMs, its rule, its technique,
// « critical » if one of them is); its time, its first card's. Its box full, half (« N checked ») or empty. A card
// alone: no line.
function _judgeGroupHead(k, cs, picked) {
  if (cs.length < 2) return '';
  const c = cs[0], open = _judgeGroupOpen.has(k), n = cs.filter(x => picked.has(x.id)).length;
  const disruptive = ['isolate_vm', 'block_suspicious_ip'].includes(c.action);
  const title = c.action ? actionLabelVerb(c.action) : escTitle(c);
  const ips = [...new Set(cs.map(x => (x.action_params || {}).ip).filter(Boolean))];
  const vms = [...new Set(cs.map(_judgeGroupVm).filter(Boolean))];
  const ttps = [...new Set(cs.map(x => x.ttp).filter(Boolean))];
  const when = c.time_unreadable ? '' : (c.first_seen ? _relTime(c.first_seen) : '');
  const untimed = cs.filter(x => x.time_unreadable).length;
  const spread = [ips.length > 1 ? `${ips.length} addresses` : (ips[0] || ''), vms.length > 1 ? `${vms.length} VMs` : (vms[0] || ''),
    `rule ${c.rule_name}`, ttps.join(', ')].filter(Boolean).join(' · ');
  const tip = [...new Set(cs.map(x => _judgeGroupVm(x) + ((x.action_params || {}).ip ? ' ← ' + x.action_params.ip : '')))].join('\n');
  const box = `<label class="judge-pick" ${_on('click', 'stop')} title="Check its ${Number(cs.length)} cards, to judge them at once">`
    + `<input type="checkbox" aria-label="Check the ${Number(cs.length)} cards of this group"${n === cs.length ? ' checked' : ''}${n && n < cs.length ? ' data-some="1"' : ''} ${_on('change', 'pickJudgeGroup', k)}></label>`;
  return `<div class="judge-item judge-grp${disruptive ? ' disruptive' : ''}${n === cs.length ? ' picked' : ''}${open ? ' open' : ''}" role="button" aria-expanded="${open}" ${_on('click', 'foldJudgeGroup', k)} title="${_attr(tip)}">`
    + `<div class="judge-head">${box}<span class="grp-fold">${open ? '▾' : '▸'}</span>`
    + `<span class="judge-what" style="color:${disruptive ? 'var(--red)' : 'var(--orange)'}">${_attr(title)}</span>`
    + `<span class="grp-n">${Number(cs.length)} cards</span>`
    + (c.exercise || c.source === 'exercise' ? '<span class="chip-exercise">EXERCISE</span>' : '')
    + `<span style="flex:1"></span><span class="judge-ts">${_attr(when)}</span></div>`
    + `<div class="judge-why judge-target" style="-webkit-line-clamp:1;color:var(--text)">${_attr(spread)}`
    + (cs.some(x => x.severity === 'critical') ? ' · <b style="color:var(--red)">critical</b>' : '')
    + (untimed ? ` · <span style="color:var(--yellow)">⚠ ${Number(untimed)} time unreadable</span>` : '')
    + (n && n < cs.length ? ` · <b style="color:var(--blue)">${Number(n)} checked</b>` : '') + '</div></div>';
}

// Its cards (`html`, drawn by judge_card.js): a card alone as it is; a group's in a margin under its line, if unfolded.
function _judgeGroupIn(k, n, html) {
  if (n < 2) return html;
  return _judgeGroupOpen.has(k) ? `<div class="judge-grp-in">${html}</div>` : '';
}
