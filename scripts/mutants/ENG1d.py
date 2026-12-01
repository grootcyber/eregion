"""ENG1d (#1446): read protection descriptions in both languages on the watch."""
ZONE = "glorfindel/exposed_zone.py"
NETWORK = "glorfindel/client_network_watch.py"
_EXPOSED_TEST = "tests/unit/test_exposed_zone.py::"
_NETWORK_TEST = "tests/unit/test_client_network.py::"
_DETAILS = _EXPOSED_TEST + "test_exposed_inventory_reads_protection_details_in_either_language"

MUTANTS = [
    ("M9016", "the write-time guard no longer recognizes the English exposed zone source", ZONE,
     'held.source.startswith(("zone exposée", "exposed zone"))', 'held.source.startswith("zone exposée")'),
    ("M9017", "the write-time guard no longer recognizes the French exposed zone source", ZONE,
     'held.source.startswith(("zone exposée", "exposed zone"))', 'held.source.startswith("exposed zone")'),
    ("M9018", "Azure-reserved addresses described in English appear in the exposed inventory", ZONE,
     '("Azure-reserved address", "network or broadcast address")', '("network or broadcast address",)'),
    ("M9019", "broadcast addresses described in English appear in the exposed inventory", ZONE,
     '("Azure-reserved address", "network or broadcast address")', '("Azure-reserved address",)'),
    ("M9020", "the exposed inventory repeats the English single-host suffix", ZONE,
     '.removesuffix(": not a single host")', ""),
    ("M9021", "overlap detection misses a named network described in English", NETWORK,
     'for marker in ("réseau nommé", "named network"):', 'for marker in ("réseau nommé",):'),
    ("M9022", "the watch no longer filters overlaps with English shipped private ranges", NETWORK,
     '("plage privée livrée", "shipped private range")', '("plage privée livrée",)'),
]

TESTS = {
    "M9016": _EXPOSED_TEST + "test_mark_refuses_a_protected_exposed_zone_in_either_language",
    "M9017": _EXPOSED_TEST + "test_mark_refuses_a_protected_exposed_zone_in_either_language",
    "M9018": _DETAILS,
    "M9019": _DETAILS,
    "M9020": _DETAILS,
    "M9021": _NETWORK_TEST + "test_overlap_recognizes_the_same_named_network_in_either_language",
    "M9022": _NETWORK_TEST + "test_start_lines_filter_shipped_private_overlaps_in_either_language",
}
