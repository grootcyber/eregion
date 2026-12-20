"""TSU1 (#2119): three holes the reviews of CHN1/WSUB1, N1219a and N1220c left in their tests, each held now.

M4664: a key added to caller_who.WINDOW_WHY that the engine's window can give, with no case in the hand-written list
of tests/unit/test_engine_channel.py — passed unseen before.
M4665: the unblock reads the NSG of a perimeter taken off the subnet (N1219a) as its own for the address: another
VM's block there, nsg-subnet governing it still, taken off with web's — that VM open again.
M4666: the reset does the same (sweep.py): by design it takes only web's NICs' names there and keeps the perimeter
pair; another VM's pair taken off.
The guard of N1220c (`bare += [] if unknown else [t0]`, providers/azure/verify.py) is DOC25's to hold (#2115, M4518,
its case in test_a_pair_in_our_altered_quarantine_says_its_rules_gone): no mutant in double here.

M4664–M4666, the lot's whole range."""
CALLER_WHO = "glorfindel/caller_who.py"
UNBLOCK = "glorfindel/providers/azure/unblock.py"
SWEEP = "glorfindel/providers/azure/sweep.py"
_A = "tests/unit/test_release_away.py"
_WHY = "tests/unit/test_engine_channel.py::test_each_why_the_engines_window_can_give_has_its_case"
_UNBLOCK = " ".join(f"{_A}::test_the_unblock_leaves_another_vms_block_on_the_nsg_of_its_perimeter_taken_off_the_subnet"
                    f"[{own}-{other}]" for own in ("bare-nic", "own-nsg") for other in ("another-vm", "a-homonym"))
_RESET = " ".join(f"{_A}::test_the_reset_leaves_another_vms_block_on_the_nsg_of_its_perimeter_taken_off_the_subnet"
                  f"[{own}-{other}]" for own in ("bare-nic", "own-nsg") for other in ("another-vm", "a-homonym"))

MUTANTS = [
    ("M4664", "a why of the engine's window added to WINDOW_WHY with no case in the test's list: passed unseen "
     "(TSU1)", CALLER_WHO,
     "    NOT_ENGINE: \"in the Stratus engine's window on its subscription, not by the engine: real\",\n",
     "    NOT_ENGINE: \"in the Stratus engine's window on its subscription, not by the engine: real\",\n"
     "    \"engine_expired\": \"in the Stratus engine's window on its subscription, but its credential expired: "
     "real\",\n"),
    ("M4665", "the unblock takes every block of the address on the NSG of its perimeter taken off the subnet: another "
     "VM's pair there gone, that VM open again (TSU1)", UNBLOCK,
     "                    mine = _nic_owns(r, hashed, names, t.get(\"private_ips\") or None, older, judge)\n",
     "                    mine = _nic_owns(r, hashed, names, t.get(\"private_ips\") or None, older, judge) or bool(\n"
     "                        t.get(\"out_of_sight\")) and name.lower().startswith(self._block_rule_prefix(ip))\n"),
    ("M4666", "the reset takes every NIC's block on the NSG of its perimeter taken off the subnet: another VM's pair "
     "there gone (TSU1)", SWEEP,
     "                mine = _nic_owns(r, hashed, owned, t.get(\"private_ips\") or None, older, judge) or \\\n",
     "                mine = _nic_owns(r, hashed, owned, t.get(\"private_ips\") or None, older, judge) or bool(\n"
     "                    t.get(\"out_of_sight\") and prefix) or \\\n"),
]

TESTS = {
    "M4664": _WHY,
    "M4665": _UNBLOCK,
    "M4666": _RESET,
}
