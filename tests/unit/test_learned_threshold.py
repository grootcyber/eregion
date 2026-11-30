"""CAL1 (#1323): the confidence threshold learned per action, from the verdicts and the bench — never from the
confidence itself (glorfindel/learned_threshold.py; docs/raisonnement.md, « La porte de confiance apprise »).

- **The median**: the confidence of a decision is its draws' median, a failed call left out.
- **The table**: per action, by band, the human verdicts (0.8) and the bench confirmed (1.0); the truth of a card
  read by `apprentissage.verite`, an exercise not confirmed teaching nothing, a card the code proposed neither.
- **The minimal count** (⌈3 / target⌉: 60, 60, 15, 150 weighted verdicts) and **each target** (5, 5, 20, 2 %).
- **The asymmetry**: raising applies alone and is said (the gate's card, the cycle line, the watch); lowering is
  a card a human accepts, held again to the base, the table and the floor.
- **The floor** (0.6), **a grave technique** (never a lowered threshold), **an unreadable table** (the base, said).
- **The release** pays its draws; `revoke_temp_access` is no longer disruptive; **two processes** share the cards.

No call to Azure nor to a model (`dry_run` and the model replaced). Mutants M8503–M8514 (scripts/mutants/CAL1.py)
are measured here.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from glorfindel import escalations, learned_threshold as lt
from tests.unit.test_decision_stability import hermetic, notified  # noqa: F401 — the decisions' set-up (D-1)

ROOT = Path(__file__).resolve().parents[2]
SUB = "00000000-0000-0000-0000-000000000000"
VM = f"/subscriptions/{SUB}/resourceGroups/rg-example/providers/Microsoft.Compute/virtualMachines/vm-01"
BRUTE = {"ttp": "T1110", "event": "detection"}        # not a grave technique
RANSOM = {"ttp": "T1486", "event": "detection"}       # a grave one


@pytest.fixture(autouse=True)
def _base(monkeypatch):
    monkeypatch.delenv("GLORFINDEL_CONFIDENCE_THRESHOLD", raising=False)
    monkeypatch.delenv("GLORFINDEL_DECISION_DRAWS", raising=False)


def _card(action="isolate_vm", confidence=0.65, verdict="right", *, bench=False, cause="", **extra) -> dict:
    c = {"id": str(uuid.uuid4()), "timestamp": datetime.now(timezone.utc).isoformat(), "signal_id": f"sig-{uuid.uuid4()}",
         "resource_id": VM, "action": action, "escalation_type": "low_confidence", "confidence": confidence,
         "verdict": verdict, "status": "resolved", "source": "real"}
    if bench:
        c.update(source="exercise", exercise_run="run-1", verdict="right", verdict_from="proposed")
    if cause:
        c["verdict_cause"] = cause
    c.update(extra)
    return c


def _write(cards: list[dict]) -> None:
    store = escalations._STORE
    store.parent.mkdir(parents=True, exist_ok=True)
    old = store.read_text() if store.exists() else ""
    store.write_text(old + "".join(json.dumps(c) + "\n" for c in cards))


def _band(rows, label):
    return next(r for r in rows if r["band"] == label)


# ── the median ───────────────────────────────────────────────────────────────────────────────────

def test_the_confidence_of_a_decision_is_the_median_of_its_draws():
    """M8503: the first draw's confidence was the decision's."""
    draws = [{"action": "isolate_vm", "confidence": 0.95}, {"action": "isolate_vm", "confidence": 0.75},
             {"action": "isolate_vm", "confidence": 0.85}]
    assert lt.median(draws) == 0.85
    assert lt.median(draws + [{"action": "", "confidence": 0.0, "error": "timeout"}]) == 0.85   # a failed call: none
    assert lt.median(draws[:2]) == pytest.approx(0.85)
    assert lt.median([{"action": "snapshot", "confidence": 0.6}]) == 0.6


def test_the_median_is_the_one_of_the_draws_of_its_action():
    """M8565: the draws that proposed another action counted — isolate 0.9, nothing 0.3, block 0.4 gave 0.4."""
    draws = [{"action": "isolate_vm", "confidence": 0.9}, {"action": "", "confidence": 0.3},
             {"action": "block_suspicious_ip", "confidence": 0.4}]
    assert lt.median(draws, "isolate_vm") == 0.9
    draws += [{"action": "isolate_vm", "confidence": 0.7}]
    assert lt.median(draws, "isolate_vm") == pytest.approx(0.8)
    assert lt.median([{"action": "isolate_vm", "confidence": 0.9, "error": "x"}], "isolate_vm") == 0.9


@pytest.mark.usefixtures("rules_without_ceiling", "notified")
def test_decide_records_the_median_on_the_cycle_and_the_card():
    from tests.unit.test_decision_stability import Model, _autonomous, _llm, _respond
    from tests.unit.test_dependency_failures import Recorder, _cards, _debug, _ransomware
    conn = Recorder()
    model = Model(_llm("isolate_vm", 0.95), [_llm("isolate_vm", 0.80), _llm("isolate_vm", 0.85)])
    final = _respond(_autonomous(conn), _ransomware(), model)
    assert conn.writes() == ["isolate_vm"] and [d["confidence"] for d in final["decision_draws"]] == [0.95, 0.80, 0.85]
    assert final["confidence"] == 0.85 and _cards()[-1]["confidence"] == 0.85
    line = _debug()[-1]
    assert line["threshold_applied"]["action"] == "isolate_vm" and line["threshold_applied"]["applied"] == 0.7
    assert line["threshold_applied"]["source"] == "default"


# ── the table ────────────────────────────────────────────────────────────────────────────────────

def test_the_table_reads_the_verdicts_and_the_bench_the_bench_weighing_more():
    """M8504: the bench weighed as a human verdict."""
    t = lt.table([_card(bench=True), _card(verdict="right"), _card(verdict="wrong", confidence=0.75),
                  _card(action="snapshot", confidence=0.95, verdict="wrong", cause="false_alarm")])
    low = _band(t["isolate_vm"], "[0.6, 0.7)")
    assert (low["cards"], low["bench"], low["weight"], low["errors"]) == (2, 1, pytest.approx(1.8), 0.0)
    assert _band(t["isolate_vm"], "[0.7, 0.8)")["errors"] == pytest.approx(0.8)
    assert _band(t["snapshot"], "[0.9, 1]")["errors"] == pytest.approx(0.8)
    assert t["block_suspicious_ip"][0]["cards"] == 0 and len(t["release_isolation"]) == len(lt.BANDS)


def test_the_weights_are_the_base_s_without_importing_it():
    from glorfindel.enquiry import knowledge
    assert (lt.BENCH_WEIGHT, lt.VERDICT_WEIGHT) == (knowledge.poids(knowledge.BANC), knowledge.poids(knowledge.VERDICT))


def test_the_truth_is_the_verdict_s_never_the_confidence():
    """A wrong at 0.95 is an error, whatever the model believed; too strong is one too, and an unsaid cause; a
    release judged wrong is the attack still there; an unsure, nothing."""
    assert lt.outcome(_card(confidence=0.95, verdict="wrong")) == ("wrong", 0.8)
    assert lt.outcome(_card(verdict="wrong", cause="too_strong")) == ("wrong", 0.8)
    assert lt.outcome(_card(verdict="wrong", cause="false_alarm")) == ("wrong", 0.8)
    assert lt.outcome(_card(confidence=0.3, verdict="right")) == ("right", 0.8)
    assert lt.outcome(_card(action="release_isolation", verdict="wrong")) == ("wrong", 0.8)
    assert lt.outcome(_card(action="release_isolation", verdict="right")) == ("right", 0.8)
    assert lt.outcome(_card(verdict="unsure")) is None and lt.outcome(_card(verdict=None)) is None
    assert lt.outcome(_card(confidence=0.0)) is None                  # no confidence the verdict judged


def test_an_exercise_not_confirmed_teaches_nothing_nor_a_card_the_code_proposed():
    """M8514: an exercise judged by hand counted as the bench."""
    hand = _card(source="exercise", exercise_run="run-1", verdict="right")
    assert lt.outcome(hand) is None
    assert lt.outcome({**hand, "verdict_from": "proposed"}) == ("right", 1.0)
    assert lt.outcome(_card(escalation_type="floor_proposal")) is None
    assert lt.outcome(_card(action="restore_from_backup")) is None
    assert lt.outcome(_card(escalation_type=lt.CARD_TYPE)) is None


# ── the minimal count, each target ───────────────────────────────────────────────────────────────

def test_the_minimal_count_is_the_rule_of_three():
    assert {a: lt.min_count(a) for a in lt.ACTIONS} == {"isolate_vm": 60, "block_suspicious_ip": 60,
                                                         "snapshot": 15, "release_isolation": 150}


def test_a_band_lowers_only_on_its_minimal_count():
    """M8505: a band filled on any count — 59 decisions of the bench without an error lowered isolate_vm."""
    rows = lt.table([_card(bench=True) for _ in range(59)])["isolate_vm"]
    assert lt.learned(rows, 0.7) == (0.7, None)
    rows = lt.table([_card(bench=True) for _ in range(60)])["isolate_vm"]
    assert lt.learned(rows, 0.7) == (0.7, 0.6)
    rows = lt.table([_card() for _ in range(74)])["isolate_vm"]            # 74 × 0.8 = 59.2: not yet
    assert lt.learned(rows, 0.7) == (0.7, None)
    rows = lt.table([_card() for _ in range(75)])["isolate_vm"]
    assert lt.learned(rows, 0.7) == (0.7, 0.6)


@pytest.mark.parametrize("action, humans, held, failed", [
    ("isolate_vm", 200, 9, 10), ("block_suspicious_ip", 200, 9, 10), ("snapshot", 40, 7, 8),
    ("release_isolation", 400, 7, 8)])
def test_each_action_holds_its_own_target(action, humans, held, failed):
    """M8506: the release held to 5 %. Human verdicts in [0.6, 0.7): just under the target, the band holds; at it,
    it fails."""
    def cards(wrong):
        return ([_card(action=action, verdict="wrong") for _ in range(wrong)]
                + [_card(action=action) for _ in range(humans - wrong)])
    ok = lt.table(cards(held))[action]
    assert lt.learned(ok, 0.7) == (0.7, 0.6)
    assert _band(ok, "[0.6, 0.7)")["error_rate"] < lt.TARGETS[action]
    ko = lt.table(cards(failed))[action]
    assert lt.learned(ko, 0.7) == (0.7, None) and _band(ko, "[0.6, 0.7)")["fails"]


# ── the asymmetry: raising alone, lowering on a card ─────────────────────────────────────────────

def test_raising_applies_alone_and_is_said():
    """M8508: a raise waited for a card. Four human errors in [0.7, 0.8): the threshold goes above the band."""
    _write([_card(confidence=0.75, verdict="wrong") for _ in range(4)])
    th = lt.for_decision("isolate_vm", BRUTE, 0.7)
    assert float(th) == 0.8 and th.etat["source"] == "raised" and "raised alone by the calibration" in th.said
    _write([_card(confidence=0.95, verdict="wrong") for _ in range(4)])     # the last band fails too
    th = lt.for_decision("isolate_vm", RANSOM, 0.7)                         # a grave technique: raised all the same
    assert float(th) == lt.ABOVE_ALL and "no confidence" in th.said
    assert lt.passe()["remontes"] == {"isolate_vm": lt.ABOVE_ALL}


def test_the_bench_never_dilutes_the_errors_seen_on_real_traffic():
    """M8563: the bench's rights counted against the human errors — a hundred exercises hid four false alarms."""
    wrong = [_card(confidence=0.75, verdict="wrong") for _ in range(4)]
    rows = lt.table(wrong + [_card(confidence=0.75, bench=True) for _ in range(100)])["isolate_vm"]
    band = _band(rows, "[0.7, 0.8)")
    assert band["filled"] and band["human_weight"] == pytest.approx(3.2) and band["fails"]
    assert lt.learned(rows, 0.7) == (0.8, None)
    rows = lt.table([_card(verdict="wrong")] + [_card(bench=True) for _ in range(60)])["isolate_vm"]
    assert lt.learned(rows, 0.7) == (0.7, 0.6)            # the bench still fills a band for a lowering


def test_three_errors_are_not_a_raise_four_are():
    rows = lt.table([_card(confidence=0.75, verdict="wrong") for _ in range(3)])["isolate_vm"]
    assert lt.learned(rows, 0.7) == (0.7, None)
    rows = lt.table([_card(confidence=0.75, verdict="wrong") for _ in range(4)])["isolate_vm"]
    assert lt.learned(rows, 0.7) == (0.8, None)


@pytest.mark.usefixtures("rules_without_ceiling", "notified")
def test_the_gate_s_card_says_the_raised_threshold():
    """The decision at 0.75 held by the gate, its card saying the threshold the calibration raised."""
    from tests.unit.test_decision_stability import Model, _autonomous, _llm, _respond
    from tests.unit.test_dependency_failures import Recorder, _debug, _ransomware
    _write([_card(confidence=0.75, verdict="wrong") for _ in range(4)])
    conn = Recorder()
    final = _respond(_autonomous(conn), _ransomware(), Model(_llm("isolate_vm", 0.75)))
    assert conn.writes() == [] and final["held_by"] == "confidence"
    assert "Low confidence (75%)" in final["escalation_reason"]
    assert "threshold for isolate_vm raised alone by the calibration to 80%" in final["escalation_reason"]
    assert _debug()[-1]["threshold_applied"]["source"] == "raised"


def test_lowering_is_proposed_on_a_card_and_applies_only_once_accepted(monkeypatch):
    """M8507: a lowering applied alone, with no human's accept."""
    _write([_card(bench=True) for _ in range(60)])
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7)) == 0.7          # proposed, not applied
    done = lt.passe()
    [cid] = done["cartes"]
    card = escalations.card_of(cid)
    assert card["escalation_type"] == lt.CARD_TYPE == escalations.THRESHOLD_TYPE and not escalations.is_decision(card)
    assert (card["threshold"]["action"], card["threshold"]["base"], card["threshold"]["vers"]) == ("isolate_vm", 0.7, 0.6)
    assert "It applies nothing alone" in card["reason"]
    assert lt.passe()["cartes"] == []                                       # once
    lt.accept(cid, "the bench says so")
    th = lt.for_decision("isolate_vm", BRUTE, 0.7)
    assert float(th) == 0.6 and th.etat["source"] == "lowered" and "as a human accepted" in th.said
    with pytest.raises(ValueError):
        lt.accept(cid)                                                      # accepted already
    monkeypatch.setenv("GLORFINDEL_CONFIDENCE_THRESHOLD", "0.8")            # the base changed: the accept lapses
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.8)) == 0.8


def test_a_lowering_the_verdicts_no_longer_hold_is_closed_and_never_accepted():
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe()["cartes"]
    _write([_card(verdict="wrong") for _ in range(5)])                      # the band now fails its target
    done = lt.passe()
    assert done["fermees"] == [cid] and escalations.card_of(cid)["resolution"] == lt.RETIREE
    with pytest.raises(ValueError):
        lt.accept(cid)


def test_a_lowering_left_is_not_proposed_again_for_thirty_days():
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe()["cartes"]
    escalations.resolve(cid, "acknowledged")
    assert lt.passe()["cartes"] == []


# ── the floor, a grave technique, an unreadable table ───────────────────────────────────────────

def test_the_threshold_never_goes_under_the_floor():
    """M8509: a lowering under the floor — the band (0, 0.6) filled and right, isolate lowered to 0."""
    cards = [_card(confidence=c, bench=True) for c in (0.3, 0.65) for _ in range(80)]
    rows = lt.table(cards)["isolate_vm"]
    assert _band(rows, "(0, 0.6)")["holds"] and lt.learned(rows, 0.7) == (0.7, 0.6)
    assert lt.learned(rows, 0.6) == (0.6, None)                             # a base at the floor: nothing lower
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe()["cartes"]
    lines, i, e = escalations._one_card(cid)
    e["threshold"]["vers"] = 0.5                                            # a card written by hand, under the floor
    lines[i] = json.dumps(e)
    escalations._write_lines(lines)
    with pytest.raises(ValueError, match="out of its bounds"):
        lt.accept(cid)


def test_a_grave_technique_never_reads_a_lowered_threshold():
    """M8510: the lowering a human accepted read on a ransomware."""
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe()["cartes"]
    lt.accept(cid)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7)) == 0.6
    th = lt.for_decision("isolate_vm", RANSOM, 0.7)
    assert float(th) == 0.7 and th.etat["grave"] is True and th.etat["source"] == "default"
    assert float(lt.for_decision("isolate_vm", {"ttp": "T1486.001"}, 0.7)) == 0.7
    s = lt.state()["actions"]["isolate_vm"]
    assert (s["applied"], s["applied_grave"], s["source"]) == (0.6, 0.7, "lowered")


def test_a_release_and_a_compromise_never_read_a_lowered_threshold():
    """M8561: a release read the lowering (its recovery_complete names no technique). M8562: a compromise (COR1, the
    RulePoller's critical) read it."""
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe()["cartes"]
    lt.accept(cid)
    compromise = {"ttp": "T1110", "event": "detection", "severity": "critical",
                  "context": {"run_id": "watch-ssh-brute-force-1", "rule_name": "ssh-brute-force"}}
    th = lt.for_decision("isolate_vm", compromise, 0.7)
    assert float(th) == 0.7 and th.etat["grave"] is True
    assert float(lt.for_decision("isolate_vm", {**compromise, "severity": "high"}, 0.7)) == 0.6
    escalations._STORE.write_text("")
    _write([_card(action="release_isolation", bench=True) for _ in range(150)])
    rows = lt.table(escalations.all_escalations())["release_isolation"]
    assert lt.learned(rows, 0.7) == (0.7, 0.6)                 # the table would hold it…
    assert lt.passe()["cartes"] == []                           # … never proposed
    release = {"ttp": "", "event": "recovery_complete", "severity": "low"}
    th = lt.for_decision("release_isolation", release, 0.7)
    assert float(th) == 0.7 and th.etat["grave"] is True and th.etat["lowering"] is None
    s = lt.state()["actions"]["release_isolation"]
    assert (s["applied"], s["applied_grave"], s["lowering"]) == (0.7, 0.7, None)


def test_a_card_that_cannot_be_read_is_skipped_never_the_table():
    """M8564: one card whose action is a list took every raise down with the table."""
    _write([_card(confidence=0.75, verdict="wrong") for _ in range(4)])
    _write([_card(action=["isolate_vm"]), _card(escalation_type=["low_confidence"])])
    th = lt.for_decision("isolate_vm", BRUTE, 0.7)
    assert float(th) == 0.8 and th.etat["source"] == "raised" and th.etat["unread"] == 2
    s = lt.state()
    assert s["unread"] == 2 and "2 card(s) could not be read" in s["error"]
    assert s["actions"]["isolate_vm"]["applied"] == 0.8


def test_a_snapshot_the_ceiling_brought_back_never_teaches_the_snapshot():
    """M8568: its confidence is the isolation's the model proposed."""
    ceiling = {"rule": "ransomware-disk-write", "proposed": "isolate_vm", "confidence": 0.75, "lowered": "snapshot"}
    assert lt.outcome(_card(action="snapshot", verdict="wrong", ceiling=ceiling)) is None
    assert lt.outcome(_card(action="snapshot", verdict="wrong")) == ("wrong", 0.8)


def test_an_acceptance_is_read_only_on_its_card_resolved_and_keyed():
    """M8566: an acceptance written by hand on a pending card read. M8567: one on another lowering's card."""
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe()["cartes"]
    lines, i, e = escalations._one_card(cid)
    e["threshold"]["acceptee"] = {"at": datetime.now(timezone.utc).isoformat(), "note": "by hand"}   # CAL1b: dated today
    lines[i] = json.dumps(e)
    escalations._write_lines(lines)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7)) == 0.7          # still pending: not accept's
    e["status"], e["signal_id"] = "resolved", "threshold-0000000000000000"
    lines[i] = json.dumps(e)
    escalations._write_lines(lines)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7)) == 0.7          # resolved, another key
    e["signal_id"] = lt.key("isolate_vm", 0.7, 0.6)
    lines[i] = json.dumps(e)
    escalations._write_lines(lines)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7)) == 0.6


def test_the_console_accepts_on_the_base_written_on_the_card(monkeypatch):
    """The console's environment may not carry the watch's base: the card's is the one accepted, and the watch
    applies it only under that base."""
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe()["cartes"]
    monkeypatch.setenv("GLORFINDEL_CONFIDENCE_THRESHOLD", "0.9")              # the console's own, another
    lt.accept(cid)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7)) == 0.6
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.9)) == 0.9


def test_an_unreadable_table_keeps_the_base_and_says_it(monkeypatch):
    """M8511: an unreadable table lost the decision (an exception out of decide)."""
    def unreadable():
        raise OSError("disk")
    monkeypatch.setattr(escalations, "all_escalations", unreadable)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7)
    assert float(th) == 0.7 and th.etat["source"] == "unreadable" and "unreadable" in th.said
    d = {"action": "isolate_vm", "confidence": 0.65, "escalate": False}
    from glorfindel.agent import _apply_confidence_gate
    _apply_confidence_gate(d, 0.65, th)
    assert d["held_by"] == "confidence" and "the base 70% applies" in d["escalation_reason"]
    s = lt.state()
    assert "unreadable" in s["error"] and s["actions"]["isolate_vm"]["applied"] == 0.7


def test_a_malformed_base_holds_everything_as_before(monkeypatch):
    monkeypatch.setenv("GLORFINDEL_CONFIDENCE_THRESHOLD", "O.95")
    from glorfindel.config import confidence_threshold
    th = lt.for_decision("isolate_vm", BRUTE, confidence_threshold())
    assert th == float("inf") and th.etat["source"] == "malformed" and th.etat["applied"] is None
    assert lt.state()["base"] is None and lt.passe() == {"cartes": [], "fermees": [], "remontes": {}}


def test_an_action_without_a_target_keeps_the_base():
    th = lt.for_decision("restore_from_backup", BRUTE, 0.7)
    assert float(th) == 0.7 and th.said == ""


# ── the release's draws, revoke_temp_access ──────────────────────────────────────────────────────

def _release_state():
    from tests.unit.test_agent_nodes import _ours, _state
    state = _state()
    state["signal"]["event"] = "recovery_complete"
    state["signal"]["raw_signal"] = {"recovery_point_time": "2026-06-09T10:00:00Z", "run_command_neutralized": True}
    _ours(state["signal"])
    return state


@pytest.mark.usefixtures("rules_without_ceiling")
def test_the_release_pays_its_draws():
    """M8512: the release went alone on one draw."""
    from glorfindel.agent import decide
    from tests.unit.test_decision_stability import Model, _llm
    model = Model(_llm("release_isolation", 0.9), [_llm("release_isolation", 0.8)])
    with patch("litellm.completion", side_effect=model.completion):
        out = decide(_release_state(), model="x", autonomy_override="non_disruptive")
    assert len(model.calls) == 3 and out["escalate"] is False and out["action"] == "release_isolation"
    assert [d["action"] for d in out["decision_draws"]] == ["release_isolation"] * 3 and out["confidence"] == 0.8
    model = Model(_llm("release_isolation", 0.9), [_llm("snapshot", 0.8), _llm("release_isolation")])
    with patch("litellm.completion", side_effect=model.completion):
        out = decide(_release_state(), model="x", autonomy_override="non_disruptive")
    assert out["escalate"] is True and out["held_by"] == "agreement"
    assert "Décision instable" in out["escalation_reason"] and "action retenue" in out["escalation_reason"]


def test_revoke_temp_access_is_no_longer_a_disruptive_action():
    """M8513: the action removed on 06/10 still read as disruptive (and drawn)."""
    from glorfindel import agent
    assert agent._DISRUPTIVE_AUTONOMOUS == {"isolate_vm", "block_suspicious_ip"}
    assert agent._DRAWN_ACTIONS == {"isolate_vm", "block_suspicious_ip", "release_isolation"}


def test_what_the_model_sees_does_not_change():
    """The threshold is code, never a word to the model: neither the prompt, the tool, nor the message say it."""
    from glorfindel import agent
    for text in (agent._SYSTEM_PROMPT, json.dumps(agent._DECISION_TOOL)):
        assert "learned" not in text.lower() and "calibration" not in text.lower()
    src = (ROOT / "glorfindel" / "agent.py").read_text(encoding="utf-8")
    body = src[src.index("def _build_user_message("):]
    end = body.find("\ndef ", 1)
    body = body[:end] if end > 0 else body
    assert "learned_threshold" not in body and "calibration" not in body.lower()


# ── two processes ────────────────────────────────────────────────────────────────────────────────

_WORKER = textwrap.dedent("""
    import json, sys
    from pathlib import Path
    from glorfindel import escalations, learned_threshold as lt
    escalations._STORE = Path(sys.argv[1])
    what = sys.argv[2]
    if what == "passe":
        print(json.dumps(lt.passe()["cartes"]))
    elif what == "accept":
        lt.accept(sys.argv[3])
    else:
        print(json.dumps(float(lt.for_decision("isolate_vm", {"ttp": "T1110"}, 0.7))))
""")


def _proc(store: Path, home: Path, *args: str) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GLORFINDEL_")}
    env.update(PYTHONPATH=str(ROOT), HOME=str(home))
    return subprocess.Popen([sys.executable, "-c", _WORKER, str(store), *args], env=env, stdout=subprocess.PIPE,
                            text=True)


@pytest.mark.skipif(sys.platform == "win32", reason="flock: POSIX only")
def test_two_processes_one_card_the_accept_of_one_read_by_the_other(tmp_path):
    """Four watches pass at once: one card. The console accepts in its process; the watch's decide reads it."""
    _write([_card(bench=True) for _ in range(60)])
    store = escalations._STORE
    procs = [_proc(store, tmp_path, "passe") for _ in range(4)]
    written = [json.loads(p.communicate(timeout=120)[0]) for p in procs]
    assert all(p.returncode == 0 for p in procs)
    assert sorted(len(w) for w in written) == [0, 0, 0, 1]
    [cid] = [c for w in written for c in w]
    assert [c["id"] for c in escalations.all_escalations() if c["escalation_type"] == lt.CARD_TYPE] == [cid]
    p = _proc(store, tmp_path, "accept", cid)
    p.communicate(timeout=120)
    assert p.returncode == 0
    p = _proc(store, tmp_path, "decide")
    assert json.loads(p.communicate(timeout=120)[0]) == 0.6


# ── the console, the report, the watch ───────────────────────────────────────────────────────────

def test_the_console_reads_the_state_and_accepts_with_the_token():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from tests.unit.console_client import console
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe()["cartes"]
    client = console()
    s = client.get("/api/thresholds").json()
    assert s["base"] == 0.7 and s["actions"]["isolate_vm"]["lowering"] == 0.6
    assert console(token=None).get("/api/thresholds").status_code in (401, 403)
    url = f"/api/escalations/{cid}/threshold/accept"
    assert console(token=None).post(url, json={}).status_code in (401, 403)
    assert client.post(url, json={}).json() == {"ok": True, "action": "isolate_vm", "vers": 0.6}
    assert "error" in client.post(url, json={}).json()
    assert client.get("/api/thresholds").json()["actions"]["isolate_vm"]["source"] == "lowered"


def test_the_console_card_and_popover_are_escaped():
    from tests.unit import js_engine
    static = ROOT / "eregion_console" / "static"
    js = (static / "glorfindel.js").read_text(encoding="utf-8")
    helpers = js_engine.take(js, "_attr", "_on") + "function _capActionLabel(a) { return a; }\n"
    card = {"id": "c<1>", "status": "pending", "escalation_type": "threshold_proposal",
            "threshold": {"action": "isolate_vm<img>", "base": 0.7, "vers": 0.6, "target": 0.05, "min_count": 60,
                          "floor": 0.6, "bands": [{"band": "<b>x</b>", "cards": 60, "bench": 60, "errors": 0,
                                                   "weight": 60}]}}
    state = {"base": 0.7, "floor": 0.6, "error": "", "actions": {"isolate_vm<script>": {
        "applied": 0.8, "applied_grave": 0.8, "source": "raised<i>", "target": 0.05, "min_count": 60}}}
    src = (static / "threshold_card.js").read_text(encoding="utf-8")
    note = js_engine.run(helpers + src + f"\nemit(_thresholdNote({json.dumps(card)}));")
    pop = js_engine.run(helpers + src + f"\n_thresholdState = {json.dumps(state)};\nemit(_thresholdCapHtml());")
    for out in (note, pop):
        assert "<img>" not in out and "<b>x</b>" not in out and "<script>" not in out and "<i>" not in out
    assert 'data-on-click="acceptThreshold"' in note and "70% → 60%" in note and "<b>80%</b>" in pop
    assert "acceptThreshold," in js and "threshold_proposal" in js


def test_the_threshold_card_is_no_decision_in_the_console_either():
    from tests.unit.test_console import _js_set
    assert lt.CARD_TYPE in _js_set("_NOT_DECISIONS")


def test_the_harness_decides_on_an_empty_card_store(monkeypatch):
    """Its measures never depend on the verdicts of the host that runs it (scripts/llm_smoke.py)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("llm_smoke_cal1", ROOT / "scripts" / "llm_smoke.py")
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    _write([_card(confidence=0.75, verdict="wrong") for _ in range(4)])
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7)) == 0.8
    monkeypatch.setattr(escalations, "_STORE", escalations._STORE)          # restored after the test
    smoke._empty_card_store()
    assert not escalations._STORE.exists() and float(lt.for_decision("isolate_vm", BRUTE, 0.7)) == 0.7


def test_the_report_says_each_action_s_threshold():
    from click.testing import CliRunner
    from glorfindel.cli import cli
    _write([_card(confidence=0.75, verdict="wrong") for _ in range(4)])
    res = CliRunner().invoke(cli, ["report", "--since", "all"])
    assert res.exit_code == 0, res.output
    assert "Learned threshold (CAL1): base 70%, floor 60%" in res.output
    assert "isolate_vm: 80% (raised; grave 80%)" in res.output and "snapshot: 70% (default" in res.output
    res = CliRunner().invoke(cli, ["report", "--since", "all", "--json"])
    assert json.loads(res.output)["thresholds"]["actions"]["isolate_vm"]["raised"] == 0.8


def test_the_watch_says_a_raise_once():
    import io
    import threading
    from rich.console import Console
    from glorfindel.watch.local_reads import LocalReads
    buf = io.StringIO()
    hk = type("HK", (LocalReads,), {})()
    hk.dry_run, hk.console, hk._output_lock = False, Console(file=buf, width=300), threading.Lock()
    _write([_card(confidence=0.75, verdict="wrong") for _ in range(4)] + [_card(bench=True) for _ in range(60)])
    hk._calibrate()
    hk._calibrate()
    out = buf.getvalue()
    assert out.count("isolate_vm raised alone to 80%") == 1
    hk.dry_run = True
    hk._calibrate()                               # never in --dry-run
    assert buf.getvalue() == out
