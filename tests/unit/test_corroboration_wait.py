"""SEC-A3c (#1399, Partie de #632): the wait for a proof (docs/design/corroboration.md, §3.6, Q3; §7, SEC-A3c).

The card first, the action when the proof arrives, within a bound per source. Held here on a fake source, in
`non_disruptive`, through the RulePoller, the decision queue of the watch and the graph — no Azure, no model:

- a proof that arrives within `wait_s`: an autonomous action, and the card says it;
- a proof that arrives after: a card « No proof before … », `uncorroborated_signal`, no action (M4535);
- a card acknowledged, judged, or approved (its request in the signed queue) by a human before the proof: the
  action waiting is cancelled;
- one entry per (VM, rule, address), one second signal at most per entry, of the low class, never deduplicated
  by SEC-A2 (M4536);
- a list of waits full chases the oldest, and its card says it;
- after a restart, nothing lost, nothing replayed twice; the state written whole, under a lock between processes;
- the respond path never waits; the wait adds nothing to what the model reads (the second signal's message
  never names it); a watch in dry-run writes nothing of it.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import textwrap
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from glorfindel import corroboration, escalations, proof_source
from glorfindel import corroboration_wait as cw
from glorfindel import decision_queue as dq
from glorfindel.config import AutonomyConfig, _parse_config
from glorfindel.detection_rules import RulePoller, _save_status

from .test_corroboration import PEER, NEIGHBOUR, STORAGE, VM, _Det, _Registry, _bf_row, _cards, _rule
# Its fixtures, by their own names (`source`: a fake flow_blobs source declared; `hermetic`: autouse).
from .test_corroboration import hermetic as _hermetic_fixture, source as _source_fixture  # noqa: F401
from .test_dependency_failures import LogAnalytics, Recorder, _agent, _llm

T0 = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _hermetic(_hermetic_fixture):  # noqa: F811 — the imported fixture, by its name
    """test_corroboration's: the same home, the same fakes."""
    yield


@pytest.fixture
def source(_source_fixture):  # noqa: F811 — the imported fixture, by its name
    """A fake `flow_blobs` source declared (test_corroboration's), its answer set by each test."""
    return _source_fixture


class Clock:
    """The wait's time (`corroboration_wait._now`), moved by the test."""

    def __init__(self, monkeypatch):
        self.t = T0
        monkeypatch.setattr(cw, "_now", lambda: self.t)

    def after(self, seconds: float) -> None:
        self.t = self.t + timedelta(seconds=seconds)


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


def _pending(claim):
    return proof_source.Finding("pending", why="the flows' blob of this hour not complete yet")


def _proof(claim):
    return proof_source.Finding("corroborated", why="3 established connections",
                                evidence={"connections": 3, "first": "2026-11-30T10:03:00+00:00",
                                          "last": "2026-11-30T10:13:00+00:00"})


class Watch:
    """One RulePoller kept across its passes, its dispatch recorded; the graph behind the decision queue."""

    def __init__(self, rows, rids=(VM,)):
        _save_status({})
        self.sent: list = []
        self.rows = rows
        self.poller = RulePoller([_rule()], self.sent.append)
        self.poller._detector = lambda r: _Det(self.rows)
        self.poller._registry = _Registry(*rids)
        self.gate = dq.DecisionGate()
        self.conn = Recorder()
        self.agent = _agent(self.conn, autonomy=AutonomyConfig(default="non_disruptive"))

    def poll(self) -> list[dict]:
        return self.poller.poll_once(self.poller._rules[0])

    def decide(self, sig, action="block_suspicious_ip"):
        with patch("litellm.completion", return_value=_llm(action)), \
                patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
            return dq.decide_or_card(sig, self.agent.respond, self.gate)

    def respond(self, sig, action="block_suspicious_ip"):
        """The graph alone, without the decision queue's dedup (two addresses of one pass are one decision)."""
        with patch("litellm.completion", return_value=_llm(action)), \
                patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
            return self.agent.respond(sig)

    def writes(self) -> list[str]:
        return [c for c in self.conn.calls if not c.startswith("verify")]


def _first(watch: Watch, source, clock) -> tuple[dict, dict]:
    """The first pass: its line without its proof yet (`pending`) — the card at once, the wait opened."""
    source.answer = _pending
    [sig] = watch.poll()
    assert corroboration.carried(sig)["status"] == "pending"
    state, _why, _wait = watch.decide(sig)
    assert state["held_by"] == corroboration.HELD_PENDING and watch.writes() == []
    [card] = _cards(corroboration.PENDING_TYPE)
    return sig, card


# ── 1. The proof in time: an action alone, the card updated ──────────────────────────────────────

def test_a_proof_within_its_wait_makes_one_autonomous_action_and_the_card_says_it(source, clock):
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    waiting = escalations.card_of(card["id"])
    assert "Waiting for its proof until 10:03 UTC (flow_blobs)" in waiting["reason"]
    assert waiting["corroboration"]["status"] == "pending"
    assert waiting["corroboration"]["until"] == (T0 + timedelta(seconds=180)).isoformat()
    [entry] = cw.entries().values()
    assert entry["key"] == cw.key_of(VM, "ssh-brute-force", PEER) and entry["cards"] == [card["id"]]
    source.answer = _proof
    clock.after(30)
    assert watch.poll() == []                           # read again at most each minute
    clock.after(31)
    [second] = watch.poll()
    v = corroboration.carried(second)
    assert v["status"] == "corroborated" and v["ip"] == PEER and v[cw.SECOND]["key"] == entry["key"]
    assert "second" not in json.dumps(second) and corroboration.KEY not in second   # beside, never in it
    assert "Proof read at 10:01 UTC. Corroborated by flow_blobs (3 proof(s), 10:03–10:13 UTC). A new decision " \
        "follows." in escalations.card_of(card["id"])["reason"]
    state, _why, _wait = watch.decide(second)
    assert watch.writes() == ["block_suspicious_ip"] and state["escalate"] is False
    closed = escalations.card_of(card["id"])
    assert closed["status"] == "resolved"
    assert closed["resolution"] == "Corroborated at 10:01 UTC: autonomous action executed (block_suspicious_ip)."
    [executed] = _cards(escalations.EXECUTED_TYPE)
    assert "Corroborated by flow_blobs (3 proof(s), 10:03–10:13 UTC)." in executed["reason"]
    assert cw.entries() == {}
    clock.after(120)
    assert watch.poll() == []                           # one second signal at most per entry


def test_the_proof_read_again_shares_the_read_per_vm_of_the_pass(source, clock):
    """An entry due is read again with the pass's own lines of its VM: one read, every claim in it, each in the
    window of its own pass."""
    watch = Watch([_bf_row()])
    _first(watch, source, clock)
    reads = len(source.reads)
    watch.rows = [_bf_row(), _bf_row(ip=NEIGHBOUR)]
    clock.after(61)
    watch.poll()
    assert len(source.reads) == reads + 1
    claims = source.reads[-1][1]
    assert sorted(c.ip for c in claims) == sorted([PEER, NEIGHBOUR])
    old = next(c for c in claims if c.ip == PEER)
    assert old.window[1] < next(c for c in claims if c.ip == NEIGHBOUR).window[1]


# ── 2. The proof too late: a card that says it, no action (M4535) ────────────────────────────────

def test_a_proof_after_its_wait_is_a_card_that_says_no_proof_before_and_no_action(source, clock):
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    source.answer = _proof
    clock.after(cw.WAIT_DEFAULT_S["flow_blobs"] + 1)
    assert watch.poll() == []
    [turned] = _cards(corroboration.REFUSED_TYPE)
    assert turned["reason"].startswith("Not corroborated: no proof before 10:03 UTC (flow_blobs).")
    assert turned["corroboration"]["status"] == "uncorroborated"
    assert turned["action"] == "block_suspicious_ip" and turned["action_params"]["ip"] == PEER
    old = escalations.card_of(card["id"])
    assert old["status"] == "resolved" and "No proof before 10:03 UTC" in old["resolution"]
    assert watch.writes() == [] and cw.entries() == {}
    from glorfindel import approval
    assert approval.approval_refusal(turned, "vm-a3") is not None     # never in one click


def _judged_ids() -> list[str]:
    return [c["id"] for c in escalations.to_judge()]


def test_the_turned_card_takes_the_place_of_the_waiting_one_in_to_judge(source, clock):
    """HLD1 (#1486, M9732): the card awaiting its proof, turned « Not corroborated », leaves TO JUDGE and the
    report's counts — one event, one card to judge (Imladris, 02/12: both stood side by side)."""
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    assert _judged_ids() == [card["id"]]
    clock.after(cw.WAIT_DEFAULT_S["flow_blobs"] + 1)
    watch.poll()
    [turned] = _cards(corroboration.REFUSED_TYPE)
    old = escalations.card_of(card["id"])
    assert old["status"] == "resolved" and old[escalations.REPLACED_FIELD] == turned["id"]
    assert turned.get(escalations.REPLACED_FIELD) is None
    assert _judged_ids() == [turned["id"]]
    # Its rule's record on the line (JUG6, rule_counts): one event, one unjudged — never two.
    [line] = escalations.to_judge()
    assert line["rule_record"] == {"right": 0, "wrong": 0, "unsure": 0, "unjudged": 1}
    report = escalations.observation_report(None)
    assert report["cards"] == 1 and report["by_action"]["block_suspicious_ip"]["unjudged"] == 1
    assert report["blocks"]["cards"] == 1
    # Judged before it was replaced (a verdict given on a card is never lost): still counted, as it was judged.
    escalations.set_verdict(card["id"], "right", note="seen")
    assert escalations.observation_report(None)["cards"] == 2


def test_a_card_written_past_its_deadline_turns_at_once_into_its_successor(source, clock):
    """HLD1 (M9734): a decision that ended after its entry turned (the model in flight while the pass turned it)
    writes a card past the source's own deadline — it never waits « until 10:03 » beside its « Not
    corroborated »: it turns at once, folded into it, and opens no wait."""
    watch = Watch([_bf_row()])
    until = (T0 + timedelta(seconds=180)).isoformat()
    source.answer = lambda c: proof_source.Finding("pending", why="the flows' blob not complete yet", until=until)
    [sig] = watch.poll()
    watch.decide(sig)
    [card] = _cards(corroboration.PENDING_TYPE)
    clock.after(181)
    watch.poll()                                        # the entry turned, its card replaced
    [turned] = _cards(corroboration.REFUSED_TYPE)
    watch.respond(sig)                                  # the decision of an earlier pass, ended now
    pending = [e for e in _cards(corroboration.PENDING_TYPE) if e["status"] == "pending"]
    assert pending == [] and cw.entries() == {}
    late = [e for e in _cards(corroboration.PENDING_TYPE) if e["id"] != card["id"]]
    assert len(late) == 1 and late[0][escalations.REPLACED_FIELD] == turned["id"]
    assert "Waiting for its proof" not in late[0]["reason"]
    assert _cards(corroboration.REFUSED_TYPE)[0]["occurrences"] == 2
    assert _judged_ids() == [turned["id"]] and watch.writes() == []


def test_a_held_card_says_its_verb_held_never_blocked():
    """HLD1 (M9733): « Suspicious IP blocked » is said of a block that ran — never of a card that holds it (the
    corroboration, a mode, a gate): its verb, held; tried and refused, not done. The webhook's title and the
    bot's list of pending cards say it; a card of the reassertion (about a block taken) keeps its past label."""
    from glorfindel import bot
    base = {"action": "block_suspicious_ip", "resource_id": VM, "signal_id": "rule-ssh-brute-force-0123abcd",
            "action_params": {"ip": PEER}}
    for etype in (corroboration.PENDING_TYPE, corroboration.REFUSED_TYPE, "mode_hold", "low_confidence"):
        assert escalations.action_label({**base, "escalation_type": etype}) == "Block suspicious IP — held"
    assert escalations.action_label({**base, "escalation_type": "write_blocked"}) == \
        "Block suspicious IP — not done"
    for etype in (escalations.EXECUTED_TYPE, "verification_failed"):
        assert escalations.action_label({**base, "escalation_type": etype}) == "Suspicious IP blocked"
    reassert = {**base, "signal_id": "reassert-vm-a3", "escalation_type": "unverified"}
    assert escalations.action_label(reassert) == "Suspicious IP blocked"
    assert escalations.action_label({"action": "review_drain", "escalation_type": "drain_pending"}) == \
        escalations._ACTION_LABELS["review_drain"]
    held = {**base, "id": "7da0878c-0000", "escalation_type": corroboration.PENDING_TYPE, "reason": "held",
            "ttp": "T1110", "severity": "high", "run_id": "watch-1"}
    text = escalations.card_payload(held)["text"]
    assert "*Block suspicious IP — held*" in text and "blocked" not in text.lower()

    sent: list[str] = []

    class _Response:
        async def send_message(self, text, ephemeral=False):
            sent.append(text)

    interaction = SimpleNamespace(user=SimpleNamespace(id=1, roles=()), response=_Response(),
                                  client=SimpleNamespace(button_policy=bot.ButtonPolicy(frozenset({1}))))
    with patch.object(bot.esc_module, "pending", return_value=[held]):
        asyncio.run(bot._pending_reply(interaction))
    [said] = sent
    assert "**Block suspicious IP — held**" in said and "blocked" not in said.lower()


# ── HLD1, after the review r1: a card leaves TO JUDGE only while its successor is the one to judge ──────────

_SID = "rule-ssh-brute-force-0123abcd"


def _wait_and_turn(sid: str = _SID) -> tuple[str, str]:
    """A card awaiting its proof, then its « Not corroborated » in its place (`replaces`, as `_turn` writes it)."""
    waiting = escalations.record(signal_id=sid, resource_id=VM, action="block_suspicious_ip",
                                 escalation_type=corroboration.PENDING_TYPE, reason="waiting",
                                 rule_name="ssh-brute-force", action_params={"ip": PEER})
    turned = escalations.record(signal_id=sid, resource_id=VM, action="block_suspicious_ip",
                                escalation_type=corroboration.REFUSED_TYPE, reason="no proof before 10:45 UTC",
                                rule_name="ssh-brute-force", action_params={"ip": PEER},
                                replaces={waiting: "Not corroborated"})
    return waiting, turned


def test_a_wait_folded_into_a_follow_up_judged_already_stays_to_judge():
    """HLD1 r1 (M9817): a « Not corroborated » still pending but judged « wrong »; a new wait on the same VM,
    address and rule turns and folds into it. That new event was never judged — it stays in TO JUDGE and the
    counts. The first wait, replaced before its successor was judged, stays out: the verdict covers it, it never
    comes back once its successor is judged."""
    first, turned = _wait_and_turn()
    assert _judged_ids() == [turned]
    escalations.set_verdict(turned, "wrong", note="a scanner of ours")
    assert _judged_ids() == []                       # the first wait carried by the verdict of its successor
    second, folded = _wait_and_turn()
    assert folded == turned and escalations.card_of(turned)["occurrences"] == 2      # folded into the judged one
    assert escalations.card_of(second)[escalations.REPLACED_FIELD] == turned
    assert _judged_ids() == [second]
    report = escalations.observation_report(None)
    assert report["cards"] == 2 and report["by_action"]["block_suspicious_ip"] == \
        {"right": 0, "wrong": 1, "unsure": 0, "unjudged": 1}
    assert escalations.covered(escalations.all_escalations()) == {first}


def test_a_replaced_card_whose_successor_is_gone_or_decides_nothing_stays_to_judge():
    """HLD1 r1: the card that took its place absent from the store (a line lost, a store rewritten by hand) or a
    card that holds no decision: nothing carries its verdict — the replaced card stays to judge (the safe side)."""
    waiting, turned = _wait_and_turn()
    assert _judged_ids() == [turned]
    escalations._write_lines([ln for ln in escalations._read_lines() if json.loads(ln)["id"] != turned])
    assert _judged_ids() == [waiting]
    by_id = {e["id"]: e for e in escalations.all_escalations()}
    housekeeping = {"id": turned, "escalation_type": "posture_gap", "signal_id": "posture-x", "status": "pending"}
    assert escalations.replaced_unjudged(by_id[waiting], {**by_id, turned: housekeeping}) is False
    assert escalations.replaced_unjudged(by_id[waiting], {**by_id, turned: {**housekeeping,
                                                                            "escalation_type": "mode_hold",
                                                                            "signal_id": _SID}}) is True
    # Judged, its successor carries it only from a verdict given after it took its place; a time it cannot read,
    # never.
    late = {**housekeeping, "escalation_type": "mode_hold", "signal_id": _SID, "verdict": "right"}
    replaced_at = by_id[waiting][escalations.REPLACED_AT]
    for verdict_at, carried in (("2099-01-01T00:00:00+00:00", True), ("2000-01-01T00:00:00+00:00", False),
                                ("not a time", False), (None, False)):
        assert escalations.replaced_unjudged(by_id[waiting], {turned: {**late, "verdict_at": verdict_at}}) is carried
    assert replaced_at == by_id[waiting]["resolved_at"]


def test_a_recovery_card_read_again_takes_the_place_of_the_one_before():
    """HLD1 r1: the other decision's card that replaces its own — the recovery watch (`recovery_watch._card`,
    `release_hold`, signal `recovery-…`), each pass that reads the recovery again: the card before names the new
    one and leaves TO JUDGE while the new one waits for its verdict — one recovery, one card to judge."""
    from glorfindel import recovery_watch
    recovery_watch._card(VM, "vm-a3", "job1", "running", "the restore runs", ["wait"])
    [before] = [e["id"] for e in escalations.all_escalations()]
    assert _judged_ids() == [before]
    recovery_watch._card(VM, "vm-a3", "job1", "unproven", "neutralization not proven", ["judge"])
    [after] = [e["id"] for e in escalations.all_escalations() if e["id"] != before]
    old = escalations.card_of(before)
    assert old["status"] == "resolved" and old[escalations.REPLACED_FIELD] == after
    assert str(escalations.card_of(after)["signal_id"]).startswith("recovery-")
    assert escalations.is_decision(escalations.card_of(after))
    assert _judged_ids() == [after]


def test_the_wait_is_bounded_by_the_declared_wait_and_by_what_the_source_says(source, clock, monkeypatch):
    cfg = _parse_config({"corroboration": {"sources": [{"kind": "flow_blobs", "storage_account_id": STORAGE,
                                                        "wait_s": 120}]}})
    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", lambda *a, **k: cfg)
    assert cw.wait_s("flow_blobs") == 120 and cw.wait_s("audit", cfg) == cw.WAIT_DEFAULT_S["audit"] == 180
    assert cw.wait_s("flow_blobs+audit") == 180 and cw.WAIT_DEFAULT_S["flow_blobs"] == 180
    watch = Watch([_bf_row()])
    _first(watch, source, clock)
    [entry] = cw.entries().values()
    assert entry["until"] == (T0 + timedelta(seconds=120)).isoformat()
    # The source's own `until`, earlier, bounds it too — never later.
    cw._save({})
    escalations._STORE.unlink()
    source.answer = lambda c: proof_source.Finding("pending", until=(T0 + timedelta(seconds=90)).isoformat())
    watch2 = Watch([_bf_row(ip=NEIGHBOUR)])
    [sig] = watch2.poll()
    watch2.decide(sig)
    [entry] = cw.entries().values()
    assert entry["until"] == (T0 + timedelta(seconds=90)).isoformat()


def test_an_entry_whose_source_could_not_be_read_at_its_deadline_stays_approvable_and_says_so(source, clock):
    """Q8: `unknown` — the source unread — is approvable in one click; past the deadline the card says it."""
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    source.fail = RuntimeError("403 on the flows' account")
    clock.after(61)
    watch.poll()
    clock.after(cw.WAIT_DEFAULT_S["flow_blobs"])
    watch.poll()
    still = escalations.card_of(card["id"])
    assert still["status"] == "pending" and still["escalation_type"] == corroboration.PENDING_TYPE
    assert "No proof read before 10:03 UTC: the source could not be read" in still["reason"]
    assert _cards(corroboration.REFUSED_TYPE) == [] and cw.entries() == {}


# ── 3. A human first: the action waiting cancelled ───────────────────────────────────────────────

def _deposit_approval(card_id: str) -> None:
    from eregion_core import action_queue
    folder = action_queue.request_dir("console")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ("ab" * 16 + ".json")).write_text(json.dumps({"kind": "request", "card": {"id": card_id}}))


@pytest.mark.parametrize("gesture", ["acknowledged", "rejected", "judged", "approved"])
def test_a_card_a_human_took_before_the_proof_cancels_the_action_waiting(source, clock, gesture):
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    if gesture in ("acknowledged", "rejected"):
        escalations.resolve(card["id"], note=gesture)
    elif gesture == "judged":
        escalations.set_verdict(card["id"], "wrong", note="a forged line")
    else:
        _deposit_approval(card["id"])
    source.answer = _proof
    clock.after(61)
    assert watch.poll() == []
    assert cw.entries() == {} and watch.writes() == []


def test_a_human_between_the_proof_and_the_decision_cancels_it_too(source, clock):
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    source.answer = _proof
    clock.after(61)
    [second] = watch.poll()
    escalations.resolve(card["id"], note="acknowledged")
    seen = []
    state, why, _wait = dq.decide_or_card(second, lambda d: seen.append(d) or {}, watch.gate)
    assert state is None and seen == [] and "cancelled" in why and cw.entries() == {}


# ── 4. One entry per (VM, rule, address); the second signal low, never deduplicated (M4536) ──────

def test_one_entry_per_vm_rule_and_address(source, clock):
    watch = Watch([_bf_row(), _bf_row(ip=NEIGHBOUR)])
    source.answer = _pending
    sigs = watch.poll()
    for sig in sigs:
        watch.respond(sig)
    assert sorted(e["ip"] for e in cw.entries().values()) == sorted([PEER, NEIGHBOUR])
    # The same address again (a new line, its card folded): the same entry, its deadline unchanged.
    [entry] = [e for e in cw.entries().values() if e["ip"] == PEER]
    clock.after(200)
    state = {"signal": sigs[0], corroboration.KEY: corroboration.carried(sigs[0])}
    assert cw.held(state, entry["cards"][0], corroboration.PENDING_TYPE) == entry["key"]
    assert cw.entries()[entry["key"]]["until"] == entry["until"] and len(cw.entries()) == 2


def test_the_second_signal_is_never_deduplicated_by_the_first_decision_and_waits_in_the_low_class(source, clock):
    """M4536: the first decision opened the dedup's window of its VM, rule and gravity (it put a card before a
    human); the second, keyed by its address too, is decided all the same."""
    watch = Watch([_bf_row()])
    first, _card = _first(watch, source, clock)
    assert watch.gate._decided                          # the window the first opened
    source.answer = _proof
    clock.after(61)
    [second] = watch.poll()
    assert dq.gravity(second) == dq.LOW and watch.gate._key(second) != watch.gate._key(first)
    state, why, _wait = watch.decide(second)
    assert why == "" and state is not None and watch.writes() == ["block_suspicious_ip"]


def test_the_second_signal_of_a_grave_technique_is_low_a_compromise_critical():
    v = corroboration.verdict("corroborated", required=True, resource_id=VM, ip=PEER, source="flow_blobs")
    base = {"signal_id": "s", "event": "detection", "ttp": "T1486", "severity": "high", "resource_id": VM,
            "context": {"rule_name": "a-client-rule", "run_id": "watch-a-client-rule-1"}}
    assert dq.gravity(corroboration.carry(base, v)) == dq.GRAVE
    second = {**v, cw.SECOND: {"key": cw.key_of(VM, "a-client-rule", PEER), "nonce": "n", "cards": []}}
    assert dq.gravity(corroboration.carry(base, second)) == dq.LOW
    assert dq.gravity(corroboration.carry({**base, "severity": "critical"}, second)) == dq.CRITICAL


def test_a_second_signal_beyond_the_ceiling_is_no_action_and_its_card_stays_approvable(source, clock):
    """The low class's ceiling reached: a card without a decision of the model, never an action — the block
    waits for its human, on its card, still approvable in one click."""
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    source.answer = _proof
    clock.after(61)
    [second] = watch.poll()
    watch.gate = dq.DecisionGate(per_min=10, low_per_min=0)
    state, why, wait_s = watch.decide(second)
    assert state is None and wait_s == 0 and watch.writes() == [] and cw.entries() == {}
    kept = escalations.card_of(card["id"])
    assert kept["status"] == "pending" and kept["escalation_type"] == corroboration.PENDING_TYPE
    assert "no new decision was made" in kept["reason"] and "waits for a human on this card" in kept["reason"]


# ── 5. A list full: the oldest chased, its card says it ──────────────────────────────────────────

def _held_card(ip: str, rule="ssh-brute-force") -> tuple[str, str]:
    sig = {"signal_id": f"rule-{rule}-{ip}", "event": "detection", "ttp": "T1110.001", "severity": "high",
           "resource_id": VM, "context": {"rule_name": rule, "run_id": f"watch-{rule}-1", "attribution": "asset",
                                          "asset_name": "vm-a3"},
           "raw_signal": {"first_result_row": _bf_row(ip=ip)}}
    v = corroboration.verdict("pending", required=True, resource_id=VM, ip=ip, source="flow_blobs", why="w")
    cid = escalations.record(signal_id=sig["signal_id"], resource_id=VM, action="block_suspicious_ip",
                             escalation_type=corroboration.PENDING_TYPE, reason="Awaiting corroboration: w.",
                             action_params={"ip": ip}, rule_name=rule)
    return cid, cw.held({"signal": sig, corroboration.KEY: v}, cid, corroboration.PENDING_TYPE)


def test_a_full_list_chases_the_oldest_and_its_card_says_it(source, clock):
    held = []
    for i in range(cw.PENDING_MAX + 1):
        held.append(_held_card(f"203.0.113.{i + 1}"))
        clock.after(1)
    keys = set(cw.entries())
    assert len(keys) == cw.PENDING_MAX and held[0][1] not in keys and held[-1][1] in keys
    oldest = escalations.card_of(held[0][0])
    assert "Wait abandoned: the list of this VM is full (8 at most)" in oldest["reason"]
    assert oldest["status"] == "pending"                # its card stays, approvable: it says why


def test_the_respond_path_never_waits(source, clock):
    sig = {"signal_id": "x", "event": "detection", "resource_id": VM,
           "context": {"rule_name": "ssh-brute-force", "run_id": "run-annatar-1", "attribution": "asset"},
           "raw_signal": {"first_result_row": _bf_row()}}
    v = corroboration.verdict("pending", required=True, resource_id=VM, ip=PEER, source="flow_blobs")
    assert cw.held({"signal": sig, corroboration.KEY: v}, "card-1234", corroboration.PENDING_TYPE) == ""
    assert cw.entries() == {}


# ── 6. A restart: nothing lost, nothing replayed twice ───────────────────────────────────────────

def test_a_waiting_entry_survives_a_restart_of_the_watch(source, clock, monkeypatch):
    watch = Watch([_bf_row()])
    _first(watch, source, clock)
    monkeypatch.setattr(cw, "_INSTANCE", "a-new-watch")
    restarted = Watch([_bf_row()])
    restarted.poller._status = watch.poller._status
    source.answer = _proof
    clock.after(61)
    [second] = restarted.poll()
    restarted.decide(second)
    assert restarted.writes() == ["block_suspicious_ip"] and cw.entries() == {}


def test_a_second_signal_sent_by_a_watch_that_stopped_is_sent_again_once(source, clock, monkeypatch):
    watch = Watch([_bf_row()])
    _first(watch, source, clock)
    source.answer = _proof
    clock.after(61)
    [lost] = watch.poll()                               # in the queue of a watch that stops
    monkeypatch.setattr(cw, "_INSTANCE", "a-new-watch")
    restarted = Watch([_bf_row()])
    restarted.poller._status = watch.poller._status
    clock.after(30)
    [again] = restarted.poll()
    assert corroboration.carried(again)[cw.SECOND]["key"] == corroboration.carried(lost)[cw.SECOND]["key"]
    clock.after(61)
    assert restarted.poll() == []                       # once
    assert restarted.decide(lost)[0] is None             # the old one, never decided
    restarted.decide(again)
    assert restarted.writes() == ["block_suspicious_ip"] and cw.entries() == {}


def test_a_second_signal_sent_long_ago_by_a_watch_that_stopped_is_never_replayed(source, clock, monkeypatch):
    """Constat 4 (M8947): a restart 6 h after the send — past SENT_MAX_S and the entry's deadline: nothing
    replayed, its card says to look at the VM."""
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    source.answer = _proof
    clock.after(61)
    [_lost] = watch.poll()                              # in the queue of a watch that stops
    monkeypatch.setattr(cw, "_INSTANCE", "a-new-watch")
    restarted = Watch([_bf_row()])
    restarted.poller._status = watch.poller._status
    clock.after(6 * 3600)
    assert restarted.poll() == [] and cw.entries() == {}
    assert "nothing is replayed" in escalations.card_of(card["id"])["reason"]


def test_a_second_signal_taken_by_a_watch_that_stopped_is_never_replayed(source, clock, monkeypatch):
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    source.answer = _proof
    clock.after(61)
    [second] = watch.poll()
    assert cw.claim(second) == (True, "")               # its decision began, then the watch stopped
    monkeypatch.setattr(cw, "_INSTANCE", "a-new-watch")
    restarted = Watch([_bf_row()])
    restarted.poller._status = watch.poller._status
    clock.after(61)
    assert restarted.poll() == [] and cw.entries() == {}
    assert "its new decision never ended (the watch stopped, or it never left its queue): nothing is replayed" \
        in escalations.card_of(card["id"])["reason"]


_WRITER = textwrap.dedent("""
    import sys
    from pathlib import Path
    from glorfindel import actions, corroboration_wait as cw
    actions._ISOLATION_STATE_DIR = Path(sys.argv[1]) / "isolation"
    for i in range(int(sys.argv[2]), int(sys.argv[2]) + int(sys.argv[3])):
        with cw._locked():
            data = cw._load()
            data[f"k{i}"] = {"key": f"k{i}", "state": cw.WAITING}
            cw._save(data)
""")


def _add_entries(start: int, n: int) -> None:
    for i in range(start, start + n):
        with cw._locked():
            data = cw._load()
            data[f"k{i}"] = {"key": f"k{i}", "state": cw.WAITING}
            cw._save(data)


def test_the_state_is_written_whole_under_a_lock_between_processes_and_threads(tmp_path):
    """Two processes and two threads add entries at once: none lost (an flock, a thread lock, a rename)."""
    from glorfindel import actions
    home = actions._ISOLATION_STATE_DIR.parent
    env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    procs = [subprocess.Popen([sys.executable, "-c", _WRITER, str(home), str(i * 100), "15"], env=env)
             for i in range(2)]
    threads = [threading.Thread(target=_add_entries, args=(1000 + i * 100, 15)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert [p.wait(timeout=120) for p in procs] == [0, 0]
    assert len(cw.entries()) == 60
    assert not list(cw._path().parent.glob("*.tmp"))


def test_a_state_unreadable_sends_nothing_and_is_said(source, clock):
    watch = Watch([_bf_row()])
    _first(watch, source, clock)
    cw._path().write_text("{not json")
    source.answer = _proof
    clock.after(61)
    assert watch.poll() == []
    assert "corroboration_wait" in watch.poller._status["ssh-brute-force"]["last_error"]
    assert cw._path().read_text() == "{not json"        # never written over what it could not read


def test_the_console_says_until_when_a_proof_is_awaited():
    js = (Path(__file__).resolve().parents[2] / "eregion_console" / "static" / "glorfindel.js").read_text(
        encoding="utf-8")
    note = js[js.index("function _corroborationNote(e)"):]
    note = note[:note.index("\n}\n")]
    assert "status === 'pending' && c.until" in note and "${_attr(String(c.until).slice(11, 16))}" in note
    assert "${c.until}" not in note                       # nothing raw


def test_the_message_of_the_second_signal_never_names_the_wait(source, clock, tmp_path):
    """What the model reads of the second signal: its message, built by the same code, never names the wait —
    neither its entry, its nonce, its cards, nor the word."""
    from glorfindel import agent
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    source.answer = _proof
    clock.after(61)
    [second] = watch.poll()
    seen: list[str] = []

    def completion(**kw):
        seen.extend(m["content"] for m in kw["messages"] if m["role"] == "user")
        return _llm("block_suspicious_ip")
    with patch("litellm.completion", side_effect=completion), \
            patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
        dq.decide_or_card(second, watch.agent.respond, watch.gate)
    s = corroboration.carried(second)[cw.SECOND]
    assert seen
    for text in seen:
        for mark in ("corroborat", "second", s["key"], s["nonce"], card["id"], "Waiting for its proof"):
            assert mark not in text, mark
    assert agent._build_user_message(corroboration.strip(second), []) == \
        agent._build_user_message(json.loads(json.dumps(second)), [])


def test_a_watch_in_dry_run_writes_nothing_of_the_wait(source, clock, monkeypatch):
    """A watch run with --dry-run on the same home reads the wait, never writes it: no state rewritten, no card
    past its deadline turned, no entry another watch has taken taken off, nothing sent."""
    watch = Watch([_bf_row()])
    _sig, card = _first(watch, source, clock)
    source.answer = _proof
    clock.after(61)
    [second] = watch.poll()
    assert cw.claim(second) == (True, "")               # a live watch is deciding it
    _first_key = next(iter(cw.entries()))
    escalations.record(signal_id="other", resource_id=VM, action="block_suspicious_ip",
                       escalation_type=corroboration.PENDING_TYPE, reason="Awaiting corroboration: w.",
                       action_params={"ip": NEIGHBOUR}, rule_name="ssh-brute-force")
    other = next(e for e in escalations.all_escalations() if e.get("signal_id") == "other")
    sig = {"signal_id": "other", "event": "detection", "ttp": "T1110.001", "severity": "high", "resource_id": VM,
           "context": {"rule_name": "ssh-brute-force", "run_id": "watch-ssh-brute-force-1", "attribution": "asset"},
           "raw_signal": {"first_result_row": _bf_row(ip=NEIGHBOUR)}}
    v = corroboration.verdict("pending", required=True, resource_id=VM, ip=NEIGHBOUR, source="flow_blobs")
    cw.held({"signal": sig, corroboration.KEY: v}, other["id"], corroboration.PENDING_TYPE)
    before = cw._path().read_bytes()
    stamp = cw._path().stat().st_mtime_ns
    cards = escalations._STORE.read_bytes()
    monkeypatch.setattr(cw, "_INSTANCE", "a-watch-in-dry-run")
    dry = RulePoller([_rule()], lambda s: None, dry_run=True)
    dry._detector = lambda r: _Det([_bf_row()])
    dry._registry = _Registry(VM)
    dry._status = watch.poller._status
    clock.after(cw.WAIT_DEFAULT_S["flow_blobs"] + 1)    # the other's deadline past, the first taken by another
    dry.poll_once(dry._rules[0])
    assert cw._path().read_bytes() == before and cw._path().stat().st_mtime_ns == stamp
    assert escalations._STORE.read_bytes() == cards
    assert {e["state"] for e in cw.entries().values()} == {cw.TAKEN, cw.WAITING}


def test_a_pass_with_nothing_changed_writes_nothing(source, clock):
    watch = Watch([_bf_row()])
    _first(watch, source, clock)
    stamp = cw._path().stat().st_mtime_ns
    clock.after(10)                                     # not due, not past: nothing to write
    watch.poll()
    assert cw._path().stat().st_mtime_ns == stamp
