"""ISO12 (#1686, R-B18): a merged entry's perimeter pair judged by its precedence, as the perimeter block alone is
(docs/design/registre-isolation.md §4, docs/design/reaffirmation.md, docs/azure.md). On the invariant machine's fake
Azure (hermetic, no call to Azure).

A `block` and a `block --scope subnet` of one IP share one entry (RB1): the VM's own placements, and the perimeter
pair on the subnet's NSG. The check read that pair by its content alone, never by its precedence — the perimeter
block alone reads both. A customer's allow before the pair on the subnet's NSG reopened the subnet's other VMs; the
check said `True` (the VM held by its own rules, which it is), nothing else, and the reassertion saw nothing. The
pair's precedence is now read on the same listing (one reading for both paths), said apart from the VM's verdict
(`perimeter_bypassed`, `perimeter_precedence_unknown`), and the bypass card says it; nothing is written.
"""
from __future__ import annotations

import pytest

from .fake_azure import ATTACKER, key
from .test_invariant_regressions import _NSG, DB, WEB1, Script, _net
from .test_invariants import _CURRENT, IsolationMachine, invariant_env
from .test_reassert_gone import _cards, _pass

_SUBNET_NSG = key(_NSG.format(rg="rg-net", name="nsg-subnet"))
_ALLOW = "allow-ssh-101"
_VERDICT_KEYS = {"verified", "method", "nics_covered", "blocked_nics", "rules_seen", "rules_gone"}


@pytest.fixture
def machine(monkeypatch):
    """The machine's world, built for one test (as `test_reassert_gone.py`'s), torn down after it."""
    invariant_env(monkeypatch)
    made = []

    def make(net, mode="human_only"):
        m = IsolationMachine()
        made.append(m)
        m.build(net)
        _CURRENT.mode = mode
        return m
    yield make
    for m in made:
        m.teardown()


def _world():
    """Db--01's two NICs each behind an NSG of their own (its own block lies there), web of rg-app1 on the same
    subnet behind the subnet's NSG alone (the perimeter pair is what cuts it off)."""
    return _net(subnet_nsg=[], db_nic_0={"own": "dedicated"}, db_nic_1={"own": "dedicated"})


def _merged(m):
    m.block(data=Script(DB, DB, None, 22))
    m.block_perimeter(data=Script(DB, DB, None, False))
    from glorfindel import actions
    (entry,) = actions._load_block_entries(DB)
    assert entry["scoped"] is False and entry["placements"], "the world: one merged entry"


def _allow_before_the_pair(m):
    """The customer's allow on 22, priority 101, on the subnet's NSG: before the pair (200 and up)."""
    m.customer_adds_rule(data=Script(_SUBNET_NSG, "allow-ssh", 101))


def _reached(m, vm: str) -> bool:
    """The attacker reaches the VM on 22, as the fake Azure evaluates its NSGs now (the test's reading)."""
    return bool(m._attacker_flows(vm, 22))


def _bypass_cards(vm: str) -> list[dict]:
    return _cards(vm, escalation_type="bypassed")


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_an_allow_before_a_merged_perimeter_pair_is_said_apart_and_carded(machine, mode):
    """R-B18, rebuilt: the merged entry, then the customer's allow before the pair. The subnet's other VM is
    reached, Db--01 is not. Before ISO12: `True`, nothing about the perimeter, the pass silent. Now: the VM's
    verdict stays `True` (held by its own rules), the perimeter bypassed said apart with the allow named, one
    bypass card that says the perimeter and the VM each where it stands, nothing written, said once; the allow
    removed, the card closes."""
    m = machine(_world(), mode)
    _merged(m)
    assert not _reached(m, WEB1) and not _reached(m, DB)
    _allow_before_the_pair(m)
    assert _reached(m, WEB1) and not _reached(m, DB), "the world: the subnet reopened, the VM held by its own rules"
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is True, check
    (found,) = check.get("perimeter_bypassed") or [None]
    assert found and found["rule"] == _ALLOW and found["nsg"] == "rg-net/nsg-subnet", check
    assert check.get("perimeter_nsg") == "nsg-subnet", check
    report, writes = _pass(m)
    assert not writes, writes
    (card,) = _bypass_cards(DB)
    reason = card["reason"]
    assert "The perimeter block of" in reason and "on nsg-subnet is bypassed" in reason, reason
    assert f"'{_ALLOW}'" in reason and "the other VMs of the subnet are reached" in reason, reason
    assert "Db--01 itself stays blocked by its own rules" in reason, reason
    assert f"The block of {ATTACKER} on Db--01 is bypassed" not in reason, "never the VM's own block said bypassed"
    assert [r["outcome"] for r in report] == ["bypassed"], report
    report, writes = _pass(m)
    assert not report and not writes and len(_bypass_cards(DB)) == 1, "said once while it lasts"
    m._customer_removes_rule(Script(_SUBNET_NSG, _ALLOW))
    assert not _reached(m, WEB1)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert set(check) == _VERDICT_KEYS, check
    _, writes = _pass(m)
    assert not _bypass_cards(DB) and not writes, "held again: the card closes, nothing written"


def test_a_merged_entry_without_an_allow_reads_as_before_byte_for_byte(machine, monkeypatch):
    """The witness: no allow before the pair — the check is the one before ISO12, key for key and value for value
    (its precedence reading taken out gives the same verdict), and the pass says nothing."""
    m = machine(_world())
    _merged(m)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert set(check) == _VERDICT_KEYS and check["verified"] is True, check
    monkeypatch.setattr(type(m.connector), "_pair_precedence_said", lambda self, *a, **k: {}, raising=False)
    assert m.connector.verify_block_ip(ATTACKER, DB) == check
    report, writes = _pass(m)
    assert not report and not writes and not _bypass_cards(DB)


def test_the_perimeter_block_alone_is_judged_as_before(machine):
    """The witness: the perimeter block alone, the same allow before its pair — `False`, bypassed, the allow named
    (`shadowed_by`), as before ISO12; never the merged entry's keys."""
    m = machine(_world())
    m.block_perimeter(data=Script(DB, DB, None, False))
    _allow_before_the_pair(m)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is False and [f["rule"] for f in check["shadowed_by"]] == [_ALLOW], check
    assert not any(k.startswith("perimeter_") for k in check), check
    _pass(m)
    (card,) = _bypass_cards(DB)
    assert f"The block of {ATTACKER} on Db--01 is bypassed" in card["reason"], card["reason"]


def test_a_merged_pairs_precedence_unread_is_said_unknown_never_held(machine, monkeypatch):
    """Its pair whole, but its precedence not established (its order unread on the listing): never read as holding
    — `perimeter_precedence_unknown`, its NSG named —, the VM's verdict its own, nothing written."""
    m = machine(_world())
    _merged(m)
    real = type(m.connector)._shadowed_deny

    def unread(self, cache, nsg_rg, nsg_name, rule_name, **scope):
        if nsg_name.lower() == "nsg-subnet":
            return None
        return real(self, cache, nsg_rg, nsg_name, rule_name, **scope)
    monkeypatch.setattr(type(m.connector), "_shadowed_deny", unread)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is True, check
    assert check.get("perimeter_precedence_unknown") == ["rg-net/nsg-subnet"], check
    assert "perimeter_bypassed" not in check, check
    _, writes = _pass(m)
    assert not writes and not _bypass_cards(DB)
