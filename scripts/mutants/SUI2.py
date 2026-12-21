"""SUI2 (#2131): the follow-ups of the reviews of I3T, SUI1 and the version 0.8.11, each held by a test.

M1457: the partial release keeps for its retry (`quarantines_left`) the group our quarantine NSGs are made in now,
not the one of the quarantine NSG the NIC left — `quarantine_rg` changed since the isolation, the retry reads the new
group and finds nothing there. The test of the group moved (I3T) checked only that an entry was there; it now checks
what it names, as the test beside it does (the retry fails too: under the group moved, the entry is all it reads).

M1458, M1459: M3609 (INV18) breaks `_quarantine_group`, shared by its two readers: a bare NIC's original
(`_bare_nic_original`) and the search by region (`_regional_quarantines`). One mutant per reader, each reading the
VM's group at its call in place of the configured one (the config's unreadable line kept): neither can lose the read
of the configured group unseen. M3609 stays as it is. M3037–M3039 not used."""
_QO = "glorfindel/providers/azure/quarantine_origin.py"
_AWAY = "glorfindel/providers/azure/away.py"
_AW = "tests/unit/test_release_away.py::"
_IDS = "tests/unit/test_full_id_keys.py::"
_RQ = "tests/unit/test_release_regional_quarantine.py::"

MUTANTS = [
    ("M1457", "the partial release keeps our quarantine group of now for the retry, not the one the NIC left: the "
     "group moved, the retry reads where the pair is not (SUI2)", _AWAY,
     '                keep.setdefault(t0["nic_id"].rstrip("/"), list(q))\n',
     '                keep.setdefault(t0["nic_id"].rstrip("/"), [self._quarantine_settings()[1] or q[0], q[1]])\n'),
    ("M1458", "a bare NIC's original looked up in the VM's group, never the configured quarantine group (SUI2, "
     "M3609's first reader)", _QO,
     "        q_rg, unread = self._quarantine_group(vm_rg)\n",
     "        q_rg, unread = vm_rg, self._quarantine_group(vm_rg)[1]\n"),
    ("M1459", "our quarantine of the region looked for in the VM's group, never the configured one: the pair there "
     "left behind a `released` (SUI2, M3609's second reader)", _QO,
     "        q_rg, unread = self._quarantine_group(vm_rg)            # the configured group (INV18)\n",
     "        q_rg, unread = vm_rg, self._quarantine_group(vm_rg)[1]\n"),
]

TESTS = {
    "M1457": f"{_AW}test_the_retry_reads_the_quarantine_nsg_a_partial_release_kept_the_group_moved",
    "M1458": f"{_IDS}test_with_no_quarantine_nsg_in_our_group_the_conflict_says_the_nsg_put_back_by_hand",
    "M1459": f"{_RQ}test_the_configured_quarantine_group_is_the_one_read",
}
