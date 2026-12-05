"""ISO15b (#1715, R-B16: the client's sites said at the watch's start). Each mutant takes a piece back: a site's device
in the exposed zone held without a word at the start (M376); a prefix an ExpressRoute circuit advertises in the zone
held without a word (M377); the inventory line counting the sites wrong (M378). M376–M378, measured by
tests/unit/test_client_sites_said.py; M379–M380 returned (the ARM read of case 4 waits for the maintainer, Q23)."""
ZONE = "glorfindel/exposed_zone.py"
_S = "tests/unit/test_client_sites_said.py::"

MUTANTS = [
    ("M376", "a site's device in the exposed zone held without a word at the start (ISO15b, R-B16)", ZONE,
     "             | {_addr(f.get(\"address\")) for f in snap.frontends} | set(holders(snap)) | _site_devices(snap)\n",
     "             | {_addr(f.get(\"address\")) for f in snap.frontends} | set(holders(snap))\n"),
    ("M377", "a prefix an ExpressRoute circuit advertises in the exposed zone held without a word (ISO15b)", ZONE,
     "    for c in snap.expressroute:\n",
     "    for c in ():\n"),
    ("M378", "the inventory line counts the client's sites wrong: the ExpressRoute circuits left out (ISO15b)",
     "glorfindel/client_network_watch.py",
     "    return len(snap.local_gateways) + len(snap.vpn_sites) + len(snap.expressroute)\n",
     "    return len(snap.local_gateways) + len(snap.vpn_sites)\n"),
]
TESTS = {
    "M376": (f"{_S}test_a_site_s_device_in_the_exposed_zone_is_named_at_the_start "
             f"{_S}test_a_zone_holding_only_a_site_says_it"),
    "M377": f"{_S}test_an_expressroute_prefix_in_the_exposed_zone_is_named_at_the_start",
    "M378": (f"{_S}test_the_inventory_line_counts_the_client_s_sites "
             f"{_S}test_the_log_of_each_read_counts_the_client_s_sites"),
}
