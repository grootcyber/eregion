"""SEC-A2b (#644, points 3 to 6): the decision queue's paths that held without a test of their own.

- 3: the dedup's window opens on a decision that contained — an isolation or a block that ran, or
  the VM already contained —, each path held by its behaviour (a second detection of the rule on the
  VM deduplicated), and its contrary (nothing ran, nothing contained: never deduplicated).
- 4: in the watch itself (`glorfindel/watch/dispatch.py`), never the queue alone: a grave detection
  past the ceiling waits in its VM's queue and is decided once the room comes back; a detection out
  of a full queue keeps its facts on its VM's incident (B3a) and its card is written.
- 5: a detection put back keeps its number of arrival: first come, first served in its class,
  never behind one that came after it.
- 6: `card_only` (V-13, the older lines of a pass) is read on the RulePoller's lines alone; a line of
  another source that carries it goes the usual way — and the runs/ channel drops it.

Every identifier is made up (repository public): documentation addresses (RFC 5737), 00000000-…
GUIDs, example names. No Azure, no model: `respond` is a fake that counts.
"""
from __future__ import annotations

import io
import json
import threading
import time
from types import SimpleNamespace

import pytest

from eregion_core.signals import SIGNAL_FORMAT, SIGNAL_FORMAT_FIELD
from glorfindel import decision_queue as dq
from glorfindel import escalations
from glorfindel.decision_queue import DecisionGate, DecisionQueue, decide_or_card

SUB = "00000000-0000-0000-0000-0000000000cd"
IP = "203.0.113.7"


def _vm(name: str = "vm-example-01") -> str:
    return f"/subscriptions/{SUB}/resourceGroups/rg-example/providers/Microsoft.Compute/virtualMachines/{name}"


def _det(rule: str = "ssh-brute-force", ttp: str = "T1110.001", *, severity: str = "high",
         row: dict | None = None, run_id: str | None = None, **ctx) -> dict:
    """A detection as the RulePoller dispatches it (`run_id`: another source's, when given)."""
    row = row if row is not None else {"Computer": "vm-example-01", "SourceIP": IP, "FailedAttempts": 10}
    return {"signal_id": f"rule-{rule}-{abs(hash((rule, json.dumps(row, sort_keys=True)))):08x}",
            "event": "detection", "ttp": ttp, "severity": severity, "resource_id": _vm(),
            "resource_type": "vm", "provider": "azure", "timestamp": "2026-11-06T10:00:00+00:00",
            "context": {"rule_name": rule, "run_id": run_id or f"watch-{rule}-20261106T100000Z",
                        "asset_name": "vm-example-01", "attribution": "asset", **ctx},
            "raw_signal": {"detection_source": "azure_monitor", "first_result_row": row}}


def _grave(rule: str, i: int = 0) -> dict:
    return _det(rule, "T1486", row={"Computer": "vm-example-01", "MaxWrite": 80.0 + i})


def _sudo() -> dict:
    return _det("sudo-privilege-escalation", "T1548.003",
                row={"TimeGenerated": "2026-11-06T10:00:01Z", "SyslogMessage": "x : USER=root ; COMMAND=/bin/c1"})


class _Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class _Respond:
    """The graph: counts what reached it. `state`: what its decision is."""

    def __init__(self, **state) -> None:
        self.seen: list[dict] = []
        self.state = {"escalate": True, "action": "isolate_vm", "decision_model": "example/model", **state}

    def __call__(self, data: dict) -> dict:
        self.seen.append(data)
        return {"signal": data, "decision_draws": [], **self.state}


def _cards() -> list[dict]:
    if not escalations._STORE.exists():
        return []
    return [json.loads(line) for line in escalations._STORE.read_text().splitlines() if line.strip()]


@pytest.fixture(autouse=True)
def _fresh_cards():
    dq._SEEN.clear()
    yield
    dq._SEEN.clear()


def _until(cond, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


# ── 3. The window opens on a decision that contained ────────────────────────────────────────────

def _twice(respond) -> tuple[dict | None, str]:
    """The same rule's detection on the same VM, twice: the second's (state, why)."""
    gate = DecisionGate(clock=_Clock())
    decide_or_card(_det(), respond, gate)
    state, why, _wait = decide_or_card(_det(), respond, gate)
    return state, why


@pytest.mark.parametrize("action", ["isolate_vm", "block_suspicious_ip"])
def test_an_isolation_or_a_block_that_ran_opens_the_window(action):
    """No card, the action ran alone (`non_disruptive`, `full_auto`): it contained — the next
    detection of the rule on the VM is deduplicated, no second call."""
    respond = _Respond(escalate=False, action=action, outcome={"executed": True})
    state, why = _twice(respond)
    assert state is None and why.startswith("Duplicate detection") and len(respond.seen) == 1


@pytest.mark.parametrize("outcome", [{"executed": False}, {}])
def test_an_action_that_did_not_run_opens_nothing(outcome):
    respond = _Respond(escalate=False, action="isolate_vm", outcome=outcome)
    state, why = _twice(respond)
    assert state is not None and why == "" and len(respond.seen) == 2


def test_an_action_that_ran_but_contains_nothing_opens_nothing():
    """A snapshot ran: it contains nothing — the next is decided."""
    respond = _Respond(escalate=False, action="snapshot", outcome={"executed": True})
    state, _why = _twice(respond)
    assert state is not None and len(respond.seen) == 2


def test_a_vm_already_isolated_opens_the_window():
    """The model adds nothing (no action, no card): the VM is isolated already — it is contained,
    the window opens."""
    from glorfindel.response.state import _save_isolation_state
    _save_isolation_state(_vm(), {"resource_id": _vm(), "isolated_at": "2026-11-06T09:00:00+00:00",
                                  "placements": []})
    respond = _Respond(escalate=False, action="")
    state, why = _twice(respond)
    assert state is None and why.startswith("Duplicate detection") and len(respond.seen) == 1


def test_a_source_already_blocked_opens_the_window():
    from glorfindel.response.state import _save_block_state
    _save_block_state("vm-example-01", IP, _vm(), nsg="rg-example/nsg-example", nsg_scope="nic")
    respond = _Respond(escalate=False, action="")
    state, why = _twice(respond)
    assert state is None and why.startswith("Duplicate detection") and len(respond.seen) == 1


def test_another_source_blocked_or_an_isolation_being_lifted_opens_nothing():
    """Not contained: another address blocked on the VM, or its isolation under release — the next
    detection is decided."""
    from glorfindel.response.state import _save_block_state, _save_isolation_state
    _save_block_state("vm-example-01", "198.51.100.9", _vm(), nsg="rg-example/nsg-example", nsg_scope="nic")
    respond = _Respond(escalate=False, action="")
    state, _why = _twice(respond)
    assert state is not None and len(respond.seen) == 2
    _save_isolation_state(_vm(), {"resource_id": _vm(), "isolated_at": "2026-11-06T09:00:00+00:00",
                                  "releasing_at": "2026-11-06T09:30:00+00:00", "placements": []})
    respond = _Respond(escalate=False, action="")
    state, _why = _twice(respond)
    assert state is not None and len(respond.seen) == 2


def test_a_contained_state_unreadable_opens_nothing(monkeypatch):
    def broken(signal):
        raise OSError("state unreadable")
    monkeypatch.setattr("glorfindel.agent._contained_now", broken)
    assert dq.opens_window({"signal": _det(), "escalate": False, "action": ""}) is False


# ── 4. In the watch: a grave one waits for the room; one out of a full queue keeps its facts ─────

def _dispatcher(respond, *, dry_run: bool = True, incidents=None):
    from glorfindel.terminal import GlorfindelConsole
    from glorfindel.watch.dispatch import Dispatcher
    buf = io.StringIO()
    console = GlorfindelConsole(file=buf, width=400, color_system=None)
    agent = SimpleNamespace(respond=respond, incidents=incidents)
    d = Dispatcher(console, threading.Lock(), agent, dry_run=dry_run,
                   show_signal=lambda sig: None, show_decision=lambda state, dry_run: None)
    return d, buf


def _send(d, data: dict) -> None:
    d._rule_dispatch(data)


def _stop(d) -> None:
    """Each VM's thread ended (its queue's end, as the watch's), joined."""
    for q in list(d._resource_queues.values()):
        with q._cond:
            q._heap.append((-1, -1, None))
            q._cond.notify()
    for t in threading.enumerate():
        if t.name.startswith("glorf-vm-example"):
            t.join(timeout=10)


def _flat(buf) -> str:
    return " ".join(buf.getvalue().split())


def test_in_the_watch_a_grave_one_past_the_ceiling_waits_and_is_decided_when_the_room_comes_back():
    clock = _Clock()
    respond = _Respond()
    d, buf = _dispatcher(respond)
    d._decision_gate = DecisionGate(clock=clock, per_min=2, low_per_min=1)
    try:
        _send(d, _grave("ransomware-disk-write-a"))
        _send(d, _grave("ransomware-disk-write-b"))
        assert _until(lambda: len(respond.seen) == 2)
        clock.t = 1059.95                       # the minute nearly gone: the room back in 0.1 s
        _send(d, _grave("ransomware-disk-write-c"))
        assert _until(lambda: "Waiting for model budget" in _flat(buf))
        time.sleep(0.3)                         # put back, taken again: still no room
        assert len(respond.seen) == 2
        assert "No model decision" not in _flat(buf) and "Queue full" not in _flat(buf)
        clock.t = 1061.0                        # the minute past: the room is back
        assert _until(lambda: len(respond.seen) == 3)
        assert respond.seen[-1]["context"]["rule_name"] == "ransomware-disk-write-c"
    finally:
        _stop(d)


def test_in_the_watch_a_detection_out_of_a_full_queue_keeps_its_facts_and_its_card_is_written(
        monkeypatch, tmp_path):
    """Its VM's thread busy, its queue full (one place): a sudo to root waits; a ransomware detection
    comes and takes its place. The sudo leaves — its fact (root) on the VM's incident, never lost for
    the floor of B3a, and its card written « queue full »."""
    from glorfindel.agent import ROOT_ELEVATION
    from glorfindel.incidents import IncidentRegistry
    monkeypatch.setattr(dq, "QUEUE_MAX", 1)
    incidents = IncidentRegistry(path=tmp_path / "incidents.jsonl")
    hold = threading.Event()
    respond = _Respond()

    def busy(data: dict) -> dict:
        if not respond.seen:
            hold.wait(10)
        return respond(data)
    d, buf = _dispatcher(busy, dry_run=False, incidents=incidents)
    try:
        _send(d, _grave("ransomware-disk-write-a"))
        assert _until(lambda: not d._resource_queues[_vm().lower()].qsize())      # taken, its thread busy
        _send(d, _sudo())
        _send(d, _grave("ransomware-disk-write-b"))
        assert _until(lambda: "Queue full" in _flat(buf))
        assert incidents.get_active(_vm()).confirmed == [ROOT_ELEVATION]
        [card] = [c for c in _cards() if c["escalation_type"] == "undecided_detection"]
        assert "queue full" in card["reason"]
        hold.set()
        assert _until(lambda: len(respond.seen) == 2)
        assert [s["context"]["rule_name"] for s in respond.seen] == ["ransomware-disk-write-a",
                                                                     "ransomware-disk-write-b"]
    finally:
        hold.set()
        _stop(d)


# ── 5. Put back, a detection keeps its place of arrival ─────────────────────────────────────────

def _rule(item) -> str:
    return item[0]["context"]["rule_name"]


def test_two_graves_put_back_are_served_in_their_order_of_arrival():
    """A came first, B after; both past the ceiling, put back one after the other, their moment the
    same: A first — never the last put back first."""
    q = DecisionQueue()
    q.put((_grave("rule-a"), None, False))
    q.put((_grave("rule-b"), None, False))
    a = q.get(timeout=1)
    q.put_back(a, 0.05)
    b = q.get(timeout=1)
    assert _rule(b) == "rule-b"                  # A held: B is taken meanwhile
    q.put_back(b, 0.05)
    time.sleep(0.1)
    assert [_rule(q.get(timeout=1)) for _ in range(2)] == ["rule-a", "rule-b"]


def test_one_put_back_at_once_keeps_its_place_before_those_that_came_after():
    q = DecisionQueue()
    q.put((_grave("rule-a"), None, False))
    q.put((_grave("rule-b"), None, False))
    a = q.get(timeout=1)
    q.put_back(a, 0.0)
    q.put((_grave("rule-c"), None, False))
    assert [_rule(q.get(timeout=1)) for _ in range(3)] == ["rule-a", "rule-b", "rule-c"]


def test_put_back_never_puts_a_detection_before_one_that_came_before_it():
    q = DecisionQueue()
    q.put((_grave("rule-a"), None, False))
    q.put((_grave("rule-b"), None, False))
    q.put((_grave("rule-c"), None, False))
    a = q.get(timeout=1)
    b = q.get(timeout=1)
    q.put_back(b, 0.0)
    q.put_back(a, 0.0)
    assert [_rule(q.get(timeout=1)) for _ in range(3)] == ["rule-a", "rule-b", "rule-c"]


def test_an_item_never_taken_from_the_queue_comes_in_at_its_end():
    q = DecisionQueue()
    q.put((_grave("rule-a"), None, False))
    q.put_back((_grave("rule-b"), None, False), 0.0)
    assert [_rule(q.get(timeout=1)) for _ in range(2)] == ["rule-a", "rule-b"]


def test_the_queue_remembers_a_few_detections_taken_never_all():
    q = DecisionQueue()
    for i in range(dq.TAKEN_KEPT + 5):
        q.put((_grave(f"rule-{i}"), None, False))
        q.get(timeout=1)
    assert len(q._taken) == dq.TAKEN_KEPT


# ── 6. `card_only` is the RulePoller's alone ──────────────────────────────────────────────────

@pytest.mark.parametrize("ctx", [
    {"run_id": "20261106T100000Z_ab12"},                       # an injector's run, its rule named
    {"rule_name": ""},                                          # a synthetic run, no rule
], ids=["injector-run", "no-rule"])
def test_a_line_of_another_source_saying_card_only_goes_the_usual_way(ctx):
    respond = _Respond()
    data = _det(card_only="même passe")
    data["context"].update(ctx)
    state, why, _wait = decide_or_card(data, respond, DecisionGate(clock=_Clock()))
    assert state is not None and why == "" and len(respond.seen) == 1


def test_a_line_of_the_rulepoller_saying_card_only_is_still_its_card():
    respond = _Respond()
    state, why, _wait = decide_or_card(_det(card_only="même passe"), respond, DecisionGate(clock=_Clock()))
    assert state is None and why == "même passe" and respond.seen == []


def test_the_runs_channel_drops_card_only_and_the_rule_name():
    from glorfindel.signal_origin import admit_fields
    line = {SIGNAL_FORMAT_FIELD: SIGNAL_FORMAT[0], "signal_id": "s1", "event": "detection_missed",
            "resource_id": _vm(), "ttp": "T1486", "severity": "high", "resource_type": "vm",
            "raw_signal": {}, "context": {"run_id": "watch-x-20261106T100000Z", "rule_name": "x",
                                          "card_only": "même passe"}}
    admitted = admit_fields(line)
    assert admitted.signal is not None, admitted.refused
    assert "card_only" not in admitted.signal["context"]
    assert {"context.card_only", "context.rule_name"} <= set(admitted.dropped)

