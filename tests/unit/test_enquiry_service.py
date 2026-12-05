"""ENQ7 (#1528): the enquiry and the memory switched on in service for the 1.0 (Jonathan's decision of 02/12, both
on: `GLORFINDEL_ENQUIRY=loop` and `GLORFINDEL_MEMORY=cles`, by Imladris's configuration; the code's defaults stay
`fixed` and the memory by distance). What the gate and the breaker do then (glorfindel/decision_queue.py,
glorfindel/model_budget.py; docs/operations.md, « Allumer pour de bon (1.0) »).

- **The ceiling in `loop`, at the defaults** (10 calls a minute, 6 for the low ones, 4 kept for the real, N = 4,
  3 draws): a decision may make 3 draws + N + 1 = 5 turns, 8 calls. A real **ordinary** reserves at most its
  class's room (6, `reserve`): it reaches the model — the constat of the lot's sheet (« it would never reach the
  model ») is false —, and its calls beyond the room are counted once it ends (PRT1: a decision always fits in an
  empty minute). A second real ordinary in that minute is a card (never an action); in the next minute, the gate
  admits it. A real **grave** reserves at most the graves' room (4) and keeps it beside the ordinaries. An **exercise**
  reserves its whole share (8), above its part (6): it never calls the model, and the watch's start says the
  ceiling to set (12).
- **The ceiling raised in service** (`GLORFINDEL_MODEL_CALLS_PER_MIN=12`): an exercise passes, a real ordinary's
  reserve is whole (8 in a low room of 8), the graves keep 4. A real ordinary during an exercise's decision is a
  card; the lever (`GLORFINDEL_MODEL_REAL_CALLS_PER_MIN=12`, ceiling 20) keeps one beside it.
- **The breaker in dollars in `loop`** (PRT2): a decision is judged on its whole share, its enquiry's turns
  included — 8 calls at `UNKNOWN_USD` (0.40 $), never the reserve the gate cut to its room.

Every identifier is made up (repository public). No Azure, no model: a fake LiteLLM through the guard.
"""
from __future__ import annotations

import pytest

from eregion_core import llm_call
from glorfindel import decision_queue as dq
from glorfindel import model_budget as mb
from glorfindel import model_journal
from glorfindel.config import AutonomyConfig
from glorfindel.decision_queue import GRAVE, LOW, DecisionGate, calls_made, decide_or_card

SUB = "00000000-0000-0000-0000-0000000000cd"
DAY = 1_795_000_000.0          # 2026-11-18, a fixed moment of the day


def _vm(name: str) -> str:
    return f"/subscriptions/{SUB}/resourceGroups/rg-example/providers/Microsoft.Compute/virtualMachines/{name}"


def _det(rule="ssh-brute-force", ttp="T1110.001", *, vm="vm-example-01", src="real") -> dict:
    return {"signal_id": f"rule-{rule}-{vm}-{src}", "event": "detection", "ttp": ttp, "severity": "high",
            "resource_id": _vm(vm), "resource_type": "vm", "timestamp": "2026-11-17T10:00:00+00:00",
            "context": {"rule_name": rule, "run_id": f"watch-{rule}-20261117T100000Z", "attribution": "asset",
                        "src": src},
            "raw_signal": {"detection_source": "azure_monitor", "first_result_row": {"Computer": vm}}}


def _grave(vm="vm-example-01", src="real") -> dict:
    return _det("ransomware-disk-write", "T1486", vm=vm, src=src)


class _Clock:
    def __init__(self, t: float = DAY) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class _LiteLLM:
    def __init__(self, cost: float = 0.01) -> None:
        self.cost = cost
        self.suppress_debug_info = False

    def completion(self, **kwargs):
        return {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 2}}

    def completion_cost(self, completion_response=None, model=""):
        return self.cost


# The calls a decision of `loop` made, read by the gate at its end (`calls_made`): its 3 draws and its 5 turns.
_LOOP_MADE = {"decision_model": "m", "decision_draws": [{}, {}, {}], "enquete": {"appels": 5}}


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    dq._SEEN.clear()
    for name in (dq.CALLS_ENV, dq.REAL_CALLS_ENV, "GLORFINDEL_DECISION_DRAWS", "GLORFINDEL_ENQUIRY_N"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GLORFINDEL_ENQUIRY", "loop")
    # The source of a test detection is its context's word (the breaker's reading, its zone the bench's).
    monkeypatch.setattr(dq, "exercise_of", lambda data: (data.get("context") or {}).get("src") == "exercise")
    yield
    dq._SEEN.clear()


# ── 1. The ceiling in `loop`, at the defaults ─────────────────────────────────────────────────────────────

def test_in_loop_at_the_defaults_a_real_ordinary_reaches_the_model_its_reserve_cut_to_the_low_room():
    """M9244: the constat of the sheet, measured — a real ordinary of `loop` may make 8 calls (3 draws, 5 turns),
    the low class's room is 6: it reserves 6 and is admitted in an empty minute; its 8 calls are counted at its
    end. A second real ordinary in that minute is a card (never an action); a minute later, the gate admits it."""
    clock = _Clock(1000.0)
    gate = DecisionGate(clock=clock)
    first = _det(vm="vm-example-02")
    assert (gate.per_min, gate.low_per_min, gate.real_per_min) == (10, 6, 4)
    assert DecisionGate.share(first) == 8 and gate.reserve(first, LOW) == 6
    kind, why, ticket = gate.admit(first)
    assert (kind, why) == ("", "") and ticket
    gate.spent(first, _LOOP_MADE, ticket)
    assert calls_made(first, _LOOP_MADE, 6) == 8
    second = _det(vm="vm-example-03")
    kind, why, ticket = gate.admit(second)
    assert (kind, ticket) == ("ceiling", 0) and "reserves 6" in why and "limit 6" in why
    clock.t += 61.0
    assert gate.admit(second)[2]


def test_in_loop_a_real_grave_keeps_the_graves_room_beside_the_real_ordinaries():
    """M9245: a real grave of `loop` reserves the graves' room (4), never its 8 calls: admitted beside a real
    ordinary in flight, and beside one that made its 8 calls; a second grave in that minute waits — never a
    card."""
    gate = DecisionGate(clock=_Clock(1000.0))
    ordinary, grave = _det(vm="vm-example-02"), _grave("vm-example-04")
    assert gate.reserve(grave, GRAVE) == 4 and DecisionGate.share(grave) == 8
    _k, _w, t_ordinary = gate.admit(ordinary)
    kind, why, t_grave = gate.admit(grave)
    assert (kind, why) == ("", "") and t_ordinary and t_grave
    gate.spent(ordinary, _LOOP_MADE, t_ordinary)
    gate.spent(grave, _LOOP_MADE, t_grave)
    kind, why, ticket = gate.admit(_grave("vm-example-05"))
    assert (kind, ticket) == ("wait", 0) and "limit 10" in why

    alone = DecisionGate(clock=_Clock(1000.0))       # the ordinary's 8 calls counted, never in the graves' room
    _k, _w, t_ordinary = alone.admit(ordinary)
    alone.spent(ordinary, _LOOP_MADE, t_ordinary)
    kind, why, ticket = alone.admit(grave)
    assert (kind, why) == ("", "") and ticket


def test_in_loop_at_the_defaults_an_exercise_never_reaches_the_model_and_says_the_ceiling_to_set():
    """M9246: an exercise of `loop` reserves its whole share (3 draws and 5 turns), never cut: above its part (6),
    a card that says the ceiling to set — a grave one as a low one, never a wait."""
    gate = DecisionGate(clock=_Clock(1000.0))
    needs = (f"{dq.UNREACHABLE}: an exercise decision needs 8 calls, their part is 6; raise {dq.CALLS_ENV} to "
             "at least 12")
    assert gate.unreachable() == needs
    for exercise in (_grave("vm-example-11", "exercise"), _det(vm="vm-example-12", src="exercise")):
        assert gate.admit(exercise) == ("exercise_share", needs, 0)


@pytest.mark.parametrize("ceiling, admitted, made", [("", 2, 16), ("12", 3, 24), ("20", 5, 40)])
def test_in_loop_a_burst_of_graves_passes_the_minute_s_bound_and_the_doc_says_by_how_much(monkeypatch, ceiling,
                                                                                         admitted, made):
    """The review of ENQ7: in `loop`, the ceiling is no strict bound — a grave reserves 4 and makes 8. A burst of
    real graves: two decisions a minute at 10 (three in `fixed`), three at 12, five at 20; their calls, counted at
    their end, make 16, 24 and 40 in the minute. The others wait, never a card."""
    if ceiling:
        monkeypatch.setenv(dq.CALLS_ENV, ceiling)
    gate = DecisionGate(clock=_Clock(1000.0))
    graves = [_grave(f"vm-example-2{i}") for i in range(6)]
    tickets = [gate.admit(g) for g in graves]
    assert sum(1 for _k, _w, t in tickets if t) == admitted
    assert all(k == "wait" for k, _w, t in tickets if not t)
    for g, (_k, _w, t) in zip(graves, tickets):
        if t:
            gate.spent(g, _LOOP_MADE, t)
    assert gate._recent(1000.0)[0] == made
    monkeypatch.setenv("GLORFINDEL_ENQUIRY", "fixed")
    fixed = DecisionGate(clock=_Clock(1000.0))
    assert sum(1 for g in graves if fixed.admit(g)[2]) == (3 if not ceiling else int(ceiling) // 3)


# ── 2. The ceiling raised in service ──────────────────────────────────────────────────────────────────────

def test_the_ceiling_of_the_service_lets_an_exercise_through_and_the_graves_keep_their_room(monkeypatch):
    """M9247: `GLORFINDEL_MODEL_CALLS_PER_MIN=12`, the line left set in service — an exercise of `loop` passes
    (8 = its part), a real grave beside it keeps the graves' 4; a real ordinary then is a card (the low room,
    8, is the exercise's), and alone it reserves its whole 8."""
    monkeypatch.setenv(dq.CALLS_ENV, "12")
    gate = DecisionGate(clock=_Clock(1000.0))
    assert (gate.per_min, gate.low_per_min, gate.real_per_min) == (12, 8, 4) and gate.unreachable() == ""
    assert gate.admit(_grave("vm-example-11", "exercise"))[2]
    kind, why, ticket = gate.admit(_grave("vm-example-04"))
    assert (kind, why) == ("", "") and ticket
    assert gate.admit(_det(vm="vm-example-02"))[:2][0] == "ceiling"
    alone = DecisionGate(clock=_Clock(1000.0))
    assert alone.reserve(_det(vm="vm-example-02"), LOW) == 8 and alone.admit(_det(vm="vm-example-02"))[2]


def test_the_lever_keeps_a_real_ordinary_beside_an_exercise(monkeypatch):
    """M9248: the doc's rule: the real's part = 4 (the graves) + 8 per real ordinary to keep, the ceiling = that part
    + 8 (the exercise). At 20 and 12: an exercise, a real ordinary and a real grave, in one minute."""
    monkeypatch.setenv(dq.CALLS_ENV, "20")
    monkeypatch.setenv(dq.REAL_CALLS_ENV, "12")
    gate = DecisionGate(clock=_Clock(1000.0))
    assert (gate.per_min, gate.low_per_min, gate.real_per_min) == (20, 16, 12)
    assert gate.admit(_det(vm="vm-example-12", src="exercise"))[2]
    assert gate.admit(_det(vm="vm-example-02"))[2]
    assert gate.admit(_grave("vm-example-04"))[2]
    assert gate.admit(_det(vm="vm-example-13", src="exercise"))[0] == "exercise_share"


# ── 3. The breaker in dollars in `loop` (PRT2) ────────────────────────────────────────────────────────────

def _ledger(tmp_path) -> mb.Ledger:
    journal = model_journal.Journal(tmp_path / "model_calls", tmp_path / "planner")
    ledger = mb.Ledger(tmp_path / "model_budget.json", clock=_Clock(), source=lambda d: (d["context"]["src"], "run-1"),
                       zone=lambda rid: "bench", autonomy=lambda: AutonomyConfig(assets=[]), journal=journal)
    mb.install(ledger)
    return ledger


def _spend(ledger: mb.Ledger, data: dict, usd: float) -> None:
    verdict = ledger.judge(data, 1)
    assert verdict.kind == "model", verdict
    ledger.bound(verdict, lambda _d: llm_call.completion_with_tool(_LiteLLM(cost=usd), "t", model="m"))(data)


def test_the_breaker_judges_a_decision_of_loop_on_its_whole_share_never_the_gate_s_reserve(tmp_path, monkeypatch):
    """M9249, M9246: a VM's ordinaries at 2.65 $ of their 3 $ (MBC2) — a decision of `loop` asks its 8 calls at 0.05 $
    (0.40 $): beyond the VM's bound, a card and no call; never judged on the 6 the gate's room cut its reserve to
    (0.30 $, which would fit). In `fixed`, its 3 draws (0.15 $) fit: decided."""
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(vm="vm-example-02"), 2.65)
    called: list[str] = []

    def respond(data):
        called.append(data["signal_id"])
        return {}

    state, why, wait_s = decide_or_card(_det(vm="vm-example-02"), respond, DecisionGate(clock=_Clock(1000.0)),
                                        budget=ledger)
    assert (state, wait_s, called) == (None, 0.0, [])
    assert why.startswith("over the model budget, the share of VM vm-example-02") and "past its bound, $3.00" in why
    monkeypatch.setenv("GLORFINDEL_ENQUIRY", "fixed")
    state, why, _w = decide_or_card(_det(vm="vm-example-02"), respond, DecisionGate(clock=_Clock(1000.0)),
                                    budget=ledger)
    assert (state, why, len(called)) == ({}, "", 1)
