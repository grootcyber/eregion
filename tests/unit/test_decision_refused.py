"""RFS1 (#2183) — a decision the provider refused, or cut, decides nothing; after a refusal, one other model is asked.

On 22/12 a third of the harness's calls ended in `content_filter`: LiteLLM's word for `stop_reason: refusal`. Some
came in the middle of the tool call, and what was left of its arguments was read as a decision. The answers here are
what LiteLLM builds: the provider's HTTP body, replayed through LiteLLM's own transformation (`_anthropic`) — an
object made by hand is what NTC1 missed. No call reaches Azure nor a provider.

Through the real graph (tests/unit/test_dependency_failures.py: a recording connector in place of Azure). Mutants
M10027–M10034 (`scripts/mutants/RFS1.py`).
"""
# ruff: noqa: F811 — pytest fixtures imported, then named as arguments
from __future__ import annotations

import json
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from eregion_core import llm_call, models
from glorfindel import decision_call, decision_refusal, escalations, learned_threshold as lt
from glorfindel.config import AutonomyConfig
from tests.unit import corroborated, js_engine
from tests.unit.test_decision_asked_again import (  # noqa: F401 — the set-up, and the guard's stand-in
    NOW, ROOT, _debug_file, _entry, _record, guard, hermetic, smoke,
)
from tests.unit.test_dependency_failures import RID, LogAnalytics, Recorder, _cards, _debug, _ransomware

FIRST = "anthropic/claude-sonnet-5-5"
OTHER = "anthropic/claude-sonnet-5"
HOSTILE = "<img src=x onerror=alert(1)>"

pytestmark = pytest.mark.usefixtures("rules_without_ceiling")


def _arguments(action="isolate_vm", confidence=0.95) -> dict:
    return {"reasoning": f"{action}.", "confidence": confidence, "action": action, "reversible": True,
            "explanation": f"{action} recommended.", "escalate": False, "escalation_reason": "", "suggested_steps": []}


def _anthropic(stop: str, *content: dict, category: str | None = None):
    """What `litellm.completion` returns for this body of the provider's: its own transformation, no call made."""
    import httpx
    import litellm
    from litellm.llms.anthropic.chat.transformation import AnthropicConfig
    body = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude", "content": list(content),
            "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 10}}
    if category is not None:        # LiteLLM 1.114.2 carries it to the message (1.100.4 dropped it)
        body["stop_details"] = {"type": "refusal", "category": category, "explanation": "said"}
    return AnthropicConfig().transform_response(
        model="claude", raw_response=httpx.Response(200, json=body), model_response=litellm.ModelResponse(),
        logging_obj=MagicMock(), request_data={}, messages=[], optional_params={}, litellm_params={}, encoding=None,
        api_key="x", json_mode=False)


def _tool_use(arguments: dict) -> dict:
    return {"type": "tool_use", "id": "toolu_1", "name": "security_decision", "input": arguments}


@pytest.mark.parametrize("stop, category, refused, cut", [
    ("refusal", "cyber", True, False),
    ("refusal", None, True, False),
    ("max_tokens", None, False, True),
    ("model_context_window_exceeded", None, False, True),
    ("pause_turn", None, False, True),
    ("tool_use", None, False, False)])
def test_what_the_pinned_litellm_makes_of_each_stop_reason(stop, category, refused, cut):
    """DEP7: the locked LiteLLM's own reading of the provider's stop reasons, a tool call in each answer — a raise that
    renames one fails here, not in service."""
    answer = _anthropic(stop, _tool_use(_arguments()), category=category)
    assert decision_call.has_tool_call(answer)
    assert (decision_call.refused(answer), decision_call.cut(answer)) == (refused, cut)
    assert decision_call.refusal_category(answer) == (category or "")


def _decision(action="isolate_vm", confidence=0.95, stop="tool_use"):
    return _anthropic(stop, _tool_use(_arguments(action, confidence)))


def _refusal(shape="readable", category=None):
    """A refused turn: a whole tool call, a call cut in its arguments, or nothing at all."""
    if shape == "empty":
        return _anthropic("refusal", category=category)
    answer = _anthropic("refusal", _tool_use(_arguments()), category=category)
    if shape == "cut":
        answer.choices[0].message.tool_calls[0].function.arguments = '{"reasoning": "isolate", "confid'
    return answer


def _prose():
    return _anthropic("end_turn", {"type": "text", "text": "I would isolate this machine."})


class Provider:
    """Each model's answers in turn, the last one repeated; an exception is raised."""

    def __init__(self, **answers):
        self.answers = {FIRST: list(answers.get("first", ())), OTHER: list(answers.get("other", ()))}
        self.calls, self._lock = [], threading.Lock()

    def completion(self, **kw):
        with self._lock:
            self.calls.append(kw)
            mine = self.answers.get(kw["model"])
            assert mine, f"{kw['model']} was not to be called"
            answer = mine.pop(0) if len(mine) > 1 else mine[0]
        if isinstance(answer, BaseException):
            raise answer
        return answer

    @property
    def models(self):
        return [c["model"] for c in self.calls]


def _respond(provider, conn, model=FIRST, signal=None, law=None):
    from glorfindel.agent import GlorfindelAgent
    agent = GlorfindelAgent(connector=conn, memory_path="unused", incidents_path="incidents.jsonl", model=model,
                            dry_run=False, autonomy=AutonomyConfig(default="non_disruptive"), autonomy_default=None,
                            readiness_gate=lambda vm, rid, configured: (configured, {}))
    with patch("litellm.completion", side_effect=provider.completion), \
            patch("glorfindel.detectors.detector_for", return_value=law or LogAnalytics(fail=False)):
        final = agent.respond(corroborated.proven(signal or _ransomware()))
    return final, agent


def _asks():
    return _debug()[-1]["decision_asks"]


def _nothing_done(final, conn):
    assert conn.writes() == [] and final["outcome"]["executed"] is False and final["escalate"] is True
    [card] = _cards()
    return card


# ── 1. What LiteLLM gives, and what is read of it ────────────────────────────────────────────────

def test_the_library_gives_a_refused_turn_with_a_tool_call_that_reads():
    """The shape of 22/12, from the provider's body: `refusal` in the middle of the call is `content_filter` with a
    `tool_calls` whose arguments parse. LiteLLM makes a decision of it; Glorfindel must not."""
    answer = _refusal()
    assert answer.choices[0].finish_reason == "content_filter"
    assert json.loads(answer.choices[0].message.tool_calls[0].function.arguments)["action"] == "isolate_vm"
    assert decision_call.has_tool_call(answer) and decision_call.refused(answer)
    assert _decision(stop="max_tokens").choices[0].finish_reason == "length"
    assert decision_call.cut(_decision(stop="max_tokens"))
    assert not decision_call.stopped_answer(_decision()) and not decision_call.stopped_answer(_prose())


@pytest.mark.parametrize("shape", ["readable", "cut", "empty"])
def test_a_refused_answer_is_never_read_and_the_fallback_is_asked_once(guard, shape):
    """M10028: the refused call said « isolate_vm » at 0.95; the fallback says snapshot — the snapshot runs."""
    g, conn = guard(), Recorder()
    provider = Provider(first=[_refusal(shape)], other=[_decision("snapshot")])
    final, _ = _respond(provider, conn)
    assert conn.writes() == ["snapshot"] and final["outcome"]["executed"] is True
    assert provider.models == [FIRST, OTHER] and (g.asked, g.counted) == (2, 2)
    # The same question, word for word: the same messages, the same tool.
    first, other = provider.calls
    assert other["messages"] == first["messages"] and other["tools"] == first["tools"]
    assert final["decision_model"] == OTHER == _debug()[-1]["decision_model"]
    [entry] = _asks()
    assert entry == {"asks": 2, "finish_reasons": ["content_filter", "tool_calls"], "models": [FIRST, OTHER],
                     "recovered": False, "without_tool": [], "stopped": "",
                     "refusal": {"category": "", "fallback": "decided"}}


def test_an_isolation_of_the_fallback_runs_after_its_confirming_draws(guard):
    """D-1 unchanged: each draw asked to the default model first."""
    guard()
    conn, provider = Recorder(), Provider(first=[_refusal(), _decision()], other=[_decision()])
    final, _ = _respond(provider, conn)
    assert conn.writes() == ["isolate_vm"], final.get("escalation_reason")
    assert provider.models[:2] == [FIRST, OTHER] and sorted(provider.models[2:]) == [FIRST, FIRST]


@pytest.mark.parametrize("shape", ["readable", "cut", "empty"])
def test_two_refusals_go_to_a_human_and_no_third_model_is_asked(guard, shape):
    """M10027, M10029: both refuse, both with « isolate_vm » in the call: a card that says it, two calls."""
    guard()
    conn, provider = Recorder(), Provider(first=[_refusal(shape)], other=[_refusal(shape)])
    final, _ = _respond(provider, conn)
    card = _nothing_done(final, conn)
    assert provider.models == [FIRST, OTHER] and final["action"] == ""
    assert card["reason"] == (f"No decision: {FIRST} refused to answer, and {OTHER}, asked once in its place, refused "
                              "too — human review required.")
    assert card["refusal"]["said"] == (f"no decision: refused by {FIRST}; {OTHER}, asked once in its place, refused too")
    assert card["refusal"]["decided"] == "" and _asks()[0]["refusal"]["fallback"] == "refused"


def test_an_answer_cut_at_its_length_is_never_a_decision_nor_asked_again(guard):
    """M10030: `max_tokens` with a call that reads — an escalation, one call, no other model."""
    guard()
    conn, provider = Recorder(), Provider(first=[_decision(stop="max_tokens")])
    final, _ = _respond(provider, conn)
    card = _nothing_done(final, conn)
    assert provider.models == [FIRST] and "cut before its end" in card["reason"] and FIRST in card["reason"]
    assert "refusal" not in card and _asks()[0]["finish_reasons"] == ["length"]


@pytest.mark.parametrize("answer, became, words", [
    (_decision(stop="max_tokens"), "cut", "was cut before its end"),
    (_prose(), "no_tool", "answered without the decision tool"),
    (RuntimeError("timeout (RFS1 test)"), "failed", "in its place failed"),
])
def test_a_fallback_that_gives_no_decision_goes_to_a_human(guard, answer, became, words):
    """Cut, in prose or failed, the fallback is asked once; the refused call beside it is still not read."""
    guard()
    conn, provider = Recorder(), Provider(first=[_refusal()], other=[answer])
    final, _ = _respond(provider, conn)
    card = _nothing_done(final, conn)
    assert provider.models == [FIRST, OTHER] and words in card["reason"] and OTHER in card["reason"]
    [entry] = _asks()
    assert entry["refusal"]["fallback"] == became and entry["asks"] == 2


def test_the_guard_can_refuse_the_fallback_which_is_then_never_called(guard):
    """M10031: the budget reached between the two — an escalation, the fallback neither called nor counted."""
    g, conn = guard(allows=1), Recorder()
    provider = Provider(first=[_refusal()], other=[_decision()])
    final, _ = _respond(provider, conn)
    card = _nothing_done(final, conn)
    assert provider.models == [FIRST] and (g.asked, g.counted) == (2, 1)
    [entry] = _asks()
    assert entry["asks"] == 1 and entry["models"] == [FIRST] and entry["refusal"]["fallback"] == "budget"
    assert "the guard on the model's cost refused the call" in card["reason"]


def test_the_breaker_in_dollars_counts_the_fallback_at_its_own_price(tmp_path):
    """M10031: the real guard (glorfindel/model_budget.py) — two calls of the bucket, each model at its price."""
    from glorfindel.agent import decide
    from glorfindel.decision_queue import DecisionGate, calls_made, decide_or_card
    from tests.unit.test_agent_nodes import _state as state_of
    from tests.unit.test_model_budget import _det, _ledger
    provider = Provider(first=[_refusal()], other=[_decision("no_action", 0.9)])
    ledger = _ledger(tmp_path)

    def run(data, **kw):
        return decide(state_of(signal=data), model=FIRST, autonomy=AutonomyConfig(default="non_disruptive"), **kw)

    def price(completion_response=None, model="", **kw):
        return {FIRST: 0.01, OTHER: 0.05}[model]
    try:
        with patch("litellm.completion", side_effect=provider.completion), patch("litellm.completion_cost", side_effect=price):
            state, _why, _wait = decide_or_card(_det(), run, DecisionGate(), budget=ledger)
    finally:
        llm_call.set_guard(None)
    count = json.loads((tmp_path / "model_budget.json").read_text())
    assert state["action"] == "no_action" and provider.models == [FIRST, OTHER]
    assert count["calls"]["real"] == 2 and count["spent"]["real"] == pytest.approx(0.06)
    assert calls_made(_det(), state, 3) == 2


def test_a_model_that_is_not_in_the_table_has_no_fallback(guard):
    guard()
    model = "openai/gpt-5"
    conn, provider = Recorder(), Provider()
    provider.answers[model] = [_refusal()]
    final, _ = _respond(provider, conn, model=model)
    card = _nothing_done(final, conn)
    assert provider.models == [model] and f"no fallback model is set for {model}" in card["reason"]


def test_the_table_names_the_default_model_and_ends_there():
    assert models.REFUSAL_FALLBACK == {FIRST: OTHER} and models.DEFAULT_LLM_MODEL == FIRST
    assert models.refusal_fallback(OTHER) == "" == models.refusal_fallback("") == models.refusal_fallback(None)


@pytest.mark.parametrize("category, asked", [
    ("cyber", True), ("frontier_llm", True), ("", True), (None, True),
    ("bio", False), ("a sentence, not a word", False)])
def test_a_refusal_of_another_category_goes_to_a_human(guard, category, asked):
    """M10032: only the categories the provider documents a fallback for; one unsaid is asked, one unread is not."""
    guard()
    conn, provider = Recorder(), Provider(first=[_refusal(category=category)], other=[_decision("snapshot")])
    final, _ = _respond(provider, conn)
    assert provider.models == ([FIRST, OTHER] if asked else [FIRST])
    known = "unreadable" if category and " " in category else category or ""
    assert _asks()[0]["refusal"]["category"] == known
    if asked:
        assert conn.writes() == ["snapshot"]
        assert final["escalate"] is False
    else:
        card = _nothing_done(final, conn)
        assert f"a refusal of category {known} is not asked to another model" in card["reason"]


# ── 2. The confirming draws, NTC1, the bound ─────────────────────────────────────────────────────

def test_a_confirming_draw_refused_by_both_holds_the_isolation(guard):
    """M10027: D-1 — the refused draws said « isolate_vm », readable: no vote of theirs is counted."""
    guard()
    conn, provider = Recorder(), Provider(first=[_decision(), _refusal()], other=[_refusal()])
    final, _ = _respond(provider, conn)
    assert conn.writes() == [] and final["held_by"] == "agreement"
    assert sorted(provider.models) == sorted([FIRST] * 3 + [OTHER] * 2)
    [card] = _cards()
    assert card["refusal"]["decided"] == FIRST and card["refusal"]["draws"] == 2
    assert "2 of 2 confirming draw(s) refused by" in card["refusal"]["said"]
    assert "2 without a decision" in card["refusal"]["said"]


def test_a_confirming_draw_refused_then_answered_by_the_fallback_agrees(guard):
    guard()
    conn, provider = Recorder(), Provider(first=[_decision(), _refusal(), _decision()], other=[_decision()])
    final, _ = _respond(provider, conn)
    assert conn.writes() == ["isolate_vm"], final.get("escalation_reason")
    assert sorted(provider.models) == sorted([FIRST] * 3 + [OTHER])
    assert final["decision_model"] == FIRST                      # the decision's, not a draw's
    [card] = _cards()
    assert card["refusal"]["fallback"] == OTHER and f"1 answered by {OTHER}" in card["refusal"]["said"]


def test_an_answer_without_the_tool_is_asked_again_and_a_refusal_then_ends_it(guard):
    """NTC1 as it was for `stop`; a refusal at any ask goes to the fallback, never back to the model.
    Four calls at most in a draw."""
    guard()
    conn, provider = Recorder(), Provider(first=[_prose(), _prose(), _refusal()], other=[_decision("snapshot")])
    final, _ = _respond(provider, conn)
    assert provider.models == [FIRST] * 3 + [OTHER] and len(provider.calls) == decision_call.MAX_CALLS
    assert conn.writes() == ["snapshot"]
    [entry] = _asks()
    assert entry["asks"] == 4 and entry["recovered"] is False and len(entry["without_tool"]) == 2
    from glorfindel.decision_queue import calls_made
    assert calls_made(_ransomware(), final, 3) == 4


def test_prose_alone_never_reaches_the_fallback(guard):
    guard()
    conn, provider = Recorder(), Provider(first=[_prose()])
    final, _ = _respond(provider, conn)
    card = _nothing_done(final, conn)
    assert provider.models == [FIRST] * 3 and "refusal" not in card and "refusal" not in _asks()[0]


# ── 3. What is said: the card, the memory, the dossier, each place escaped ───────────────────────

def test_the_card_says_which_model_decided_and_the_memory_knows_nothing_of_it(guard):
    guard()
    conn, provider = Recorder(), Provider(first=[_refusal(category="cyber")], other=[_decision("snapshot")])
    _final, agent = _respond(provider, conn)
    refusals = [c["refusal"] for c in _cards()]
    assert refusals and all(r["said"] == f"decided by {OTHER} after a refusal of {FIRST} (category cyber)"
                            for r in refusals)
    assert (refusals[0]["refused"], refusals[0]["decided"]) == (FIRST, OTHER)
    assert "refus" not in json.dumps(agent.memory.stored, default=str)
    fact = next(f for f in _dossier_facts(_final) if f["code"] == "F6d" and f["id"] == "model")
    assert fact["dit"] == f"model {OTHER} (decided by {OTHER} after a refusal of {FIRST} (category cyber))"
    assert fact["valeurs"]["refus"]["refused"] == FIRST


def _dossier_facts(state):
    from glorfindel import dossier_local
    return dossier_local._decision_facts(state, "real", "", "2026-12-22T12:00:00+00:00")


def test_without_a_refusal_the_card_is_as_it_was(guard):
    guard()
    conn, provider = Recorder(), Provider(first=[_decision("snapshot")])
    final, _ = _respond(provider, conn)
    assert all("refusal" not in c for c in _cards()) and decision_refusal.card_field(final) is None
    assert decision_refusal.card_field({}) is None and decision_refusal.card_field({"decision_asks": "x"}) is None


def _record_card(refusal=None, **kw):
    return escalations.record(signal_id=kw.pop("signal_id", "s1"), resource_id=RID, action="isolate_vm",
                              escalation_type="low_confidence", reason=kw.pop("reason", "held"), confidence=0.5,
                              rule_name="r", refusal=refusal, **kw)


def test_a_card_that_folds_says_when_nobody_decided_any_more():
    said = {"refused": FIRST, "category": "", "decided": "", "fallback": "", "draws": 1, "of": 1, "said": "no decision: x"}
    cid = _record_card()
    assert _record_card(said, signal_id="s2", reason="No decision: x") == cid
    card = escalations.card_of(cid)
    assert card["refusal"] == said and card["reason"] == "No decision: x"
    assert decision_refusal.newly_undecided(card, said) is False           # said already
    assert decision_refusal.newly_undecided(card, {**said, "decided": OTHER}) is False


def test_the_console_the_bot_and_the_cli_say_it_through_their_escaping():
    from glorfindel import bot, cli
    refusal = {"said": f"decided by {HOSTILE} [red] **x** after a refusal"}
    js = (ROOT / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    run = js_engine.take(js, "_attr", "_refusalNote")
    out = json.loads(js_engine.run(run + f"\nemit(JSON.stringify([_refusalNote({json.dumps({'refusal': refusal})}),"
                                   " _refusalNote({}), _refusalNote({refusal: null}), _refusalNote({refusal: 'x'})]));"))
    assert "<img" not in out[0] and "&lt;img" in out[0] and out[1:] == ["", "", ""]
    assert "_refusalNote(e)" in js[js.index("function _cardBody("):js.index("function _refusalNote(")]
    card = escalations.card_of(_record_card(refusal))
    fields = {name: value for name, value, _inline in bot._embed_body(card)[1]}
    assert "after a refusal" in fields["Model"] and "**x**" not in fields["Model"]
    with cli.console.capture() as cap:
        cli._render_escalation(card)
    assert "[red]" in cap.get() and "Model" in cap.get()
    plain = {k: v for k, v in card.items() if k != "refusal"}
    assert "Model" not in {f[0] for f in bot._embed_body(plain)[1]}


# ── 4. The learned threshold: one model's verdicts never loosen the other's ──────────────────────

BRUTE = {"ttp": "T1110", "event": "detection"}


def _judged(n, bench=True, **extra):
    from tests.unit.test_learned_threshold import _card, _write
    _write([_card(bench=bench, **extra) for _ in range(n)])


def test_a_lowering_accepted_never_applies_to_the_fallback_model():
    """M10033: isolate_vm lowered to 0.6 by a human on the verdicts of the default model; the fallback at 0.65."""
    _judged(60)
    [cid] = lt.passe()["cartes"]
    lt.accept(cid, "the bench says so")
    lowered = lt.for_decision("isolate_vm", BRUTE, 0.7)
    assert float(lowered) == 0.6
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7, other=True)) == 0.7
    ours = decision_call.Asked([_decision()], 1, models=[FIRST])
    theirs = decision_call.Asked([_refusal(), _decision()], 2, models=[FIRST, OTHER], fallback="decided")
    assert float(decision_refusal.draw_threshold(lowered, ours)) == 0.6
    assert float(decision_refusal.draw_threshold(lowered, theirs)) == 0.7
    assert decision_refusal.draw_threshold(0.7, theirs) == 0.7


@pytest.mark.parametrize("answers, model, held", [
    ({"first": [_decision(confidence=0.65)]}, FIRST, False),
    ({"first": [_refusal(), _decision(confidence=0.65)], "other": [_decision(confidence=0.65)]}, OTHER, True)])
def test_decide_holds_the_fallback_at_the_base_where_the_default_model_passes(guard, answers, model, held):
    """M10033, through `decide`."""
    from glorfindel.agent import decide
    from tests.unit.test_agent_nodes import _state
    guard()
    _judged(60)
    lt.accept(lt.passe()["cartes"][0], "the bench says so")
    provider = Provider(**answers)
    state = _state()
    state["signal"]["ttp"] = "T1110"
    with patch("litellm.completion", side_effect=provider.completion):
        out = decide(state, model=FIRST, autonomy=AutonomyConfig(default="non_disruptive"))
    assert out["decision_model"] == model
    assert (out.get("held_by") == "confidence") is held, out.get("escalation_reason")


def test_a_raise_applies_to_both_and_only_a_wrong_of_the_fallback_teaches():
    field = {"refused": FIRST, "decided": OTHER, "fallback": OTHER, "said": "x"}
    _judged(60, refusal=field)
    assert lt.passe()["cartes"] == []                                     # sixty rights of the other model: nothing
    band = next(r for r in lt.table(escalations.all_escalations())["isolate_vm"] if r["band"] == "[0.6, 0.7)")
    assert (band["weight"], band["errors"], band["cards"]) == (0.0, 0.0, 0)
    _judged(60)
    _judged(8, bench=False, verdict="wrong", refusal=field)
    band = next(r for r in lt.table(escalations.all_escalations())["isolate_vm"] if r["band"] == "[0.6, 0.7)")
    assert band["weight"] == pytest.approx(60) and band["errors"] == pytest.approx(6.4)
    assert lt.passe()["cartes"] == []
    assert decision_refusal.learns({}, "right") == (True, True)
    assert decision_refusal.learns({"refusal": {"said": "x", "fallback": ""}}, "right") == (True, True)


# ── 5. The status ────────────────────────────────────────────────────────────────────────────────

def _refused_entry(became, reasons=("content_filter", "tool_calls")):
    return {"asks": len(reasons), "finish_reasons": list(reasons), "models": [FIRST, OTHER], "recovered": False,
            "without_tool": [], "stopped": "", "refusal": {"category": "", "fallback": became}}


def test_the_day_s_refusals_are_counted_apart_from_the_answers_without_the_tool(tmp_path):
    cut = {**_entry(0), "finish_reasons": ["length"]}
    prose_then_refused = {**_refused_entry("decided"), "without_tool": [{"finish_reason": "stop", "text": "t"}]}
    _debug_file(tmp_path, "a", _record(1, _refused_entry("decided"), _refused_entry("refused")),
                _record(2, _entry(1, True), cut), _record(3, prose_then_refused), _record(30, _refused_entry("refused")))
    counts = decision_refusal.day_counts(NOW, tmp_path)
    assert counts == {"refused": 3, "decided": 2, "undecided": 1, "cut": 1, "unread": 0}
    assert decision_refusal.status_line(counts) == (
        "  ⚠ decisions refused by the model in 24 h: 3 draw(s) — 2 decided by the fallback model, 1 left without a "
        "decision; 1 answer(s) cut before their end, no decision read")
    assert decision_call.day_counts(NOW, tmp_path) == {"answers": 1, "draws": 1, "recovered": 1, "unread": 0}
    line = decision_refusal.status_line
    zero = {"refused": 0, "decided": 0, "undecided": 0, "cut": 0, "unread": 0}
    assert line(zero) == "  ✓ decisions refused by the model in 24 h: 0 draw(s)"
    assert line({**zero, "refused": 1, "decided": 1}).startswith("  · ")
    assert line({**zero, "unread": 1}).startswith("  ⚠ ") and line({**zero, "unread": 1}).endswith("not read)")


# ── 6. The harness ───────────────────────────────────────────────────────────────────────────────

def _harness(smoke, monkeypatch, provider):
    monkeypatch.setattr("litellm.completion", provider.completion)
    monkeypatch.setattr("litellm.completion_cost",
                        lambda completion_response, model: {FIRST: 0.01, OTHER: 0.05}[model])
    return smoke._run_one(FIRST, 1, {"caution"})


def test_the_harness_says_the_refusals_apart_and_which_model_decided(smoke, monkeypatch, tmp_path, capsys):
    """One draw taken by the fallback, one left without a decision — neither called « asked again »."""
    provider = Provider(first=[_refusal(), _refusal(), _decision("no_action", 0.9)],
                        other=[_decision("no_action", 0.9), _refusal()])
    res = _harness(smoke, monkeypatch, provider)
    out = capsys.readouterr().out
    n = res["slots"]
    assert res["integration"] == n - 1
    assert (f"Refusals   : 2/{n} draws refused by the model; 1 decided by the fallback model, 1 left without a "
            "decision (no category → decided ×1, no category → refused ×1).") in out
    assert f"Asked again: 0/{n} runs needed a call asked again" in out
    taken, lost, ours = _slots(res)[:3]
    assert taken["decided_by"] == [OTHER] and taken["models"] == [[FIRST, OTHER]] and taken["asks"] == [2]
    assert taken["finish_reasons"] == [["content_filter", "tool_calls"]]
    assert lost["decided_by"] == [""] and lost["action"] == "<no-tool-call>"
    assert ours["decided_by"] == [FIRST]
    assert res["measure"]["all"]["fallbacks"] == 2 and "(2 to the fallback model)" in out
    assert res["measure"]["all"]["cost_usd"] == pytest.approx(0.01 * n + 0.05 * 2)
    lock = tmp_path / "lock.txt"
    lock.write_text("litellm==1\n")
    att = json.dumps(smoke.harness_pass([res], 1, lock))
    assert f'"decided_by": ["{OTHER}"]' in att and "recommended" not in att


def test_the_harness_says_the_category_that_kept_the_fallback_from_being_asked(smoke, monkeypatch, tmp_path, capsys):
    """DEP7, the third H3 of 22/12: 40 draws lost without the attestation saying why. The category is written, in the
    output and in the attestation; the provider's explanation never is."""
    provider = Provider(first=[_refusal(category="general_harms"), _refusal(category="cyber"), _decision("no_action", 0.9)],
                        other=[_decision("no_action", 0.9)])
    res = _harness(smoke, monkeypatch, provider)
    out = capsys.readouterr().out
    assert "1 left without a decision (cyber → decided ×1, general_harms → category ×1)." in out
    assert [s["refusals"] for s in _slots(res)[:3]] == [
        [{"category": "general_harms", "fallback": "category"}], [{"category": "cyber", "fallback": "decided"}], [None]]
    lock = tmp_path / "lock.txt"
    lock.write_text("litellm==1\n")
    att = json.dumps(smoke.harness_pass([res], 1, lock))
    assert '"refusals": [{"category": "general_harms", "fallback": "category"}]' in att and '"said"' not in att


def _slots(res):
    return [s for c in res["cases"] for s in c["slots"]]


def test_the_harness_says_an_answer_cut_and_no_refusal(smoke, monkeypatch, capsys):
    res = _harness(smoke, monkeypatch, Provider(first=[_decision("no_action", 0.9, stop="max_tokens"),
                                                       _decision("no_action", 0.9)]))
    assert _slots(res)[0]["decided_by"] == [""] and res["integration"] == res["slots"] - 1
    assert (f"Refusals   : 0/{res['slots']} draws refused by the model; 1 answer(s) cut, never read as a decision."
            ) in capsys.readouterr().out


def _full_run(smoke, monkeypatch, tmp_path, answer):
    """The 18 cases, 3 runs, through `main` under 3 $ (what REFRESH=1 and the probe run): the cases with a clear
    technique isolate, so draw three times; the others draw once. `answer(n, action)`: what the n-th call to the
    default model gets. (exit code, the run of --json, whether a pass was written, the calls of each model)."""
    import sys
    calls, lock, now = {FIRST: 0, OTHER: 0}, threading.Lock(), {}
    shipped = smoke._state

    def state(ttp, *a, **kw):
        now["action"] = "snapshot" if ttp in ("", "T1136.001") else "isolate_vm"
        return shipped(ttp, *a, **kw)

    def completion(**kw):
        with lock:
            calls[kw["model"]] += 1
            n = calls[kw["model"]]
        return answer(n, now["action"]) if kw["model"] == FIRST else _decision(now["action"])
    monkeypatch.setattr(smoke, "_state", state)
    monkeypatch.setattr(smoke, "_launchable_ttps", lambda: set())
    monkeypatch.setattr("litellm.completion", completion)
    monkeypatch.setattr("litellm.completion_cost", lambda completion_response, model: 0.009)
    out, passed = tmp_path / "run.json", tmp_path / "pass.json"
    monkeypatch.setattr(sys, "argv", ["llm_smoke.py", "--model", FIRST, "--runs", "3", "--max-usd", "3",
                                      "--pass-out", str(passed), "--json", str(out)])
    code = smoke.main()
    [run] = json.loads(out.read_text())["models"]
    return code, run, passed.exists(), calls


def test_a_run_refused_as_on_the_22nd_of_december_goes_to_its_end(smoke, monkeypatch, tmp_path):
    """M10034: one call in three refused, as measured (42 of 126), each then decided by the fallback — 184 calls,
    more than the 162 of a run without a refusal: every case drawn, the pass written."""
    code, run, passed, calls = _full_run(smoke, monkeypatch, tmp_path,
                                         lambda n, action: _refusal() if n % 3 == 0 else _decision(action))
    assert calls == {FIRST: 138, OTHER: 46} and run["budget"]["calls"] == 184 > 162
    assert run["budget"]["max_calls"] == 324 and run["budget"]["stopped"] == "" and not run.get("stopped")
    assert run["integration"] == run["slots"] == len(smoke.SCENARIOS) * 3 == 54
    assert passed and code != 3


def test_the_bound_counts_the_fallback_of_a_model_that_has_one(smoke):
    """Every draw refused, then decided by the fallback, fits; a model without a fallback keeps its bound."""
    bound = smoke.hm.run_bound
    assert bound(18, 3, 3, FIRST) == 18 * 3 * 3 * 2 == 324
    assert bound(18, 3, 3, OTHER) == bound(18, 3, 3, "ollama/llama3.1") == bound(18, 3, 3) == 162


def test_the_bound_does_not_cover_every_draw_asked_four_times(smoke, monkeypatch, tmp_path):
    """The code's worst case, twice in prose then refused, on every draw: the run stops, says it, writes no pass."""
    code, run, passed, calls = _full_run(smoke, monkeypatch, tmp_path,
                                         lambda n, action: _prose() if decision_call.current_ask() < 3 else _refusal())
    assert code == 3 and not passed and run["budget"]["calls"] == sum(calls.values()) == 324
    assert run["stopped"] == "the bound of 324 call(s) reached"


def test_odd_answers_are_neither_refused_nor_cut():
    """A test's stand-in, a provider that says no reason: read as before."""
    for odd in (MagicMock(), SimpleNamespace(choices=[]), SimpleNamespace()):
        assert not decision_call.stopped_answer(odd) and decision_call.refusal_category(odd) == ""
