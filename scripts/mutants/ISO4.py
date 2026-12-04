"""ISO4 (#1533, R-B01): a service tag before a block counts as covering the address it may hold. Each mutant takes
back one piece: the tag read as covering nothing again (M9573, the one the issue names: the block said `blocked`,
its check verified, the attacker through — caught by I3 on the machine's tag allow, `_networks`' `tag_allow`); the
check's « may cover » dropped for the sides of an allow (M9574: block, check, perimeter, all read through
`_shadowing_rules`); the readiness check blind to a tag again (M9575); a customer's deny by tag read as dropping the
attacker (M9576) or a homonym's deny by tag as this NIC's (M9577), the strict reading lost; the in-memory Azure no
longer resolving a tag (M9578: the reproduction's oracle, AzureCloud holding the attacker, gone); a platform tag
(AzureLoadBalancer, AzurePlatform*: 168.63.129.16, 169.254.169.254) counted as possibly the attacker again, at the
block (M9579) or the readiness check (M9580). Measured by
tests/unit/test_service_tags.py, M9573 by the invariants (caught 3 rounds out of 3 at 60 sequences)."""
NSG = "glorfindel/providers/azure/nsg.py"
ADDR = "glorfindel/providers/azure/nsg_addresses.py"   # ISO4b: the address fields moved out of nsg.py
_UNIT = "tests/unit/test_service_tags.py"
_FAKE = "tests/unit/fake_azure.py"

MUTANTS = [
    ("M9573", "a service tag read as covering no address again: an allow of AzureCloud before the block unseen, the "
              "block said held and verified (ISO4, R-B01)", ADDR,
     "        return tags and not addr.is_private and not low.startswith(_PLATFORM)\n", "        return False\n"),
    ("M9574", "the sides of an allow read strictly: « may cover » no longer passed to a tag, the block and its "
              "check blind to it (ISO4)", NSG,
     "        if _side_covers(r, \"source\", src, tags=True) and _side_covers(r, \"destination\", dst, tags=True):\n",
     "        if _side_covers(r, \"source\", src) and _side_covers(r, \"destination\", dst):\n"),
    ("M9575", "the readiness check blind to an allow by tag again: only `*`, `Internet` and the whole range flagged "
              "(ISO4)", ADDR,
     "        return p not in (\"\", \"virtualnetwork\") and not p.startswith(_PLATFORM)\n", "        return False\n"),
    ("M9576", "a customer's deny naming a tag on the VM's side read as dropping the attacker: the allow after it "
              "taken as never reached (ISO4, I3P)", NSG,
     "    return all(_side_covers(rule, own, [a]) for a in ips)          # each address, not one\n",
     "    return all(_side_covers(rule, own, [a], tags=True) for a in ips)          # each address, not one\n"),
    ("M9577", "a homonym's deny aimed at a tag read as applying to the NIC's addresses (ISO4, L24)", NSG,
     "    return _side_covers(rule, side, ips or None)\n",
     "    return _side_covers(rule, side, ips or None, tags=True)\n"),
    ("M9578", "the in-memory Azure no longer resolves a service tag: AzureCloud never holds the attacker, the "
              "reproduction's oracle gone (ISO4)", _FAKE,
     "    if low in SERVICE_TAGS:                # a service tag holds its own public ranges (ISO4, R-B01)\n"
     "        return any(ipaddress.ip_address(ip) in n for n in SERVICE_TAGS[low])\n", ""),
    ("M9579", "a platform tag (AzureLoadBalancer, AzurePlatformDNS…) read as possibly holding the attacker: an allow "
              "of the load balancer's probe said to bypass a block (ISO4, review)", ADDR,
     "        return tags and not addr.is_private and not low.startswith(_PLATFORM)\n",
     "        return tags and not addr.is_private\n"),
    ("M9580", "the readiness check flags an allow from a platform tag again, the load balancer's probe taken for the "
              "internet (ISO4, review)", ADDR,
     "        return p not in (\"\", \"virtualnetwork\") and not p.startswith(_PLATFORM)\n",
     "        return p not in (\"\", \"virtualnetwork\")\n"),
]
TESTS = {mid: _UNIT for mid in ("M9574", "M9575", "M9576", "M9577", "M9578", "M9579", "M9580")}
