"""JUG8 (#1977; Jonathan 11/12, on a mockup, one question at a time, « La source en tête »): a card of the control
plane says its source first.

  1. folded, under its head: Who (the caller, its address, the operation's time), What (its status, what it is
     about), Does (nothing taken, nothing proposed); « DETECT ONLY » in its head; the Activity Log's phrase in
     « Line », unfolded;
  2. « operator account »: blue, never green, when the watch says `known: operator` (WHO1, by the object id); the
     console reads no name;
  3. an address new for this caller, amber (who_view.py) — and an unknown caller, a status read at « Start »,
     several callers; Glorfindel's own identity, or a rule it manages, red;
  4. To judge's group line (JUG7) says its authors and their count, their addresses, « ⚠ N new address »,
     « DETECT ONLY » and its cards' hours — display only, grouped by rule still.

A card without `who` is drawn as before; everything from the store through _attr (#254, #257): a `known` or a mark
unknown here, shown raw, escaped, never green. judge_who.js, judge_card.js and judge_group.js run as they are
(tests/unit/js_engine.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JW = (STATIC / "judge_who.js").read_text(encoding="utf-8")
JC = (STATIC / "judge_card.js").read_text(encoding="utf-8")
JG = (STATIC / "judge_group.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")

_HELPERS = js_engine.take(JS, "_attr", "_on", "ACTION_LABELS", "ACTION_LABELS_VERB", "actionLabelVerb", "ESC_LABELS",
                          "escLabel", "_heldWord", "_isExecuted", "_executedDetail", "_ceilingOf", "_ceilingNote",
                          "_cardSteps", "_looseSteps", "_cardQuery", "_proposedLine", "_UNTIMED", "_TARGET_KINDS",
                          "_targetOf") + r"""
const _relTime = iso => 'at ' + iso, escTitle = c => c.title || 'Detection';
const _unattributed = c => null, _unattributedTxt = u => 'not attributed', _isAnchored = c => false;
const _DETECTION_ONLY = new Set(['control_plane_change']), _FILED_BEFORE = 'filed before AL1c';
const _targetNote = (c, vm) => '<i>target-note</i>', _enquiryNote = c => '', _identityPlan = c => '<i>plan</i>';
const AT = '2026-12-11T10:58:41.1234567Z';
const WHO = { name: 'operator@example.org', read_in: 'caller', oid: '0c0ffee0-0000-4000-8000-000000000001', app: '',
  ip: '203.0.113.24', at: AT, status: 'Succeeded', marks: [], known: 'operator' };
const CARD = (o, w) => Object.assign({ id: 'c0ffee00-1', escalation_type: 'control_plane_change', action: '',
  title: 'NSG changed outside Glorfindel', reason: 'A rule was written on nsg-web by operator@example.org. Severity: high. Detection only.',
  ttp: 'T1562.007', severity: 'high', rule_name: 'nsg-changed', first_seen: '2026-12-11T10:59:00+00:00',
  target: { kind: 'nsg', name: 'nsg-web', vm_names: ['web'] }, who: Object.assign({}, WHO, w || {}),
  who_seen: { address_cards: 12, new_address: false } }, o || {});
const idx = (h, s) => h.indexOf(s);
"""
_GROUP_FNS = ("_judgeGroupOpen", "_judgeGroupKey", "_judgeGroups", "_judgeGroupFocus", "_judgeGroupCards",
              "_JUDGE_GROUP_PLURAL", "_judgeGroupTarget", "_judgeGroupTargets", "_judgeGroupHead", "_judgeGroupIn")
EVIL = "<img src=x onerror=alert(1)>"


def _run(body: str, *, who: bool = True):
    return json.loads(js_engine.run(_HELPERS + (JW if who else "") + JC + js_engine.take(JG, *_GROUP_FNS) + "\n" + body))


def test_folded_who_what_does_under_its_head_detect_only_in_it():
    """M6206: the line Who taken from under the head — the source back in the grey phrase."""
    got = _run(r"""
const h = _jcHtml(CARD(), 'list', { line: true });
emit(JSON.stringify({ h, order: [idx(h, 'judge-head'), idx(h, 'DETECT ONLY'), idx(h, 'jw-who'), idx(h, '>what<'),
  idx(h, '>does<'), idx(h, 'jc-answers')] }));""")
    h = got["h"]
    assert got["order"] == sorted(got["order"]) and -1 not in got["order"]
    who = re.search(r'<div class="judge-why judge-target jw-line jw-who">(.*?)</div>', h).group(1)
    assert '<span class="jw-badge jw-me"' in who and ">operator account</span>" in who
    assert '<b class="jw-name" title="operator@example.org">operator@example.org</b>' in who
    assert ('<span class="jw-dim" title="Seen on this caller&#39;s cards of the 30 days, a day and more before this one">'
            '· from 203.0.113.24</span>') in who and "· 10:58:41 UTC" in who
    assert 'Succeeded</span> · on NSG nsg-web' in h
    assert "nothing taken, nothing proposed · T1562.007" in h
    assert '<span class="judge-ts">10:58 UTC · at 2026-12-11T10:58:41.1234567Z</span>' in h       # the operation's
    assert "jc-gist" not in h and "Severity: high" not in h                         # the phrase: unfolded, « Line »
    assert "▸ more<span class=\"jw-dim\"> — the Activity Log line, what to check</span>" in h
    assert "Was this a real threat, worth a card?" in h and h.count("judgeIn") == 3   # its question, its answers
    # Two lines at most: at one, a long name pushed « new address » out of a half screen's To judge (seen on a render).
    assert re.search(r"\.jw-line \{[^}]*-webkit-line-clamp: 2;", HTML)


def test_unfolded_what_does_and_the_activity_log_line_helps_says_the_address():
    got = _run(r"""
_jcOpen.add('w|c0ffee00-1');
const h = _jcHtml(CARD(), 'w', {});
emit(JSON.stringify({ h, dts: [...h.matchAll(/<dt>([^<]+)<\/dt>/g)].map(m => m[1]) }));""")
    h = got["h"]
    assert got["dts"] == ["What", "Does", "Line", "Helps"]
    assert "<dd><span class=\"jw-dim\">Succeeded</span><i>target-note</i></dd>" in h      # the target said once
    assert '<div class="jw-text">A rule was written on nsg-web by operator@example.org. Severity: high. Detection only.</div>' in h
    assert "this caller, this address: 12× in 30 days" in h
    assert "jw-who" in h and "▾ less" in h


def test_the_badges_blue_for_the_operator_red_for_glorfindel_amber_to_look_never_green():
    """M6207: Glorfindel's identity said by its mark only — a row the watch knows as Glorfindel's by its ids, unsaid.
    The operator's account blue, never green; Glorfindel's own red, once."""
    got = _run(r"""
const b = w => _whoBadges(Object.assign({}, WHO, w));
emit(JSON.stringify({
  me: b({}), gl: b({ known: 'glorfindel', marks: ['glorfindel_identity'] }), mark: b({ known: '', marks: ['glorfindel_identity'] }),
  ids: b({ known: 'glorfindel' }),
  managed: b({ marks: ['glorfindel_managed'] }), several: b({ known: '', marks: ['several_callers'] }),
  incomplete: b({ known: '', marks: ['incomplete'] }), injector: b({ known: 'injector' }), none: b({ known: '' }) }));""")
    assert got["me"].count("jw-badge") == 1 and 'class="jw-badge jw-me"' in got["me"]
    assert got["gl"].count("jw-badge") == 1 and "jw-grave" in got["gl"] and "⚠ Glorfindel&#39;s identity" in got["gl"]
    assert got["mark"] == got["gl"] == got["ids"]
    assert "jw-me" in got["managed"] and "jw-grave" in got["managed"] and "a rule Glorfindel manages" in got["managed"]
    assert 'jw-badge jw-amb' in got["several"] and "several callers" in got["several"]
    assert 'jw-badge jw-raw' in got["incomplete"] and "incomplete telemetry" in got["incomplete"]
    assert 'jw-badge jw-inj' in got["injector"] and ">injector</span>" in got["injector"]     # WHO3: named, purple
    assert got["none"] == ""
    assert "--green" not in JW and not re.search(r"\.jw-[\w-]+ \{[^}]*--green", HTML)
    css = {k: re.search(r"\." + k + r" \{([^}]*)\}", HTML).group(1) for k in ("jw-me", "jw-grave", "jw-amb", "jw-new")}
    assert "var(--blue)" in css["jw-me"] and "var(--red)" in css["jw-grave"]
    assert "var(--yellow)" in css["jw-amb"] and "var(--yellow)" in css["jw-new"]


def test_a_new_address_an_unknown_caller_its_ids_a_status_at_start_in_amber():
    got = _run(r"""
const line = (w, o) => _whoLine(CARD(o, w));
emit(JSON.stringify({
  fresh: line({}, { who_seen: { address_cards: 2, new_address: true } }),
  none: line({ ip: '' }, {}),
  unknown: line({ name: '', oid: '', app: '', known: '' }, {}),
  oid: line({ name: '', known: '' }, {}),
  app: line({ name: 'deploy-pipeline', oid: '', app: '6f1c0000-0000-4000-8000-000000000002', read_in: 'claims', known: '' }, {}),
  started: _whoWhat(CARD({}, { status: 'Started' }), true), accept: _whoWhat(CARD({}, { status: 'accept' }), true),
  nostatus: _whoWhat(CARD({ target: null }, { status: '' }), true),
  helpsNew: _whoHelps(CARD({ who_seen: { address_cards: 2, new_address: true } })),
  helpsNone: _whoHelps(CARD({ who_seen: null })) }));""")
    assert '<span class="jw-amb">· from</span> <span class="jw-new"' in got["fresh"] and "203.0.113.24 · new address</span>" in got["fresh"]
    assert "· no address on the row" in got["none"]
    assert '<span class="jw-amb" title="The row names no caller: neither its Caller nor its Claims">? unknown caller</span>' in got["unknown"]
    assert '>object 0c0ffee0…</b>' in got["oid"]
    assert ('<b class="jw-name" title="deploy-pipeline">deploy-pipeline</b> '
            '<span class="jw-dim">(application 6f1c0000…, read in Claims)</span>') in got["app"]
    assert 'class="jw-amb"' in got["started"] and "Started · may have failed after</span> · on NSG nsg-web" in got["started"]
    assert "accept · may have failed after" in got["accept"]
    assert got["nostatus"] == '<span class="jw-dim">no status on the row</span>'
    assert "jw-amb" in got["helpsNew"] and "new in 30 days · 2× in the last 24 h" in got["helpsNew"]
    assert got["helpsNone"] == ""


def test_an_address_not_compared_is_never_drawn_as_seen():
    """Relecture 1: `who_seen` null (the card cannot be placed in time, or several callers) drawn grey like an address
    seen — the card reassuring on an address nobody compared. Its title says so; Helps says nothing."""
    got = _run(r"""
emit(JSON.stringify({ nc: _whoLine(CARD({ who_seen: null })), seen: _whoLine(CARD()),
                      several: _whoLine(CARD({ who_seen: null }, { marks: ['several_callers'] })) }));""")
    assert ('<span class="jw-dim jw-nc" title="Not compared with this caller&#39;s other cards: this card cannot be placed '
            'in time, or its lines name several callers">· from 203.0.113.24</span>') in got["nc"]
    assert "jw-nc" not in got["seen"] and "Seen on this caller&#39;s cards" in got["seen"]
    assert "Seen on this caller" not in got["nc"] and "new address" not in got["nc"]
    assert "jw-nc" in got["several"] and "several callers" in got["several"]


def test_a_card_without_who_or_not_only_detecting_is_drawn_as_before():
    """Before WHO1, a card has no `who`: drawn as it was, judge_who.js loaded or not. A card that proposes an action,
    a `who` that is no object: as before too."""
    cards = ("CARD({ who: undefined, who_seen: undefined })", "CARD({ action: 'snapshot', escalation_type: 'mode_hold' })",
             "CARD({ who: ['operator'] })", "CARD({ escalation_type: 'identity_change' })")
    body = "const out = [];\n" + "".join(
        f"out.push(_jcHtml({c}, 'list', {{ line: true }})); _jcOpen.add('w|c0ffee00-1'); out.push(_jcHtml({c}, 'w', {{}})); _jcOpen.clear();\n"
        for c in cards) + "emit(JSON.stringify(out));"
    with_who, without = _run(body), _run(body, who=False)
    assert with_who == without
    assert not any("jw-" in h or "DETECT ONLY" in h for h in with_who)


def test_a_time_without_a_zone_dates_nothing():
    """A browser takes a time without a zone for its own (VP1c): the line says no time, the head its card's own."""
    got = _run(r"""
const h = _jcHtml(CARD({}, { at: '2026-12-11T10:58:41' }), 'list', { line: true });
emit(JSON.stringify([h, _whoTime('Exceptions', true), _whoTime('2026-12-11T10:58:41+01:00', false)]));""")
    assert "10:58" not in got[0] and '<span class="judge-ts">at 2026-12-11T10:59:00+00:00</span>' in got[0]
    assert got[1:] == ["", "09:58 UTC"]


def test_everything_from_the_store_is_escaped_a_known_or_a_mark_unknown_shown_raw():
    """#254, #257: the caller's name, its ids, its address, its status, a `known` or a mark this page does not
    know, the target — escaped, folded and unfolded, on a card and on a group's line."""
    got = _run(r"""
const E = '""" + EVIL + r"""';
const w = { name: E, oid: E, app: E, ip: E, status: E, known: E, marks: [E, 'several_callers'] };
const c = CARD({ id: 'e1', target: { kind: 'nsg', name: E }, ttp: E, who_seen: { address_cards: 0, new_address: true } }, w);
const out = [_jcHtml(c, 'list', { line: true })];
_jcOpen.add('w|e1'); out.push(_jcHtml(c, 'w', {}));
const cs = [c, CARD({ id: 'e2' }, { name: E, known: '', oid: '', ip: E })];
out.push(_judgeGroupHead('k', cs, new Set()));
emit(JSON.stringify(out));""")
    for h in got:
        assert "<img" not in h, h
    assert "&lt;img src=x onerror=alert(1)&gt;</span>" in got[0]                  # its `known`, raw, escaped


def test_a_group_line_says_its_authors_their_addresses_and_its_hours():
    """Display only: grouped by rule still, each card its verdict. « operator account ×6 · from … , seen before »;
    a new address counted in amber; the cards from before WHO1 counted; the authors by their count."""
    got = _run(r"""
const at = m => `2026-12-11T11:${String(m).padStart(2, '0')}:00Z`;
const six = [4, 6, 8, 10, 12, 15].map((m, i) => CARD({ id: 'g' + i, first_seen: at(m) }, { at: at(m) }));
const fresh = six.map((c, i) => i ? c : Object.assign({}, c, { who_seen: { address_cards: 0, new_address: true } }));
const mixed = [six[0], six[1], CARD({ id: 'b1' }, { name: 'bob@example.org', oid: 'b0b', known: '' }), CARD({ id: 'old', who: undefined })];
const plain = six.map(c => Object.assign({}, c, { who: undefined, who_seen: undefined }));
emit(JSON.stringify({ six: _judgeGroupHead('k', six, new Set()), fresh: _judgeGroupHead('k', fresh, new Set()),
  mixed: _judgeGroupHead('k', mixed, new Set()), plain: _judgeGroupHead('k', plain, new Set()),
  days: _whoRange([CARD({}, { at: '2026-12-10T23:50:00Z' }), CARD({}, { at: '2026-12-11T00:10:00Z' })]) }));""")
    six = got["six"]
    assert "DETECT ONLY" in six and '<span class="judge-ts">11:04–11:15 UTC</span>' in six
    assert re.search(r'jw-who"><span class="jw-lab">who</span><span class="jw-badge jw-me">operator account</span> ×6 '
                     r'<span class="jw-dim">· from 203.0.113.24</span>, seen before</div>', six)
    assert six.index("jw-who") < six.index("rule nsg-changed") and "· nothing proposed" in six
    assert '<span class="jw-new">⚠ 1 new address</span>' in got["fresh"] and "seen before" not in got["fresh"]
    assert "operator account</span> ×2, <b class=\"jw-name\" title=\"bob@example.org\">bob@example.org</b> ×1" in got["mixed"]
    assert "· 1 from before" in got["mixed"]
    assert "jw-" not in got["plain"] and "DETECT ONLY" not in got["plain"]
    assert got["days"] == "12-10 23:50 – 12-11 00:10 UTC"


def test_the_sky_keeps_the_who_line_the_page_loads_its_script_before_the_card():
    """The sky's narrow list keeps a card's head and the line under it (judge-target): Who, there — and What, what the
    card is on (relecture 1: its target gone from the sky, the title generic). In its VM's window, What is no target."""
    assert "body.sky-full #judge-list .judge-item > :not(.judge-head):not(.judge-target) { display: none; }" in HTML
    got = _run(r"""
emit(JSON.stringify([_jcHtml(CARD(), 'list', { line: true }), _jcHtml(CARD(), 'w', {})]));""")
    kept = re.findall(r'<div class="judge-why judge-target jw-line[^"]*"><span class="jw-lab">(\w+)</span>(.*?)</div>', got[0])
    assert [k for k, _ in kept] == ["who", "what"] and "on NSG nsg-web" in kept[1][1]
    assert '<div class="judge-why jw-line"><span class="jw-lab">what</span>' in got[1]
    # A long name never pushes « new address » out of the two lines: cut, whole in its title.
    name = re.search(r"\.jw-name \{([^}]*)\}", HTML).group(1)
    for rule in ("display: inline-block", "max-width: min(28ch, 40%)", "overflow: hidden", "text-overflow: ellipsis",
                 "white-space: nowrap"):
        assert rule in name, rule
    assert HTML.index('<script src="/static/judge_who.js">') < HTML.index('<script src="/static/judge_card.js">')


# ── WHO5 (#2079): which injector, as the watch names it ─────────────────────────────────────

_OLD_INJECTOR = ('<span class="jw-badge jw-inj" title="One of an injector&#39;s ids (EREGION_INJECTOR_OBJECT_ID: Orodruin; '
                 'EREGION_STRATUS_OBJECT_ID or _CLIENT_ID: the Stratus engine): a fact, not a verdict — which one, the '
                 'Activity Log line says">injector</span>')


def test_the_injector_badge_names_orodruin_or_the_stratus_engine():
    """M2357: the badge « injector » alone again, its name written by the watch (`who.injector`) unsaid. Purple, never
    green; its title no longer sends to the Activity Log line; out of any window, the folded card says who too."""
    got = _run(r"""
const inj = (name, o) => Object.assign({ known: 'injector', name: 'sp-example', oid: '0c0ffee0-0000-4000-8000-0000000000aa' },
                                       name === undefined ? {} : { injector: name }, o || {});
emit(JSON.stringify({
  oro: _whoBadges(Object.assign({}, WHO, inj('Orodruin'))),
  eng: _whoBadges(Object.assign({}, WHO, inj('Stratus engine'))),
  line: _whoLine(CARD({ who_outside: true }, inj('Orodruin'))),
  group: _judgeGroupHead('k', [CARD({ id: 'g1' }, inj('Stratus engine')), CARD({ id: 'g2' }, inj('Stratus engine'))], new Set()),
  notInjector: _whoBadges(Object.assign({}, WHO, { injector: 'Orodruin' })) }));""")
    assert got["oro"] == ('<span class="jw-badge jw-inj" title="Orodruin&#39;s identity (EREGION_INJECTOR_OBJECT_ID), the '
                          'injector host: a fact, not a verdict">injector · Orodruin</span>')
    assert got["eng"].count("jw-badge") == 1 and 'class="jw-badge jw-inj"' in got["eng"]
    assert ">injector · Stratus engine</span>" in got["eng"] and "EREGION_STRATUS_OBJECT_ID or _CLIENT_ID" in got["eng"]
    for h in (got["oro"], got["eng"]):
        assert "Activity Log line says" not in h and "jw-raw" not in h
    who = re.search(r'<div class="judge-why judge-target jw-line jw-who">(.*?)</div>', got["line"]).group(1)
    assert who.index(">injector · Orodruin</span>") < who.index(">⚠ outside any window</span>")
    assert '<span class="jw-badge jw-inj">injector · Stratus engine</span> ×2' in got["group"]
    # Only on an injector's card: a name beside another `known` says nothing.
    assert "Orodruin" not in got["notInjector"] and "jw-inj" not in got["notInjector"]


def test_an_injector_name_unknown_here_raw_grey_escaped_never_green():
    """#254, #257: a name this page does not know — « injector » purple, the name beside it raw, grey, escaped; on a
    card, folded and unfolded, and on a group's line."""
    got = _run(r"""
const E = '""" + EVIL + r"""';
const w = { known: 'injector', injector: E };
const c = CARD({ id: 'e1' }, w);
const out = [_whoBadges(Object.assign({}, WHO, w)), _jcHtml(c, 'list', { line: true })];
_jcOpen.add('w|e1'); out.push(_jcHtml(c, 'w', {}));
out.push(_judgeGroupHead('k', [c, CARD({ id: 'e2' }, w)], new Set()));
out.push(_whoBadges(Object.assign({}, WHO, { known: 'injector', injector: 'Gothmog' })));
emit(JSON.stringify(out));""")
    for h in got:
        assert "<img" not in h, h
    assert got[0].startswith('<span class="jw-badge jw-inj" title="One of an injector')
    assert got[0].endswith('<span class="jw-badge jw-raw" title="An injector&#39;s name said by the watch, unknown to this '
                           'page">&lt;img src=x onerror=alert(1)&gt;</span>')
    assert '<span class="jw-badge jw-raw">&lt;img src=x onerror=alert(1)&gt;</span> ×2' in got[3]
    assert ">injector</span>" in got[4] and ">Gothmog</span>" in got[4] and "injector · Gothmog" not in got[4]
    assert "--green" not in JW


def test_a_card_before_who5_keeps_the_badge_of_before():
    """A card without `who.injector` (written before WHO5), or with it empty: the badge of before, to the byte — its
    title sends to the Activity Log line; a group's author « injector » alone."""
    got = _run(r"""
const w = { known: 'injector' };
emit(JSON.stringify([_whoBadges(Object.assign({}, WHO, w)), _whoBadges(Object.assign({}, WHO, w, { injector: '' })),
  _whoBadges(Object.assign({}, WHO, w, { injector: 7 })), _whoAuthor(w, 'k')]));""")
    assert got[0] == got[1] == got[2] == _OLD_INJECTOR
    assert got[3] == '<span class="jw-badge jw-inj">injector</span>'


# ── WHO6 (#2158): a principal that restores, as the watch knows it ──────────────────────────

def test_the_restore_badge_says_a_principal_that_restores_blue_never_green():
    """`known: restore` — the badge « restore principal », blue as the operator's account, a fact; its title says the
    variable and that the pair is not known; on a card, folded and unfolded, and as a group's author. A card written
    before WHO6 never carries it: the operator's, the injector's and an unknown `known` drawn as before."""
    got = _run(r"""
const r = { known: 'restore', name: '', oid: '0c0ffee0-0000-4000-8000-0000000000bb', injector: '' };
const c = CARD({ id: 'r1' }, r);
const out = { badge: _whoBadges(Object.assign({}, WHO, r)), line: _whoLine(c),
  group: _judgeGroupHead('k', [c, CARD({ id: 'r2' }, r)], new Set()), author: _whoAuthor(r, 'k') };
_jcOpen.add('w|r1'); out.open = _jcHtml(c, 'w', {});
emit(JSON.stringify(out));""")
    assert got["badge"] == ('<span class="jw-badge jw-me" title="Its object id is one of GLORFINDEL_RESTORE_PRINCIPALS, '
                            'a principal that restores: a fact, not a verdict — which pair, the watch does not know">'
                            'restore principal</span>')
    assert got["badge"] in got["line"] and "object 0c0ffee0…" in got["line"]
    assert ">restore principal</span>" in got["open"]
    assert '<span class="jw-badge jw-me">restore principal</span> ×2' in got["group"]
    assert got["author"] == '<span class="jw-badge jw-me">restore principal</span>'
    for h in got.values():
        assert "jw-raw" not in h and "workstation" not in h and "jw-inj" not in h
    assert "--green" not in JW
