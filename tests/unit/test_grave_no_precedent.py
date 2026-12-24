"""PCG1 (#2201, decision of Jonathan of 24/12): on a grave technique, the model is shown no past case.

`load_context` alone fills the state's `past_cycles`; every reader takes them from there: the decision's message, its
draws, the model asked after a refusal (RFS1), the message of a cycle with an enquiry (ENQ5b), a rule's proposal
(`author_rule`). For a technique of `GRAVE_TTPS`, a sub-technique included, it gives none and does not ask the memory.

Each path runs through the real graph on a real memory — by distance and by keys — full of judged cycles of the
signal's own VM, rule and technique, and what is read is what the model receives. The same path on a technique that is
not grave shows those cycles: the test would see one.

No Azure call, no model call. Mutants M10113–M10117 (scripts/mutants/PCG1.py) are measured here.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from eregion_core import llm_call, models
from glorfindel import agent, escalations, memory
from glorfindel.config import AutonomyConfig
from glorfindel.decision_queue import GRAVE_TTPS
from glorfindel.enquiry import interrupteur, production
from glorfindel.incidents import IncidentRegistry
from glorfindel.memory import CycleMemory
from tests.unit import corroborated
from tests.unit.memory_both import MODES, at_path, metas
from tests.unit.test_agent_nodes import _ours
from tests.unit.test_decision_refused import _anthropic, _decision, _refusal
from tests.unit.test_dependency_failures import LogAnalytics, Recorder
from tests.unit.test_enquiry_production import ATTAQUE, LATER, VAULT, VM, Lecteur, Modele
from tests.unit.test_memory_keys import FROZEN_SHA256, SIGNAL, _frozen_memory, _message

pytestmark = pytest.mark.usefixtures("rules_without_ceiling")

FIRST = "anthropic/claude-sonnet-5-5"
FIRST_DECISION = "*Aucun cycle passé disponible — première décision.*"
SECTION = "## Cycles passés similaires"
MARK = "PRECEDENT-PCG1"                 # in the text of every stored cycle: found in a message, a past case was shown
SPARED = "T1110.001"                    # not grave
# The message of a technique that is not grave, by keys — measured on the branch of ORD1 (d50960dd7), before PCG1; by
# distance, test_memory_keys.py's own (FROZEN_SHA256).
KEYS_SHA256 = "d76b89e6d4a4e73ca2ec0a22779b7c06b2b822b1fe3c2554a30b40255061fa7f"


@pytest.fixture(autouse=True)
def hermetic(tmp_path, monkeypatch):
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_LLM_BASE_URL",
                "GLORFINDEL_CONFIDENCE_THRESHOLD", "GLORFINDEL_LLM_TIMEOUT_S", "GLORFINDEL_READ_ONLY",
                "GLORFINDEL_DECISION_DRAWS", interrupteur.SWITCH):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(llm_call, "_AUTO_TOOL_CHOICE", set())
    monkeypatch.setattr(llm_call, "_NO_TEMPERATURE", set())
    monkeypatch.setattr(escalations, "notify_action", lambda **kw: None)
    monkeypatch.setattr(agent, "_backup_vault_target", lambda: ("rsv-pcg1", "rg"))
    from glorfindel import jobs
    from glorfindel.actions import AzureConnector
    monkeypatch.setattr(jobs, "record_snapshot_job", lambda *a, **kw: None)

    def no_azure(self):
        raise RuntimeError("no Azure client in tests (PCG1)")
    monkeypatch.setattr(AzureConnector, "_ensure_clients", no_azure)


@pytest.fixture(params=MODES)
def watch(request, tmp_path, monkeypatch):
    """The production agent on a real memory, in both positions of its switch: `watch.agent`, the requests made to
    the model (`watch.calls`) and the questions put to the memory (`watch.asked`)."""
    monkeypatch.setenv(memory.SWITCH, request.param)
    made = agent.GlorfindelAgent(
        connector=Recorder(), memory_path=str(at_path(tmp_path, request.param)), incidents_path="incidents.jsonl",
        model=FIRST, dry_run=False, autonomy=AutonomyConfig(default="non_disruptive"),
        readiness_gate=lambda vm, rid, configured: (configured, {}))
    assert made.memory.mode == request.param
    w = SimpleNamespace(agent=made, calls=[], asked=[], mode=request.param)
    real = made.memory.retrieve_similar

    def retrieve_similar(signal, n=3):
        w.asked.append(signal.get("ttp"))
        return real(signal, n=n)
    monkeypatch.setattr(made.memory, "retrieve_similar", retrieve_similar)
    return w


def _rule(ttp: str) -> str:
    return "ssh-brute-force" if ttp == SPARED else "ransomware-disk-write"


def _signal(ttp: str, event: str = "detection", **raw) -> dict:
    return {"signal_id": f"now-{event}", "event": event, "ttp": ttp, "severity": "critical", "resource_id": VM,
            "resource_type": "vm", "timestamp": "2026-11-10T02:34:10+00:00",
            "context": {"rule_name": _rule(ttp), "attribution": "asset", "run_id": "watch-now",
                        "workspace_id": "ws-test"},
            "raw_signal": {"first_result_row": {"Computer": "vm-linux-01", "_ResourceId": VM, "MaxWrite": 147000000},
                           **raw}}


def _fill(mem, ttp: str) -> None:
    """Judged cycles of the signal's rule and technique, on its VM and on two others: contained, closed, contained —
    each judged right by the operator on its card."""
    for i, (action, vm) in enumerate((("isolate_vm", VM), ("no_action", f"{VM}-b"), ("isolate_vm", f"{VM}-c"))):
        sid = f"past-{i}"
        mem.store({"signal_id": sid, "run_id": f"run-{i}", "ttp": ttp, "severity": "critical", "resource_type": "vm",
                   "event": "detection", "reasoning": f"{MARK} {i}", "action": action, "outcome": "ok",
                   "source": "real", "confidence": 0.95, "resource_id": vm, "rule_name": _rule(ttp)})
        card = escalations.record(signal_id=sid, resource_id=vm, action=action, escalation_type="low_confidence",
                                  reason="to judge", source="real", ttp=ttp)
        assert escalations.set_verdict(card, "right")


def _respond(w, signal: dict, *answers, vouched: bool = False) -> dict:
    """The signal through the whole graph; the model's answers in turn, the last one repeated."""
    left = list(answers) or [_decision("snapshot")]

    def completion(**kw):
        w.calls.append(kw)
        return left.pop(0) if len(left) > 1 else left[0]
    with patch("litellm.completion", side_effect=completion), \
            patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
        final = w.agent.respond(signal if vouched else corroborated.proven(signal))
    assert final.get("cycle_error", "") == "", final["cycle_error"]
    return final


def _user(call: dict) -> str:
    return next(m["content"] for m in call["messages"] if m["role"] == "user")


def _check(w, ttp: str, messages: list[str]) -> None:
    """What every path holds: no past case on a grave technique, and the memory not asked; the others' memory kept."""
    assert messages
    if ttp == SPARED:
        assert all(MARK in m for m in messages) and w.asked == [ttp]
    else:
        assert not [m for m in messages if MARK in m or SECTION in m] and w.asked == []


PROPOSAL = {"analysis": "a", "proposed_query": "Syslog | project TimeGenerated, _ResourceId", "source": "azure_monitor",
            "interval_s": 60, "severity": "high", "confidence": 0.7, "explanation": "e", "rule_name": "pcg1"}
BOTH = pytest.mark.parametrize("ttp", ["T1486", SPARED])


# ── 1. Which techniques: the one list, its sub-techniques, whatever the case ─────────────────────────

@pytest.mark.parametrize("ttp", sorted(GRAVE_TTPS) + ["T1041.001", "T1567.002", "t1486", "t1567.002"])
def test_a_grave_technique_is_shown_no_past_case_and_the_memory_is_not_asked(watch, ttp):
    """M10113: the guard removed. M10114: the exact technique only — a sub-technique was shown its past cases."""
    _fill(watch.agent.memory, ttp)
    _respond(watch, _signal(ttp))
    messages = [_user(c) for c in watch.calls]
    _check(watch, ttp, messages)
    assert all(FIRST_DECISION in m for m in messages)       # the message's own words, unchanged


@pytest.mark.parametrize("ttp", [SPARED, "T1548.003", "T1136.001", "T1021.004"])
def test_another_technique_keeps_its_memory(watch, ttp):
    """M10116: the guard turned over — the grave ones shown their past cases, the others none."""
    _fill(watch.agent.memory, ttp)
    _respond(watch, _signal(ttp))
    assert watch.asked == [ttp] and all(SECTION in _user(c) and MARK in _user(c) for c in watch.calls)


# ── 2. Every path to the model ───────────────────────────────────────────────────────────────────────

@BOTH
def test_the_draws_of_a_disruptive_action(watch, ttp):
    """An isolation is drawn three times: each request, the same message."""
    _fill(watch.agent.memory, ttp)
    final = _respond(watch, _signal(ttp), _decision("isolate_vm"))
    assert final["action"] == "isolate_vm" and len(watch.calls) == 3
    _check(watch, ttp, [_user(c) for c in watch.calls])


@BOTH
def test_the_model_asked_after_a_refusal(watch, ttp):
    """RFS1: the refused model, then its fallback — the same message."""
    _fill(watch.agent.memory, ttp)
    _respond(watch, _signal(ttp), _refusal(), _decision("snapshot"))
    assert [c["model"] for c in watch.calls] == [FIRST, models.refusal_fallback(FIRST)]
    _check(watch, ttp, [_user(c) for c in watch.calls])


@BOTH
def test_the_model_asked_again_for_its_tool(watch, ttp):
    """NTC1: an answer without the tool, asked again."""
    _fill(watch.agent.memory, ttp)
    _respond(watch, _signal(ttp), _anthropic("end_turn", {"type": "text", "text": "words"}), _decision("snapshot"))
    assert len(watch.calls) == 2
    _check(watch, ttp, [_user(c) for c in watch.calls])


@BOTH
@pytest.mark.parametrize("found", [True, False], ids=["detection", "detection_timeout"])
def test_an_attack_resolved_by_the_poll(watch, ttp, found):
    """`attack_started`, resolved after `load_context`: a detection, or a delay passed (`detection_timeout`)."""
    _fill(watch.agent.memory, ttp)
    row = {"Computer": "vm-linux-01", "_ResourceId": VM, "MaxWrite": 147000000}

    def resolved(signal, **kw):
        raw = {"first_result_row": row} if found else {}
        return {**signal, "event": "detection" if found else "detection_timeout", "raw_signal": raw}
    with patch("glorfindel.agent.resolve_attack_started", side_effect=resolved) as poll:
        final = _respond(watch, _signal(ttp, "attack_started"))
    assert poll.called and final["signal"]["event"] == ("detection" if found else "detection_timeout")
    _check(watch, ttp, [_user(c) for c in watch.calls])


@BOTH
def test_the_release_after_a_restore(watch, ttp):
    """`recovery_complete`: the lift is decided on the restore's facts; its gates are the code's, unchanged."""
    _fill(watch.agent.memory, ttp)
    signal = _ours(_signal(ttp, "recovery_complete", recovery_point_time="2026-11-09T10:00:00Z",
                           restore_time_s=1220, run_command_neutralized=True))
    final = _respond(watch, signal, _decision("release_isolation"), vouched=True)
    assert final["action"] == "release_isolation" and len(watch.calls) == 3         # its draws (CAL1)
    _check(watch, ttp, [_user(c) for c in watch.calls])


@BOTH
def test_the_enquirys_loop_and_the_decision_on_it(watch, ttp, monkeypatch):
    """ENQ5b, `loop`: neither the enquiry's turns nor the message of `decide` built on it."""
    monkeypatch.setenv(interrupteur.SWITCH, "loop")
    _fill(watch.agent.memory, ttp)
    turns, real = [], production.enqueter

    class Turns(Modele):
        def __call__(self, prompt, texte, outil, timeout):
            turns.append(f"{prompt}\n{texte}")
            return super().__call__(prompt, texte, outil, timeout)

    def enqueter(state, ws, *, model, connector=None):
        return real(state, ws, model=model, lecteur=Lecteur(ATTAQUE), modele=Turns(), systeme="linux", coffre=VAULT,
                    maintenant=lambda: LATER + timedelta(minutes=1))
    monkeypatch.setattr(production, "enqueter", enqueter)
    final = _respond(watch, _signal(ttp))
    assert final["enquete"] and turns and not [t for t in turns if MARK in t]
    _check(watch, ttp, [_user(c) for c in watch.calls])


@BOTH
def test_a_rule_proposed_after_a_miss(watch, ttp):
    """`detection_missed`: `author_rule` writes its own prompt, with the past cases' texts when it is given some."""
    _fill(watch.agent.memory, ttp)
    with patch("glorfindel.agent._find_rule_for_ttp", return_value=None), \
            patch("glorfindel.agent.author_rule", wraps=agent.author_rule) as author:
        final = _respond(watch, _signal(ttp, "detection_missed"), _anthropic("tool_use", {
            "type": "tool_use", "id": "toolu_1", "name": "propose_detection_rule", "input": PROPOSAL}))
    assert final["action"] == "improve_detection"
    assert len(author.call_args.kwargs["past_summaries"]) == (3 if ttp == SPARED else 0)
    messages = [json.dumps(c["messages"], ensure_ascii=False) for c in watch.calls]
    _check(watch, ttp, messages)
    assert all(("Past detection history" in m) is (ttp == SPARED) for m in messages)


# ── 3. What does not change ──────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("mode, sha", [(memory.DISTANCE, FROZEN_SHA256), (memory.KEYS, KEYS_SHA256)])
def test_the_message_of_another_technique_is_the_one_of_before_to_the_byte(tmp_path, mode, sha):
    order, message = _message(tmp_path, _frozen_memory(at_path(tmp_path, mode), mode=mode))
    assert SIGNAL["ttp"] == SPARED and len(order) == 3
    assert hashlib.sha256(message.encode()).hexdigest() == sha


def test_a_grave_technique_opens_its_incident_and_its_cycle_is_stored_as_before(watch):
    """M10117: no incident for a grave technique. The next case of another technique may still be shown this one."""
    _fill(watch.agent.memory, "T1486")
    before = watch.agent.memory.count()
    first = _respond(watch, _signal("T1486"))
    assert first["incident"]["signals_count"] == 1 and first["incident"]["ttps"] == ["T1486"]
    assert IncidentRegistry(path="incidents.jsonl").get_active(VM) is not None
    second = _respond(watch, _signal("T1486"))
    assert second["incident"]["signals_count"] == 2
    assert watch.agent.memory.count() == before + 2
    stored = next(m for m in metas(watch.agent.memory) if m["signal_id"] == "now-detection")
    assert (stored["ttp"], stored["action"]) == ("T1486", "snapshot") and json.loads(stored["past_cycles_used"]) == []


def test_the_memory_itself_still_gives_the_grave_cases(tmp_path):
    """The rule is `load_context`'s, not the memory's: the bench of the memories (the harness, off production) and the
    other techniques still read them."""
    mem = CycleMemory(path=at_path(tmp_path, memory.KEYS), clock=time.time, mode=memory.KEYS)
    _fill(mem, "T1486")
    assert len(mem.retrieve_similar(_signal("T1486"), n=3)) == 3
    [first, *_] = mem.retrieve_similar(_signal(SPARED), n=3)
    assert MARK in first["summary"]


def test_a_memory_that_does_not_answer_is_no_matter_to_a_grave_technique(tmp_path):
    """M10115: the memory asked, then its answer thrown away — its failure would have reached a grave decision."""
    mem = MagicMock()
    mem.retrieve_similar.side_effect = OSError("the memory does not answer")
    out = agent.load_context({"signal": _signal("T1486"), "past_cycles": [], "incident": None}, memory=mem,
                             incidents=IncidentRegistry(path=tmp_path / "inc.jsonl"))
    assert out["past_cycles"] == [] and out["incident"]["ttps"] == ["T1486"]
    mem.retrieve_similar.assert_not_called()
