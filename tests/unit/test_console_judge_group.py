"""JUG7 (#1817): To judge's repeated cards on one line (Jonathan, 07/12, on a mockup, one question at a time).

  1. by rule: the cards of one action, one kind of escalation and one rule — the real and the exercises apart —
     hold one line; a card without a rule is never grouped (two decisions of the model are two lines);
  2. from 2 cards: a card alone is drawn as it is;
  3. folded at the opening, what is unfolded kept across the redraws (this page's memory).

Display only: nothing written, each card keeps its verdict, the count counts cards. The group is where its first
card is (/api/to-judge: the newest first), says « critical » if one of its cards is; its box checks its cards for
the batch bar (JUG3), half checked with « N checked »; ?card= unfolds its group; in the sky, a group unfolded or
folded places the lists again at once (SKY14's lesson). judge_group.js's functions run as they are (js_engine).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
JG = (STATIC / "judge_group.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")

# The page's helpers the group reads, as doubles: an action's verb, a time (its target, the page's own _targetOf).
_DOUBLES = r"""
const actionLabelVerb = a => ({ block_suspicious_ip: 'Block suspicious IP', isolate_vm: 'Isolate VM' })[a] || a;
const escTitle = c => 'Escalation ' + c.escalation_type, _relTime = s => 'at ' + s;
const C = (id, o) => Object.assign({ id, action: 'block_suspicious_ip', escalation_type: 'recommendation',
  rule_name: 'ssh-bruteforce', ttp: 'T1110', first_seen: id }, o || {});
"""
_GROUP_FNS = ("_judgeGroupOpen", "_judgeGroupKey", "_judgeGroups", "_judgeGroupFocus", "_judgeGroupCards",
              "_JUDGE_GROUP_PLURAL", "_judgeGroupTarget", "_judgeGroupTargets", "_judgeGroupHead", "_judgeGroupIn",
              "_judgeGroupRefocus")


def _run(harness: str) -> dict:
    fns = js_engine.take(JS, "_attr", "_on", "_TARGET_KINDS", "_targetOf") + js_engine.take(JG, *_GROUP_FNS)
    return json.loads(js_engine.run(_DOUBLES + fns + harness))


def _action(name: str) -> str:
    """One entry of the closed ACTIONS table."""
    table = JS.split("const ACTIONS = {", 1)[1].split("\n};\n", 1)[0]
    line = next((row for row in table.splitlines() if row.strip().startswith(name + "(")), None)
    assert line, name
    return line


def _fn(name: str) -> str:
    m = re.search(r"\n(?:async )?function " + re.escape(name) + r"\(", JS)
    assert m, name
    return JS[m.start():].split("\n}\n", 1)[0]


# The page's renderToJudge, run as it is: its list and its count as doubles, each card drawn by a double of
# judge_card.js's _jcHtml that says its id, its box's action and its click (`line`). SETUP gives _toJudge (and may
# check cards, set ?card=, unfold groups); STEPS draws, as many times as it wants.
_RENDER = r"""
let _toJudge = [], _focusCard = null, _judgeHeld = '', scrolled = '';
const _batch = { list: { picked: new Set() } };
const boxes = [];
const list = { set innerHTML(h) { this.html = h; }, get innerHTML() { return this.html; },
  querySelectorAll: sel => (sel === 'input[data-some]' && list.html.includes('data-some') ? [boxes[0] = { indeterminate: false }] : []) };
const count = { textContent: '' };
const doc = { getElementById: id => id === 'judge-list' ? list : id === 'judge-count' ? count
  : (id.startsWith('judge-') && list.html.includes('id="' + id + '"') ? { scrollIntoView: () => { scrolled = id; } } : null) };
const _typed = () => null, _retype = () => {}, _showMobileTab = () => {}, _batchPanel = () => '<bar>';
const _judgeFilterChip = () => '', _ownTile = c => c.vm || '';
const _jcHtml = (c, where, o) => `<card id="judge-${c.id}" pick="${o.pick}" line="${o.line}">`;
const body = () => list.html.split('select all</label>')[1].replace('<bar>', '');
JUDGE_SHOWN
RENDER
SETUP
"""


def _render(setup: str) -> dict:
    harness = (_RENDER.replace("JUDGE_SHOWN", js_engine.take(JS, "_judgeShown"))
               .replace("RENDER", js_engine.take(JS, "renderToJudge").replace("document.", "doc."))
               .replace("SETUP", setup))
    return _run(harness)


def test_one_action_one_kind_one_rule_the_real_and_the_exercises_apart_from_two_cards():
    got = _run(r"""
const shown = [C('a', { target: { kind: 'vm', name: 'vm1' }, action_params: { ip: '203.0.113.7' } }),
  C('b', { target: { kind: 'vm', name: 'vm2' }, action_params: { ip: '203.0.113.8' } }),
  C('c', { exercise: true }), C('d', { source: 'exercise' }),          // the exercises: their own group
  C('e', { action: 'isolate_vm' }),                                     // another action: alone
  C('f', { escalation_type: 'detection_only' }),                        // another kind: alone
  C('g', { rule_name: 'other-rule' })];                                 // another rule: alone
emit(JSON.stringify(_judgeGroups(shown).map(([k, cs]) => cs.map(c => c.id))));
""")
    assert got == [["a", "b"], ["c", "d"], ["e"], ["f"], ["g"]]


def test_two_cards_without_a_rule_are_two_lines():
    """A reading of « the same rule » (Jonathan may contest it): two decisions of the model, no rule — two lines."""
    got = _render(r"""
_toJudge = [C('a', { rule_name: '', action: 'isolate_vm' }), C('b', { rule_name: undefined, action: 'isolate_vm' })];
renderToJudge();
emit(JSON.stringify({ groups: _judgeGroups(_toJudge).map(([k, cs]) => [k, cs.length]), body: body() }));
""")
    assert got["groups"] == [["", 1], ["", 1]]
    assert got["body"] == '<card id="judge-a" pick="pickJudge" line="true"><card id="judge-b" pick="pickJudge" line="true">'


# SKY17 (#1857; Jonathan 07/12, on a mockup, « « Not processed » seul »): a signal not processed (cycle_failed, no
# action, no rule) says the same thing on each VM — one line; the other cards without a rule stay alone.
_NOT_PROCESSED = r"""
const NP = (id, o) => C(id, Object.assign({ action: null, rule_name: '', escalation_type: 'cycle_failed' }, o || {}));
"""


def test_the_signals_not_processed_hold_one_line_the_real_and_the_exercises_apart():
    got = _run(_NOT_PROCESSED + r"""
const shown = [NP('a', { target: { kind: 'vm', name: 'vm1' } }), NP('b', { action: '', rule_name: undefined, target: { kind: 'vm', name: 'vm2' } }),
  NP('c', { exercise: true }), NP('d', { source: 'exercise' }),              // the exercises: their own line
  NP('e', { escalation_type: 'detection_only' }),                            // without a rule, another kind: alone
  NP('f', { action: 'isolate_vm' }), NP('f2', { action: 'isolate_vm' }),     // a decision of the model: alone, each
  NP('g', { rule_name: 'ssh-bruteforce' }), NP('h', { rule_name: 'ssh-bruteforce' })];   // with a rule: by its rule
emit(JSON.stringify(_judgeGroups(shown).map(([k, cs]) => cs.map(c => c.id))));
""")
    assert got == [["a", "b"], ["c", "d"], ["e"], ["f"], ["f2"], ["g", "h"]]


def test_the_line_of_the_signals_not_processed_says_no_rule_its_vms_and_their_techniques():
    got = _run(_NOT_PROCESSED + r"""
const shown = [NP('a', { target: { kind: 'vm', name: 'vm1' }, ttp: 'T1110' }),
  NP('b', { target: { kind: 'vm', name: 'vm2' }, ttp: 'T1486' }), NP('c', { target: { kind: 'vm', name: 'vm1' }, ttp: 'T1110' })];
const ruled = [NP('d', { rule_name: 'ssh-bruteforce' }), NP('e', { rule_name: 'ssh-bruteforce' })];
emit(JSON.stringify({ head: _judgeGroupHead(_judgeGroupKey(shown[0]), shown, new Set()),
  ruled: _judgeGroupHead(_judgeGroupKey(ruled[0]), ruled, new Set()) }));
""")
    head, first, second = _parts(got["head"])
    assert ">Escalation cycle_failed<" in first and '<span class="grp-n">3 cards</span>' in first   # escTitle's, not an action's
    assert "color:var(--orange)" in first                    # not disruptive
    assert second == "2 VMs · no rule · T1110, T1486"
    assert _parts(got["ruled"])[2].endswith("rule ssh-bruteforce · T1110")


def test_the_signals_not_processed_titled_as_the_page_titles_them():
    """The page's own escTitle: the group says what its cards say, « Signal not processed — triage by hand »."""
    fns = js_engine.take(JS, "_ESC_TITLES", "escTitle")
    assert "_looseTitle" in fns and "_heldTitle" in fns
    got = json.loads(js_engine.run(
        "const _looseTitle = () => '', _heldTitle = () => '', _ruleTitle = () => '', escLabel = t => t;\n"
        "const _DETECTION_ONLY = new Set(['detection_only']), ACTION_LABELS = {};\n" + fns
        + "emit(JSON.stringify(escTitle({ escalation_type: 'cycle_failed', action: null, rule_name: '' })));"))
    assert got == "Signal not processed — triage by hand"


def test_a_card_alone_is_drawn_as_it_is():
    got = _render(r"""
_toJudge = [C('a'), C('b', { rule_name: 'other' })];
renderToJudge();
emit(JSON.stringify(body()));
""")
    assert got == '<card id="judge-a" pick="pickJudge" line="true"><card id="judge-b" pick="pickJudge" line="true">'


def test_the_group_stays_where_its_first_card_is():
    """The list's order (/api/to-judge: the newest first): an older card of another rule between two of the group —
    the group is where its first card was, the other card after it."""
    got = _render(r"""
_toJudge = [C('new', { first_seen: '2026-12-07T09:00' }), C('other', { rule_name: 'x', first_seen: '2026-12-07T08:30' }),
  C('old', { first_seen: '2026-12-07T08:00' })];
renderToJudge();
const b = body();
emit(JSON.stringify({ order: _judgeGroups(_toJudge).map(([k, cs]) => cs.map(c => c.id)), head: b.startsWith('<div class="judge-item judge-grp'),
  other: b.indexOf('<card id="judge-other"'), ts: b.match(/class="judge-ts">([^<]*)</)[1] }));
""")
    assert got["order"] == [["new", "old"], ["other"]]
    assert got["head"] is True and got["other"] > 0        # the group first, then the other card
    assert got["ts"] == "at 2026-12-07T09:00"             # its first card's time, the newest


def test_folded_at_the_opening_unfolded_kept_across_the_redraws():
    got = _render(r"""
_toJudge = [C('a'), C('b')];
renderToJudge(); const first = body();
_judgeGroupOpen.add(_judgeGroupKey(_toJudge[0]));
renderToJudge(); const open1 = body(); renderToJudge(); const open2 = body();
emit(JSON.stringify({ first, open1, open2 }));
""")
    assert "<card" not in got["first"] and 'aria-expanded="false"' in got["first"] and "▸" in got["first"]
    assert got["open1"] == got["open2"]                    # a redraw keeps it unfolded
    assert 'aria-expanded="true"' in got["open1"] and "▾" in got["open1"]
    assert ('<div class="judge-grp-in"><card id="judge-a" pick="pickJudge" line="true">'
            '<card id="judge-b" pick="pickJudge" line="true"></div>') in got["open1"]


def test_the_line_says_its_action_its_count_what_it_covers_and_critical():
    got = _run(r"""
const shown = [C('a', { target: { kind: 'vm', name: 'vm1' }, action_params: { ip: '203.0.113.7' } }),
  C('b', { target: { kind: 'vm', name: 'vm2' }, action_params: { ip: '203.0.113.8' }, severity: 'critical' }),
  C('c', { target: { kind: 'vm', name: 'vm1' }, action_params: { ip: '203.0.113.9' } })];
const plain = [C('d', { target: { kind: 'vm', name: 'vm1' }, action_params: { ip: '203.0.113.7' } }), C('e', { target: { kind: 'vm', name: 'vm1' }, action_params: { ip: '203.0.113.7' } })];
emit(JSON.stringify({ head: _judgeGroupHead(_judgeGroupKey(shown[0]), shown, new Set()),
  plain: _judgeGroupHead(_judgeGroupKey(plain[0]), plain, new Set()) }));
""")
    head, first, second = _parts(got["head"])
    assert ">Block suspicious IP<" in first and '<span class="grp-n">3 cards</span>' in first
    assert second == "3 addresses · 2 VMs · rule ssh-bruteforce · T1110"
    # « critical » in the head, right after the count, before the time — never at the end of the second line, which a
    # narrow corner of the sky cuts (review, JUG7 r1).
    assert '<span class="grp-n">3 cards</span><span class="grp-crit">critical</span><span style="flex:1">' in first
    assert "critical" not in second
    assert 'title="VM vm1 ← 203.0.113.7&#10;VM vm2 ← 203.0.113.8&#10;VM vm1 ← 203.0.113.9"' in head   # each VM, its address
    assert "×" not in head                                  # « N cards », never the occurrences' « N× »
    # One address, one VM: they are named, as a card names them.
    assert _parts(got["plain"])[2] == "203.0.113.7 · VM vm1 · rule ssh-bruteforce · T1110" and "critical" not in got["plain"]


def _parts(head: str) -> tuple[str, str, str]:
    """A group's line, its head (box, ▸, action, count, critical, time), its second line's text."""
    first = head.split('<div class="judge-head">', 1)[1].split("</div>", 1)[0]
    second = head.split('<div class="judge-why judge-target"', 1)[1].split(">", 1)[1].split("</div>", 1)[0]
    return head, first, second


def test_the_targets_counted_by_their_kind_as_a_card_names_them():
    """Review JUG7 r1: a group of identity cards never says « 2 VMs »; a target of an unknown kind is not one (the
    page's _targetOf), the card then named by its resource, a VM if its id is one's; mixed kinds, « targets »."""
    got = _run(r"""
const L = cs => _judgeGroupTargets(cs);
emit(JSON.stringify({
  ids: L([C('a', { target: { kind: 'identity', identity_type: 'user', name: 'alice' } }),
          C('b', { target: { kind: 'identity', identity_type: 'service principal', name: 'app1' } })]),
  one: L([C('a', { target: { kind: 'identity', identity_type: 'user', name: 'alice' } }),
          C('b', { target: { kind: 'identity', identity_type: 'user', name: 'alice' } })]),
  plane: L([C('a', { target: { kind: 'control_plane' } }), C('b', { target: { kind: 'control_plane' } })]),
  mixed: L([C('a', { target: { kind: 'vm', name: 'vm1' } }), C('b', { target: { kind: 'nsg', name: 'nsg1' } })]),
  unknown: L([C('a', { target: { kind: 'printer', name: 'p1' }, resource_id: '/s/x/virtualMachines/vm9' }),
              C('b', { resource_id: '/s/x/virtualMachines/vm8' })]),
  other: L([C('a', { resource_id: '/s/x/Microsoft.Compute/VirtualMachines/vm9' }),
            C('b', { resource_id: '/s/x/storageAccounts/st1' })]),
  vms: L([C('a', { target: { kind: 'vm', name: 'vm1' } }), C('b', { target: { kind: 'vm', name: 'vm2' } })]) }));
""")
    assert got["ids"] == "2 identities" and got["one"] == "user alice" and got["plane"] == "the control plane"
    assert got["mixed"] == "2 targets" and got["vms"] == "2 VMs"
    assert got["unknown"] == "2 VMs"                        # vm9 and vm8, by their resource (the sample's cards)
    assert got["other"] == "2 targets"                      # a VM (any case) and a storage account


def test_its_fold_is_a_button_the_keyboard_reaches():
    """Review JUG7 r1: a folded group's cards reachable from the keyboard — its ▸ a button, its state on it; the line
    keeps its click, never a role="button" around a checkbox."""
    got = _run(r"""
const shown = [C('a'), C('b')], k = _judgeGroupKey(shown[0]);
const folded = _judgeGroupHead(k, shown, new Set());
_judgeGroupOpen.add(k);
emit(JSON.stringify({ folded, open: _judgeGroupHead(k, shown, new Set()), k }));
""")
    button = re.compile(r'<button type="button" class="grp-fold" aria-expanded="(\w+)" aria-label="([^"]+)" '
                        r'data-on-click="foldJudgeGroup" data-click-args="([^"]+)">([^<]+)</button>')
    m = button.search(got["folded"])
    assert m and m.group(1) == "false" and m.group(2) == "Unfold its 2 cards" and m.group(4) == "▸"
    assert json.loads(m.group(3).replace("&quot;", '"')) == [got["k"]]
    m = button.search(got["open"])
    assert m and m.group(1) == "true" and m.group(2) == "Fold its 2 cards" and m.group(4) == "▾"
    line = got["folded"].split(">", 1)[0]
    assert 'data-on-click="foldJudgeGroup"' in line and "role=" not in line and "aria-expanded" not in line
    assert json.loads(got["k"]) == ["block_suspicious_ip", "recommendation", "ssh-bruteforce", "real"]   # in JSON


def test_the_group_box_full_half_or_empty():
    got = _run(r"""
const shown = [C('a'), C('b'), C('c')], k = _judgeGroupKey(shown[0]);
emit(JSON.stringify({ none: _judgeGroupHead(k, shown, new Set()), some: _judgeGroupHead(k, shown, new Set(['b'])),
  all: _judgeGroupHead(k, shown, new Set(['a', 'b', 'c'])) }));
""")
    box = re.compile(r'<input type="checkbox"[^>]*>')
    assert " checked" not in box.search(got["none"])[0] and "data-some" not in got["none"]
    assert "data-some" in box.search(got["some"])[0]
    assert _parts(got["some"])[2].startswith('<b style="color:var(--blue)">1 checked</b> · ')   # first: never cut
    assert " checked" in box.search(got["all"])[0] and "data-some" not in got["all"]
    assert re.search(r'class="judge-item judge-grp[^"]* picked', got["all"]) and "checked</b>" not in got["all"]
    # Its box never folds the group: its click stops there; its change checks the group's cards.
    assert "<label class=\"judge-pick\" data-on-click=\"stop\"" in got["none"]
    assert 'data-on-change="pickJudgeGroup"' in got["none"] and 'data-on-click="foldJudgeGroup"' in got["none"]


_PICK = r"""
class FakeBox { constructor(checked) { this.type = 'checkbox'; this.checked = checked; } }
let _target = null, drawn = 0, _judgeHeld = '';
const _batch = { list: { picked: new Set(['z']), ask: 'asked', result: 'r' } };
const _toJudge = [C('a', { escalation_type: 'action_breaker' }), C('b', { escalation_type: 'action_breaker' }),
  C('c', { escalation_type: 'action_breaker', breaker_envelope: 'exercise' }), C('z', { rule_name: 'other' })];
const renderToJudge = () => { drawn += 1; };
JUDGE_SHOWN
const A = { PICK };
const k = _judgeGroupKey(_toJudge[0]);
_target = new FakeBox(true); A.pickJudgeGroup(k); const on = [..._batch.list.picked].sort();
const reset = [_batch.list.ask, _batch.list.result];
_target = new FakeBox(false); A.pickJudgeGroup(k); const off = [..._batch.list.picked].sort();
_judgeHeld = 'real'; _target = new FakeBox(true); A.pickJudgeGroup(k); const held = [..._batch.list.picked].sort();
_judgeHeld = ''; _batch.list.picked = new Set(); _target = { type: 'checkbox', checked: true }; A.pickJudgeGroup(k);
emit(JSON.stringify({ on, off, held, reset, drawn, notBox: _batch.list.picked.size }));
"""


def test_the_group_box_checks_its_cards_among_those_shown():
    """Its box checks its cards for the batch bar (JUG3) and lets them go; with the action breaker's filter (GRD1),
    only those shown; read only from a checkbox."""
    harness = (_PICK.replace("JUDGE_SHOWN", js_engine.take(JS, "_judgeShown"))
               .replace("PICK", _action("pickJudgeGroup").strip().rstrip(","))
               .replace("HTMLInputElement", "FakeBox"))
    got = _run(harness)
    assert got["on"] == ["a", "b", "c", "z"]               # the group's three, the other card kept
    assert got["reset"] == [None, None]                     # the bar asks again (as a card's box)
    assert got["off"] == ["z"]
    assert got["held"] == ["a", "b", "z"]                   # held by the breaker, the real's: c is not shown
    assert got["drawn"] == 3 and got["notBox"] == 0         # not a checkbox: nothing


_FOLD = r"""
const calls = [];
let full = true, _target = null;
const renderToJudge = () => calls.push('draw');
// The list redrawn: two ▸, the second the group's; focus() says which.
const btn = args => ({ getAttribute: a => a === 'data-click-args' ? args : null, focus: o => calls.push('focus ' + args + ' ' + o.preventScroll) });
const doc = { getElementById: id => id === 'judge-list' ? { querySelectorAll: sel => sel === '.grp-fold' ? [btn('["other"]'), btn('["k"]')] : [] } : null };
const _skyFull = () => full, _skyLists = () => calls.push('lists'), _skyPlaceAll = () => calls.push('place');
const A = { FOLD };
A.foldJudgeGroup('k'); const opened = [_judgeGroupOpen.has('k'), calls.splice(0)];
full = false; A.foldJudgeGroup('k'); const folded = [_judgeGroupOpen.has('k'), calls.splice(0)];
_target = { classList: { contains: c => c === 'grp-fold' } }; A.foldJudgeGroup('k'); const keyboard = calls.splice(0);
emit(JSON.stringify({ opened, folded, keyboard }));
"""


def test_a_group_unfolded_in_the_sky_places_the_lists_again_at_once():
    """SKY14's lesson: To judge's height changes at the click — in the sky, the lists placed again at once."""
    got = _run(_FOLD.replace("FOLD", _action("foldJudgeGroup").strip().rstrip(",").replace("document.", "doc.")))
    assert got["opened"] == [True, ["draw", "lists", "place"]]
    assert got["folded"] == [False, ["draw"]]              # the table or a phone: nothing to place
    # From its ▸ (the keyboard's way): the focus back on its ▸ redrawn — its own, never the page's top (JUG7 r1).
    assert got["keyboard"] == ["draw", 'focus ["k"] true']


def test_card_unfolds_its_group_the_count_in_cards_the_cards_keep_their_clicks():
    """?card= unfolds the group that holds it (then scrolled to, once); the count counts cards; an unfolded card keeps
    its click (openJudgeLine) and its box (pickJudge); a group's box, half checked, is drawn half."""
    got = _render(r"""
_toJudge = [C('a'), C('b'), C('c', { rule_name: 'other' })];
_focusCard = 'b'; _batch.list.picked = new Set(['a']);
renderToJudge();
emit(JSON.stringify({ html: list.html, count: count.textContent, scrolled, focus: _focusCard, half: boxes.map(b => b.indeterminate) }));
""")
    html = got["html"]
    assert got["count"] == "· 3"                            # cards, never lines
    assert '<div class="judge-grp-in"><card id="judge-a"' in html and 'id="judge-b"' in html
    assert got["scrolled"] == "judge-b" and got["focus"] is None
    assert html.count('pick="pickJudge" line="true"') == 3  # each card as a lone card is drawn: its click, its box
    assert got["half"] == [True]                            # a of a, b: half checked
    assert html.index("select all") < html.index("judge-grp") < html.index('id="judge-c"')


def test_select_all_and_the_filter_still_work_on_cards():
    body = _fn("renderToJudge")
    assert "const shown = _judgeShown();" in body
    assert "+ _judgeGroups(shown).map(([k, cs]) => _judgeGroupHead(k, cs, _batch.list.picked)" in body   # from the filtered list
    assert "const allPicked = _batch.list.picked.size === shown.length;" in body
    assert "_batch.list.picked = new Set(_target.checked ? _judgeShown().map(c => c.id) : [])" in _action("pickAllJudge")
    assert "_judgeGroupCards(_judgeShown(), k)" in _action("pickJudgeGroup")
    assert "if (_target instanceof HTMLInputElement && _target.type === 'checkbox')" in _action("pickJudgeGroup")


def test_the_page_loads_it_and_draws_it():
    assert HTML.index('<script src="/static/judge_card.js"></script>') < HTML.index('<script src="/static/judge_group.js"></script>') \
        < HTML.index('<script src="/static/glorfindel.js"></script>')
    style = HTML.split("<style>", 1)[1].split("</style>", 1)[0]
    for rule in (".judge-grp {", ".grp-fold {", ".grp-fold:focus-visible {", ".grp-n {", ".grp-crit {",
                 ".judge-grp .judge-what { flex-shrink: 1; min-width: 0;", ".judge-grp.open {", ".judge-grp-in {"):
        assert rule in style, rule
    assert "Storage" not in re.sub(r"//[^\n]*", "", JG)     # this page's memory only, never the browser's
