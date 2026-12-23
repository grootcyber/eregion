"""POL1 (#1415): Glorfindel's policy of authorization in one place — the table of its guards (glorfindel/guards.py).

What is held here: each path's order is the table's, written once below (a guard moved or taken out fails);
every reader — the watch's decide, its confirming draws, the probation's code, the code's path of the budget,
the approval in one click, the gesture the signed queue replays — goes through the table and no hand-written
order (a reader calls no guard of the table itself); a datum missing (the signal, the enquiry, the VM's state,
the mode) holds, never lets an action go; what the model is sent stays the same to the byte; the schema of the
docs lists the table in its order.

No Azure, no network, no model: the model is patched. Mutants M9639–M9654, M9691–M9693 (scripts/mutants/POL1.py).
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from glorfindel import agent, approval, corroboration, escalations, guards, model_budget, probation_decision
from glorfindel import queue_watch
from glorfindel.config import AutonomyConfig

from . import corroborated

ROOT = Path(__file__).resolve().parents[2]
VM = "/subscriptions/s/resourceGroups/rg-p/providers/Microsoft.Compute/virtualMachines/vm-p"

# Each path's order, written once — never read back from the table: a guard moved, added or taken out of a
# path fails here before any behaviour does.
ORDER = {
    guards.MODEL: ["executable", "confidence", "signal_guardrail", "corroboration", "release_precondition",
                   "rule_ceiling", "address_proof", "telemetry", "enquiry_gaps", "never_block", "attribution", "mode",
                   "agreement", "breaker"],
    guards.DRAW: ["executable", "confidence"],
    guards.PROBATION: ["executable", "signal_guardrail", "corroboration", "rule_ceiling", "address_proof",
                       "attribution", "mode", "probation_card", "breaker"],
    guards.BUDGET: ["release_precondition", "release_by_hand", "ordinary", "corroboration_snapshot", "attribution",
                    "mode"],
    guards.APPROVAL: ["approval_unattributed", "approval_aim", "approval_uncorroborated", "approval_type",
                      "approval_date", "approval_closed", "approval_age", "approval_restore",
                      "approval_door"],
    guards.GESTURE: ["gesture_perimeter", "gesture_approval", "gesture_bot", "gesture_address", "gesture_scope",
                     "gesture_vault", "gesture_promotion"],
}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for var in ("GLORFINDEL_DECISION_DRAWS", "GLORFINDEL_CONFIDENCE_THRESHOLD", "GLORFINDEL_LLM_BASE_URL",
                "GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_APPROVAL_MAX_AGE_H"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)
    monkeypatch.setattr(probation_decision, "card_only", lambda asset: False)


@pytest.fixture
def calls(monkeypatch):
    """Each guard the table calls, with the path that called it: [(path, name), …]."""
    seen: list[tuple[str, str]] = []
    stack: list[str] = []
    real_run, real_refusal, real_call = guards.run, guards.refusal, guards.Guard.__call__

    def run(path, cycle):
        stack.append(path)
        try:
            return real_run(path, cycle)
        finally:
            stack.pop()

    def refusal(path, context):
        stack.append(path)
        try:
            return real_refusal(path, context)
        finally:
            stack.pop()

    def call(self, *args):
        seen.append((stack[-1], self.name))
        return real_call(self, *args)

    monkeypatch.setattr(guards, "run", run)
    monkeypatch.setattr(guards, "refusal", refusal)
    monkeypatch.setattr(guards.Guard, "__call__", call)
    return seen


def _of(seen, path):
    return [name for p, name in seen if p == path]


def _signal(row=None, rule="pol1-test-rule", attribution="asset", event="detection", **raw) -> dict:
    row = {"MaxWrite": 90_000_000, "Computer": "vm-p"} if row is None else row
    return {"signal_id": "sig-pol1", "event": event, "resource_id": VM, "resource_type": "vm", "ttp": "T1486",
            "severity": "high", "timestamp": "2026-12-01T10:00:00+00:00",
            "raw_signal": {"first_result_row": row, **raw},
            "context": {"rule_name": rule, "attribution": attribution, "run_id": "run-pol1"}}


def _resp(action="isolate_vm", confidence=0.9) -> MagicMock:
    call = MagicMock()
    call.function.arguments = json.dumps({
        "reasoning": "r", "confidence": confidence, "action": action, "reversible": True, "explanation": "e",
        "escalate": False, "escalation_reason": "", "suggested_steps": []})
    resp = MagicMock()
    resp.choices[0].message.tool_calls = [call]
    resp.usage = None
    return resp


def _decide(signal=None, *, mode="non_disruptive", gaps=(), proof="", resp=None, readiness_gate=None,
            sent=None) -> dict:
    signal = signal or _signal()
    state = {"signal": signal, "past_cycles": [], "incident": None, "dry_run": True, "telemetry_gaps": list(gaps)}
    if proof != "absent":
        state["corroboration"] = corroborated.verdict(signal, status=proof)

    def completion(**kw):
        if sent is not None:
            sent.append({k: kw.get(k) for k in ("messages", "tools", "tool_choice")})
        return resp or _resp()
    with patch("litellm.completion", side_effect=completion):
        return agent.decide(state, model="anthropic/claude-test", autonomy=AutonomyConfig(default=mode),
                            readiness_gate=readiness_gate)


# ── The table: one order per path, written once ─────────────────────────────────────────────────────

@pytest.mark.parametrize("path", guards.PATHS)
def test_each_path_runs_the_guards_of_the_table_in_its_order(path):
    """M9643–M9654: a guard moved, taken out of a path or added to one fails here."""
    assert [g.name for g in guards.order(path)] == ORDER[path]


def test_the_table_is_one_order_its_names_unique_its_code_there():
    names = [g.name for g in guards.TABLE]
    assert len(names) == len(set(names))
    assert set(names) == {n for order in ORDER.values() for n in order}, "a guard of the table on no path"
    for g in guards.TABLE:
        module, attribute = g.code.split(":")
        assert callable(getattr(__import__(module, fromlist=[attribute]), attribute)), g.code
        assert g.paths and g.paths <= set(guards.PATHS), g.name
        assert not g.out or g.out in guards._EMPTY, g.name
    with pytest.raises(ValueError):
        guards.order("nowhere")


def test_what_a_guard_holds_has_its_card():
    """A guard's hold is a card the watch writes (agent._HELD_BY_TYPE, the probation's own)."""
    known = set(agent._HELD_BY_TYPE) | set(probation_decision.HELD)
    assert {g.held_by for g in guards.TABLE if g.held_by} <= known


def test_the_paths_of_a_decision_and_of_a_gesture_never_mix():
    """A decision's guard changes `d`; a gesture's says why it refuses: a guard is one or the other."""
    decision = {guards.MODEL, guards.DRAW, guards.PROBATION, guards.BUDGET}
    for g in guards.TABLE:
        assert g.paths <= decision or not g.paths & decision, g.name
        if g.paths <= decision:
            assert g.reads[:1] == ("decision",), g.name


# ── Every reader goes through the table, in its order ───────────────────────────────────────────────

def test_decide_and_its_draws_run_the_table_in_its_order(calls, monkeypatch):
    """M9644, M9649, M9650: the watch's decision — every MODEL guard, once, in the table's order; each confirming draw its
    DRAW guards."""
    monkeypatch.setenv("GLORFINDEL_DECISION_DRAWS", "3")
    out = _decide()
    assert (out["action"], out["escalate"]) == ("isolate_vm", False)
    assert _of(calls, guards.MODEL) == ORDER[guards.MODEL]
    assert _of(calls, guards.DRAW) == ORDER[guards.DRAW] * 2


def test_the_probation_runs_the_table_in_its_order(calls):
    from .test_probation_decision import _signal as probation_signal
    from .test_probation_decision import _start
    _start()
    sig = probation_signal()
    state = {"signal": sig, "past_cycles": [], "corroboration": corroborated.verdict(sig)}
    with patch("litellm.completion") as llm:
        out = agent.decide(state, model="m", autonomy=AutonomyConfig(default="non_disruptive"))
    llm.assert_not_called()
    assert out["decided_by"] == "probation" and (out["action"], out["escalate"]) == ("isolate_vm", False)
    assert _of(calls, guards.PROBATION) == ORDER[guards.PROBATION]


def test_the_code_s_path_runs_the_table_in_its_order(calls):
    sig = _signal()
    out = model_budget.code_decision({"signal": sig, "corroboration": corroborated.verdict(sig)},
                                     RuntimeError("budget spent"), "non_disruptive", {}, "m")
    assert out["action"] == "snapshot"
    assert _of(calls, guards.BUDGET) == ORDER[guards.BUDGET]


def test_the_approval_in_one_click_runs_the_table_in_its_order(calls):
    card = {"escalation_type": "mode_hold", "action": "isolate_vm", "resource_id": VM,
            "last_seen": "2999-01-01T00:00:00+00:00", "signal": {"context": {"attribution": "asset"}}}
    from datetime import datetime, timezone
    assert approval.approval_refusal(card, "vm-p", now=datetime(2999, 1, 1, 1, tzinfo=timezone.utc)) is None
    assert _of(calls, guards.APPROVAL) == ORDER[guards.APPROVAL]


def test_the_gesture_the_signed_queue_replays_runs_the_table_in_its_order(calls, tmp_path, monkeypatch):
    """The replay of an approved decision: the gesture's guards, then the approval's, each in the table's
    order — the same table as the console's direct call."""
    from .fake_azure import ATTACKER
    from .test_action_queue_watch import _ask, _card, _receipt, make_world
    world = make_world(tmp_path, monkeypatch)
    card = _card("block_suspicious_ip", "low_confidence", ip=ATTACKER, port=22)
    doc = _ask(world, "block_ip", card=card, ip=ATTACKER, scope="vm")
    world["q"].poll()
    assert _receipt(world, doc)["state"] == "done"
    assert _of(calls, guards.GESTURE) == ORDER[guards.GESTURE]
    assert _of(calls, guards.APPROVAL) == ORDER[guards.APPROVAL]


# The functions of the table's guards: a reader that calls one itself copies an order by hand.
_READERS = {
    "agent.decide": agent.decide, "agent._confirming_draws": agent._confirming_draws,
    "probation_decision.decision": probation_decision.decision, "model_budget.code_decision":
    model_budget.code_decision, "approval.approval_refusal": approval.approval_refusal,
    "queue_watch.QueueWatch._guards": queue_watch.QueueWatch._guards,
}


@pytest.mark.parametrize("reader", sorted(_READERS))
def test_no_reader_calls_a_guard_of_the_table_itself(reader):
    source = inspect.getsource(_READERS[reader])
    called = [g.code.split(":")[1] for g in guards.TABLE if re.search(rf"\b{re.escape(g.code.split(':')[1])}\(",
                                                                       source)]
    assert called == [], f"{reader} calls {called} itself, out of the table's order"
    assert "guards.run(" in source or "guards.refusal(" in source


def test_a_guard_taken_out_of_the_table_leaves_every_path_that_read_it(calls, monkeypatch):
    """The readers read the table live: no copy of it, no order of their own."""
    monkeypatch.setattr(guards, "TABLE", tuple(g for g in guards.TABLE if g.name != "never_block"))
    _decide()
    assert "never_block" not in _of(calls, guards.MODEL)
    assert _of(calls, guards.MODEL) == [n for n in ORDER[guards.MODEL] if n != "never_block"]


# ── A datum missing holds, never lets an action go ───────────────────────────────────────────────────

_DECISION_GUARDS = [g for g in guards.TABLE if g.reads[:1] == ("decision",)]


@pytest.mark.parametrize("guard,key", [(g, k) for g in _DECISION_GUARDS for k in g.reads
                                       if k != "decision" and k not in guards._EMPTY],
                         ids=lambda x: x.name if isinstance(x, guards.Guard) else x)
def test_a_datum_a_decision_s_guard_reads_missing_holds_the_decision(guard, key, monkeypatch):
    """M9639, M9640: the datum absent, the decision is held for a human and the guard never called."""
    monkeypatch.setattr(guards, "TABLE", (guard,))
    called = []
    monkeypatch.setattr(guards.Guard, "__call__", lambda self, *a: called.append(self.name))
    d = {"action": "isolate_vm", "escalate": False, "held_by": "", "escalation_reason": ""}
    cycle = {k: object() for k in guard.reads if k not in ("decision", key)} | {"decision": d}
    for sound in ("signal", "mode", "telemetry_gaps"):
        if sound in cycle:
            cycle[sound] = {"signal": {}, "mode": "non_disruptive", "telemetry_gaps": []}[sound]
    out = guards.run(next(iter(guard.paths)), cycle)
    assert called == [] and out["decision"] is d
    assert d["escalate"] is True and d["held_by"] == guards.MISSING and key in d["escalation_reason"]


@pytest.mark.parametrize("key,value", [("signal", None), ("signal", "a line"), ("mode", ""), ("mode", None),
                                       ("telemetry_gaps", None), ("decision", None)])
def test_a_datum_there_but_unusable_is_missing_all_the_same(key, value):
    g = next(g for g in guards.TABLE if key in g.reads)
    sound = {"decision": {}, "signal": {}, "mode": "non_disruptive", "telemetry_gaps": []}
    cycle = {k: sound.get(k, 0) for k in g.reads}
    assert guards.missing(g, cycle) == []
    assert guards.missing(g, cycle | {key: value}) == [key]


def test_a_hold_already_there_keeps_its_card_and_says_the_datum_missing(monkeypatch):
    g = next(g for g in guards.TABLE if g.name == "mode")
    monkeypatch.setattr(guards, "TABLE", (g,))
    d = {"action": "isolate_vm", "escalate": True, "held_by": "confidence", "escalation_reason": "Low."}
    guards.run(guards.MODEL, {"decision": d, "gate": {}})
    assert (d["escalate"], d["held_by"]) == (True, "confidence")
    assert d["escalation_reason"].startswith("Low. — mode missing")


def _mode_missing(monkeypatch):
    """The mode resolved empty — what `_resolve_mode` never gives today (an unreadable config is human_only):
    the table's net, measured from the reader."""
    real = agent._resolve_mode
    monkeypatch.setattr(agent, "_resolve_mode", lambda *a: ("", real(*a)[1]))


def _card_of(out: dict) -> tuple[str, dict]:
    """The card the watch writes for this held decision (escalate_to_human), and its type."""
    final = agent.escalate_to_human({**out, "dry_run": False})
    card = next(c for c in escalations.pending() if c.get("signal_id") == out["signal"]["signal_id"])
    assert card["escalation_type"] == final["outcome"]["escalation_type"]
    return card["escalation_type"], card


def test_a_decision_held_for_a_missing_datum_is_a_card_no_click_runs(monkeypatch):
    """M9691 (r1, constat 1): held for a datum missing, the guards could not judge — `cycle_failed` (« signal not
    processed »), never a card approvable in one click (`low_confidence` was: a click ran what no guard judged)."""
    _mode_missing(monkeypatch)
    out = _decide()
    assert out["escalate"] and out["action"] == "isolate_vm" and out["held_by"] == guards.MISSING
    etype, card = _card_of(out)
    assert etype == "cycle_failed" and card["action"] == "isolate_vm"
    from eregion_core.action_queue import APPROVABLE_TYPES
    assert etype not in APPROVABLE_TYPES
    why = approval.approval_refusal(card, "vm-p")
    assert why and "cycle_failed" in why


@pytest.mark.parametrize("marked", [True, False], ids=["probation_card", "unmarked"])
def test_the_mode_missing_in_probation_keeps_the_probation_s_card(marked, monkeypatch):
    """M9692 (r1, constat 1, « aggravation »): a VM in probation marked `assets.probation_card` keeps its card
    (`probation_signal`, one click: the marking reads no mode), the datum missing said on it; unmarked, the
    decision would have gone alone — held, `cycle_failed`, no click."""
    from .test_probation_decision import _signal as probation_signal
    from .test_probation_decision import _start
    monkeypatch.setattr(probation_decision, "card_only", lambda asset: marked)
    _mode_missing(monkeypatch)
    _start()
    sig = probation_signal()
    with patch("litellm.completion") as llm:
        out = agent.decide({"signal": sig, "past_cycles": [], "corroboration": corroborated.verdict(sig)},
                           model="m", autonomy=AutonomyConfig(default="non_disruptive"))
    llm.assert_not_called()
    assert out["decided_by"] == "probation" and out["escalate"] and out["action"] == "isolate_vm"
    assert "mode missing" in out["escalation_reason"]
    etype, card = _card_of(out)
    if marked:
        assert (out["held_by"], etype) == ("probation_card", probation_decision.CARD_TYPE)
        assert approval.approval_refusal(card, "vm-p") is None
    else:
        assert (out["held_by"], etype) == (guards.MISSING, "cycle_failed")
        assert "cycle_failed" in (approval.approval_refusal(card, "vm-p") or "")


def test_a_decision_that_is_not_a_mapping_raises_before_any_guard(calls):
    """M9693 (r1, constat 3): nothing to hold — raised (TypeError), no guard run on it; the cycle ends as any
    cycle that raises, a `cycle_failed` card."""
    for path in (guards.MODEL, guards.DRAW, guards.PROBATION, guards.BUDGET):
        with pytest.raises(TypeError, match="not a mapping"):
            guards.run(path, {"decision": None, "signal": {}, "mode": "human_only"})
    assert calls == []


def test_an_action_announced_without_its_code_never_goes_alone(monkeypatch):
    """M9644: the executable guard, from decide — an autonomous action with no implementation held, not run."""
    monkeypatch.setattr(agent, "AUTONOMOUS_ACTIONS", set(agent.AUTONOMOUS_ACTIONS) | {"future_action"})
    out = _decide(mode="full_auto", resp=_resp("future_action"))
    assert out["escalate"] and out["action"] == "future_action" and out["held_by"] == "not_implemented"


def test_a_snapshot_replayed_with_no_vault_is_refused(tmp_path, monkeypatch):
    """M9653: the gesture's vault guard — a snapshot with no backup vault refused at the replay, nothing started."""
    from glorfindel.config import NO_VAULT_MSG
    from .test_action_queue_watch import _ask, _card, _receipt, make_world
    world = make_world(tmp_path, monkeypatch)
    monkeypatch.setattr("glorfindel.config.resolve_backup_vault", lambda *a: ("", "", ""))
    started = []
    monkeypatch.setattr("glorfindel.jobs.start_snapshot", lambda *a, **k: started.append(a) or {"job_id": "j"})
    doc = _ask(world, "snapshot", card=_card("snapshot", "low_confidence"))
    world["q"].poll()
    r = _receipt(world, doc)
    assert (r["state"], r["code"], r["reason"]) == ("refused", "guard", NO_VAULT_MSG), r
    assert started == []


@pytest.mark.parametrize("path", [guards.APPROVAL, guards.GESTURE])
def test_a_datum_a_gesture_s_guard_reads_missing_refuses(path):
    """M9641: the gesture's datum absent — refused, never let through."""
    first = guards.order(path)[0]
    why = guards.refusal(path, {})
    assert why and first.name in why and "refused" in why


def test_a_signal_without_an_indicator_holds_the_isolation():
    out = _decide(_signal(row={"Computer": "vm-p", "Whatever": "x"}))
    assert out["escalate"] and out["action"] == "isolate_vm" and out["held_by"] == "signal_guardrail"


def test_an_enquiry_whose_queries_failed_holds_the_isolation():
    out = _decide(gaps=["query 1: timeout"])
    assert out["escalate"] and out["action"] == "isolate_vm" and out["held_by"] == "telemetry"


def test_a_proof_never_read_holds_the_block():
    sig = _signal(row={"Computer": "vm-p", "SourceIP": "203.0.113.7", "FailedCount": 40})
    out = _decide(sig, proof="absent", resp=_resp("block_suspicious_ip"))
    assert out["escalate"] and out["held_by"] in (corroboration.HELD_PENDING, corroboration.HELD_REFUSED)


@pytest.mark.parametrize("raw", [{}, {"run_command_neutralized": True}], ids=["not_neutralized", "no_verdict"])
def test_a_vm_state_not_known_holds_the_release(raw):
    """A restore Glorfindel ran (vouched), the VM's state after it unknown — its last command's neutralization
    not said, or no verdict noted beside it: the release is held, never run alone."""
    from glorfindel import signal_origin
    sig = signal_origin.vouch({**_signal(event="recovery_complete", **raw), "signal_id": f"sig-pol1-{len(raw)}"})
    out = _decide(sig, resp=_resp("release_isolation"))
    assert out["escalate"] and out["action"] == "release_isolation" and out["held_by"] == "release_precondition"


def test_a_readiness_that_cannot_be_read_holds_every_action():
    """The mode not read (the readiness fails): human_only, the action held on its card."""
    def broken(*_a):
        raise OSError("readiness unreadable")
    out = _decide(readiness_gate=broken)
    assert out["escalate"] and out["mode_hold"] and out["action"] == "isolate_vm"


def test_an_unreadable_config_holds_every_action(monkeypatch):
    """The configuration unreadable, `--mode full_auto` over it: human_only (G2), the action held."""
    def unreadable():
        raise ValueError("glorfindel-config.yaml: mapping values are not allowed here")
    monkeypatch.setattr(agent, "load_glorfindel_config", unreadable)
    state = {"signal": _signal(), "past_cycles": [], "incident": None, "dry_run": True, "telemetry_gaps": [],
             "corroboration": corroborated.verdict(_signal())}
    with patch("litellm.completion", return_value=_resp()):
        out = agent.decide(state, model="anthropic/claude-test", autonomy_override="full_auto")
    assert out["escalate"] and out["mode_hold"] and out["action"] == "isolate_vm"


# ── What the model is sent: the same to the byte ─────────────────────────────────────────────────────

# The sha256 of what decide sends the model (its first call and the two draws) on this fixed state, measured
# on origin/main before POL1 (e7020319): the table reorders no word of it. Measured again by RSN1 (#2185), whose
# prompt and tool ask a short justification; the message is the same.
SENT_SHA256 = "028da2985a8328328a25edd03c7c18116e6d032429cfaf0946c765608fc00b00"


def test_what_the_model_is_sent_is_the_same_to_the_byte(monkeypatch):
    monkeypatch.setenv("GLORFINDEL_CONFIG", "/nonexistent-pol1.yaml")
    sent: list[dict] = []
    sig = _signal()
    state = {"signal": sig, "past_cycles": [], "incident": None, "dry_run": True, "telemetry_gaps": [],
             "enquete": None, "corroboration": corroboration.verdict("not_required", required=False, resource_id=VM,
                                                                      ip="", source="none", evidence={}, why="t")}

    def completion(**kw):
        sent.append({k: kw.get(k) for k in ("messages", "tools", "tool_choice")})
        return _resp()
    with patch("litellm.completion", side_effect=completion):
        out = agent.decide(state, model="anthropic/claude-test", autonomy=AutonomyConfig(default="non_disruptive"))
    assert (len(sent), out["action"], out["escalate"]) == (3, "isolate_vm", False)
    blob = json.dumps(sent, sort_keys=True, default=str).encode()
    assert hashlib.sha256(blob).hexdigest() == SENT_SHA256


# ── The docs: the table's order in one schema ────────────────────────────────────────────────────────

_SCHEMA = re.compile(r"<!-- POL1: the table of the guards -->(.*?)<!-- /POL1 -->", re.S)
_NODE = re.compile(r"^\s*([a-z][a-z_]+)\[", re.M)       # a node of the schema: its id is the guard's name


@pytest.mark.parametrize("doc", ["docs/glorfindel.md", "docs/raisonnement.md"])
def test_the_docs_schema_lists_the_table_in_its_order(doc):
    """The schema of each doc names every guard of the table, in the table's order."""
    found = _SCHEMA.findall((ROOT / doc).read_text())
    assert len(found) == 1, f"{doc}: one schema of the table, between its two markers"
    assert _NODE.findall(found[0]) == [g.name for g in guards.TABLE]
