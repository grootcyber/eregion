"""INV1 (#1459): the three counterexamples the machine found after `quarantine_altered_then_reasserted` (I3, U1,
I7), two defects of the code. M9040 takes back the release's fix: on an NSG it lists for one NIC, the release takes
off that NIC's rules only, never a pair named with another NIC's hash of the VM that the NSG no longer governs
(`_mates_iso_rules`) — I3 and U1 come back. M9041 takes back the unblock's: its sweep no longer looks where the
block's entry places a NIC off the NSGs that govern it now (`_entry_nsgs_away`) — I7 comes back. From the review
(02/12): M9042 has `verify_release` look again at each NIC's own rules only — a partial release, the other NIC's
pair left after a 429, read « verified » by the retry, the state cleared; M9043 reads the NSG where the entry places
a NIC as the NIC's alone — a plain `glorfindel-block-<ip>` there (a perimeter, another VM's) taken off by the
unblock; M9044 reads twice an NSG both away behind the quarantine and where the entry places the NIC. Measured by the sequences of tests/unit/test_invariant_regressions.py (INV1) and
tests/unit/test_release_away.py."""
_REG = "tests/unit/test_invariant_regressions.py"

MUTANTS = [
    ("M9040", "the release takes off, on an NSG it lists for one NIC, that NIC's rules only: another NIC's pair of "
              "the VM, on an NSG that no longer governs it, stays, and `released` is said (INV1, I3, U1)",
     "glorfindel/providers/azure/release.py",
     "                own += self._mates_iso_rules(vm_name, t, t0, targets, rules)\n",
     "                own += []\n"),
    ("M9041", "the unblock's sweep looks only at the NSGs that govern a NIC now, never where its entry places it: "
              "a rule of the NIC's under its other name there stays, and `unblocked` is said (INV1, I7)",
     "glorfindel/providers/azure/unblock.py",
     "        away = self._entry_nsgs_away(targets, ip, resource_id)\n",
     "        away: dict = {}\n"),
    ("M9042", "verify_release looks, on each NSG, at the rules of the NIC it reads it for only: another NIC's pair "
              "left by a partial release is read « verified », the state cleared (INV1, review)",
     "glorfindel/providers/azure/verify.py",
     "                      for r, m in self._mates_iso_rules(vm_name, t, t0, targets, rules)]\n",
     "                      for r, m in []]\n"),
    ("M9043", "the unblock reads the NSG where its entry places a NIC off its views as the NIC's alone: a plain "
              "block name there, a perimeter or another VM's, taken off (INV1, review)",
     "glorfindel/providers/azure/unblock.py",
     '            out.setdefault(v["nic_id"].rstrip("/").lower(), []).append(v)\n',
     '            out.setdefault(v["nic_id"].rstrip("/").lower(), []).append({**v, "shared_nsg": False, '
     '"ip_scoped": False})\n'),
    ("M9044", "the unblock reads twice an NSG both away behind the quarantine and where its entry places the NIC: a "
              "rule taken off twice, a 429 at the second said `unblock_partial` (INV1, review)",
     "glorfindel/providers/azure/unblock.py",
     '                             if (v["nsg_rg"].lower(), v["nsg_name"].lower()) not in looked]\n',
     "                             ]\n"),
]
TESTS = {
    "M9040": f"{_REG} -k inv1_release",
    # A NIC with its own NSG: a bare one is looked for on every NSG since N1224b (#2198), the frozen sequence's web
    # too (it stays green under M9041).
    "M9041": "tests/unit/test_release_away.py::"
             "test_the_unblock_takes_off_its_rule_under_another_name_where_its_entry_places_it",
    "M9042": f"{_REG} -k inv1_release_verify",
    "M9043": "tests/unit/test_release_away.py -k never_takes_a_plain_block_off",
    "M9044": "tests/unit/test_release_away.py -k reads_once_an_nsg_both",
}
