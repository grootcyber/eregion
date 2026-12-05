"""ISO4 (#1533, R-B01), ISO4b (#1582): a service tag before a block may hold the attacker's address.

`_prefix_covers` read `*`, `Internet` and `VirtualNetwork` only: any other service tag (`AzureCloud`, `Storage`…)
covered no address — true of a VM's own (private) address, false of a block's: the attacker's address is public,
and those tags name public ranges. A customer's allow of `AzureCloud` before Glorfindel's deny let the attacker
through while the block said `blocked` and its check said it verified. Now, for a public address, a tag other
than `VirtualNetwork` may cover it: the block says it bypassed, its check never says it verified, the readiness
check flags it. For a VM's own address (the isolation), nothing changes.

ISO4b: that reading is the attacker's side alone (`_attacker_reach`) — the card's side, the isolation's, keeps the
reading before ISO4; a tag's membership unknown is said `precedence_unknown` by the three readers, the rule named,
never a certain bypass; `VirtualNetwork` toward a public address is read by the known address spaces; a deny on
the card's side is proven by an address, a prefix, `*` only (`_holds_card`); 100.64.0.0/10 is internal.

On the in-memory Azure (tests/unit/fake_azure.py, `SERVICE_TAGS`: `AzureCloud` holds the attacker's address,
`Storage` another range, a regional variant of each; `VNET_EXTRA`: what `VirtualNetwork` holds beyond the private
ranges): no cloud call, no model call. The attacker's flows are read on the fake's NSGs (A0).
"""
from __future__ import annotations

import ipaddress
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from glorfindel import readiness
from glorfindel.actions import AzureConnector
from glorfindel.providers.azure.nsg import (_deny_applies, _dropped_first, _drops_all_of, _shadowing_rules,
                                            _side_covers)
from glorfindel.providers.azure.nsg_addresses import _attacker_reach, _holds_card, _prefix_covers

from . import fake_azure
from .fake_azure import ATTACKER, AZURE_DNS, AZURE_IMDS, FakeAzure, open_flows, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")


def _allow(direction: str, tag: str, priority: int = 150, port: str = "*") -> SimpleNamespace:
    """The customer's allow by service tag: from the tag inbound, to it outbound."""
    src, dst = (tag, "*") if direction == "Inbound" else ("*", tag)
    return _rule(f"allow-{tag.lower()}-{direction[:2].lower()}", priority, dict(
        access="Allow", direction=direction, source_address_prefix=src, destination_address_prefix=dst,
        destination_port_range=port))


def _world(monkeypatch, *rules, ip: str = "10.0.0.4"):
    """web, its NIC (`ip`) on its own NSG holding `rules`."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    nsg = f.add_nsg("rg-app1", "nsg-web", list(rules))
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": [ip], "subnet": subnet,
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


# ── on the in-memory Azure: the block, its check, the readiness check ───────────────────────────────────────────

def _known_network(*prefixes: str) -> None:
    """The discovery's snapshot, fresh: the VNets' address spaces it read (no cloud call)."""
    from datetime import datetime, timezone

    from glorfindel import client_network
    client_network.save({"vnets": [{"id": "/x/vnet-hub", "name": "vnet-hub", "prefixes": list(prefixes),
                                    "subnets": []}],
                         "public_ips": [], "prefixes": [], "frontends": [], "nics": [], "unread": []},
                        datetime.now(timezone.utc))


@pytest.mark.parametrize("direction", ["Inbound", "Outbound"])
@pytest.mark.parametrize("tag", ["AzureCloud", "aZuReClOuD.WestEurope"])
def test_a_block_behind_an_allow_of_azure_cloud_is_never_said_verified(monkeypatch, direction, tag):
    """The reproduction (R-B01): the customer's allow of `AzureCloud` at 150, before the deny at 200 — the
    attacker, in `AzureCloud`, still reaches web (read on the fake's NSGs, the regional variant too). The block
    said `blocked` and its check said it verified; then (ISO4) the block said a certain bypass of a rule whose
    membership the code can't read. Now (ISO4b) all three readers say the precedence unknown and name the rule —
    never `verified`, never a certain bypass."""
    f, c = _world(monkeypatch, _allow(direction, tag))
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert _attacker_flows(f), "the fake: the tag holds the attacker, the allow lets it through"
    rule = f"allow-{tag.lower()}-{direction[:2].lower()}"
    assert out["status"] == "blocked" and not out.get("bypass") and not out.get("shadowed_by")
    assert out["precedence_unknown"] == [rule] and rule in out["precedence"]
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is None and check["precedence_unknown"] and rule in check["error"]
    assert not check.get("shadowed_by")


def test_storage_disjoint_from_the_attacker_is_said_unknown_in_the_three_readers(monkeypatch):
    """STORAGE (ISO4 review): `Storage` doesn't hold the attacker on the fake, the attacker is cut off. The block
    said `blocked` and a bypass, its check `False` without `precedence_unknown`: more than the rule proves. The
    code can't tell `Storage` from `AzureCloud`: the same verdict in the three readers, the rule named."""
    f, c = _world(monkeypatch, _allow("Inbound", "Storage", 150, "22"))
    target = {"nsg_rg": "rg-app1", "nsg_name": "nsg-web", "nic_short": "web-nic", "private_ips": ["10.0.0.4"]}
    issues = [i for i in c._precedence_issues([target]) if i["action"] == "block_suspicious_ip"]
    assert [(i["rule"], i.get("precedence_unknown")) for i in issues] == [("allow-storage-in", True)]
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert not _attacker_flows(f), "the fake: Storage doesn't hold the attacker"
    assert out["status"] == "blocked" and out["precedence_unknown"] == ["allow-storage-in"]
    assert not out.get("bypass") and not out.get("shadowed_by")
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is None and "allow-storage-in" in check["error"]
    assert [x["rule"] for x in check["maybe_shadowed_by"]] == ["allow-storage-in"]


def test_the_readiness_card_names_the_rule_whose_precedence_is_unknown(monkeypatch):
    """The readiness verdict (`block_may_be_bypassed`, the code the console reads) names the allow by tag and says
    its precedence unknown — the block's and its check's verdict, in words (ISO4b)."""
    f, c = _world(monkeypatch, _allow("Inbound", "Storage", 150, "22"),
                  _rule("allow-ssh-office", 160, dict(access="Allow", direction="Inbound",
                                                      source_address_prefix="*", destination_address_prefix="*",
                                                      destination_port_range="22")))
    target = {"nsg_rg": "rg-app1", "nsg_name": "nsg-web", "nic_short": "web-nic", "private_ips": ["10.0.0.4"]}
    conn = MagicMock(read_only=False)
    conn.check_permissions.return_value = {"ok": True, "missing": []}
    conn.check_nsg_access.return_value = {"ok": True, "precedence": c._precedence_issues([target])}
    (reason,) = [r for r in readiness.assess(WEB, conn)["reasons"] if r["code"] == "block_may_be_bypassed"]
    assert "allow-ssh-office" in reason["message"]
    assert "precedence unknown for allow-storage-in" in reason["message"]
    assert "allow-ssh-office" not in reason["message"].split("precedence unknown")[1]


@pytest.mark.parametrize("tag", ["AzureCloud", "Storage.WestEurope"])
def test_an_allow_by_tag_on_another_port_is_exposure_and_the_block_holds(monkeypatch, tag):
    """PORT: the tag's allow on 443, the threat on 22 — 22 cut off, 443 reached or not: exposure, verified."""
    f, c = _world(monkeypatch, _allow("Inbound", tag, 150, "443"))
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert not {fl for fl in _attacker_flows(f) if fl[2] == 22}
    assert out["status"] == "blocked" and out.get("exposure") and not out.get("bypass")
    assert not out.get("precedence_unknown")
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is True and check.get("exposure")


def test_an_explicit_allow_of_the_attacker_is_still_a_certain_bypass(monkeypatch):
    """The certain bypass stays for an explicit covering allow."""
    allow = _rule("allow-partner", 150, dict(access="Allow", direction="Inbound", source_address_prefix="192.31.196.0/24",
                                             destination_address_prefix="*", destination_port_range="22"))
    f, c = _world(monkeypatch, allow)
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert _attacker_flows(f) and out.get("bypass") and not out.get("precedence_unknown")
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is False and [x["rule"] for x in check["shadowed_by"]] == ["allow-partner"]


@pytest.mark.parametrize("subnet_allow, moved", [("AzureCloud", True), ("192.31.196.0/24", False), (None, True)])
def test_a_block_bypassed_for_sure_moves_to_a_subnet_nsg_only_said_unknown(monkeypatch, subnet_allow, moved):
    """The NIC's NSG lets the attacker by for sure (an explicit allow): the deny goes to the subnet's NSG when it is
    better there — nothing before it, or an allow by tag whose membership is unknown (ISO4b: an unknown is better
    than a certain bypass, the precedence then said unknown). A certain bypass there too: it stays on the NIC's."""
    def allow(name, src):
        return _rule(name, 150, dict(access="Allow", direction="Inbound", source_address_prefix=src,
                                     destination_address_prefix="*", destination_port_range="22"))
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    s_nsg = f.add_nsg("rg-net", "nsg-subnet", [allow("allow-subnet", subnet_allow)] if subnet_allow else [])
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", s_nsg)
    nsg = f.add_nsg("rg-app1", "nsg-web", [allow("allow-partner", "192.31.196.0/24")])
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c.drain_connections = lambda rid: {"status": "unsupported"}
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert out["nsg"] == ("rg-net/nsg-subnet" if moved else "rg-app1/nsg-web"), out
    assert bool(out.get("precedence_unknown")) is (subnet_allow == "AzureCloud"), out
    assert bool(out.get("bypass")) is not moved, out


@pytest.mark.parametrize("tag, through", [("AzureCloud.WestEurope", True), ("Storage.WestEurope", False)])
def test_a_regional_tag_is_resolved_by_the_fake_covering_or_disjoint(monkeypatch, tag, through):
    """REGION: the fake resolves a regional variant — `AzureCloud.WestEurope` holds the attacker, the flow
    through; `Storage.WestEurope` doesn't — whatever the connector says (its verdict is not read here)."""
    f, _ = _world(monkeypatch, _allow("Inbound", tag, 4000, "22"))
    assert bool({fl for fl in _attacker_flows(f) if fl[2] == "in"}) is through, tag


# ── VirtualNetwork on the attacker's side: the known address spaces (ISO4b) ─────────────────────────────────────

@pytest.fixture
def routed_attacker(monkeypatch):
    """The attacker's address in a prefix Azure's `VirtualNetwork` holds (a VNet in a public range, a peer, a
    route): the fake lets it through an allow of `VirtualNetwork`."""
    monkeypatch.setattr(fake_azure, "VNET_EXTRA", [ipaddress.ip_network("192.31.196.0/24")])


def test_virtual_network_unknown_spaces_never_verify_a_block(monkeypatch, routed_attacker):
    """VNET: the known address spaces never read (the discovery hasn't run) — the attacker may be in the tag:
    precedence unknown, the rule named, in the block and its check; never `True`."""
    f, c = _world(monkeypatch, _allow("Inbound", "VirtualNetwork", 150, "22"))
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert _attacker_flows(f), "the fake: VirtualNetwork holds the routed attacker"
    assert out["precedence_unknown"] == ["allow-virtualnetwork-in"] and not out.get("bypass")
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is None and "allow-virtualnetwork-in" in check["error"]


def test_virtual_network_known_spaces_that_leave_the_attacker_out_hold(monkeypatch):
    """The known address spaces read, fresh, the attacker outside them: out of `VirtualNetwork`, the block holds."""
    _known_network("10.0.0.0/16")
    f, c = _world(monkeypatch, _allow("Inbound", "VirtualNetwork", 150, "22"))
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    assert out.get("status") == "blocked" and not out.get("bypass") and not out.get("precedence_unknown")
    assert not _attacker_flows(f)
    assert c.verify_block_ip(ATTACKER, WEB).get("verified") is True


def test_the_readiness_check_reads_virtual_network_by_the_known_spaces(monkeypatch):
    """Readiness, the attacker not known: `VirtualNetwork` flagged (precedence unknown) only while the known
    spaces can't be trusted; an allow by tag always, a platform tag never."""
    rules = [_allow("Inbound", "AzureCloud", 150, "22"), _allow("Inbound", "VirtualNetwork", 160, "22"),
             _allow("Inbound", "AzureLoadBalancer", 170, "22")]

    def found():
        return {f["rule"]: f.get("precedence_unknown") for f in _shadowing_rules(
            rules, 200, inbound_src="public", inbound_dst=["10.0.0.4"], outbound_src=["10.0.0.4"],
            outbound_dst="public")}
    assert found() == {"allow-azurecloud-in": True, "allow-virtualnetwork-in": True}
    _known_network("10.0.0.0/16")
    assert found() == {"allow-azurecloud-in": True}


# ── what the doubt never silences: the NICs beside it (ISO4c, #1607) ────────────────────────────────────────────

def _two_subnets(monkeypatch, tag):
    """web, `web-nic` on subnet `app` (its NSG `nsg-app` holding an allow by `tag` on 22, or nothing) and
    `web-nic2` on subnet `data` (its own NSG, nothing in it): a perimeter block on `app` never covers `web-nic2`."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    app = f.add_subnet("rg-net", "vnet-hub", "app",
                       f.add_nsg("rg-net", "nsg-app", [_allow("Inbound", tag, 150, "22")] if tag else []))
    data = f.add_subnet("rg-net", "vnet-hub", "data", f.add_nsg("rg-net", "nsg-data", []))
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": app, "nsg": None},
                                {"rg": "rg-app1", "name": "web-nic2", "ips": ["10.0.1.4"], "subnet": data,
                                 "nsg": None}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c.drain_connections = lambda rid: {"status": "unsupported"}
    readiness.record_assessment(readiness._verdict("web", []), WEB)
    return f, c


@pytest.mark.parametrize("tag", [None, "AzureCloud", "VirtualNetwork"])
def test_a_perimeter_behind_an_allow_by_tag_still_says_the_nic_it_does_not_cover(monkeypatch, tag):
    """A VM on two subnets, blocked on one (scope subnet) behind an allow by tag: its precedence unknown (ISO4b)
    returned before the NICs off the subnet were read — `web-nic2`, which the IP reaches (read on the fake's
    flows), went unsaid: the block said its NICs unreadable, its check `None` without `uncovered_nics`. Now the
    NIC is said uncovered, the doubt with it; without the tag, as before."""
    f, c = _two_subnets(monkeypatch, tag)
    out = c.block_suspicious_ip(ATTACKER, WEB, scope="subnet", threat_port=22)
    world = {"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}
    assert {fl for fl in open_flows(world, WEB) if fl[3] == ATTACKER and "web-nic2" in str(fl)}, (
        "the fake: the IP reaches web-nic2")
    assert out["status"] == "blocked_partial" and out["uncovered_nics"] == ["web-nic2"], out
    assert not out.get("nics_unread"), out
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is False and check["uncovered_nics"] == check["open_nics"] == ["web-nic2"], check
    assert "web-nic2" in check["error"]
    assert bool(check.get("precedence_unknown")) is bool(tag) and not check.get("shadowed_by"), check
    if tag:
        rule = f"allow-{tag.lower()}-in"
        assert [x["rule"] for x in check["maybe_shadowed_by"]] == [rule] and rule in check["error"], check
        assert out.get("precedence_unknown"), out


def test_the_nics_beside_a_precedence_unknown_are_kept_in_the_vm_s_check(monkeypatch):
    """The VM's own block behind an allow by tag (the placements' path): the check dropped what it read of its
    NICs — each NIC's why (`nics_unknown`), and their listing unread (`nics_unread`): a card named none. Now both
    kept, the listing's failure first in its error (a card cuts it at 300 characters)."""
    f, c = _world(monkeypatch, _allow("Inbound", "AzureCloud", 150, "22"))
    c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is None and check["precedence_unknown"], check
    assert check["nics_unknown"] == ["web-nic"] and check["nics_unknown_why"]["web-nic"], check

    def unread(*a, **k):
        raise fake_azure.throttled("networkInterfaces.get")
    monkeypatch.setattr(c, "_get_vm_nic_targets", unread)
    check = c.verify_block_ip(ATTACKER, WEB)
    assert check["verified"] is None and check["precedence_unknown"] and check["nics_unread"], check
    assert check["error"].startswith(f"the VM's NICs unreadable ({check['nics_unread']}); precedence unknown"), check
    assert "allow-azurecloud-in" in check["error"]


# ── the card's side: the reading before ISO4 (ISO4b) ────────────────────────────────────────────────────────────

CARD = "11.0.0.4"          # a VNet in a numerically public range (Azure admits it)


@pytest.fixture
def public_vnet(monkeypatch):
    monkeypatch.setattr(fake_azure, "VNET_EXTRA", [ipaddress.ip_network("11.0.0.0/16")])


def test_an_isolation_of_a_card_in_a_public_range_is_verified_behind_an_allow_to_storage(monkeypatch, public_vnet):
    """ISOLATION: card 11.0.0.4, the customer's allow `* → Storage` at 100. A tag never holds the card's own
    address — before ISO4 the isolation was verified; ISO4's « may cover » read on the card's side made it
    bypassed. The card's side keeps the reading before ISO4."""
    f, c = _world(monkeypatch, _rule("allow-to-storage", 100, dict(
        access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="Storage",
        destination_port_range="*")), ip=CARD)
    out = c.isolate_vm(WEB)
    assert out["status"] == "isolated" and not out.get("bypass"), out
    assert not open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}, WEB) - _platform(f)
    assert c.verify_isolation(WEB)["verified"] is True


def test_a_deny_to_internet_never_cuts_a_card_in_a_public_range(monkeypatch, public_vnet):
    """DENY INTERNET: card 11.0.0.4 (the VNet's, never `Internet`'s), the customer's deny `* → Internet` at 120,
    an allow of the attacker at 150, our perimeter after. The deny read through « public is Internet » dropped
    the attacker before the allow: the perimeter said held, TCP/22 in. Now a card's side is proven by an address,
    a prefix, `*`, never `Internet`, a tag or a group (`_holds_card`)."""
    deny = _rule("deny-internet", 120, dict(access="Deny", direction="Inbound", source_address_prefix="*",
                                            destination_address_prefix="Internet", destination_port_range="*"))
    deny.protocol, deny.source_port_range = "*", "*"
    allow = _rule("allow-partner", 150, dict(access="Allow", direction="Inbound", source_address_prefix="192.31.196.0/24",
                                             destination_address_prefix="*", destination_port_range="*"))
    f, _ = _world(monkeypatch, deny, allow, ip=CARD)
    assert _attacker_flows(f), "the fake: the deny of Internet leaves the VNet's card, the allow lets it through"
    found = _shadowing_rules([deny, allow], 200, inbound_src=[ATTACKER], inbound_dst=[CARD], outbound_src=[CARD],
                             outbound_dst=[ATTACKER], port=22)
    assert [x["rule"] for x in found] == ["allow-partner"]
    assert not _dropped_first([deny, allow], found[0], ATTACKER, [CARD])
    assert not _drops_all_of(deny, "inbound", ATTACKER, [CARD])


@pytest.mark.parametrize("side", ["tag", "group"])
def test_a_deny_by_tag_or_group_on_the_card_side_is_never_a_cut(side):
    """LEV4 r4's positive rule, shared (`_holds_card`): a deny to a tag or to a group never proves the card."""
    fields = dict(access="Deny", direction="Inbound", source_address_prefix="*", destination_port_range="*")
    if side == "tag":
        fields["destination_address_prefix"] = "AzureCloud"
    else:
        fields["destination_application_security_groups"] = [SimpleNamespace(id="/asg/web")]
    deny = _rule("deny-x", 120, fields)
    deny.protocol, deny.source_port_range = "*", "*"
    assert not _drops_all_of(deny, "inbound", ATTACKER, ["10.0.0.4"])
    assert not _holds_card(deny, "destination", "10.0.0.4")


# ── the shared space 100.64.0.0/10 (ISO4b) ──────────────────────────────────────────────────────────────────────

def test_the_shared_space_is_internal_for_the_card_and_the_attacker():
    """RFC 6598: Azure admits it in a VNet, `ipaddress` reads it as not private. One reading (`_internal`)."""
    shared = "100.64.0.4"
    assert _prefix_covers("VirtualNetwork", shared) and not _prefix_covers("Internet", shared)
    assert not _prefix_covers("AzureCloud", shared)
    allow = _allow("Inbound", "Internet", 150, "22")
    assert _attacker_reach(allow, "source", [shared]) == ""
    assert _attacker_reach(_allow("Inbound", "VirtualNetwork", 150, "22"), "source", [shared]) == "yes"


def test_an_isolation_of_a_card_in_the_shared_space_sees_an_allow_to_virtual_network(monkeypatch):
    """A card in 100.64.0.0/10 and the customer's allow `* → VirtualNetwork` at 100: the card is in the tag
    (the fake lets it through); read as public, the isolation was said verified."""
    f, c = _world(monkeypatch, _rule("allow-to-vnet", 100, dict(
        access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="VirtualNetwork",
        destination_port_range="*")), ip="100.64.0.4")
    c.isolate_vm(WEB)
    assert open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}, WEB) - _platform(f)
    assert c.verify_isolation(WEB)["verified"] is not True


def _platform(f: FakeAzure) -> frozenset:
    """Azure's DNS and IMDS: the fallback leaves them open (R-A02, accepted)."""
    flows = open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}, WEB)
    return frozenset(fl for fl in flows if fl[3] in (AZURE_DNS, AZURE_IMDS))


# ── I3's exemption: only where the tag's membership alone is unknown (ISO4b) ─────────────────────────────────────

_BARE = "glorfindel-block-" + ATTACKER.replace(".", "-")


@pytest.mark.parametrize("source, destination, ports, port, exempt", [
    ("AzureCloud", "*", "*", 22, True),                  # the tag alone unknown: the code says « may be passed »
    ("Storage.WestEurope", "*", "*", None, True),         # a perimeter block, every port
    ("AzureCloud", "*", "443", 22, False),                # another port: the block holds there, said or not
    ("AzureCloud", "*", "443", None, True),
    ("AzureCloud", "10.9.0.0/16", "*", 22, False),        # the card's side holds none of the NIC's addresses
    ("AzureLoadBalancer", "*", "*", 22, False),           # a platform tag: never the attacker
    ("AzurePlatformDNS", "*", "*", None, False),
    ("VirtualNetwork", "*", "*", 22, False),              # the VNets' spaces are read (`known_spaces`)
    ("Internet", "*", "*", 22, False),
])
def test_the_i3_exemption_holds_only_where_the_tag_alone_is_unknown(source, destination, ports, port, exempt):
    """I3's oracle tolerates « no longer blocked » behind our perimeter only when a customer's allow before it
    names a service tag on the attacker's side, holds the NIC on its own side and the operation's port — read from
    the fake's rules (A0). Wider, it hid a card that a block holding on its port was passed."""
    from .test_invariants import IsolationMachine
    f = FakeAzure()
    nsg = f.add_nsg("rg-net", "nsg-app", [
        _rule("allow-customer", 150, dict(access="Allow", direction="Inbound", source_address_prefix=source,
                                          destination_address_prefix=destination, destination_port_range=ports)),
        _rule(_BARE, 200, dict(access="Deny", direction="Inbound", source_address_prefix=ATTACKER,
                               destination_address_prefix="*", destination_port_range="*"))])
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", nsg)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": None}])
    machine = SimpleNamespace(fake=f, _subnet_nsg_of=lambda vm, nic: nsg, _nics=lambda vm: list(f.nics.values()))
    assert IsolationMachine._tag_before_perimeter(machine, "web", "web-nic", port) is exempt
