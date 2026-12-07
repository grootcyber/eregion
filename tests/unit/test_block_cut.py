"""ISO6b (#1824): the sessions of a blocked address, cut only when the watch saw it log in.

A block is a deny rule: it stops the new connections, never a session already open (L7). The
maintainer's decision of 07/12 (Q1, option 3): `ss -K` on the VM, that address alone, only when the
correlation (COR1) marked the brute force's row with a login from it; else the card and the feed say
« new connections only; a session already open is not cut. Isolating the VM cuts it. ». The cut runs in
the block's mode: with the autonomous block (`execute_action`), at the approval of a card that announced
it (the queue, FS1), on the proof the watch holds in memory — a card of the store is never trusted.
Checked as L7's drain: sessions left, a cut refused or unsupported, a proof lost — the block in place,
not verified, said.

On the in-memory Azure (tests/unit/fake_azure.py): no cloud call, no model call; a throwaway HOME
(tests/unit/conftest.py); addresses from the documentation ranges (RFC 5737, RFC 3849). Mutants
M2520–M2524 (scripts/mutants/ISO6b.py) are measured here.
"""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from azure.core.exceptions import HttpResponseError

from glorfindel import block_cut, escalations
from glorfindel.correlation import COMPROMISED
from glorfindel.providers.azure import own_run_command as orc
from glorfindel.providers.azure import run_command
from glorfindel.providers.azure.block_drain import address_filter, cut_script
from glorfindel.response.state import _load_block_entries

from .fake_azure import _Done, _error
from .test_action_queue_watch import WEB, _ask, _receipt, make_world

IP = "203.0.113.7"
OTHER = "198.51.100.9"
LOGINS = [{"account": "admin", "method": "password", "at": "2026-12-07T10:00:00+00:00"}]


@pytest.fixture(autouse=True)
def _clean():
    block_cut.forget()
    run_command._FOLLOWED.clear()
    yield
    block_cut.forget()
    run_command._FOLLOWED.clear()


@pytest.fixture
def world(tmp_path, monkeypatch):
    return make_world(tmp_path, monkeypatch)


def _signal(ip=IP, *, seen=True, unreadable=False, row_ip=None) -> dict:
    row = {"SourceIP": row_ip or ip, "FailedAttempts": 40, "Computer": "web", "ProcessName": "sshd"}
    if seen:
        row.update(Correlation=COMPROMISED, SuccessfulLogins=list(LOGINS))
    elif unreadable:
        row["LoginCheck"] = {"status": "unchecked", "why": "workspace unreachable"}
    return {"signal_id": "watch-rule-ssh", "resource_id": WEB, "resource_type": "vm", "ttp": "T1110",
            "severity": "high", "event": "detection", "context": {"rule_name": "ssh brute force"},
            "raw_signal": {"first_result_row": row}}


def _scripts(world, monkeypatch, message: str | None = None) -> list[list[str]]:
    """The Run Commands' scripts, as asked; `message`: what the guest says instead of the fake's."""
    vms = world["fake"].compute.virtual_machines
    real = vms.begin_run_command
    seen: list[list[str]] = []

    def spy(rg, name, command):
        seen.append(list(command.script))
        poller = real(rg, name, command)
        if message is None:
            return poller
        return _Done(SimpleNamespace(value=[SimpleNamespace(message=message)]))

    monkeypatch.setattr(vms, "begin_run_command", spy)
    return seen


def _blocked(world, ip=IP) -> dict:
    out = world["conn"].block_suspicious_ip(ip, WEB, "vm", False, 22)
    assert out["status"] == "blocked", out
    return out


def _refuse_run_command(world):
    def chaos(op, phase, write):
        if op == "vm.run_command" and phase == "before":
            raise _error(HttpResponseError, 403, "(AuthorizationFailed) The client does not have authorization "
                         "to perform action 'Microsoft.Compute/virtualMachines/runCommand/action'.")
    world["fake"].chaos = chaos


# ── the proof: what the watch already holds ─────────────────────────────────────────────────

def test_the_proof_is_the_correlations_mark_on_the_row_of_that_address():
    assert block_cut.proof(_signal(), IP) == {"status": "seen", "logins": LOGINS}
    assert block_cut.proof(_signal(row_ip=f"::ffff:{IP}"), IP)["status"] == "seen"
    assert block_cut.proof(_signal(seen=False), IP) == {"status": "not_seen"}
    assert block_cut.proof(_signal(seen=False, unreadable=True), IP) == {
        "status": "unreadable", "why": "workspace unreachable"}


def test_a_login_seen_from_another_address_is_no_proof_for_this_one():
    assert block_cut.proof(_signal(row_ip=OTHER), IP) == {"status": "not_seen"}
    assert block_cut.proof({"raw_signal": {}}, IP) == {"status": "not_seen"}
    assert block_cut.proof(_signal(), "") == {"status": "not_seen"}


# ── the filter: that address alone ──────────────────────────────────────────────────────────

def test_the_filter_names_the_address_alone_and_its_mapped_form():
    assert address_filter(IP) == f"'( dst {IP} or dst [::ffff:{IP}] )'"
    assert address_filter(f"::ffff:{IP}") == f"'( dst {IP} or dst [::ffff:{IP}] )'"
    assert address_filter("2001:db8::7") == "'( dst [2001:db8::7] )'"
    script = cut_script(IP)
    assert script[0].startswith("ss -K state established '( dst 203.0.113.7")
    assert all(IP in line for line in script) and "glorfindel-drain-remaining=" in script[1]


@pytest.mark.parametrize("bad", ["*", "0.0.0.0/0", "203.0.113.0/24", f"{IP}; reboot", "", "any"])
def test_nothing_but_one_hosts_address_reaches_the_shell(bad):
    with pytest.raises(ValueError):
        address_filter(bad)


# ── the cut on the VM: the connector ────────────────────────────────────────────────────────

def test_the_cut_runs_on_the_vm_for_that_address_and_is_noted_for_sid1(world, monkeypatch):
    scripts = _scripts(world, monkeypatch)
    _blocked(world)
    before = datetime.now(timezone.utc).timestamp()
    out = world["conn"].drain_blocked_ip(WEB, IP)
    assert out["status"] == "drained" and out["ip"] == IP
    [script] = scripts
    assert script == cut_script(IP) and all(OTHER not in line for line in script)
    [entry] = [e for e in _load_block_entries(WEB) if e["ip"] == IP]
    [at] = entry["drains_at"]
    assert before - 1 <= orc.epoch(at) <= datetime.now(timezone.utc).timestamp() + 1
    # SID1: the activity log's Run Command at that time is Glorfindel's cut, never a card.
    book = orc.read_book()
    rid = WEB.lower()
    assert book.times[rid] and rid not in book.isolated
    assert orc.attach({"Started": at, "CorrelationId": "c-cut"}, rid, book) is None
    assert run_command._FOLLOWED == {}, "a block's cut is never followed"


def test_without_a_cut_the_run_command_on_a_blocked_vm_stays_a_card():
    book = orc.read_book()
    now = datetime.now(timezone.utc).isoformat()
    assert orc.attach({"Started": now, "CorrelationId": "c-x"}, WEB.lower(), book) == "no_isolation"


def test_a_refused_run_command_is_said_and_the_block_stays(world):
    _blocked(world)
    _refuse_run_command(world)
    out = world["conn"].drain_blocked_ip(WEB, IP)
    assert out["status"] == "failed" and out["refused"] is True and "Session Drain" in out["error"]
    assert world["conn"].verify_block_ip(IP, WEB)["verified"] is True


def test_sessions_left_windows_and_a_cut_still_running_are_said(world, monkeypatch):
    _blocked(world)
    _scripts(world, monkeypatch, "Enable succeeded:\n[stdout]\nglorfindel-drain-remaining=2\n[stderr]\n")
    assert world["conn"].drain_blocked_ip(WEB, IP)["status"] == "partial"
    monkeypatch.undo()
    world["fake"].hold_run_commands = True
    out = world["conn"].drain_blocked_ip(WEB, IP)
    assert out["status"] == "pending" and run_command._FOLLOWED == {}
    world["fake"].end_run_commands()
    world["fake"].vms[next(iter(world["fake"].vms))]["os"] = "Windows"
    assert world["conn"].drain_blocked_ip(WEB, IP)["status"] == "unsupported"


# ── the autonomous block: the cut in its mode ───────────────────────────────────────────────

def _autonomous(world, signal):
    from glorfindel.agent import execute_action, verify_action
    from glorfindel.incidents import IncidentRegistry
    state = {"signal": signal, "action": "block_suspicious_ip", "dry_run": False, "escalation_reason": "",
             "outcome": None, "escalate": False}
    done = execute_action(state, connector=world["conn"], incidents=IncidentRegistry(path=world["tmp"] / "i.jsonl"))
    return done, verify_action(done, connector=world["conn"])


def test_the_autonomous_block_cuts_the_sessions_of_an_address_seen_to_log_in(world, monkeypatch):
    scripts = _scripts(world, monkeypatch)
    done, checked = _autonomous(world, _signal())
    cut = done["outcome"]["session_cut"]
    assert (cut["status"], cut["ip"], cut["logins"]) == ("drained", IP, LOGINS)
    assert scripts == [cut_script(IP)]
    assert checked["outcome"]["verified"] is True
    assert "were cut too" in block_cut.said_done("block_suspicious_ip", done["outcome"])


def test_an_address_never_seen_to_log_in_is_blocked_and_nothing_is_cut(world, monkeypatch):
    scripts = _scripts(world, monkeypatch)
    done, checked = _autonomous(world, _signal(seen=False))
    assert "session_cut" not in done["outcome"] and scripts == []
    assert checked["outcome"]["verified"] is True
    assert block_cut.said_done("block_suspicious_ip", done["outcome"]) == block_cut.NEW_ONLY.rstrip(".")


def test_a_login_check_unreadable_cuts_nothing_and_says_it(world, monkeypatch):
    scripts = _scripts(world, monkeypatch)
    done, checked = _autonomous(world, _signal(seen=False, unreadable=True))
    assert done["outcome"]["session_cut"]["proof"] == "unreadable" and scripts == []
    assert checked["outcome"]["verified"] is True
    said = block_cut.said_done("block_suspicious_ip", done["outcome"])
    assert said.startswith(block_cut.NEW_ONLY) and "could not be read" in said


def test_a_cut_refused_leaves_the_block_but_not_verified(world):
    _refuse_run_command(world)
    done, checked = _autonomous(world, _signal())
    assert done["outcome"]["status"] == "blocked"
    assert world["conn"].verify_block_ip(IP, WEB)["verified"] is True
    assert checked["outcome"]["verified"] is False and checked["escalate"] is True
    assert "Session Drain" in checked["escalation_reason"] and "isolate the VM" in checked["escalation_reason"]


def test_a_block_that_did_not_land_cuts_nothing():
    calls = []
    conn = SimpleNamespace(dry_run=False, drain_blocked_ip=lambda *a: calls.append(a))
    out = block_cut.after_block(conn, WEB, IP, {"status": "failed"}, {"status": "seen", "logins": []})
    assert out == {"status": "failed"} and calls == []


def test_a_dry_run_cuts_nothing_and_says_what_it_would_do():
    calls = []
    conn = SimpleNamespace(dry_run=True, drain_blocked_ip=lambda *a: calls.append(a))
    out = block_cut.after_block(conn, WEB, IP, {"status": "blocked", "ip": IP}, {"status": "seen", "logins": []})
    assert out["session_cut"]["status"] == "dry_run" and calls == []


# ── the card: announced, then run at its approval ───────────────────────────────────────────

def _held_card(signal) -> dict:
    from glorfindel.agent import escalate_to_human
    state = {"signal": signal, "action": "block_suspicious_ip", "mode_hold": True, "dry_run": False,
             "escalate": True, "escalation_reason": "human_only", "outcome": None, "reasoning": "",
             "confidence": 0.9, "suggested_steps": []}
    escalate_to_human(state)
    [card] = [e for e in escalations.pending() if e["action"] == "block_suspicious_ip"]
    return card


def test_a_card_announces_the_cut_and_its_approval_runs_it(world, monkeypatch):
    scripts = _scripts(world, monkeypatch)
    card = _held_card(_signal())
    assert any(s.startswith(block_cut.ANNOUNCED) and "admin at" in s for s in card["suggested_steps"])
    assert scripts == [], "proposed, never run before the approval"
    doc = _ask(world, "block_ip", card=card, ip=IP, scope="vm")
    world["q"].poll()
    r = _receipt(world, doc)
    assert r["state"] == "done" and r["verification"]["verified"] is True, r
    assert r["result"]["session_cut"]["status"] == "drained"
    assert scripts == [cut_script(IP)]


def test_a_card_without_a_login_seen_says_new_connections_only_and_cuts_nothing(world, monkeypatch):
    scripts = _scripts(world, monkeypatch)
    card = _held_card(_signal(seen=False))
    assert block_cut.NEW_ONLY in card["suggested_steps"]
    assert not any(s.startswith(block_cut.ANNOUNCED) for s in card["suggested_steps"])
    doc = _ask(world, "block_ip", card=card, ip=IP, scope="vm")
    world["q"].poll()
    r = _receipt(world, doc)
    assert r["state"] == "done" and r["verification"]["verified"] is True
    assert "session_cut" not in r["result"] and scripts == []


def test_a_proof_lost_with_the_watch_cuts_nothing_and_the_block_is_not_verified(world, monkeypatch):
    scripts = _scripts(world, monkeypatch)
    card = _held_card(_signal())
    block_cut.forget()                                # the watch restarted since the card
    doc = _ask(world, "block_ip", card=card, ip=IP, scope="vm")
    world["q"].poll()
    r = _receipt(world, doc)
    assert r["result"]["session_cut"] == {"status": "not_run", "proof": "lost", "ip": IP}
    assert r["verification"]["verified"] is False and "no longer held" in r["verification"]["error"]
    assert scripts == []
    assert world["conn"].verify_block_ip(IP, WEB)["verified"] is True, "the block stays"


def test_a_card_that_claims_a_cut_without_the_watchs_proof_is_never_trusted():
    """A card of the store says what it wants (SEC-B): only the note this watch took counts."""
    forged = {"id": "c-1", "suggested_steps": [f"{block_cut.ANNOUNCED} {IP} on the VM"]}
    assert block_cut.held(forged, WEB, IP) == {"status": "lost"}
    assert block_cut.held({"id": "c-2", "suggested_steps": []}, WEB, IP) == {"status": "not_seen"}


def test_the_proof_held_is_for_that_vm_and_that_address_only():
    seen = {"status": "seen", "logins": LOGINS}
    block_cut.note("c-1", WEB, IP, {"proof": seen})
    assert block_cut.held({"id": "c-1"}, WEB, IP) == seen
    assert block_cut.held({"id": "c-1"}, WEB, f"::ffff:{IP}") == seen
    assert block_cut.held({"id": "c-1"}, WEB, OTHER)["status"] == "not_seen"
    assert block_cut.held({"id": "c-1"}, WEB.replace("web", "db"), IP)["status"] == "not_seen"
    block_cut.note("c-2", WEB, IP, {"proof": {"status": "not_seen"}})
    assert block_cut.held({"id": "c-2"}, WEB, IP)["status"] == "not_seen"
