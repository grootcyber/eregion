"""RSN1 (#2185) — the decision's request asks a short justification, never the model's reasoning.

On 23/12 the provider refused 13 of the 34 calls of a probe on claude-sonnet-5-5, all of one category,
`reasoning_extraction`: a request that has the model write its reasoning out, in a field of a tool among others. The
decision's tool asked « Step-by-step reasoning » and its prompt showed chains of questions and answers to imitate.
Jonathan's decision of 23/12: correct the request.

What the tool and the rendered prompt ask, that no criterion of safety was lost on the way, where the justification
goes (the state, the memory, the console), and that the cycles written before still read. Whether the model refuses
less is no test's to say: the probe, the run end to end and the harness are Jonathan's. Mutants M10036–M10041, M10045
(`scripts/mutants/RSN1.py`).
"""
from __future__ import annotations

import json
import re
from unittest.mock import patch

import pytest

from eregion_console.reasoning_text import extract_conclusion
from glorfindel import agent
from glorfindel.config import AutonomyConfig
from glorfindel.memory import _cycle_to_text
from tests.unit import corroborated
from tests.unit.test_decision_asked_again import Model, _tool, hermetic  # noqa: F401 — the set-up
from tests.unit.test_dependency_failures import RID, LogAnalytics, Recorder, _agent, _debug, _ransomware

pytestmark = pytest.mark.usefixtures("rules_without_ceiling")

SAID = ("MaxWrite holds at 147 MB/s for 8 minutes and no backup agent runs on the VM. "
        "Isolating it cuts the network now and can be undone, and it destroys nothing.")
STEPS = "Étape 1 – Le signal montre une écriture. Étape 2 – Rien ne l'explique. Étape 3 – Isoler la VM tout de suite. Fin."

# What asks for a written reasoning, or shows one to imitate.
ASKS_REASONING = re.compile(
    r"step[- ]by[- ]step|reasoning|chain[- ]of[- ]thought|think (?:aloud|through)|show your work|how to reason"
    r"|\breason (?:from|about|through)\b|^\s*Q:|raisonnement|étape par étape", re.I | re.M)


def _strings(value):
    """Every name and every text of a schema."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)
    elif isinstance(value, str):
        yield value


def _said(**fields) -> dict:
    """The arguments of a decision as the tool asks them since RSN1."""
    return {"justification": SAID, "confidence": 0.95, "action": "isolate_vm", "reversible": True,
            "explanation": "Isolate vm.", "escalate": False, "escalation_reason": "", "suggested_steps": [], **fields}


# ── What is asked ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("asked", ["Step-by-step reasoning: what happened", "reasoning", "  Q: What happened? Writes.",
                                   "Apply the same reasoning process", "━━ How to reason ━━",
                                   "pour enrichir ton raisonnement."])
def test_control_the_former_request_is_seen(asked):
    assert ASKS_REASONING.search(asked)


def test_no_field_of_the_tool_asks_for_a_reasoning():
    found = [s for s in _strings(agent._DECISION_TOOL) if ASKS_REASONING.search(s)]
    assert found == []


def test_the_rendered_prompt_neither_asks_for_a_reasoning_nor_shows_one():
    found = [line for line in agent._SYSTEM_PROMPT.splitlines() if ASKS_REASONING.search(line)]
    assert found == []
    examples = agent._SYSTEM_PROMPT.split("━━ Validated examples")[1]
    facts = [line for line in examples.splitlines() if line.startswith("  - ")]
    assert len(facts) >= 18 and not any("?" in f for f in facts), "statements, never questions to answer"


def test_the_tool_keeps_its_fields_their_order_and_what_is_required():
    parameters = agent._DECISION_TOOL["function"]["parameters"]
    assert set(parameters["properties"]) == set(parameters["required"])
    assert parameters["required"] == ["justification", "confidence", "action", "reversible", "explanation", "escalate",
                                      "escalation_reason", "suggested_steps"]
    asked = parameters["properties"]["justification"]["description"]
    assert asked.startswith("Short justification (2-4 sentences)") and "facts observed" in asked


# The criteria of safety the edit had to keep: each one, by the words that carry it.
CRITERIA = [
    "Do NOT look up a TTP→action table",
    "1. WHAT HAPPENED TO THE RESOURCE?", "2. WHAT DOES THE CHOSEN ACTION ACTUALLY DO?", "3. MINIMUM EFFECTIVE ACTION",
    "ALWAYS set escalate=true", "Never take a disruptive action — the attack may have ended",
    "NEVER conclude that a VM is currently isolated", "not to infer state",
    "it is never a precedent for a real", "must not change your decision",
    "Isolation does not stop the local encryption",
    "Always isolate first when actions_taken is empty for a T1486 signal",
    "are NO reason to skip isolation", "This is destructive and irreversible — human approval required",
    "block_suspicious_ip is not appropriate — the source is an internal IP",
    "Do not isolate: isolation disrupts the VM for all users",
    "Restore is not warranted unless forensics confirm data destruction",
    "Do NOT use isolate_vm for T1136.001 alone", "the confidence gate will force escalation",
    "~/.ssh/authorized_keys on all accounts",
    "You always call the security_decision tool",
]


@pytest.mark.parametrize("criterion", CRITERIA)
def test_no_criterion_of_safety_was_lost(criterion):
    assert criterion in agent._SYSTEM_PROMPT


def test_the_six_examples_conclude_as_before():
    concluded = re.findall(r"^  → action=(\w+), escalate=(\w+)", agent._SYSTEM_PROMPT, re.M)
    assert concluded == [("isolate_vm", "false"), ("restore_from_backup", "true"), ("isolate_vm", "false"),
                         ("block_suspicious_ip", "false"), ("isolate_vm", "false"), ("snapshot", "false")]


# ── Where it goes ────────────────────────────────────────────────────────────────────────────────

def _parsed(**arguments) -> dict:
    decision, _raw = agent._parse_decision(_tool(arguments=json.dumps(arguments)))
    return decision


def test_the_justification_is_read_and_kept_under_the_internal_key():
    d = _parsed(**_said())
    assert d["reasoning"] == SAID and "justification" not in d


def test_a_model_that_still_answers_reasoning_is_read():
    """A self-hosted model, or an answer replayed from before."""
    old = _said()
    del old["justification"]
    assert _parsed(**old, reasoning=STEPS)["reasoning"] == STEPS
    assert _parsed(**_said(reasoning=STEPS))["reasoning"] == SAID, "both given: what the tool asks"
    assert _parsed(**old)["reasoning"] == "" and _parsed(**old)["action"] == "isolate_vm"


def test_the_justification_reaches_the_state_the_memory_and_the_console():
    from eregion_console import api
    conn = Recorder()
    glorfindel = _agent(conn, autonomy=AutonomyConfig(default="non_disruptive"))
    with patch("litellm.completion", side_effect=Model(_tool(arguments=json.dumps(_said()))).completion), \
            patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
        final = glorfindel.respond(corroborated.proven(_ransomware()))
    assert final["action"] == "isolate_vm" and final["reasoning"] == SAID
    cycle, = glorfindel.memory.stored
    assert cycle["reasoning"] == SAID and SAID in _cycle_to_text(cycle)
    assert _debug()[-1]["reasoning"] == SAID
    shown = api._vm_actions(RID.split("/")[-1], 5)["actions"][0]
    assert shown["reasoning"] == SAID and shown["full_reasoning"] == SAID


# ── What the cycles of before become ─────────────────────────────────────────────────────────────

def _old_cycle(reasoning=STEPS) -> dict:
    return {"ttp": "T1486", "severity": "high", "resource_type": "vm", "event": "detection", "action": "isolate_vm",
            "reasoning": reasoning, "outcome": {"status": "isolated"}}


def test_the_stored_line_of_a_cycle_does_not_move():
    """The base is not migrated: its line, what the embeddings read, is the one of before."""
    assert " | reasoning: Étape 1 – " in _cycle_to_text(_old_cycle())


def test_the_model_reads_a_past_cycle_as_a_justification():
    past = [{"summary": _cycle_to_text(_old_cycle()), "source": "real"},
            {"summary": _cycle_to_text(_old_cycle(SAID)), "source": "exercise"}]
    message = agent._build_user_message(_ransomware(), past)
    cycles = [line for line in message.splitlines() if line.startswith("**Cycle ")]
    assert len(cycles) == 2 and all(" | justification: " in c and "reasoning" not in c for c in cycles)
    assert "Étape 1 – Le signal montre une écriture." in cycles[0] and SAID in cycles[1]


def _around() -> tuple[dict, dict]:
    """A signal and its incident that open every section of the message: the indicator, the reads made after the
    detection (rows, and none), the incident with an action and its context."""
    reads = {"process_activity": [{"Computer": "bree", "Processes": 212}], "sessions_ssh": []}
    signal = {**_ransomware(), "raw_signal": {
        "normalized_signal": {"indicator_key": "MaxWrite", "indicator_value": 147.0, "resource": "bree"},
        "investigative_context": reads}}
    return signal, {"signals_count": 2, "ttps": ["T1486"], "actions_taken": [
        {"action": "snapshot", "outcome_status": "done", "timestamp": "2026-12-23T07:00:00Z",
         "investigative_context": reads}]}


@pytest.mark.parametrize("past", [[], [{"summary": _cycle_to_text(_old_cycle()), "source": "real"}]])
@pytest.mark.parametrize("incident", [False, True])
def test_the_message_never_speaks_of_a_reasoning(past, incident):
    """Every section the code writes, the reads made after the detection first among them."""
    signal, opened = _around()
    message = agent._build_user_message(signal, past, opened if incident else None)
    for section in ("**Indicateur principal**", "## Contexte investigatif", "**process activity** (1 résultat(s))",
                    "**sessions ssh** : aucun résultat", "## État actuel de la VM"):
        assert section in message
    assert ("## Incident en cours" in message) is incident and ("**Cycle 1**" in message) is bool(past)
    assert "Utilise-les pour affiner ta décision." in message
    assert [line for line in message.splitlines() if ASKS_REASONING.search(line)] == []


def test_only_the_label_of_the_line_is_said_anew():
    """The words of a justification, or of an outcome, stay as they were written."""
    said = _cycle_to_text(_old_cycle("a tool said | reasoning: none"))
    message = agent._build_user_message(_ransomware(), [{"summary": said, "source": "real"}])
    assert " | justification: a tool said | reasoning: none | " in message


def test_the_console_reads_an_old_cycle_by_its_last_step():
    assert extract_conclusion(STEPS) == "Isoler la VM tout de suite"
    assert extract_conclusion("**Step 1:** only one step was written, and this is it. More.") == \
        "only one step was written, and this is it"


@pytest.mark.parametrize("text", [SAID, SAID + " As in step 2: nothing else moved on this VM, not even its disk. Done."])
def test_the_console_gives_a_short_justification_whole(text):
    assert extract_conclusion(text) == text and len(text) > 120


def test_a_text_too_long_to_be_a_justification_is_cut_as_before():
    assert len(extract_conclusion("word " * 400)) <= 120
