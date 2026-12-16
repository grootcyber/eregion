"""SEC-N (#1994): the two tools the analysis model is given, `_TRIAGE_TOOL` (analysis/triage.py) and
`_REPORT_TOOL` (analysis/campaign_report.py), frozen to the byte, as Glorfindel's `_DECISION_TOOL` is
(tests/unit/test_enquiry_production.py).

Their sha256 are origin/main's (2d9a6a7f1), measured on their JSON in the order the dict is written —
the order the model reads, a property moved changes it too — without escaping (ensure_ascii=False).
Both are constants: the triage's enum is the keys of `PROPOSALS`, the report's the `CLAIM_KINDS`, both
constants too; their rendering depends on no input. A change of a text, of a field, of an enum or of
what is required makes this test fail: it is made on purpose, with the new sha256 in the same pull
request.

No Azure, no model: the model is a recording stub. Mutant M5330 (scripts/mutants/SEC-N.py).
"""
from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest

from analysis import campaign_report as cr
from analysis import triage as tg

# origin/main, measured (2d9a6a7f1).
TRIAGE_TOOL_SHA256 = "0a7199276b8f5837a3784efa7fdcb4f0344f95ef00075c3f063fd6f0790bbd4f"
REPORT_TOOL_SHA256 = "b2847e5b66d46e7921854e670cb2b17cd34b09497819a5efce8e0f43d27746bf"


def _sha(tool) -> str:
    return hashlib.sha256(json.dumps(tool, ensure_ascii=False).encode("utf-8")).hexdigest()


class _Recording:
    """A model that answers its tool with nothing, and keeps what it was sent."""

    def __init__(self, key: str):
        self.key, self.calls = key, []

    def completion(self, **kwargs):
        self.calls.append(kwargs)
        call = SimpleNamespace(function=SimpleNamespace(arguments=json.dumps({self.key: []})))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[call]))])


@pytest.mark.parametrize("tool, frozen", [(tg._TRIAGE_TOOL, TRIAGE_TOOL_SHA256),
                                          (cr._REPORT_TOOL, REPORT_TOOL_SHA256)],
                         ids=["triage", "report"])
def test_the_analysis_tools_are_origin_mains_to_the_byte(tool, frozen):
    """M5330: a required field of the report's claims removed — a claim without its runs passes the tool."""
    assert _sha(tool) == frozen


def test_the_triage_sends_the_frozen_tool_alone_and_forces_it():
    model = _Recording("entries")
    tg.write_entries([], model="fake/analysis", llm=model)
    sent = model.calls[0]
    assert len(sent["tools"]) == 1 and _sha(sent["tools"][0]) == TRIAGE_TOOL_SHA256
    assert sent["tool_choice"] == {"type": "function", "function": {"name": "campaign_triage"}}


def test_the_report_sends_the_frozen_tool_alone_and_forces_it():
    model = _Recording("claims")
    cr.write_claims([], [], model="fake/analysis", llm=model)
    sent = model.calls[0]
    assert len(sent["tools"]) == 1 and _sha(sent["tools"][0]) == REPORT_TOOL_SHA256
    assert sent["tool_choice"] == {"type": "function", "function": {"name": "campaign_report"}}
