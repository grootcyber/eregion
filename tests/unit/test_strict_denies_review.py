"""ISO5's review (#1534, PR #1548): the strict reading of our denies, to its last paths.

- A block's check without local state kept the first pair present by name, the one its strict reading had just
  judged altered — narrowed to some source ports, a side made a group —, and said it verified (Codex, 1).
- `0.0.0.0/0` was « any peer » on a dual-stack NIC: an outbound deny of the fallback narrowed to it let IPv6
  through, said isolated (Codex, 2). « Any » is `*` or `any`, or the prefix of every address of a family only
  when each of the NIC's addresses is of it; a perimeter block's universal side, `*` or `any`.
- The perimeter alone, and the check without state, read their precedence on a second listing — the number of a
  deny narrowed since the first said it whole. One listing now, content and precedence.
- The perimeter alone, in the world: narrowed, said not held, put back (Opus, 3).
- The test's own readings: the union of a rule's source port ranges, never the probes' two ports; a probe from
  each side of every range a rule names; groups by ip-configuration, in the flow's VNet; I4 resolves a group's
  members to the NIC the rule is named for.

On the in-memory Azure (tests/unit/fake_azure.py): no cloud call, no model call.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from glorfindel import readiness
from glorfindel.actions import AzureConnector
from glorfindel.config import AutonomyConfig
from glorfindel.providers.azure.nsg import _deny_blocks, _deny_isolates
from glorfindel.reassert import reassert_active
from glorfindel.response.state import _clear_block_state

from .fake_azure import ATTACKER, SUB, FakeAzure, key, open_flows, vm_id
from .invariant_hold import refuses
from .test_invariants import IsolationMachine, _nic_marks, _rule

WEB = vm_id("rg-app1", "web")
G_A = f"{SUB}/resourceGroups/rg-app1/providers/Microsoft.Network/applicationSecurityGroups/asg-a"
G_B = f"{SUB}/resourceGroups/rg-app1/providers/Microsoft.Network/applicationSecurityGroups/asg-b"
_ACT = AutonomyConfig(default="non_disruptive")
_ALLOW_IN = _rule("allow-in", 4000, dict(access="Allow", direction="Inbound", source_address_prefix="*",
                                          destination_address_prefix="*", destination_port_range="*"))


def _world(monkeypatch, ips=("10.0.0.4",), on_subnet=False):
    """web, its NIC on nsg-web (or bare behind nsg-subnet, `on_subnet`), the customer's allow of everything
    inbound at 4000 on that NSG; isolation by rules."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    s_nsg = f.add_nsg("rg-net", "nsg-subnet", [_ALLOW_IN]) if on_subnet else None
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", s_nsg)
    nsg = None if on_subnet else f.add_nsg("rg-app1", "nsg-web", [_ALLOW_IN])
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": list(ips), "subnet": subnet, "nsg": nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c.drain_connections = lambda rid: {"status": "unsupported"}
    readiness.record_assessment(readiness._verdict("web", []), WEB)
    return f, c, s_nsg or nsg


def _flows(f: FakeAzure, probes=None) -> frozenset:
    world = {"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}
    return open_flows(world, WEB, probes) if probes else open_flows(world, WEB)


def _ours(f: FakeAzure, nsg: str, prefix: str) -> dict:
    return {n: r for n, r in f.nsgs[key(nsg)]["rules"].items() if n.startswith(prefix)}


def _listings(f: FakeAzure) -> list:
    """Each listing of an NSG's rules the connector asks for, from now on."""
    calls: list = []
    f.chaos = lambda op, phase, write: calls.append(op) if (op, phase) == ("rule.list", "before") else None
    return calls


# ── a block's check without local state (Codex, 1) ───────────────────────────────────────────────

@pytest.mark.parametrize("how", ["sport", "group"])
def test_a_block_without_state_never_keeps_a_pair_its_content_says_altered(monkeypatch, how):
    """The block's entry lost, both names still there, its inbound deny narrowed to 1024-65535 or its attacker's
    side made a group: the attacker gets in (from 443). The check without state kept the first pair present, read
    its precedence (the customer's allow comes after it) and said `True`. Now: not covered. Red under M9360."""
    f, c, nsg = _world(monkeypatch)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="vm")["status"] == "blocked"
    _clear_block_state(WEB, ATTACKER)
    assert c.verify_block_ip(ATTACKER, WEB)["verified"] is True
    (inbound,) = [r for n, r in _ours(f, nsg, "glorfindel-block-").items() if not n.endswith("-out")]
    if how == "sport":
        inbound["source_port_range"] = "1024-65535"
    else:
        inbound["source_address_prefix"] = None
        inbound["source_application_security_groups"] = [SimpleNamespace(id=G_A)]
    assert any(fl[3] == ATTACKER and fl[2] == "in" for fl in _flows(f))
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is False and check.get("uncovered_nics") == ["web-nic"], check


def test_a_block_without_state_whose_rules_cant_be_read_is_unknown_never_uncovered(monkeypatch):
    """Its NSG's listing refused (403): nothing proves the pair either way — `None`, never « not covered ». Red
    under M9361."""
    f, c, nsg = _world(monkeypatch)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="vm")["status"] == "blocked"
    _clear_block_state(WEB, ATTACKER)
    real = c._list_rules
    c._list_rules = lambda cache, rg, name: None if name == "nsg-web" else real(cache, rg, name)
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is None and check.get("unreadable_nics") == ["web-nic"], check


def test_a_block_without_state_reads_its_precedence_on_the_listing_its_pair_was_read_from(monkeypatch):
    """One listing of nsg-web: the pair's content and its precedence (a second one gave the number of a deny the
    first had read whole). Red under M9362."""
    f, c, nsg = _world(monkeypatch)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="vm")["status"] == "blocked"
    _clear_block_state(WEB, ATTACKER)
    calls = _listings(f)
    assert c.verify_block_ip(ATTACKER, WEB)["verified"] is True
    assert calls == ["rule.list"], calls


# ── the perimeter alone, in the world (Opus, 3; Codex, minor 2; the double reading) ─────────────────

@pytest.mark.parametrize("which", ["in", "out"])
def test_a_perimeter_block_narrowed_is_never_said_held_and_is_put_back(monkeypatch, which):
    """web blocked on its subnet (`scope="subnet"`, the pair from `*` to `*` on nsg-subnet): one of its denies
    narrowed to 1024-65535, the attacker gets through from 443 that way. Said not held, put back whole."""
    f, c, nsg = _world(monkeypatch, on_subnet=True)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="subnet")["status"] == "blocked"
    assert c.verify_block_ip(ATTACKER, WEB)["verified"] is True
    assert not [fl for fl in _flows(f) if fl[3] == ATTACKER]
    (rule,) = [r for n, r in _ours(f, nsg, "glorfindel-block-").items() if n.endswith("-out") == (which == "out")]
    rule["source_port_range"] = "1024-65535"
    assert any(fl[3] == ATTACKER and fl[2] == which for fl in _flows(f))
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is False and rule["name"] in check.get("missing_rules", []), check
    reassert_active(c, _ACT)
    assert f.nsgs[key(nsg)]["rules"][rule["name"].lower()]["source_port_range"] == "*"
    assert c.verify_block_ip(ATTACKER, WEB)["verified"] is True
    assert not [fl for fl in _flows(f) if fl[3] == ATTACKER]


def test_a_perimeter_block_reads_its_precedence_on_the_listing_its_pair_was_read_from(monkeypatch):
    """The perimeter alone listed nsg-subnet twice — the pair, then its precedence: a deny narrowed between the
    two kept its number and read whole. Once now. Red under M9363."""
    f, c, nsg = _world(monkeypatch, on_subnet=True)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="subnet")["status"] == "blocked"
    calls = _listings(f)
    assert c.verify_block_ip(ATTACKER, WEB)["verified"] is True
    assert calls == ["rule.list"], calls


# ── « any peer » on a dual-stack NIC (Codex, 2) ──────────────────────────────────────────────────

def test_0_0_0_0_slash_0_is_any_peer_only_for_a_nic_of_ipv4_alone():
    """« Any peer » of our isolation deny: `*` or `any`; `0.0.0.0/0` when each of the NIC's addresses is IPv4,
    `::/0` when each is IPv6 — never for a dual-stack NIC. Red under M9364."""
    out = dict(direction="Outbound", source_address_prefix=None, destination_address_prefix="0.0.0.0/0",
               access="Deny", protocol="*", source_port_range="*", destination_port_range="*")
    v4 = SimpleNamespace(**out, source_address_prefixes=["10.0.0.4"])
    dual = SimpleNamespace(**out, source_address_prefixes=["10.0.0.4", "fd00::4"])
    v6 = SimpleNamespace(**{**out, "destination_address_prefix": "::/0"}, source_address_prefixes=["fd00::4"])
    assert _deny_isolates(v4, "outbound", ["10.0.0.4"])
    assert not _deny_isolates(dual, "outbound", ["10.0.0.4", "fd00::4"])
    assert _deny_isolates(v6, "outbound", ["fd00::4"])
    assert _deny_isolates(SimpleNamespace(**{**vars(dual), "destination_address_prefix": "*"}), "outbound",
                          ["10.0.0.4", "fd00::4"])


def test_a_perimeter_blocks_universal_side_is_star_never_one_family():
    """A perimeter block holds every NIC of its subnet, of either family: its side `*` or `any`, never
    `0.0.0.0/0` alone. Red under M9365."""
    rule = SimpleNamespace(direction="Inbound", access="Deny", protocol="*", source_port_range="*",
                           destination_port_range="*", source_address_prefix=ATTACKER,
                           destination_address_prefix="0.0.0.0/0")
    assert not _deny_blocks(rule, "inbound", ATTACKER, None)
    assert _deny_blocks(SimpleNamespace(**{**vars(rule), "destination_address_prefix": "*"}), "inbound", ATTACKER,
                        None)


def test_a_dual_stack_isolation_narrowed_to_0_0_0_0_slash_0_is_not_said_held(monkeypatch):
    """The fallback on a dual-stack NIC: its outbound deny narrowed to `0.0.0.0/0`. A new connection to an IPv6
    peer goes out; the check said isolated. Now not."""
    f, c, nsg = _world(monkeypatch, ips=("10.0.0.4", "fd00::4"))
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert c.verify_isolation(WEB)["verified"] is True
    (out,) = [r for n, r in _ours(f, nsg, "glorfindel-iso").items() if n.endswith("-out")]
    out["destination_address_prefix"], out["destination_address_prefixes"] = "0.0.0.0/0", None
    assert ("web-nic", "fd00::4", "out", "2001:db8::7", 443) in _flows(f, (("out", "2001:db8::7", 443),))
    assert c.verify_isolation(WEB)["verified"] is False


# ── the test's own readings: source ports, groups, I4 ─────────────────────────────────────────────

def test_the_oracle_reads_the_union_of_a_rules_source_port_ranges():
    """`refuses` (the hold, in the test's world): 443 and 50000 alone refuse no more than those two — the probes'
    two usual ports both blocked, a third passes; two ranges that join refuse every port. The product stays
    prudent on the second (it wants `*`: a put-back more, never a false « held »). Red under M9367."""
    base = dict(access="Deny", direction="Inbound", protocol="*", destination_port_range="*",
                source_address_prefix=ATTACKER, destination_address_prefix="10.0.0.4", source_port_range=None)
    two = {**base, "source_port_ranges": ["443", "50000"]}
    joined = {**base, "source_port_ranges": ["0-1023", "1024-65535"]}
    assert not refuses(two, "inbound", ATTACKER, ["10.0.0.4"])
    assert not refuses({**base, "source_port_range": "0-1023"}, "inbound", ATTACKER, ["10.0.0.4"])  # no gap, short
    assert refuses(joined, "inbound", ATTACKER, ["10.0.0.4"])
    assert not _deny_blocks(SimpleNamespace(**joined), "inbound", ATTACKER, ["10.0.0.4"])


def test_a_probe_goes_from_each_side_of_every_source_port_range_a_rule_names(monkeypatch):
    """Our inbound block narrowed to the source ports 443 and 50000 — the probes' two usual ports: the attacker
    gets in from 444 all the same, and the world's flows say it. Red under M9368."""
    f, c, nsg = _world(monkeypatch)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="vm")["status"] == "blocked"
    (inbound,) = [r for n, r in _ours(f, nsg, "glorfindel-block-").items() if not n.endswith("-out")]
    inbound["source_port_range"], inbound["source_port_ranges"] = None, ["443", "50000"]
    assert ("web-nic", "10.0.0.4", "in", ATTACKER, 22) in _flows(f, (("in", ATTACKER, 22),))
    assert c.verify_block_ip(ATTACKER, WEB)["verified"] is False


def test_a_group_holds_its_own_ip_configurations_in_the_flows_vnet(monkeypatch):
    """Groups by ip-configuration (`asgs` as {ip: [ids]}): web's primary address in asg-a, its secondary in none —
    a deny of asg-a cuts the first, not the second. And an address reused in another VNet, in asg-a there, lends
    web's none."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    deny = _rule("deny-a", 200, dict(access="Deny", direction="Inbound", source_address_prefix="*",
                                     destination_address_prefix=None, destination_port_range="*",
                                     destination_application_security_groups=[SimpleNamespace(id=G_A)]))
    nsg = f.add_nsg("rg-app1", "nsg-web", [deny, _ALLOW_IN])
    hub = f.add_subnet("rg-net", "vnet-hub", "app", None)
    other = f.add_subnet("rg-far", "vnet-far", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4", "10.0.0.5"], "subnet": hub,
                                 "nsg": nsg, "asgs": {"10.0.0.4": [G_A]}}])
    f.add_vm("rg-far", "far", [{"rg": "rg-far", "name": "far-nic", "ips": ["10.0.0.5"], "subnet": other,
                                "nsg": None, "asgs": [G_A]}])
    probe = (("in", ATTACKER, 22),)
    assert {fl[1] for fl in _flows(f, probe)} == {"10.0.0.5"}
    view = f.network.network_interfaces.get("rg-app1", "web-nic")
    assert [[g.id for g in ipc.application_security_groups] for ipc in view.ip_configurations] == [[G_A], []]


def test_i4_admits_a_group_of_the_nic_the_rule_is_named_for_never_of_another(monkeypatch):
    """I4 (`_scoped`) on a shared NSG: a deny of ours whose side someone made a group is scoped when the group's
    members are the NIC the rule is named for (by its mark), or none; never when it holds another NIC — that NIC
    is cut off. A prefix of every address is not scoped either. Red under M9369."""
    f = FakeAzure()
    hub = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": hub,
                                 "nsg": None, "asgs": [G_A]}])
    f.add_vm("rg-app1", "db", [{"rg": "rg-app1", "name": "db-nic", "ips": ["10.0.0.6"], "subnet": hub,
                                "nsg": None, "asgs": [G_B]}])
    mark = _nic_marks(f.vms[key(WEB)]["nics"][0])[0]
    m = SimpleNamespace(fake=f)

    def rule(**side):
        return {"name": f"glorfindel-iso-web-web-nic-{mark}", "direction": "Inbound", **side}
    assert IsolationMachine._scoped(m, rule(destination_address_prefixes=["10.0.0.4"]))
    assert not IsolationMachine._scoped(m, rule(destination_address_prefix="0.0.0.0/0"))
    assert IsolationMachine._scoped(m, rule(destination_application_security_groups=[SimpleNamespace(id=G_A)]))
    assert not IsolationMachine._scoped(m, rule(destination_application_security_groups=[SimpleNamespace(id=G_B)]))
