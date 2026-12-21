"""VRS1 (#2143): `verify_release` and `reset --from-azure`, without state, look for our quarantine NSG of each NIC's
region where the release looks (INV18, QSB1 — the maintainer's decisions of 20/12, « the release always reads our
quarantine », and 21/12, « search the whole subscription »). Before, `verify_release` without state read only the NSGs
the NIC carries: a pair left on our quarantine NSG of its region (INV18's case, QSB1's moved group) read `verified:
True`, `glorfindel release` and the queue, which verify first, never called the release; the reset left it too.

M5368 never reads it without state (the blind spot back, for every gesture that asks `regional_stateless`: on
22/12, the verification and the reset, through `regional_views`; the release tests its state itself, SUI6); M5369
reads only the configured group, never the subscription's listing (QSB1's moved group back); M5370 passes a read that fails in silence (a `verified:
True` on a read that did not happen); M6890 counts a name without the NIC's hash on a quarantine NSG the listing found
as a pair still there, never said with its command (the verification no longer says what to do); M6891 drops the
reset's views of it (`reset --from-azure` leaves the pair, `swept`); M6892 reads it with a state too (a gesture by
its state reads more: a state by rules names no quarantine, and is a state). M5368–M5370, M6890–M6892."""
_RR = "glorfindel/providers/azure/regional_reads.py"
_SWEEP = "glorfindel/providers/azure/sweep.py"
_U = "tests/unit/test_verify_regional_quarantine.py::"

MUTANTS = [
    ("M5368", "our quarantine NSG of the region never read by a gesture without state: `verify_release` says "
     "`verified: True` and the reset `swept`, the pair left (VRS1)", _RR,
     '    return "placements" not in state and not _older_record(state)\n',
     "    return False\n"),
    ("M5369", "the subscription's listing never read by the verification and the reset without state: the group "
     "moved, the pair on our older quarantine NSG reads `verified: True` (VRS1, QSB1)", _RR,
     "                                                  listing=True)\n",
     "                                                  listing=False)\n"),
    ("M5370", "a read of our quarantine NSG of the region that fails passed in silence: `verified: True` on a read "
     "that did not happen (VRS1)", _RR,
     "    said += [s for s in dict.fromkeys(failed) if not isinstance(s, Note) and s not in said]\n",
     "    said += []\n"),
    ("M6890", "a name without the NIC's hash on a quarantine NSG the listing found counted as a pair still there, "
     "never said with its command (VRS1, QSB1 review r1, 2)", _RR,
     '        unhashed = conn._unhashed(vm_name, view, own, bool(view.get("listed")))    # the listing\'s: the hash '
     "alone\n",
     "        unhashed = []\n"),
    ("M6891", "the reset without state never sees our quarantine NSG of the region: `reset --from-azure` leaves the "
     "pair its hash proves, `swept` (VRS1)", _SWEEP,
     "        views += regional_views(self, targets, own_state, rg, guard, failed_early, found, looked_at(views))  "
     "# VRS1\n",
     "        views += []\n"),
    ("M6892", "our quarantine NSG of the region read by a gesture with its state: more reads than the release's "
     "placements need (VRS1)", _RR,
     "    if not regional_stateless(state):\n",
     "    if False:\n"),
]

TESTS = {
    "M5368": f"{_U}test_the_pair_on_the_regions_quarantine_is_no_release_verified "
             f"{_U}test_the_reset_takes_off_the_pair_its_hash_proves[region]",
    "M5369": f"{_U}test_the_pair_on_the_older_groups_quarantine_is_no_release_verified[absent] "
             f"{_U}test_the_pair_on_the_older_groups_quarantine_is_no_release_verified[ours]",
    "M5370": f"{_U}test_a_read_refused_is_never_verified[get] {_U}test_a_read_refused_is_never_verified[list]",
    "M6890": f"{_U}test_a_name_without_hash_on_another_groups_quarantine_is_said_with_its_command",
    "M6891": f"{_U}test_the_reset_takes_off_the_pair_its_hash_proves[region] "
             f"{_U}test_the_reset_takes_off_the_pair_its_hash_proves[moved]",
    "M6892": " ".join(f"{_U}test_a_gesture_by_rules_reads_no_quarantine_more[{f}-{g}]"
                      for f in ("config", "env") for g in ("reset", "verify")),
}
