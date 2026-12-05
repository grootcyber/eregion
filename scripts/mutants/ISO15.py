"""ISO15 (#1709, R-B16: the client's sites read before a block). Each mutant takes a piece back: the sites read but
never held, their addresses blockable as the Internet's (M358); a group of the local gateways refused, or the groups
a listing not read leaves unknown, unsaid — the list read whole, the gateways the read before held emptied (M359); a
read in part keeping the read before alone, what it listed of a new gateway left blockable (M360); a store whose
sites are of another shape read as a list (M361); a site's device in the exposed zone judged one host, blockable
(M362). M358–M362, measured by tests/unit/test_client_sites.py."""
NETWORK = "glorfindel/client_network.py"
_S = "tests/unit/test_client_sites.py::"

MUTANTS = [
    ("M358", "the client's sites read, never held: their addresses blockable as the Internet's (ISO15, R-B16)",
     NETWORK,
     "        for key, word in _SITES.items():\n            for s in getattr(self, key):\n",
     "        for key, word in ():\n            for s in getattr(self, key):\n"),
    ("M359", "a group of the local gateways refused, or the groups left unknown, unsaid: the read taken as whole "
             "(ISO15)", "glorfindel/providers/azure/client_network.py",
     "    if missed:\n        raise _Partial(items, missed)\n",
     "    if False:\n        raise _Partial(items, missed)\n"),
    ("M360", "a read in part keeps the read before alone: a gateway it listed anew left blockable (ISO15)", NETWORK,
     "            body[k] += added\n",
     ""),
    ("M361", "a store whose sites are of another shape read as a list (ISO15)", NETWORK,
     "    for k in _SITES:          # ISO15: a site's addresses and prefixes, each a list\n",
     "    for k in ():          # ISO15: a site's addresses and prefixes, each a list\n"),
    ("M362", "a site's device in the exposed zone judged one host: blockable (ISO15)", "glorfindel/exposed_zone.py",
     "    return _site_said(addr, snap)\n",
     "    return \"\"\n"),
]
TESTS = {
    "M358": (f"{_S}test_an_address_of_a_site_of_the_client_is_never_blocked "
             f"{_S}test_a_site_s_device_in_the_exposed_zone_is_no_single_host"),
    "M359": (f"{_S}test_a_group_refused_is_said_and_the_other_groups_read "
             f"{_S}test_the_groups_a_listing_not_read_leaves_unknown_are_said "
             f"{_S}test_a_group_refused_keeps_the_gateways_the_read_before_listed"),
    "M360": f"{_S}test_a_group_refused_keeps_the_gateways_the_read_before_listed",
    "M361": f"{_S}test_a_site_list_of_a_wrong_shape_is_an_unreadable_one",
    "M362": f"{_S}test_a_site_s_device_in_the_exposed_zone_is_no_single_host",
}
