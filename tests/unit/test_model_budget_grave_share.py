"""SEC-O (#1998; audit of 04/12, V-05; the maintainer's decisions of 11/12, « 3 $ par VM, comme les ordinaires »,
« Sauf les VM critiques »): a share per VM for the graves of VMs not critical (glorfindel/model_budget.py, its
docstring; docs/raisonnement.md, docs/operations.md, « Le budget du modèle »).

A grave on a VM not critical drew on the graves' envelope with no share of its own: with the enquiry in a loop
(ENQ5a: ×2 to ×4 a decision), one noisy VM could empty the envelope of the others. Now each draws on its own bucket,
`real/grave/vm/<vm>`, at most `VM_USD` a day — the same variable as the ordinaries' share, `real/vm/<vm>`, kept
apart: a VM's ordinaries never eat its graves' share, nor the reverse. Spent, the next grave of that VM goes the
code's path (the snapshot, its card, B3a's floor), no call — the same path, the same words as any refusal, the share
named. A grave on a critical object has no such share: only the general breaker sends it to the code's path. The
next day (UTC), the share starts again.

Every identifier is made up (repository public). No Azure, no model: a fake LiteLLM through the guard.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest

from glorfindel import decision_queue as dq
from glorfindel import model_budget as mb
from glorfindel.decision_queue import DecisionGate, decide_or_card

from .test_model_budget import (CRITICAL_VM, _call, _cards, _Clock, _decide, _det, _grave, _ledger, _LiteLLM,
                                _spend)

SHARE = "real/grave/vm/vm-example-01"


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.delenv(mb._ENV["vm"], raising=False)
    dq._SEEN.clear()
    yield
    dq._SEEN.clear()


def _admitted(ledger: mb.Ledger, data: dict, share: int = 1) -> mb.Verdict:
    verdict = ledger.judge(data, share)
    ledger.done(verdict)
    return verdict


def test_a_vm_not_critical_that_spent_its_graves_share_goes_the_code_s_path(tmp_path):
    """M7159, M7161, M7163, M7164: graves on one VM not critical, up to 3 $ — at 2.95 $ one more call fits, to the
    cent; at 2.96 $ the next grave of that VM goes the code's path: no call to the model, the snapshot, the share
    named in its reason (French, read back by the model) and on the breaker's card. The real (5 $) is far."""
    ledger = _ledger(tmp_path)
    for _ in range(5):
        _spend(ledger, _grave(), 0.59)
    assert ledger._state["spent"][SHARE] == pytest.approx(2.95)
    admitted = _admitted(ledger, _grave())
    assert admitted.kind == "model" and admitted.decision.keys == ("real", "real/noncritical", SHARE)
    _spend(ledger, _grave(), 0.01)
    verdict = _admitted(ledger, _grave())
    assert verdict.kind == "code"
    assert verdict.why == ("budget du modèle épuisé, la part des graves de la VM vm-example-01 : 2.96 $ comptés "
                           "aujourd'hui (UTC), 0.00 $ réservés par les décisions en cours, au plus 3.00 $")
    assert ledger._state["spent"]["real"] == pytest.approx(2.96)                    # the real is not what refused
    with patch("litellm.completion") as model:
        state, why, wait = decide_or_card(_grave(), _decide, DecisionGate(), budget=ledger)
    model.assert_not_called()
    assert state["action"] == "snapshot" and state["decision_model"] == "" and not state.get("cycle_error")
    assert "sans appel au modèle" in state["reasoning"] and "la part des graves de la VM vm-example-01" in state["reasoning"]
    assert "la part des graves de la VM vm-example-01" in state["uncontained"]
    card = [c for c in _cards(mb.TYPE) if c["signal_id"].endswith(SHARE)]
    assert len(card) == 1 and "this VM's grave detections go the code's path" in card[0]["reason"]
    assert "the grave detections' share of VM vm-example-01: $2.96 counted today" in card[0]["reason"]
    assert mb._ENV["vm"] in card[0]["suggested_steps"][1]


def test_a_neighbour_keeps_its_share_and_the_vm_s_ordinaries_go_on(tmp_path):
    """M7159, M7162: the share is the VM's own — a neighbour's graves are decided by the model on their own bucket, and
    the VM's ordinaries draw on theirs (`real/vm/<vm>`), never its graves'."""
    ledger = _ledger(tmp_path)
    for _ in range(5):
        _spend(ledger, _grave(), 0.6)
    assert _admitted(ledger, _grave()).kind == "code"
    neighbour = _admitted(ledger, _grave("vm-example-02"), 3)
    assert neighbour.kind == "model"
    assert neighbour.decision.keys == ("real", "real/noncritical", "real/grave/vm/vm-example-02")
    ordinary = _admitted(ledger, _det(), 3)
    assert ordinary.kind == "model" and SHARE not in ordinary.decision.keys
    assert "real/vm/vm-example-01" in ordinary.decision.keys
    _spend(ledger, _det(), 0.5)
    assert ledger._state["spent"][SHARE] == pytest.approx(3.0)                      # its ordinaries never counted there


def test_a_grave_on_a_critical_vm_has_no_share(tmp_path):
    """M7160: a grave on a critical object keeps the whole envelope (the maintainer's decision of 24/11) — 4 $ of
    graves on it, the next still decided by the model; only the general breaker stops it."""
    ledger = _ledger(tmp_path, critical=(CRITICAL_VM,))
    for _ in range(5):
        _spend(ledger, _grave(CRITICAL_VM), 0.8)
    verdict = _admitted(ledger, _grave(CRITICAL_VM), 3)
    assert verdict.kind == "model" and verdict.decision.keys == ("real", "real/critical")
    assert not any(k.startswith("real/grave/vm/") for k in ledger._state["spent"])


def test_a_call_beyond_the_decision_s_share_is_refused_by_the_vm_s_graves_share(tmp_path):
    """M7159: a grave admitted at 2.90 $ — its share's call passes; the next, beyond it, does not fit in the VM's
    graves' share: refused before it is made, the share named, as any call refused beyond its share."""
    ledger = _ledger(tmp_path)
    for _ in range(5):
        _spend(ledger, _grave(), 0.58)
    fake = _LiteLLM(cost=0.08)

    def twice(_d):
        _call(fake)
        _call(fake)

    verdict = ledger.judge(_grave(), 1)
    assert verdict.kind == "model"
    with pytest.raises(mb.Refused) as refused:
        ledger.bound(verdict, twice)(_grave())
    assert fake.calls == 1
    assert str(refused.value).startswith("budget du modèle épuisé, la part des graves de la VM vm-example-01 : 2.98 $")
    assert refused.value.figures["bucket"] == SHARE and refused.value.figures["bound"] == pytest.approx(3.0)


def test_the_next_day_the_share_starts_again(tmp_path):
    """The same window as the other buckets: midnight UTC passed, the VM's graves' share is whole again."""
    clock = _Clock()
    ledger = _ledger(tmp_path, clock=clock)
    for _ in range(5):
        _spend(ledger, _grave(), 0.6)
    assert _admitted(ledger, _grave()).kind == "code"
    clock.t += 86_400
    assert _admitted(ledger, _grave(), 3).kind == "model"
    assert ledger._state["spent"].get(SHARE, 0.0) == 0.0


def test_the_share_follows_the_vm_variable(tmp_path, monkeypatch):
    """The same variable as the ordinaries' share, GLORFINDEL_MODEL_VM_USD_PER_DAY: at 1 $, the graves' share is 1 $;
    the card names that variable, no other."""
    monkeypatch.setenv(mb._ENV["vm"], "1")
    ledger = _ledger(tmp_path)
    assert ledger._limit(SHARE) == pytest.approx(1.0) == ledger._limit("real/vm/vm-example-01")
    _spend(ledger, _grave(), 0.96)
    assert _admitted(ledger, _grave()).kind == "code"
    step = mb._alert_steps(SHARE)[1]
    assert [v for v in mb._ENV.values() if v in step] == [mb._ENV["vm"]]


def test_the_release_after_a_restore_is_never_held_by_the_vm_s_graves_share(tmp_path):
    """M7165 (the maintainer's decision of 16/12, « Exempter la levée »): the release after a restore
    (`recovery_complete`, a grave by its event) always comes from the operator's restore, never a noisy source — the
    VM's graves' share spent, the release is still decided by the model, on the graves' envelope alone; the loop
    restore → release alone stays as before. Held by that envelope and the general breaker still, as a grave on a
    critical object: the real spent, it goes the code's path."""
    ledger = _ledger(tmp_path)
    for _ in range(5):
        _spend(ledger, _grave(), 0.6)
    assert _admitted(ledger, _grave()).kind == "code"                                 # the share spent
    release = {**_grave(), "event": "recovery_complete"}
    verdict = _admitted(ledger, release)
    assert verdict.kind == "model" and verdict.decision.keys == ("real", "real/noncritical")
    for _ in range(3):
        _spend(ledger, _grave("vm-example-02"), 0.65)
    _spend(ledger, _grave("vm-example-02"), 0.01)
    assert ledger._state["spent"]["real"] == pytest.approx(4.96)
    held = _admitted(ledger, release)
    assert held.kind == "code" and "budget du modèle épuisé" in held.why
    assert "la part des graves" not in held.why
