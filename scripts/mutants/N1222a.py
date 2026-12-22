"""N1222a (#2169): M424 (ISO24) survived the release gate of the 0.8.12. Since VRS1 (#2146), `reset --from-azure`
without state reads our quarantine NSG of the region for each NIC (regional_reads.py): in ISO24's test, the first
NIC's pair left on the quarantine NSG the second leaves is taken off by that reading as well, so skipping the mates'
sweep there (M424) changed nothing the test saw. With a state, nothing more is read (VRS1): a state that names the
quarantine for the second NIC alone leaves the mates' sweep the only reading of the first's pair there. The test of
that case catches M424 again, and these two: the mates' sweep skipped whenever a state is there (M10019), its take
dropped on the NSG a NIC leaves when a state is there (M10020) — as if the region's reading covered it."""
_SWP = "glorfindel/providers/azure/sweep.py"
_T = ("tests/unit/test_reset_left_quarantine.py::"
      "test_a_mates_pair_goes_when_a_state_names_the_quarantine_for_the_other_nic_alone")

MUTANTS = [
    ("M10019", "the mates' sweep skipped whenever a state is there, as if our quarantine of the region were read: "
     "a state naming the quarantine for another NIC alone, the first NIC's pair there stays, `swept` said "
     "(INV2, ISO24, VRS1, N1222a)", _SWP,
     "            take, held_mates = self._mates_swept(vm_name, t, targets, rules, seen, guard, own_ips, mates)\n",
     "            take, held_mates = ([], []) if own_state else self._mates_swept(\n"
     "                vm_name, t, targets, rules, seen, guard, own_ips, mates)\n"),
    ("M10020", "the mates' pairs on the quarantine NSG a NIC leaves dropped when a state is there: judged, never "
     "taken off, `swept` said (INV2, ISO24, VRS1, N1222a)", _SWP,
     "            to_delete += take\n",
     "            to_delete += [] if t.get(\"leaving\") and own_state else take\n"),
]
TESTS = {m[0]: _T for m in MUTANTS}
