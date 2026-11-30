"""CAL1b (#1382; the maintainer's decisions of 30/11): the learned threshold (CAL1) holds its last raise when the
store is unreadable, and a lowering accepted lapses after 90 days (glorfindel/threshold_hold.py,
glorfindel/learned_threshold.py; docs/raisonnement.md §2.7).

- **The last raise kept**: written at each computation that raises (the gate's, the watch's pass), whole, next to
  the cards' store; the store unreadable, the threshold is `max(base, the last raise)`, said; the store readable
  again, the table decides and the file follows it.
- **Both unreadable**, or the raise malformed: the base, said — never lower, never a malformed raise read as 0.
- **After the review**: a raise dated in the future held still; an absent store never lets a raise go; nothing
  written nor removed in dry-run; a raise removed only under its own base; the watch says a raise it could not
  keep.
- **A lowering accepted lapses after 90 days**, its card proposed again while the table holds it, never next to
  one still open; less than 90 days, it acts as before; an acceptance without its date dated by its card, or
  lapsed at once.

An injected clock everywhere, never a sleep. No call to Azure nor to a model. Mutants M8836–M8847 and
M8860–M8863 (scripts/mutants/CAL1b.py) are measured here.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from glorfindel import cycle_line, escalations, learned_threshold as lt, threshold_hold as hold
from tests.unit.test_decision_stability import hermetic, notified  # noqa: F401 — the decisions' set-up (D-1)
from tests.unit.test_learned_threshold import BRUTE, _base, _card, _write  # noqa: F401 — CAL1's set-up

ROOT = Path(__file__).resolve().parents[2]
T = datetime.now(timezone.utc)


def _raised_table():
    _write([_card(confidence=0.75, verdict="wrong") for _ in range(4)])     # [0.7, 0.8) fails: raised to 0.8


def _unreadable(monkeypatch):
    def unreadable():
        raise OSError("disk")
    monkeypatch.setattr(escalations, "all_escalations", unreadable)


def _kept(**raw):
    """isolate_vm's kept raise, as `follow` writes it, its fields replaced by `raw`."""
    p = hold.path("isolate_vm")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"action": "isolate_vm", "value": 0.8, "base": 0.7, "at": T.isoformat(), **raw}))


# ── the last raise, kept ──────────────────────────────────────────────────────────────────────────

def test_an_unreadable_store_after_a_raise_holds_the_last_raise_and_says_it(monkeypatch):
    """M8836: the store unreadable, the base came back — the raise let go. M8837: the gate's computation kept
    nothing."""
    _raised_table()
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)) == 0.8
    kept = json.loads(hold.path("isolate_vm").read_text())
    assert kept == {"action": "isolate_vm", "value": 0.8, "base": 0.7, "at": T.isoformat()}
    assert hold.path("isolate_vm").parent == escalations._STORE.with_name("threshold_raises")
    assert not list(hold.path("isolate_vm").parent.glob(".*.tmp"))          # written whole
    _unreadable(monkeypatch)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T + timedelta(hours=1))
    assert float(th) == 0.8 and th.etat["source"] == hold.HELD == "unreadable · held at the last raise"
    assert th.etat["held_at"] == 0.8 and th.etat["raised_at"] == T.isoformat() and "OSError" in th.etat["why"]
    assert "held at its last raise, 80%" in th.said
    d = {"action": "isolate_vm", "confidence": 0.75, "escalate": False}
    from glorfindel.agent import _apply_confidence_gate
    _apply_confidence_gate(d, 0.75, th)
    assert d["held_by"] == "confidence" and "held at its last raise" in d["escalation_reason"]
    s = lt.state(now=T)
    assert s["actions"]["isolate_vm"]["applied"] == s["actions"]["isolate_vm"]["applied_grave"] == 0.8
    assert s["actions"]["isolate_vm"]["source"] == hold.HELD and s["actions"]["snapshot"]["source"] == "unreadable"
    assert "last raise where one is kept" in s["error"]
    assert any("isolate_vm: 80% (unreadable · held at the last raise" in x for x in lt.lines(s))
    line = cycle_line.decision_fields({"threshold": th.etat})["threshold_applied"]
    assert line["source"] == hold.HELD and line["applied"] == 0.8


def test_the_watch_s_pass_keeps_the_raise_too(monkeypatch):
    """M8838: the pass, every minute, kept nothing: a raise only the pass computed let go on an unreadable store."""
    _raised_table()
    assert lt.passe(now=T)["remontes"] == {"isolate_vm": 0.8}
    assert json.loads(hold.path("isolate_vm").read_text())["value"] == 0.8
    _unreadable(monkeypatch)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)) == 0.8


def test_a_raise_that_cannot_be_written_never_costs_the_decision(monkeypatch):
    _raised_table()
    from glorfindel.response import state_files

    def full(*_a, **_k):
        raise OSError("disk full")
    monkeypatch.setattr(state_files, "_atomic_write_text", full)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.8 and "could not be written" in th.etat["raise_unwritten"]
    assert "could not be written" in lt.passe(now=T)["unwritten"]["isolate_vm"]


def test_the_store_readable_again_the_table_decides_and_the_kept_raise_follows(monkeypatch):
    """M8839: the kept raise outlived a table that no longer raises — the store unreadable later, an old raise held."""
    _raised_table()
    lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    escalations._STORE.write_text("")                                     # the verdicts no longer raise
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.7 and th.etat["source"] == "default" and not hold.path("isolate_vm").exists()
    _raised_table()
    lt.passe(now=T)
    escalations._STORE.write_text("")
    lt.passe(now=T)
    assert not hold.path("isolate_vm").exists()
    _unreadable(monkeypatch)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.7 and th.etat["source"] == "unreadable" and "the base 70% applies" in th.said


def test_a_kept_raise_never_lowers_the_base(monkeypatch):
    """M8840: a kept raise under the base read — the base raised since to 0.9, a raise of 0.8 brought it down."""
    _kept(value=0.8)
    _unreadable(monkeypatch)
    th = lt.for_decision("isolate_vm", BRUTE, 0.9, now=T)
    assert float(th) == 0.9 and th.etat["source"] == "unreadable"
    _kept(value=0.65)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)) == 0.7


def test_a_raise_dated_in_the_future_is_held_still(monkeypatch):
    """M8860: a raise whose hour is in the future read as malformed — the threshold fell to the base, under it. Its
    hour never changes its value: it is held (the review of CAL1b)."""
    _kept(at=(T + timedelta(days=400)).isoformat())
    _unreadable(monkeypatch)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.8 and th.etat["source"] == hold.HELD


def test_an_absent_store_never_lets_a_raise_go():
    """M8861: the card store absent read as an empty table — the raise let go and its file removed."""
    _raised_table()
    lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    escalations._STORE.unlink()
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.8 and th.etat["source"] == hold.HELD and "absent" in th.etat["why"]
    assert lt.passe(now=T)["remontes"] == {} and hold.path("isolate_vm").exists()
    s = lt.state(now=T)
    assert s["actions"]["isolate_vm"]["source"] == hold.HELD and s["actions"]["isolate_vm"]["applied"] == 0.8
    th = lt.for_decision("snapshot", BRUTE, 0.7, now=T)                    # nothing kept: as before, no word
    assert float(th) == 0.7 and th.etat["source"] == "default" and th.said == ""


def test_a_raise_is_removed_only_under_its_own_base():
    """M8863: a process run with another base (a `respond` of its own environment) took the watch's raise away."""
    _kept()
    escalations._STORE.write_text("")                                     # readable, nothing raises
    lt.for_decision("isolate_vm", BRUTE, 0.9, now=T)
    assert hold.path("isolate_vm").exists()
    lt.passe(now=T)                                                         # the base of this process: 0.7
    assert not hold.path("isolate_vm").exists()


def test_nothing_is_written_nor_removed_in_dry_run():
    """`keep` False: the gate's computation neither writes a raise nor removes one."""
    _raised_table()
    lt.for_decision("isolate_vm", BRUTE, 0.7, now=T, keep=False)
    assert not hold.path("isolate_vm").exists()
    _kept()
    escalations._STORE.write_text("")
    lt.for_decision("isolate_vm", BRUTE, 0.7, now=T, keep=False)
    assert hold.path("isolate_vm").exists()


@pytest.mark.usefixtures("rules_without_ceiling", "notified")
@pytest.mark.parametrize("dry_run", [True, False])
def test_decide_in_dry_run_keeps_nothing(dry_run):
    """M8862: `decide` in dry-run (`glorfindel watch --dry-run`, a `respond` in dry-run) wrote the raise."""
    from glorfindel.agent import GlorfindelAgent
    from glorfindel.config import AutonomyConfig
    from tests.unit.test_decision_stability import Model, _llm, _respond
    from tests.unit.test_dependency_failures import Recorder, _ransomware
    _raised_table()
    agent = GlorfindelAgent(connector=Recorder(), memory_path="unused", incidents_path="incidents.jsonl",
                            model="anthropic/claude-test", dry_run=dry_run,
                            autonomy=AutonomyConfig(default="non_disruptive"),
                            readiness_gate=lambda vm, rid, configured: (configured, {}))
    final = _respond(agent, _ransomware(), Model(_llm("isolate_vm", 0.75)))
    assert final["held_by"] == "confidence"
    assert hold.path("isolate_vm").exists() is (not dry_run)


def test_the_watch_says_a_raise_it_could_not_keep_once(monkeypatch):
    import io
    import threading
    from rich.console import Console
    from glorfindel.response import state_files
    from glorfindel.watch.local_reads import LocalReads

    def full(*_a, **_k):
        raise OSError("disk full")
    monkeypatch.setattr(state_files, "_atomic_write_text", full)
    buf = io.StringIO()
    hk = type("HK", (LocalReads,), {})()
    hk.dry_run, hk.console, hk._output_lock = False, Console(file=buf, width=300), threading.Lock()
    _raised_table()
    hk._calibrate()
    hk._calibrate()
    assert buf.getvalue().count("isolate_vm's last raise could not be kept on disk") == 1
    assert "disk full" in buf.getvalue()


# ── both unreadable, a raise malformed ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw, mutant", [
    ({"value": 0}, "M8841"), ({"value": 5.0}, "M8841"), ({"value": -1}, "M8841"), ({"value": "0.9"}, ""),
    ({"value": True}, ""), ({"value": float("nan")}, ""), ({"action": "snapshot"}, "M8842"), ({"at": None}, ""),
    ({"at": "not a date"}, ""), ({"at": "2026-11-30T00:00:00"}, ""),
])
def test_a_malformed_raise_is_unreadable_never_zero(monkeypatch, raw, mutant):
    """M8841: a value out of (0, 1.01] read. M8842: another action's raise read."""
    _kept(**raw)
    _unreadable(monkeypatch)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.7 and th.etat["source"] == "unreadable"
    assert "malformed" in th.etat["raise_unreadable"]


def test_both_unreadable_the_base(monkeypatch):
    p = hold.path("isolate_vm")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{not json")
    _unreadable(monkeypatch)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.7 and th.etat["source"] == "unreadable" and "unreadable" in th.etat["raise_unreadable"]
    assert lt.state(now=T)["actions"]["isolate_vm"]["applied"] == 0.7
    assert float(lt.for_decision("snapshot", BRUTE, 0.7, now=T)) == 0.7 # none kept: the base, no reason to say


# ── a lowering accepted lapses after 90 days ─────────────────────────────────────────────────────

def _accepted_lowering() -> str:
    _write([_card(bench=True) for _ in range(60)])
    [cid] = lt.passe(now=T)["cartes"]
    lt.accept(cid, "the bench says so", now=T)
    return cid


def test_a_lowering_accepted_lapses_after_90_days_and_its_card_comes_back():
    """M8843: a lowering accepted never lapsed. M8845: a lowering lapsed never proposed again."""
    first = _accepted_lowering()
    late = T + timedelta(days=90)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=late)
    assert float(th) == 0.7 and th.etat["source"] == "default"
    gone = th.etat["expired"]
    assert gone["to"] == 0.6 and gone["accepted_at"] == T.isoformat() and gone["dated_by"] == "acceptance"
    assert "lapsed after 90 days" in th.said
    line = cycle_line.decision_fields({"threshold": th.etat})["threshold_applied"]
    assert line["expired"]["to"] == 0.6
    s = lt.state(now=late)["actions"]["isolate_vm"]
    assert (s["applied"], s["source"], s["expired"]["to"]) == (0.7, "default", 0.6)
    assert any("lapsed after 90 days" in x for x in lt.lines(lt.state(now=late)))
    [again] = lt.passe(now=late)["cartes"]                                  # the table still holds it
    card = escalations.card_of(again)
    assert again != first and card["status"] == "pending" and card["threshold"]["reproposed"]["to"] == 0.6
    assert "lapsed after 90 days: this card proposes it again" in card["reason"]
    assert lt.passe(now=late)["cartes"] == []                               # never next to one still open
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7, now=late)) == 0.7   # proposed, never applied alone
    lt.accept(again, now=late)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7, now=late + timedelta(days=1))) == 0.6


def test_a_lapsed_lowering_the_table_no_longer_holds_is_not_proposed_again():
    _accepted_lowering()
    _write([_card(verdict="wrong") for _ in range(5)])                      # the band now fails its target
    assert lt.passe(now=T + timedelta(days=91))["cartes"] == []


def test_a_lowering_accepted_less_than_90_days_ago_acts_as_before():
    """M8846: the lowering lapsed before its 90 days."""
    _accepted_lowering()
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T + timedelta(days=89, hours=23))
    assert float(th) == 0.6 and th.etat["source"] == "lowered" and th.etat["expired"] is None
    assert lt.passe(now=T + timedelta(days=89))["cartes"] == []
    assert lt.state(now=T + timedelta(days=89))["actions"]["isolate_vm"]["source"] == "lowered"


def _undated(cid: str, **card) -> None:
    lines, i, e = escalations._one_card(cid)
    e["threshold"]["acceptee"].pop("at", None)
    e.update(card)
    for k in [k for k, v in card.items() if v is None]:
        e.pop(k)
    lines[i] = json.dumps(e)
    escalations._write_lines(lines)


def test_an_acceptance_without_its_date_is_dated_by_its_card_or_lapses_at_once():
    """M8844: an acceptance that no date says never lapsed. M8847: a date in the future kept it in force."""
    cid = _accepted_lowering()
    _undated(cid, timestamp=(T - timedelta(days=10)).isoformat(), resolved_at=T.isoformat())
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.6                                                 # dated by the card, the earliest hour
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T + timedelta(days=85))
    assert float(th) == 0.7 and th.etat["expired"]["dated_by"] == "card"
    _undated(cid, timestamp=None, resolved_at=None)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.7 and th.etat["expired"]["dated_by"] == "none" and th.etat["expired"]["accepted_at"] is None
    lines, i, e = escalations._one_card(cid)
    e["threshold"]["acceptee"]["at"] = (T + timedelta(days=400)).isoformat()   # a date in the future dates nothing
    e["timestamp"] = (T - timedelta(days=100)).isoformat()
    lines[i] = json.dumps(e)
    escalations._write_lines(lines)
    th = lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)
    assert float(th) == 0.7 and th.etat["expired"]["dated_by"] == "card"


def test_the_asymmetry_holds_raising_alone_lowering_on_a_card(monkeypatch):
    """A raise is kept and held with no card; a lapsed lowering waits for a human again."""
    _raised_table()
    done = lt.passe(now=T)
    assert done["remontes"] == {"isolate_vm": 0.8} and done["cartes"] == []
    _unreadable(monkeypatch)
    assert float(lt.for_decision("isolate_vm", BRUTE, 0.7, now=T)) == 0.8


# ── the console ──────────────────────────────────────────────────────────────────────────────────

def test_the_console_popover_says_a_held_raise_and_a_lapsed_lowering_escaped():
    from tests.unit import js_engine
    static = ROOT / "eregion_console" / "static"
    js = (static / "glorfindel.js").read_text(encoding="utf-8")
    helpers = js_engine.take(js, "_attr", "_on") + "function _capActionLabel(a) { return a; }\n"
    state = {"base": 0.7, "floor": 0.6, "error": "", "actions": {
        "isolate_vm": {"applied": 0.8, "applied_grave": 0.8, "source": hold.HELD, "target": 0.05, "min_count": 60},
        "snapshot": {"applied": 0.7, "applied_grave": 0.7, "source": "default", "target": 0.2, "min_count": 15,
                     "lowering": 0.6, "expired": {"to": "<img>", "accepted_at": None}}}}
    src = (static / "threshold_card.js").read_text(encoding="utf-8")
    pop = js_engine.run(helpers + src + f"\n_thresholdState = {json.dumps(state)};\nemit(_thresholdCapHtml());")
    assert "unreadable · held at the last raise" in pop and "var(--orange)" in pop
    assert "lapsed after 90 days" in pop and "<img>" not in pop
