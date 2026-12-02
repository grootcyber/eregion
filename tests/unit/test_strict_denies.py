"""ISO5 (#1534, R-D17, R-D18): our denies read strictly — every source port, explicit addresses.

`_deny_isolates`, `_deny_blocks` and the signature of the quarantine's rules read only the destination
ports, and took an application security group, or a side with no prefix, as covering: what « may cover »
says for a customer's allow (a bypass said, the prudent side) was read as the proof of our own deny. A deny
of Glorfindel's — the fallback isolation, a block, the quarantine — narrowed by someone to some source ports,
or a side made a group, was said to hold, and the reassertion had nothing to put back. Now each is never
said held: the check says it, the reassertion puts it back. A customer's allow keeps its reading.

On the in-memory Azure (tests/unit/fake_azure.py: the probes go from `SOURCE_PORTS`, a group holds the
addresses of the ip-configurations that carry it): no cloud call, no model call.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from glorfindel import readiness
from glorfindel.actions import AzureConnector
from glorfindel.config import AutonomyConfig
from glorfindel.providers.azure.nsg import (
    _deny_blocks, _deny_isolates, _drops_all_of, _rule_signature, _shadowing_rules, _side_covers, _side_is_any,
)
from glorfindel.reassert import reassert_active

from .fake_azure import ATTACKER, AZURE_DNS, AZURE_IMDS, SUB, FakeAzure, key, open_flows, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")
ASG_WEB = f"{SUB}/resourceGroups/rg-app1/providers/Microsoft.Network/applicationSecurityGroups/asg-web"
ASG_NOBODY = f"{SUB}/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody"
_ACT = AutonomyConfig(default="non_disruptive")


def _deny(direction="Inbound", **over):
    base = dict(name="glorfindel-x", priority=200, access="Deny", direction=direction, protocol="*",
                source_address_prefix="*", destination_address_prefix="10.0.0.4",
                source_port_range="*", destination_port_range="*")
    return SimpleNamespace(**{**base, **over})


# ── the predicates ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("ports", [dict(source_port_range="*"), dict(source_port_range="0-65535"),
                                   dict(source_port_range=None, source_port_ranges=["*"])])
def test_a_deny_of_every_source_port_isolates_and_blocks(ports):
    assert _deny_isolates(_deny(**ports), "inbound", ["10.0.0.4"])
    assert _deny_blocks(_deny(**{**ports, "source_address_prefix": ATTACKER}), "inbound", ATTACKER, ["10.0.0.4"])


@pytest.mark.parametrize("ports", [dict(source_port_range="1024-65535"), dict(source_port_range="22"),
                                   dict(source_port_range=None, source_port_ranges=["0-1023", "1024-49151"]),
                                   dict(source_port_range=None)])
def test_a_deny_narrowed_to_some_source_ports_neither_isolates_nor_blocks(ports):
    """R-D17: the attacker, or the VM, picks its source port — a deny of 1024-65535 lets 443 through. No source
    port read at all proves nothing either (Azure always gives one)."""
    assert not _deny_isolates(_deny(**ports), "inbound", ["10.0.0.4"])
    assert not _deny_isolates(_deny("Outbound", source_address_prefix="10.0.0.4", destination_address_prefix="*",
                                    **ports), "outbound", ["10.0.0.4"])
    assert not _deny_blocks(_deny(source_address_prefix=ATTACKER, **ports), "inbound", ATTACKER, ["10.0.0.4"])


@pytest.mark.parametrize("side", ["source", "destination"])
@pytest.mark.parametrize("group", [ASG_WEB, ASG_NOBODY])
def test_a_side_made_a_group_is_never_proof_of_our_deny(side, group):
    """R-D18: a group, the NIC's own or not, leaves the proof undetermined — never held. On the attacker's side,
    a group never holds a public address."""
    groups = {f"{side}_address_prefix": None, f"{side}_application_security_groups": [SimpleNamespace(id=group)]}
    assert not _deny_isolates(_deny(**groups), "inbound", ["10.0.0.4"])
    assert not _deny_isolates(_deny(**groups), "inbound", None)
    assert not _deny_blocks(_deny(**{"source_address_prefix": ATTACKER, **groups}), "inbound", ATTACKER, ["10.0.0.4"])
    # A perimeter block (no NIC's address: anyone on the subnet) whose side is a group holds only its members.
    perimeter = {"source_address_prefix": ATTACKER, "destination_address_prefix": "*", **groups}
    assert not _deny_blocks(_deny(**perimeter), "inbound", ATTACKER, None)


def test_a_group_beside_a_prefix_still_leaves_the_proof_undetermined():
    """A side read with a group and the address both (Azure wants one or the other: a read that can't be trusted):
    the group decides — undetermined, never held."""
    group = [SimpleNamespace(id=ASG_NOBODY)]
    assert not _deny_isolates(_deny(destination_application_security_groups=group), "inbound", ["10.0.0.4"])
    assert not _deny_isolates(_deny(source_application_security_groups=group), "inbound", ["10.0.0.4"])
    assert not _deny_blocks(_deny(source_address_prefix=ATTACKER, source_application_security_groups=group),
                            "inbound", ATTACKER, ["10.0.0.4"])


@pytest.mark.parametrize("side", ["source", "destination"])
def test_a_side_with_no_prefix_or_a_tag_is_never_proof_of_our_deny(side):
    """R-D18: no prefix is not « every address » for our deny, and a tag (VirtualNetwork, Internet) is not the
    address; `*`, `any` and an explicit prefix that holds it are."""
    for value in (None, "VirtualNetwork", "Internet"):
        rule = _deny(**{f"{side}_address_prefix": value,
                        "source_address_prefix" if side == "destination" else "destination_address_prefix": "*"})
        assert not _deny_isolates(rule, "inbound", None if side == "source" else ["10.0.0.4"]), value
    assert _deny_isolates(_deny(destination_address_prefix=None, destination_address_prefixes=["10.0.0.0/24"]),
                          "inbound", ["10.0.0.4"])
    assert _deny_isolates(_deny(destination_address_prefix="*"), "inbound", None)
    assert _deny_blocks(_deny(source_address_prefix="*", destination_address_prefix="*"), "inbound", ATTACKER, None)
    assert not _deny_blocks(_deny(source_address_prefix="Internet"), "inbound", ATTACKER, ["10.0.0.4"])


def test_each_address_of_the_nic_is_named_for_a_block():
    rule = _deny(source_address_prefix=ATTACKER, destination_address_prefix=None,
                 destination_address_prefixes=["10.0.0.4"])
    assert _deny_blocks(rule, "inbound", ATTACKER, ["10.0.0.4"])
    assert not _deny_blocks(rule, "inbound", ATTACKER, ["10.0.0.4", "10.0.0.5"])


def test_the_signature_of_a_rule_reads_its_source_ports_and_its_groups():
    """The quarantine's rules are checked by signature (Q6): a deny narrowed to some source ports, or a side made
    a group, no longer reads as the same rule."""
    whole = _deny(destination_address_prefix="*")
    assert _rule_signature(whole) == _rule_signature(_deny(destination_address_prefix="*"))
    assert _rule_signature(whole) != _rule_signature(_deny(destination_address_prefix="*",
                                                           source_port_range="1024-65535"))
    assert _rule_signature(whole) != _rule_signature(_deny(
        destination_address_prefix="*", source_address_prefix=None,
        source_application_security_groups=[SimpleNamespace(id=ASG_NOBODY)]))
    assert _rule_signature(whole) != _rule_signature(_deny(
        destination_address_prefix="*", destination_application_security_groups=[SimpleNamespace(id=ASG_NOBODY)]))


# ── a customer's allow keeps its reading ──────────────────────────────────────────────────────────

def test_a_customer_allow_by_group_or_with_no_prefix_still_may_cover():
    """Unchanged (ISO5 changes the proof of our denies only): a customer's allow with a group, or no prefix, on a
    side may cover the NIC — a bypass said, the prudent side — as before; a customer's deny with a group drops
    nothing (I3P)."""
    by_group = SimpleNamespace(name="allow-app", priority=100, access="Allow", direction="Inbound", protocol="*",
                               source_address_prefix="*", destination_address_prefix=None,
                               destination_application_security_groups=[SimpleNamespace(id=ASG_NOBODY)],
                               source_port_range="*", destination_port_range="22")
    no_prefix = SimpleNamespace(name="allow-bare", priority=110, access="Allow", direction="Inbound", protocol="*",
                                source_address_prefix=None, destination_address_prefix=None,
                                source_port_range="1024-65535", destination_port_range="*")
    assert _side_covers(by_group, "destination", ["10.0.0.4"]) and _side_covers(no_prefix, "source", [ATTACKER])
    assert _side_is_any(no_prefix, "destination")
    found = _shadowing_rules([by_group, no_prefix], 200, inbound_src=[ATTACKER], inbound_dst=["10.0.0.4"],
                             outbound_src=["10.0.0.4"], outbound_dst=[ATTACKER], port=22)
    assert [(f["rule"], f["threat_port_open"]) for f in found] == [("allow-app", True), ("allow-bare", True)]
    customer_deny = SimpleNamespace(name="deny-app", priority=90, access="Deny", direction="Inbound", protocol="*",
                                    source_address_prefix="*", destination_address_prefix="*",
                                    source_port_range="*", destination_port_range="*")
    assert _drops_all_of(customer_deny, "inbound", ATTACKER, ["10.0.0.4"])
    assert not _drops_all_of(SimpleNamespace(**{**vars(customer_deny), "source_port_range": "1024-65535"}),
                             "inbound", ATTACKER, ["10.0.0.4"])


# ── on the in-memory Azure: isolation by rules, block, quarantine ────────────────────────────────

def _world(monkeypatch, quarantine: bool = False):
    """web, its NIC on its own NSG (nsg-web), carrying asg-web, the customer's allow of everything inbound at
    4000 (after any deny of ours); isolation by rules unless `quarantine`."""
    if quarantine:
        monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    else:
        monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    nsg = f.add_nsg("rg-app1", "nsg-web", [_rule("allow-in", 4000, dict(
        access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
        destination_port_range="*"))])
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": nsg, "asgs": [ASG_WEB]}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c.drain_connections = lambda rid: {"status": "unsupported"}
    readiness.record_assessment(readiness._verdict("web", []), WEB)
    return f, c, nsg


def _flows(f: FakeAzure, peer: str | None = None) -> frozenset:
    """web's open flows, to `peer` alone if given — Azure's DNS and IMDS left out: the fallback leaves them
    open (R-A02, accepted)."""
    flows = open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}, WEB)
    return frozenset(fl for fl in flows if (peer is None or fl[3] == peer) and fl[3] not in (AZURE_DNS, AZURE_IMDS))


def _narrow(rule: dict, how: str) -> None:
    """Someone narrows one of our denies: to source ports 1024-65535, or its side made a group."""
    if how == "sport":
        rule["source_port_range"] = "1024-65535"
        return
    side, group = how.split(":")
    rule[f"{side}_address_prefix"] = rule[f"{side}_address_prefixes"] = None
    rule[f"{side}_application_security_groups"] = [SimpleNamespace(id=ASG_WEB if group == "own" else ASG_NOBODY)]


def _ours(f: FakeAzure, nsg: str, prefix: str) -> dict:
    return {n: r for n, r in f.nsgs[key(nsg)]["rules"].items() if n.startswith(prefix)}


@pytest.mark.parametrize("how", ["sport", "destination:own", "destination:nobody", "source:nobody"])
def test_the_fallback_isolation_narrowed_is_never_said_held_and_is_put_back(monkeypatch, how):
    """The fallback (isolation by rules): its inbound deny narrowed to some source ports, or a side made a group —
    the NIC's own (it still cuts web, the code cannot prove it: undetermined) or one no NIC carries (web open).
    Said not held; the reassertion writes it back whole, every source port, its addresses explicit."""
    f, c, nsg = _world(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert c.verify_isolation(WEB)["verified"] is True and not _flows(f)
    (inbound,) = [r for n, r in _ours(f, nsg, "glorfindel-iso").items() if not n.endswith("-out")]
    _narrow(inbound, how)
    if how != "destination:own":
        assert any(fl[2] == "in" for fl in _flows(f)), "the narrowed deny lets traffic in"
    check = c.verify_isolation(WEB)
    assert check["verified"] is False and check.get("uncovered_nics") == ["web-nic"], check
    reassert_active(c, _ACT)
    (back,) = [r for n, r in _ours(f, nsg, "glorfindel-iso").items() if not n.endswith("-out")]
    assert back["source_port_range"] == "*" and not back.get("source_application_security_groups")
    assert not back.get("destination_application_security_groups") and back["source_address_prefix"] == "*"
    assert c.verify_isolation(WEB)["verified"] is True and not _flows(f)


@pytest.mark.parametrize("how", ["sport", "source:nobody", "destination:own"])
def test_a_block_narrowed_is_never_said_held_and_is_put_back(monkeypatch, how):
    """A block of the attacker on web's NSG: its inbound deny narrowed to some source ports, its attacker's side
    made a group (a group never holds a public address), or web's side made web's own group. Read `altered`, the
    check says it no longer holds; the reassertion writes it back."""
    f, c, nsg = _world(monkeypatch)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="vm")["status"] == "blocked"
    assert c.verify_block_ip(ATTACKER, WEB)["verified"] is True and not _flows(f, ATTACKER)
    (inbound,) = [r for n, r in _ours(f, nsg, "glorfindel-block-").items() if not n.endswith("-out")]
    _narrow(inbound, how)
    if how != "destination:own":
        assert any(fl[2] == "in" for fl in _flows(f, ATTACKER)), "the narrowed deny lets the attacker in"
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is not True, check
    assert inbound["name"] in (check.get("missing_rules") or []), check
    reassert_active(c, _ACT)
    (back,) = [r for n, r in _ours(f, nsg, "glorfindel-block-").items() if not n.endswith("-out")]
    assert back["source_port_range"] == "*" and back["source_address_prefix"] == ATTACKER
    assert not back.get("source_application_security_groups") and not back.get("destination_application_security_groups")
    assert c.verify_block_ip(ATTACKER, WEB)["verified"] is True and not _flows(f, ATTACKER)


@pytest.mark.parametrize("how", ["sport", "source:nobody", "destination:nobody"])
def test_the_quarantine_narrowed_is_never_said_held_and_is_put_back(monkeypatch, how):
    """Our quarantine NSG: its deny-all inbound narrowed to some source ports, or a side made a group. Its
    signature reads the change (`_quarantine_state` « altered »): not held, and put back by the next isolation of
    the reassertion."""
    f, c, _ = _world(monkeypatch, quarantine=True)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    q = f.nics[key(f.vms[key(WEB)]["nics"][0])]["nsg"]
    assert "quarantine" in q and c.verify_isolation(WEB)["verified"] is True and not _flows(f)
    rule = f.nsgs[key(q)]["rules"]["glorfindel-quarantine-deny-in"]
    _narrow(rule, how)
    assert any(fl[2] == "in" for fl in _flows(f)), "the narrowed quarantine lets traffic in"
    check = c.verify_isolation(WEB)
    assert check["verified"] is False and check.get("quarantine_altered"), check
    reassert_active(c, _ACT)
    back = f.nsgs[key(q)]["rules"]["glorfindel-quarantine-deny-in"]
    assert back["source_port_range"] == "*" and back["source_address_prefix"] == "*"
    assert not back.get("source_application_security_groups") and not back.get("destination_application_security_groups")
    assert c.verify_isolation(WEB)["verified"] is True and not _flows(f)
