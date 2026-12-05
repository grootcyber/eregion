"""ISO7a (#1690): what the isolation by rules (the fallback) doesn't cover, said, never « verified ». M321:
`VirtualNetwork` before the deny read again as a public range's outsider (R-A07) — the allow that lets a VNet
numbered in a public range through is missed, « verified ». M322: a NIC that forwards (R-A09), M195: a NIC in two
subnets behind a subnet's NSG (R-A12) — held for its own addresses only, said « verified » again. M196: the NIC's own
NSG governs all its ip-configurations — said partial there, the exemption gone (the witness). M197: the same address
in another VNet behind the NSG (R-A08) not looked for, nobody named; M198: its listing unread, said as « nobody ».
M199: behind a subnet's NSG, a NIC missing from the listing (R-C02) — its rule taken off as an orphan. Measured by
tests/unit/test_fallback_said.py: the verdict, the outcome's note, the journal, the fake Azure's rules left.
"""
_REACH = "glorfindel/providers/azure/fallback_reach.py"
_T = "tests/unit/test_fallback_said.py::"

MUTANTS = [
    ("M321", "the isolation's check reads `VirtualNetwork` before the deny as it reads a block's card side: a VNet "
             "numbered in a public range — its allow missed, the isolation said « verified » (ISO7a, R-A07)",
     "glorfindel/providers/azure/verify.py",
     '"outbound_src": t["private_ips"] or None, "outbound_dst": None, "own_vnet": True}\n',
     '"outbound_src": t["private_ips"] or None, "outbound_dst": None, "own_vnet": False}\n'),
    ("M322", "a NIC that forwards traffic held by a deny bounded to its own addresses: what it forwards passes, the "
             "isolation said « verified » (ISO7a, R-A09)",
     _REACH, '    if t.get("forwarding") and not (', '    if False and not ('),
    ("M195", "a NIC whose ip-configurations sit in two subnets, held on one subnet's NSG: the other subnet's "
             "ip-configuration passes, the isolation said « verified » (ISO7a, R-A12)",
     _REACH, "    if len({s.lower() for s in t.get(\"ip_subnets\") or []}) > 1 and not on_own:\n",
     "    if False:\n"),
    ("M196", "a NIC in two subnets held on its own NSG, which governs all its ip-configurations: said partial, a "
             "card for an isolation that holds (ISO7a, R-A12's witness)",
     _REACH, "    if len({s.lower() for s in t.get(\"ip_subnets\") or []}) > 1 and not on_own:\n",
     "    if len({s.lower() for s in t.get(\"ip_subnets\") or []}) > 1:\n"),
    ("M197", "the fallback's deny cuts a NIC of another VNet that carries the same address: not looked for, the other "
             "VM named nowhere (ISO7a, R-A08)",
     "glorfindel/providers/azure/isolation.py",
     "                    note_same_address(self._network, guard, t, nsg_rg, nsg_name, ips, mates)  # R-A08: said, not moved\n",
     "                    pass\n"),
    ("M198", "the NIC listing unread while looking for the same address in another VNet: said as « nobody », never "
             "« not known » (ISO7a, R-A08)",
     _REACH, '        guard.setdefault("same_address_unread", []).append(\n', "        [].append(\n"),
    ("M199", "behind a subnet's NSG, a NIC of the subnet missing from the NIC listing: its rule taken for an orphan "
             "and taken off (ISO7a, R-C02)",
     "glorfindel/providers/azure/sweep.py",
     "                elif subnets and (why := unlisted(subnets)):\n",
     "                elif False and (why := unlisted(subnets)):\n"),
]

TESTS = {
    "M321": f"{_T}test_virtualnetwork_before_the_deny_bypasses_a_vnet_in_a_public_range",
    "M322": f"{_T}test_a_forwarding_nic_behind_a_shared_nsg_is_said_partial",
    "M195": f"{_T}test_a_nic_in_two_subnets_is_said_partial",
    "M196": f"{_T}test_one_subnet_or_the_nics_own_nsg_stays_verified",
    "M197": f"{_T}test_the_same_address_in_another_vnet_is_said_both_vms_named",
    "M198": f"{_T}test_the_nic_listing_unread_is_said_unknown",
    "M199": f"{_T}test_a_subnet_nsg_whose_nic_is_missing_from_the_listing_keeps_its_rules",
}
