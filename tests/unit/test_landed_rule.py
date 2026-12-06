"""A deny of ours written under a 429 after the write (PRB2, #1804): the write lands on the NSG and
raises. Counted only once answered, the first such write of a NIC left nothing naming the rule — no
isolation state at all, no block entry —, found again only by its name at an operator's release,
unblock or reset; a block of the Internet without an entry never expired. Now the write that raised
is read (landed.py, the same family as PRB1): read there — or unreadable —, the state names it.

Measured on the in-memory Azure of the invariant machine (fake_azure.py), the fault the machine draws:
`(k, "after-429")`, the k-th write landing then raising.
"""
from __future__ import annotations

import pytest

from glorfindel import actions

from .fake_azure import ATTACKER
from .test_invariant_regressions import DB, WEB1, _net, _nic
from .test_invariants import IsolationMachine, invariant_env

# A NIC with its own NSG, a subnet NSG shared with another VM, a VM of two NICs (the second NIC's
# first write is the third of the operation).
NETS = {
    "dedicated": (lambda: _net(web_nic={"own": "dedicated"}), WEB1, [("rg-app1", "web-nic")], 1),
    "subnet": (lambda: _net(subnet_nsg=[]), WEB1, [("rg-app1", "web-nic")], 1),
    "multi": (lambda: _net(subnet_nsg=[]), DB, [("rg-app1", "db-nic-0"), ("rg-app1", "db-nic-1")], 3),
}


@pytest.fixture
def world(monkeypatch):
    made = []

    def build(net):
        invariant_env(monkeypatch)
        m = IsolationMachine()
        m.build(net)
        made.append(m)
        return m

    yield build
    for m in made:
        m.teardown()


def _iso_named(vm: str) -> set[str]:
    state = actions._load_isolation_state(vm) or {}
    return {n for p in state.get("placements") or [] if p.get("kind") != "quarantine"
            for n in (*(p.get("applied") or []), p.get("rule_in"), p.get("rule_out")) if n}


def _block_named(vm: str) -> set[str]:
    """A block's placement names its pair by `rule`: `<rule>` inbound, `<rule>-out` outbound (unblock.py)."""
    return {n for e in actions._load_block_entries(vm) for p in e.get("placements") or [] if p.get("rule")
            for n in (p["rule"], f'{p["rule"]}-out')}


def _left(m, nics, prefix) -> set[str]:
    return {r.split("/", 1)[1] for r in m._named_leftovers([_nic(*n) for n in nics], prefix)}


def _isolate_under(m, vm, k):
    return m._run((k, "after-429"), lambda: m.connector.isolate_vm(vm))


def _block_under(m, vm, k):
    return m._run((k, "after-429"), lambda: m.connector.block_suspicious_ip(ATTACKER, vm, scope="vm",
                                                                            threat_port=22))


@pytest.mark.parametrize("net", sorted(NETS))
def test_an_isolation_rule_landed_under_a_429_is_named_by_a_partial_state(world, net):
    """The write lands and raises: the isolation is partial, its state names the rule on the NSG."""
    build, vm, nics, k = NETS[net]
    m = world(build())
    _, err = _isolate_under(m, vm, k)
    left = _left(m, nics, "glorfindel-iso")
    assert err is not None and left, "the fault must land a rule and raise"
    assert isinstance(err, actions.PartialActionError), type(err).__name__
    state = actions._load_isolation_state(vm)
    assert state and state.get("partial"), state
    assert left <= _iso_named(vm), (left, _iso_named(vm))


@pytest.mark.parametrize("net", sorted(NETS))
@pytest.mark.parametrize("k", [1, 2, 3, 4])
def test_every_isolation_rule_left_under_a_429_is_named(world, net, k):
    """Whatever write the 429 follows, no rule of ours stays on an NSG unnamed by the state."""
    build, vm, nics, _ = NETS[net]
    m = world(build())
    _isolate_under(m, vm, k)
    assert _left(m, nics, "glorfindel-iso") <= _iso_named(vm)


@pytest.mark.parametrize("net", sorted(NETS))
@pytest.mark.parametrize("exit_", ["release", "reset"])
def test_the_landed_isolation_rule_goes_at_each_exit(world, net, exit_):
    """Named now, found by its name before: the release and the reset take it away."""
    build, vm, nics, k = NETS[net]
    m = world(build())
    _isolate_under(m, vm, k)
    assert _left(m, nics, "glorfindel-iso")
    go = m.connector.release_isolation if exit_ == "release" else m.connector.sweep_vm_rules
    _, err = m._run(None, lambda: go(vm))
    assert err is None, err
    assert not _left(m, nics, "glorfindel-iso")


@pytest.mark.parametrize("net", sorted(NETS))
def test_a_block_rule_landed_under_a_429_is_named_by_a_partial_entry(world, net):
    """The write lands and raises: the block's entry is written partial, naming the rule — what its
    expiry and the console read."""
    build, vm, nics, k = NETS[net]
    m = world(build())
    _, err = _block_under(m, vm, k)
    left = _left(m, nics, "glorfindel-block")
    assert err is not None and left, "the fault must land a rule and raise"
    entries = actions._load_block_entries(vm)
    assert entries and all(e.get("partial") for e in entries), entries
    assert left <= _block_named(vm), (left, _block_named(vm))


@pytest.mark.parametrize("net", sorted(NETS))
@pytest.mark.parametrize("k", [1, 2, 3, 4])
def test_every_block_rule_left_under_a_429_is_named(world, net, k):
    build, vm, nics, _ = NETS[net]
    m = world(build())
    _block_under(m, vm, k)
    assert _left(m, nics, "glorfindel-block") <= _block_named(vm)


@pytest.mark.parametrize("net", sorted(NETS))
@pytest.mark.parametrize("exit_", ["unblock", "reset"])
def test_the_landed_block_rule_goes_at_each_exit(world, net, exit_):
    build, vm, nics, k = NETS[net]
    m = world(build())
    _block_under(m, vm, k)
    assert _left(m, nics, "glorfindel-block")
    if exit_ == "unblock":
        _, err = m._run(None, lambda: m.connector.unblock_ip(ATTACKER, vm))
    else:
        _, err = m._run(None, lambda: m.connector.sweep_vm_rules(vm))
    assert err is None, err
    assert not _left(m, nics, "glorfindel-block")


@pytest.mark.parametrize("act", ["isolate", "block"])
def test_a_landed_rule_whose_read_fails_too_is_counted(world, monkeypatch, act):
    """The read after the raise fails as well ('unknown'): counted all the same — the safe side, a
    release deleting a rule that is not there changes nothing."""
    build, vm, nics, k = NETS["dedicated"]
    m = world(build())
    monkeypatch.setattr(m.connector, "_rule_state", lambda *a: "unknown")
    if act == "isolate":
        _isolate_under(m, vm, k)
        prefix, named = "glorfindel-iso", _iso_named(vm)
    else:
        _block_under(m, vm, k)
        prefix, named = "glorfindel-block", _block_named(vm)
    left = _left(m, nics, prefix)
    assert left and left <= named, (left, named)


@pytest.mark.parametrize("act", ["isolate", "block"])
def test_a_write_refused_before_it_lands_names_nothing(world, act):
    """A 429 before the write: nothing on the NSG, nothing named — as before, no state invented."""
    build, vm, nics, k = NETS["dedicated"]
    m = world(build())
    if act == "isolate":
        _, err = m._run((k, "before-429"), lambda: m.connector.isolate_vm(vm))
        assert err is not None and not _left(m, nics, "glorfindel-iso")
        assert actions._load_isolation_state(vm) is None
    else:
        _, err = m._run((k, "before-429"), lambda: m.connector.block_suspicious_ip(
            ATTACKER, vm, scope="vm", threat_port=22))
        assert err is not None and not _left(m, nics, "glorfindel-block")
        assert actions._load_block_entries(vm) == []


@pytest.mark.parametrize("act", ["isolate", "block"])
def test_a_rule_there_before_the_refused_write_leaves_the_held_state_as_it_was(world, act):
    """Held, then applied again and refused before its first write lands: the rule read there is the
    earlier hold's, not this write's. Not counted — the state stays whole, never turned partial (a
    partial isolation is not reasserted: L1V's sequence, #864, lost its card that way)."""
    build, vm, nics, k = NETS["dedicated"]
    m = world(build())
    if act == "isolate":
        _, err = m._run(None, lambda: m.connector.isolate_vm(vm))
        assert err is None and not (actions._load_isolation_state(vm) or {}).get("partial")
        _, err = m._run((k, "before-429"), lambda: m.connector.isolate_vm(vm))
        assert err is not None and not isinstance(err, actions.PartialActionError), err
        state = actions._load_isolation_state(vm)
        assert state and not state.get("partial"), state
        assert _left(m, nics, "glorfindel-iso") <= _iso_named(vm)
    else:
        _, err = m._run(None, lambda: m.connector.block_suspicious_ip(ATTACKER, vm, scope="vm", threat_port=22))
        assert err is None
        _, err = m._run((k, "before-429"), lambda: m.connector.block_suspicious_ip(
            ATTACKER, vm, scope="vm", threat_port=22))
        entries = actions._load_block_entries(vm)
        assert entries and not any(e.get("partial") for e in entries), (err, entries)
        assert _left(m, nics, "glorfindel-block") <= _block_named(vm)
