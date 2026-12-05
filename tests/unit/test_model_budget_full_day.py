"""MBC2c (#1657): the model budget holds the day counted full, the day unreadable and the bound of zero — the
probes of the cross-review XR-MBC2 (glorfindel/model_budget.py; docs/operations.md, « Le budget du modèle dans la
watch »).

- **P2, the day counted full**: while the day carries `filled`, an ordinary and an exercise are refused, whatever
  the reserve read later; the graves keep their reserve; `filled` written holds across a restart the same day and
  drops at midnight UTC.
- **P1, the day of the count**: only a valid day of before is a new day; a day absent, unreadable or to come is a
  count lost — rebuilt from the day's journal, else counted full, said; never written at the start (LIM1).
- **P4, the bound of zero**: a bound ≤ 0 refuses any call; the rounding never opens a bucket nil or full.
- **P7, P8, P5/P10**: a call refused beyond its share says what it asked on its card, its figures beside its words;
  the provider's limit is said by its status and its kind, never its body, on a card and in the alert; its card
  `provider_limit` says a cool-down and the provider's limits, never the day's budget.

Every identifier is made up (repository public). No Azure, no model: a fake LiteLLM through the guard.
"""
from __future__ import annotations

import json
import shutil
from unittest.mock import patch

import pytest

from eregion_core import llm_call
from glorfindel import decision_queue as dq
from glorfindel import model_budget as mb
from glorfindel import model_journal
from glorfindel.config import AutonomyConfig, AutonomyRule
from glorfindel.decision_queue import DecisionGate, decide_or_card

from .test_model_budget import DAY, _Clock, _LiteLLM, _cards, _decide, _det, _grave, _ledger, _spend, line

TODAY = "2026-11-18"
ESSENTIALS = ("vm-example-db1", "vm-example-db2", "vm-example-db3")


@pytest.fixture(autouse=True)
def _fresh():
    dq._SEEN.clear()
    yield
    dq._SEEN.clear()


class _Autonomy:
    """The config's essential objects, changed between two reads — the reserve read again at each decision."""

    def __init__(self, *essential: str) -> None:
        self.set(*essential)

    def set(self, *essential: str) -> None:
        self.config = AutonomyConfig(assets=[AutonomyRule(match=m, mode="human_only", priority="essential")
                                             for m in essential])

    def __call__(self):
        return self.config


def _watch(tmp_path, autonomy, clock) -> mb.Ledger:
    ledger = mb.Ledger(tmp_path / "model_budget.json", clock=clock, source=lambda d: ("real", ""),
                       zone=lambda rid: "bench", autonomy=autonomy,
                       journal=model_journal.Journal(tmp_path / "model_calls", tmp_path / "planner"))
    mb.install(ledger)
    return ledger


# ── P2: the day counted full holds, whatever the reserve read later ─────────────────────────────────

def test_the_day_counted_full_refuses_an_ordinary_whatever_the_reserve_read_later(tmp_path):
    """M9951: a count unreadable and no journal, three essential objects — counted full but for a reserve of
    2.50 $ (the ordinaries' 2.50 $ spent). Two essential objects fewer, the reserve fell to 1.50 $ and the ordinaries'
    bound rose to 3.50 $: an ordinary was admitted. Refused, said; the graves keep their reserve."""
    clock, autonomy = _Clock(), _Autonomy(*ESSENTIALS)
    (tmp_path / "model_budget.json").write_text("{not json")
    ledger = _watch(tmp_path, autonomy, clock)
    assert ledger._state["filled"] and ledger._state["spent"]["real/rest"] == pytest.approx(2.5)
    autonomy.set()
    verdict = ledger.judge(_det(), 1)
    assert verdict.kind == "card" and verdict.card == "budget"
    assert "the day's count was lost: counted full until midnight UTC" in verdict.why
    assert "$0.05 asked by this one" in verdict.why
    assert ledger.judge(_det(exercise="run-a"), 1).kind == "card"
    assert ledger.judge(_grave(), 1).kind == "model"                                # the graves' reserve kept
    assert not any("Model breaker tripped" in c["reason"] for c in _cards(mb.TYPE))     # the count's card said it


def test_the_day_counted_full_holds_across_a_restart_the_same_day_and_drops_at_midnight(tmp_path):
    """M9951, M9952: `filled` written — the next watch the same day reads it, and refuses the ordinaries though the
    reserve fell; midnight UTC drops it with the day."""
    clock, autonomy = _Clock(), _Autonomy(*ESSENTIALS)
    (tmp_path / "model_budget.json").write_text("{not json")
    _spend(_watch(tmp_path, autonomy, clock), _grave(), 0.1)                       # a save: the count written
    assert json.loads((tmp_path / "model_budget.json").read_text())["filled"]
    autonomy.set()
    again = _watch(tmp_path, autonomy, clock)
    assert again._state.get("filled") and again.judge(_det(), 1).kind == "card"
    clock.t += 24 * 3600
    assert again.judge(_det(), 1).kind == "model" and "filled" not in again._state
    assert "filled" not in _watch(tmp_path, autonomy, clock)._state                  # the count of before: a new day


def test_a_call_beyond_its_share_is_refused_once_the_day_is_counted_full(tmp_path):
    """M9952: an ordinary admitted, then the day's journal not written (the day counted full), then the reserve
    read lower: its call beyond its share was made. Refused (`before`), its French the code's path's words."""
    clock, autonomy = _Clock(), _Autonomy(*ESSENTIALS)
    ledger = _watch(tmp_path, autonomy, clock)
    verdict = ledger.judge(_det(), 1)
    assert verdict.kind == "model"
    ledger._unjournaled("disk full")
    autonomy.set()
    ledger.judge(_grave(), 1)                                                       # the reserve read again: lower

    def respond(_data):
        llm_call.completion_with_tool(_LiteLLM(cost=0.01), "t", model="m")       # its share's one call
        with pytest.raises(mb.Refused) as refused:
            llm_call.completion_with_tool(_LiteLLM(cost=0.01), "t", model="m")
        return refused.value
    exc = ledger.bound(verdict, respond)(_det())
    assert str(exc).startswith("budget du modèle épuisé, ")
    assert "counted full until midnight UTC" in exc.said and exc.figures["bucket"] == "real/rest"
    # MBC2c r1 (M9969): its bound is the counted — the limit read now, above it, read as a call that fitted.
    assert exc.figures["bound"] == exc.figures["counted"] == pytest.approx(2.51)
    assert "au plus 2.51 $" in str(exc)


def test_the_day_counted_full_with_its_reserve_unchanged_is_the_ordinaries_breaker_tripped(tmp_path):
    """docs/operations.md, « Le jour compté plein tient jusqu'à minuit », the two cases as the code makes them. The
    reserve unchanged since the fill (three essential objects): the ordinaries' room is counted to its bound, so the
    ordinaries' breaker (`_refusal`, `real/rest`) refuses first — « past its bound, $2.50 », its alert
    `model_budget_tripped`, once. The reserve fallen since (S2, the test above): « the day's count was lost », no
    breaker more."""
    clock, autonomy = _Clock(), _Autonomy(*ESSENTIALS)
    (tmp_path / "model_budget.json").write_text("{not json")
    ledger = _watch(tmp_path, autonomy, clock)
    verdict = ledger.judge(_det(), 1)
    assert verdict.kind == "card" and verdict.card == "budget"
    assert "is past its bound, $2.50" in verdict.why and "the day's count was lost" not in verdict.why
    tripped = [c for c in _cards(mb.TYPE) if "Model breaker tripped" in c["reason"]]
    assert len(tripped) == 1 and "$2.50" in tripped[0]["reason"]
    assert ledger.judge(_det(), 1).kind == "card"
    assert len([c for c in _cards(mb.TYPE) if "Model breaker tripped" in c["reason"]]) == 1      # once a day
    assert ledger.judge(_grave(), 1).kind == "model"                                # the graves' reserve kept


# ── P1: only a valid day of before is a new day ──────────────────────────────────────────────────────

def _count_of(tmp_path, day) -> str:
    """A count of 0.40 $ spent today by an ordinary, its day then rewritten (`day`; None: taken out)."""
    clock = _Clock()
    _spend(_ledger(tmp_path, clock=clock), _det(), 0.4)
    path = tmp_path / "model_budget.json"
    raw = json.loads(path.read_text())
    if day is None:
        raw.pop("day")
    else:
        raw["day"] = day
    path.write_text(json.dumps(raw))
    return path.read_text()


@pytest.mark.parametrize("day, said", [
    (None, "the model budget's count without its day"),
    ("18/11/2026", "the model budget's count of a day unreadable"),
    ("2026-02-30", "the model budget's count of a day unreadable"),
    (20261118, "the model budget's count of a day unreadable"),
    ("2026-11-19", "the model budget's count of a day to come (2026-11-19)"),
])
def test_a_count_of_a_day_absent_unreadable_or_to_come_is_a_count_lost(tmp_path, day, said):
    """M9953, M9954: a count whose day is absent, unreadable or to come was read as a day of before — today's from
    zero, written at the start (LIM1). A count lost: rebuilt from the day's journal, said; without a journal,
    counted full; never written at the start."""
    raw = _count_of(tmp_path, day)
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"]["real"] == pytest.approx(0.4)                     # rebuilt from the journal
    assert ledger.note.startswith(said) and "rebuilt from the day's journal" in ledger.note
    assert (tmp_path / "model_budget.json").read_text() == raw                      # LIM1: never written at the start
    bare = tmp_path / "bare"
    _count_of(bare.mkdir() or bare, day)
    shutil.rmtree(bare / "model_calls")                                            # no journal of the day
    full = _ledger(bare)
    assert full._state.get("filled") and full.note.startswith(said) and "counted full" in full.note


def test_a_count_of_a_day_of_before_is_a_new_day_from_zero_written_at_the_start(tmp_path):
    """The day of before, as before: today's count from zero, nothing said, written at the start."""
    path = tmp_path / "model_budget.json"
    path.write_text(json.dumps({"version": mb.VERSION, "day": "2026-11-17", "spent": {"real": 4.0}, "calls": {},
                                "unknown": {}, "tripped": {}}))
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"] == {} and not ledger.note
    assert json.loads(path.read_text())["day"] == TODAY
    assert mb._iso_day("2026-11-17") and not mb._iso_day("2026-11-7") and not mb._iso_day(None)


# ── P4: a bound of zero refuses; the rounding never opens a bucket nil or full ────────────────────

def test_a_bound_of_zero_refuses_any_call_however_small(tmp_path, monkeypatch):
    """M9955, M9956: `GLORFINDEL_MODEL_VM_USD_PER_DAY=0` and an unknown price of 1e-10 $ — the tolerance of 1e-9 $
    let the call through a bucket of zero, and through a bucket already full."""
    monkeypatch.setenv(mb._ENV["vm"], "0")
    monkeypatch.setenv(mb._ENV["unknown"], "1e-10")
    ledger = _ledger(tmp_path)
    verdict = ledger.judge(_det(), 1)
    assert verdict.kind == "card" and "VM vm-example-01" in verdict.why
    monkeypatch.setenv(mb._ENV["vm"], "3")
    full = _ledger(tmp_path / "full")
    full._state["spent"] = {"real/vm/vm-example-01": 3.0}
    assert full._refusal(("real/vm/vm-example-01",), 1)[0] == "real/vm/vm-example-01"
    assert not mb._fits(0.0, 1e-10, 0.0) and not mb._fits(0.0, 1e-10, -1.0) and mb._fits(0.0, 0.0, 1.0)
    assert not mb._fits(3.0, 1e-13, 3.0) and not mb._fits(0.0, 1e-13, 0.0)          # never more than half asked


def test_the_last_call_that_fits_still_fits(tmp_path):
    """The rounding of a sum kept: 2.95 $ spent + one call at 0.05 $ fills the VM's 3 $ — admitted, as before."""
    ledger = _ledger(tmp_path)
    ledger._state["spent"] = {"real/vm/vm-example-01": 2.95}
    assert ledger._refusal(("real/vm/vm-example-01",), 1) is None
    ledger._state["spent"] = {"real/vm/vm-example-01": 0.1 + 0.2 + 2.65}
    assert ledger._refusal(("real/vm/vm-example-01",), 1) is None
    assert mb._fits(2.95, 0.05, 3.0) and not mb._fits(2.96, 0.05, 3.0)


# ── P7: what a call refused beyond its share asked, on its card ─────────────────────────────────────

def test_the_card_of_a_call_refused_beyond_its_share_says_what_it_asked(tmp_path):
    """M9957: an ordinary admitted, its call beyond its share refused — its card said « the call refused » without
    the figures. Its steps say what it asked, counted and held, in English; its reasoning — read back — unchanged."""
    from glorfindel.agent import escalate_to_human
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(), 2.9)
    verdict = ledger.judge(_det(), 1)
    assert verdict.kind == "model"

    def respond(data):
        llm_call.completion_with_tool(_LiteLLM(cost=0.06), "t", model="m")       # its share's one call
        with patch("litellm.completion") as model:
            state = _decide(data)
        model.assert_not_called()
        return state
    state = ledger.bound(verdict, respond)(_det())
    assert state["reasoning"].startswith("Décision du code, sans appel au modèle (PRT2) — budget du modèle épuisé, "
                                         "la part de la VM vm-example-01 : 2.96 $ comptés")
    escalate_to_human({**state, "dry_run": False})
    steps = _cards("undecided_detection")[-1]["suggested_steps"]
    assert steps[:2] == list(mb._ORDINARY_STEPS)
    assert steps[2] == ("The call refused beyond the decision's share — the share of VM vm-example-01: $2.96 counted today "
                        "(UTC) + $0.00 held by the decisions in flight + $0.05 asked by this one (1 call at $0.05) is "
                        "past its bound, $3.00.")


def test_a_refusal_keeps_its_figures_beside_its_words(tmp_path):
    """M9957: `Refused` carries its figures; read back from the state (an enquiry's turn), bounded and checked."""
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(), 2.9)
    verdict = ledger.judge(_det(), 1)

    def respond(_data):
        llm_call.completion_with_tool(_LiteLLM(cost=0.06), "t", model="m")
        with pytest.raises(mb.Refused) as refused:
            llm_call.completion_with_tool(_LiteLLM(cost=0.06), "t", model="m")
        return refused.value
    exc = ledger.bound(verdict, respond)(_det())
    assert exc.figures == {"bucket": "real/vm/vm-example-01", "counted": 2.96, "held": 0.0, "asked": 0.05,
                           "calls": 1, "bound": 3.0}
    again = mb.Refused.of(str(exc), mb.kept(exc))
    assert (str(again), again.said, again.figures) == (str(exc), exc.said, exc.figures)
    odd = mb.Refused.of("x", {"said": 7, "figures": {"n": float("nan"), "ok": 1.0}})
    assert odd.said == "7" and odd.figures == {"ok": 1.0}
    assert mb.Refused.of("x", None).figures == {} and mb.Refused("x").said == ""


# ── P8: the provider's limit by its status and its kind, never its body ─────────────────────────────

class _Limit(Exception):
    status_code = 429


BODY = "Error code: 429 - {'type': 'error', 'error': {'type': 'rate_limit_error',\n'message': 'org-0000 over 40000 tpm'}}"


def test_the_alert_of_the_provider_s_limit_never_copies_its_body(tmp_path):
    """M9958: the alert `model_budget_tripped` of the provider's limit copied two lines of the provider's body.
    Its status, its kind and the cool-down."""
    _ledger(tmp_path)
    with pytest.raises(_Limit):
        llm_call.completion_with_tool(_LiteLLM(raises=_Limit(BODY)), "t", model="m")
    reason = _cards(mb.TYPE)[-1]["reason"]
    assert "the model provider's limit (HTTP 429, rate limit) reached, a cool-down of 30 s" in reason
    assert "org-0000" not in reason and "tpm" not in reason and "Error code" not in reason
    assert mb.provider_said(type("E", (Exception,), {"status_code": True})("credit balance too low")) == \
        "the model provider's limit (credit spent)"


def test_the_card_of_an_ordinary_held_by_the_provider_never_copies_its_body(tmp_path):
    """M9959: an ordinary on the code's path for the provider's limit — its card's reason carried the body's first
    line. The card says its status and its kind; the cycle (reasoning, outcome) keeps the provider's words, which
    the model reads back."""
    from glorfindel.agent import escalate_to_human
    _ledger(tmp_path)
    with patch("litellm.completion", side_effect=_Limit(BODY)):
        ordinary = _decide(_det())
    out = escalate_to_human({**ordinary, "dry_run": False})
    card = _cards("undecided_detection")[-1]
    assert "org-0000" not in card["reason"] and "rate_limit_error" not in card["reason"]
    assert "the model provider's limit (HTTP 429, rate limit)" in card["reason"]
    assert card["reason"].endswith("Détection ordinaire : aucune action, triage humain.")
    assert "rate_limit_error" not in card.get("explanation", "")
    assert "rate_limit_error" in out["reasoning"] and "rate_limit_error" in out["outcome"]["reason"]
    assert card["suggested_steps"] == list(mb._ORDINARY_STEPS)


def test_the_card_reason_never_overrides_a_reason_changed_since(tmp_path):
    """The card's words apply to the code's path's own reason only — a reason another node wrote since is kept."""
    from glorfindel.agent import escalate_to_human
    _ledger(tmp_path)
    with patch("litellm.completion", side_effect=_Limit(BODY)):
        ordinary = _decide(_det())
    escalate_to_human({**ordinary, "escalation_reason": "another reason", "dry_run": False})
    assert _cards("undecided_detection")[-1]["reason"] == "another reason"


# ── P5, P10: the card of the provider's limit says a cool-down, never the day's budget ────────────────

def test_the_card_of_the_provider_s_limit_says_a_cool_down_and_the_provider_s_limits(tmp_path):
    """M9960: the card `provider_limit` took the budget's steps — « the budget resets at midnight UTC », « set the
    GLORFINDEL_MODEL_* variables »: neither raises the provider's limit. Its own steps: a short cool-down, the
    limits at the provider's."""
    clock = _Clock(DAY)
    ledger = _ledger(tmp_path, clock=clock)
    with pytest.raises(_Limit):
        llm_call.completion_with_tool(_LiteLLM(raises=_Limit("rate limit")), "t", model="m")
    state, why, _ = decide_or_card(_det(), lambda d: pytest.fail("decided"), DecisionGate(), budget=ledger)
    assert state is None
    steps = _cards("undecided_detection")[-1]["suggested_steps"]
    said = " ".join(steps)
    assert "GLORFINDEL_MODEL_" not in said and "midnight" not in said and "next day" not in said
    assert "30 s" in said and "at the provider" in said
    assert steps == list(dq._PROVIDER_STEPS)
    dq.record_undecided(_det(), "budget", "over the model budget")
    assert _cards("undecided_detection")[-1]["suggested_steps"] == list(dq._BUDGET_STEPS)


def test_what_the_model_reads_back_of_an_ordinary_beyond_its_share_is_unchanged_by_its_figures(tmp_path):
    """The figures go to the card's steps only: the cycle's line in the memory is the code's path's words."""
    ledger = _ledger(tmp_path)
    _spend(ledger, _det(), 2.9)
    verdict = ledger.judge(_det(), 1)

    def respond(data):
        llm_call.completion_with_tool(_LiteLLM(cost=0.06), "t", model="m")
        with patch("litellm.completion"):
            return _decide(data)
    said = line(ledger.bound(verdict, respond)(_det()))
    assert "asked by this one" not in said and "beyond the decision's share" not in said
    assert "budget du modèle épuisé, la part de la VM vm-example-01 : 2.96 $ comptés" in said
