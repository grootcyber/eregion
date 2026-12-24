"""PCG1 (#2201, decisions of Jonathan of 24/12): on a grave technique, the model is shown no past decision — neither a
past case nor the last enquiry on the object; on the release after a restore, no past case, whatever the attack was.

`load_context` alone fills the state's `past_cycles`; every reader takes them from there: the decision's message, its
draws, the model asked after a refusal (RFS1), the message of a cycle with an enquiry (ENQ5b), a rule's proposal
(`author_rule`). For a technique of `GRAVE_TTPS`, a sub-technique included, and for a `recovery_complete`, whose signal
names no technique, it gives none and does not ask the memory. `production.enqueter` alone reads the last enquiry on
the object (§5.5): on a grave technique it does not, so neither the enquirer nor `decide` is shown it.

Each path runs through the real graph on a real memory — by distance and by keys — full of judged cycles of the
signal's own VM, rule and technique, and what is read is what the model receives. The same path on a technique that is
not grave shows those cycles: the test would see one.

No Azure call, no model call. Mutants M10113–M10117 and M10123–M10129 (scripts/mutants/PCG1.py) are measured here.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from eregion_core import llm_call, models
from glorfindel import agent, cli, escalations, memory, recovery_watch
from glorfindel.config import AutonomyConfig
from glorfindel.decision_queue import GRAVE_TTPS
from glorfindel.enquiry import catalog, interrupteur, memoire, production
from glorfindel.enquiry import reference as ref_
from glorfindel.incidents import IncidentRegistry
from glorfindel.memory import CycleMemory
from tests.unit import corroborated
from tests.unit.memory_both import MODES, at_path, metas
from tests.unit.test_agent_nodes import _ours
from tests.unit.test_decision_refused import _anthropic, _decision, _refusal
from tests.unit.test_dependency_failures import LogAnalytics, Recorder
from tests.unit.test_enquiry_production import ATTAQUE, LATER, VAULT, VM, Lecteur, Modele, _enquete
from tests.unit.test_enquiry_production import _decide as _decide_on
from tests.unit.test_enquiry_production import _signal as _enquiry_signal
from tests.unit.test_enquiry_production import _response, _state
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
LAST = "DERNIERE-ENQUETE-PCG1"          # in a row of the last enquiry: found in a message, it was shown
# What the enquirer, then the decision, is shown of it: its section, the decision then, the operator's verdict.
LAST_SAID = ("decision then: no_action; human verdict: benin", "Décision d'alors : no_action ; verdict humain : benin")
LAST_SECTIONS = ("## The last enquiry on this object", "## La dernière enquête sur cet objet")
# The enquirer's message and the decision's, on a technique that is not grave, its last enquiry and its human verdict
# shown — measured before the last enquiry was withheld from the grave ones (e76c1ba7f).
ENQUIRER_SHA256 = "d35d4fedb9d19cf11616dbe6fee1dd85243d27419aa53bec5eedd44ed4bf0625"
DECISION_SHA256 = "2d4f97d4db0eff5887f8ffd4499a55efbf2992c64600258b6ee30d984fa755ae"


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


def _by_the_workstation() -> dict:
    """`glorfindel restore --wait`: the signal the CLI builds."""
    return cli._build_recovery_signal(VM, {"recovery_point_time": "2026-11-09T10:00:00Z",
                                           "run_command_neutralized": True}, 1220)


def _by_the_watch() -> dict:
    """A restore from the console: the signal the watch builds from the job it followed."""
    now = datetime(2026, 11, 10, 3, 0, tzinfo=timezone.utc)
    return recovery_watch._signal(VM, "azure", {
        "job": {"start": (now - timedelta(seconds=1220)).isoformat(), "end": now.isoformat()},
        "point": {"time": "2026-11-09T10:00:00+00:00"}}, True, now.timestamp())


RESTORED = pytest.mark.parametrize("built", [_by_the_workstation, _by_the_watch], ids=["workstation", "watch"])


@RESTORED
@pytest.mark.parametrize("attack", ["T1486", SPARED])
@pytest.mark.parametrize("switch", interrupteur.MODES)
def test_the_release_after_a_restore(watch, attack, built, switch, monkeypatch):
    """M10123, M10124: the release shown three past cases, whatever the attack it answers — its signal names no
    technique, so no technique can say it is grave. It does not pass through the enquiry either (`detection` alone
    does), so no last enquiry is read. Its gates are the code's, unchanged."""
    monkeypatch.setenv(interrupteur.SWITCH, switch)
    monkeypatch.setattr(production, "enqueter", MagicMock(side_effect=AssertionError("an enquiry on a release")))
    _fill(watch.agent.memory, attack)
    _last_enquiry(attack)
    signal = _ours(built())                                 # the watch's verdict noted beside it (LEV3)
    assert (signal["event"], signal["ttp"]) == ("recovery_complete", "")
    final = _respond(watch, signal, _decision("release_isolation"), vouched=True)
    assert final["action"] == "release_isolation" and len(watch.calls) == 3         # its draws (CAL1)
    messages = [_user(c) for c in watch.calls]
    assert watch.asked == [] and not production.enqueter.called
    assert not [m for m in messages if MARK in m or SECTION in m or LAST in m]
    assert all(FIRST_DECISION in m and '"event": "recovery_complete"' in m for m in messages)


@BOTH
def test_the_enquirys_loop_and_the_decision_on_it(watch, ttp, monkeypatch):
    """ENQ5b, `loop`: neither the enquiry's turns nor the message of `decide` built on it."""
    _in_the_loop(watch, ttp, monkeypatch)


def _in_the_loop(watch, ttp, monkeypatch) -> tuple[list[str], dict]:
    """The signal of `ttp` through the graph under `loop`, the memory full: (what the enquirer was sent, turn by
    turn, the final state) — the decision's messages are in `watch.calls`."""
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
    return turns, final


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


# ── 3. The last enquiry on the object (§5.5): read for the techniques that are not grave ─────────────

def _last_enquiry(ttp: str) -> None:
    """The last enquiry on this VM and this rule, where the watch keeps it: closed without action the day before,
    judged right by the operator — a false alarm (`benin`)."""
    memoire.ecrire(ref_.Reference(VM, _rule(ttp), LATER - timedelta(days=1), (ref_.Trace(
        "heartbeat_gap", catalog.LIGNES, ((("Computer", LAST),),)),), "no_action"), "last-1")
    card = escalations.record(signal_id="last-1", resource_id=VM, action="no_action", source="real", ttp=ttp,
                              escalation_type="low_confidence", reason="to judge")
    assert escalations.set_verdict(card, "right")
    kept = memoire.lire(VM, _rule(ttp), now=LATER)
    assert (kept.decision, kept.verdict_humain) == ("no_action", ref_.BENIN)


@pytest.fixture
def read(monkeypatch):
    """The objects whose last enquiry was asked for."""
    asked, real = [], memoire.lire

    def lire(vm, regle, **kw):
        asked.append(regle)
        return real(vm, regle, **kw)
    monkeypatch.setattr(memoire, "lire", lire)
    return asked


@pytest.mark.parametrize("ttp", ["T1486", "t1486", "T1041", "T1567.002", SPARED])
def test_the_last_enquiry_is_shown_neither_to_the_enquirer_nor_to_the_decision(watch, ttp, read, monkeypatch):
    """M10125: the last enquiry read whatever the technique. M10126: the exact technique only. M10127: read, then
    thrown away. M10128: the guard turned over. The enquiry of the cycle is kept on its object, as before."""
    _last_enquiry(ttp)
    read.clear()
    turns, final = _in_the_loop(watch, ttp, monkeypatch)
    decisions = [_user(c) for c in watch.calls]
    assert turns and decisions
    if ttp == SPARED:
        assert read == [_rule(ttp)] and final["enquete"]["reference"]["verdict_humain"] == ref_.BENIN
        assert all(LAST in m and LAST_SAID[0] in m for m in turns)
        assert all(LAST_SAID[1] in m for m in decisions)
    else:
        assert read == [] and final["enquete"]["reference"] is None
        seen = [m for m in turns + decisions if LAST in m or any(x in m for x in LAST_SAID + LAST_SECTIONS)]
        assert not seen
    kept = json.loads((memoire.dossier() / f"{memoire.cle(VM, _rule(ttp))}.json").read_text(encoding="utf-8"))
    assert (kept["signal_id"], kept["decision"]) == ("now-detection", "snapshot") and kept["lectures"]


def test_as_usual_is_never_received_on_a_grave_technique_nor_its_sub_techniques():
    """M10129: the exact technique only — on `T1567.002`, « as usual, so benign » was received."""
    benign = ref_.Reference(VM, "r", LATER, (), "no_action", ref_.BENIN)
    for ttp in (*sorted(GRAVE_TTPS), "T1567.002", "T1041.001", "t1486"):
        assert ref_.habitude_recevable(benign, ttp) == ref_.TECHNIQUE_GRAVE
    assert ref_.habitude_recevable(benign, SPARED) == "" == ref_.habitude_recevable(benign, "")


def test_the_messages_of_another_technique_with_its_last_enquiry_are_those_of_before_to_the_byte():
    _last_enquiry(SPARED)
    turns, calls = [], []

    class Turns(Modele):
        def __call__(self, prompt, texte, outil, timeout):
            turns.append(texte)
            return super().__call__(prompt, texte, outil, timeout)
    state = _enquete(_state(_enquiry_signal(ttp=SPARED, rule=_rule(SPARED))), rows={}, modele=Turns())
    _decide_on(state, _response("snapshot"), calls=calls)
    decision = _user(calls[0])
    assert LAST in turns[0] and LAST_SAID[1] in decision
    assert [hashlib.sha256(m.encode()).hexdigest() for m in (turns[0], decision)] == [ENQUIRER_SHA256, DECISION_SHA256]


# ── 4. What does not change ──────────────────────────────────────────────────────────────────────────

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
