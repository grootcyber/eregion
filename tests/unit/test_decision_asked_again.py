"""NTC1 (#2179) — an answer without the decision tool is asked again, twice at most.

claude-sonnet-5-5 refuses a forced tool: asked with `tool_choice="auto"`, an answer may come without it.
`glorfindel/decision_call.py` makes the same call again, each time through the process's guard (the breaker in
dollars); an answer that holds a tool call, readable or not, never is. (What the harness lost on 22/12 was refusals,
measured since: tests/unit/test_decision_refused.py, RFS1.)

Through the real graph where the card matters (G2's set-up: a recording connector in place of Azure), the
model a fake: no call reaches Azure nor a provider. Mutants M10016–M10018 (`scripts/mutants/NTC1.py`).
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from eregion_core import llm_call
from glorfindel import decision_call
from glorfindel.config import AutonomyConfig
from tests.unit import corroborated
from tests.unit.test_dependency_failures import (
    FakeMemory, LogAnalytics, Recorder, _agent, _cards, _debug, _ransomware,
)

ROOT = Path(__file__).resolve().parents[2]
STATUS = ROOT / "infra" / "glorfindel-host" / "status.sh"
PROSE = "I would isolate <b>vm-g2</b>\nbecause of its disk writes. " + "x" * 400

# The isolation of a T1486 is what runs here: the shipped rule's ceiling would make it a snapshot (RDW1).
pytestmark = pytest.mark.usefixtures("rules_without_ceiling")


@pytest.fixture(autouse=True)
def hermetic(tmp_path, monkeypatch):
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_LLM_BASE_URL",
                "GLORFINDEL_CONFIDENCE_THRESHOLD", "GLORFINDEL_LLM_TIMEOUT_S", "GLORFINDEL_READ_ONLY",
                "GLORFINDEL_DECISION_DRAWS"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(llm_call, "_AUTO_TOOL_CHOICE", set())
    monkeypatch.setattr(llm_call, "_NO_TEMPERATURE", set())
    from glorfindel import agent, escalations, jobs
    monkeypatch.setattr(agent, "CycleMemory", FakeMemory)
    # A snapshot needs a vault to go to; the job it records stays out of ~/.glorfindel.
    monkeypatch.setattr(agent, "_backup_vault_target", lambda: ("rsv-ntc1", "rg"))
    monkeypatch.setattr(jobs, "record_snapshot_job", lambda *a, **kw: None)
    monkeypatch.setattr(escalations, "notify_action", lambda **kw: None)
    from glorfindel.actions import AzureConnector

    def no_azure(self):
        raise RuntimeError("no Azure client in tests (NTC1)")
    monkeypatch.setattr(AzureConnector, "_ensure_clients", no_azure)


def _answer(tool_calls, content=None, finish="tool_calls", tokens=(100, 10)):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=tool_calls, content=content), finish_reason=finish)],
        usage=SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1],
                              cache_read_input_tokens=0, cache_creation_input_tokens=0))


def _tool(action="isolate_vm", confidence=0.95, arguments=None):
    args = arguments if arguments is not None else json.dumps({
        "reasoning": f"{action}.", "confidence": confidence, "action": action, "reversible": True,
        "explanation": f"{action} recommended.", "escalate": False, "escalation_reason": "", "suggested_steps": []})
    return _answer([SimpleNamespace(function=SimpleNamespace(name="security_decision", arguments=args))])


def _prose(text=PROSE, finish="stop"):
    return _answer(None, text, finish)


class Model:
    """The provider: `answers` in turn, the last one repeated; an exception is raised."""

    def __init__(self, *answers):
        self.answers, self.calls, self._lock = list(answers), [], threading.Lock()

    def completion(self, **kw):
        with self._lock:
            self.calls.append(kw)
            answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, BaseException):
            raise answer
        return answer


class Guard:
    """The process's guard, as the breaker in dollars is one: `allows` calls, the next ones refused."""

    def __init__(self, allows=99):
        self.allows, self.asked, self.counted, self._lock = allows, 0, 0, threading.Lock()

    def before(self, model):
        with self._lock:
            self.asked += 1
            if self.asked > self.allows:
                raise llm_call.Refused("over the budget (NTC1 test)")

    def after(self, token, litellm, response, exc):
        with self._lock:
            self.counted += 1


@pytest.fixture
def guard():
    installed: list = []

    def install(**kw):
        g = Guard(**kw)
        installed.append((g, llm_call.set_guard(g)))
        return g
    yield install
    for _g, previous in reversed(installed):
        llm_call.set_guard(previous)


def _respond(model: Model, conn, signal=None):
    agent = _agent(conn, autonomy=AutonomyConfig(default="non_disruptive"))
    with patch("litellm.completion", side_effect=model.completion), \
            patch("glorfindel.detectors.detector_for", return_value=LogAnalytics(fail=False)):
        final = agent.respond(corroborated.proven(signal or _ransomware()))
    return final, agent


def _asks(debug_line=None):
    return (debug_line or _debug()[-1])["decision_asks"]


# ── 1. Asked again, twice at most ────────────────────────────────────────────────────────────────

def test_an_answer_without_the_tool_then_with_it_is_a_decision_two_calls_counted(guard):
    """M10016, M10017: prose, then the tool — the snapshot decided runs, and the guard was asked and counted both calls."""
    g, model, conn = guard(), Model(_prose(), _tool("snapshot", 0.95)), Recorder()
    final, _ = _respond(model, conn)
    assert conn.writes() == ["snapshot"] and final["outcome"]["executed"] is True
    assert len(model.calls) == 2 and (g.asked, g.counted) == (2, 2)
    # The same call, word for word.
    assert model.calls[0] == model.calls[1]
    [entry] = _asks()
    assert entry["asks"] == 2 and entry["finish_reasons"] == ["stop", "tool_calls"]
    assert entry["recovered"] is True and entry["stopped"] == ""


def test_three_answers_without_the_tool_escalate_and_no_fourth_call_is_made(guard):
    """M10018: bounded — three calls in all, nothing done, a card for a human."""
    g, model, conn = guard(), Model(_prose()), Recorder()
    final, _ = _respond(model, conn)
    assert len(model.calls) == 3 and (g.asked, g.counted) == (3, 3)
    assert conn.writes() == [] and final["outcome"]["executed"] is False and final["escalate"] is True
    assert len(_cards()) == 1
    [entry] = _asks()
    assert entry["asks"] == 3 and entry["finish_reasons"] == ["stop"] * 3 and entry["recovered"] is False


def test_a_guard_that_refuses_the_ask_again_escalates_and_nothing_more_is_called(guard):
    """M10017: the budget reached between the two — the ask again is refused before it is made, no other is tried."""
    g, model, conn = guard(allows=1), Model(_prose(), _tool()), Recorder()
    final, _ = _respond(model, conn)
    assert len(model.calls) == 1 and (g.asked, g.counted) == (2, 1)
    assert conn.writes() == [] and final["escalate"] is True and len(_cards()) == 1
    [entry] = _asks()
    assert entry["asks"] == 1 and entry["stopped"] == "refused"        # the refused one was never made


@pytest.mark.parametrize("arguments", ["{not json", "[]", json.dumps({"reasoning": "no action"})])
def test_a_tool_call_that_cannot_be_read_is_never_asked_again(guard, arguments):
    """M10018: the tool is there — read, and escalated, as before; one call."""
    g, model, conn = guard(), Model(_tool(arguments=arguments), _tool()), Recorder()
    final, _ = _respond(model, conn)
    assert len(model.calls) == 1 and g.counted == 1
    assert conn.writes() == [] and final["escalate"] is True
    assert _asks() == [{"asks": 1, "finish_reasons": ["tool_calls"], "models": [model.calls[0]["model"]],
                        "recovered": False, "without_tool": [], "stopped": ""}]


def test_the_breaker_in_dollars_counts_each_ask(tmp_path):
    """The real guard (glorfindel/model_budget.py): a recovered decision is two calls of its bucket, two costs."""
    from tests.unit.test_model_budget import _decide, _det, _ledger
    from glorfindel.decision_queue import DecisionGate, decide_or_card
    ledger = _ledger(tmp_path)
    try:
        model = Model(_prose(), _tool("no_action", 0.9))
        with patch("litellm.completion", side_effect=model.completion), \
                patch("litellm.completion_cost", return_value=0.01):
            state, _why, _wait = decide_or_card(_det(), _decide, DecisionGate(), budget=ledger)
    finally:
        llm_call.set_guard(None)
    count = json.loads((tmp_path / "model_budget.json").read_text())
    assert state["action"] == "no_action" and len(model.calls) == 2
    assert count["calls"]["real"] == 2 and count["spent"]["real"] == pytest.approx(0.02)


def test_a_first_call_that_fails_is_the_caller_s_and_one_that_fails_asked_again_escalates(guard):
    failed = Model(RuntimeError("timeout (NTC1 test)"))
    with pytest.raises(RuntimeError, match="timeout"):
        decision_call.ask(SimpleNamespace(completion=failed.completion), "security_decision", model="m/x")
    assert len(failed.calls) == 1
    model, conn = Model(_prose(), RuntimeError("timeout (NTC1 test)")), Recorder()
    final, _ = _respond(model, conn)
    assert len(model.calls) == 2 and conn.writes() == [] and final["escalate"] is True
    [entry] = _asks()
    assert entry["asks"] == 2 and entry["stopped"] == "RuntimeError" and len(entry["without_tool"]) == 1


def test_a_confirming_draw_is_asked_again_too(guard):
    """D-1: a disruptive action is drawn again; a draw in prose, asked again, agrees — the isolation runs."""
    tool = _tool("isolate_vm", 0.95)
    g, model, conn = guard(), Model(tool, _prose(), tool), Recorder()
    final, _ = _respond(model, conn)
    assert conn.writes() == ["isolate_vm"], final.get("escalation_reason")
    assert len(final["decision_draws"]) == 3 and len(model.calls) == 4 and g.counted == 4
    assert sorted(e["asks"] for e in _asks()) == [1, 1, 2]


def test_a_confirming_draw_that_stays_without_the_tool_holds_the_action(guard):
    guard()
    model, conn = Model(_tool("isolate_vm", 0.95), _prose()), Recorder()
    final, _ = _respond(model, conn)
    assert conn.writes() == [] and final["held_by"] == "agreement"
    assert len(model.calls) == 1 + 2 * 3


# ── 2. What is written ───────────────────────────────────────────────────────────────────────────

def test_the_debug_line_keeps_two_hundred_characters_and_nothing_else_does(guard):
    """The model's words: on the debug line, bounded and printable; never in the memory nor on the card."""
    guard()
    model = Model(_prose("\x1b[31mI would\x07 isolate\n" + "y" * 500))
    _final, agent = _respond(model, Recorder())
    [entry] = _asks()
    assert [w["finish_reason"] for w in entry["without_tool"]] == ["stop"] * 3
    for w in entry["without_tool"]:
        assert len(w["text"]) == 200 and w["text"].isprintable() and "I would" in w["text"]
    assert "yyyy" not in json.dumps(agent.memory.stored, default=str)
    assert "yyyy" not in json.dumps(_cards(), default=str)


def test_the_finish_reason_is_a_plain_word_or_unknown():
    for raw, said in (("stop", "stop"), ("end_turn", "end_turn"), (None, "unknown"), ("<b>x</b>", "unknown"),
                      ("s" * 41, "unknown"), (3, "unknown")):
        assert decision_call.finish_reason(_prose(finish=raw)) == said
    assert decision_call.finish_reason(SimpleNamespace(choices=[])) == "unknown"
    assert decision_call._text(_prose([{"type": "text", "text": "a"}, {"type": "thinking"}, 3])) == "a "


def test_the_tokens_of_every_ask_are_counted_and_the_calls_made_too(guard):
    from glorfindel.decision_queue import calls_made
    guard()
    model = Model(_prose(), _tool("no_action", 0.9))
    final, _ = _respond(model, Recorder())
    assert final["llm_usage"]["input_tokens"] == 200 and final["llm_usage"]["output_tokens"] == 20
    assert calls_made(_ransomware(), {"decision_model": "m/x", "decision_asks": [{"asks": 2}]}, 3) == 2
    assert calls_made(_ransomware(), {"decision_model": "m/x", "decision_draws": [{}, {}, {}],
                                      "decision_asks": [{"asks": 1}, {"asks": 3}, {"asks": 1}]}, 3) == 5
    assert calls_made(_ransomware(), {"decision_model": "m/x"}, 3) == 1
    for odd in (None, "x", [None, {"asks": "3"}, {"asks": True}, {}]):
        assert decision_call.asked_again(odd) == 0


# ── 3. The harness ───────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def smoke():
    spec = importlib.util.spec_from_file_location("llm_smoke_ntc1", ROOT / "scripts" / "llm_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _harness(smoke, monkeypatch, model):
    monkeypatch.setattr("litellm.completion", model.completion)
    monkeypatch.setattr("litellm.completion_cost", lambda completion_response, model: 0.01)
    return smoke._run_one("anthropic/claude-test", 1, {"caution"})


def test_the_harness_counts_a_recovered_decision_as_read_and_says_it(smoke, monkeypatch, tmp_path, capsys):
    """M10016: the first run in prose, then the tool — read (INTEGRATION full), the ask again said; the
    attestation keeps the count and the reasons, never the model's words."""
    res = _harness(smoke, monkeypatch, Model(_prose(), _tool("no_action", 0.9)))
    assert res["slots"] > 1 and res["integration"] == res["slots"]
    out = capsys.readouterr().out
    assert (f"Asked again: 1/{res['slots']} runs needed a call asked again (the answer had no tool call); "
            "1 of them gave a decision.") in out
    calls = res["measure"]["calls"]
    assert [c["role"] for c in calls].count("reask") == 1
    assert [c["role"] for c in calls].count("decision") == res["slots"]
    assert res["measure"]["all"]["reasks"] == 1 and "(1 asked again)" in out
    first = res["cases"][0]["slots"][0]
    assert first["asks"] == [2] and first["finish_reasons"] == [["stop", "tool_calls"]]
    lock = tmp_path / "lock.txt"
    lock.write_text("litellm==1\n")
    att = json.dumps(smoke.harness_pass([res], 1, lock))
    assert '"asks": [2]' in att and "I would isolate" not in att and "I would isolate" not in json.dumps(res)
    assert "I would isolate" not in out


def test_the_harness_says_a_run_that_stayed_without_a_decision(smoke, monkeypatch, capsys):
    res = _harness(smoke, monkeypatch, Model(_prose(), _prose(), _prose(finish="length"), _tool("no_action", 0.9)))
    assert res["integration"] == res["slots"] - 1
    lost = res["cases"][0]["slots"][0]
    assert lost["action"] == "<no-tool-call>" and lost["asks"] == [3]
    assert lost["finish_reasons"] == [["stop", "stop", "length"]]
    assert "; 0 of them gave a decision." in capsys.readouterr().out


def test_a_harness_where_every_answer_had_its_tool_says_zero(smoke, monkeypatch, capsys):
    res = _harness(smoke, monkeypatch, Model(_tool("no_action", 0.9)))
    out = capsys.readouterr().out
    assert f"Asked again: 0/{res['slots']} runs needed a call asked again (the answer had no tool call)." in out
    assert "asked again)" not in out and res["measure"]["all"]["reasks"] == 0


# ── 4. The status of Imladris ────────────────────────────────────────────────────────────────────

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def _entry(without=0, recovered=False):
    return {"asks": without + 1, "finish_reasons": [], "recovered": recovered, "stopped": "",
            "without_tool": [{"finish_reason": "stop", "text": "never said"}] * without}


def _debug_file(root, name, *records, age_h=0.0):
    d = root / "glorfindel"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{name}_debug.jsonl"
    path.write_text("".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in records))
    at = (NOW - timedelta(hours=age_h)).timestamp()
    os.utime(path, (at, at))
    return path


def _record(hours, *asks):
    return {"timestamp": (NOW - timedelta(hours=hours)).isoformat(), "decision_asks": list(asks)}


def test_the_day_s_answers_without_the_tool_are_counted_with_those_recovered(tmp_path):
    _debug_file(tmp_path, "a", _record(1, _entry(1, True)), _record(2, _entry(0)), _record(30, _entry(3)),
                {"timestamp": NOW.isoformat()}, '{"decision_asks" broken', {"decision_asks": "x", "timestamp": "never"})
    _debug_file(tmp_path, "b", _record(23, _entry(3), _entry(2, True)))
    _debug_file(tmp_path, "old", _record(1, _entry(3)), age_h=25)            # not written for a day: not opened
    counts = decision_call.day_counts(NOW, tmp_path)
    assert counts == {"answers": 6, "draws": 3, "recovered": 2, "unread": 0}
    assert decision_call.status_line(counts) == ("  ⚠ answers without the decision tool in 24 h: 6, in 3 draw(s) — "
                                                 "2 recovered by asking again, 1 not")
    assert decision_call.day_counts(NOW, tmp_path / "none") == {"answers": 0, "draws": 0, "recovered": 0, "unread": 0}


def test_the_status_line_marks_what_was_lost_or_not_read(tmp_path):
    line = decision_call.status_line
    assert line({"answers": 0, "draws": 0, "recovered": 0, "unread": 0}) == (
        "  ✓ answers without the decision tool in 24 h: 0")
    assert line({"answers": 1, "draws": 1, "recovered": 1, "unread": 0}).startswith("  · ")
    path = _debug_file(tmp_path, "a", _record(1, _entry(1)))
    link = path.with_name("b_debug.jsonl")
    link.symlink_to(path)                                                     # never followed (channel_reader)
    counts = decision_call.day_counts(NOW, tmp_path)
    assert counts["unread"] == 1 and counts["answers"] == 1
    assert line(counts).startswith("  ⚠ ") and line(counts).endswith("(1 debug file(s) not read)")


_SSH = '''#!/bin/bash
case "${@: -1}" in *--show*) cat > /dev/null; exit 0;; esac
cd "$FAKE_VM_HOME" && exec bash -c "${@: -1}"
'''
_DOCKER = '''#!/bin/bash
if [ "$*" = "exec eregion-watch python -m glorfindel.decision_call" ]; then
  [ -n "$FAKE_WATCH_DOWN" ] && { echo "No module named glorfindel.decision_call" >&2; exit 1; }
  cd "$FAKE_VM_HOME" && exec "$FAKE_PYTHON" -m glorfindel.decision_call
fi
case "$1" in inspect) echo "running since 2026-12-10T08:00:00Z";; exec) echo 0;; esac
exit 0
'''


@pytest.mark.parametrize("down", [False, True])
def test_status_sh_says_them_below_the_failed_decisions(tmp_path, down):
    bin_dir, vm = tmp_path / "bin", tmp_path / "vm"
    bin_dir.mkdir()
    (vm / "eregion").mkdir(parents=True)
    for name, text in (("ssh", _SSH), ("docker", _DOCKER), ("az", "#!/bin/sh\nexit 0\n"), ("curl", "#!/bin/sh\nexit 0\n")):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    path = _debug_file(vm / "runs", "watch-a", {"timestamp": datetime.now(timezone.utc).isoformat(),
                                                "decision_asks": [_entry(1, True)]})
    os.utime(path)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOST_IP": "203.0.113.9",
           "HOME": str(vm), "FAKE_VM_HOME": str(vm), "FAKE_PYTHON": sys.executable, "PYTHONPATH": str(ROOT),
           "HOST_BACKUPS": str(tmp_path / "backups")}
    if down:
        env["FAKE_WATCH_DOWN"] = "1"
    res = subprocess.run(["bash", str(STATUS)], env=env, capture_output=True, text=True, timeout=120, cwd=tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    lines = res.stdout.splitlines()
    at = next(i for i, x in enumerate(lines) if "failed decisions in 24 h" in x)
    assert lines[at + 1] == ("  ⚠ answers without the decision tool in 24 h: ? (the watch did not answer, or its image "
                             "predates NTC1)" if down else
                             "  · answers without the decision tool in 24 h: 1, in 1 draw(s) — 1 recovered by asking "
                             "again, 0 not")
    assert "never said" not in res.stdout
