"""DJA1 (#1307; Jonathan, 23/11 and 29/11): the breaker of the actions — beyond 5 isolations or blocks gone
alone in 15 minutes, on the whole fleet, the disruptive autonomy is suspended; critical objects included.

The count (only what goes alone, a sliding window, on disk under a lock, two processes), the trip (the
sixth held as a card « held: action breaker », one critical alert a trip, the snapshot still
alone), the card « is it real? » (approved: its action and the others held for its incident run, the
incident acts alone again and no longer counts; another incident trips it again; an Ack leaves the cards to
the human; re-armed after a window with nothing held), the state said (the API, the page, `glorfindel
status`, the journal), an unreadable state that never releases. The model patched, Azure a recorder, a
throwaway HOME (tests/unit/conftest.py): no Azure call, no model call. Mutants M8380–M8389
(scripts/mutants/DJA1.py).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from glorfindel import action_breaker as ab
from glorfindel import agent, escalations, model_budget
from glorfindel.config import AutonomyConfig, AutonomyRule
from . import corroborated

ROOT = Path(__file__).resolve().parents[2]
JS = ROOT / "eregion_console/static/glorfindel.js"
RULE = "ssh-brute-force"
ATTACKER = "203.0.113.7"
T0 = 1_800_000_000.0
GIVEN = "action breaker: incident given back to the autonomy"


def _vm(i: int) -> str:
    return f"/subscriptions/s/resourceGroups/rg-bench/providers/Microsoft.Compute/virtualMachines/vm-{i:02d}"


@pytest.fixture(autouse=True)
def hermetic(tmp_path, monkeypatch):
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_LLM_BASE_URL",
                "GLORFINDEL_CONFIDENCE_THRESHOLD", "GLORFINDEL_LLM_TIMEOUT_S", "GLORFINDEL_READ_ONLY",
                "GLORFINDEL_DECISION_DRAWS", "GLORFINDEL_APPROVAL_MAX_AGE_H"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    from eregion_core import llm_call
    monkeypatch.setattr(llm_call, "_AUTO_TOOL_CHOICE", set())
    monkeypatch.setattr(llm_call, "_NO_TEMPERATURE", set())
    monkeypatch.setattr(escalations, "notify_action", lambda **kw: None)
    from glorfindel.actions import AzureConnector

    def no_azure(*_a, **_k):
        raise AssertionError("no Azure in tests (DJA1)")
    monkeypatch.setattr(AzureConnector, "_ensure_clients", no_azure)


class Clock:
    def __init__(self, t: float = T0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(ab, "_clock", c)
    return c


@pytest.fixture
def said():
    return []


@pytest.fixture
def breaker(clock, said):
    """The watch's breaker, installed as the watch installs it (glorfindel/watch/dispatch.py)."""
    b = ab.Breaker(say=said.append)
    ab.install(b)
    yield b
    ab.install(None)


@pytest.fixture
def watch():
    """The watch's process: its key signs the proposals of the cards it writes (the signed queue)."""
    from eregion_core import watch_key
    signer = watch_key.Signer(bytes(range(32)))
    escalations.sign_proposals(lambda: signer)
    return signer


def _llm(action: str = "isolate_vm", confidence: float = 0.92) -> MagicMock:
    call = MagicMock()
    call.function.arguments = json.dumps({
        "reasoning": f"Brute force then more — {action}.", "confidence": confidence, "action": action,
        "reversible": True, "explanation": "Une rafale de tentatives SSH depuis une même adresse.",
        "escalate": False, "escalation_reason": "", "suggested_steps": []})
    resp = MagicMock()
    resp.choices[0].message.tool_calls = [call]
    resp.usage = None
    return resp


def _signal(i: int, rule: str = RULE, ip: str = ATTACKER, ttp: str = "T1110.001") -> dict:
    rid = _vm(i)
    return {"signal_id": f"rule-{rule}-{i:04d}-{ip}", "event": "detection", "ttp": ttp, "severity": "high",
            "resource_id": rid, "resource_type": "vm", "timestamp": "2026-11-29T10:00:00+00:00",
            "context": {"workspace_id": "ws-dja1", "rule_name": rule, "attribution": "asset",
                        "run_id": f"watch-{rule}-20261129T100000Z"},
            "raw_signal": {"first_result_row": {"Computer": rid.rsplit("/", 1)[-1], "_ResourceId": rid,
                                                "SourceIP": ip, "FailedAttempts": 40}}}


def _decide(signal: dict, resp=None, mode: str = "non_disruptive", autonomy=None) -> dict:
    state = {"signal": signal, "past_cycles": [], "incident": None, "dry_run": True, "telemetry_gaps": [],
             "corroboration": corroborated.verdict(signal)}  # SEC-A3b: the line's proof stands (tests/unit/corroborated.py)
    with patch("litellm.completion", return_value=resp or _llm()):
        return agent.decide(state, model="anthropic/claude-test",
                            autonomy=autonomy or AutonomyConfig(default=mode))


@pytest.fixture
def graph(monkeypatch):
    """The production agent on a recording connector (tests/unit/test_dependency_failures.py)."""
    from glorfindel import jobs

    from .test_dependency_failures import FakeMemory, LogAnalytics, Recorder, _agent
    monkeypatch.setattr(agent, "CycleMemory", FakeMemory)
    monkeypatch.setattr(agent, "_backup_vault_target", lambda: ("rsv-dja1", "rg"))
    monkeypatch.setattr(jobs, "record_snapshot_job", lambda *a, **kw: None)
    conn = Recorder()

    def run(signal, resp=None, mode="non_disruptive"):
        agent_ = _agent(conn, autonomy=AutonomyConfig(default=mode))
        with patch("litellm.completion", return_value=resp or _llm()), \
                patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
            return agent_.respond(corroborated.proven(signal))  # SEC-A3b: the line's proof stands (tests/unit/corroborated.py)
    run.conn = conn
    return run


def _of(kind: str) -> list[dict]:
    return [c for c in escalations.pending() if c["escalation_type"] == kind]


def _m(rule: str = RULE, ip: str = ATTACKER) -> dict:
    return ab.motif(_signal(1, rule, ip))


# ── the count ──────────────────────────────────────────────────────────────────────────────────────

def test_five_go_alone_on_the_fleet_and_the_sixth_is_held(breaker, clock):
    """M8380: on five VMs, five isolations go alone; the sixth, on a sixth VM, is held — the fleet's count,
    never a VM's."""
    for i in range(5):
        clock.t += 10
        assert breaker.admit(_vm(i), "isolate_vm", _m()).ok, i
    clock.t += 10
    v = breaker.admit(_vm(5), "isolate_vm", _m())
    assert not v.ok and v.count == 5
    assert ab.view(clock.t)["state"] == "tripped"


def test_the_window_slides(breaker, clock):
    """M8381: the oldest of the five leaves the window after 15 min — one more goes alone, never two."""
    for i in range(5):
        assert breaker.admit(_vm(i), "isolate_vm", _m()).ok
        clock.t += 60                               # T0, T0+60 … T0+240
    clock.t = T0 + ab.WINDOW_S - 1                  # the first still inside
    assert ab.view(clock.t)["count"] == 5
    clock.t = T0 + ab.WINDOW_S + 1                  # the first out of the window
    assert ab.view(clock.t)["count"] == 4
    assert breaker.admit(_vm(9), "isolate_vm", _m()).ok
    assert not breaker.admit(_vm(10), "isolate_vm", _m()).ok


def test_only_what_goes_alone_counts(breaker, clock):
    """M8382: the snapshot, the release, an action another gate held: never asked, never counted — and the
    breaker never lifts another gate's hold."""
    for i in range(5):
        assert breaker.admit(_vm(i), "block_suspicious_ip", _m()).ok
    for action in ("snapshot", "release_isolation"):
        d = {"action": action, "escalate": False, "confidence": 0.9}
        assert ab.judge(d, _signal(7)) == {} and d["escalate"] is False
    held = {"action": "isolate_vm", "escalate": True, "held_by": "confidence", "confidence": 0.5,
            "escalation_reason": "Low confidence"}
    assert ab.judge(held, _signal(7)) == {}
    assert held["held_by"] == "confidence" and held["escalation_reason"] == "Low confidence"
    assert ab.view(clock.t)["count"] == 5 and ab.view(clock.t)["state"] == "armed"


def test_an_approved_action_never_counts(breaker, clock, watch, monkeypatch):
    """A human's approval (the console's route, the watch carrying it out) runs its action without the breaker:
    never counted."""
    rid = _vm(3)
    escalations.record(signal_id="s-held", resource_id=rid, action="isolate_vm", escalation_type="mode_hold",
                       reason="Mode human_only", rule_name=RULE)
    [card] = _of("mode_hold")
    r = _approve(card, monkeypatch, watch)
    assert r["state"] == "done" and r["verification"]["verified"] is True
    assert ab.view(clock.t)["count"] == 0


def test_the_count_survives_a_restart_of_the_watch(breaker, clock):
    """On disk: a new breaker (the watch restarted) reads the same count."""
    for i in range(5):
        assert breaker.admit(_vm(i), "isolate_vm", _m()).ok
    again = ab.Breaker(say=lambda _line: None)
    assert not again.admit(_vm(6), "isolate_vm", _m()).ok


def test_without_a_breaker_installed_nothing_is_counted(clock):
    """The harness, `glorfindel respond` by hand: no breaker installed, nothing asked (the model's budget's
    bound, said in the docs)."""
    for i in range(8):
        d = {"action": "isolate_vm", "escalate": False, "confidence": 0.9}
        assert ab.judge(d, _signal(i)) == {} and d["escalate"] is False
    assert not ab.state_path().exists()


# ── the trip, through decide and the graph ─────────────────────────────────────────────────────────

def test_the_sixth_isolation_becomes_a_card_that_says_why(graph, breaker, clock, watch):
    """M8383: through the production graph, five isolations run, the sixth is a card « held: action
    breaker », approvable in one click (the server, the signed queue, the page)."""
    from eregion_core.action_queue import APPROVABLE_TYPES, proposed_verbs
    from glorfindel.approval import approval_refusal
    for i in range(6):
        clock.t += 5
        final = graph(_signal(i))
    assert graph.conn.calls.count("isolate_vm") == 5
    assert final["held_by"] == "breaker" and final["escalate"] is True
    [card] = _of(ab.HELD_TYPE)
    assert card["resource_id"] == _vm(5) and card["action"] == "isolate_vm"
    assert ab.HELD_WORDS in card["reason"] and "critical objects included" in card["reason"]
    assert card["breaker"]["motif"] == _m()["key"] and card["breaker"]["rule"] == RULE
    assert card["escalation_type"] in APPROVABLE_TYPES and approval_refusal(card, "vm-05") is None
    assert proposed_verbs(card) == frozenset({"isolate_vm"})          # FS1: its proposal signed, the queue's
    page = re.search(r"const _HELD_TYPES = new Set\(\[([^\]]*)\]\);", JS.read_text())
    assert page and f"'{ab.HELD_TYPE}'" in page.group(1)


def test_one_critical_alert_a_trip(breaker, clock, said):
    """M8384: three actions held, one alert — a card of the watch, critical, that says what stops."""
    for i in range(5):
        breaker.admit(_vm(i), "isolate_vm", _m())
    for i in range(5, 8):
        clock.t += 1
        assert not breaker.admit(_vm(i), "isolate_vm", _m()).ok
    [alert] = _of(ab.ALERT_TYPE)
    assert alert["severity"] == "critical" and alert["resource_id"] == ""
    assert "suspended on the whole fleet, critical objects included" in alert["reason"]
    assert alert["escalation_type"] in escalations._NOT_DECISIONS
    assert any("TRIPPED" in line for line in said)                         # the journal says it


def test_the_critical_objects_are_held_as_the_others(breaker, clock):
    """Jonathan, 29/11: no exception — an essential VM's isolation is held too."""
    for i in range(5):
        breaker.admit(_vm(i), "isolate_vm", _m())
    autonomy = AutonomyConfig(default="non_disruptive",
                              assets=[AutonomyRule(match="vm-06", mode="full_auto", priority="essential")])
    assert autonomy.is_critical("vm-06")
    out = _decide(_signal(6), autonomy=autonomy)
    assert out["held_by"] == "breaker" and out["escalate"] is True and out["action"] == "isolate_vm"
    assert out["breaker"]["motif"] == _m()["key"]


def test_the_snapshot_still_goes_alone_when_tripped(graph, breaker, clock):
    """M8385: tripped, a snapshot goes alone under the VM's mode — never held by the breaker."""
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())
    assert ab.view(clock.t)["state"] == "tripped"
    final = graph(_signal(8), resp=_llm("snapshot", 0.9))
    assert "snapshot" in graph.conn.calls and final["held_by"] != "breaker"
    assert not _of(ab.HELD_TYPE)


def test_a_floor_keeps_its_card_and_says_the_breaker(breaker, clock, monkeypatch):
    """The breaker before the floors: tripped, a block on a VM where B3a confirmed its pair becomes the
    floor's card (the isolation proposed, never run), which says the breaker's hold."""
    for i in range(5):
        breaker.admit(_vm(i), "isolate_vm", _m())
    monkeypatch.setattr(agent, "confirmed_facts", lambda _s: [agent.LOGIN_AFTER_BRUTE_FORCE, agent.ROOT_ELEVATION])
    out = _decide(_signal(6), resp=_llm("block_suspicious_ip", 0.9))
    assert out["held_by"] == "floor" and out["action"] == "isolate_vm" and out["escalate"] is True
    assert ab.HELD_WORDS in out["escalation_reason"]


# ── the card « is it real? » ───────────────────────────────────────────────────────────────────────

def _tripped_with_cards(graph, clock, *, other=False):
    """Five isolations gone, then two held for the same incident (and one of another, `other`)."""
    for i in range(7):
        clock.t += 5
        graph(_signal(i))
    if other:
        clock.t += 5
        graph(_signal(9, rule="sudo-privilege-escalation", ip="198.51.100.9"))
    return _of(ab.HELD_TYPE)


def _approve(card, monkeypatch, watch, conn=None) -> dict:
    """The console's click (FS1e: a request it signs, nothing written by it), then the watch's pass of the queue
    (glorfindel/queue_watch.py) on a recording connector: its action, its check, and the incident given back
    (``approval.verify_approved``). The receipt the watch signs."""
    from eregion_core import action_queue as aq, watch_key
    from eregion_console import api
    from glorfindel import queue_watch
    from .console_client import console
    monkeypatch.setenv(aq.FLAG_ENV, "1")
    monkeypatch.delenv(watch_key.KEY_ENV, raising=False)
    asked = console().post(f"/api/action/approve/{card['id']}", json={}).json()
    assert asked.get("pending") is True, asked
    if conn is None:
        conn = MagicMock()
        conn.isolate_vm.return_value = {"status": "isolated", "drain": {"status": "drained"}}
        conn.verify_isolation.return_value = {"verified": True, "method": "nsg_check"}
    q = queue_watch.QueueWatch(watch, conn, root=api._RUNS, pins={"console": aq.load_service_key("console").public},
                               say=lambda _line: None, inline=True, environ={}, read_only=False)
    [r] = q.poll()
    assert r["state"] == "done", r
    return r


def test_approved_its_actions_run_and_its_incident_acts_alone_again(graph, breaker, clock, watch, said, monkeypatch):
    """M8386: approving one card of the incident runs its action (the console asks, the watch runs it — FS1e),
    gives the incident back:
    the watch's pass runs the other card held for it, and the next isolation of the same incident goes
    alone — never counted."""
    held = _tripped_with_cards(graph, clock)
    assert [c["resource_id"] for c in held] == [_vm(5), _vm(6)]
    _approve(held[0], monkeypatch, watch)
    v = ab.view(clock.t)
    assert v["state"] == "tripped" and v["allowed"] == [{"rule": RULE, "origin": ATTACKER, "source": "real"}]
    drained = Drained()
    out = ab.replay_pass(drained, say=said.append)
    assert [(o["outcome"], o["verified"]) for o in out] == [("done", True)] and not _of(ab.HELD_TYPE)
    assert drained.calls == ["isolate_vm", "verify_isolation"]        # the replay's, then its check
    [trace] = [c for c in _of(escalations.EXECUTED_TYPE) if c["resource_id"] == _vm(6)]
    assert trace["executed"]["mode"] == "action_breaker"              # JUG1's card: the replay's trace
    clock.t += 5
    graph(_signal(8))                                                 # the same incident: alone
    assert graph.conn.calls.count("isolate_vm") == 6 and not _of(ab.HELD_TYPE)
    assert ab.view(clock.t)["count"] == 5                             # the incident given back never counts


def test_an_action_of_another_incident_trips_it_again(graph, breaker, clock, watch, monkeypatch):
    """M8387: after the incident given back, another incident is held — and a new alert says it."""
    held = _tripped_with_cards(graph, clock)
    _approve(held[0], monkeypatch, watch)
    clock.t += 5
    final = graph(_signal(9, rule="sudo-privilege-escalation", ip="198.51.100.9"))
    assert final["held_by"] == "breaker"
    [card] = [c for c in _of(ab.HELD_TYPE) if c["resource_id"] == _vm(9)]
    assert card["breaker"]["rule"] == "sudo-privilege-escalation"
    assert len(_of(ab.ALERT_TYPE)) == 2
    # The same address, another rule, is another incident too: the rule and the source, both.
    assert ab.motif(_signal(1, rule="sudo-privilege-escalation"))["key"] != _m()["key"]
    assert ab.motif(_signal(1, ip="198.51.100.1"))["key"] != _m()["key"]


def test_an_ack_leaves_the_cards_to_the_human(graph, breaker, clock, watch, said):
    """Refusing (an Ack) gives nothing back: the other card stays, the pass runs nothing, the next is held."""
    held = _tripped_with_cards(graph, clock)
    escalations.resolve(held[0]["id"])
    assert ab.view(clock.t)["allowed"] == []
    assert ab.replay_pass(graph.conn, say=said.append) == []
    assert [c["id"] for c in _of(ab.HELD_TYPE)] == [held[1]["id"]]
    clock.t += 5
    assert graph(_signal(8))["held_by"] == "breaker"


def test_the_breaker_rearms_15_minutes_after_its_trip_and_trips_again_with_a_new_alert(breaker, clock, said):
    """M8388 (Jonathan, 29/11 evening: « 15 min après, plus une alerte »): re-armed 15 min after it tripped,
    whatever it held since; the burst going on, at most 5 more go alone, then it trips again — a new
    critical alert each time. The fleet is never suspended for good."""
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())                    # tripped at T0
    assert ab.view(clock.t)["rearm_at"] == ab._iso(T0 + ab.WINDOW_S)  # 15 min after the trip, said so
    clock.t += 600
    assert not breaker.admit(_vm(7), "isolate_vm", _m("other-rule")).ok        # held, 5 min before the re-arm
    clock.t = T0 + ab.WINDOW_S - 1
    assert ab.view(clock.t)["state"] == "tripped"
    clock.t = T0 + ab.WINDOW_S + 1                                   # 15 min after the trip, 5 after a hold
    assert ab.view(clock.t)["state"] == "armed"
    for i in range(5):
        clock.t += 1
        assert breaker.admit(_vm(10 + i), "isolate_vm", _m()).ok, i
    clock.t += 1
    assert not breaker.admit(_vm(20), "isolate_vm", _m()).ok
    assert [a["severity"] for a in _of(ab.ALERT_TYPE)] == ["critical", "critical"]    # the second, critical too
    assert any("re-armed" in line for line in said)


def test_a_card_approved_after_the_rearm_gives_nothing_back(breaker, clock):
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())
    clock.t += ab.WINDOW_S + 1
    card = {"escalation_type": ab.HELD_TYPE, "id": "c1", "breaker": {"motif": _m()["key"], "rule": RULE}}
    assert "re-armed" in ab.approved(card)
    assert ab.view(clock.t)["allowed"] == []


# ── an unreadable state never releases ────────────────────────────────────────────────────────────

def _five(breaker):
    for i in range(5):
        assert breaker.admit(_vm(i), "isolate_vm", _m()).ok


@pytest.mark.parametrize("text", ["{not json", json.dumps({"version": 9}), json.dumps([1, 2]),
                                  json.dumps({"version": 2, "envelopes": {"real": {"actions": [{"at": "x"}], "allowed": {}, "trip": None, "trips": 0}}, "tried": {}})])
def test_a_corrupt_state_holds_and_is_written_tripped(breaker, clock, text, said):
    """M8389: corrupt, of another shape: held, the alert said, and the file written over tripped (it
    re-arms after a window with nothing held)."""
    ab.state_path().parent.mkdir(parents=True, exist_ok=True)
    ab.state_path().write_text(text)
    v = breaker.admit(_vm(1), "isolate_vm", _m())
    assert not v.ok and "unreadable" in v.why
    assert ab.view(clock.t)["state"] == "tripped" and ab.mark_path().exists()
    assert len(_of(ab.ALERT_TYPE)) == 1
    d = {"action": "isolate_vm", "escalate": False, "confidence": 0.9}
    ab.judge(d, _signal(2))
    assert d["held_by"] == "breaker" and ab.HELD_WORDS in d["escalation_reason"]


def _written(breaker, clock) -> dict:
    """A state of the right shape: five gone, the sixth held."""
    for i in range(6):
        clock.t += 1
        breaker.admit(_vm(i), "isolate_vm", _m())
    return json.loads(ab.state_path().read_text())


@pytest.mark.parametrize("field", ["held", "at"])
def test_a_state_of_the_right_shape_with_wrong_fields_holds(breaker, clock, field, said):
    """M8450, M8451: `"held": "x"`, `"at": 1e20` — read as of another shape: held, said so; the console and
    `glorfindel status` say it unreadable, never a crash."""
    from click.testing import CliRunner

    from glorfindel.cli import cli
    state = _written(breaker, clock)
    real = state["envelopes"]["real"]
    if field == "held":
        real["trip"]["held"] = "x"
    else:
        real["trip"] = None
        real["actions"] = [{**real["actions"][0], "at": 1e20}]
    ab.state_path().write_text(json.dumps(state))
    v = breaker.admit(_vm(9), "isolate_vm", _m())
    assert not v.ok and "another shape" in v.why
    ab.state_path().write_text(json.dumps(state))
    assert ab.view(clock.t)["state"] == "unreadable" and "another shape" in ab.view(clock.t)["why"]
    r = CliRunner().invoke(cli, ["status"])
    assert r.exit_code == 0 and "unreadable" in r.output


def test_anything_unforeseen_holds_and_is_said_unreadable(breaker, clock, monkeypatch):
    """By defence: an error nobody foresaw in the judgement holds; in the view, unreadable."""
    def boom(*_a, **_k):
        raise KeyError("envelopes")
    monkeypatch.setattr(ab, "load", boom)
    v = breaker.admit(_vm(1), "isolate_vm", _m())
    assert not v.ok and "could not be judged" in v.why
    assert ab.view(clock.t)["state"] == "unreadable"


def test_an_absent_state_after_a_trip_holds(breaker, clock):
    """The file gone while its mark stays, or while a card it held is open: a trip, never a fresh count."""
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())
    ab.state_path().unlink()
    assert ab.view(clock.t)["state"] == "unreadable"
    assert not breaker.admit(_vm(7), "isolate_vm", _m()).ok
    ab.state_path().unlink()
    ab.mark_path().unlink()
    escalations.record(signal_id="s", resource_id=_vm(7), action="isolate_vm", escalation_type=ab.HELD_TYPE,
                       reason="held", breaker={"motif": _m()["key"]})
    assert ab.view(clock.t)["state"] == "unreadable"
    assert not breaker.admit(_vm(8), "isolate_vm", _m()).ok


def test_a_full_disk_holds_and_alerts_once(breaker, clock, monkeypatch, said):
    """The count cannot be written: nothing goes alone (an admission never unwritten), one alert."""
    from glorfindel.response import state_files
    real = state_files._atomic_write_text

    def full(path, *a, **k):
        if Path(path).name.startswith("action_breaker"):
            raise OSError(28, "No space left on device")
        return real(path, *a, **k)
    monkeypatch.setattr(state_files, "_atomic_write_text", full)
    for i in range(3):
        v = breaker.admit(_vm(i), "isolate_vm", _m())
        assert not v.ok and "cannot be written" in v.why
    assert len(_of(ab.ALERT_TYPE)) == 1


def test_a_lock_that_never_comes_holds(breaker, clock, monkeypatch):
    import contextlib

    @contextlib.contextmanager
    def busy():
        raise TimeoutError("action_breaker.lock busy (another process is writing)")
        yield
    monkeypatch.setattr(ab, "_lock", busy)
    v = breaker.admit(_vm(1), "isolate_vm", _m())
    assert not v.ok and "does not come" in v.why


_WORKER = textwrap.dedent("""
    import json, sys
    from pathlib import Path
    from glorfindel import actions, action_breaker as ab, escalations
    home, i, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    actions._ISOLATION_STATE_DIR = home / "isolation"
    escalations._STORE = home / "escalations.jsonl"
    v = ab.Breaker(say=lambda _l: None, dry_run=True).admit(f"/x/virtualMachines/vm-{i}", "isolate_vm",
                                                            {"key": "r||real", "rule": "r", "origin": "", "source": "real"})
    with out.open("a") as fh:
        fh.write(json.dumps(v.ok) + "\\n")
""")


@pytest.mark.skipif(sys.platform == "win32", reason="flock: POSIX only")
def test_two_processes_never_take_the_fifth_place_twice(tmp_path):
    """The watch and the console are two processes: eight admissions at once, five go — never six."""
    out = tmp_path / "out.txt"
    env = {**os.environ, "PYTHONPATH": str(ROOT), "HOME": str(tmp_path)}
    procs = [subprocess.Popen([sys.executable, "-c", _WORKER, str(tmp_path / "home"), str(i), str(out)], env=env)
             for i in range(8)]
    for p in procs:
        assert p.wait(timeout=60) == 0
    oks = [json.loads(line) for line in out.read_text().split()]
    assert len(oks) == 8 and oks.count(True) == 5


# ── the state, said everywhere ─────────────────────────────────────────────────────────────────────

def test_the_api_and_the_page_say_it(breaker, clock):
    """/api/state carries the breaker's view; the page writes it through _attr, armed or tripped."""
    from .console_client import console
    clock.t = __import__("time").time()
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())
    state = console().get("/api/state").json()
    assert state["breaker"]["state"] == "tripped" and state["breaker"]["held"] == 1
    # GRD1 (#1364): said in the section Guardrails (guardrails.js), its two counts each a line — no band any more.
    js, gr = JS.read_text(), (JS.parent / "guardrails.js").read_text()
    line = gr[gr.index("function _grBreaker("):gr.index("function _grBudget(")]
    assert "_attr(b.why || '?')" in line and "_attr((a && a.rule) || '?')" in line and "'⛔ TRIPPED'" in line
    assert "_grBreaker('real', env.real, n), _grBreaker('exercise', env.exercise, n)" in gr
    assert "  const g = _grSection(_state || {});" in js and "_breakerBand" not in js


def test_glorfindel_status_says_it(breaker, clock):
    from click.testing import CliRunner

    from glorfindel.cli import cli
    clock.t = __import__("time").time()
    r = CliRunner().invoke(cli, ["status"])
    assert r.exit_code == 0 and "armed" in r.output
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())
    r = CliRunner().invoke(cli, ["status"])
    assert r.exit_code == 0 and "TRIPPED" in r.output and "approve" in r.output.lower()
    r = CliRunner().invoke(cli, ["status", "--json"])
    assert json.loads(r.output)["state"] == "tripped"


def test_the_watch_installs_it_and_says_it_at_its_start():
    from rich.console import Console

    from glorfindel.watch.dispatch import Dispatcher
    con = Console(record=True, width=200)
    d = Dispatcher(con, __import__("threading").Lock(), MagicMock(), dry_run=True,
                   show_signal=lambda *_a: None, show_decision=lambda *_a: None)
    assert ab._INSTALLED is d.breaker and d.breaker.dry_run is True
    text = con.export_text()
    assert "action breaker of the real: armed" in text and "action breaker of the exercises: armed" in text


def test_what_the_model_sees_does_not_change():
    """The prompt and the decision tool identical to the byte (test_identity_plan's sha256)."""
    from .test_identity_plan import PROMPT_SHA256, TOOL_SHA256
    assert hashlib.sha256(agent._SYSTEM_PROMPT.encode()).hexdigest() == PROMPT_SHA256
    assert hashlib.sha256(json.dumps(agent._DECISION_TOOL, sort_keys=True).encode()).hexdigest() == TOOL_SHA256


# ── two counts (Jonathan, 29/11 evening): the real, and the exercises ───────────────────────────────

def _ex(rule: str = RULE, ip: str = ATTACKER) -> dict:
    m = _m(rule, ip)
    return {**m, "source": "exercise", "envelope": "exercise", "key": f"{m['rule']}|{m['origin']}|exercise"}


def test_a_burst_of_exercises_never_holds_a_real_action(breaker, clock, graph, monkeypatch):
    """M8445: six exercises trip the exercises alone; through decide, a real isolation still goes alone —
    and the real's five never use the exercises' margin."""
    for i in range(6):
        clock.t += 1
        v = breaker.admit(_vm(i), "isolate_vm", _ex())
    assert not v.ok and v.envelope == "exercise"
    view = ab.view(clock.t)
    assert view["envelopes"]["exercise"]["state"] == "tripped" and view["envelopes"]["real"]["state"] == "armed"
    final = graph(_signal(9))                                         # a real detection: alone
    assert final["held_by"] != "breaker" and "isolate_vm" in graph.conn.calls
    for i in range(4):
        assert breaker.admit(_vm(10 + i), "isolate_vm", _m()).ok      # the real's own five
    assert not breaker.admit(_vm(20), "isolate_vm", _m()).ok
    [alert_ex, alert_real] = sorted(_of(ab.ALERT_TYPE), key=lambda c: c["source"])
    assert alert_ex["source"] == "exercise" and "the real keeps its own count" in alert_ex["reason"]
    assert alert_real["source"] == "real"


def test_an_exercise_detection_draws_on_the_exercises_count(breaker, clock, monkeypatch):
    """The envelope by the source of the event (B2): a window of an injector on a VM of the bench, the
    exercises'."""
    monkeypatch.setattr(agent, "_cycle_source", lambda s: ("exercise", "run-1"))
    monkeypatch.setattr(model_budget, "_default_zone", lambda rid: "bench")      # DJA1b: the zone believed
    for i in range(5):
        breaker.admit(_vm(i), "isolate_vm", ab.motif(_signal(i)))
    out = _decide(_signal(6))
    assert out["held_by"] == "breaker" and out["breaker"]["source"] == "exercise"
    assert ab.view(clock.t)["envelopes"]["real"]["count"] == 0


def test_a_source_unknown_counts_to_the_real(breaker, clock, monkeypatch):
    """M8444: nothing read of the source (`unknown`): the real's count — the safe side."""
    monkeypatch.setattr(agent, "_cycle_source", lambda s: ("unknown", ""))
    unknown = ab.motif(_signal(1))
    assert ab.envelope_of(unknown) == "real"
    for i in range(5):
        assert breaker.admit(_vm(i), "isolate_vm", unknown).ok
    assert not breaker.admit(_vm(7), "isolate_vm", _m()).ok          # a real one, held: the same count
    assert ab.view(clock.t)["envelopes"]["exercise"]["count"] == 0


# ── the replay: its guards, once, verified, said ───────────────────────────────────────────────────

class Drained:
    """Azure in place for the replay: an isolation that drains, a block, their checks — each call kept."""
    read_only, dry_run = False, False

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.fail = fail

    def isolate_vm(self, rid):
        self.calls.append("isolate_vm")
        if self.fail:
            raise ConnectionError("management.azure.com unreachable (DJA1 test)")
        return {"status": "isolated", "drain": {"status": "drained"}}

    def block_suspicious_ip(self, ip, rid, *a, **k):
        self.calls.append("block_suspicious_ip")
        return {"status": "blocked", "ip": ip}

    def verify_isolation(self, rid):
        self.calls.append("verify_isolation")
        return {"verified": True, "method": "nsg_check"}

    def verify_block_ip(self, ip, rid):
        self.calls.append("verify_block_ip")
        return {"verified": True}


def _given_back(breaker) -> None:
    """Tripped, then its incident given back by a human (the approval's funnel)."""
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())
    trip = ab.load()["envelopes"]["real"]["trip"]["id"]                # DJA1b: a card bound to its trip
    assert ab.approved({"escalation_type": ab.HELD_TYPE, "id": "c0", "breaker": {**_m(), "motif": _m()["key"],
                                                                                 "trip": trip}}).startswith(GIVEN)


def _held_card(i: int, action: str = "isolate_vm", proof: str = "not_required", **params) -> dict:
    """A card the breaker held — its proof standing (`not_required`: a disk's write rate) unless `proof` says."""
    escalations.record(signal_id=f"s-{i}", resource_id=_vm(i), action=action, escalation_type=ab.HELD_TYPE,
                       reason="held", rule_name=RULE, action_params=params or None,
                       breaker={**_m(), "motif": _m()["key"]},
                       corroboration={"status": proof, "required": proof != "not_required"} if proof else None)
    return next(c for c in _of(ab.HELD_TYPE) if c["resource_id"] == _vm(i))


def _aged(card_id: str, hours: float) -> None:
    from datetime import datetime, timedelta, timezone
    old = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    lines = []
    for line in escalations._STORE.read_text().splitlines():
        e = json.loads(line)
        if e["id"] == card_id:
            e.update(timestamp=old, first_seen=old, last_seen=old)
        lines.append(json.dumps(e))
    escalations._STORE.write_text("\n".join(lines) + "\n")


@pytest.mark.parametrize("guard", ["older_than_2h", "restored_since", "out_of_perimeter", "no_address",
                                   "address_protected", "action_not_counted"])
def test_each_guard_of_the_replay_refuses_and_calls_nothing(breaker, clock, monkeypatch, said, guard):
    """M8448: each guard of the approval refuses the replay of a held card — no call to the connector, the
    card left to the human, said."""
    _given_back(breaker)
    if guard == "no_address":
        card = _held_card(7, "block_suspicious_ip")
    elif guard == "address_protected":
        card = _held_card(7, "block_suspicious_ip", ip="10.0.0.5")
    elif guard == "action_not_counted":
        card = _held_card(7, "snapshot")
    else:
        card = _held_card(7)
    if guard == "older_than_2h":
        _aged(card["id"], 3)
    elif guard == "restored_since":
        from datetime import datetime, timezone

        from glorfindel import jobs
        when = datetime.now(timezone.utc).isoformat()
        monkeypatch.setattr(jobs, "restore_record", lambda _rid: json.dumps({"last_restore_at": when}))
    elif guard == "out_of_perimeter":
        from glorfindel import approval
        monkeypatch.setattr(approval, "in_perimeter", lambda _rid: False)
    conn = Drained()
    [out] = ab.replay_pass(conn, say=said.append)
    assert out["outcome"] == "refused" and conn.calls == []
    assert [c["id"] for c in _of(ab.HELD_TYPE)] == [card["id"]]
    assert any("left to the human" in line for line in said)


def test_a_card_refused_is_tried_once_even_after_a_restart(breaker, clock, monkeypatch, said):
    """M8447, M8449: a card refused is tried once — the next pass leaves it, and so does a watch restarted
    (its try written on disk, never in memory alone)."""
    _given_back(breaker)
    card = _held_card(7)
    _aged(card["id"], 3)
    assert [o["outcome"] for o in ab.replay_pass(Drained(), say=said.append)] == ["refused"]
    assert ab.replay_pass(Drained(), say=said.append) == []
    monkeypatch.setattr(ab, "_TRIED", {})                             # the watch restarted
    assert ab.replay_pass(Drained(), say=said.append) == []
    assert sum("left to the human" in line for line in said) == 1


def test_a_card_that_cannot_be_settled_is_verified_all_the_same(breaker, clock, monkeypatch, said):
    """M8446 (SEC-B, as queue_watch._settle): the store cannot be rewritten — the action is done, said, the
    card stays open, and the check runs all the same."""
    _given_back(breaker)
    _held_card(7)

    def full(*_a, **_k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(escalations, "resolve", full)
    conn = Drained()
    [out] = ab.replay_pass(conn, say=said.append)
    assert out["outcome"] == "done" and out["verified"] is True
    assert conn.calls == ["isolate_vm", "verify_isolation"]
    assert any("the card stays open" in line for line in said)


def test_a_failed_replay_stays_to_the_human(breaker, clock, said):
    _given_back(breaker)
    card = _held_card(7)
    [out] = ab.replay_pass(Drained(fail=True), say=said.append)
    assert out["outcome"] == "failed" and [c["id"] for c in _of(ab.HELD_TYPE)] == [card["id"]]


@pytest.mark.parametrize("proof", ["uncorroborated", "pending", "unknown", None])
def test_a_card_whose_proof_does_not_stand_is_never_replayed(breaker, clock, said, proof):
    """Constat 5 (M8948): a held card given back runs only when its proof stands (`corroborated`,
    `not_required`); a source that said no, a proof still awaited or unread, no verdict: left to the human."""
    _given_back(breaker)
    card = _held_card(7, proof=proof)
    conn = Drained()
    [out] = ab.replay_pass(conn, say=said.append)
    assert out["outcome"] == "refused" and ("its proof does not stand" in out["why"] or "Not corroborated" in out["why"])
    assert [c["id"] for c in _of(ab.HELD_TYPE)] == [card["id"]]


@pytest.mark.parametrize("status,source,ip,ran", [
    ("not_required", "none", ATTACKER, False),               # a table a VM cannot write: no proof of the address
    ("corroborated", "audit", ATTACKER, False),              # a proof, not by the flows
    ("corroborated", "flow_blobs", "198.51.100.99", False),  # the flows of another address
    ("corroborated", "flow_blobs", ATTACKER, True),
])
def test_a_block_given_back_runs_on_its_flows_alone(breaker, clock, said, status, source, ip, ran):
    """ISO9 (R-B05, M291): a held block given back runs alone only when its flows prove its very address — the same
    question as the guard of `decide` (`corroboration.passes`); else left to the human, said."""
    _given_back(breaker)
    escalations.record(signal_id="s-7", resource_id=_vm(7), action="block_suspicious_ip", escalation_type=ab.HELD_TYPE,
                       reason="held", rule_name=RULE, action_params={"ip": ATTACKER},
                       breaker={**_m(), "motif": _m()["key"]},
                       corroboration={"status": status, "required": status != "not_required", "source": source,
                                      "ip": ip, "resource_id": _vm(7)})
    conn = Drained()
    [out] = ab.replay_pass(conn, say=said.append)
    if ran:
        assert out["outcome"] == "done" and conn.calls[0] == "block_suspicious_ip"
    else:
        assert out["outcome"] == "refused" and conn.calls == []
        assert "its proof does not stand" in out["why"] and source in out["why"]


def test_a_floor_card_carrying_the_field_gives_nothing_back(breaker, clock):
    """B3a's card may carry the breaker's field (the floor turned a held block into its proposal): approving
    it gives nothing back."""
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())
    floor = {"escalation_type": "floor_proposal", "id": "f1", "breaker": {**_m(), "motif": _m()["key"]}}
    assert ab.approved(floor) == ""
    assert ab.view(clock.t)["allowed"] == []


def test_an_admitted_action_that_fails_at_azure_says_its_place_is_spent(breaker, clock, monkeypatch):
    """The admission takes its place at once: an isolation that then fails at Azure keeps it spent — its
    card says so."""
    from glorfindel import jobs

    from .test_dependency_failures import LogAnalytics, Recorder, _agent
    monkeypatch.setattr(agent, "_backup_vault_target", lambda: ("rsv-dja1", "rg"))
    monkeypatch.setattr(jobs, "record_snapshot_job", lambda *a, **kw: None)
    conn = Recorder(outage=True)
    agent_ = _agent(conn, autonomy=AutonomyConfig(default="non_disruptive"))
    with patch("litellm.completion", return_value=_llm()), \
            patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
        final = agent_.respond(corroborated.proven(_signal(1)))      # SEC-A3b: its proof stands
    assert final["outcome"]["escalation_type"] == "action_failed"
    assert "took its place in the action breaker's count" in final["escalation_reason"]
    assert ab.view(clock.t)["count"] == 1


# ── DJA1b (#1386; Jonathan, 30/11): the sentinel of production counts to the real ───────────────────

def _exercise_on(monkeypatch, zone) -> None:
    """A window of an injector covers the VMs (B2), and the watch reads `zone` for them — or cannot."""
    monkeypatch.setattr(agent, "_cycle_source", lambda s: ("exercise", "run-1"))

    def read_zone(rid):
        if zone == "raises":
            raise PermissionError("tags unreadable (DJA1b test)")
        return zone
    monkeypatch.setattr(model_budget, "_default_zone", read_zone)


@pytest.mark.parametrize("zone, count", [("production", "real"), ("Production", "real"), ("", "real"),
                                         ("raises", "real"), ("bench", "exercise"), ("twin", "exercise")])
def test_an_exercise_on_the_production_sentinel_counts_to_the_real(breaker, clock, monkeypatch, zone, count):
    """M8848, M8849: the model's budget's rule (PRT2), never another — an exercise on a VM of the zone
    `production` (the sentinel), a zone unread or unreadable, counts to the real; on the bench or the twin,
    to the exercises. Through `decide`, the sixth held in that count, its card saying so."""
    _exercise_on(monkeypatch, zone)
    for i in range(5):
        clock.t += 1
        v = breaker.admit(_vm(i), "isolate_vm", ab.motif(_signal(i)))
        assert v.ok and v.envelope == count, (zone, i)
    other = "exercise" if count == "real" else "real"
    view = ab.view(clock.t)
    assert view["envelopes"][count]["count"] == 5 and view["envelopes"][other]["count"] == 0
    clock.t += 1
    out = _decide(_signal(6))
    assert out["held_by"] == "breaker" and out["breaker"]["source"] == "exercise"
    assert out["breaker"]["envelope"] == count and ab.view(clock.t)["envelopes"][count]["state"] == "tripped"
    if count == "real":
        assert "an exercise counted to the real" in out["escalation_reason"]
        assert ab.view(clock.t)["envelopes"]["exercise"]["state"] == "armed"


def test_the_sentinel_holds_the_real_and_its_card_gives_back_in_the_real(breaker, clock, monkeypatch):
    """A burst of exercises on the sentinel holds a real action (the same count); approving one of its cards
    gives its incident back in the real's count, where it was held — never in the exercises'."""
    _exercise_on(monkeypatch, "production")
    for i in range(5):
        assert breaker.admit(_vm(i), "isolate_vm", ab.motif(_signal(i))).ok
    monkeypatch.setattr(agent, "_cycle_source", lambda s: ("real", ""))
    assert not breaker.admit(_vm(7), "isolate_vm", ab.motif(_signal(7, rule="sudo-privilege-escalation"))).ok
    _exercise_on(monkeypatch, "production")
    out = _decide(_signal(8))
    card = {"escalation_type": ab.HELD_TYPE, "id": "c8", "breaker": out["breaker"]}
    assert ab.approved(card).startswith(GIVEN)
    view = ab.view(clock.t)
    assert view["envelopes"]["real"]["allowed"] == [{"rule": RULE, "origin": ATTACKER, "source": "exercise"}]
    assert view["envelopes"]["exercise"]["allowed"] == []


def test_the_rule_of_the_model_budget_unreadable_counts_to_the_real(breaker, clock, monkeypatch):
    """M8850: the zone's rule itself unreadable (anything unforeseen): the real, the safe side."""
    _exercise_on(monkeypatch, "bench")
    assert ab.motif(_signal(1))["envelope"] == "exercise"

    def broken(*_a, **_k):
        raise RuntimeError("the budget's rule broken (DJA1b test)")
    monkeypatch.setattr(model_budget, "envelope_of", broken)
    assert ab.motif(_signal(1))["envelope"] == "real" and ab.envelope_of(ab.motif(_signal(1))) == "real"


def test_an_envelope_never_moves_an_incident_to_the_exercises():
    """`envelope` only moves an incident to the real: a field « exercise » on a real source is the real."""
    assert ab.envelope_of({"source": "real", "envelope": "exercise"}) == "real"
    assert ab.envelope_of({"source": "exercise", "envelope": "real"}) == "real"
    assert ab.envelope_of({"source": "exercise"}) == "exercise"          # a card of before DJA1b: its source


# ── a card bound to its trip ───────────────────────────────────────────────────────────────────────

def _trip_id(env: str = "real") -> str:
    return ab.load()["envelopes"][env]["trip"]["id"]


def test_a_card_of_an_earlier_trip_approved_gives_nothing_back_to_the_next(graph, breaker, clock, watch, said,
                                                                         monkeypatch):
    """M8851, M8853: a card held under a trip, approved once the breaker re-armed and tripped again, runs its
    own action but gives nothing back to the new trip — said in the approval's answer; its other card held
    under the first trip does not go: judged again under the current trip, it goes only once a card of that
    trip gives the incident back."""
    old = _tripped_with_cards(graph, clock)                           # trip 1: vm-05, vm-06 held
    first = _trip_id()
    assert {c["breaker"]["trip"] for c in old} == {first}
    clock.t += ab.WINDOW_S + 1                                         # re-armed …
    for i in range(10, 16):                                            # … five alone, then trip 2
        clock.t += 5
        graph(_signal(i))
    [new] = [c for c in _of(ab.HELD_TYPE) if c["resource_id"] == _vm(15)]
    assert new["breaker"]["trip"] != first and new["breaker"]["trip"] == _trip_id()
    r = _approve(old[0], monkeypatch, watch)                                  # the console's click on trip 1's card
    assert "earlier trip" in r["verification"]["breaker"] and "not given back" in r["verification"]["breaker"]
    assert ab.view(clock.t)["allowed"] == []
    assert ab.replay_pass(Drained(), say=said.append) == []           # vm-06's card stays a card
    assert old[1]["id"] in {c["id"] for c in _of(ab.HELD_TYPE)}
    clock.t += 5
    assert graph(_signal(20))["held_by"] == "breaker"                 # the incident still held
    r = _approve(new, monkeypatch, watch)                                     # a card of the current trip
    assert r["verification"]["breaker"].startswith(GIVEN)
    out = ab.replay_pass(Drained(), say=said.append)                   # judged under trip 2: they go now
    assert old[1]["id"] in {o["card"] for o in out if o["outcome"] == "done"}


def test_a_card_of_a_trip_acknowledged_then_tripped_again_gives_nothing_back(breaker, clock):
    """M8851: tripped again by another incident (a new trip, a new alert), a card of the first trip of that
    other incident gives nothing back — its incident waits for a card of the current trip."""
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())                     # trip 1, incident A held
    first = _trip_id()
    b = _m("sudo-privilege-escalation", "198.51.100.9")
    breaker.admit(_vm(6), "isolate_vm", b)                            # incident B held under trip 1
    card_a = {"escalation_type": ab.HELD_TYPE, "id": "a", "breaker": {**_m(), "motif": _m()["key"], "trip": first}}
    card_b = {"escalation_type": ab.HELD_TYPE, "id": "b", "breaker": {**b, "motif": b["key"], "trip": first}}
    assert ab.approved(card_a).startswith(GIVEN)                      # A given back, trip 1 acknowledged
    clock.t += 5
    assert not breaker.admit(_vm(7), "isolate_vm", b).ok              # B again: trip 2
    assert _trip_id() != first and len(_of(ab.ALERT_TYPE)) == 2
    said_b = ab.approved(card_b)
    assert "earlier trip" in said_b and not said_b.startswith(GIVEN)
    assert ab.view(clock.t)["allowed"] == [{"rule": RULE, "origin": ATTACKER, "source": "real"}]
    assert ab.approved(card_a).startswith(GIVEN)                      # already given back: nothing changes


def test_a_card_naming_no_trip_gives_nothing_back(breaker, clock):
    """M8852: a card that names no trip (written by another hand) gives nothing back: the safe side."""
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _m())
    card = {"escalation_type": ab.HELD_TYPE, "id": "c1", "breaker": {**_m(), "motif": _m()["key"]}}
    assert "none named" in ab.approved(card)
    assert ab.view(clock.t)["allowed"] == []


def test_a_key_given_back_in_one_count_never_replays_a_card_of_the_other(breaker, clock, said):
    """M8858: an incident given back in the exercises' count never runs a card of the same incident the real
    held (an exercise on the sentinel): each count gives back its own."""
    for i in range(6):
        breaker.admit(_vm(i), "isolate_vm", _ex())                    # the exercises tripped
    ex = _trip_id("exercise")
    assert ab.approved({"escalation_type": ab.HELD_TYPE, "id": "e0",
                        "breaker": {**_ex(), "motif": _ex()["key"], "trip": ex}}).startswith(GIVEN)
    escalations.record(signal_id="s-9", resource_id=_vm(9), action="isolate_vm", escalation_type=ab.HELD_TYPE,
                       reason="held", rule_name=RULE,
                       breaker={**_ex(), "envelope": "real", "motif": _ex()["key"], "trip": "real-1-1"})
    assert ab.replay_pass(Drained(), say=said.append) == []


# ── the two alerts say their perimeter ─────────────────────────────────────────────────────────────

def test_the_two_alerts_say_their_perimeter(breaker, clock):
    """M8854, M8855: the alert of the exercises says « the exercises », never « the whole fleet »; the real's,
    « the whole fleet » — in the card's label, Discord's title and fields, the webhook, the page."""
    from glorfindel import bot

    from tests.unit import js_engine
    for i in range(6):
        clock.t += 1
        breaker.admit(_vm(i), "isolate_vm", _ex())
        breaker.admit(_vm(10 + i), "isolate_vm", _m())
    alerts = {a["source"]: a for a in _of(ab.ALERT_TYPE)}
    assert set(alerts) == {"real", "exercise"}
    for src, words, never in (("exercise", "the exercises", "whole fleet"), ("real", "the whole fleet", "exercises")):
        a = alerts[src]
        label = escalations.escalation_label(a)
        assert words in label and never not in label, label
        assert words in bot._embed_title(a) and never not in bot._embed_title(a)
        fields = {n: v for n, v, _ in bot._embed_body(a)[1]}
        assert words in fields["Context"] and never not in fields["Context"]
        assert words in escalations.card_payload(a)["text"]
    said = js_engine.take(JS.read_text(), "_BREAKER_EXERCISES_SAID", "_escSaid")
    out = json.loads(js_engine.run(
        "const _DETECTION_ONLY = new Set(); const _ESC_TITLES = {}; const _ruleTitle = () => '';\n"
        "const escLabel = t => ({action_breaker_tripped: 'action breaker tripped (the disruptive autonomy suspended "
        "on the whole fleet)'})[t] || t;\n" + said
        + "\nemit(JSON.stringify([_escSaid({escalation_type: 'action_breaker_tripped', source: 'exercise'}),"
        " _escSaid({escalation_type: 'action_breaker_tripped', source: 'real'})]));"))
    assert "the exercises" in out[0] and "whole fleet" not in out[0] and "whole fleet" in out[1]


# ── an unreadable state, said ──────────────────────────────────────────────────────────────────────

def test_an_unreadable_state_says_a_new_approval_is_needed_and_nothing_resumes(breaker, clock, said):
    """M8856, M8857: the state read unreadable is written over — the incidents given back and the cards tried
    forgotten: the alert and every card held under that trip say it; nothing resumes alone, the cards of
    before give nothing back, a card of the new trip does."""
    _given_back(breaker)
    card = _held_card(7)                                              # its incident given back, to replay
    ab.state_path().write_text("{not json")
    clock.t += 5
    d = {"action": "isolate_vm", "escalate": False, "confidence": 0.9}
    ab.judge(d, _signal(8))
    assert ab.UNREADABLE_WORDS in d["escalation_reason"]
    [alert] = [a for a in _of(ab.ALERT_TYPE) if ab.UNREADABLE_WORDS in a["reason"]]
    assert alert["source"] == "real" and "nothing resumes without a human's approval" in alert["reason"]
    clock.t += 5
    d2 = {"action": "isolate_vm", "escalate": False, "confidence": 0.9}
    ab.judge(d2, _signal(9))                                          # the next card of that trip says it too
    assert ab.UNREADABLE_WORDS in d2["escalation_reason"] and "0 isolations" not in d2["escalation_reason"]
    assert ab.replay_pass(Drained(), say=said.append) == []            # nothing resumes alone
    assert [c["id"] for c in _of(ab.HELD_TYPE)] == [card["id"]]
    assert "earlier trip" in ab.approved({**card, "breaker": {**card["breaker"], "trip": "real-1-1"}})
    now = _trip_id()
    assert now.endswith("-u")
    assert ab.approved({"escalation_type": ab.HELD_TYPE, "id": "n1",
                        "breaker": {**_m(), "motif": _m()["key"], "trip": now}}).startswith(GIVEN)
    [out] = ab.replay_pass(Drained(), say=said.append)                 # a new approval: it resumes
    assert out["card"] == card["id"] and out["outcome"] == "done"


def test_to_judge_and_the_page_file_a_sentinel_card_with_the_real(breaker, clock):
    """M8859: TO JUDGE files a card the real held for an exercise on the sentinel with the real's cards
    (`breaker_envelope`), not with the exercises'."""
    from tests.unit import js_engine
    escalations.record(signal_id="s-1", resource_id=_vm(1), action="isolate_vm", escalation_type=ab.HELD_TYPE,
                       reason="held", rule_name=RULE, source="exercise",
                       breaker={**_ex(), "envelope": "real", "motif": _ex()["key"], "trip": "real-1-1"})
    [card] = [c for c in escalations.to_judge() if c["escalation_type"] == ab.HELD_TYPE]
    assert card["exercise"] is True and card["breaker_envelope"] == "real"
    shown = js_engine.take(JS.read_text(), "_judgeShown")
    held = [{"id": "s", "escalation_type": "action_breaker", "exercise": True, "breaker_envelope": "real"},
            {"id": "e", "escalation_type": "action_breaker", "exercise": True, "breaker_envelope": "exercise"}]
    run = lambda env: json.loads(js_engine.run(f"let _toJudge = {json.dumps(held)}; let _judgeHeld = '{env}';\n"  # noqa: E731
                                               + shown + "\nemit(JSON.stringify(_judgeShown().map(c => c.id)));"))
    assert (run("real"), run("exercise")) == (["s"], ["e"])


def test_a_card_held_again_under_the_next_trip_names_it_and_gives_back(graph, breaker, clock, watch):
    """M8872 (DJA1b, review): the same incident held again on the same VM after the re-arm folds into its card,
    which then names the trip open now — approved, it gives its incident back, never « an earlier trip »."""
    _tripped_with_cards(graph, clock)                                 # trip 1: vm-05, vm-06 held
    [card] = [c for c in _of(ab.HELD_TYPE) if c["resource_id"] == _vm(5)]
    first = card["breaker"]["trip"]
    clock.t += ab.WINDOW_S + 1                                         # re-armed …
    for i in range(10, 15):                                            # … five alone
        clock.t += 5
        graph(_signal(i))
    clock.t += 5
    again = {**_signal(5), "signal_id": _signal(5)["signal_id"] + "-again"}
    assert graph(again)["held_by"] == "breaker"                       # trip 2, the same VM and incident
    [folded] = [c for c in _of(ab.HELD_TYPE) if c["resource_id"] == _vm(5)]
    assert folded["id"] == card["id"] and folded["occurrences"] == 2
    assert folded["breaker"]["trip"] == _trip_id() != first
    assert ab.approved(folded).startswith(GIVEN)


def test_an_unreadable_state_read_by_an_exercise_alerts_the_whole_fleet(breaker, clock):
    """M8873, M8874 (DJA1b, review): both counts held tripped — the alert is the whole fleet's, even when an
    exercise's action read the state: never titled « the exercises »."""
    ab.state_path().parent.mkdir(parents=True, exist_ok=True)
    ab.state_path().write_text("{not json")
    v = breaker.admit(_vm(1), "isolate_vm", _ex())
    assert not v.ok and v.envelope == "exercise"
    [alert] = _of(ab.ALERT_TYPE)
    label = escalations.escalation_label(alert)
    assert alert["source"] == "real" and "whole fleet" in label and "the exercises" not in label
    assert "Action breaker of the real and the exercises tripped" in alert["reason"]
    assert "the exercises keep their own count" not in alert["reason"]
    assert ab.UNREADABLE_WORDS in alert["reason"]
