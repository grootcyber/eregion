"""PRT2 (#1160): the watch's breaker in dollars — two envelopes, three buckets, the criticality in the config.

The maintainer's decisions of 23/11 and 24/11 (glorfindel/model_budget.py, its docstring): the real, 5 $ a
day; the exercises, 5 $ a day and 2 $ a campaign — exhausted, the exercise pauses, never the real; the
envelope by the event's source, and in zone production an « exercise » is the real; the graves' reserve,
proportional to the critical objects, a grave on a critical object never waits; the ordinaries, a part per
VM; each call at its real cost, checked before it, an unknown cost never 0, the overrun bounded by the share
of a decision admitted; the count survives the restart and resets at midnight UTC; exhausted, a grave goes
the code's path, an ordinary a card, an alert once; the provider's limit slows, then the code's path.

Every identifier is made up (repository public): 00000000-… GUIDs, example names. No Azure, no model: the
calls go to a fake LiteLLM, or `litellm.completion` patched.
"""
from __future__ import annotations

import json
import threading
from unittest.mock import MagicMock, patch

import pytest

from eregion_core import llm_call
from glorfindel import decision_queue as dq
from glorfindel import escalations
from glorfindel import model_budget as mb
from glorfindel import model_journal
from glorfindel.config import AutonomyConfig, AutonomyRule
from glorfindel.decision_queue import DecisionGate, decide_or_card

SUB = "00000000-0000-0000-0000-0000000000cc"
DAY = 1_795_000_000.0          # 2026-11-18, a fixed moment of the day — never the test's
CRITICAL_VM = "vm-example-db"


def _vm(name: str = "vm-example-01") -> str:
    return f"/subscriptions/{SUB}/resourceGroups/rg-example/providers/Microsoft.Compute/virtualMachines/{name}"


def _det(rule="ssh-brute-force", ttp="T1110.001", *, vm="vm-example-01", **ctx) -> dict:
    return {"signal_id": f"rule-{rule}-{vm}", "event": "detection", "ttp": ttp, "severity": "high",
            "resource_id": _vm(vm), "resource_type": "vm", "timestamp": "2026-11-17T10:00:00+00:00",
            "context": {"rule_name": rule, "run_id": f"watch-{rule}-20261117T100000Z", "attribution": "asset",
                        **ctx},
            "raw_signal": {"detection_source": "azure_monitor",
                           "first_result_row": {"Computer": vm, "SourceIP": "203.0.113.7", "MaxWrite": 80.0}}}


def _grave(vm="vm-example-01", **ctx) -> dict:
    return _det("ransomware-disk-write", "T1486", vm=vm, **ctx)


class _Clock:
    def __init__(self, t: float = DAY) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class _LiteLLM:
    """A fake LiteLLM: counts its calls, prices each `cost` (None: LiteLLM cannot price it)."""

    def __init__(self, cost: float | None = 0.01, raises: Exception | None = None) -> None:
        self.cost, self.raises, self.calls = cost, raises, 0
        self.suppress_debug_info = False

    def completion(self, **kwargs):
        self.calls += 1
        if self.raises is not None:
            raise self.raises
        return {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 2}}

    def completion_cost(self, completion_response=None, model=""):
        if self.cost is None:
            raise ValueError("model not mapped")
        return self.cost


class _Limit(Exception):
    status_code = 429


def _ledger(tmp_path, *, critical=(), source=None, zone=None, clock=None) -> mb.Ledger:
    autonomy = AutonomyConfig(assets=[AutonomyRule(match=m, mode="human_only", priority="essential") for m in critical])
    # PRT3b: each watch of a test its own journal, beside its count — the watches of two folders never share one.
    journal = model_journal.Journal(tmp_path / "model_calls", tmp_path / "planner")
    ledger = mb.Ledger(tmp_path / "model_budget.json", clock=clock or _Clock(),
                       source=source or (lambda d: ("real", "")), zone=zone or (lambda rid: "bench"),
                       autonomy=lambda: autonomy, journal=journal)
    mb.install(ledger)
    return ledger


def _spend(ledger: mb.Ledger, data: dict, usd: float) -> None:
    """`usd` spent by one decision on `data`'s buckets, one call priced so — through the guard."""
    verdict = ledger.judge(data, 1)
    assert verdict.kind == "model", verdict
    ledger.bound(verdict, lambda _d: llm_call.completion_with_tool(_LiteLLM(cost=usd), "t", model="m"))(data)


def _exhaust(ledger: mb.Ledger) -> None:
    """The real's 5 $ spent, by graves on six VMs (0.90 $ each): the ordinaries never take the graves' part."""
    for i in range(6):
        _spend(ledger, _grave(f"vm-example-1{i}"), 0.9)


def _call(fake: _LiteLLM):
    return llm_call.completion_with_tool(fake, "security_decision", model="example/model")


def _cards(kind: str) -> list[dict]:
    if not escalations._STORE.exists():
        return []
    rows = [json.loads(line) for line in escalations._STORE.read_text().splitlines() if line.strip()]
    return [r for r in rows if r.get("escalation_type") == kind]


@pytest.fixture(autouse=True)
def _fresh():
    dq._SEEN.clear()
    yield
    dq._SEEN.clear()


def _decide(data, **kw):
    from glorfindel.agent import decide
    from .test_agent_nodes import _state
    return decide(_state(signal=data), model="example/model",
                  autonomy=kw.pop("autonomy", AutonomyConfig(default="non_disruptive")), **kw)


# ── The real exhausted: a grave goes the code's path, an ordinary a card ─────────────────────────────

def test_the_real_exhausted_a_grave_goes_the_code_s_path_without_a_call(tmp_path):
    """M7417, M7423: the real's 5 $ spent — a ransomware detection never reaches the model: `decide` builds
    its decision by the code (the snapshot, run alone on a non_disruptive VM, a card beside it that nothing
    is contained), and the gate takes no reserve for it."""
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    gate = DecisionGate()
    with patch("litellm.completion") as model:
        state, why, wait = decide_or_card(_grave(), _decide, gate, budget=ledger)
    model.assert_not_called()
    assert state["action"] == "snapshot" and state["escalate"] is False and state["decision_model"] == ""
    assert "sans appel au modèle" in state["uncontained"] and "budget du réel" in state["uncontained"]
    assert not state.get("cycle_error") and wait == 0.0
    assert gate._reserved == {} and len(gate._calls) == 0


def test_the_real_exhausted_an_ordinary_becomes_a_card(tmp_path):
    """M7417: an ordinary detection beyond the real's budget is a card `undecided_detection`, its kind the
    budget's — never a call, never an action."""
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    seen = []
    state, why, wait = decide_or_card(_det(), lambda d: seen.append(d), DecisionGate(), budget=ledger)
    assert state is None and not seen and why.startswith("over the model budget, the real budget: $5.40 counted")
    card = _cards("undecided_detection")[-1]
    assert "over the budget for real detections" in card["reason"] and card["action"] == ""


def test_a_grave_on_a_human_only_vm_proposes_the_snapshot_and_a_release_stays_a_human_s(tmp_path):
    """The code's path judged as the model's decision: human_only holds the snapshot on its card; the release
    after a restore is a card for a human, the VM left isolated."""
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    with patch("litellm.completion") as model:
        held, _, _ = decide_or_card(_grave(), lambda d: _decide(d, autonomy=AutonomyConfig()), DecisionGate(),
                                    budget=ledger)
        release, _, _ = decide_or_card({**_grave(), "event": "recovery_complete"}, _decide, DecisionGate(),
                                       budget=ledger)
    model.assert_not_called()
    assert held["escalate"] and held["mode_hold"] and held["action"] == "snapshot"
    assert "sans appel au modèle" in held["escalation_reason"]
    assert release["escalate"] and release["action"] == "release_isolation"
    assert "reste isolée" in release["escalation_reason"]


# ── The exercises exhausted: the real goes on ───────────────────────────────────────────────────────

def _exercise_source(data: dict) -> tuple[str, str]:
    run = (data.get("context") or {}).get("exercise")
    return ("exercise", run) if run else ("real", "")


def test_the_exercises_exhausted_the_real_goes_on(tmp_path):
    """M7416: the exercises' 5 $ spent — an exercise is paused (a card, no call), a real detection on the
    same bench VM is decided by the model; a campaign's 2 $ pause that campaign, never another."""
    ledger = _ledger(tmp_path, source=_exercise_source)
    _spend(ledger, _det(exercise="run-a"), 1.99)
    assert ledger.judge(_det(exercise="run-a"), 1).card == "exercise_budget"       # its campaign: 2 $
    assert ledger.judge(_det(exercise="run-b"), 1).kind == "model"
    for run in ("run-b", "run-c"):
        _spend(ledger, _det(exercise=run), 1.5)
    seen = []
    state, why, _ = decide_or_card(_grave(exercise="run-d"), lambda d: seen.append(d) or {}, DecisionGate(),
                                   budget=ledger)
    assert state is None and not seen and why.startswith("exercise paused, ")
    assert "exercise paused (budget)" in _cards("undecided_detection")[-1]["reason"]
    state, _, _ = decide_or_card(_grave(), lambda d: seen.append(d) or {"decision_model": ""}, DecisionGate(),
                                 budget=ledger)
    assert state is not None and len(seen) == 1                                    # the real, decided
    assert ledger._state["spent"].get("real", 0.0) == 0.0


def test_in_production_an_exercise_counts_in_the_real(tmp_path):
    """M7415: a source « exercise » on a VM in zone production is never believed — its calls are the real's;
    a zone the watch cannot read neither."""
    for zone in ("production", "", "Production"):
        ledger = _ledger(tmp_path / (zone or "unread"), source=_exercise_source, zone=lambda rid, z=zone: z)
        _spend(ledger, _det(exercise="run-a"), 0.25)
        assert ledger._state["spent"].get("real") == pytest.approx(0.25), zone
        assert "exercise" not in ledger._state["spent"]
    ledger = _ledger(tmp_path / "twin", source=_exercise_source, zone=lambda rid: "twin")
    _spend(ledger, _det(exercise="run-a"), 0.25)
    assert ledger._state["spent"].get("exercise") == pytest.approx(0.25)


# ── The graves' reserve: a grave on a critical object never waits ───────────────────────────────────

def test_a_grave_on_a_critical_object_never_waits(tmp_path):
    """M7413, M7414: one critical object, a reserve of 1.50 $ — the ordinaries stop at the rest (3.50 $): a
    grave on the critical object, and a grave on another VM, are decided by the model, on the whole envelope;
    the critical one counted as such."""
    ledger = _ledger(tmp_path, critical=(CRITICAL_VM,))
    for i in range(4):
        _spend(ledger, _det(vm=f"vm-example-1{i}"), 0.95)
    assert ledger.reserve() == pytest.approx(mb.GRAVE_FLOOR_USD + mb.CRITICAL_USD)
    assert ledger.judge(_det(vm="vm-example-19"), 1).card == "budget"            # the rest taken
    assert ledger.judge(_grave(), 3).kind == "model"
    verdict = ledger.judge(_grave(CRITICAL_VM), 3)
    assert verdict.kind == "model" and verdict.decision.keys == ("real", "real/critical")


def test_without_any_critical_vm_the_ordinaries_never_take_the_graves_last_dollar(tmp_path):
    """M7473 (the maintainer's decision of 24/11): no VM critical — ordinaries on six VMs, each up to its part,
    stop at 4 $: the last dollar is the graves', a grave is still decided by the model."""
    ledger = _ledger(tmp_path)
    refused = 0
    for _ in range(30):                         # each VM's ordinaries, at 0.05 $ a call, as long as they may
        for i in range(6):
            verdict = ledger.judge(_det(vm=f"vm-example-2{i}"), 1)
            if verdict.kind == "model":
                ledger.bound(verdict, lambda _d: _call(_LiteLLM(cost=0.05)))(_det())
            else:
                refused += 1
    assert refused and ledger._state["spent"]["real"] == pytest.approx(mb.REAL_USD - mb.GRAVE_FLOOR_USD)
    assert ledger.reserve() == pytest.approx(mb.GRAVE_FLOOR_USD)
    assert ledger.judge(_grave(), 3).kind == "model"


def test_the_floor_serves_every_grave_the_critical_part_the_critical_ones_alone(tmp_path):
    """M7414, M7481 (the maintainer's decision of 24/11): without a critical VM, graves on VMs not critical
    take the floor, then stop at the general breaker; with two critical VMs (a part of 1 $ for them), a burst
    of graves on VMs not critical stops 1 $ before it — a grave on a critical VM is still decided."""
    ledger = _ledger(tmp_path / "none")
    for i in range(4):
        _spend(ledger, _det(vm=f"vm-example-1{i}"), 1.0)          # the ordinaries: 4 $, their whole part
    assert ledger.judge(_det(vm="vm-example-19"), 1).card == "budget"
    _spend(ledger, _grave(), 0.95)                                  # the floor, a grave's
    assert ledger._state["spent"]["real"] == pytest.approx(4.95)
    verdict = ledger.judge(_grave("vm-example-02"), 3)
    assert verdict.kind == "code" and "budget du réel" in verdict.why   # then the general breaker
    ledger = _ledger(tmp_path / "two", critical=(CRITICAL_VM, "vm-example-db2"))
    assert ledger.judge(_det(), 1).kind == "model" and ledger.critical_part() == pytest.approx(1.0)
    burst = 0
    for i in range(60):
        verdict = ledger.judge(_grave(f"vm-example-3{i}"), 1)
        if verdict.kind != "model":
            break
        ledger.bound(verdict, lambda _d: _call(_LiteLLM(cost=0.1)))(_grave())
        burst += 1
    assert burst and ledger._state["spent"]["real"] <= mb.REAL_USD - 1.0 + 1e-9
    assert verdict.kind == "code" and "objets critiques" in verdict.why
    critical = ledger.judge(_grave(CRITICAL_VM), 3)
    assert critical.kind == "model" and critical.decision.keys == ("real", "real/critical")


def test_the_reserve_is_a_floor_and_half_a_dollar_per_critical_object_at_most_2_50(tmp_path):
    ledger = _ledger(tmp_path, critical=("vm-a", "vm-b", "VM-B"))
    ledger.judge(_det(), 1)
    assert ledger.reserve() == pytest.approx(mb.GRAVE_FLOOR_USD + 2 * mb.CRITICAL_USD)
    ledger = _ledger(tmp_path, critical=tuple(f"vm-{i}" for i in range(20)))
    ledger.judge(_det(), 1)
    assert ledger.reserve() == pytest.approx(mb.RESERVE_MAX_USD)


def test_the_provider_s_limit_slows_and_a_grave_on_a_critical_object_never_waits(tmp_path):
    """M7419, M7431: a 429 is charged nothing; for its cool-down a grave waits in its queue, an ordinary is a
    card, a grave on a critical object goes the code's path at once; the limit again, every grave the code's
    path; a call served ends the episode — one alert for it."""
    clock = _Clock()
    ledger = _ledger(tmp_path, critical=(CRITICAL_VM,), clock=clock)
    with pytest.raises(_Limit):
        _call(_LiteLLM(raises=_Limit("rate limit")))
    assert ledger._state["spent"].get("real") == 0.0
    assert ledger.judge(_grave(), 3).kind == "wait" and 0 < ledger.judge(_grave(), 3).wait_s <= mb.COOLDOWN_S
    assert ledger.judge(_det(), 3).card == "provider_limit"
    assert ledger.judge(_grave(CRITICAL_VM), 3).kind == "code"
    clock.t += mb.COOLDOWN_S + 1
    with pytest.raises(_Limit):
        _call(_LiteLLM(raises=_Limit("rate limit")))
    assert ledger.judge(_grave(), 3).kind == "code"
    with patch("litellm.completion") as model:                # M7423: the code's path makes no call
        state, _, _ = decide_or_card(_grave("vm-example-05"), _decide, DecisionGate(), budget=ledger)
    model.assert_not_called()
    assert state["action"] == "snapshot" and "limite du fournisseur" in state["uncontained"]
    clock.t += mb.COOLDOWN_MAX_S + 1
    _call(_LiteLLM())
    assert ledger.judge(_grave(), 3).kind == "model"
    assert len(_cards(mb.TYPE)) == 1


def test_the_provider_s_limit_is_the_code_s_path_never_a_failed_cycle(tmp_path):
    """M7430: `decide`'s call refused by the provider's limit (after LiteLLM's retries): the code's path — the
    snapshot and its card —, never a cycle_failed; its call counted by the gate (it reached the provider)."""
    _ledger(tmp_path)
    exc = _Limit("Rate limit reached for requests")
    with patch("litellm.completion", side_effect=exc):
        state = _decide(_grave())
    assert not state.get("cycle_error") and state["action"] == "snapshot"
    assert state["decision_model"] == "example/model" and dq.calls_made(_grave(), state, 3) == 1
    assert "limite du fournisseur" in state["reasoning"]        # MBC2c (P8): the card, by its status and kind
    assert "the model provider's limit (HTTP 429, rate limit)" in state["uncontained"] and "Rate limit reached" not in state["uncontained"]


class _SpendCap(Exception):
    """A 429 of the provider (no retry-after): the tier's monthly spend cap reached, until the first of the
    next month (the provider's rate-limits page, read on 24/11)."""
    status_code = 429


class _UsageLimit(Exception):
    """A limit the operator set, lower than the tier's: a 400 `invalid_request_error`."""
    status_code = 400


# The tier's cap, as the provider's page gives it: type rate_limit_error, its code in error.details.error_code
# — read by the status and by the words (`rate_limit`, `usage limit`) alike.
_CAP = _SpendCap('{"type":"error","error":{"type":"rate_limit_error","message":"You have reached your API '
                 'usage limits: your organization has crossed its monthly API usage threshold, set based on '
                 'your organization\'s API tier. You will regain access on 2026-09-01 at 00:00 UTC.",'
                 '"details":{"error_code":"enforced_spend_limit_reached"}}}')
# A 429 whose message names no word of `_LIMIT_WORDS`: the status alone says it is the provider's limit.
_BARE = _SpendCap('{"type":"error","error":{"message":"Too many requests, try again later."}}')
_SET = _UsageLimit('{"type": "error", "error": {"type": "invalid_request_error", '
                   '"message": "You have reached your specified API usage limits."}}')
_WORKSPACE = _UsageLimit('{"type": "error", "error": {"type": "invalid_request_error", '
                         '"message": "You have reached your specified workspace API usage limits."}}')


def test_the_bare_429_names_no_word_of_the_limit():
    """The fixture that keeps M7487 on the reading by the status: its message says nothing of a limit."""
    assert not any(w in str(_BARE).lower() for w in mb._LIMIT_WORDS)


@pytest.mark.parametrize("exc", [_CAP, _BARE, _SET, _WORKSPACE],
                         ids=["tier-cap-429", "status-only-429", "operator-limit-400", "workspace-limit-400"])
def test_both_spend_limits_of_the_provider_are_read_as_its_limit(tmp_path, exc):
    """M7486, M7487, M7490 (DOC9): the tier's cap (a 429, read by its status and by its words), a 429 whose
    message names no limit (read by its status alone), a limit the operator set on the organisation or on a
    workspace (a 400, read by the words `usage limit`) are all the provider's limit — under the watch's
    guard, the code's path, never a failed cycle; charged 0. Reached, every decision takes the code's path
    until the next month, or until the operator raises their own limit (docs/operations.md, « Le budget du
    modèle dans la watch »)."""
    assert mb.provider_limited(exc)
    ledger = _ledger(tmp_path)
    with patch("litellm.completion", side_effect=exc):
        state = _decide(_grave())
    assert not state.get("cycle_error") and state["action"] == "snapshot"
    assert "limite du fournisseur" in state["reasoning"] and "the model provider's limit (HTTP" in state["uncontained"] and ledger._state["spent"].get("real", 0.0) == 0.0


def test_the_watch_says_its_count_is_eregion_s_only_bound(tmp_path):
    """M7482, M7485 (DOC9): the start line and the alert's steps never say a hard ceiling is set at the
    provider's — Eregion requires no limit there; the count is the watch's
    only bound on Eregion's side; the provider caps at the organisation's tier, or lower where a limit was
    set, which is recommended."""
    said = _ledger(tmp_path).said()
    steps = mb._alert_steps("real")[-1]
    for text in (said, steps):
        assert "plafond dur" not in text and "hard ceiling" not in text and "only bound" in text
        assert "organisation's tier" in text and "recommended" in text


def test_a_count_lost_never_says_a_bound_still_holds_what_it_no_longer_counts():
    """M7483, M7484 (DOC9; PRT3b: the count lost is rebuilt from the journal, or counted full): the card says
    what the journal does not hold is not counted — a watch or a planner on another host —, and what still
    holds at the provider's: the tier's cap, or a limit the operator set (recommended)."""
    for key in ("count", "count/full"):
        reason = mb._alert_reason(key, "compte illisible", "2026-11-18")
        assert "organisation's tier cap" in reason and "(recommended)" in reason
        assert "plafond dur" not in reason and "hard ceiling" not in reason
    rebuilt = mb._alert_reason("count", "compte illisible", "2026-11-18")
    assert "What the journal does not hold is not counted" in rebuilt and "another host" in rebuilt
    full = mb._alert_reason("count/full", "compte illisible", "2026-11-18")
    assert "the graves keep their reserve" in full and "exercises are paused" in full


def test_the_docs_say_what_the_breaker_bounds_and_never_a_limit_set_at_the_provider_s():
    """M7488, M7489, M7491 (DOC9): `docs/operations.md` says the breaker is the watch's only bound, what it
    does not bound (PRT3b: the count and its journal deleted together, from 0), the provider's cap and its answers, and
    recommends a limit there — never as a step; no text of the repository says the hard ceiling is at the
    provider's."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    ops = (root / "docs" / "operations.md").read_text(encoding="utf-8")
    section = " ".join(ops.split("### Le budget du modèle dans la watch", 1)[1].split("\n### ", 1)[0].split())
    assert "la seule borne de la dépense de la watch" in section
    for missed in ("le harnais", "le planificateur d'Annatar", "une seconde watch", "0,05 $ par appel",
                   "hôtes, ou deux journaux, elles dépensent chacune tout leur budget",
                   "la journée repart à 0", "le compte et son journal effacés ensemble"):
        assert missed in section, missed
    assert "enforced_spend_limit_reached" in section and "API usage limits" in section
    assert "specified workspace API usage limits" in section and "aucune borne en Custom" in section
    assert "recommandée, jamais obligatoire" in section and "Le revers" in section
    said = re.compile(r"plafond dur (est|reste) chez le fournisseur|hard ceiling (is|stays) at the provider",
                      re.IGNORECASE)
    texts = [root / "README.md", root / "docs" / "manuel" / "modules.yaml", *(root / "docs").rglob("*.md"),
             *(root / "changes").glob("*.md"),
             *(f for d in ("glorfindel", "eregion_console", "eregion_core") for f in (root / d).rglob("*")
               if f.suffix in (".py", ".html", ".js", ".md"))]
    assert [str(t.relative_to(root)) for t in texts if said.search(t.read_text(encoding="utf-8"))] == []


# ── The count ───────────────────────────────────────────────────────────────────────────────────────

def test_no_call_beyond_the_budget_but_the_share_of_a_decision_admitted(tmp_path, monkeypatch):
    """M7420, M7422: a real of 0.20 $ — a decision of three calls is admitted (0.15 $ at the unknown price);
    its three calls pass, though they cost 0.24 $: the overrun is its share; a fourth is refused, never made;
    the next decision is not admitted."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0.20")
    ledger = _ledger(tmp_path)
    verdict = ledger.judge(_grave(), 3)
    assert verdict.kind == "model"
    fake = _LiteLLM(cost=0.08)

    def four(_data):
        for _ in range(3):
            _call(fake)
        with pytest.raises(mb.Refused):
            _call(fake)

    ledger.bound(verdict, four)(_grave())
    assert fake.calls == 3 and ledger._state["spent"]["real"] == pytest.approx(0.24)
    assert ledger.judge(_grave(), 3).kind == "code"


def test_the_shares_in_flight_are_counted_at_the_admission(tmp_path, monkeypatch):
    """M7421: a real of 0.30 $, decisions of three calls: two admitted together (0.15 $ each at the unknown
    price), a third refused while they are in flight — then admitted once their share is given back."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0.30")
    ledger = _ledger(tmp_path)
    first, second = ledger.judge(_grave(), 3), ledger.judge(_grave("vm-example-02"), 3)
    assert first.kind == second.kind == "model"
    assert ledger.judge(_grave("vm-example-03"), 3).kind == "code"
    ledger.done(first)
    assert ledger.judge(_grave("vm-example-03"), 3).kind == "model"


def test_an_unknown_cost_never_counts_zero(tmp_path, monkeypatch):
    """M7418: a call LiteLLM cannot price is charged the unknown price (0.05 $), a call that failed too —
    never 0: two of them exhaust a real of 0.10 $."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0.10")
    ledger = _ledger(tmp_path)
    _call(_LiteLLM(cost=None))
    with pytest.raises(RuntimeError):
        _call(_LiteLLM(raises=RuntimeError("timeout")))
    assert ledger._state["spent"]["real"] == pytest.approx(2 * mb.UNKNOWN_USD)
    assert ledger._state["unknown"]["real"] == 2
    with pytest.raises(mb.Refused):
        _call(_LiteLLM())


def test_an_unknown_price_of_zero_is_never_taken(monkeypatch, tmp_path):
    monkeypatch.setenv("GLORFINDEL_MODEL_UNKNOWN_CALL_USD", "0")
    assert _ledger(tmp_path).unknown_usd == mb.UNKNOWN_USD
    monkeypatch.setenv("GLORFINDEL_MODEL_UNKNOWN_CALL_USD", "abc")
    assert _ledger(tmp_path).unknown_usd == mb.UNKNOWN_USD
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0")
    assert _ledger(tmp_path).judge(_grave(), 1).kind == "code"           # a budget of nothing


def test_a_call_outside_any_decision_is_the_real_s(tmp_path, monkeypatch):
    """M7422: a call no decision carries (none today) is counted in the real, refused once it is spent."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0.10")
    ledger = _ledger(tmp_path)
    _call(_LiteLLM(cost=0.06))
    assert ledger._state["spent"]["real"] == pytest.approx(0.06)
    fake = _LiteLLM()
    with pytest.raises(mb.Refused):
        _call(fake)
    assert fake.calls == 0


def test_one_vm_s_ordinaries_never_take_another_s_part(tmp_path):
    """M7432: a VM's ordinaries at most its share a day (3 $, MBC2) — a noisy VM refused, another still decided."""
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(), 2.96)
    assert ledger.judge(_det(), 1).card == "budget"
    assert ledger.judge(_det(vm="vm-example-02"), 1).kind == "model"
    assert ledger.judge(_grave(), 3).kind == "model"                      # its graves are not its part


def test_the_draws_of_a_decision_count_in_its_buckets(tmp_path):
    """M7429: the confirming draws run in threads, in their decision's context: each call counted on the
    decision's buckets (its VM's part), within its share."""
    ledger = _ledger(tmp_path)
    from .test_agent_nodes import _mock_llm_response
    data = _det()
    response = _mock_llm_response("block_suspicious_ip", confidence=0.95)
    response.usage = {"prompt_tokens": 4000, "completion_tokens": 300}
    with patch("litellm.completion", return_value=response), \
            patch("litellm.completion_cost", return_value=0.01):
        state, _, _ = decide_or_card(data, _decide, DecisionGate(), budget=ledger)
    assert len(state["decision_draws"]) == 3
    assert ledger._state["calls"].get("real/vm/vm-example-01") == 3
    assert ledger._state["spent"]["real/vm/vm-example-01"] == pytest.approx(0.03)


# ── It survives the restart, and resets at midnight UTC ─────────────────────────────────────────────

def test_the_count_survives_the_restart_and_resets_at_midnight_utc(tmp_path):
    """M7424, M7425: what is spent today is read again by the next watch; at midnight UTC, from zero —
    a watch that runs across it too."""
    clock = _Clock()
    ledger = _ledger(tmp_path, clock=clock)
    _spend(ledger, _det(), 0.4)
    again = _ledger(tmp_path, clock=clock)
    assert again._state["spent"]["real"] == pytest.approx(0.4)
    assert "real $0.40 / $5.00" in again.said()
    clock.t += 24 * 3600
    assert again.judge(_det(), 1).kind == "model" and again._state["spent"] == {}
    assert _ledger(tmp_path, clock=clock)._state["spent"] == {}


def test_the_count_is_written_with_the_bounds_the_watch_reads(tmp_path, monkeypatch):
    """GRD1 (#1364), M8713: the bounds in force beside the count — the console's Guardrails show a bound the watch
    wrote, never one of its own environment. A bound changed for the next watch, written so at its first save."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "7")
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(), 0.4)
    raw = json.loads((tmp_path / "model_budget.json").read_text())
    assert raw["limits"] == {"real": 7.0, "exercise": 5.0, "campaign": 2.0}
    assert raw["spent"]["real"] == pytest.approx(0.4)
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "3")
    again = _ledger(tmp_path)
    assert again._state["spent"]["real"] == pytest.approx(0.4)          # the count read back as before
    _spend(again, _det(), 0.1)
    assert json.loads((tmp_path / "model_budget.json").read_text())["limits"]["real"] == 3.0


def test_an_unreadable_count_without_a_journal_is_counted_full_but_for_the_graves_reserve_and_said(tmp_path):
    """PRT3b: never from zero in silence — no journal of the day to rebuild it, the day counted full but for
    the graves' reserve, said on the start line."""
    (tmp_path / "model_budget.json").write_text("{not json")
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"]["real/rest"] == pytest.approx(mb.REAL_USD - mb.GRAVE_FLOOR_USD)
    assert "unreadable" in ledger.note and "counted full" in ledger.said()


def test_the_breaker_says_it_tripped_once_a_day(tmp_path):
    """M7426: the real's breaker tripped — one card `model_budget_tripped` for it, not one per detection,
    nor again after a restart; the next day, a new one if it trips again."""
    clock = _Clock()
    ledger = _ledger(tmp_path, clock=clock)
    _exhaust(ledger)
    for _ in range(3):
        ledger.judge(_grave(), 3)
    ledger = _ledger(tmp_path, clock=clock)         # the watch restarted: the former one is gone
    ledger.judge(_grave(), 3)
    real = [c for c in _cards(mb.TYPE) if "the real budget:" in c["reason"]]
    assert len(real) == 1 and "midnight UTC" in real[0]["reason"]
    clock.t += 24 * 3600
    _exhaust(ledger)
    ledger.judge(_grave(), 3)
    assert len([c for c in _cards(mb.TYPE) if "the real budget:" in c["reason"]]) == 2


def test_the_watch_installs_its_breaker_as_the_guard_of_its_calls():
    """The watch's dispatcher holds the ledger and installs it: every call of its process goes through it."""
    from glorfindel.watch.dispatch import Dispatcher
    console = MagicMock()
    dispatcher = Dispatcher(console, threading.Lock(), MagicMock(), dry_run=True,
                            show_signal=lambda s: None, show_decision=lambda s, d: None)
    assert llm_call._GUARD is dispatcher.budget and dispatcher.budget.dry_run
    said = " ".join(str(c.args[0]) for c in console.print.call_args_list)
    assert "model budget: real $0.00 / $5.00" in said and "this watch's only bound" in said


def test_a_breaker_that_raises_never_loses_a_detection(tmp_path):
    """A fault of the breaker's judgement: the detection is decided all the same, its calls still checked one
    by one by the guard — never a grave dropped for the breaker."""
    ledger = _ledger(tmp_path)

    def broken(data, share):
        raise RuntimeError("unreadable")

    ledger.judge = broken
    seen = []
    state, _, _ = decide_or_card(_grave(), lambda d: seen.append(d) or {"decision_model": ""}, DecisionGate(),
                                 budget=ledger)
    assert state is not None and len(seen) == 1


# ── The review of PRT2 ──────────────────────────────────────────────────────────────────────────────

def test_without_the_guard_a_429_stays_a_failed_cycle():
    """M7474: outside the watch (the harness, `glorfindel respond` by hand), the provider's limit is a failed
    cycle as before — no snapshot the harness would count as a valid decision."""
    assert llm_call._GUARD is None
    with patch("litellm.completion", side_effect=_Limit("Rate limit reached for requests")):
        state = _decide(_grave())
    assert state["cycle_error"] and state["action"] == "" and state["escalate"]
    assert not mb.refused(_Limit("rate limit")) and mb.refused(mb.Refused("x"))


def test_a_release_on_the_code_s_path_says_its_precondition(tmp_path):
    """M7475: a release after a restore, the budget spent — its precondition read as for the model's: a
    recovery_complete Glorfindel did not emit is said, a vouched one names what its disk may replay; the VM
    stays isolated, the card a human's."""
    from glorfindel import signal_origin
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    release = {**_grave(), "event": "recovery_complete",
               "raw_signal": {"replay_vectors": ["CustomScript"]}}
    with patch("litellm.completion") as model:
        unknown, _, _ = decide_or_card(release, _decide, DecisionGate(), budget=ledger)
        vouched = {**release, "signal_id": "recovery-vouched"}
        signal_origin.vouch(vouched)
        known, _, _ = decide_or_card(vouched, _decide, DecisionGate(), budget=ledger)
    model.assert_not_called()
    for state in (unknown, known):
        assert state["escalate"] and state["action"] == "release_isolation"
        assert state["escalation_reason"].startswith("Décision du code, sans appel au modèle (PRT2)")
        assert state["held_by"] == "release_precondition"
    assert "n'a pas émis" in unknown["escalation_reason"]
    assert "CustomScript" in known["escalation_reason"]


def test_an_unattributed_grave_on_the_code_s_path_is_the_attribution_s_card(tmp_path):
    """M7476: a grave detection that names no VM, the budget spent: never a snapshot run alone on the VM it is
    only filed on — the attribution's card."""
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    data = _grave(attribution="unattributed", candidates=["vm-example-01", "vm-example-02"])
    with patch("litellm.completion"):
        state, _, _ = decide_or_card(data, _decide, DecisionGate(), budget=ledger)
    assert state["escalate"] and state["held_by"] == "attribution" and not state["uncontained"]
    assert "sans appel au modèle" in state["escalation_reason"]


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_the_floor_s_pair_on_the_code_s_path_proposes_the_isolation_never_runs_it(tmp_path, mode):
    """M7477: B3a's pair confirmed on the VM, the budget spent: the floor proposes isolate_vm — never run, in
    human_only (its card in the place of the snapshot) as in non_disruptive (the snapshot alone, the floor's
    card beside it)."""
    from glorfindel import agent
    from glorfindel.agent import decide
    from .test_agent_nodes import _state
    from .test_root_floor import _incident
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    verdict = ledger.judge(_grave(), 3)
    assert verdict.kind == "code"
    incident = _incident(agent.ROOT_ELEVATION, agent.LOGIN_AFTER_BRUTE_FORCE, rid=_grave()["resource_id"])
    with patch("litellm.completion") as model:
        state = ledger.bound(verdict, lambda d: decide(
            _state(signal=d, incident=incident), model="example/model", autonomy=AutonomyConfig(default=mode)))(
            _grave())
    model.assert_not_called()
    assert state["floor"] and "'isolate_vm' proposée à un humain" in state["floor"]
    if mode == "human_only":
        assert state["escalate"] and state["action"] == "isolate_vm" and state["held_by"] == "floor"
    else:
        assert not state["escalate"] and state["action"] == "snapshot" and state["floor_card"]


def test_a_vm_already_isolated_has_no_card_of_a_detection_not_contained(tmp_path):
    """M7478: the code's snapshot on a VM the state files say isolated — contained: no `uncontained` card."""
    from glorfindel.response.state import _save_isolation_state
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    _save_isolation_state(_grave()["resource_id"], {"isolated_at": "2026-11-18T00:00:00+00:00", "rules": []})
    with patch("litellm.completion"):
        state, _, _ = decide_or_card(_grave(), _decide, DecisionGate(), budget=ledger)
    assert state["action"] == "snapshot" and state["uncontained"] == ""


def test_an_ordinary_on_the_code_s_path_does_nothing_a_card(tmp_path):
    """M7479: an ordinary detection whose call met the provider's limit: no action, not even a snapshot —
    a card `undecided_detection`."""
    _ledger(tmp_path)
    with patch("litellm.completion", side_effect=_Limit("rate limit")):
        state = _decide(_det())
    assert state["action"] == "" and state["escalate"] and state["held_by"] == "model_budget"
    assert not state.get("cycle_error") and not state["uncontained"]


def test_a_response_without_usage_is_an_unknown_cost(tmp_path):
    """M7480: no `usage`, or no token in, is an unknown cost — whatever LiteLLM says of it."""
    ledger = _ledger(tmp_path)

    class _Bare(_LiteLLM):
        def completion(self, **kwargs):
            self.calls += 1
            return {"choices": [], "usage": {"prompt_tokens": 0}}

    _call(_Bare(cost=0.001))
    assert ledger._state["spent"]["real"] == pytest.approx(mb.UNKNOWN_USD) and ledger._state["unknown"]["real"] == 1


def test_a_count_with_a_value_unreadable_is_rebuilt_from_the_journal_and_said_on_a_card(tmp_path):
    """PRT3b: a value that does not read — the journal of the day rebuilds the count, a card says it."""
    _spend(_ledger(tmp_path), _det(), 0.3)
    (tmp_path / "model_budget.json").write_text(json.dumps({
        "version": 1, "day": "2026-11-18", "spent": {"real": 1.0}, "calls": {"real": "x"}, "unknown": {},
        "tripped": {}}))
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"]["real"] == pytest.approx(0.3) and "value unreadable" in ledger.note
    assert [c for c in _cards(mb.TYPE) if "rebuilt from the day's journal" in c["reason"]]


def test_each_kind_of_bucket_says_what_stops_and_what_goes_on(tmp_path):
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(), 2.99)
    ledger.judge(_det(), 1)                                      # its VM's part
    said = " ".join(c["reason"] for c in _cards(mb.TYPE))
    assert "this VM's ordinary detections become cards; the other VMs and the grave detections go on" in said


def test_a_gate_that_raises_gives_the_share_back(tmp_path):
    ledger = _ledger(tmp_path)

    class _Broken(DecisionGate):
        def admit(self, *a, **kw):
            raise RuntimeError("broken")

    with pytest.raises(RuntimeError):
        decide_or_card(_grave(), lambda d: {}, _Broken(), budget=ledger)
    assert ledger._flight == {ledger._loose}


# ── MBC1 (#1394; Jonathan's first real breaker, on Imladris 30/11) ────────────────────────────────────────────────

def test_the_card_says_what_the_refused_decision_asked():
    """M8884: « $0.69 counted today, at most $1.00 » alone — read as a breaker tripped at 69 %: what this decision asked
    (its calls at the unknown price) is said, beside what is counted and held."""
    ledger = mb.Ledger.__new__(mb.Ledger)
    ledger._state, ledger._flight, ledger.unknown_usd = {"spent": {"real/vm/vm-celebrimbor-bree": 0.69}}, set(), 0.05
    ledger._limit = lambda key: 1.0
    key, why, read_back = ledger._refusal(("real/vm/vm-celebrimbor-bree",), 7)
    assert key == "real/vm/vm-celebrimbor-bree"
    # The code's path's form, French as before to the byte, without what this one asked (read back by the model).
    assert read_back == ("la part de la VM vm-celebrimbor-bree : 0.69 $ comptés aujourd'hui (UTC), 0.00 $ réservés par "
                         "les décisions en cours, au plus 1.00 $")
    assert why == ("the share of VM vm-celebrimbor-bree: $0.69 counted today (UTC) + $0.00 held by the decisions in "
                   "flight + $0.35 asked by this one (7 calls at $0.05) is past its bound, $1.00")
    assert ledger._refusal(("real/vm/vm-celebrimbor-bree",), 6) is None            # $0.30 fits: what the breaker did before
    ledger._state["spent"]["real/vm/vm-celebrimbor-bree"] = 0.99
    assert "+ $0.05 asked by this one (1 call at $0.05)" in ledger._refusal(("real/vm/vm-celebrimbor-bree",), 1)[1]


_SIX = {"real": "real", "real/rest": "real", "real/noncritical": "real", "real/vm/vm-a": "vm",
        "exercise": "exercise", "exercise/run/camp-1": "campaign"}


def test_each_bucket_s_steps_name_the_variable_that_sets_it(tmp_path, monkeypatch):
    """M8885: every card said the real's variable — a VM's share is set by its own (GLORFINDEL_MODEL_VM_USD_PER_DAY).
    The six kinds of bucket, each its variable from `_ENV`, and that variable does set its bound (read by the ledger)."""
    for key, env in _SIX.items():
        steps = mb._alert_steps(key)
        assert len(steps) == 3 and mb._ENV[env] in steps[1], key
        assert [v for v in mb._ENV.values() if v in steps[1]] == [mb._ENV[env]], key        # that one, no other
        monkeypatch.setenv(mb._ENV[env], "9")
        before = _ledger(tmp_path)._limit(key)
        monkeypatch.setenv(mb._ENV[env], "11")
        assert _ledger(tmp_path)._limit(key) == pytest.approx(before + 2), key              # its bound follows it
        monkeypatch.delenv(mb._ENV[env])
    assert "Wait for a call to be served" in mb._alert_steps("provider")[1]
    assert not any(v in mb._alert_steps("provider")[1] for v in mb._ENV.values())


def test_the_cards_the_model_did_not_see_are_named_as_the_console_shows_them():
    """M8886: the step named the cards by their types (undecided_detection, uncontained_detection) — never what the
    operator reads in To judge. The console's own words, read in glorfindel.js."""
    from pathlib import Path
    page = (Path(__file__).resolve().parents[2] / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    step = mb._alert_steps("real/vm/vm-a")[0]
    for shown in ("Detection not decided by the model — triage by hand", "detection not contained (snapshot only)"):
        assert f"'{shown}'" in page and f"“{shown}”" in step
    assert "undecided_detection" not in step and "uncontained_detection" not in step


def test_the_breaker_itself_is_unchanged(tmp_path):
    """M8887: MBC1 changes what the card says, never what trips: each bucket at its bound, to the cent."""
    ledger = _ledger(tmp_path)
    assert [ledger._limit(k) for k in _SIX] == pytest.approx([5.0, 4.0, 5.0, 3.0, 5.0, 2.0])     # a VM's: 3 $, MBC2
    for key in _SIX:
        ledger._state["spent"] = {key: ledger._limit(key) - 0.05}
        assert ledger._refusal((key,), 1) is None, key                                  # its last call fits
        ledger._state["spent"] = {key: ledger._limit(key) - 0.04}
        assert ledger._refusal((key,), 1)[0] == key, key                                # one cent past: refused


def line(state) -> str:
    """A cycle's line in the memory, as the model reads it back (memory._cycle_to_text)."""
    from glorfindel.memory import _cycle_to_text
    sig = state["signal"]
    return _cycle_to_text({"ttp": sig.get("ttp", ""), "severity": sig.get("severity", ""),
                           "resource_type": sig.get("resource_type", ""), "event": sig.get("event", ""),
                           "action": state["action"], "reasoning": state["reasoning"], "outcome": None})


# The memory's lines of three cycles of the code's path, as the model reads them back (memory._cycle_to_text).
def _code_path_lines(tmp_path) -> dict:
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    with patch("litellm.completion"):
        grave, _, _ = decide_or_card(_grave(), _decide, DecisionGate(), budget=ledger)
        release, _, _ = decide_or_card({**_grave(), "event": "recovery_complete"}, _decide, DecisionGate(), budget=ledger)
    _ledger(tmp_path / "fresh")
    with patch("litellm.completion", side_effect=_Limit("Rate limit reached for requests")):
        ordinary = _decide(_det())
    return {"grave": line(grave), "ordinary": line(ordinary), "release": line(release)}


# Computed on origin/main (54176d9b), before MBC1: what the model reads back of a cycle of the code's path never changes
# with the breaker's card (review of Driver: ENG1d, ENG1e keep these words until the prompt's own run).
CODE_PATH_LINE_SHA256 = {
    "grave": "cfa8615fcdb49976d33a2a3978bda21d1620cb7616bd8562837dcf31784548aa",
    "ordinary": "f5bd971cdc91deb2832e0add96e40e7b668a89756fee52993c09716c5c003396",
    "release": "b1c9500f69187059edbdcfbe48686256fb345212dc9548fb927ba17f64e3710f",
}


def test_what_the_model_reads_back_of_the_code_s_path_is_unchanged(tmp_path):
    """MBC1 (review of Driver): the reasoning of a decision of the code — a grave refused by the budget, an
    ordinary under the provider's limit, a release after a restore — is what the model reads back of its past cycles;
    its words those of origin/main to the byte, whatever the breaker's card says."""
    import hashlib
    lines = _code_path_lines(tmp_path)
    assert "budget du modèle épuisé, le budget du réel : 5.40 $ comptés" in lines["grave"]
    assert "limite du fournisseur du modèle (Rate limit reached for requests)" in lines["ordinary"]
    assert {k: hashlib.sha256(v.encode()).hexdigest() for k, v in lines.items()} == CODE_PATH_LINE_SHA256



# ── MBC2 (#1463; a real brute force not decided on a VM's share, Imladris 01/12; the maintainer's decision of 02/12) ─

def test_a_vm_s_share_is_three_dollars_a_day(tmp_path, monkeypatch):
    """M9852: at 1 $, an exposed VM blocked one attacker a day alone — a decision on a brute force cost about 0.63 $
    on 01/12, and the next, 8 calls asked (0.40 $), no longer fitted: a card, no action. Its share 3 $ by default:
    five decided the same day, each by the model; the sixth a card. The variable still sets it."""
    monkeypatch.delenv(mb._ENV["vm"], raising=False)
    assert mb.VM_USD == 3.0
    ledger = _ledger(tmp_path)
    assert ledger._limit("real/vm/vm-example-01") == pytest.approx(3.0)
    for _ in range(5):
        verdict = ledger.judge(_det(), 8)
        assert verdict.kind == "model"                          # admitted: its 8 calls fit beside what is spent
        ledger.done(verdict)
        _spend(ledger, _det(), 0.63)                            # what the decision of 01/12 cost
    assert ledger.judge(_det(), 8).card == "budget"             # 3.15 $ spent: the sixth, a card
    assert ledger.judge(_det(vm="vm-example-02"), 8).kind == "model"
    monkeypatch.setenv(mb._ENV["vm"], "1")
    assert _ledger(tmp_path / "one")._limit("real/vm/vm-example-01") == pytest.approx(1.0)


def test_the_card_of_a_detection_the_budget_held_says_what_it_asked(tmp_path, monkeypatch):
    """M9853: the card of a detection not decided showed the code's path's French (« budget du modèle épuisé, … :
    0.63 $ comptés …, au plus 1.00 $ »), read as an error and silent on what the decision asked. It says MBC1's
    English — counted, held, asked by this one, its bound —, in the console and in its notification."""
    monkeypatch.delenv(mb._ENV["vm"], raising=False)
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(), 2.9)
    calls = DecisionGate.share(_det())
    state, why, _ = decide_or_card(_det(), lambda d: pytest.fail("decided"), DecisionGate(), budget=ledger)
    said = (f"over the model budget, the share of VM vm-example-01: $2.90 counted today (UTC) + $0.00 held by the "
            f"decisions in flight + ${calls * 0.05:.2f} asked by this one ({calls} call{'' if calls == 1 else 's'} at "
            "$0.05) is past its bound, $3.00")
    assert state is None and why == said
    card = _cards("undecided_detection")[-1]
    assert card["reason"].startswith(f"Detection without a model decision — {said}. No action")
    assert "épuisé" not in card["reason"] and "comptés" not in card["reason"]
    assert said in escalations.card_payload(card)["text"]                   # its notification says it too


def test_the_card_of_an_exercise_paused_says_what_it_asked(tmp_path):
    """M9854: the same for an exercise held by its campaign's budget: its card in English, with what it asked."""
    ledger = _ledger(tmp_path, source=_exercise_source)
    _spend(ledger, _det(exercise="run-a"), 1.99)
    state, why, _ = decide_or_card(_det(exercise="run-a"), lambda d: pytest.fail("decided"), DecisionGate(),
                                   budget=ledger)
    assert state is None and why.startswith("exercise paused, the budget of campaign run-a: $1.99 counted today (UTC)")
    reason = _cards("undecided_detection")[-1]["reason"]
    assert "asked by this one" in reason and "past its bound, $2.00" in reason and "exercice" not in reason


def test_a_grave_held_by_the_budget_keeps_the_words_the_model_reads_back(tmp_path):
    """M9855: the card's English never reaches the code's path of a grave: its reasoning — read back by the model —
    the French of before, without what was asked (the sha256 of `test_what_the_model_reads_back_…` pins it too)."""
    ledger = _ledger(tmp_path)
    _exhaust(ledger)
    verdict = ledger.judge(_grave(), 3)
    assert verdict.kind == "code"
    assert verdict.why.startswith("budget du modèle épuisé, le budget du réel : 5.40 $ comptés")
    assert verdict.decision.refused == verdict.why and "asked by this one" not in verdict.why


# A call refused beyond the share of a decision admitted (`Ledger.before`): its cycle's line in the memory. Computed
# on origin/main (a72f9fda), before MBC2, with the same bound (1 $: the default of then, set by its variable here).
BEYOND_SHARE_LINE_SHA256 = "f77d95d418245f87ac3a8cef6fd8f28ef5606b665ecb2c6cc8892dccfef8ab83"


def _beyond_share_line(tmp_path, monkeypatch) -> str:
    monkeypatch.setenv(mb._ENV["vm"], "1")
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(), 0.9)
    verdict = ledger.judge(_det(), 1)
    assert verdict.kind == "model"

    def respond(data):
        llm_call.completion_with_tool(_LiteLLM(cost=0.06), "t", model="m")       # its share's one call
        with patch("litellm.completion") as model:
            state = _decide(data)
        model.assert_not_called()
        return state
    return line(ledger.bound(verdict, respond)(_det()))


def test_what_the_model_reads_back_of_a_call_beyond_its_share_is_unchanged(tmp_path, monkeypatch):
    """M9856: an ordinary admitted, its call beyond its share refused — its decision the code's, its reasoning in
    the memory the words of before to the byte: MBC2 changes the cards, never what the model reads back."""
    import hashlib
    said = _beyond_share_line(tmp_path, monkeypatch)
    assert "budget du modèle épuisé, la part de la VM vm-example-01 : 0.96 $ comptés" in said
    assert hashlib.sha256(said.encode()).hexdigest() == BEYOND_SHARE_LINE_SHA256


# ── MBC2b (#1644; the two cards MBC2 left in French: the provider's limit, an ordinary held by the code) ──────────

def _slowed_twice(tmp_path) -> tuple[mb.Ledger, _Clock]:
    """The provider's limit met twice: the watch slows, 60 s from the second, read 5 s later."""
    clock = _Clock()
    ledger = _ledger(tmp_path, clock=clock)
    for _ in range(2):
        with pytest.raises(_Limit):
            _call(_LiteLLM(raises=_Limit("rate limit")))
    clock.t += 5
    return ledger, clock


def test_the_card_of_the_provider_s_limit_says_it_in_english(tmp_path):
    """M9892: while the watch slows for the provider's limit, an ordinary's card `provider_limit` (an exercise's
    the same) said the code's path's French (« limite du fournisseur du modèle atteinte (2 fois de suite) : la
    watch ralentit encore 56 s »); it says it in English, in the console and in its notification. The wait of a
    grave, which only the watch's console says (« Waiting for model budget »), in English too."""
    ledger, _ = _slowed_twice(tmp_path)
    said = "the model provider's limit reached (2 in a row): the watch slows down for 56 s more"
    state, why, _ = decide_or_card(_det(), lambda d: pytest.fail("decided"), DecisionGate(), budget=ledger)
    assert state is None and why == said
    card = _cards("undecided_detection")[-1]
    assert card["reason"].startswith(f"Detection without a model decision — {said}. No action")
    assert "fournisseur" not in card["reason"] and "ralentit" not in card["reason"]
    assert said in escalations.card_payload(card)["text"]
    assert ledger.judge(_det(exercise="run-a"), 3).why == said
    clock = _Clock()
    wait = _ledger(tmp_path / "once", clock=clock)
    with pytest.raises(_Limit):
        _call(_LiteLLM(raises=_Limit("rate limit")))
    clock.t += 5
    verdict = wait.judge(_grave(), 3)
    assert verdict.kind == "wait" and verdict.why == ("the model provider's limit reached (1 in a row): the watch "
                                                      "slows down for 26 s more")
    assert dq._KIND_WORD["provider_limit"] == "provider limit"         # its label beside the sentence, unchanged


# A grave on the code's path while the watch slows (`Ledger._slowed`, the limit met twice): its cycle's line in the
# memory. Computed on origin/main (9f6ecb34), before MBC2b.
SLOWED_GRAVE_LINE_SHA256 = "460b383555551b6f6ff93ab0b6c21d11aa9b1685b6a7402317d2ecb1658bb52a"


def test_what_the_model_reads_back_of_a_grave_slowed_by_the_provider_is_unchanged(tmp_path):
    """M9893: the card's English never reaches the code's path of a grave: its reasoning — read back by the model —
    the French of before to the byte."""
    import hashlib
    ledger, _ = _slowed_twice(tmp_path)
    with patch("litellm.completion") as model:
        grave, _, _ = decide_or_card(_grave(), _decide, DecisionGate(), budget=ledger)
    model.assert_not_called()
    said = line(grave)
    assert "limite du fournisseur du modèle atteinte (2 fois de suite) : la watch ralentit encore 56 s." in said
    assert hashlib.sha256(said.encode()).hexdigest() == SLOWED_GRAVE_LINE_SHA256


# An ordinary on the code's path, its card filed (`escalate_to_human`): its cycle's line in the memory, the outcome
# as `store_cycle` writes it — its card's reason in it, which the model reads back. Computed on origin/main
# (9f6ecb34), before MBC2b.
ORDINARY_HOLD_LINE_SHA256 = "23debaa931f5f283ea3b5474d5e665ede429f161c95a0cbd3601283a64ebb982"


def test_an_ordinary_held_by_the_code_says_it_in_english_its_reason_read_back_unchanged(tmp_path):
    """M9894: an ordinary on the code's path (`_ordinary_hold`) had for its card's steps the snapshot's — « the code
    alone only takes the snapshot » — and no word in English of why it was held. Its steps say it in English, and
    that the code took no action. Its reason stays French to the byte: `escalate_to_human` copies it into the
    cycle's outcome, and the model reads the outcome back (memory._cycle_to_text)."""
    import hashlib
    from glorfindel.agent import escalate_to_human
    from glorfindel.memory import _cycle_to_text
    _ledger(tmp_path)
    with patch("litellm.completion", side_effect=_Limit("Rate limit reached for requests")):
        ordinary = _decide(_det())
    out = escalate_to_human({**ordinary, "dry_run": False})
    card = _cards("undecided_detection")[-1]
    assert card["suggested_steps"] == list(mb._ORDINARY_STEPS)
    assert card["suggested_steps"][0].startswith("An ordinary detection the model did not decide")
    assert "the code took no action" in card["suggested_steps"][1]
    assert not any("snapshot" in s for s in card["suggested_steps"])
    assert card["reason"].endswith("Détection ordinaire : aucune action, triage humain.")
    sig = out["signal"]
    said = _cycle_to_text({"ttp": sig["ttp"], "severity": sig["severity"], "resource_type": sig["resource_type"],
                           "event": sig["event"], "action": out["action"], "reasoning": out["reasoning"],
                           "outcome": str(out["outcome"])})
    assert "'reason': 'Décision du code, sans appel au modèle (PRT2)" in said
    assert hashlib.sha256(said.encode()).hexdigest() == ORDINARY_HOLD_LINE_SHA256

# ── LIM1 (#1426; the 0.7.1 on Imladris: « limit unknown » until the watch's first call) ─────────────────────────

def _old_count(tmp_path, **over) -> dict:
    """The day's count as a watch of before GRD1 wrote it: no `limits`."""
    raw = {"version": 1, "day": "2026-11-18", "spent": {"real": 0.53, "real/rest": 0.53}, "calls": {"real": 9},
           "unknown": {}, "tripped": {}, **over}
    (tmp_path / "model_budget.json").write_text(json.dumps(raw))
    return raw


def test_a_count_without_its_bounds_is_written_with_them_at_the_start(tmp_path):
    """M8973: the count of a watch of before written again only at its first call — the console said « limit
    unknown » meanwhile. Written at the start: the bounds in force, the count identical."""
    before = _old_count(tmp_path)
    _ledger(tmp_path)
    after = json.loads((tmp_path / "model_budget.json").read_text())
    assert after["limits"] == {"real": mb.REAL_USD, "exercise": mb.EXERCISE_USD, "campaign": mb.CAMPAIGN_USD}
    assert {k: after[k] for k in before} == before                                   # nothing counted, nothing lost
    first = tmp_path / "first"                                                      # a first start: today's, from zero
    _ledger(first)
    assert json.loads((first / "model_budget.json").read_text())["spent"] == {}


def test_a_count_that_does_not_read_is_never_written_at_the_start(tmp_path):
    """M8974: a count unreadable written at the start — its fresh count from zero: the breaker reopened by a start.
    Left as it is; nor one of another form, nor one rebuilt from the journal or counted full, nor in dry-run."""
    path = tmp_path / "model_budget.json"
    for raw in ("{not json", json.dumps({"version": 2, "day": "x"})):
        path.write_text(raw)
        _ledger(tmp_path)
        assert path.read_text() == raw
    path.unlink()
    (tmp_path / "model_calls").mkdir(exist_ok=True)                                 # absent, its journal's folder there
    ledger = _ledger(tmp_path)
    assert "counted full" in ledger.note and not path.exists()                      # full in memory, the file untouched
    dry = tmp_path / "dry"
    _old_count(dry.mkdir() or dry)
    raw = (dry / "model_budget.json").read_text()
    mb.Ledger(dry / "model_budget.json", clock=_Clock(), dry_run=True,
              journal=model_journal.Journal(dry / "model_calls", dry / "planner"))
    assert (dry / "model_budget.json").read_text() == raw


# ── SEC-L (#1985): a call outside any decision, made for an exercise, is the exercises' ──────────────────────────────

def test_a_call_under_an_exercise_charge_is_counted_in_the_exercises_never_the_real(tmp_path):
    """M5327: the report of a campaign pulled from the exercise channel (analysis/hosted_report.py) is made outside
    any decision, under `llm_call.exercise_charge` — counted in `exercise` and its campaign's bucket, never the
    real's; held in flight while it runs, given back once it ended. Without the charge, the real's, as before."""
    ledger = _ledger(tmp_path)
    fake = _LiteLLM(cost=0.25)
    seen = []

    class _Seen(_LiteLLM):
        def completion(self, **kwargs):
            seen.append(set(ledger._flight) - {ledger._loose})
            return super().completion(**kwargs)

    with llm_call.exercise_charge("camp-example"):
        llm_call.completion_with_tool(_Seen(cost=0.25), "campaign_report", model="example/model")
    spent = ledger._state["spent"]
    assert spent.get("exercise") == pytest.approx(0.25)
    assert spent.get("exercise/run/camp-example") == pytest.approx(0.25)
    assert spent.get("real", 0.0) == 0.0
    assert len(seen) == 1 and [d.keys for d in seen[0]] == [("exercise", "exercise/run/camp-example")]
    assert ledger._flight == {ledger._loose}                                        # given back
    _call(fake)                                                                     # outside, no charge
    assert ledger._state["spent"].get("real") == pytest.approx(0.25)


def test_the_exercises_exhausted_a_call_under_their_charge_is_refused_never_made(tmp_path):
    """M5327: the exercises' 5 $ spent — a campaign's report call is refused before it is made (a `Refused`, which
    the hosted report tells from a failure: `llm_call.Refused`), nothing held; the real still goes on."""
    ledger = _ledger(tmp_path, source=_exercise_source)
    for run in ("run-a", "run-b", "run-c"):
        _spend(ledger, _det(exercise=run), 1.9)
    fake = _LiteLLM()
    with llm_call.exercise_charge("camp-example"), pytest.raises(llm_call.Refused) as refused:
        _call(fake)
    assert isinstance(refused.value, mb.Refused) and fake.calls == 0
    assert ledger._flight == {ledger._loose}
    _call(fake)                                                                     # the real: made
    assert fake.calls == 1


def test_a_count_that_fails_before_its_lock_counts_the_unknown_price_and_ends_the_call_in_flight(tmp_path,
                                                                                               monkeypatch):
    """SEC-L, M5376: `after` fails before its lock (its price unread) — never raises, the call counted at the
    unknown price (`unknown_usd`), never 0, and no longer in flight: an exercise's draw outside any decision leaves
    the flight, the real's own call count falls back, never a pending draw held until a restart."""
    ledger = _ledger(tmp_path)

    def _broken(exc):
        raise RuntimeError("broken")

    monkeypatch.setattr(mb, "provider_limited", _broken)
    with llm_call.exercise_charge("camp-example"):
        _call(_LiteLLM(cost=0.25))
    assert ledger._flight == {ledger._loose}
    assert ledger._pending("exercise") == 0 and ledger._pending("exercise/run/camp-example") == 0
    _call(_LiteLLM(cost=0.25))                                                      # the real's, outside any decision
    assert ledger._loose.calls == 0 and ledger._pending("real") == 0
    spent = ledger._state["spent"]
    assert spent["exercise"] == pytest.approx(ledger.unknown_usd)                   # the unknown price, never 0
    assert spent["exercise/run/camp-example"] == pytest.approx(ledger.unknown_usd)
    assert spent["real"] == pytest.approx(ledger.unknown_usd)
    assert ledger._state["unknown"]["real"] == 1


def test_a_count_that_fails_at_every_call_still_ends_in_a_refusal_of_the_real(tmp_path, monkeypatch):
    """SEC-L, M5376: the count fails at every call (its price never read), the real at 1 $ a day — each call counted
    at the unknown price (0.05 $): the real refuses after 20, never lets 200 through uncounted."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "1.0")
    ledger = _ledger(tmp_path)

    def _broken(exc):
        raise RuntimeError("broken")

    monkeypatch.setattr(mb, "provider_limited", _broken)
    fake = _LiteLLM(cost=0.0)
    with pytest.raises(llm_call.Refused):
        for _ in range(200):
            _call(fake)
    assert fake.calls == 20
    assert ledger._state["spent"]["real"] == pytest.approx(1.0)
    assert ledger._pending("real") == 0
