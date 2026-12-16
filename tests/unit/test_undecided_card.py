"""UND1 (#2040): the card « Detection not decided by the model » says its sources, its VM, and the decision it
follows — display only, for the console (UND2) and `glorfindel pending`.

1. `rows`: one entry per source address — its latest detection, which takes the place of the one before —, at
   most `card_rows.ROWS_MAX`, each `{source, attempts, vm, login, logins, kind}`; `rows_omitted`, what the
   bound left out.
2. `login` written plain, each of its four values in its case — `none_seen` only from what the correlation
   carried beside the signal, never from a field that is absent; a fault in `correlation.settle`, `not_checked`.
3. `dedup_of`: the decision whose window held a duplicate — its address, maybe another one.
4. Nothing of it in the dedup's key, nor in what the model reads (the signal's keys).
5. `row_label`: the VM's name, never the `_ResourceId` cut short, and `FailedAttempts=`.
6. A card written before UND1, without these fields, reads and folds.

Addresses of the documentation ranges only, made-up VMs. No Azure, no model.
"""
from __future__ import annotations

import json

import pytest

from glorfindel import card_rows, correlation, escalations
from glorfindel import decision_queue as dq
from glorfindel.decision_queue import DecisionGate, decide_or_card

from .test_correlation import STRANGER, _attempts, _login, _poller
from .test_decision_queue import _Clock, _Respond, _cards, _det, _ssh, _vm

LONG_ID = _vm("vm-example-01")      # 126 characters before the name


@pytest.fixture(autouse=True)
def _fresh():
    dq._SEEN.clear()
    yield
    dq._SEEN.clear()


def _undecided() -> list[dict]:
    return [c for c in _cards() if c["escalation_type"] == "undecided_detection"]


def _card() -> dict:
    [card] = _undecided()
    return card


# ── 1. A duplicate's card: its rows, and the decision it follows ───────────────────────────────────

def test_a_duplicate_card_carries_rows_and_the_decision_it_follows_another_address():
    clock = _Clock()
    gate, respond = DecisionGate(clock=clock), _Respond()
    first, second = _ssh(1), _ssh(2)
    state, _why, _wait = decide_or_card(first, respond, gate)          # opens the window
    assert state is not None
    clock.t += 30
    state, why, _wait = decide_or_card(second, respond, gate)          # another address, the same window
    assert state is None and "Duplicate detection" in why and len(respond.seen) == 1
    card = _card()
    assert card["rows"] == [{"source": "203.0.113.2", "attempts": 10, "vm": "vm-example-01",
                             "login": "not_checked", "logins": [], "kind": "dedup"}]
    assert card["rows_omitted"] == 0
    assert card["dedup_of"] == {"signal_id": first["signal_id"], "at": "1970-01-01T00:16:40+00:00",
                                "action": "isolate_vm", "executed": False, "address": "203.0.113.1"}
    assert card["dedup_of"]["address"] != card["rows"][0]["source"]


def test_the_decision_says_whether_its_action_ran():
    clock = _Clock()
    gate = DecisionGate(clock=clock)
    respond = _Respond(escalate=False, action="block_suspicious_ip", outcome={"executed": True})
    decide_or_card(_ssh(1), respond, gate)
    decide_or_card(_ssh(1), respond, gate)
    of = _card()["dedup_of"]
    assert of["action"] == "block_suspicious_ip" and of["executed"] is True and of["address"] == "203.0.113.1"


def test_a_card_that_is_no_duplicate_names_no_decision():
    dq.record_undecided(_ssh(3), "ceiling", "Model call limit reached")
    card = _card()
    assert "dedup_of" not in card and card["rows"][0]["kind"] == "ceiling"


def test_the_decision_is_followed_only_in_its_window():
    clock = _Clock()
    gate = DecisionGate(clock=clock)
    decide_or_card(_ssh(1), _Respond(), gate)
    assert gate.followed(_ssh(2))["address"] == "203.0.113.1"
    clock.t += gate.window_s
    assert gate.followed(_ssh(2)) is None
    assert gate.followed(_det("another-rule", row={"SourceIP": "203.0.113.1"})) is None


# ── 4. The dedup's key does not change ─────────────────────────────────────────────────────────────

def test_the_dedup_key_stays_vm_rule_gravity_source():
    clock = _Clock()
    gate = DecisionGate(clock=clock)
    a, b = _ssh(1), _ssh(2)
    assert gate._key(a) == gate._key(b) == (LONG_ID.lower(), "ssh-brute-force", dq.gravity(a), dq._source(a))
    decide_or_card(a, _Respond(), gate)
    assert list(gate._decided) == [gate._key(a)]
    at, of = gate._decided[gate._key(a)]
    assert at == clock.t and of["address"] == "203.0.113.1"


# ── 1. One entry per address, bounded, what is left out counted ───────────────────────────────────

def test_an_address_that_comes_back_takes_the_place_of_its_entry():
    dq.record_undecided(_ssh(1), "dedup", "x")
    dq.record_undecided(_ssh(2), "dedup", "x")
    dq.record_undecided(_det(row={"Computer": "vm-example-01", "SourceIP": "203.0.113.1", "FailedAttempts": 40}),
                        "ceiling", "y")
    card = _card()
    assert [(r["source"], r["attempts"], r["kind"]) for r in card["rows"]] == [
        ("203.0.113.1", 40, "ceiling"), ("203.0.113.2", 10, "dedup")]
    assert card["rows_omitted"] == 0


def test_the_rows_are_bounded_and_what_they_leave_out_is_counted():
    for i in range(card_rows.ROWS_MAX + 2):
        dq.record_undecided(_ssh(i), "dedup", "x")
    card = _card()
    assert len(card["rows"]) == card_rows.ROWS_MAX == 10
    assert card["rows"][0]["source"] == "203.0.113.11" and card["rows_omitted"] == 2
    dq.record_undecided(_ssh(0), "dedup", "x")           # an address pushed out comes back
    card = _card()
    assert card["rows"][0]["source"] == "203.0.113.0" and card["rows_omitted"] == 2
    assert {r["source"] for r in card["rows"]} == {f"203.0.113.{i}" for i in (0, *range(3, 12))}


def test_a_summary_counts_the_lines_it_does_not_carry():
    omitted = [{"Computer": "vm-example-01", "SourceIP": f"198.51.100.{i}", "FailedAttempts": 10 + i}
               for i in range(50)]
    row = {**omitted[0], "OmittedCount": 60, "OmittedRows": omitted}
    dq.record_undecided(_det(row=row), "ceiling", "x")
    card = _card()
    assert len(card["rows"]) == 10 and card["rows"][0]["source"] == "198.51.100.0"
    assert card["rows_omitted"] == 40 + 10


def test_rows_without_an_address_are_entries_of_their_own():
    for cmd in ("useradd a", "useradd b", "useradd a"):
        dq.record_undecided(_det("t1136-001-local-account-creation-linux-v1", "T1136.001",
                                 row={"Computer": "vm-example-01", "SyslogMessage": cmd}), "same_pass", "x")
    rows = _card()["rows"]
    assert len(rows) == 2 and all(r["source"] == "" and r["attempts"] is None for r in rows)


# ── 2. `login`, each of its four values ────────────────────────────────────────────────────────────

def _polled(lines, **kw) -> dict:
    p, rule, _sent, _ = _poller(lines, rule_name="ssh-brute-force", **kw)
    [sig] = p.poll_once(rule)
    return sig


def _login_on_card(sig) -> dict:
    dq.record_undecided(sig, "ceiling", "Model call limit reached")
    return _card()["rows"][0]


def test_a_login_after_the_brute_force_is_seen_and_named():
    row = _login_on_card(_polled(_attempts(STRANGER) + _login(STRANGER, account="ops", minutes_ago=1,
                                                              method="password")))
    assert row["login"] == "seen" and row["source"] == STRANGER and row["attempts"] == 12
    assert [(x["account"], x["method"]) for x in row["logins"]] == [("ops", "password")]


def test_logins_read_none_from_the_address_is_none_seen():
    sig = _polled(_attempts(STRANGER))
    assert "LoginCheck" not in sig["raw_signal"]["first_result_row"]
    row = _login_on_card(sig)
    assert row["login"] == "none_seen" and row["logins"] == [] and row["vm"] == "vm-example-01"


def test_logins_that_could_not_be_read_are_unchecked():
    row = _login_on_card(_polled(_attempts(STRANGER), fail=lambda q: "ProcessID" in q))
    assert row["login"] == "unchecked"


def test_a_fault_in_settle_is_not_checked(monkeypatch):
    def broken(*_a, **_kw):
        raise RuntimeError("boom")
    monkeypatch.setattr(correlation, "tag_compromise", broken)
    assert _login_on_card(_polled(_attempts(STRANGER)))["login"] == "not_checked"


def test_settle_that_raises_in_the_poller_is_not_checked(monkeypatch):
    def broken(*_a, **_kw):
        raise RuntimeError("boom")
    monkeypatch.setattr(correlation, "settle", broken)
    assert _login_on_card(_polled(_attempts(STRANGER)))["login"] == "not_checked"


def test_a_copy_of_the_signal_never_says_none_seen():
    sig = _polled(_attempts(STRANGER))
    assert _login_on_card({**sig})["login"] == "not_checked"


def test_another_rule_is_not_checked():
    assert _login_on_card(_ssh(4))["login"] == "not_checked"


def test_what_is_carried_never_reaches_what_the_model_reads():
    """The model reads the signal's keys (`_build_user_message` dumps it): nothing of UND1 among them."""
    sig = _polled(_attempts(STRANGER))
    assert card_rows.carried(sig) == [{"login": "none_seen", "logins": []}]
    text = json.dumps(sig, default=str)
    assert "none_seen" not in text and "login_checks" not in text and "LoginCheck" not in text


def test_a_summary_s_rows_carry_their_own_logins(monkeypatch):
    """Past the poll's cap, a summary: each of its rows its own login, as read before the summary dropped
    `LoginCheck` and `SuccessfulLogins`."""
    from glorfindel import detection_rules
    monkeypatch.setattr(detection_rules, "_DATA_CARDS_PER_POLL", 1)
    other = "203.0.113.10"
    p, rule, _sent, _ = _poller(_attempts(STRANGER, n=14) + _attempts(other) + _attempts("203.0.113.11", n=11)
                                + _login(other, account="ops", minutes_ago=1), rule_name="ssh-brute-force")
    sigs = p.poll_once(rule)
    [summary] = [s for s in sigs if s["raw_signal"]["first_result_row"].get("OmittedRows")]
    dq.record_undecided(summary, "ceiling", "x")
    got = {r["source"]: r["login"] for r in _card()["rows"]}
    assert got == {STRANGER: "none_seen", "203.0.113.11": "none_seen"}


# ── 5. `row_label`: the VM's name and the attempts ─────────────────────────────────────────────────

def test_row_label_names_the_vm_and_the_attempts():
    label = dq.row_label({"SourceIP": "203.0.113.5", "Computer": "vm-example-01", "_ResourceId": LONG_ID,
                          "FailedAttempts": 64})
    assert label == "SourceIP=203.0.113.5 FailedAttempts=64 VM=vm-example-01"
    assert "_ResourceId" not in label and "virtualMachines" not in label


def test_row_label_reads_the_vm_from_the_resource_id_without_computer():
    assert dq.row_label({"_ResourceId": LONG_ID + "/"}) == "VM=vm-example-01"


def test_the_card_text_names_the_vm():
    dq.record_undecided(_det(row={"SourceIP": "203.0.113.5", "_ResourceId": LONG_ID, "FailedAttempts": 12}),
                        "dedup", "x")
    assert "FailedAttempts=12 VM=vm-example-01" in _card()["reason"]


# ── 6. A card written before UND1 ──────────────────────────────────────────────────────────────────

def test_a_card_written_before_reads_and_folds():
    dq.record_undecided(_ssh(9), "ceiling", "x")
    line = {k: v for k, v in _card().items() if k not in ("rows", "rows_omitted", "dedup_of")}
    escalations._STORE.write_text(json.dumps(line) + "\n")          # as written before UND1
    dq._SEEN.clear()
    [old] = escalations.all_escalations()
    assert "rows" not in old and "dedup_of" not in old and "rows_omitted" not in old
    assert escalations.pending()[0]["id"] == old["id"]
    dq.record_undecided(_ssh(1), "dedup", "x")
    [card] = escalations.all_escalations()
    assert card["id"] == old["id"] and card["rows"][0]["source"] == "203.0.113.1" and card["rows_omitted"] == 0


def test_a_badly_formed_carried_login_is_read_from_the_row():
    assert card_rows.view({"SourceIP": "203.0.113.1"}, {"login": "maybe", "logins": []}, "dedup")["login"] == \
        "not_checked"
    assert card_rows.attempts_of({"FailedAttempts": True}) is None
    assert card_rows.attempts_of({"FailedAttempts": "12"}) == 12
    assert card_rows.attempts_of({"FailedAttempts": -1}) is None
