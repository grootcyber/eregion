"""INV18 (#2123, #2118): the release reads our quarantine NSG of the region, whatever its state says. Case 3 of
N1220b, found by the night's base of 20/12 (seed 286389391): a NIC taken out of our quarantine by a redeploy, its
NSG back, a pair of its isolation left on our quarantine NSG (written there while that NSG had lost our tag, I3R),
and no state naming it any more — the release swept only what governs the NIC and said `released`. Now, for each
NIC whose quarantine no state names, the release reads our quarantine NSG of its region (`_regional_quarantines`,
quarantine_origin.py), in our group, by its name, its tag ours, and looks there for the NIC's rules
(`_left_quarantine_rules`, away.py): a pair its hash proves taken off, the rest said.

M3606 never reads it (the defect back); M3607 reads an NSG not ours (Q6); M3608 takes a read that fails for
« nothing there » (a `released` never verified); M3609 reads the VM's group, never the configured one; M3738
reads it for a NIC that carries it now (a read for nothing: the search passes by an NSG the NIC carries — the
guard is `_left_quarantine_rules`'s, not this line's: the line keeps the cost only); M3739 reads it, its rules
never searched. M3606–M3609, M3738, M3739 (the range M5203–M5210 given was already FIC1's and CMD1's).

Review r1: M3266 lets an unreadable config pass in silence — the VM's group read, a `released` while the pair
stays on the configured group's quarantine NSG (never `released` on a read that fails, the maintainer's decision
of 20/12); M3267 reads our quarantine again for each NIC of the region (one read per region, its cost)."""
_REL = "glorfindel/providers/azure/release.py"
_QO = "glorfindel/providers/azure/quarantine_origin.py"
_AWAY = "glorfindel/providers/azure/away.py"
_U = "tests/unit/test_release_regional_quarantine.py::"
_SEQ = "tests/unit/test_invariant_regressions.py::test_inv18_a_pair_left_on_our_quarantine_no_state_names_goes_with_the_release"
_PROVED = f"{_U}test_a_pair_its_hash_proves_is_taken_off_by_the_stateless_release"

MUTANTS = [
    ("M3606", "the stateless release never reads our quarantine of the region: a pair left there behind a "
     "`released` (INV18)", _REL,
     "        regional, r_failed = self._regional_quarantines(targets, rg, left, cache, guard, listing)   # QSB1\n",
     "        regional, r_failed = {}, []\n"),
    ("M3607", "an NSG of our quarantine's name read whatever its tag says: one not ours searched and touched "
     "(INV18, Q6)", _QO,
     '        if (getattr(nsg, "tags", None) or {}).get("managed-by") != "glorfindel":\n',
     "        if False:\n"),
    ("M3608", "a regional quarantine that cannot be read taken for « nothing there »: a `released` never "
     "verified (INV18)", _QO,
     "            if not _is_not_found(exc):                # a refusal is not « nothing there »\n",
     "            if False:\n"),
    ("M3609", "the VM's group read, never the configured quarantine group: the pair there left behind a "
     "`released` (INV18)", _QO,
     "            return self._quarantine_settings()[1] or vm_rg, \"\"\n",      # SUI1: _quarantine_group
     "            return vm_rg, \"\"\n"),
    ("M3738", "our quarantine of the region read for a NIC that carries it now: a read for nothing, its cost "
     "only (the rules there are kept by `_left_quarantine_rules`, which passes by any NSG the NIC carries) "
     "(INV18)", _QO,
     "            if key in now or (known and (known[0].lower(), known[1].lower()) == key):\n",
     "            if known and (known[0].lower(), known[1].lower()) == key:\n"),
    ("M3739", "our quarantine of the region read, the NIC's rules there never searched: the pair left behind a "
     "`released` (INV18)", _AWAY,
     "                yield t0, r, keep_away if scan else keep\n",
     "                pass\n"),
    ("M3266", "an unreadable config passed in silence: the VM's group read, a `released` while the pair stays on "
     "the configured group's quarantine NSG (INV18, review r1)", _QO,
     "                failed.append(unread)             # the configured group never read: never `released`\n",
     "                pass\n"),
    ("M3267", "our quarantine of the region read again for each NIC: one read per region no more (INV18, "
     "review r1)", _QO,
     "            if key not in read:\n",
     "            if True:\n"),
]

TESTS = {
    "M3606": f"{_PROVED} {_SEQ}[run] {_SEQ}[shrunk]",
    "M3607": f"{_U}test_a_quarantine_nsg_not_ours_is_never_touched[tags0] "
             f"{_U}test_a_quarantine_nsg_not_ours_is_never_touched[tags1]",
    "M3608": f"{_U}test_a_regional_quarantine_that_cannot_be_read_is_said_never_released",
    "M3609": f"{_U}test_the_configured_quarantine_group_is_the_one_read",
    "M3738": f"{_U}test_a_nic_still_in_our_quarantine_keeps_its_rules_there",
    "M3739": f"{_PROVED} {_SEQ}[run] {_SEQ}[shrunk]",
    "M3266": f"{_U}test_an_unreadable_config_is_said_never_released",
    "M3267": f"{_U}test_two_nics_of_one_region_read_our_quarantine_once",
}
