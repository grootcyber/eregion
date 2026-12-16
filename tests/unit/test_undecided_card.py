"""UND1 (#2040): the card « Detection not decided by the model » says its sources, its VM, and the decision it
follows — display only, for the console (UND2) and `glorfindel pending`.

1. `rows`: one entry per source address — its latest detection, which takes the place of the one before —, at
   most `card_rows.ROWS_MAX`, each `{source, attempts, vm, login, logins, kind}`; `rows_omitted`, what the
   bound left out.
2. `login` written plain, each of its four values in its case — `none_seen` only from what the correlation
   carried beside the signal, never from a field that is absent; a fault in `correlation.settle`, `not_checked`.
3. `dedup_of`: the decision whose window held a duplicate — its address, maybe another one; its hour, the wall
   clock's (never the window's monotonic count); a fault in saying it never touches the window.
4. Nothing of it in the dedup's key, nor in what the model reads (the signal's keys).
5. `row_label`: the VM's name, never the `_ResourceId` cut short, and `FailedAttempts=`.
6. A card written before UND1, without these fields, reads and folds; TO JUDGE gives them, None on it.
7. `rows_since`: the watch's restart starts the entries again, and the card says since when.
8. A new card of the same VM, rule and source — opened after one judged, or of another attribution — holds its
   own entries alone, never the other card's (r2): `rows_since` no later than `first_seen`, the whole card.
9. Two threads on one key — the VM's worker, and the reader of a full queue — write its card one at a time: no
   entry lost, none of another card's (r3, `decision_queue._key_lock`); two keys never wait for each other.

Addresses of the documentation ranges only, made-up VMs. No Azure, no model.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone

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
    gate, respond = DecisionGate(clock=clock, wall_clock=lambda: 1_800_000_000.0), _Respond()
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
    assert card["dedup_of"] == {"signal_id": first["signal_id"], "at": "2027-01-15T08:00:00+00:00",
                                "action": "isolate_vm", "executed": False, "address": "203.0.113.1"}
    assert card["dedup_of"]["address"] != card["rows"][0]["source"]


def test_the_decision_s_hour_is_the_wall_clock_s_with_the_default_clocks():
    """The watch's gate takes no clock (`watch/dispatch.py`): the window counts in `time.monotonic`, which dates
    nothing — the hour a card says is `time.time`'s."""
    gate, respond = DecisionGate(), _Respond()
    decide_or_card(_ssh(1), respond, gate)
    decide_or_card(_ssh(2), respond, gate)
    at = datetime.fromisoformat(_card()["dedup_of"]["at"])
    assert at.tzinfo is not None and abs(datetime.now(timezone.utc) - at) < timedelta(minutes=1)


def test_a_fault_in_saying_the_decision_never_touches_the_window(monkeypatch):
    def broken(*_a, **_kw):
        raise RuntimeError("boom")
    monkeypatch.setattr(dq, "decided_of", broken)
    clock = _Clock()
    gate, respond = DecisionGate(clock=clock), _Respond()
    decide_or_card(_ssh(1), respond, gate)                              # the window opens all the same
    state, why, _wait = decide_or_card(_ssh(2), respond, gate)
    assert state is None and "Duplicate detection" in why and len(respond.seen) == 1
    assert "dedup_of" not in _card() and gate.followed(_ssh(2)) is None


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
    line = {k: v for k, v in _card().items() if k not in ("rows", "rows_omitted", "rows_since", "dedup_of")}
    escalations._STORE.write_text(json.dumps(line) + "\n")          # as written before UND1
    dq._SEEN.clear()
    [old] = escalations.all_escalations()
    assert "rows" not in old and "dedup_of" not in old and "rows_omitted" not in old
    assert escalations.pending()[0]["id"] == old["id"]
    dq.record_undecided(_ssh(1), "dedup", "x")
    [card] = escalations.all_escalations()
    assert card["id"] == old["id"] and card["rows"][0]["source"] == "203.0.113.1" and card["rows_omitted"] == 0
    assert _iso(card["rows_since"]) > _iso(card["first_seen"])      # what it saw before: said not counted


# ── 7. The watch restarts: the entries start again, and the card says since when ──────────────────

def _iso(s: str) -> datetime:
    return datetime.fromisoformat(s)


def test_a_card_born_in_this_run_holds_its_rows_since_its_first_detection():
    dq.record_undecided(_ssh(1), "dedup", "x")
    dq.record_undecided(_ssh(2), "dedup", "x")
    card = _card()
    assert _iso(card["rows_since"]) <= _iso(card["first_seen"]) and len(card["rows"]) == 2


def test_after_a_restart_the_card_says_since_when_its_rows_count():
    for i in range(3):
        dq.record_undecided(_ssh(i), "dedup", "x")
    before = _card()
    dq._SEEN.clear()                                    # the watch restarts (Imladris deployed)
    dq.record_undecided(_ssh(7), "dedup", "x")
    card = _card()
    assert card["id"] == before["id"] and [r["source"] for r in card["rows"]] == ["203.0.113.7"]
    assert card["rows_omitted"] == 0                    # the three before: neither in rows nor counted…
    assert _iso(card["rows_since"]) > _iso(card["first_seen"])        # …and the card says so
    assert _iso(card["rows_since"]) > _iso(before["rows_since"])


# ── 8. A new card of the same VM, rule and source: its own entries, never the other card's (r2) ─────

def _by_id(card_id: str) -> dict:
    [card] = [c for c in _undecided() if c["id"] == card_id]
    return card


def _covers_the_card_alone(card: dict, sources: list[str]) -> None:
    assert [r["source"] for r in card["rows"]] == sources and card["rows_omitted"] == 0
    assert _iso(card["rows_since"]) <= _iso(card["first_seen"])     # rows and rows_omitted: the whole card


def test_a_card_opened_after_one_judged_holds_its_own_entries_alone():
    login = _det(row={"Computer": "vm-example-01", "SourceIP": "203.0.113.1", "FailedAttempts": 40,
                      "Correlation": card_rows.COMPROMISED,
                      "SuccessfulLogins": [{"account": "ops", "method": "password", "at": "2026-11-06T10:01:00Z"}]})
    first = dq.record_undecided(login, "ceiling", "x")
    assert dq.record_undecided(_ssh(2), "dedup", "x") == first
    judged = _by_id(first)
    assert {r["source"] for r in judged["rows"]} == {"203.0.113.1", "203.0.113.2"}
    assert any(r["login"] == "seen" for r in judged["rows"])
    escalations.resolve(first, "judged")                     # Jonathan judges it; the brute force goes on
    second = dq.record_undecided(_ssh(3), "dedup", "x")
    assert second and second != first
    card = _by_id(second)
    _covers_the_card_alone(card, ["203.0.113.3"])
    assert card["rows"][0]["attempts"] == 10 and card["rows"][0]["login"] == "not_checked"
    assert not any(r["login"] == "seen" or r["logins"] for r in card["rows"])
    assert dq.record_undecided(_ssh(4), "dedup", "x") == second       # it goes on with its own, from its first
    _covers_the_card_alone(_by_id(second), ["203.0.113.4", "203.0.113.3"])
    assert {r["source"] for r in _by_id(first)["rows"]} == {"203.0.113.1", "203.0.113.2"}    # the judged: as it was


def test_two_cards_of_another_attribution_never_take_each_other_s_entries():
    loose = {"attribution": "unattributed", "candidates": [_vm("vm-example-02")]}
    named = dq.record_undecided(_ssh(1), "dedup", "x")
    unnamed = dq.record_undecided(_ssh(2, **loose), "dedup", "x")     # SLF1: on its anchor, a card of its own
    assert unnamed != named
    _covers_the_card_alone(_by_id(unnamed), ["203.0.113.2"])
    assert dq.record_undecided(_ssh(3), "dedup", "x") == named
    card = _by_id(named)
    assert [r["source"] for r in card["rows"]] == ["203.0.113.3"] and card["rows_omitted"] == 0
    assert _iso(card["rows_since"]) > _iso(card["first_seen"])      # the first not held: said « since … »
    assert dq.record_undecided(_ssh(4, **loose), "dedup", "x") == unnamed
    card = _by_id(unnamed)
    assert [r["source"] for r in card["rows"]] == ["203.0.113.4"] and _iso(card["rows_since"]) > _iso(card["first_seen"])
    assert "203.0.113.3" not in {r["source"] for r in card["rows"]}



# ── 9. Two threads on one key — the VM's worker, and the reader of a full queue (r3) ────────────────

def _race(monkeypatch, first: tuple, second: tuple, *, wait_s: float = 1.0) -> dict:
    """`first` (`record_undecided`'s arguments) is in its card's writing when `second` starts; `first` waits there
    for `second` to reach its own (`wait_s`, in vain while the key's lock holds it out), then writes; `second`
    writes after it. The id each wrote, and whether `second` reached its writing while `first` waited (`met`)."""
    real, out, errors = escalations.record, {}, []
    first_in, second_in, first_done = threading.Event(), threading.Event(), threading.Event()

    def record(*a, **k):
        name = threading.current_thread().name
        if name == "first":
            first_in.set()
            out["met"] = second_in.wait(wait_s)
            try:
                return real(*a, **k)
            finally:
                first_done.set()
        if name == "second":
            second_in.set()
            first_done.wait(5)
        return real(*a, **k)

    def run(name, args, before=None):
        if before is not None:
            before.wait(5)
        try:
            out[name] = dq.record_undecided(*args)
        except BaseException as e:     # said in the test's thread
            errors.append(e)

    monkeypatch.setattr(escalations, "record", record)
    threads = [threading.Thread(target=run, args=("first", first), name="first"),
               threading.Thread(target=run, args=("second", second, first_in), name="second")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert not errors and not any(t.is_alive() for t in threads), errors
    monkeypatch.setattr(escalations, "record", real)
    return out


def _holds_its_own(card_id: str, written: set[str]) -> None:
    """The contract given to the console: `rows` the card's alone; and all of it when `rows_since` is no later
    than its `first_seen`."""
    card = _by_id(card_id)
    sources = {r["source"] for r in card["rows"]}
    assert sources <= written, (sources, written)
    if _iso(card["rows_since"]) <= _iso(card["first_seen"]):
        assert sources == written and card["rows_omitted"] == 0, (sources, written)


def test_two_threads_at_a_new_card_lose_no_entry(monkeypatch):
    """race.py: the worker opens a card after one judged while the reader of a full queue folds into it — the
    reader's entry is never lost, and the card's total is never false."""
    judged = dq.record_undecided(_ssh(1), "dedup", "x")
    dq.record_undecided(_ssh(2), "dedup", "x")
    escalations.resolve(judged, "judged")
    out = _race(monkeypatch, (_ssh(3), "dedup", "x"), (_ssh(4), "full", "x"))
    new = out["first"]
    assert new != judged and out["second"] == new
    _holds_its_own(new, {"203.0.113.3", "203.0.113.4"})
    assert dq.record_undecided(_ssh(5), "dedup", "x") == new
    _holds_its_own(new, {"203.0.113.3", "203.0.113.4", "203.0.113.5"})
    assert {r["source"] for r in _by_id(judged)["rows"]} == {"203.0.113.1", "203.0.113.2"}


def test_two_threads_of_two_attributions_never_mix_their_entries(monkeypatch):
    """race2.py: an unattributed detection (SLF1) out of a full queue and an attributed one of its worker, the same
    VM, rule and source — neither card holds the other's entry."""
    loose = {"attribution": "unattributed", "candidates": [_vm("vm-example-02")]}
    named = dq.record_undecided(_ssh(1), "dedup", "x")
    out = _race(monkeypatch, (_ssh(2, **loose), "full", "x"), (_ssh(3), "dedup", "x"))
    unnamed = out["first"]
    assert unnamed != named and out["second"] == named
    _holds_its_own(unnamed, {"203.0.113.2"})
    _holds_its_own(named, {"203.0.113.1", "203.0.113.3"})


def test_two_keys_never_wait_for_each_other(monkeypatch):
    """The lock is one key's: another VM's card is written while this one's is."""
    out = _race(monkeypatch, (_ssh(1), "dedup", "x"), (_ssh(2, vm=_vm("vm-example-02")), "dedup", "x"),
                wait_s=5)
    assert out["met"] and out["first"] and out["second"] and out["first"] != out["second"]

# ── 6. TO JUDGE gives the fields, None on a card of before ─────────────────────────────────────────

def test_to_judge_gives_rows_rows_omitted_rows_since_and_dedup_of():
    gate = DecisionGate(clock=_Clock())
    decide_or_card(_ssh(1), _Respond(), gate)
    decide_or_card(_ssh(2), _Respond(), gate)
    card = _card()
    [judged] = [c for c in escalations.to_judge() if c["id"] == card["id"]]
    for k in ("rows", "rows_omitted", "rows_since", "dedup_of"):
        assert judged[k] == card[k]
    assert judged["rows"][0]["source"] == "203.0.113.2" and judged["dedup_of"]["address"] == "203.0.113.1"


def test_to_judge_gives_none_on_a_card_of_before():
    dq.record_undecided(_ssh(9), "ceiling", "x")
    line = {k: v for k, v in _card().items() if k not in ("rows", "rows_omitted", "rows_since", "dedup_of")}
    escalations._STORE.write_text(json.dumps(line) + "\n")
    [judged] = escalations.to_judge()
    assert [judged[k] for k in ("rows", "rows_omitted", "rows_since", "dedup_of")] == [None] * 4


def test_a_badly_formed_carried_login_is_read_from_the_row():
    assert card_rows.view({"SourceIP": "203.0.113.1"}, {"login": "maybe", "logins": []}, "dedup")["login"] == \
        "not_checked"
    assert card_rows.attempts_of({"FailedAttempts": True}) is None
    assert card_rows.attempts_of({"FailedAttempts": "12"}) == 12
    assert card_rows.attempts_of({"FailedAttempts": -1}) is None
