"""ISO15 (#1709, R-B16): the client's sites the subscription declares — its local network gateways, a Virtual
WAN's VPN sites, the public prefixes an ExpressRoute Microsoft peering advertises — read before any block: an
address of them is the client's network, never blocked.

The fact, before ISO15: the discovery read the VNets, the public IPs and prefixes, the load balancers' frontends
and the NICs, never the sites. The public address of the client's VPN device, its office's range behind it, the
prefixes it advertises to Microsoft were the Internet's for the guard: blockable — the client's own office cut off
by a block of its own address (a line of log can name any address).

The read goes through the pinned SDK's own client on an in-memory ARM (tests/unit/sdk_mgmt.py), as
tests/unit/test_client_network.py does — the shapes of the objects are the SDK's; the bench measures the real
ones. Every identifier is made up (repository public): documentation addresses (RFC 5737, RFC 3849), example
names. No Azure, no model.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from glorfindel import client_network as cn
from glorfindel import config
from glorfindel.response.policy import (
    CLIENT, EXPOSED, ProtectedAddressError, blockable_ip, held_words, protection,
)

from . import sdk_mgmt as m
from . import test_client_network as tcn

SUB = m.SUB
LNG_IP = "198.51.100.110"            # the client's VPN device, a local network gateway's
LNG_SPACE = "198.51.100.128/26"      # the office behind it, public
IN_LNG_SPACE = "198.51.100.150"
LNG_BGP = "10.200.0.1"               # its BGP peer: private, held by the shipped ranges already
APP_IP = "198.51.100.100"            # a second gateway, in another group
VPN_IP = "192.0.2.10"                # a Virtual WAN's VPN site
LINK_IP = "192.0.2.11"               # its link
LINK_BGP = "192.0.2.12"              # its link's BGP peer, public
VPN_SPACE = "192.0.2.128/27"
IN_VPN_SPACE = "192.0.2.140"
ER_V4 = "198.51.100.192/27"          # what the Microsoft peering advertises
IN_ER = "198.51.100.210"
ER_V6 = "2001:db8:5::/48"
ER_PRIVATE = "10.250.0.0/30"         # the private peering's link: not read (its BGP routes neither)
INTERNET = tcn.INTERNET              # nobody's: blockable
PARTNER = "198.51.100.0/24"          # an exposed zone (a partner's range, the client's beside it)
OUT = "198.51.100.250"               # the partner's host: one host


def _rid(group: str, kind: str, name: str) -> str:
    return f"/subscriptions/{SUB}/resourceGroups/{group}/providers/Microsoft.Network/{kind}/{name}"


def _lng(name: str, group: str, ip: str = "", space: tuple = (), bgp: str = "", fqdn: str = "") -> dict:
    props: dict = {"localNetworkAddressSpace": {"addressPrefixes": list(space)}}
    if ip:
        props["gatewayIpAddress"] = ip
    if fqdn:
        props["fqdn"] = fqdn
    if bgp:
        props["bgpSettings"] = {"asn": 65010, "bgpPeeringAddress": bgp}
    return {"id": _rid(group, "localNetworkGateways", name), "name": name, "location": "westeurope",
            "properties": props}


LNG = _lng("lng-paris", "rg-net", LNG_IP, (LNG_SPACE,), LNG_BGP)
LNG_APP = _lng("lng-app", "rg-app", APP_IP)
LNG_FQDN = _lng("lng-nantes", "rg-app", fqdn="vpn.example.org")      # a device known by its name alone
SITE = {"id": _rid("rg-wan", "vpnSites", "site-lyon"), "name": "site-lyon", "location": "westeurope",
        "properties": {"ipAddress": VPN_IP, "addressSpace": {"addressPrefixes": [VPN_SPACE]},
                       "vpnSiteLinks": [{"id": _rid("rg-wan", "vpnSites", "site-lyon/vpnSiteLinks/link-1"),
                                         "name": "link-1", "properties": {
                                             "ipAddress": LINK_IP,
                                             "bgpProperties": {"asn": 65020, "bgpPeeringAddress": LINK_BGP}}}]}}
_PEERINGS = _rid("rg-net", "expressRouteCircuits", "er-lille") + "/peerings/"
CIRCUIT = {"id": _rid("rg-net", "expressRouteCircuits", "er-lille"), "name": "er-lille", "location": "westeurope",
           "properties": {"peerings": [
               {"id": _PEERINGS + "AzurePrivatePeering", "name": "AzurePrivatePeering",
                "properties": {"peeringType": "AzurePrivatePeering", "primaryPeerAddressPrefix": ER_PRIVATE}},
               {"id": _PEERINGS + "MicrosoftPeering", "name": "MicrosoftPeering",
                "properties": {"peeringType": "MicrosoftPeering",
                               "microsoftPeeringConfig": {"advertisedPublicPrefixes": [ER_V4]},
                               "ipv6PeeringConfig": {"microsoftPeeringConfig": {
                                   "advertisedPublicPrefixes": [ER_V6]}}}}]}}


def _refusal(kind: str) -> dict:
    return {"error": {"code": "AuthorizationFailed", "message": (
        f"The client does not have authorization to perform action 'Microsoft.Network/{kind}/read'")}}


def _generic(gateway: dict) -> dict:
    """A local gateway as the subscription's resource listing gives it (ISO15c): its id, name, type, no
    properties."""
    return {"id": gateway["id"], "name": gateway["name"], "type": "Microsoft.Network/localNetworkGateways",
            "location": gateway["location"]}


def _arm(refused: str = "", gateways: tuple = (LNG, LNG_FQDN), groups_refused: tuple = (),
         typed: tuple | None = None) -> m.Arm:
    """tests/unit/test_client_network.py's network (its groups rg-net and rg-app), and the client's sites: the
    local gateways of each group, a VPN site, an ExpressRoute circuit; the subscription's listing by type
    (ISO15c) names `typed` (`gateways` by default). `refused`, `groups_refused`: what ARM refuses."""
    arm = tcn._arm(refused=refused)
    arm.serve(f"/subscriptions/{SUB}/resources", {"value": [_generic(g) for g in (gateways if typed is None
                                                                                  else typed)]})
    for group in ("rg-net", "rg-app"):
        path = f"/subscriptions/{SUB}/resourceGroups/{group}/providers/Microsoft.Network/localNetworkGateways"
        if group in groups_refused:
            arm.serve(path, _refusal("localNetworkGateways"), 403)
        else:
            arm.serve(path, {"value": [g for g in gateways if f"/resourceGroups/{group}/" in g["id"]]})
    for kind, items in (("vpnSites", [SITE]), ("expressRouteCircuits", [CIRCUIT])):
        path = f"/subscriptions/{SUB}/providers/Microsoft.Network/{kind}"
        arm.serve(path, *((_refusal(kind), 403) if kind == refused else ({"value": items},)))
    return arm


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    m.offline(monkeypatch)


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    path = tmp_path / "glorfindel-config.yaml"
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    return path


def _read(arm: m.Arm | None = None) -> dict:
    from glorfindel.providers.azure.client_network import read_client_network
    arm = arm or _arm()
    return read_client_network(arm.network(), arm.resources())


def _saved(arm: m.Arm | None = None, at: datetime | None = None) -> cn.Snapshot:
    return cn.save(_read(arm), at or datetime.now(timezone.utc), config.load_glorfindel_config().networks)


# ── The read ─────────────────────────────────────────────────────────────────────────────────

def test_the_read_lists_the_client_s_sites_and_writes_nothing():
    """M358: each site, its source named; a BGP peer a shipped private range holds is not doubled; a device
    known by its name alone has no address (no name resolved); the private peering is not read."""
    arm = _arm()
    read = _read(arm)
    assert read["unread"] == []
    assert read["local_gateways"] == [                    # by group: rg-app, then rg-net
        {"id": LNG_FQDN["id"], "name": "lng-nantes", "addresses": [], "prefixes": []},
        {"id": LNG["id"], "name": "lng-paris", "addresses": [LNG_IP], "prefixes": [LNG_SPACE]}]
    [site] = read["vpn_sites"]
    assert site["name"] == "site-lyon" and site["addresses"] == [VPN_IP, LINK_IP, LINK_BGP]
    assert site["prefixes"] == [VPN_SPACE]
    [circuit] = read["expressroute"]
    assert circuit["name"] == "er-lille" and circuit["addresses"] == [] and circuit["prefixes"] == [ER_V4, ER_V6]
    assert ER_PRIVATE not in json.dumps(read)
    assert arm.writes == [] and {r["method"] for r in arm.requests} == {"GET"}
    assert len(arm.sent("/vpnSites")) == 1 and len(arm.sent("/expressRouteCircuits")) == 1


# ── The guard: a site's address is the client's network ─────────────────────────────────────

@pytest.mark.parametrize("ip,entry,source", [
    (LNG_IP, f"{LNG_IP}/32", "local network gateway lng-paris"),
    (IN_LNG_SPACE, LNG_SPACE, "local network gateway lng-paris"),
    (VPN_IP, f"{VPN_IP}/32", "VPN site site-lyon"),
    (LINK_BGP, f"{LINK_BGP}/32", "VPN site site-lyon"),
    (IN_VPN_SPACE, VPN_SPACE, "VPN site site-lyon"),
    (IN_ER, ER_V4, "ExpressRoute circuit er-lille"),
    ("2001:db8:5::9", ER_V6, "ExpressRoute circuit er-lille"),
])
def test_an_address_of_a_site_of_the_client_is_never_blocked(ip, entry, source, cfg_file):
    """M358: the fact (R-B16) — before ISO15, each was blockable as an address of the Internet."""
    _saved()
    with pytest.raises(ProtectedAddressError, match=f"réseau du client \\({entry}, {source}\\)"):
        blockable_ip(ip)
    p = protection(ip)
    assert (p.entry, p.layer, p.source, p.degraded) == (entry, CLIENT, source, "")
    assert f"réseau du client : {source}" in held_words(ip)
    assert blockable_ip(INTERNET) == INTERNET


def test_a_private_bgp_peer_stays_held_by_the_shipped_range():
    _saved()
    assert protection(LNG_BGP).source == "plage privée livrée"


# ── A listing not read: said, the others read, nothing made blockable ────────────────────────

@pytest.mark.parametrize("refused,key,what", [
    ("vpnSites", "vpn_sites", "VPN sites"),
    ("expressRouteCircuits", "expressroute", "ExpressRoute circuits"),
])
def test_a_site_listing_refused_is_said_and_the_others_read(refused, key, what):
    read = _read(_arm(refused=refused))
    [unread] = read["unread"]
    assert (unread["key"], unread["what"], unread["code"]) == (key, what, "forbidden")
    assert read[key] == [] and read["local_gateways"] and read["vnets"]
    assert all(read[k] for k in ("vpn_sites", "expressroute") if k != key)


def test_a_group_refused_is_said_and_the_other_groups_read():
    """M359: the local gateways are listed by group; one refused is said, the others read."""
    read = _read(_arm(gateways=(LNG, LNG_APP), groups_refused=("rg-net",)))
    [unread] = read["unread"]
    assert (unread["key"], unread["what"], unread["code"]) == (
        "local_gateways", "local network gateways (group rg-net)", "forbidden")
    assert [g["name"] for g in read["local_gateways"]] == ["lng-app"]


def test_the_groups_a_listing_not_read_leaves_unknown_are_said():
    """M359: the VNets refused and (ISO15c) the subscription's listing by type too, the groups the VNets would
    have named are unknown — the local gateways' listing is partial, said; the groups the other listings name
    are still read. The listing by type read, no group is unknown (tests/unit/test_client_network.py)."""
    arm = _arm(refused="virtualNetworks")
    arm.serve(f"/subscriptions/{SUB}/resources", _refusal("resources"), 403)
    read = _read(arm)
    assert [(u["key"], u["what"], u["code"]) for u in read["unread"]] == [
        ("vnets", "VNet", "forbidden"),
        ("local_gateways", "local network gateways (the subscription's listing by type)", "forbidden"),
        ("local_gateways", "local network gateways (groups unknown)", "incomplete")]
    assert [g["name"] for g in read["local_gateways"]] == ["lng-nantes", "lng-paris"]


def test_a_group_refused_keeps_the_gateways_the_read_before_listed(cfg_file):
    """M359, M360: a partial read never makes blockable what the read before held — the earlier gateways kept,
    with the time they were read, said; what this read listed added to them."""
    earlier = datetime.now(timezone.utc) - timedelta(minutes=10)
    _saved(at=earlier)
    snap = _saved(_arm(gateways=(LNG, LNG_APP), groups_refused=("rg-net",)))
    assert snap.state == "partial" and snap.kept == {"local_gateways": earlier.isoformat()}
    assert {g["name"] for g in snap.local_gateways} == {"lng-paris", "lng-nantes", "lng-app"}
    assert "local network gateways (group rg-net)" in snap.degraded()
    assert f"la liste lue à {earlier.isoformat()[:16]} gardée" in snap.degraded()
    for ip, source in ((LNG_IP, "lng-paris"), (APP_IP, "lng-app")):
        with pytest.raises(ProtectedAddressError, match=f"local network gateway {source}"):
            blockable_ip(ip)


# ── A store written before ISO15; a store of a wrong shape ───────────────────────────────────

def test_a_store_written_before_iso15_still_reads_and_judges_no_single_host(cfg_file):
    """What an older store lists stays read (its addresses held); without the sites, no host of the exposed
    zone is verifiable until the next read — a site's address there could be one (as for SEC2c's NICs)."""
    cfg_file.write_text(f"network_zones:\n  exposed: [{PARTNER}]\n")
    _saved()
    body = json.loads(cn._STORE.read_text())
    for key in ("local_gateways", "vpn_sites", "expressroute"):
        del body[key]
    cn._STORE.write_text(json.dumps(body))
    snap = cn.load()
    assert snap.state == "fresh" and snap.local_gateways == () and "nics" in snap.listed
    with pytest.raises(ProtectedAddressError, match="VNet vnet-hub"):
        blockable_ip(tcn.IN_VNET)
    p = protection(OUT)
    assert p.layer == CLIENT and "sans local_gateways, vpn_sites, expressroute" in p.source
    assert blockable_ip(VPN_IP) == VPN_IP          # outside the zone, unknown to that store: until the next read


@pytest.mark.parametrize("shape,said", [
    ({"local_gateways": 42}, "'local_gateways' is not a list"),
    ({"vpn_sites": ["site-lyon"]}, "'vpn_sites[]' is not a table"),
    ({"vpn_sites": [{"name": "site-lyon", "addresses": VPN_IP}]}, "'vpn_sites[].addresses' is not a list"),
    ({"expressroute": [{"name": "er-lille", "prefixes": 7}]}, "'expressroute[].prefixes' is not a list"),
])
def test_a_site_list_of_a_wrong_shape_is_an_unreadable_one(shape, said, cfg_file):
    """M361: JSON, but not the shape the discovery writes — unreadable (decision 4), what is at fault said: the
    private ranges still refused, never a string read as no range."""
    cn._STORE.parent.mkdir(parents=True, exist_ok=True)
    cn._STORE.write_text(json.dumps({"read_at": datetime.now(timezone.utc).isoformat(), **shape}))
    snap = cn.load()
    assert snap.state == "unreadable" and said in snap.error
    with pytest.raises(ProtectedAddressError, match="liste du réseau du client illisible"):
        blockable_ip("10.1.1.5")


# ── The exposed zone ─────────────────────────────────────────────────────────────────────────

def test_a_site_s_device_in_the_exposed_zone_is_no_single_host(cfg_file):
    """M362: the address of a site's device, or of a prefix an ExpressRoute circuit advertises, is a whole site
    behind it — held, even in the exposed zone. A site's address space is a network of hosts, as a partner's
    range: the zone's declaration judges it (decision 6)."""
    cfg_file.write_text(f"network_zones:\n  exposed: [{PARTNER}]\n")
    _saved()
    for ip, said in ((LNG_IP, "local network gateway lng-paris"), (IN_ER, "ExpressRoute circuit er-lille")):
        p = protection(ip)
        assert p.layer == CLIENT and said in p.source, p
        with pytest.raises(ProtectedAddressError, match=said):
            blockable_ip(ip)
    for ip in (IN_LNG_SPACE, OUT):
        assert protection(ip).layer == EXPOSED and blockable_ip(ip) == ip
