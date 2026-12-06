"""RTT1b (#1174): a detection-only card titled by its rule, in the console (Jonathan, 25/11, on a mockup).

Three cards « Entra ID identity change » came from `entra-sp-unusual-signin`, a sign-in: nothing was
changed. Their title came from their type (`identity_change`, `control_plane_change`). Jonathan's
decisions: 1 A, the title a rule declares, carried on the card (`rule_title`, RTT1a writes it); 2 A,
the eleven rules (Entra ID and the control plane); 3, English everywhere. The type and its guards do
not change. Absent — a card from before, a rule of the client's own without one —, the family's
neutral title: « Entra ID detection », « Control-plane detection ».

The console's part: the line of TO JUDGE, the tile, the card of JUG1, the window « ×N ». A group (one
action) folds detection-only cards of several rules: it takes the rule's title only when all its cards
share it; else the neutral title and how many rules. Found while measuring: the card of JUG1 and the
window « ×N » named a tile of its own by its key (`plane:control`, `entra:identities`): by its label now.

Measured in a headless Chromium at 1440 × 900 and 390 × 844 (the PR says how); read here in the page's
text: no browser in the suite.
"""
from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
CONSOLE = (STATIC / "console.js").read_text(encoding="utf-8")
INJECTOR = (STATIC / "injector.js").read_text(encoding="utf-8")
API = (Path(__file__).resolve().parents[2] / "eregion_console" / "api.py").read_text(encoding="utf-8")


def _fn(name: str) -> str:
    m = re.search(r"\n(?:async )?function " + re.escape(name) + r"\(", JS)
    assert m, name
    return JS[m.start():].split("\n}\n", 1)[0]


def test_a_detection_only_card_is_titled_by_its_rule_else_by_its_family():
    title = _fn("escTitle")
    rule = "if (_DETECTION_ONLY.has(e.escalation_type)) return _ruleTitle(e) || _ESC_TITLES[e.escalation_type];"
    assert rule in title
    # After the unattributed card's own title (ATT1), before an action's label.
    assert title.index("if (loose) return loose;") < title.index(rule) < title.index("ACTION_LABELS[e.action]")
    assert "const _DETECTION_ONLY = new Set(['control_plane_change', 'identity_change']);" in JS
    assert "  control_plane_change: 'Control-plane detection',   // RTT1" in JS
    assert "  identity_change:      'Entra ID detection',\n" in JS
    for old in ("'Entra ID identity change'", "'Control-plane change'", "identity changed (detection only)",
                "control plane changed (detection only)"):
        assert old not in JS, old


def test_the_rule_s_title_is_read_again_as_the_python_reads_it():
    # glorfindel/rule_title.py, `shown`: a string, not empty, at most 80 characters, on one line, no
    # control or invisible character — else the neutral title; any other type, ''. Never more shown.
    rt = CONSOLE.split("  function ruleTitle(card) {\n", 1)[1].split("\n  }\n", 1)[0]
    assert "if (!card || !Object.hasOwn(CLOUD_NEUTRAL, card.escalation_type)) return '';" in rt
    assert ("if (typeof t !== 'string' || !t.trim() || [...t].length > RULE_TITLE_MAX || "
            "/[\\p{C}\\u2028\\u2029]/u.test(t)) return '';") in rt
    assert "return t.split(/\\s+/).filter(Boolean).join(' ');" in rt
    assert "  const RULE_TITLE_MAX = 80;\n" in CONSOLE
    assert ("  const CLOUD_NEUTRAL = { identity_change: 'Entra ID detection', control_plane_change: "
            "'Control-plane detection' };") in CONSOLE
    assert "return { init, onSections, setJudgeCount, setBreakers, hms, esc, section, ruleTitle, cloudTitle, watchStatus, watchSaid,\n           onWatch, paintWatch, channelSaid, gateSaid };" in CONSOLE
    # One rule for every page: the page Glorfindel reads the header's.
    assert "function _ruleTitle(e) { return Console.ruleTitle(e); }" in JS


def test_the_tile_says_the_rule_s_title_detection_only():
    said = _fn("_escSaid")
    assert "_DETECTION_ONLY.has(e.escalation_type) && (title === undefined ? _ruleTitle(e) : title)" in said
    assert "return t && t !== _ESC_TITLES[e.escalation_type] ? `${t} (detection only)` : escLabel(e.escalation_type);" in said
    assert "[ttp, pct, sev, rule, _attr(_escSaid(e, title))]" in _fn("_escCtx")
    assert "  control_plane_change: 'control plane, detection only',\n  identity_change:     'Entra ID, detection only',\n" in JS


def test_a_group_takes_the_rule_s_title_only_when_all_its_cards_share_it():
    shared = _fn("_sharedTitle")
    assert "if (!_DETECTION_ONLY.has(e.escalation_type)) return escTitle(e);" in shared
    assert "const shared = _sharedRuleTitle(group);\n  if (shared) return shared;" in shared
    assert "${rules > 1 ? ` · ${rules} rules` : ''}" in shared
    assert "return titles.size === 1 ? [...titles][0] : '';" in _fn("_sharedRuleTitle")
    group = _fn("_renderEscGroup")
    assert "\n    : _sharedTitle(group);\n" in group
    # Its context line: the shared title, or the type — never one card's title for all.
    assert "_escCtx(e, pct, isModeHold || isWriteBlocked || isActionFailed, _sharedRuleTitle(group), _groupRules(group).size > 1)" in group
    # Its VM's window the same (JUG6: « ×N »'s window gone).
    assert "\n    : _sharedTitle(group);" in _fn("_escGroupLabel")


def test_a_tile_of_its_own_is_named_by_its_label_never_its_key():
    said = _fn("_tileSaid")
    assert "return own ? ((_tiles.get(own) || {}).label || own) : '';" in said
    # JUG6: a VM's window by its tile's label; a card on no tile by what it is about, never its anchor (SLF1).
    win = _fn("showEscModal")
    assert "const said = tile ? (tile.label || tile.vm_name) : card ? (_unattributed(card) ? 'not attributed' : (_tileSaid(card) || " in win


def test_the_line_of_to_judge_and_the_outcome_take_the_card_s_own_title():
    # TO JUDGE's line and JUG3's outcome lines: each card its own title (escTitle), the rule's when it has one.
    jc = (Path(__file__).resolve().parents[2] / "eregion_console/static/judge_card.js").read_text(encoding="utf-8")
    assert "const title = c.action ? actionLabelVerb(c.action) : escTitle(c);" in jc and "${_attr(title + target + pct)}" in jc
    assert "${c.action ? actionLabelVerb(c.action) : escTitle(c)}${on ? ' — ' + on : ''}" in _fn("_batchLabel")


def test_an_exercise_s_cards_in_runs_carry_and_show_the_rule_s_title():
    assert '"rule_title": esc_module.card_title(e)})' in API          # read again, never the field raw
    assert "<td>${esc(Console.cloudTitle(c) || c.escalation_type)}</td>" in INJECTOR


def test_the_console_and_the_python_read_a_title_alike():
    """The console never shows more than the Python (glorfindel/rule_title.py): the same neutral titles,
    the same bound — in the header's script and in the page's own titles."""
    from glorfindel import rule_title
    neutral = re.search(r"const CLOUD_NEUTRAL = \{ identity_change: '([^']+)', control_plane_change: '([^']+)' \};", CONSOLE)
    assert neutral and {"identity_change": neutral.group(1), "control_plane_change": neutral.group(2)} == rule_title.NEUTRAL
    assert f"  const RULE_TITLE_MAX = {rule_title.MAX_LEN};\n" in CONSOLE
    for etype, title in rule_title.NEUTRAL.items():
        assert re.search(rf"  {etype}: +'{re.escape(title)}',", JS), etype


def test_the_tile_s_window_titles_a_group_as_its_tile_does():
    """The relecture of RTT1b: the tile said « Entra ID detection · 3 rules », its window « Entra ID unusual
    sign-in ×3 » — the first card's. The window now takes the group's title and context as the tile does."""
    assert "\n    : _sharedTitle(group);\n" in _fn("_escGroupLabel") + "\n"
    assert ("_escCtx(e, '', _isHeld(e) || ['write_blocked', 'action_failed'].includes(e.escalation_type), _sharedRuleTitle(group), "
            "_groupRules(group).size > 1)") in _fn("_escWindowGroup")
    assert "<span class=\"esc-win-t\">${_attr(_escGroupLabel(group, _isOor(tile)))}</span>" in _fn("_escWindowGroup")


def test_a_group_counts_only_its_detection_only_cards_rules_and_names_none_for_several():
    rules = _fn("_groupRules")
    assert ("group.filter(x => _DETECTION_ONLY.has(x.escalation_type)).map(x => x.rule_name || _ruleTitle(x))"
            ".filter(Boolean)") in rules
    assert "const rules = _groupRules(group).size;" in _fn("_sharedTitle")
    ctx = _fn("_escCtx")
    assert "function _escCtx(e, pct, lean, title, manyRules) {" in ctx
    assert "e.rule_name && !manyRules ? 'rule ' + _attr(e.rule_name) : ''" in ctx


def test_a_forged_card_type_never_raises_where_a_title_is_read():
    """A store's line written by hand may carry any type: a list is not even a key. The title is read on
    /api/exercises (card_title): it must never raise there."""
    from glorfindel import rule_title
    for etype in (["identity_change"], {"a": 1}, 3, None):
        assert rule_title.shown({"escalation_type": etype, "rule_title": "x"}) == ""
        assert rule_title.for_card("entra-sp-unusual-signin", etype) == ""
    assert rule_title.shown({"escalation_type": "identity_change", "rule_title": None}) == "Entra ID detection"


def test_a_held_card_says_its_verb_held_as_the_python_does():
    """HLD1 (#1486): « Suspicious IP blocked ×3 » titled a group of cards the corroboration held — blocks that never
    left. A decision's card whose action did not run says its verb, held (« — not done » for a write refused or
    failed), as `escalations.action_label` says it in the webhook and `/pending`; the past label only for what ran.
    Read in the page's text, its sets confronted with the Python's."""
    from glorfindel import escalations as esc
    held = _fn("_heldTitle")
    assert ("if (!verb || _DID_RUN.has(e.escalation_type) || !_decisionCard(e) || _ranOnApproval(e)) return '';"
            in held)
    assert "if (_TRIED.has(e.escalation_type)) return `${verb} — not done`;" in held
    assert "return _closed(e) ? verb : `${verb} — held`;" in held      # « held » only while it waits
    # Closed by its action run on approval: the resolution the Python writes says it (`ran_on_approval`).
    assert ("function _ranOnApproval(e) { return _closed(e) && String(e.resolution || '').startsWith('"
            + esc._EXECUTED_PREFIX + "'); }") in JS
    assert esc.EXECUTED_ON_APPROVAL.startswith(esc._EXECUTED_PREFIX)
    assert "function _closed(e) { return String(e.status || 'pending') !== 'pending'; }" in JS
    title = _fn("escTitle")
    # After the unattributed and the detection-only titles, before an action's past label.
    assert (title.index("if (loose) return loose;") < title.index("return _ruleTitle(e)")
            < title.index("if (held) return held;") < title.index("return ACTION_LABELS[e.action];"))

    def js_set(name: str) -> set[str]:
        body = JS.split(f"const {name} = new Set([", 1)[1].split("]);", 1)[0]
        return set(re.findall(r"'([a-z_]+)'", body))
    assert js_set("_DID_RUN") == set(esc._DID_RUN_TYPES)
    assert js_set("_TRIED") == set(esc._TRIED_TYPES)
    assert "const _NOT_DECISION_SIDS = ['reassert-', 'ttl-', 'posture-'];" in JS
    assert "return !_NOT_DECISIONS.has(e.escalation_type) && !_NOT_DECISION_SIDS.some(p => sid.startsWith(p));" in JS
    # Each held verb the Python says, the page says the same.
    for action, verb in esc._HELD_VERBS.items():
        assert re.search(rf"\n  {action}: +'{re.escape(verb)}',", JS), action
    assert esc.action_label({"action": "block_suspicious_ip", "escalation_type": "uncorroborated_signal"}) == \
        "Block suspicious IP — held"


_HELD_CARDS = [
    # (escalation_type, action, signal_id): a card the corroboration held, one held by a mode, one refused,
    # one failed — and what ran (alone, its check failed), a card of housekeeping, a reassertion's alert.
    ("uncorroborated_signal", "block_suspicious_ip", "rule-ssh-brute-force-1"),
    ("corroboration_pending", "block_suspicious_ip", "rule-ssh-brute-force-2"),
    ("mode_hold", "isolate_vm", "rule-ssh-brute-force-3"),
    ("write_blocked", "block_suspicious_ip", "rule-ssh-brute-force-4"),
    ("action_failed", "snapshot", "rule-ssh-brute-force-5"),
    ("autonomous_action", "block_suspicious_ip", "rule-ssh-brute-force-6"),
    ("verification_failed", "isolate_vm", "rule-ssh-brute-force-7"),
    ("unverified", "block_suspicious_ip", "rule-ssh-brute-force-8"),
    ("low_confidence", "block_suspicious_ip", "reassert-0001"),
]


def test_a_group_of_held_cards_is_titled_held_in_the_page_as_in_the_python():
    """HLD1 (#1486), run in the page's own code: a group of three blocks the corroboration held — « Suspicious IP
    blocked ×3 » on Imladris — is titled « Block suspicious IP — held »; each card the page titles by its action
    held says what the Python says (`escalations.action_label`), never the past label for what did not run."""
    import json

    from glorfindel import escalations as esc
    from tests.unit import js_engine
    helpers = js_engine.take(
        JS, "ACTION_LABELS", "ACTION_LABELS_VERB", "ESC_LABELS", "_ESC_TITLES", "escLabel", "_DETECTION_ONLY",
        "_RAN_TYPES", "_unattributed", "_looseTitle", "_NOT_DECISIONS", "_DID_RUN", "_TRIED", "_NOT_DECISION_SIDS",
        "_decisionCard", "_closed", "_ranOnApproval", "_heldTitle", "escTitle", "_sharedTitle",
    )
    cards = [{"id": f"c{n}", "escalation_type": t, "action": a, "signal_id": s} for n, (t, a, s) in enumerate(_HELD_CARDS)]
    out = js_engine.run("{\n" + helpers + r"""
const _targetOf = () => null;
const cards = """ + json.dumps(cards) + r""";
const held = [0, 0, 0].map(() => Object.assign({}, cards[0]));
emit(JSON.stringify({ group: _sharedTitle(held), each: cards.map(escTitle) }));
}
""")
    said = json.loads(out)
    assert said["group"] == "Block suspicious IP — held"
    assert said["each"][:5] == [esc.action_label(c) for c in cards[:5]]      # held: the same words as the Python
    assert said["each"][:5] == ["Block suspicious IP — held", "Block suspicious IP — held", "Isolate VM — held",
                                "Block suspicious IP — not done", "Create forensic snapshot — not done"]
    # What ran keeps its past label (the page's own), and a card that decides nothing too.
    assert said["each"][5:] == ["Suspicious IP blocked", "VM isolated from network", "Suspicious IP blocked",
                                "Suspicious IP blocked"]


# HLD1 r1: the card as it stands — written after its action ran (a probation's reisolation), held then approved and
# executed (the console's path, the action queue's), held then acknowledged, still waiting.
_STANDING_CARDS = [
    ({"escalation_type": "probation_reisolated", "action": "isolate_vm"}, "VM isolated from network"),
    ({"escalation_type": "mode_hold", "action": "block_suspicious_ip", "status": "resolved",
      "resolution": "executed on approval in the console"}, "Suspicious IP blocked"),
    ({"escalation_type": "uncorroborated_signal", "action": "block_suspicious_ip", "status": "resolved",
      "resolution": "executed by the action queue (FS1b)"}, "Suspicious IP blocked"),
    ({"escalation_type": "corroboration_pending", "action": "block_suspicious_ip", "status": "resolved"},
     "Block suspicious IP"),
    ({"escalation_type": "mode_hold", "action": "isolate_vm", "status": "resolved",
      "resolution": "Replaced: a new card follows it."}, "Isolate VM"),
    ({"escalation_type": "corroboration_pending", "action": "block_suspicious_ip", "status": "pending"},
     "Block suspicious IP — held"),
    ({"escalation_type": "write_blocked", "action": "block_suspicious_ip", "status": "resolved"},
     "Block suspicious IP — not done"),
    # « executed » said on a card still pending (a line written by hand): it waits, held.
    ({"escalation_type": "mode_hold", "action": "isolate_vm", "status": "pending",
      "resolution": "executed on approval in the console"}, "Isolate VM — held"),
]


def test_a_card_says_held_only_while_it_waits_and_done_once_its_action_ran():
    """HLD1, after the review r1: « — held » on a card whose action ran — a probation's reisolation, written after
    the isolation; a held block approved then executed (the console's approval, the action queue) — made the human
    believe the VM open, the address free. The past label when it ran, « held » only while the card waits, its verb
    bare on a card closed without it running; the page as the Python (`escalations.action_label`)."""
    import json

    from glorfindel import escalations as esc
    from tests.unit import js_engine
    helpers = js_engine.take(
        JS, "ACTION_LABELS", "ACTION_LABELS_VERB", "ESC_LABELS", "_ESC_TITLES", "escLabel", "_DETECTION_ONLY",
        "_RAN_TYPES", "_unattributed", "_looseTitle", "_NOT_DECISIONS", "_DID_RUN", "_TRIED", "_NOT_DECISION_SIDS",
        "_decisionCard", "_closed", "_ranOnApproval", "_heldTitle", "escTitle",
    )
    cards = [{"id": f"c{n}", "signal_id": f"rule-ssh-brute-force-{n}", **c} for n, (c, _) in enumerate(_STANDING_CARDS)]
    out = js_engine.run("{\n" + helpers + r"""
const _targetOf = () => null;
emit(JSON.stringify(""" + json.dumps(cards) + r""".map(escTitle)));
}
""")
    expected = [title for _, title in _STANDING_CARDS]
    assert json.loads(out) == expected
    # The Python says the same, its own past label for what ran (« VM isolated from the network »).
    past = {"VM isolated from network": esc._ACTION_LABELS["isolate_vm"]}
    assert [esc.action_label(c) for c in cards] == [past.get(t, t) for t in expected]
    # The note that says an approval ran it is the action queue's alone (FS1e, #1599): the console closes no card
    # (the console's note, on the cards closed before, is still read).
    api = (Path(__file__).resolve().parents[2] / "eregion_console" / "api.py").read_text(encoding="utf-8")
    assert "EXECUTED_ON_APPROVAL" not in api and "_esc.resolve(esc_id" not in api
    queue = (Path(__file__).resolve().parents[2] / "glorfindel" / "queue_watch.py").read_text(encoding="utf-8")
    assert 'escalations.resolve(card["id"], note="executed by the action queue (FS1b)")' in queue


def test_a_group_never_mixes_what_holds_its_action_with_what_ran():
    """HLD1, after the review r1: a block whose check failed (`verification_failed`: it ran) and a block the
    corroboration held (`uncorroborated_signal`) share their action and origin — one group, titled by its newest
    card: « Block suspicious IP — held ×2 » over a block placed, or « Suspicious IP blocked ×2 » over one held. Two
    groups, each its own title."""
    import json

    from tests.unit import js_engine
    helpers = js_engine.take(
        JS, "ACTION_LABELS", "ACTION_LABELS_VERB", "ESC_LABELS", "_ESC_TITLES", "escLabel", "_DETECTION_ONLY",
        "_RAN_TYPES", "_unattributed", "_looseTitle", "_NOT_DECISIONS", "_DID_RUN", "_TRIED", "_NOT_DECISION_SIDS",
        "_decisionCard", "_closed", "_ranOnApproval", "_heldTitle", "escTitle", "_sharedTitle", "_REASSERTION",
        "_fromReassertion", "_DRAIN_FOLLOW", "_fromDrain", "_isExecuted", "_groupEscs",
    )
    base = {"action": "block_suspicious_ip", "status": "pending", "action_params": {"ip": "203.0.113.7"}}
    for order in (["verification_failed", "uncorroborated_signal"], ["uncorroborated_signal", "verification_failed"]):
        cards = [{**base, "id": f"c{n}", "escalation_type": t, "signal_id": f"rule-ssh-brute-force-{n}"}
                 for n, t in enumerate(order)]
        out = js_engine.run("{\n" + helpers + r"""
const _targetOf = () => null;
emit(JSON.stringify(_groupEscs(""" + json.dumps(cards) + r""").map(g => [g.map(e => e.escalation_type), _sharedTitle(g)])));
}
""")
        assert sorted(json.loads(out)) == [[["uncorroborated_signal"], "Block suspicious IP — held"],
                                           [["verification_failed"], "Suspicious IP blocked"]], order
