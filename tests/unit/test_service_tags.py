"""ISO4 (#1533, R-B01): a service tag before a block counts as covering the address it may hold.

`_prefix_covers` read `*`, `Internet` and `VirtualNetwork` only: any other service tag (`AzureCloud`, `Storage`…)
covered no address — true of a VM's own (private) address, false of a block's: the attacker's address is public,
and those tags name public ranges. A customer's allow of `AzureCloud` before Glorfindel's deny let the attacker
through while the block said `blocked` and its check said it verified. Now, for a public address, a tag other
than `VirtualNetwork` may cover it: the block says it bypassed, its check never says it verified, the readiness
check flags it. For a VM's own address (the isolation), nothing changes.

On the in-memory Azure (tests/unit/fake_azure.py, `SERVICE_TAGS`: `AzureCloud` holds the attacker's address,
`Storage` another range): no cloud call, no model call. The attacker's flows are read on the fake's NSGs (A0).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from glorfindel import readiness
from glorfindel.actions import AzureConnector
from glorfindel.providers.azure.nsg import _deny_applies, _drops_all_of, _shadowing_rules, _side_covers
from glorfindel.providers.azure.nsg_addresses import _prefix_covers

from .fake_azure import ATTACKER, FakeAzure, open_flows, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")


def _allow(direction: str, tag: str, priority: int = 150, port: str = "*") -> SimpleNamespace:
    """The customer's allow by service tag: from the tag inbound, to it outbound."""
    src, dst = (tag, "*") if direction == "Inbound" else ("*", tag)
    return _rule(f"allow-{tag.lower()}-{direction[:2].lower()}", priority, dict(
        access="Allow", direction=direction, source_address_prefix=src, destination_address_prefix=dst,
        destination_port_range=port))


def _world(monkeypatch, *rules):
    """web, its NIC on its own NSG holding `rules`."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    nsg = f.add_nsg("rg-app1", "nsg-web", list(rules))
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c.drain_connections = lambda rid: {"status": "unsupported"}
    readiness.record_assessment(readiness._verdict("web", []), WEB)
    return f, c


def _attacker_flows(f: FakeAzure) -> frozenset:
    world = {"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}
    return frozenset(fl for fl in open_flows(world, WEB) if fl[3] == ATTACKER)


# ── the predicate ────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("tag", ["AzureCloud", "AzureCloud.WestEurope", "Storage", "Sql.EastUS", "AzureMonitor"])
def test_a_tag_may_cover_a_public_address(tag):
    """R-B01: the code can't resolve a tag; a public address it may hold counts as held."""
    assert _prefix_covers(tag, ATTACKER)
    assert _prefix_covers(tag, "2001:4860::8888")


@pytest.mark.parametrize("tag", ["AzureCloud", "Storage", "AzureLoadBalancer"])
def test_a_tag_never_covers_a_vm_own_private_address(tag):
    """The isolation's addresses (a VM's, private): unchanged — a tag names public ranges."""
    assert not _prefix_covers(tag, "10.0.0.4")
    assert _prefix_covers("VirtualNetwork", "10.0.0.4") and not _prefix_covers("VirtualNetwork", ATTACKER)


@pytest.mark.parametrize("tag", ["AzureLoadBalancer", "AzurePlatformDNS", "AzurePlatformIMDS", "AzurePlatformLKM"])
def test_a_platform_tag_never_covers_the_attacker(tag):
    """The platform's tags hold 168.63.129.16 and 169.254.169.254, never an attacker: an allow of the load
    balancer's probe (Application Gateway, AKS subnets) neither bypasses a block nor is flagged by the readiness
    check — the noise the review named (ISO4)."""
    assert not _prefix_covers(tag, ATTACKER)
    assert not _prefix_covers(tag.upper(), "2001:4860::8888")
    rules = [_allow("Inbound", tag, 150, "22")]
    assert not _shadowing_rules(rules, 200, inbound_src=[ATTACKER], inbound_dst=["10.0.0.4"],
                                outbound_src=["10.0.0.4"], outbound_dst=[ATTACKER], port=22)
    assert not _shadowing_rules(rules, 200, inbound_src="public", inbound_dst=["10.0.0.4"],
                                outbound_src=["10.0.0.4"], outbound_dst="public")


def test_a_customer_deny_by_tag_never_counts_as_dropping_the_attacker():
    """The prudent side is the allow's: a customer's deny naming a tag on the VM's side proves nothing
    (`_drops_all_of`, I3P) — read strictly as before, never « may cover »."""
    deny = _rule("deny-cloud", 120, dict(access="Deny", direction="Inbound", source_address_prefix="*",
                                         destination_address_prefix="AzureCloud", destination_port_range="*"))
    assert not _drops_all_of(deny, "inbound", ATTACKER, ["192.52.193.4"])
    assert not _side_covers(deny, "destination", ["192.52.193.4"])
    assert _side_covers(deny, "destination", ["192.52.193.4"], tags=True)    # an allow's reading: may cover


def test_a_deny_named_like_ours_aimed_at_a_tag_is_never_this_nic_s():
    """A homonym's deny (`_deny_applies`, L24) aimed at a tag: never read as applying to the NIC's addresses, a
    VNet in a public range too — taken off with the release, it opened another VM's flows."""
    deny = _rule("glorfindel-isolate-in", 100, dict(access="Deny", direction="Inbound", source_address_prefix="*",
                                                      destination_address_prefix="AzureCloud",
                                                      destination_port_range="*"))
    assert not _deny_applies(deny, ["192.52.193.4"])
    assert not _deny_applies(deny, ["10.0.0.4"])


@pytest.mark.parametrize("direction", ["Inbound", "Outbound"])
def test_an_allow_by_tag_before_the_block_shadows_it(direction):
    found = _shadowing_rules([_allow(direction, "AzureCloud")], 200, inbound_src=[ATTACKER], inbound_dst=["10.0.0.4"],
                             outbound_src=["10.0.0.4"], outbound_dst=[ATTACKER], port=22)
    assert [f["rule"] for f in found] == [f"allow-azurecloud-{direction[:2].lower()}"]
    assert found[0]["threat_port_open"]


def test_the_readiness_check_flags_an_allow_by_tag_and_not_by_virtual_network():
    rules = [_allow("Inbound", "AzureCloud", 150, "22"), _allow("Inbound", "VirtualNetwork", 160, "22")]
    found = _shadowing_rules(rules, 200, inbound_src="public", inbound_dst=["10.0.0.4"],
                             outbound_src=["10.0.0.4"], outbound_dst="public")
    assert [f["rule"] for f in found] == ["allow-azurecloud-in"]


# ── on the in-memory Azure: the block, its check, the readiness check ───────────────────────────────────────────

@pytest.mark.parametrize("direction", ["Inbound", "Outbound"])
def test_a_block_behind_an_allow_of_azure_cloud_is_never_said_verified(monkeypatch, direction):
    """The reproduction (R-B01): the customer's allow of `AzureCloud` at 150, before the deny at 200 — the
    attacker, in `AzureCloud`, still reaches web (read on the fake's NSGs). The block said `blocked` and its
    check said it verified; now the block says the bypass, and the check never says verified."""
    f, c = _world(monkeypatch, _allow(direction, "AzureCloud"))
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert _attacker_flows(f), "the fake: AzureCloud holds the attacker, the allow lets it through"
    assert out.get("bypass") and "allow-azurecloud" in out["bypass"]
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check.get("verified") is not True
    assert "allow-azurecloud" in str(check)


def test_a_block_behind_an_allow_of_virtual_network_still_holds(monkeypatch):
    """`VirtualNetwork` never holds a public address: the block holds and is verified, as before."""
    f, c = _world(monkeypatch, _allow("Inbound", "VirtualNetwork"))
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert out.get("status") == "blocked" and not out.get("bypass")
    assert not _attacker_flows(f)
    assert c.verify_block_ip(ATTACKER, WEB).get("verified") is True


def test_the_readiness_check_reports_the_allow_by_tag(monkeypatch):
    _, c = _world(monkeypatch, _allow("Outbound", "Storage"))
    target = {"nsg_rg": "rg-app1", "nsg_name": "nsg-web", "nic_short": "web-nic", "private_ips": ["10.0.0.4"]}
    issues = c._precedence_issues([target])
    assert any(i["rule"] == "allow-storage-ou" and i["action"] == "block_suspicious_ip" for i in issues)
