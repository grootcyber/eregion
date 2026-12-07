"""PRT3b (#1316): the budget of the gate without a hole — the real's part of each minute, the count lost, the
account shared (glorfindel/decision_queue.py, glorfindel/model_budget.py, glorfindel/model_journal.py,
eregion_core/model_spend.py; docs/operations.md, « Le budget du modèle dans la watch »).

- **The real's part**: an exercise counts in the low class's room, never the graves', and takes at most
  `MODEL_CALLS_PER_MIN − real_per_min` calls a minute; the real takes the whole minute; an exercise held is
  said once an episode.
- **The count lost**: deleted or unreadable, rebuilt from the journal of the day, said once; unreadable and no
  journal, counted full but for the graves' reserve — never from zero in silence.
- **The account shared**: two watches on one journal count each other; Annatar's planner's journal counts in
  the exercises' envelope alone, whatever its lines say.

Every identifier is made up (repository public). No Azure, no model: a fake LiteLLM through the guard.
"""
from __future__ import annotations

import json
import multiprocessing
import threading
import time
from unittest.mock import MagicMock

import pytest

from eregion_core import llm_call, model_spend
from glorfindel import decision_queue as dq
from glorfindel import escalations
from glorfindel import model_budget as mb
from glorfindel import model_journal
from glorfindel.config import AutonomyConfig
from glorfindel.decision_queue import DecisionGate, decide_or_card

_EXERCISE_OF = dq.exercise_of          # its real reader, before the fixture replaces it

SUB = "00000000-0000-0000-0000-0000000000cc"
DAY = 1_795_000_000.0          # 2026-11-18, a fixed moment of the day
TODAY = "2026-11-18"


def _vm(name: str = "vm-example-01") -> str:
    return f"/subscriptions/{SUB}/resourceGroups/rg-example/providers/Microsoft.Compute/virtualMachines/{name}"


def _det(rule="ssh-brute-force", ttp="T1110.001", *, vm="vm-example-01", src="real", event="detection") -> dict:
    return {"signal_id": f"rule-{rule}-{vm}-{src}", "event": event, "ttp": ttp, "severity": "high",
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
    def __init__(self, cost: float | None = 0.01) -> None:
        self.cost = cost
        self.suppress_debug_info = False

    def completion(self, **kwargs):
        return {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 2}}

    def completion_cost(self, completion_response=None, model=""):
        if self.cost is None:
            raise ValueError("model not mapped")
        return self.cost


def _cards(kind: str = mb.TYPE) -> list[dict]:
    if not escalations._STORE.exists():
        return []
    rows = [json.loads(line) for line in escalations._STORE.read_text().splitlines() if line.strip()]
    return [r for r in rows if r.get("escalation_type") == kind]


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    dq._SEEN.clear()
    # The source of a test detection is its context's word (the breaker's reading, its zone the bench's).
    monkeypatch.setattr(dq, "exercise_of", lambda data: (data.get("context") or {}).get("src") == "exercise")
    yield
    dq._SEEN.clear()


# ── The real's part of each minute ─────────────────────────────────────────────────────────────────

def _gate(monkeypatch, real: str | None = None, clock=None) -> DecisionGate:
    if real is not None:
        monkeypatch.setenv(dq.REAL_CALLS_ENV, real)
    return DecisionGate(clock=clock or _Clock(1000.0))


def test_the_exercise_stops_at_its_part_and_the_real_grave_passes(monkeypatch):
    """The 29/11 run: the exercise took the ceiling. Now its graves stop at its part (6 of 10), and a real
    grave arriving then is admitted at once."""
    gate = _gate(monkeypatch)
    assert gate.admit(_grave("vm-example-11", "exercise"))[2]
    assert gate.admit(_grave("vm-example-12", "exercise"))[2]
    kind, why, ticket = gate.admit(_grave("vm-example-13", "exercise"))
    assert (kind, ticket) == ("wait", 0) and "the exercises' part" in why and "4 kept for the real" in why
    kind, why, ticket = gate.admit(_grave("vm-example-01"))
    assert (kind, why) == ("", "") and ticket


def test_the_exercise_never_takes_the_graves_room_a_real_grave_finds_it_beside_a_real_ordinary(monkeypatch):
    """M8436: every call of an exercise counts in the low class's room, whatever its gravity — a real ordinary
    shares that room with it (a card here), and a real grave keeps the graves' room whole."""
    gate = _gate(monkeypatch)
    gate.admit(_grave("vm-example-11", "exercise"))
    gate.admit(_grave("vm-example-12", "exercise"))
    kind, _why, ticket = gate.admit(_det(vm="vm-example-02"))
    assert (kind, ticket) == ("ceiling", 0)
    kind, why, ticket = gate.admit(_grave("vm-example-01"))
    assert (kind, why) == ("", "") and ticket


def test_the_real_takes_the_whole_minute_whatever_its_part(monkeypatch):
    """The part is the exercises' bound, never the real's: real traffic is admitted as before PRT3b, the
    part at its default or at its widest."""
    def admitted(gate):
        out = []
        for i, data in enumerate([_det(vm="vm-example-02"), _det(vm="vm-example-03"), _grave("vm-example-04"),
                                  _grave("vm-example-05"), _det(vm="vm-example-06")]):
            out.append(bool(gate.admit(data)[2]))
        return out
    assert admitted(_gate(monkeypatch)) == admitted(_gate(monkeypatch, "9")) == [True, True, True, False, False]


def test_a_wider_part_for_the_real_holds_the_exercise_sooner(monkeypatch):
    """M8437: GLORFINDEL_MODEL_REAL_CALLS_PER_MIN=7 — the exercises at most 3 a minute, whatever room the
    low class still has."""
    gate = _gate(monkeypatch, "7")
    assert gate.real_per_min == 7 and gate.admit(_grave("vm-example-11", "exercise"))[2]
    kind, why, _t = gate.admit(_det(vm="vm-example-12", src="exercise"))
    assert kind == "exercise_share" and "at most 3 for the exercises" in why
    assert gate.admit(_det(vm="vm-example-02"))[2]                   # the real ordinary: its room


@pytest.mark.parametrize("raw, part", [("", 4), ("4", 4), ("7", 7), ("9", 9), ("x", 4), ("2", 4), ("0", 4),
                                       ("10", 4), ("-1", 4), ("4.5", 4)])
def test_the_real_s_part_reads_from_the_graves_room_to_one_below_the_ceiling(raw, part):
    """M8438: below the graves' room (4) a part would let an exercise into it — the default, never less."""
    assert dq.real_calls_per_min(10, 6, {dq.REAL_CALLS_ENV: raw}) == part


def test_an_exercise_held_is_said_once_an_episode_and_its_low_ones_on_their_card(monkeypatch):
    """M8439: the hold said once until an exercise is admitted again — never at each detection held, never in
    silence; a low one held has its card `undecided_detection`."""
    clock = _Clock(1000.0)
    gate = _gate(monkeypatch, "7", clock)
    said: list[str] = []
    gate.on_exercise_held = said.append
    respond = MagicMock(return_value={"escalate": True, "decision_model": "example/model", "decision_draws": [{}] * 3})
    decide_or_card(_grave("vm-example-11", "exercise"), respond, gate)
    for i in range(3):
        state, why, wait = decide_or_card(_det(vm=f"vm-example-2{i}", src="exercise"), respond, gate)
        assert state is None and wait == 0.0 and "the exercises' part" in why
    assert len(said) == 1
    undecided = _cards("undecided_detection")
    assert len(undecided) == 3 and "exercise beyond its part of the ceiling" in undecided[-1]["reason"]
    clock.t += 61.0                                       # the minute empties: an exercise admitted again
    decide_or_card(_det(vm="vm-example-30", src="exercise"), respond, gate)
    decide_or_card(_grave("vm-example-31", "exercise"), respond, gate)
    assert len(said) == 2


def test_the_card_of_an_exercise_held_says_the_real_passes_and_none_in_dry_run():
    assert dq.say_exercise_held("part reached", dry_run=True) == ""
    assert dq.say_exercise_held("part reached")
    card = _cards()[-1]
    assert card["resource_id"] == "" and "the real keeps its part and goes through" in card["reason"]
    assert any(dq.REAL_CALLS_ENV in step for step in card["suggested_steps"])


def test_the_watch_says_the_real_s_part_at_its_start_and_cards_the_hold():
    from glorfindel.watch.dispatch import Dispatcher
    console = MagicMock()
    dispatcher = Dispatcher(console, threading.Lock(), MagicMock(), dry_run=True,
                            show_signal=lambda s: None, show_decision=lambda s, d: None)
    said = " ".join(str(c.args[0]) for c in console.print.call_args_list)
    assert "4 kept for the real" in said and dq.REAL_CALLS_ENV in said
    assert dispatcher._decision_gate.on_exercise_held("x") == ""        # dry-run: said, no card


# ── The count lost ─────────────────────────────────────────────────────────────────────────────────

def _ledger(tmp_path, *, clock=None, count="model_budget.json", journal=None, planner=None) -> mb.Ledger:
    autonomy = AutonomyConfig(assets=[])
    path = tmp_path / count
    j = model_journal.Journal(journal or tmp_path / "model_calls", planner or tmp_path / "planner")
    ledger = mb.Ledger(path, clock=clock or _Clock(), source=lambda d: (d["context"]["src"], "run-1"),
                       zone=lambda rid: "bench", autonomy=lambda: autonomy, journal=j)
    mb.install(ledger)
    return ledger


def _spend(ledger: mb.Ledger, data: dict, usd: float) -> None:
    verdict = ledger.judge(data, 1)
    assert verdict.kind == "model", verdict
    ledger.bound(verdict, lambda _d: llm_call.completion_with_tool(_LiteLLM(cost=usd), "t", model="m"))(data)


def test_a_count_deleted_is_rebuilt_from_the_journal_of_the_day_and_said_once(tmp_path):
    """M8440: the count file deleted in the day — the next start rebuilds it from the journal, never from
    zero; a card says it, once (the next start reads the count again)."""
    _spend(_ledger(tmp_path), _det(), 0.4)
    _spend(_ledger(tmp_path), _grave(src="exercise"), 0.25)
    (tmp_path / "model_budget.json").unlink()
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"]["real"] == pytest.approx(0.4)
    assert ledger._state["spent"]["exercise"] == pytest.approx(0.25)
    assert ledger._state["spent"]["real/vm/vm-example-01"] == pytest.approx(0.4)
    assert "rebuilt from the day's journal" in ledger.said()
    _spend(ledger, _det(), 0.1)
    _ledger(tmp_path)
    rebuilt = [c for c in _cards() if "rebuilt from the day's journal" in c["reason"]]
    assert len(rebuilt) == 1 and "is not counted" in rebuilt[0]["reason"]


def test_a_count_unreadable_is_rebuilt_from_the_journal(tmp_path):
    _spend(_ledger(tmp_path), _det(), 0.6)
    (tmp_path / "model_budget.json").write_text("{not json")
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"]["real"] == pytest.approx(0.6) and "unreadable" in ledger.note


def test_a_count_unreadable_without_a_journal_is_full_but_for_the_graves_reserve(tmp_path):
    """M8441: nothing to rebuild it from — the day counted full until midnight but for the graves' reserve:
    an ordinary becomes a card, an exercise pauses, a grave still calls the model; said by a card."""
    (tmp_path / "model_budget.json").write_text("{not json")
    ledger = _ledger(tmp_path)
    assert ledger.judge(_det(), 1).kind == "card"
    assert ledger.judge(_grave(src="exercise"), 1).kind == "card"
    assert ledger.judge(_grave(), 3).kind == "model"
    full = [c for c in _cards() if "counted full until midnight UTC" in c["reason"]]
    assert len(full) == 1 and "the graves keep their reserve" in full[0]["reason"]


def test_a_count_absent_and_the_journal_of_the_day_absent_too_is_full_and_a_first_start_is_said(tmp_path):
    """The count deleted with the day's journal (the directory still there): as an unreadable count — full
    but for the graves' reserve, said; nothing at all is a first start, said on the start line."""
    (tmp_path / "model_calls").mkdir()
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"]["real/rest"] == pytest.approx(mb.REAL_USD - mb.GRAVE_FLOOR_USD)
    assert "count absent" in ledger.note and "counted full until midnight UTC" in ledger.note
    assert ledger.judge(_det(), 1).kind == "card" and ledger.judge(_grave(), 3).kind == "model"
    first = _ledger(tmp_path / "elsewhere")
    assert first.note == "" and "a first start, or both deleted together" in first.said()


def test_the_journal_deleted_the_count_holds_and_the_larger_wins(tmp_path):
    _spend(_ledger(tmp_path), _det(), 0.5)
    for f in (tmp_path / "model_calls").glob("*.jsonl"):
        f.unlink()
    assert _ledger(tmp_path)._state["spent"]["real"] == pytest.approx(0.5)


def test_a_line_of_the_journal_that_does_not_read_counts_one_unknown_call_on_the_real(tmp_path):
    journal = tmp_path / "model_calls"
    journal.mkdir()
    (journal / f"{TODAY}.jsonl").write_text("{torn\n")
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"]["real"] == pytest.approx(mb.UNKNOWN_USD) and "unreadable" in ledger.note


# ── The account shared ─────────────────────────────────────────────────────────────────────────────

def test_two_watches_on_one_journal_count_each_other(tmp_path):
    """M8442: a second watch on the same host, the same journal — each counts the other's calls before its
    next decision, its own never twice."""
    clock = _Clock()
    a = _ledger(tmp_path, clock=clock, count="a.json")
    b = _ledger(tmp_path, clock=clock, count="b.json")
    mb.install(a)
    for i in range(4):
        _spend(a, _det(vm=f"vm-example-0{i}"), 0.99)      # the ordinaries' 4 $ of the real, by A
    assert b.judge(_det(vm="vm-example-09"), 1).kind == "card"      # B: the ordinaries' part spent
    assert b._state["spent"]["real"] == pytest.approx(3.96)
    mb.install(b)
    _spend(b, _grave(), 0.1)
    a.judge(_grave("vm-example-08"), 1)
    assert a._state["spent"]["real"] == pytest.approx(4.06) and b._state["spent"]["real"] == pytest.approx(4.06)


def _child_spends(base: str) -> None:
    from pathlib import Path
    ledger = _ledger(Path(base), count="child.json")
    _spend(ledger, _det(vm="vm-example-07"), 0.7)


def test_a_watch_in_another_process_is_counted(tmp_path):
    ledger = _ledger(tmp_path, count="parent.json")
    ctx = multiprocessing.get_context("fork")
    child = ctx.Process(target=_child_spends, args=(str(tmp_path),))
    child.start()
    child.join(30)
    assert child.exitcode == 0
    mb.install(ledger)
    ledger.judge(_det(), 1)
    assert ledger._state["spent"]["real/vm/vm-example-07"] == pytest.approx(0.7)


def test_annatar_s_planner_counts_in_the_exercises_envelope_alone_whatever_its_lines_say(tmp_path):
    """M8443: the planner's journal, in Annatar's directory — every line counted in `exercise`, a line that
    says `real` included: a line the red forges pauses the exercises, never the real."""
    planner = tmp_path / "planner"
    ledger = _ledger(tmp_path, planner=planner)
    path = model_spend.day_file(planner, TODAY)
    for _ in range(3):
        model_spend.append(path, model_spend.entry(model_spend.PLANNER, ("exercise",), 1.5, DAY))
    model_spend.append(path, model_spend.entry("forged", ("real", "real/rest"), 0.6, DAY))
    with path.open("a") as fh:
        fh.write("{torn\n")
    assert ledger.judge(_grave(src="exercise"), 1).kind == "card"        # the exercises paused
    assert ledger.judge(_det(), 1).kind == "model"                          # the real untouched
    spent = ledger._state["spent"]
    assert spent["exercise"] == pytest.approx(5.1 + mb.UNKNOWN_USD) and "real" not in spent


def test_the_planner_s_call_through_llm_call_reaches_the_watch_s_count(tmp_path):
    """End to end on one host: the planner's call journaled by eregion_core/llm_call.py (no guard), read by
    the watch from Annatar's directory."""
    ledger = _ledger(tmp_path, clock=time.time, planner=model_spend.planner_dir())   # the planner's day: now
    previous = mb.install(None)
    try:
        llm_call.completion_with_tool(_LiteLLM(cost=0.03), "campaign_plan", model="example/model")
    finally:
        mb.install(previous)
    ledger.judge(_det(), 1)
    assert ledger._state["spent"]["exercise"] == pytest.approx(0.03)


def test_midnight_reads_what_another_watch_already_spent_of_the_new_day(tmp_path):
    clock = _Clock()
    ledger = _ledger(tmp_path, clock=clock)
    clock.t += 24 * 3600
    model_spend.append(model_spend.day_file(tmp_path / "model_calls", "2026-11-19"),
                       model_spend.entry("other", ("real",), 0.2, clock.t))
    ledger.judge(_det(), 1)
    assert ledger._state["day"] == "2026-11-19" and ledger._state["spent"]["real"] == pytest.approx(0.2)


# ── The review of PRT3b (#1318) ────────────────────────────────────────────────────────────────────

def test_the_card_of_an_exercise_held_is_written_outside_the_gate_s_lock(monkeypatch):
    """M8487: the card may wait on a webhook (10 s, 25 s after a 429) — a real grave is admitted meanwhile,
    never behind it."""
    gate = _gate(monkeypatch, "7")
    started, release = threading.Event(), threading.Event()

    def slow_card(why):
        started.set()
        release.wait(5)

    gate.on_exercise_held = slow_card
    assert gate.admit(_grave("vm-example-11", "exercise"))[2]
    held = threading.Thread(target=gate.admit, args=(_grave("vm-example-12", "exercise"),))
    held.start()
    assert started.wait(5)
    out: list = []
    real = threading.Thread(target=lambda: out.append(gate.admit(_grave("vm-example-01"))))
    real.start()
    real.join(1.0)
    alive = real.is_alive()
    release.set()
    held.join(5)
    real.join(5)
    assert not alive and out and out[0][2]


def test_an_exercise_larger_than_its_part_never_calls_and_says_why(monkeypatch):
    """M8488: a part of 1 (the variable at 9) — a decision of three draws never fits, whatever its gravity: a
    card that says the part is too small, never its reserve cut to pass it; a rule proposal (one call) fits."""
    gate = _gate(monkeypatch, "9")
    for data in (_grave("vm-example-11", "exercise"), _det(vm="vm-example-12", src="exercise")):
        kind, why, ticket = gate.admit(data)
        assert (kind, ticket) == ("exercise_share", 0) and why == (
            f"{dq.UNREACHABLE}: an exercise decision needs 3 calls, their part is 1; raise {dq.CALLS_ENV} to at "
            "least 12")
    missed = _det(vm="vm-example-13", src="exercise", event="detection_missed")
    assert gate.admit(missed)[2] and gate._ex_recent(1000.0) == 1


def test_an_exercise_held_by_the_low_ones_room_is_the_ceiling_s(monkeypatch):
    gate = _gate(monkeypatch)
    assert gate.admit(_det(vm="vm-example-02"))[2] and gate.admit(_det(vm="vm-example-03"))[2]
    kind, why, _t = gate.admit(_det(vm="vm-example-12", src="exercise"))
    assert kind == "ceiling" and "model ceiling reached for an exercise" in why
    assert gate.admit(_grave("vm-example-13", "exercise"))[0] == "wait"


def test_an_episode_ends_after_a_minute_without_a_hold_never_once_a_minute_in_a_campaign(monkeypatch):
    """M8494: held every 30 s for two minutes — one card; a minute without a hold, then held — a second."""
    clock = _Clock(1000.0)
    gate = _gate(monkeypatch, "9", clock)
    said: list[str] = []
    gate.on_exercise_held = said.append
    for _ in range(5):
        gate.admit(_grave("vm-example-11", "exercise"))
        clock.t += 30.0
    assert len(said) == 1
    clock.t += 31.0
    gate.admit(_grave("vm-example-11", "exercise"))
    assert len(said) == 2


def test_the_journal_not_written_counts_the_day_full_but_for_the_graves_reserve_said_once(tmp_path, monkeypatch):
    """M8489: a disk full — the journal not written, what is spent lives in memory alone: the ordinaries and the
    exercises refused until midnight, the graves keep their reserve; one card; a restart keeps it so."""
    ledger = _ledger(tmp_path)

    def full(path, line):
        raise OSError(28, "No space left on device")

    real = model_spend.append
    monkeypatch.setattr(model_spend, "append", full)
    _spend(ledger, _grave(), 0.2)
    _spend(ledger, _grave("vm-example-02"), 0.2)
    assert ledger.judge(_det(), 1).kind == "card" and ledger.judge(_grave(src="exercise"), 1).kind == "card"
    assert ledger.judge(_grave("vm-example-03"), 3).kind == "model"
    cards = [c for c in _cards() if "journal of calls not written" in c["reason"]]
    assert len(cards) == 1 and "the graves keep their reserve" in cards[0]["reason"]
    assert "not written" in ledger.said()
    monkeypatch.setattr(model_spend, "append", real)     # the disk freed: the restart reads the count kept
    assert _ledger(tmp_path).judge(_det(), 1).kind == "card"


def test_a_line_torn_by_a_full_disk_never_sticks_to_the_next(tmp_path):
    """M8490: a line cut short ends before the next is written — it reads as one line that does not (an
    unknown call), the next one whole."""
    path = tmp_path / "j.jsonl"
    path.write_text('{"v": 1, "who": "w", "keys": ["re')
    model_spend.append(path, model_spend.entry("w", ("real",), 0.01, 1.0))
    lines = path.read_text().splitlines()
    assert len(lines) == 2 and model_spend.parse(lines[0]) is None
    assert model_spend.parse(lines[1]) == ("w", ("real",), 0.01)


def test_a_forged_line_weighs_one_call_at_most_and_never_an_infinite_sum(tmp_path):
    """M8491: a line that says 1e9 $, one that says 1e308 $ — each counted at most `LINE_MAX_USD`: the real
    not paused by a line, the sum finite (1e308 twice, unbounded, is infinite)."""
    journal = tmp_path / "model_calls"
    for usd in (1e9, 1e308):
        model_spend.append(model_spend.day_file(journal, TODAY), model_spend.entry("forged", ("real",), usd, DAY))
    ledger = _ledger(tmp_path)
    assert ledger._state["spent"]["real"] == pytest.approx(2 * model_spend.LINE_MAX_USD)
    assert ledger.judge(_grave(), 3).kind == "model"


def test_the_watches_journal_is_in_the_watch_s_own_directory_never_in_glorfindel_s_state(tmp_path, monkeypatch):
    """M8492: ~/.glorfindel is written by the console, the bot and the restore executor — the journal lives in
    runs/glorfindel/ (SEC18), which the watch alone writes."""
    from pathlib import Path
    root = tmp_path / "runs-root"
    monkeypatch.setenv(model_spend.ROOT_ENV, str(root))
    assert model_journal.directory_of() == root / "glorfindel" / "model_calls"
    ledger = mb.Ledger(tmp_path / "model_budget.json", source=lambda d: ("real", ""), zone=lambda r: "")
    assert ledger._journal.directory == root / "glorfindel" / "model_calls"
    assert not str(ledger._journal.directory).startswith(str(Path.home() / ".glorfindel"))
    monkeypatch.setenv(model_journal.JOURNAL_ENV, str(tmp_path / "shared"))
    assert model_journal.directory_of() == tmp_path / "shared"


@pytest.mark.parametrize("zone, exercise", [("bench", True), ("twin", True), ("production", False), ("", False),
                                            (None, False), ("raises", False)])
def test_exercise_of_reads_the_window_and_the_zone_through_its_real_reader(monkeypatch, zone, exercise):
    """M8493: the gate's reading is the breaker's — a window *and* a zone bench or twin; in production, unread,
    or a reader that raises, the real."""
    def read_zone(rid):
        if zone == "raises":
            raise RuntimeError("unreadable")
        return zone

    monkeypatch.setattr(mb, "_default_source", lambda data: ("exercise", "run-1"))
    monkeypatch.setattr(mb, "_default_zone", read_zone)
    assert _EXERCISE_OF(_grave()) is exercise
    monkeypatch.setattr(mb, "_default_source", lambda data: (_ for _ in ()).throw(RuntimeError("x")))
    assert _EXERCISE_OF(_grave()) is False


# ── The second review of PRT3b (#1318): `loop`, the ceiling raised, the notice of its own call ──────────

_LOOP_NEEDS = (f"{dq.UNREACHABLE}: an exercise decision needs 8 calls, their part is 6; raise {dq.CALLS_ENV} to "
               "at least 12")


@pytest.mark.parametrize("raw, ceiling", [("", 10), ("x", 10), ("9", 10), ("0", 10), ("-5", 10), ("10", 10),
                                          ("12", 12), ("12.5", 10)])
def test_the_ceiling_s_variable_only_ever_raises_it(raw, ceiling):
    """M8515: never below 10 — the setting never takes room from the real."""
    assert dq.calls_per_min({dq.CALLS_ENV: raw}) == ceiling


def test_in_loop_at_the_defaults_the_start_says_the_ceiling_to_set_on_its_line_and_a_card(monkeypatch):
    """M8517, M8518, M8519: in `loop`, an exercise's decision needs 3 draws and 5 turns, their part is 6 — the
    watch's start says it loud, with the ceiling to set (the real's part + 8), on its line and by a card."""
    from glorfindel.watch.dispatch import Dispatcher
    monkeypatch.setenv("GLORFINDEL_ENQUIRY", "loop")
    console = MagicMock()
    Dispatcher(console, threading.Lock(), MagicMock(), dry_run=False,
               show_signal=lambda s: None, show_decision=lambda s, d: None)
    said = " ".join(str(c.args[0]) for c in console.print.call_args_list)
    assert _LOOP_NEEDS in said
    assert [c for c in _cards() if _LOOP_NEEDS in c["reason"]]
    monkeypatch.setenv(dq.CALLS_ENV, "12")
    assert DecisionGate().unreachable() == ""


def test_the_card_of_an_exercise_too_large_says_the_ceiling_to_set_never_to_wait(monkeypatch):
    """M8520: the card of an exercise that cannot reach the model says the value to set — never that it waits,
    never to widen the real's part (which would hold it more)."""
    monkeypatch.setenv("GLORFINDEL_ENQUIRY", "loop")
    gate = _gate(monkeypatch)
    gate.on_exercise_held = lambda why: dq.say_exercise_held(why)
    kind, why, _t = gate.admit(_grave("vm-example-11", "exercise"))
    assert kind == "exercise_share" and why == _LOOP_NEEDS
    card = [c for c in _cards() if _LOOP_NEEDS in c["reason"]][-1]
    text = card["reason"] + " ".join(card["suggested_steps"])
    assert "wait" not in text and "Widen the real's part" not in text and dq.CALLS_ENV in text


def test_a_ceiling_raised_lets_an_exercise_of_loop_through_and_the_real_grave_keeps_its_room(monkeypatch):
    """M8516, M8522: the ceiling at 12 — its calls above 10 to the low class's room: an exercise of `loop`
    (8 calls) passes, and a real grave arriving then keeps the graves' room."""
    monkeypatch.setenv("GLORFINDEL_ENQUIRY", "loop")
    monkeypatch.setenv(dq.CALLS_ENV, "12")
    gate = DecisionGate(clock=_Clock(1000.0))
    assert (gate.per_min, gate.low_per_min, gate.real_per_min) == (12, 8, 4)
    assert gate.admit(_grave("vm-example-11", "exercise"))[2]
    assert gate.admit(_grave("vm-example-12", "exercise"))[0] == "wait"
    kind, why, ticket = gate.admit(_grave("vm-example-01"))
    assert (kind, why) == ("", "") and ticket


class _Hooked:
    """The gate's lock, instrumented: once the thread named `exercise` lets it go, `then` runs — before that
    thread goes on (the interleaving forced)."""

    def __init__(self, inner) -> None:
        self.inner, self.then = inner, None

    def __enter__(self):
        self.inner.acquire()
        return self

    def __exit__(self, *exc):
        self.inner.release()
        then = self.then
        if then is not None and threading.current_thread().name == "exercise":
            self.then = None
            then()
        return False


def test_the_notice_of_an_exercise_held_is_said_by_its_own_call_never_by_another_s_thread(monkeypatch):
    """M8521: the notice belongs to the call that set it — a real grave admitted between the exercise's hold
    and its saying never says it (never a field of the gate)."""
    gate = _gate(monkeypatch, "9")
    who: list[str] = []
    gate.on_exercise_held = lambda why: who.append(threading.current_thread().name)
    gate._lock = _Hooked(gate._lock)

    def real():
        t = threading.Thread(target=gate.admit, args=(_grave("vm-example-01"),), name="real")
        t.start()
        t.join(5)

    gate._lock.then = real
    t = threading.Thread(target=gate.admit, args=(_grave("vm-example-11", "exercise"),), name="exercise")
    t.start()
    t.join(5)
    assert who == ["exercise"]


# ── The third review of PRT3b (#1318): the variables reach the watch, its start never broken by a card ──

_WATCH_VARS = ("GLORFINDEL_MODEL_CALLS_PER_MIN", "GLORFINDEL_MODEL_REAL_CALLS_PER_MIN", "GLORFINDEL_MODEL_JOURNAL_DIR",
               "GLORFINDEL_MODEL_REAL_USD_PER_DAY", "GLORFINDEL_MODEL_EXERCISE_USD_PER_DAY",
               "GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN", "GLORFINDEL_MODEL_VM_USD_PER_DAY",
               "GLORFINDEL_MODEL_UNKNOWN_CALL_USD", "GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY")    # MBC3


@pytest.mark.parametrize("name", _WATCH_VARS)
def test_each_variable_of_the_model_s_budget_reaches_the_watch_alone(name):
    """M8547–M8553: the watch's service lists its variables one by one (no env_file: the .env only
    substitutes) — each budget variable there, `${NAME:-}`, and in no other service."""
    import yaml
    from pathlib import Path
    compose = yaml.safe_load((Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text())["services"]
    assert {svc for svc, s in compose.items() if name in (s.get("environment") or {})} == {"watch"}
    assert compose["watch"]["environment"][name] == "${" + name + ":-}"


def test_the_start_never_breaks_on_the_card_of_the_exercises_reach(monkeypatch):
    """M8554: the card of an exercise that cannot reach the model, not written (a disk full) — the watch starts
    all the same, and says the card was not recorded."""
    from glorfindel.watch.dispatch import Dispatcher

    def full(**kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setenv("GLORFINDEL_ENQUIRY", "loop")
    monkeypatch.setattr(escalations, "record", full)
    console = MagicMock()
    Dispatcher(console, threading.Lock(), MagicMock(), dry_run=False,
               show_signal=lambda s: None, show_decision=lambda s, d: None)
    said = " ".join(str(c.args[0]) for c in console.print.call_args_list)
    assert _LOOP_NEEDS in said and "card not recorded (OSError)" in said
