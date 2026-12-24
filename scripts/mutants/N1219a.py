"""N1219a (#2099): a block entry promoted to a perimeter on the subnet's NSG, that NSG taken off the subnet by the
customer and the VM blocked again on the new one: the unblock and the reset read the NSGs out of their sight from the
entries' placements alone — the perimeter's NSG never swept for the VM's NICs' names, an earlier version's pair left
there behind a `unblocked` (I7, the Mutants run of the night of 19/12, seed 819118191).

M4425–M4428 of the lot's range (M4425–M4434)."""
AWAY = "glorfindel/providers/azure/away.py"
UNBLOCK = "glorfindel/providers/azure/unblock.py"
SWEEP = "glorfindel/providers/azure/sweep.py"
_A = "tests/unit/test_release_away.py"
# A NIC with its own NSG: a bare one is looked for on every NSG since N1224b (#2198), the frozen sequence's web too
# (test_n1219a_…, tests/unit/test_invariant_regressions.py) — it stays green under M4425.
_UNBLOCK = (f"{_A}::test_the_unblock_takes_off_its_nics_rule_on_the_nsg_of_its_perimeter_taken_off_the_subnet[own-nsg] "
            f"{_A}::test_the_unblock_says_an_older_name_on_the_nsg_of_its_perimeter_taken_off_the_subnet[own-nsg]")
_RESET = (f"{_A}::test_the_reset_takes_off_its_nics_rule_on_the_nsg_of_its_perimeter_taken_off_the_subnet"
          "[own-nsg]")
_HELPER = f"{_A}::test_a_vm_block_entry_adds_no_view_of_its_mirrored_nsg"

MUTANTS = [
    ("M4425", "the unblock reads the NSGs out of its sight from the placements alone: a perimeter's NSG taken off "
     "the subnet never swept, an earlier version's pair left behind `unblocked` (N1219a)", UNBLOCK,
     "        placed = entry_placements([e for e in _load_block_entries(resource_id) if e.get(\"ip\") == ip], targets)\n",
     "        placed = [p for e in _load_block_entries(resource_id) if e.get(\"ip\") == ip\n"
     "                  for p in e.get(\"placements\") or [] if isinstance(p, dict)]\n"),
    ("M4426", "the reset reads the NSGs out of its sight from the placements alone: a NIC's rule on a perimeter's NSG "
     "taken off the subnet left (N1219a)", SWEEP,
     "        placed = entry_placements(_load_block_entries(resource_id), targets)     # a perimeter's NSG too (N1219a)\n",
     "        placed = [p for e in _load_block_entries(resource_id) for p in e.get(\"placements\") or []\n"
     "                  if isinstance(p, dict)]\n"),
    ("M4427", "every entry's `nsg` read as a perimeter's, a VM block's mirror too: its NICs placed on its first "
     "placement's NSG (N1219a)", AWAY,
     "        if e.get(\"scoped\") is False and \"/\" in nsg:\n",
     "        if \"/\" in nsg:\n"),
    ("M4428", "a perimeter's NSG read for the VM's first NIC alone (N1219a)", AWAY,
     "            placed += [{\"nic_id\": t0[\"nic_id\"], \"nsg_rg\": rg, \"nsg_name\": name} for t0 in targets]\n",
     "            placed += [{\"nic_id\": t0[\"nic_id\"], \"nsg_rg\": rg, \"nsg_name\": name} for t0 in targets[:1]]\n"),
]

TESTS = {
    "M4425": _UNBLOCK,
    "M4426": _RESET,
    "M4427": _HELPER,
    "M4428": _HELPER,
}
