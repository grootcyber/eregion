"""JUG6 (#1304; Jonathan 29/11, « Un Skip dans To judge »): a card the operator will not judge — seen, its verdict
never given. Acknowledged, out of TO JUDGE, the report counting it unjudged and saying how many were skipped;
**never a verdict**: VERDICTS stay three, the memory reads nothing of it, and what the model is given is the same
to the byte — the memory by distance's message frozen by test_memory_keys, and the memory by keys' as if the card
had no verdict. From the console (its route, out of api.py: eregion_console/judging.py), from the bot (its button,
in glorfindel/bot_verdict.py: WCH1), and a verdict given later takes its place. Each card to judge carries its
rule's record, as the report counts it (« this rule so far »): what helps the operator judge, never judged for
them.
"""
from __future__ import annotations

import asyncio
import hashlib

import pytest

from glorfindel import escalations, memory, memory_keys

from .test_memory_keys import FROZEN_SHA256, _frozen_memory, _message

VM = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/{}"


def _card(vm="web", action="isolate_vm", kind="mode_hold", rule="ssh-brute-force", sid=None, source=None):
    esc = escalations.record(signal_id=sid or f"rule-{rule}-{abs(hash(vm + action)) % 10**8:08x}",
                             resource_id=VM.format(vm), action=action, escalation_type=kind, reason="r",
                             rule_name=rule)
    if source:
        _set(esc, source=source, exercise_run="run-1")
    return esc


def _set(esc_id: str, **fields) -> None:
    import json
    lines = escalations._read_lines()
    for i, line in enumerate(lines):
        e = json.loads(line)
        if e.get("id") == esc_id:
            e.update(fields)
            lines[i] = json.dumps(e)
    escalations._write_lines(lines)


def _stored(esc_id: str) -> dict:
    return next(e for e in escalations.all_escalations() if e["id"] == esc_id)


def test_a_skip_acknowledges_the_card_and_takes_it_out_of_to_judge_never_a_verdict():
    """M8344: the skip that writes nothing — the card still in TO JUDGE. M8345: the skip that leaves the card
    pending. M8346: TO JUDGE that keeps a skipped card."""
    a, b = _card("web"), _card("db")
    e = escalations.skip(a[:8], "already handled by the platform team")
    assert e["skipped"]["note"] == "already handled by the platform team" and e["skipped"]["at"]
    stored = _stored(a)
    assert stored["status"] == "resolved" and stored["resolved_at"]
    assert "verdict" not in stored and escalations.VERDICTS == ("right", "wrong", "unsure")
    assert [c["id"] for c in escalations.to_judge()] == [b]


def test_an_acknowledged_card_is_still_to_judge_a_skipped_one_is_not():
    """The witness of the three gestures: Ack (seen, judge later) keeps the card in TO JUDGE; Skip takes it
    out; a verdict judges it."""
    a, b, c = _card("a"), _card("b"), _card("c")
    escalations.resolve(a)
    escalations.skip(b)
    escalations.set_verdict(c, "right")
    assert [x["id"] for x in escalations.to_judge()] == [a]


def test_a_skip_is_refused_on_a_judged_card_and_on_a_card_without_a_decision():
    """M8347: a skip written over a verdict — the judged card said skipped. M8348: a posture card « skipped »,
    though nothing on it was ever to judge."""
    judged = _card("web")
    escalations.set_verdict(judged, "wrong", cause="false_alarm")
    with pytest.raises(ValueError, match="judged already"):
        escalations.skip(judged)
    assert "skipped" not in _stored(judged) and _stored(judged)["verdict"] == "wrong"
    posture = escalations.record(signal_id="posture-x", resource_id=VM.format("web"), action="backup",
                                 escalation_type="posture_gap", reason="r")
    with pytest.raises(ValueError, match="no decision"):
        escalations.skip(posture)
    assert "skipped" not in _stored(posture)
    with pytest.raises(KeyError):
        escalations.skip("ffffffffff")
    with pytest.raises(ValueError):
        escalations.skip("ab")                              # too short to be safe


def test_a_verdict_given_after_a_skip_takes_its_place():
    """M8349: a card judged after its skip (the CLI) still said skipped — counted twice in the report."""
    esc = _card("web")
    escalations.skip(esc)
    escalations.set_verdict(esc, "right")
    assert "skipped" not in _stored(esc) and _stored(esc)["verdict"] == "right"
    r = escalations.observation_report()
    assert (r["skipped"], r["judged"]) == (0, 1)


def test_the_report_counts_a_skipped_card_unjudged_and_says_how_many():
    """M8350: the report that forgets the skipped — none said; a skip never counts as judged."""
    a, b, c = _card("a"), _card("b"), _card("c")
    escalations.skip(a)
    escalations.skip(b)
    escalations.set_verdict(c, "right")
    r = escalations.observation_report()
    assert (r["cards"], r["judged"], r["skipped"]) == (3, 1, 2)
    assert r["by_rule"]["ssh-brute-force"] == {"right": 1, "wrong": 0, "unsure": 0, "unjudged": 2}
    assert r["disruptive"]["unjudged"] == 2 and r["disruptive"]["false_rate"] == 0.0


def test_the_memory_reads_nothing_of_a_skip():
    """M8351: the memory that takes a skip for a verdict. Its reading of the cards (`card_verdicts`) holds a
    verdict only; a skipped card reads « non jugé » as one never touched."""
    skipped = _card("a", sid="sig-skipped")
    judged = _card("b", sid="sig-judged")
    escalations.skip(skipped)
    escalations.set_verdict(judged, "right")
    found = memory_keys.card_verdicts()
    assert "sig-skipped" not in found and found["sig-judged"]["verdict"] == "right"
    assert memory_keys.verdict_said(found.get("sig-skipped"), "isolate_vm") == memory_keys.UNJUDGED


def test_off_the_message_to_the_model_is_the_same_to_the_byte_with_a_skipped_card(tmp_path, monkeypatch):
    """Driver's first rule: MEM2's switch off, a skipped card on a precedent's signal changes nothing of what the
    model is given — the sha256 frozen before MEM2 (test_memory_keys)."""
    monkeypatch.delenv(memory.SWITCH, raising=False)
    escalations.skip(_card("vm-d", sid="d-same-ttp-new"))
    mem = _frozen_memory(tmp_path / "cycles")
    assert hashlib.sha256(_message(tmp_path, mem)[1].encode()).hexdigest() == FROZEN_SHA256


def test_on_the_memory_by_keys_says_a_skipped_precedent_as_one_never_judged(tmp_path, monkeypatch):
    """The switch on: the message with a skipped card on a precedent's signal is the message without that card
    — and a verdict on it, the witness, changes it."""
    monkeypatch.setenv(memory.SWITCH, "cles")
    bare = _message(tmp_path, _frozen_memory(tmp_path / "k0.sqlite3"))[1]
    esc = _card("vm-d", sid="d-same-ttp-new")
    escalations.skip(esc)
    assert _message(tmp_path, _frozen_memory(tmp_path / "k1.sqlite3"))[1] == bare
    escalations.set_verdict(esc, "right")
    assert _message(tmp_path, _frozen_memory(tmp_path / "k2.sqlite3"))[1] != bare


def test_each_card_to_judge_carries_its_rules_record_as_the_report_counts_it():
    """M8352: the record of another rule, or none. The record is the report's `by_rule` over all time — an
    exercise left out, as the report leaves it out —, the card counted in it unjudged."""
    a, b = _card("a"), _card("b")
    escalations.set_verdict(a, "right")
    _card("c", rule="sudo-privilege-escalation")
    ex = _card("d", source="exercise")
    escalations.set_verdict(ex, "wrong", cause="false_alarm")
    cards = {c["id"]: c for c in escalations.to_judge()}
    assert cards[b]["rule_record"] == {"right": 1, "wrong": 0, "unsure": 0, "unjudged": 1}
    assert cards[b]["rule_record"] == escalations.observation_report()["by_rule"]["ssh-brute-force"]
    other = next(c for c in cards.values() if c["rule_name"] == "sudo-privilege-escalation")
    assert other["rule_record"] == {"right": 0, "wrong": 0, "unsure": 0, "unjudged": 1}


def test_a_card_without_a_rule_carries_no_record():
    esc = escalations.record(signal_id="run001_detection", resource_id=VM.format("web"), action="isolate_vm",
                             escalation_type="mode_hold", reason="r")
    assert next(c for c in escalations.to_judge() if c["id"] == esc)["rule_record"] is None


def test_the_consoles_route_skips_and_refuses_as_the_store_does(monkeypatch):
    """M8353: the route that writes nothing. Its module, out of api.py (WCH1)."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from .console_client import console
    monkeypatch.delenv("GLORFINDEL_WARROOM_TOKEN", raising=False)
    client = console()
    esc = _card("web")
    said = client.post(f"/api/escalations/{esc}/skip", json={"note": "n" * 400}).json()
    assert said["ok"] is True and said["skipped"] == _stored(esc)["skipped"]["at"]
    assert _stored(esc)["skipped"]["note"] == "n" * 300                 # bounded, as a verdict's note
    assert esc not in {c["id"] for c in client.get("/api/to-judge").json()["cards"]}
    assert client.post(f"/api/escalations/{_card('db')}/skip", json={}).json()["ok"] is True
    judged = _card("api")
    escalations.set_verdict(judged, "right")
    assert "judged already" in client.post(f"/api/escalations/{judged}/skip", json={}).json()["error"]
    assert "error" in client.post("/api/escalations/ffffffffff/skip", json={}).json()
    assert client.get("/api/report?since=all").json()["skipped"] == 2
    from eregion_console import api, judging
    assert any(getattr(r, "path", "") == "/api/escalations/{esc_id}/skip" for r in judging.router.routes)
    assert "esc_module.skip" not in __import__("inspect").getsource(api)


# ── The bot: its Skip (glorfindel/bot_verdict.py) ─────────────────────────────────────────────────────────

class _Response:
    async def edit_message(self, **kw):
        self.edited = kw

    async def send_message(self, *a, **kw):
        self.sent = a


class _Followup:
    def __init__(self):
        self.sent = []

    async def send(self, text):
        self.sent.append(text)


class _Interaction:
    def __init__(self):
        self.response, self.followup, self.channel = _Response(), _Followup(), None
        self.user = type("U", (), {"display_name": "jonathan"})()


def test_the_bot_skips_greys_and_says_who_never_a_verdict():
    pytest.importorskip("discord")
    from glorfindel import bot, bot_verdict
    esc = _card("web")
    interaction = _Interaction()

    async def go():
        view = bot.EscalationView(_stored(esc))
        skip = next(i for i in view.children if isinstance(i, bot_verdict.SkipButton))
        assert (skip.custom_id, skip.label, skip.row) == (f"glorfindel_verdict_skip_{esc[:8]}", "↷ Skip", 3)
        assert bot._button_kind(skip.custom_id) == "judge"
        await skip.callback(interaction)
        return view
    view = asyncio.run(go())
    stored = _stored(esc)
    assert "verdict" not in stored and stored["skipped"] and stored["status"] == "resolved"
    assert interaction.followup.sent == ["↷ Skip — skipped by **jonathan**, no verdict"]
    assert all(i.disabled for i in view.children)
    assert bot._card_state_line(stored) == "skipped, never judged · acknowledged"
    assert bot._stale_reason(stored, "judge") == "skipped, never judged"


def test_the_bot_offers_the_skip_on_a_decision_only_and_its_rows_hold():
    """Discord's five a row: the verdicts' row full with the button of before VRD1 (legacy), the Skip on the
    proposal's row (VP1). A settled message knows its id."""
    pytest.importorskip("discord")
    from glorfindel import bot, bot_verdict
    esc = _card("web")

    async def build(e, legacy=False):
        return bot.EscalationView(e, legacy)
    rows: dict[int, int] = {}
    for i in asyncio.run(build(_stored(esc), legacy=True)).children:
        rows[i.row] = rows.get(i.row, 0) + 1
    assert all(n <= 5 for n in rows.values()) and rows[3] >= 1
    posture = escalations.record(signal_id="posture-x", resource_id=VM.format("web"), action="backup",
                                 escalation_type="posture_gap", reason="r")
    assert not any(isinstance(i, bot_verdict.SkipButton) for i in asyncio.run(build(_stored(posture))).children)

    async def settled():
        return bot._SettledView(esc)
    assert f"glorfindel_verdict_skip_{esc[:8]}" in {getattr(i, "custom_id", "") for i in asyncio.run(settled()).children}


def test_the_bot_says_a_skip_refused():
    pytest.importorskip("discord")
    from glorfindel import bot_verdict
    esc = _card("web")
    stale = _stored(esc)
    escalations.set_verdict(esc, "right")
    interaction = _Interaction()

    async def go():
        await bot_verdict.SkipButton(stale).callback(interaction)
    asyncio.run(go())
    assert "judged already" in interaction.response.sent[0] and "skipped" not in _stored(esc)


def test_the_monday_summary_says_the_skipped():
    from datetime import datetime, timezone
    from glorfindel import bot
    now = datetime(2026, 11, 30, 9, tzinfo=timezone.utc)
    report = {"cards": 3, "judged": 1, "skipped": 2, "disruptive": {"false_rate": 0.0}, "by_rule": {}}
    assert "· 2 skipped (no verdict)" in bot._weekly_summary(report, 0, now)
    assert "skipped" not in bot._weekly_summary({**report, "skipped": 0}, 0, now)


def test_a_skip_redraws_the_cards_message_and_no_other():
    """JUG6 review: an acknowledged card skipped kept its message as it was — its signature read status, verdict and
    occurrences only. Its suffix only when skipped (VP1b's way): no other message edited."""
    from glorfindel import bot
    a, b = _card("web"), _card("db")
    escalations.resolve(a)
    before = {e: bot._card_signature(_stored(e)) for e in (a, b)}
    assert before[a] == "resolved||1" and before[b] == "pending||1"
    escalations.skip(a)
    assert bot._card_signature(_stored(a)) == "resolved||1|skipped"
    assert bot._card_signature(_stored(b)) == before[b]


def test_no_verdict_is_proposed_on_a_skipped_exercise_card():
    """JUG6 review: a card skipped, never judged, is no card a drill proposes a verdict on."""
    esc = _card("web", source="exercise")
    assert escalations.proposable(_stored(esc))
    escalations.skip(esc)
    assert not escalations.proposable(_stored(esc))
    assert escalations.note_proposals({esc: {"proposed": {"verdict": "right"}}}) == 0
    assert "proposed_verdict" not in _stored(esc)

