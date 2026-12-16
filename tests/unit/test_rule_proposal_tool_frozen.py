"""SEC-N (#1994): the tool the model that proposes a rule is given, `RULE_PROPOSAL_TOOL`
(glorfindel/detection_authoring.py), frozen to the byte, as `_DECISION_TOOL` is
(tests/unit/test_enquiry_production.py).

Its sha256 is origin/main's (2d9a6a7f1), measured on its JSON in the order the dict is written — the
order the model reads, a property moved changes it too — without escaping (ensure_ascii=False). The
tool is a constant: its rendering depends on no input. A change of its text, of a field or of what is
required makes this test fail: it is made on purpose, with the new sha256 in the same pull request.

No Azure, no model: `litellm.completion` is replaced. Mutant M5329 (scripts/mutants/SEC-N.py).
"""
from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace
from unittest.mock import patch

from glorfindel import detection_authoring as da

# origin/main, measured (2d9a6a7f1).
RULE_PROPOSAL_TOOL_SHA256 = "733f3034c5131068cb3850733593c549c8b9eba65ad2aca7a02bffc79d366b6a"

_ARGS = {"analysis": "a", "rule_name": "frozen-tool", "proposed_query": "Perf | take 1",
         "interval_s": 30, "explanation": "e", "confidence": 0.5}


def _sha(tool) -> str:
    return hashlib.sha256(json.dumps(tool, ensure_ascii=False).encode("utf-8")).hexdigest()


def _answer():
    call = SimpleNamespace(function=SimpleNamespace(arguments=json.dumps(_ARGS)))
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[call]))])


def test_the_rule_proposal_tool_is_origin_mains_to_the_byte():
    """M5329: a description of the tool changed — the model reads another tool."""
    assert _sha(da.RULE_PROPOSAL_TOOL) == RULE_PROPOSAL_TOOL_SHA256


def test_author_rule_sends_the_frozen_tool_alone_and_forces_it():
    """What reaches the model is the frozen tool, alone, and the choice forced names it."""
    with patch("litellm.completion", return_value=_answer()) as m:
        da.author_rule(ttp="T1486", resource_id="/sub/rg/vm1", source="azure_monitor",
                       workspace_id="ws", model="claude-test")
    sent = m.call_args.kwargs
    assert len(sent["tools"]) == 1 and _sha(sent["tools"][0]) == RULE_PROPOSAL_TOOL_SHA256
    assert sent["tool_choice"] == {"type": "function", "function": {"name": "propose_detection_rule"}}
