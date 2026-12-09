"""ISO15c (#1831, R-B16: a local network gateway alone in its group, found by the subscription's listing by type).
Each mutant takes a piece back: the groups the listing by type names never read, the gateway alone in its group
unseen, its address blockable (M2555); the listing by type refused or failing unsaid, the read taken as whole
(M2556); the groups a listing not read leaves unknown unsaid when the listing by type failed too (M2557); the
listing unfiltered, every resource of the subscription listed (M2558); the watch's read given no resource client,
the listing by type never made (M2559). M2555–M2559, measured by tests/unit/test_client_sites_by_type.py and
tests/unit/test_client_sites.py."""
READ = "glorfindel/providers/azure/client_network.py"
_T = "tests/unit/test_client_sites_by_type.py::"
_S = "tests/unit/test_client_sites.py::"

MUTANTS = [
    ("M2555", "the groups the listing by type names never read: a gateway alone in its group unseen, its address "
              "blockable (ISO15c, R-B16)", READ,
     "    for group in _groups_of(f\"/resourceGroups/{g}\" for g in typed + _groups(seen)):\n",
     "    for group in _groups_of(f\"/resourceGroups/{g}\" for g in _groups(seen)):\n"),
    ("M2556", "the listing by type refused or failing unsaid: the read taken as whole, the gateway read before "
              "dropped (ISO15c)", READ,
     "        missed.append((\"the subscription's listing by type\", exc))\n",
     ""),
    ("M2557", "the listing by type failed, the groups a listing not read leaves unknown unsaid (ISO15c)", READ,
     "        missed += [(\"groups unknown\", f\"{u.get('what')} not read\") for u in seen.get(\"unread\") or []]\n",
     ""),
    ("M2558", "the listing by type unfiltered: every resource of the subscription listed (ISO15c)", READ,
     "resources.resources.list(filter=f\"resourceType eq '{GATEWAY_TYPE}'\")",
     "resources.resources.list()"),
    ("M2559", "the watch's read given no resource client: the listing by type never made (ISO15c)", READ,
     "        return read_client_network(self._network, _resource_client(self))\n",
     "        return read_client_network(self._network)\n"),
]
TESTS = {
    "M2555": f"{_T}test_a_gateway_alone_in_its_group_is_seen_and_its_address_never_blocked",
    "M2556": (f"{_T}test_the_listing_by_type_not_read_is_said_and_the_gateway_read_before_kept "
              f"{_T}test_no_resource_client_is_said_never_a_whole_read"),
    "M2557": f"{_S}test_the_groups_a_listing_not_read_leaves_unknown_are_said",
    "M2558": f"{_T}test_the_listing_by_type_is_one_request_filtered_on_the_type_and_writes_nothing",
    "M2559": f"{_T}test_the_connector_s_read_lists_the_gateways_by_type",
}
