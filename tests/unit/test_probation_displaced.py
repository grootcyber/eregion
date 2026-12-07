"""INV6b (#1828; docs/design/levee-probation.md §7.3; Jonathan's decision of 07/12, Q12, A « say true »): the
probation's ports rule said `displaced` — a card of the VM changed its address, the rule stayed where it was
(LEV4 r2), never moved — on the in-memory Azure that evaluates like Azure (fake_azure.open_flows).

Three things said wrong of it, found by INV6 (#1672): its line still said « admin ports closed from the
Internet » (the console's lift card, `glorfindel list`, the bot, `glorfindel probation status`); a suspended
probation was not read; the card named neither the old address nor the VM that takes it. Nothing more placed
nor moved: every test counts the rule writes.
"""
from __future__ import annotations

import pytest

from glorfindel import probation, probation_displaced, probation_view

from .fake_azure import INTERNET, nsg_id
from .test_probation_ports import _add, _allow, _cards, _flows, _nic, _ours, _pass, _placed


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")


def _writes(f) -> int:
    return len([e for e in f.journal if e["op"] in ("rule.write", "rule.delete", "nsg.write", "nic.write")])


def _pending(vm) -> list[dict]:
    return [e for e in _cards(vm) if e.get("status") == "pending"]


def _moved_card():
    """An active probation whose card web-nic left 10.0.1.4 for 10.0.1.9: the rule stayed on 10.0.1.4."""
    f, c, vm, autonomy = _placed()
    assert {(INTERNET, 22), (INTERNET, 3389)}.isdisjoint(_flows(f, vm))
    _nic(f)["ips"] = ["10.0.1.9"]
    assert {(INTERNET, 22), (INTERNET, 3389)} <= _flows(f, vm)          # the rule protects nothing now
    return f, c, vm, autonomy


def _batch(f, ip="10.0.1.4") -> str:
    """batch, a new VM, takes `ip` behind nsg-web — the rule's NSG."""
    return f.add_vm("rg-app", "batch", [{"rg": "rg-app", "name": "batch-nic", "ips": [ip],
                                          "subnet": _nic(f)["subnet"], "nsg": nsg_id("rg-app", "nsg-web")}])


def _surfaces(vm) -> list[str]:
    """What a human reads of the probation: its line (`glorfindel list`, `glorfindel probation status`, the
    bot), the console's lift card (`view`)."""
    state = probation.load(vm)
    view = probation_view.view(vm) or {}
    return [probation.said(state), probation.ports_said(state), probation_view.line(vm), view.get("said", ""),
            view.get("ports", "")]


# ── 1. never « closed » once displaced ───────────────────────────────────────────────────────────────

def test_a_card_moved_is_never_said_closed_on_any_surface():
    f, c, vm, autonomy = _moved_card()
    assert all("admin ports closed" in s for s in _surfaces(vm))
    writes = _writes(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    for s in _surfaces(vm):
        assert "admin ports closed" not in s, s
        assert "ports not known closed: the rule stayed on the old address 10.0.1.4 (nsg-web@" in s, s
        assert "held by no VM alone" in s, s
    assert _writes(f) == writes


def test_a_rule_displaced_for_another_reason_is_not_said_closed_either():
    """A wide allow added before it: no card left an address — « no longer in its place », where it is."""
    f, c, vm, autonomy = _placed()
    _add(f, "rg-app", "nsg-web", _allow("rdp-early", 150, "Internet", 3389))
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    rule = probation.load(vm)["ports_rule"]
    assert "displaced" not in rule or rule["displaced"] == {}
    for s in _surfaces(vm):
        assert "admin ports closed" not in s and "ports not known closed: the rule is no longer in its place (nsg-web@" in s


def test_a_rule_back_in_its_place_is_said_closed_again_and_what_was_said_forgotten():
    f, c, vm, autonomy = _moved_card()
    _pass(c, autonomy)
    _nic(f)["ips"] = ["10.0.1.4"]
    assert _pass(c, autonomy) == []
    rule = probation.load(vm)["ports_rule"]
    assert not {"displaced_at", "displaced", "displaced_said"} & set(rule) and rule["verified_at"]
    assert "admin ports closed from the Internet (nsg-web@" in probation.ports_said(probation.load(vm))


# ── 3. the card names the old address and the VM that takes it ───────────────────────────────────────

def test_the_card_names_the_old_address_and_says_nobody_is_read_holding_it():
    f, c, vm, autonomy = _moved_card()
    _pass(c, autonomy)
    (card,) = _cards(vm)
    assert "web's card web-nic left 10.0.1.4: the rule stayed on that address, on nsg-web at" in card["reason"]
    assert "No VM is read holding 10.0.1.4 alone now" in card["reason"]
    assert "may be open from the Internet again" in card["reason"]
    assert not any("holding the old address" in s for s in card.get("suggested_steps") or [])
    (moved,) = probation.load(vm)["ports_rule"]["displaced"]["moved"]
    assert moved["old"] == ["10.0.1.4"] and moved["nic"] == "web-nic" and moved["taken_by"] == []


def test_the_vm_that_takes_the_old_address_is_named_on_a_card_once():
    """The card comes in general before another VM takes the address: read again each pass, a card again for
    that new fact — once; the line names it."""
    f, c, vm, autonomy = _moved_card()
    _pass(c, autonomy)
    writes = _writes(f)
    _batch(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    (card,) = _pending(vm)                                             # it replaces the first, never two
    assert "10.0.1.4 is now held by batch: behind nsg-web, the rule denies the Internet" in card["reason"]
    assert any("holding the old address" in s and "glorfindel probation end rg-app/web" in s
               for s in card["suggested_steps"])
    assert "held by batch" in probation.ports_said(probation.load(vm))
    assert _pass(c, autonomy) == [] and len(_pending(vm)) == 1          # said once, never a card a pass
    assert _writes(f) == writes and len(_ours(f)) == 1


def test_a_holder_that_cannot_be_read_is_said_not_known_never_nobody():
    f, c, vm, autonomy = _moved_card()

    def refused():
        raise RuntimeError("(AuthorizationFailed) networkInterfaces/read")
    c.private_ip_owners = refused
    _pass(c, autonomy)
    (card,) = _cards(vm)
    assert "Who holds 10.0.1.4 now is not known ((AuthorizationFailed) networkInterfaces/read)" in card["reason"]
    assert "No VM is read" not in card["reason"]
    assert "its holder not read" in probation.ports_said(probation.load(vm))
    del c.private_ip_owners
    _batch(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]   # read now: the new fact said
    assert "held by batch" in _pending(vm)[0]["reason"]


def test_the_vms_own_other_card_holding_the_address_is_never_named_as_another_vm():
    f, c, vm, autonomy = _placed(second=True)
    _nic(f)["ips"] = ["10.0.1.9"]
    _nic(f, "web-nic2")["ips"] = ["10.0.1.5", "10.0.1.4"]
    _pass(c, autonomy)
    moved = probation.load(vm)["ports_rule"]["displaced"]["moved"]
    assert [m["old"] for m in moved if m["nic"] == "web-nic"] == [["10.0.1.4"]]
    assert all(m["taken_by"] == [] for m in moved)


def test_a_card_unproven_gone_from_its_address_names_none():
    """A read of the card that fails proves nothing: no old address said — the generic sentence only."""
    f, c, vm, autonomy = _moved_card()

    def unread(*a):
        raise RuntimeError("(TooManyRequests) retry later")
    c.nic_left_addresses = unread
    _pass(c, autonomy)
    (card,) = _cards(vm)
    assert "no longer in its place" in card["reason"] and "left 10.0.1.4" not in card["reason"]
    assert "the rule is no longer in its place" in probation.ports_said(probation.load(vm))


# ── 2. a suspended probation read too, never written ─────────────────────────────────────────────────

def test_a_suspended_probation_whose_card_moved_is_said_never_written():
    f, c, vm, autonomy = _placed()
    probation.suspend(vm, "reisolated")
    _nic(f)["ips"] = ["10.0.1.9"]
    _batch(f)
    writes = _writes(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    (card,) = _cards(vm)
    assert "The probation is suspended, the VM in quarantine again: said now, before its next lift." in card["reason"]
    assert "10.0.1.4 is now held by batch" in card["reason"] and "may be open" not in card["reason"]
    state = probation.load(vm)
    assert state["status"] == "suspended" and state["ports_rule"]["displaced_at"]
    assert "the rule stayed on the old address 10.0.1.4" in probation.said(state)
    assert _pass(c, autonomy) == [] and len(_cards(vm)) == 1
    assert _writes(f) == writes


def test_a_suspended_probation_whose_rule_is_gone_is_never_put_back_nor_said():
    """Its next lift places the rule and reads it back (§6.5): nothing written, nothing said, the put-back
    counter untouched — the one put-back stays the active probation's."""
    from .test_probation_ports import _gone
    f, c, vm, autonomy = _placed()
    probation.suspend(vm, "reisolated")
    _gone(f)
    writes = _writes(f)
    assert _pass(c, autonomy) == [] and _ours(f) == {} and not _cards(vm)
    state = probation.load(vm)
    assert _writes(f) == writes and not state.get("ports_reasserted") and state["status"] == "suspended"


def test_an_active_probation_whose_vm_was_isolated_again_is_read_as_suspended(monkeypatch):
    from glorfindel.response import state as iso_state
    f, c, vm, autonomy = _placed()
    monkeypatch.setattr(iso_state, "_load_isolation_state",
                        lambda rid: {"isolated_at": "2999-01-01T00:00:00+00:00"})
    _nic(f)["ips"] = ["10.0.1.9"]
    writes = _writes(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert "The probation is suspended" in _cards(vm)[0]["reason"] and _writes(f) == writes


def test_a_pending_or_ending_probation_is_not_read():
    f, c, vm, autonomy = _moved_card()
    probation._write(vm, {**probation.load(vm), "status": "ending"})
    assert _pass(c, autonomy) == [] and not _cards(vm)


# ── the record read as data ─────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("record", [None, {}, {"moved": "x"}, {"moved": [1, {"old": "10.0.1.4"}, {"old": []}]}])
def test_a_record_of_another_form_is_read_as_none(record):
    assert probation_displaced.facts(record) == set() and probation_displaced.card_said("web", record) == ""
    assert probation_displaced.ports_said({"displaced": record}, "nsg@1") == \
        "ports not known closed: the rule is no longer in its place (nsg@1)"


def test_a_connector_without_the_declared_reads_says_no_address():
    class Bare:
        pass
    assert probation_displaced.read(Bare(), "/x/web", [{"nic_id": "/n/web-nic", "ips": ["10.0.1.4"]}]) == {}


def test_the_facts_are_one_per_old_address_and_per_holder():
    record = {"moved": [{"nic": "web-nic", "old": ["10.0.1.4"], "taken_by": [{"ip": "10.0.1.4", "vm": "Batch"}]}]}
    assert probation_displaced.facts(record) == {"old web-nic 10.0.1.4", "taken batch 10.0.1.4"}


def test_nothing_is_written_on_the_cloud_while_the_holder_is_read():
    """The fake's journal holds every write (rule, NSG, card): none while the holder is read and named."""
    f, c, vm, autonomy = _moved_card()
    _batch(f)
    ops = len(f.journal)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert f.journal[ops:] == [] and "held by batch" in _cards(vm)[0]["reason"]
