"""VRS1 (#2143): `verify_release` and `reset --from-azure`, without state, look for our quarantine NSG of each NIC's
region where the release looks (INV18, QSB1 — the maintainer's decisions of 20/12, « the release always reads our
quarantine », and 21/12, « search the whole subscription »). Before, `verify_release` without state read only the NSGs
the NIC carries: a pair left on our quarantine NSG of its region (INV18's case, QSB1's moved group) read `verified:
True`, `glorfindel release` and the queue, which verify first, never called the release; the reset left it too.

M5368 never reads it without state (the blind spot back, for both readers); M5369 reads only the configured group,
never the subscription's listing (QSB1's moved group back); M5370 passes a read that fails in silence (a `verified:
True` on a read that did not happen); M6890 counts a name without the NIC's hash on a quarantine NSG the listing found
as a pair still there, never said with its command (the verification no longer says what to do); M6891 drops the
reset's views of it (`reset --from-azure` leaves the pair, `swept`); M6892 searches the subscription with a state too
(a gesture by its state lists more than the release by it). M5368–M5370, M6890–M6892.

VRS2 (#2174) turned M6892: it read our quarantine with a state too, which VRS2 made the product (the configured
group's, as the release by its state — the maintainer's decision of 22/12); its anchor gone, it is now the half VRS2
keeps of VRS1's limit, the listing (`listing=True` whatever the state), seen by the same test, turned and renamed.
VRS2's M10024 is the old line's contrary (the read skipped with a state). M5368 moved with it: `regional_stateless`,
which the release asks too since SUI4 (one expression for the three gestures), now says only whether the subscription
is listed (`False` there was M5369's twin for the verification and the reset), so M5368 skips the read of
`regional_views` where there is no state, as before VRS1 — the release's reading untouched by it, held by QSB1's and
INV18's own mutants."""
_RR = "glorfindel/providers/azure/regional_reads.py"
_SWEEP = "glorfindel/providers/azure/sweep.py"
_U = "tests/unit/test_verify_regional_quarantine.py::"

MUTANTS = [
    ("M5368", "our quarantine NSG of the region never read by a gesture without state: `verify_release` says "
     "`verified: True` and the reset `swept`, the pair left (VRS1)", _RR,
     "    stateless = regional_stateless(state)          # VRS2: a state read as the release reads it, its listing "
     "alone\n",
     "    stateless = regional_stateless(state)\n"
     "    if stateless:\n"
     "        return []\n"),
    ("M5369", "the subscription's listing never read by the verification and the reset without state: the group "
     "moved, the pair on our older quarantine NSG reads `verified: True` (VRS1, QSB1)", _RR,
     "                                                  listing=stateless)\n",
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
    ("M6892", "the subscription's NSGs listed by a gesture with its state, for our quarantine of the region: more "
     "than the release by that state reads (VRS1, turned by VRS2)", _RR,
     "                                                  listing=stateless)\n",
     "                                                  listing=True)\n"),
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
    "M6892": " ".join(f"{_U}test_a_gesture_by_rules_reads_the_configured_quarantine_and_lists_no_more[{f}-{g}]"
                      for f in ("config", "env") for g in ("reset", "verify")),
}
