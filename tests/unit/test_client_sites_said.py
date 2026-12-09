"""ISO15b (#1715, R-B16, the review r1 of ISO15): the client's sites said at the watch's start.

The fact, after ISO15: the guard holds a site's device address and the prefixes an ExpressRoute circuit advertises,
even in the exposed zone — but the lines the watch says at its start did not name them. `exposed_zone.contents`
listed the shared addresses, the appliances, the addresses no known NIC holds; a VPN device in a partner's range
was held without a word, and the inventory line counted the VNets and the public addresses alone, never the sites.
`docs/glorfindel.md` (« Dite fort au démarrage ») promises what the zone holds that is no single host.

The read goes through the pinned SDK's own client on an in-memory ARM (tests/unit/sdk_mgmt.py), as
tests/unit/test_client_sites.py does. Every identifier is made up (repository public): documentation addresses
(RFC 5737, RFC 3849), example names. No Azure, no model.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import pytest

from glorfindel import client_network as cn
from glorfindel import client_network_watch as cnw
from glorfindel import config
from glorfindel.response.policy import CLIENT, EXPOSED, protection

from . import sdk_mgmt as m
from . import test_client_sites as tcs

PARTNER = tcs.PARTNER                 # 198.51.100.0/24: a partner's range declared exposed, the client's sites in it
OTHER = "192.0.2.0/25"                # a second zone: the VPN site's device (192.0.2.10) and its link's in it


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    m.offline(monkeypatch)


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    path = tmp_path / "glorfindel-config.yaml"
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    return path


def _saved(arm: m.Arm | None = None) -> cn.Snapshot:
    return cn.save(tcs._read(arm), datetime.now(timezone.utc), config.load_glorfindel_config().networks)


def _note_of(zone: str, lines) -> str:
    [said] = [t for lvl, t in lines if lvl == "note"
              and t.startswith(f"Exposed zone {zone}: shared or unverifiable addresses stay protected")]
    return said


# ── Case 1: what the zone holds that is no single host names the client's sites ───────────────

def test_a_site_s_device_in_the_exposed_zone_is_named_at_the_start(cfg_file):
    """M376: the device address of a local network gateway, of a VPN site and of its link, in a zone, is named at
    the start with its source — held, as the guard holds it (ISO15). Before ISO15b: held without a word."""
    cfg_file.write_text(f"network_zones:\n  exposed: [{PARTNER}, {OTHER}]\n")
    _saved()
    lines = cnw.start_lines(config.load_glorfindel_config())
    partner, other = _note_of(PARTNER, lines), _note_of(OTHER, lines)
    assert f"{tcs.LNG_IP} (local network gateway lng-paris, a site of the client)" in partner
    assert f"{tcs.VPN_IP} (VPN site site-lyon, a site of the client)" in other
    assert f"{tcs.LINK_IP} (VPN site site-lyon, a site of the client)" in other
    assert f"{tcs.LINK_BGP} (VPN site site-lyon, a site of the client)" in other
    assert "site-lyon" not in partner and "lng-paris" not in other            # each zone its own
    for ip in (tcs.LNG_IP, tcs.VPN_IP, tcs.LINK_IP):                            # what is said is what is held
        assert protection(ip).layer == CLIENT


def test_an_expressroute_prefix_in_the_exposed_zone_is_named_at_the_start(cfg_file):
    """M377: a prefix a Microsoft peering advertises, overlapping a zone, is named — a whole site behind it."""
    cfg_file.write_text(f"network_zones:\n  exposed: [{PARTNER}]\n")
    _saved()
    partner = _note_of(PARTNER, cnw.start_lines(config.load_glorfindel_config()))
    assert f"{tcs.ER_V4} (ExpressRoute circuit er-lille, a prefix a site of the client advertises)" in partner
    assert protection(tcs.IN_ER).layer == CLIENT


def test_a_site_s_address_space_is_not_named_the_zone_s_declaration_judges_it(cfg_file):
    """Decision 6, unchanged by ISO15b: a site's address space is a network of hosts, as a partner's range — its
    hosts stay blockable in the zone, never named as held."""
    cfg_file.write_text(f"network_zones:\n  exposed: [{PARTNER}]\n")
    _saved()
    partner = _note_of(PARTNER, cnw.start_lines(config.load_glorfindel_config()))
    assert tcs.LNG_SPACE not in partner and tcs.IN_LNG_SPACE not in partner
    assert protection(tcs.IN_LNG_SPACE).layer == EXPOSED


def test_a_zone_holding_only_a_site_says_it(cfg_file):
    """M376: a zone whose only address that is no single host is a site's device still has its note — before
    ISO15b, no note at all: the zone said as if every address in it were one host."""
    zone = "198.51.100.96/28"                     # 198.51.100.110, the VPN device, and nothing else read
    cfg_file.write_text(f"network_zones:\n  exposed: [{zone}]\n")
    _saved()
    assert f"{tcs.LNG_IP} (local network gateway lng-paris" in _note_of(zone, cnw.start_lines(config.load_glorfindel_config()))


def test_a_site_whose_name_reads_like_a_reserved_address_is_still_named(cfg_file):
    """The review r1 of ISO15b: the reserved addresses were told by a word in the text (« diffusion »,
    « réservée »), and a site's name from Azure is in it — a gateway « lng-diffusion », held as every site,
    was never named, and a zone holding only it had no note. Told by the head of the text now."""
    zone = "198.51.100.96/28"                     # 198.51.100.110, the gateway's device, and nothing else read
    cfg_file.write_text(f"network_zones:\n  exposed: [{zone}]\n")
    _saved(tcs._arm(gateways=(tcs._lng("lng-diffusion", "rg-net", tcs.LNG_IP),)))
    assert protection(tcs.LNG_IP).layer == CLIENT                              # held, as every site (ISO15)
    note = _note_of(zone, cnw.start_lines(config.load_glorfindel_config()))
    assert f"{tcs.LNG_IP} (local network gateway lng-diffusion, a site of the client)" in note


def test_a_site_s_name_is_escaped_on_the_watch_s_console(cfg_file):
    """The name comes from Azure: printed as text, its markup escaped like the other lines' (rich)."""
    from rich.console import Console

    from glorfindel.watch.networks import say_networks
    cfg_file.write_text(f"network_zones:\n  exposed: [{PARTNER}]\n")
    odd = tcs._lng("[bold]lng-x[/bold]", "rg-net", tcs.LNG_IP)
    _saved(tcs._arm(gateways=(odd,)))
    console = Console(record=True, width=600)
    say_networks(console, dry_run=False)
    assert f"{tcs.LNG_IP} (local network gateway [bold]lng-x[/bold], a site of the client)" in console.export_text()


# ── Case 1: the inventory line counts the sites ─────────────────────────────────────────────

def test_the_inventory_line_counts_the_client_s_sites(cfg_file):
    """M378: the start line says the sites read — two local gateways, a VPN site, a circuit: 4."""
    _saved()
    [line] = [t for lvl, t in cnw.start_lines(config.load_glorfindel_config())
              if lvl == "info" and t.startswith("Client network inventory read at")]
    assert ", 4 client sites. The client network is protected from blocks" in line


def test_the_log_of_each_read_counts_the_client_s_sites(cfg_file, caplog):
    """M378: the line of the log at each whole read says them too; none read, 0."""
    with caplog.at_level(logging.INFO, logger="glorfindel.client_network"):
        cnw.refresh(lambda: tcs._read(), config.load_glorfindel_config())
    assert any(r.getMessage().endswith(", 4 client sites") and "Client network inventory read:" in r.getMessage()
               for r in caplog.records)
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="glorfindel.client_network"):
        cnw.refresh(lambda: tcs._read(tcs._arm(gateways=())) | {"vpn_sites": [], "expressroute": []},
                    config.load_glorfindel_config())
    assert any(r.getMessage().endswith(", 0 client sites") for r in caplog.records)


# ── Case 3: the cost of the read by group, held as docs/azure.md says it ─────────────────────

def _gateways(group: str) -> str:
    return f"/subscriptions/{tcs.SUB}/resourceGroups/{group}/providers/Microsoft.Network/localNetworkGateways"


def test_each_read_adds_one_call_per_group_and_one_per_site_listing():
    """docs/azure.md: one GET of the local gateways per group the other listings name (here rg-net, rg-app), one
    for the VPN sites, one for the circuits, and (ISO15c) one of the subscription's resources by type — a page
    each, G + 3; nothing written."""
    arm = tcs._arm()
    tcs._read(arm)
    assert sorted(r["path"] for r in arm.sent("/localNetworkGateways")) == [_gateways("rg-app"), _gateways("rg-net")]
    assert len(arm.sent(f"/subscriptions/{tcs.SUB}/resources")) == 1
    assert len(arm.sent("/vpnSites")) == 1 and len(arm.sent("/expressRouteCircuits")) == 1 and arm.writes == []


def test_a_429_the_sdk_retries_leaves_the_read_whole():
    """A throttled group the SDK's retry absorbs costs one call more, and no partial read."""
    arm = tcs._arm(gateways=(tcs.LNG, tcs.LNG_APP))
    arm.once(_gateways("rg-net"), {"error": {"code": "TooManyRequests", "message": "throttled"}}, 429)
    read = tcs._read(arm)
    assert read["unread"] == [] and {g["name"] for g in read["local_gateways"]} == {"lng-paris", "lng-app"}
    assert len(arm.sent(_gateways("rg-net"))) == 2


def test_a_group_gone_makes_the_read_partial_the_zone_inactive_until_the_next_whole_read(cfg_file):
    """docs/azure.md: a group deleted between two listings (ARM's 404) is a group not read — the list partial,
    said, the exposed zone inactive, the card open; the next whole read closes it. On the prudent side."""
    from glorfindel import escalations
    cfg_file.write_text(f"network_zones:\n  exposed: [{PARTNER}]\n")
    cfg = config.load_glorfindel_config()
    arm = tcs._arm(gateways=(tcs.LNG, tcs.LNG_APP))
    arm.serve(_gateways("rg-app"), {"error": {"code": "ResourceGroupNotFound",
                                              "message": "Resource group 'rg-app' could not be found."}}, 404)
    snap = cnw.refresh(lambda: tcs._read(arm), cfg)
    assert snap.state == "partial" and "local network gateways (group rg-app)" in snap.degraded()
    [unread] = snap.unread
    assert unread["code"] == "not_found"
    assert any(lvl == "loud" and t.startswith("Exposed zone inactive") for lvl, t in cnw.start_lines(cfg, snap))
    assert protection(tcs.OUT).layer == CLIENT                                 # the zone's host held meanwhile
    assert [e for e in escalations.pending() if e["escalation_type"] == cn.CARD_TYPE]
    snap = cnw.refresh(lambda: tcs._read(tcs._arm(gateways=(tcs.LNG, tcs.LNG_APP))), cfg)
    assert snap.state == "fresh" and protection(tcs.OUT).layer == EXPOSED
    assert not [e for e in escalations.pending() if e["escalation_type"] == cn.CARD_TYPE]
