"""ISO19 (#1717, R-B14: an IPv6 block under a rule name Azure takes). Each mutant takes a piece back: the IPv6
name keeping its `:` as before, a name Azure refuses — the block failed, the address left open (M386); the reset
and the paths away from a NIC no longer reading the IPv6 form, the block left on (M387); an IPv4 written as IPv6
verified under its written form, the block it placed read as missing (M388); a gone VM's IPv6 block, its entry
lost, read as nobody's: `not_found`, the rule left unsaid (M389); the second name (I4A) cut back to the IPv4 way,
two neighbours of an attacker under one name (M394). M386–M389 and M394, measured by tests/unit/test_block_ipv6.py."""
NAMES = "glorfindel/providers/azure/block_names.py"
_T = "tests/unit/test_block_ipv6.py::"

MUTANTS = [
    ("M386", "an IPv6 block named with its `:` as before: a name Azure refuses, the address left open (ISO19, "
             "R-B14)", NAMES,
     "            return BLOCK_PREFIX + _token(int(addr))\n",
     "            return BLOCK_PREFIX + str(addr)\n"),
    ("M387", "a block's name on a NIC no longer read in its IPv6 form: the reset and a bare NIC's sweep leave it "
             "(ISO19)", NAMES,
     "    if m := _VM_V6.match(name):\n",
     "    if False:\n"),
    ("M388", "an IPv4 written as IPv6 verified under its written form: its block read as missing (ISO19, SEC2b)",
     "glorfindel/providers/azure/verify_block.py",
     "        ip = _entry_ip(_load_block_entries(resource_id), ip)\n",
     ""),
    ("M389", "a gone VM's IPv6 block, its entry lost, read as nobody's: `not_found`, the rule unsaid (ISO19)",
     "glorfindel/providers/azure/unblock_away.py",
     "        v6 = v6_base(prefix, \"\") is not None     # an IPv6's on a NIC names no VM: the address and the mark "
     "(ISO19)\n",
     "        v6 = False\n"),
    ("M394", "an IPv6 block's second name (I4A) cut the IPv4 way: two neighbours under one name (ISO19)",
     "glorfindel/providers/azure/network.py",
     "        if second := v6_second(base):                 # an IPv6 block's: its token shifted, whole (ISO19)\n",
     "        if False:\n"),
]
TESTS = {
    "M386": (f"{_T}test_an_ipv6_block_on_the_vm_is_placed_verified_and_lifted "
             f"{_T}test_an_ipv6_perimeter_block_is_placed_verified_and_lifted"),
    "M387": (f"{_T}test_the_reset_takes_off_an_ipv6_block_on_the_vm_and_keeps_the_perimeters "
             f"{_T}test_a_bare_nics_ipv6_block_on_the_nsg_it_carried_is_taken_off"),
    "M388": f"{_T}test_an_ipv4_written_as_ipv6_is_named_verified_and_lifted_as_its_ipv4",
    "M389": f"{_T}test_a_gone_vms_ipv6_block_without_its_entry_is_said",
    "M394": f"{_T}test_two_neighbour_addresses_never_share_a_second_name",
}
