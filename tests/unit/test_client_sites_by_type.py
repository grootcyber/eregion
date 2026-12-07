"""ISO15c (#1831, R-B16): the local network gateways found over the whole subscription, by resource type.

The fact, after ISO15: the network SDK lists the local network gateways group by group only, and the watch read
the groups where it had already found a VNet, a NIC, a public IP, a prefix or a frontend. A gateway alone in its
group — a resource group « rg-onprem » that holds it and nothing else — was never listed: the address of the
client's VPN device, its office's range behind it, stayed blockable, without a word.

Decision of the maintainer, 07/12 (Q23, C): azure-mgmt-resource. The subscription's resource listing filtered
on the type `Microsoft.Network/localNetworkGateways` (one request a read, paged, Reader) names every group that
holds one; each is then listed by the network SDK as before. The listing by type refused or failing (a 403, a
429) is a hole said — the read partial, the gateways the read before held kept, the card open —, never an
address made blockable in silence (ISO15's doubt).

The read goes through the pinned SDKs' own clients on an in-memory ARM (tests/unit/sdk_mgmt.py). Every
identifier is made up (repository public): documentation addresses (RFC 5737), example names. No Azure, no
model.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs

import pytest

from glorfindel import client_network as cn
from glorfindel import client_network_watch as cnw
from glorfindel import config, escalations
from glorfindel.response.policy import CLIENT, ProtectedAddressError, blockable_ip, protection

from . import sdk_mgmt as m
from . import test_client_sites as tcs

SUB = m.SUB
LONE_IP = "192.0.2.60"               # the client's VPN device, its gateway alone in its group
LONE_SPACE = "192.0.2.64/29"         # the office behind it
IN_LONE = "192.0.2.66"
LONE = tcs._lng("lng-onprem", "rg-onprem", LONE_IP, (LONE_SPACE,))
SOURCE = "local network gateway lng-onprem"
TYPED = f"/subscriptions/{SUB}/resources"


def _gateways(group: str) -> str:
    return f"/subscriptions/{SUB}/resourceGroups/{group}/providers/Microsoft.Network/localNetworkGateways"


def _arm(typed_status: int = 200, pages: bool = False) -> m.Arm:
    """ISO15's network and sites (rg-net, rg-app), and a gateway alone in rg-onprem: no other listing names
    that group, the subscription's listing by type does — on its second page when `pages`. `typed_status`:
    the listing by type refused (403) or throttled (429)."""
    arm = tcs._arm(typed=(tcs.LNG, tcs.LNG_FQDN, LONE))
    arm.serve(_gateways("rg-onprem"), {"value": [LONE]})
    generic = [tcs._generic(g) for g in (tcs.LNG, tcs.LNG_FQDN, LONE)]
    if typed_status != 200:
        arm.serve(TYPED, {"error": {"code": "AuthorizationFailed" if typed_status == 403 else "TooManyRequests",
                                    "message": "made up"}}, typed_status)
    elif pages:
        arm.serve(TYPED, {"value": generic[:2], "nextLink": f"{m.ARM}{TYPED}?api-version=2025-04-01&$skiptoken=p2"})
        arm.serve(f"{TYPED}?$skiptoken=p2", {"value": generic[2:]})
    return arm


def _resources(arm: m.Arm):
    """azure-mgmt-resource's client over this ARM, its retries off: a 429 kept is a 429 read."""
    from azure.mgmt.resource.resources import ResourceManagementClient
    return ResourceManagementClient(m._Credential(), SUB, transport=arm._transport(), retry_total=0)


def _read(arm: m.Arm) -> dict:
    from glorfindel.providers.azure.client_network import read_client_network
    return read_client_network(arm.network(), _resources(arm))


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    m.offline(monkeypatch)


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    path = tmp_path / "glorfindel-config.yaml"
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    return path


# ── The fact: a gateway alone in its group ───────────────────────────────────────────────────

def test_a_gateway_alone_in_its_group_is_seen_and_its_address_never_blocked(cfg_file):
    """M2555: the listing by type names rg-onprem (on its second page), the gateway there is read — its
    device's address and its office's range are the client's network, never blocked. Before ISO15c: neither
    read nor said, both blockable as the Internet's."""
    arm = _arm(pages=True)
    read = _read(arm)
    assert read["unread"] == []
    assert [g["name"] for g in read["local_gateways"]] == ["lng-nantes", "lng-paris", "lng-onprem"]
    assert [r["path"] for r in arm.sent("/localNetworkGateways")] == [
        _gateways("rg-app"), _gateways("rg-net"), _gateways("rg-onprem")]
    cn.save(read, datetime.now(timezone.utc), config.load_glorfindel_config().networks)
    for ip, entry in ((LONE_IP, f"{LONE_IP}/32"), (IN_LONE, LONE_SPACE)):
        with pytest.raises(ProtectedAddressError, match=f"réseau du client \\({entry}, {SOURCE}\\)"):
            blockable_ip(ip)
        p = protection(ip)
        assert (p.entry, p.layer, p.source, p.degraded) == (entry, CLIENT, SOURCE, "")
    assert blockable_ip(tcs.INTERNET) == tcs.INTERNET


def test_the_listing_by_type_is_one_request_filtered_on_the_type_and_writes_nothing():
    """M2558: one request a read, on the subscription, filtered on the local gateways' type — never the whole
    subscription's resources listed; a group named by both the listing by type and another listing, whatever
    its case, is listed once; nothing written."""
    arm = _arm()
    _read(arm)
    [sent] = arm.sent(TYPED)
    assert sent["path"] == TYPED and sent["method"] == "GET"
    assert parse_qs(sent["query"])["$filter"] == ["resourceType eq 'Microsoft.Network/localNetworkGateways'"]
    assert len(arm.sent(_gateways("rg-net"))) == 1 and arm.writes == []


# ── The doubt: the listing by type not read is a hole said ───────────────────────────────────

@pytest.mark.parametrize("status,code", [(403, "forbidden"), (429, "unreadable")])
def test_the_listing_by_type_not_read_is_said_and_the_gateway_read_before_kept(status, code, cfg_file):
    """M2556: the listing by type refused or throttled — the read partial, said (its code), the card open; the
    gateway the read before found alone in its group kept, its address still held; the groups the other
    listings name still read. Never the read taken as whole, the gateway dropped, its address blockable."""
    earlier = datetime.now(timezone.utc) - timedelta(minutes=10)
    cn.save(_read(_arm()), earlier, config.load_glorfindel_config().networks)
    arm = _arm(typed_status=status)
    read = _read(arm)
    [unread] = read["unread"]
    assert (unread["key"], unread["what"], unread["code"]) == (
        "local_gateways", "local network gateways (the subscription's listing by type)", code)
    assert [g["name"] for g in read["local_gateways"]] == ["lng-nantes", "lng-paris"]
    assert arm.sent(_gateways("rg-onprem")) == []
    snap = cnw.refresh(lambda: read, config.load_glorfindel_config())
    assert snap.state == "partial" and "listing by type" in snap.degraded()
    assert [e for e in escalations.pending() if e["escalation_type"] == cn.CARD_TYPE]
    with pytest.raises(ProtectedAddressError, match=SOURCE):
        blockable_ip(LONE_IP)
    assert protection(IN_LONE).source == SOURCE


def test_no_resource_client_is_said_never_a_whole_read():
    """M2556: no client of azure-mgmt-resource (a read given none) — the listing by type said not read."""
    from glorfindel.providers.azure.client_network import read_client_network
    read = read_client_network(_arm().network(), None)
    [unread] = read["unread"]
    assert (unread["key"], unread["what"]) == ("local_gateways",
                                               "local network gateways (the subscription's listing by type)")
    assert "azure-mgmt-resource" in unread["error"]


# ── The connector: the watch's read goes through the listing by type ─────────────────────────

def test_the_connector_s_read_lists_the_gateways_by_type(monkeypatch, cfg_file):
    """M2559: the watch's read (AzureConnector.client_network, the discovery's every 10 minutes) gives the
    listing by type its client: the gateway alone in its group is the client's network."""
    arm = _arm()
    read = arm.connector(monkeypatch).client_network()
    assert read["unread"] == [] and "lng-onprem" in [g["name"] for g in read["local_gateways"]]
    assert len(arm.sent(TYPED)) == 1


def test_the_connector_builds_the_resource_client_once_on_its_own_credential(monkeypatch):
    """The client is built on the connector's credential and subscription, once; the package absent (an image
    without it), no client: the listing by type said not read, never a whole read."""
    from glorfindel.providers.azure import client_network as acn
    built = []

    class Client:
        def __init__(self, credential, subscription):
            built.append((credential, subscription))

    c = _arm().connector(monkeypatch)
    monkeypatch.setattr("azure.mgmt.resource.resources.ResourceManagementClient", Client)
    c._resources = None
    assert isinstance(acn._resource_client(c), Client) and acn._resource_client(c) is c._resources
    assert built == [(c._credential, c._subscription_id)]
    c._resources = None
    monkeypatch.setitem(sys.modules, "azure.mgmt.resource.resources", None)
    assert acn._resource_client(c) is None
    read = acn.read_client_network(c._network, acn._resource_client(c))
    assert [u["what"] for u in read["unread"]] == ["local network gateways (the subscription's listing by type)"]
