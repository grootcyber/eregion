"""ISO10c (R-A10, #1698): the card that proposes the isolation says, before the click, that the signal's source is
a declared forensic source.

ISO10a said it at the isolation — the outcome, the journal, the card executed, the announcement. An isolation that
waits for a human (a mode that keeps it, a confidence too low, a breaker, a proof awaited) was approved without it:
the human learnt it after the click. Now the card to approve carries it apart (`forensic_signal_sources`,
`forensic_note`, `forensic_sources_unread`: the same comparison, read from the configuration alone) and every
place a human approves from says it: the console's tile and its window « details », the bot, the webhook,
`glorfindel pending`. A card whose signal names no forensic source is the card of before, key for key. Nothing
else changes: the same card type, key, action; nothing isolated before the click.

The cycles go through the real graph, on the in-memory Azure (tests/unit/fake_azure.py), the model patched, a fake
webhook: no cloud call, no model call, nothing sent. Every assertion reads what is said (the card, the posts, the
bot's embed, the CLI's output, the console's HTML run in tests/unit/js_engine.py), never a marker of the code (A0).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from glorfindel import config, escalations

from . import js_engine
from . import test_judge_card as _jug1
from .test_forensic_signal_source import DECLARED, FORENSIC, OUTSIDE, _azure, _rules, _signal
from .test_judge_card import _cards, _ransomware, _respond

hermetic, posts = _jug1.hermetic, _jug1.posts

SAID = (f"the signal's source {FORENSIC} is a declared forensic source: isolating withdraws it from the forensic "
        "access of this isolation only, and its drain does not spare its sessions — host TCP only: containers, "
        "kernel tunnels and UDP not seen; the release gives it back. A provider that cannot withdraw it says so: "
        "there the isolation does not hold against it")
FIELDS = ("forensic_signal_sources", "forensic_note", "forensic_sources_unread")


def _held(tmp_path, monkeypatch, signal, isolation=DECLARED):
    """The isolation proposed to a human (human_only): its card, and the NSG's rules after the cycle."""
    f, c, scripts = _azure(tmp_path, monkeypatch, isolation)
    final = _respond(c, signal, "isolate_vm", mode="human_only")
    [card] = [e for e in _cards("mode_hold") if e["status"] == "pending"]
    return final, card, _rules(f), scripts


# ── 1. The card to approve says it ───────────────────────────────────────────────────────────────────

def test_the_card_to_approve_says_the_forensic_source_before_the_click(tmp_path, monkeypatch, posts):
    """M258: the card proposed without the comparison — the human approving it never told."""
    final, card, rules, scripts = _held(tmp_path, monkeypatch, _signal(FORENSIC))
    assert card["action"] == "isolate_vm" and card["status"] == "pending"
    assert card["forensic_signal_sources"] == [FORENSIC] and card["forensic_note"] == SAID
    assert "forensic_sources_unread" not in card
    # Nothing done before the click: no rule on the NSG, no drain, nothing executed.
    assert not [r for r in rules if r[0].startswith("glorfindel")] and not scripts
    assert not _cards(escalations.EXECUTED_TYPE)
    # The webhook's card says it, escaped as its other texts.
    said = json.dumps(posts, ensure_ascii=False)
    assert f"> ⚠ {SAID}" in said, said


def test_every_address_of_the_signal_is_named_once(tmp_path, monkeypatch, posts):
    s = _signal(OUTSIDE)
    s["context"]["suspicious_ip"] = "198.51.100.3"
    s["raw_signal"]["first_result_row"]["DestIP_s"] = FORENSIC
    _, card, _, _ = _held(tmp_path, monkeypatch, s)
    assert card["forensic_signal_sources"] == ["198.51.100.3", FORENSIC]
    assert card["forensic_note"] == "; ".join(SAID.replace(FORENSIC, ip) for ip in ("198.51.100.3", FORENSIC))


@pytest.mark.parametrize("isolation,signal", [
    (DECLARED, lambda: _signal("198.51.100.16")),     # a source just past the /28
    ("", lambda: _signal(FORENSIC)),                   # no forensic source declared
    (DECLARED, _ransomware),                           # a signal that names no address
], ids=["outside", "none-declared", "no-address"])
def test_without_a_forensic_source_the_card_is_the_card_of_before(tmp_path, monkeypatch, posts, isolation, signal):
    """The controls: the card carries no forensic key, its webhook says nothing of it."""
    _, card, _, _ = _held(tmp_path, monkeypatch, signal(), isolation)
    assert not [k for k in card if k.startswith("forensic")], card
    assert "forensic" not in json.dumps(posts, ensure_ascii=False)


def _differ(a: dict, b: dict) -> set:
    return {k for k in set(a) | set(b) if a.get(k) != b.get(k)}


# What two runs of the same cycle vary anyway; `corroboration` names the signal's address (SEC-A3b, as on main).
_RUN = {"id", "timestamp", "first_seen", "last_seen", "run_id", "corroboration"}


def test_another_action_held_for_a_human_says_nothing_of_it(tmp_path, monkeypatch, posts):
    """M355 (review r1, P1): the card of a block held for a human, its signal from a forensic source, says nothing of
    it — « isolating withdraws » is said of an isolation, never of another action: the card of before, key for
    key with the same block from a source outside."""
    seen = []
    for n, ip in enumerate((FORENSIC, OUTSIDE)):
        root = tmp_path / str(n)
        root.mkdir()
        f, c, scripts = _azure(root, monkeypatch, DECLARED)
        s = _signal(ip)
        s["context"]["suspicious_ip"] = ip
        _respond(c, s, "block_suspicious_ip", mode="human_only")
        [card] = [e for e in _cards("mode_hold") if e["status"] == "pending"]
        assert card["action"] == "block_suspicious_ip", card
        seen.append((card, json.dumps(posts, ensure_ascii=False)))
        posts.clear()
        for e in escalations.all_escalations():
            escalations.resolve(e["id"], note="next run")
    (said, said_posts), (before, _) = seen
    assert not [k for k in said if k.startswith("forensic")], said
    assert "forensic" not in said_posts and "isolating withdraws" not in said_posts, said_posts
    assert _differ(said, before) - {"action_params"} <= _RUN, _differ(said, before)


def test_an_isolation_done_whose_check_failed_says_it_once(tmp_path, monkeypatch, posts):
    """M356 (review r1, P2): the isolation done, its check failed — its card says the forensic source in its reason
    already (ISO10a, ISO10b), never a second time apart, in the future (« isolating withdraws »), of an
    isolation already made."""
    from .test_forensic_signal_source import BY_RULES as NOT_HELD
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)
    monkeypatch.setattr(c, "verify_isolation", lambda rid: {"verified": False, "error": "a rule of the isolation "
                                                                                         "removed"})
    final = _respond(c, _signal(FORENSIC), "isolate_vm")
    assert final["escalate"] is True and final["outcome"]["executed"] is True
    [card] = _cards("verification_failed")
    assert card["reason"].count(NOT_HELD) == 1, card["reason"]
    assert not [k for k in card if k.startswith("forensic")], card
    said = json.dumps([card, posts], ensure_ascii=False)
    assert "isolating withdraws" not in said, said


def test_said_or_not_it_is_the_same_card(tmp_path, monkeypatch, posts):
    """Same type, same key, same action, same reason, the same rate: only the forensic fields differ."""
    seen = []
    for n, ip in enumerate((FORENSIC, OUTSIDE)):
        root = tmp_path / str(n)
        root.mkdir()
        _, card, rules, scripts = _held(root, monkeypatch, _signal(ip))
        seen.append((card, rules, scripts))
        for e in escalations.all_escalations():
            escalations.resolve(e["id"], note="next run")
    (a, ra, sa), (b, rb, sb) = seen
    differ = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
    # `corroboration` names the signal's address, which the two runs vary (SEC-A3b, as on main).
    assert differ - set(FIELDS) <= {"id", "timestamp", "first_seen", "last_seen", "run_id", "corroboration"}, differ
    assert a["corroboration"]["status"] == b["corroboration"]["status"]
    assert set(FIELDS[:2]) <= differ
    assert (ra, sa) == (rb, sb)


def test_a_forensic_source_unread_says_perhaps_on_the_card(monkeypatch):
    from glorfindel.response import forensic_source

    def unreadable():
        raise OSError("glorfindel-config.yaml: permission denied")
    monkeypatch.setattr(config, "load_glorfindel_config", unreadable)
    got = forensic_source.card_field(_signal(OUTSIDE))
    assert got == {"forensic_signal_sources": [OUTSIDE],
                   "forensic_sources_unread": "OSError: glorfindel-config.yaml: permission denied",
                   "forensic_note": "the forensic sources could not be read (OSError: glorfindel-config.yaml: "
                                    f"permission denied): the signal's source {OUTSIDE} may be one, and isolating "
                                    "may not hold against it"}
    # A signal with no address: nothing to compare, even the configuration unread.
    assert forensic_source.card_field(_ransomware()) == {}


def test_a_card_that_re_fires_keeps_what_it_said(tmp_path, monkeypatch, posts):
    """M259: the card folded with a re-fire that names another address, or none — its note wiped, the human
    approving the folded card no longer told."""
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)
    _respond(c, _signal(FORENSIC), "isolate_vm", mode="human_only")
    _respond(c, _signal(OUTSIDE), "isolate_vm", mode="human_only")        # the same signal id: folded
    _respond(c, _signal("198.51.100.3"), "isolate_vm", mode="human_only")  # another forensic address: added
    _respond(c, _signal(FORENSIC), "isolate_vm", mode="human_only")       # said already: said once
    _respond(c, _ransomware(), "isolate_vm", mode="human_only")
    [card] = _cards("mode_hold")
    assert card.get("occurrences", 1) >= 2, card
    assert card["forensic_signal_sources"] == [FORENSIC, "198.51.100.3"]
    assert card["forensic_note"] == f"{SAID}; {SAID.replace(FORENSIC, '198.51.100.3')}"


def test_a_fold_adds_a_new_source_and_never_grows_without_end():
    from glorfindel.response.forensic_source import card_field, card_merged
    first = {"forensic_signal_sources": ["198.51.100.1"], "forensic_note": "a"}
    got = card_merged(first, {"forensic_signal_sources": ["198.51.100.2"], "forensic_note": "b"})
    assert got == {"forensic_signal_sources": ["198.51.100.1", "198.51.100.2"], "forensic_note": "a; b"}
    long = {"forensic_signal_sources": [], "forensic_note": "x" * 1500}
    assert card_merged(long, {"forensic_note": "y"})["forensic_note"] == "x" * 1500
    assert card_merged(first, {})["forensic_note"] == "a" and card_field is not None
    # The sources bounded too (review r1, P11): 32 kept, the first ones — a card that names 40 addresses stays short.
    many = [f"198.51.100.{n}" for n in range(40)]
    got = card_merged({"forensic_signal_sources": many[:20], "forensic_note": "a"},
                      {"forensic_signal_sources": many[20:], "forensic_note": "b"})
    assert got["forensic_signal_sources"] == many[:32], got


def test_the_card_that_turns_uncorroborated_keeps_what_it_said(monkeypatch):
    """SEC-A3c: a card that waited for its proof turns `uncorroborated_signal`, a new card — it says it too."""
    from glorfindel import corroboration, corroboration_wait
    fields = {"forensic_signal_sources": [FORENSIC], "forensic_note": SAID}
    cid = escalations.record("sig-w", "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/"
                             "virtualMachines/web", "isolate_vm", "corroboration_pending", "waits for its proof",
                             run_id="r1", forensic=fields)
    corroboration_wait._turn({"cards": [cid], "source": "flows", "until": "2026-12-05T09:00:00+00:00",
                              "last": "absent"})
    [card] = [e for e in escalations.pending() if e["escalation_type"] == corroboration.REFUSED_TYPE]
    assert card["forensic_note"] == SAID and card["forensic_signal_sources"] == [FORENSIC]


# ── 2. Where the human approves ──────────────────────────────────────────────────────────────────────

def _card(**more) -> dict:
    return {"id": "c1", "signal_id": "s1", "resource_id": "/subscriptions/s/resourceGroups/rg/providers/"
            "Microsoft.Compute/virtualMachines/web", "action": "isolate_vm", "escalation_type": "mode_hold",
            "reason": "kept for a human", "run_id": "r1", "status": "pending", "timestamp": "2026-12-05T09:00:00+00:00",
            "suggested_steps": [], **more}


def test_the_bot_says_it_before_the_click_never_after():
    pytest.importorskip("discord")
    from glorfindel import bot
    _, fields = bot._embed_body(_card(forensic_note=SAID, forensic_signal_sources=[FORENSIC]))
    said = dict((n, v) for n, v, _ in fields)
    assert said.get("Forensic source") == "⚠ " + SAID.replace("_", "\\_"), said
    _, fields = bot._embed_body(_card())
    assert "Forensic source" not in [n for n, _, _ in fields]
    # After the click: the card of the action executed says what ran, never « isolating will not hold » of an
    # isolation already made (review r1, P3b) — even were the field on it.
    done = _card(escalation_type=escalations.EXECUTED_TYPE, forensic_note=SAID, forensic_signal_sources=[FORENSIC],
                 executed={"mode": "non_disruptive", "verification": {"verified": True, "method": "nsg"}})
    _, fields = bot._embed_body(done)
    said = dict((n, v) for n, v, _ in fields)
    assert "Executed" in said and "Forensic source" not in said, said


def test_the_bot_escapes_what_it_says(monkeypatch):
    pytest.importorskip("discord")
    from glorfindel import bot
    _, fields = bot._embed_body(_card(forensic_note="@everyone **x** [l](https://example.invalid)"))
    said = dict((n, v) for n, v, _ in fields)["Forensic source"]
    assert "@everyone" not in said and "**x**" not in said and "](https://" not in said, said


def test_glorfindel_pending_says_it():
    """M357: the row « Forensic source » of `glorfindel pending` gone — the operator approving from the terminal
    never told (M323 mutes the console's tile, not this row)."""
    from click.testing import CliRunner
    from glorfindel import cli
    escalations.record("s1", "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/web",
                       "isolate_vm", "mode_hold", "kept for a human", run_id="r1",
                       forensic={"forensic_signal_sources": [FORENSIC], "forensic_note": SAID})
    out = CliRunner().invoke(cli.cli, ["pending"], terminal_width=240)
    assert out.exit_code == 0, out.output
    said = " ".join(out.output.split())
    assert f"Forensic source ⚠ {SAID}" in said, said


def test_glorfindel_pending_escapes_it():
    from click.testing import CliRunner
    from glorfindel import cli
    escalations.record("s1", "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/web",
                       "isolate_vm", "mode_hold", "kept for a human", run_id="r1",
                       forensic={"forensic_signal_sources": [], "forensic_note": "[link=https://example.invalid]x"})
    out = CliRunner().invoke(cli.cli, ["pending"], terminal_width=240)
    assert "[link=https://example.invalid]x" in out.output, out.output


# The console: its own functions run (tests/unit/js_engine.py), the page's helpers around them, the rest stubbed.
JS = (Path(__file__).resolve().parents[2] / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
_STUBS = r"""
const _state = {}, _toJudge = [], _NOT_DECISIONS = new Set(), _escWin = { key: 'web', focus: '' };
const _batch = { group: { picked: new Set() } };
const _isOor = t => false, _isSnapshotPending = e => false, _isHeld = e => e.escalation_type === 'mode_hold';
const actionLabelVerb = a => a, actionLabel = a => a, _heldWord = () => 'held', _isExecuted = e => false;
const _sharedTitle = g => 't', _ownTile = e => null, _relTime = x => x, _isAnchored = e => false;
const _unattributed = e => null, _verdictSaid = e => '', _escCtx = () => '', _sharedRuleTitle = g => '';
const _groupRules = g => new Set(), _targetNote = () => '', _isDecisionCard = c => false;
const _cardDetail = c => '<i>card</i>', _jcHtml = () => '', _escWinJudged = c => '', _escGroupLabel = g => 'label';
const _escGroupGestures = () => '<b>gestures</b>';
"""


def _console(cards: list[dict]) -> dict:
    harness = (js_engine.take(JS, "_attr", "_on", "_restoreFailure", "_forensicNote", "_renderEscGroup",
                              "_escWindowGroup") + _STUBS
               + f"const g = {json.dumps(cards)};\n"
               + "emit(JSON.stringify({ tile: _renderEscGroup(g, null), window: _escWindowGroup(g, null, []) }));")
    return json.loads(js_engine.run(harness))


def test_the_console_says_it_on_the_tile_and_in_its_window():
    """M323 (console): the tile — where « Approve & execute » is — and its window « details » never told."""
    got = _console([_card(forensic_note=SAID), _card(id="c2", forensic_note=SAID)])
    for where in ("tile", "window"):
        assert got[where].count(f"⚠ {SAID.replace(chr(39), '&#39;')}") == 1, (where, got[where])
    assert "Approve &amp; execute" in got["tile"] or "Approve & execute" in got["tile"]


def test_the_console_says_nothing_without_it_and_escapes_what_it_says():
    plain = _console([_card()])
    assert "forensic" not in plain["tile"] and "⚠" not in plain["tile"] and "⚠" not in plain["window"]
    got = _console([_card(forensic_note='<img src=x onerror="alert(1)">')])
    for where in ("tile", "window"):
        assert "<img" not in got[where] and "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in got[where]


# ── 3. The drain's label, then its status ────────────────────────────────────────────────────────────

def test_the_console_s_check_says_host_tcp_cut_then_its_status():
    """M324: « host TCP cut unavailable » read as one phrase — now « host TCP cut: <status> », as the bot."""
    card = {"escalation_type": "autonomous_action", "executed": {"mode": "non_disruptive", "verification": {
        "verified": True, "method": "nsg", "drain": "unavailable"}}}
    harness = (js_engine.take(JS, "_attr", "_executedDetail") + "const _isExecuted = e => true;\n"
               + f"emit(_executedDetail({json.dumps(card)}));")
    said = js_engine.run(harness)
    assert "verified · nsg · host TCP cut: unavailable" in said, said
