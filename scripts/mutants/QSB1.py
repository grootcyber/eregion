"""QSB1 (#2138, the maintainer's decision of 21/12, « search the whole subscription »): the release reads our
quarantine NSG of a NIC's region in every group, not only the one configured at the release. INV18's limit, written
by SUI2: `quarantine_rg` changed during the isolation, the NIC taken out of the older quarantine by hand (its NSG
back), the state lost — the read in the configured group found nothing, the release said `released`, the pair stayed
on our quarantine NSG of the older group. Now, for a NIC whose quarantine nothing names, the subscription's NSGs are
listed too, once per release (`_subscription_quarantines`, quarantine_origin.py), and each NSG of that name with our
tag searched as the configured group's (`_left_quarantine_rules`, away.py).

M3787 never searches the listing (the limit back); M3788 takes an NSG of that name whatever its tag (Q6); M3789
passes a listing that fails in silence (a `released` on a search never made); M4022 lists again for each region
(one listing per release, its cost); M4023 keeps for the retry only the first quarantine whose search fails (the
other group's unsaid behind the retry, which no longer lists); M4024 lists for a NIC whose quarantine the release
knows (a release by its state reads nothing more). M3787–M3789, M4022–M4024.

The review r1 (verdict changes), Driver's word in the line of the decision of 21/12 (« one listing more per release
without state, a rare case »): M4398 lists for a release by its state (a state by rules names no quarantine: listed,
and a refused listing turned its `released` into `release_partial`); M4397 takes, on our quarantine NSG the listing
found outside the configured group, a name without the NIC's hash on its name and address (another host's VM of
that name at that address: its pair gone); M4399 lists the subscription a second time for the turned guard
(`_held_by_turned`), the listing not shared. M4023 now under its own case: the NIC still in our quarantine of rg-old,
the configured group's second quarantine kept for the retry. M4397–M4399.

The review r2 (verdict changes, Driver's word): an NSG the listing found lost its provenance once in `nsgs_left` —
the retry, once the release had taken the NIC out of our quarantine itself, and `reset --from-azure` took a name
without the hash there on its name and address. The provenance is now a mark of the state (`nsgs_listed`, beside
`nsgs_left`): M4612 reads `nsgs_left` without the mark (no `Listed` envelope: the retry takes the other host's pair);
M4613 drops the mark from the reset's view (the reset takes it); M4614 reads every NSG of `nsgs_left` as the
listing's (an older state, without the mark, no longer reads as before). M4612–M4614."""
_QO = "glorfindel/providers/azure/quarantine_origin.py"
_AWAY = "glorfindel/providers/azure/away.py"
_U = "tests/unit/test_release_regional_quarantine.py::"
_MOVED = f"{_U}test_the_group_moved_the_pair_on_the_older_quarantine_goes_with_the_release"
_MARK = '                listed = (rg.lower(), name.lower()) in marked.get(nid.rstrip("/").lower(), ())\n'

MUTANTS = [
    ("M3787", "the subscription's listing never searched: the group moved, the pair left on our older quarantine "
     "NSG behind a `released` (QSB1)", _QO,
     "            if known is None and listing:  # no state, nothing names its quarantine: ours of its region in every "
     "group\n",
     "            if False:\n"),
    ("M3788", "an NSG of our quarantine's name in the listing taken whatever its tag: one not ours searched and "
     "touched (QSB1, Q6)", _QO,
     '            if k[1] != name.lower() or (getattr(nsg, "tags", None) or {}).get("managed-by") != "glorfindel":\n',
     "            if k[1] != name.lower():\n"),
    ("M3789", "a listing that fails passed in silence: a `released` on a search never made (QSB1)", _QO,
     "                failed.append(line)             # never `released` on a listing that did not happen (QSB1)\n",
     "                pass\n"),
    ("M4022", "the subscription listed again for each region: one listing per release no more (QSB1)", _QO,
     '        if "nsgs" not in guard and "nsgs_unread" not in guard:\n',
     "        if True:\n"),
    ("M4023", "a second quarantine of ours whose search fails not kept for the retry: the retry, its state naming "
     "the first, lists no more and leaves the other unsaid (QSB1)", _AWAY,
     "                 if t0[\"nic_id\"].rstrip(\"/\") in keep else None)\n",
     "                 if False else None)\n"),
    ("M4024", "the listing read for a NIC whose quarantine the release knows: a release by its state reads more "
     "(QSB1)", _QO,
     "            if known is None and listing:  # no state, nothing names its quarantine: ours of its region in every "
     "group\n",
     "            if True:\n"),
    ("M4397", "on our quarantine NSG the listing found outside the configured group, a name without the NIC's hash "
     "taken on its name and address: another host's VM of that name loses its pair (QSB1, review r1, 2)", _AWAY,
     "            unhashed = [r for r in own if _rule_name(r).lower() not in marks] if isinstance(q, Listed) else []\n",
     "            unhashed = []\n"),
    ("M4398", "the subscription listed for a release by its state: a state by rules, the listing refused, said "
     "`release_partial` (QSB1, review r1, 1)", _QO,
     "            if known is None and listing:  # no state, nothing names its quarantine: ours of its region in every "
     "group\n",
     "            if known is None:\n"),
    ("M4399", "the turned guard not set over the listing made: `_held_by_turned` lists the subscription a second "
     "time (QSB1, review r1, 3)", _QO,
     '                guard.setdefault("why", _turned_guard_later(self._network, nsgs))     # one listing (review r1, 3)\n',
     "                pass\n"),
    ("M4612", "`nsgs_left` read without the listing's mark: the retry, the NIC taken out of our quarantine by the "
     "release itself, takes a name without the hash on another group's quarantine NSG (QSB1, review r2, 2)", _AWAY,
     _MARK, "                listed = False\n"),
    ("M4613", "the reset's view of an NSG the listing found without its mark: `reset --from-azure` takes a name "
     "without the hash there on its name and address (QSB1, review r2, 1)", _AWAY,
     '                                  **({"listed": True} if (q_rg.lower(), q_name.lower()) in listed else {})})\n',
     "                                  })\n"),
    ("M4614", "every NSG of `nsgs_left` read as the listing's: an older state, without the mark, no longer reads as "
     "before (QSB1, review r2)", _AWAY, _MARK, "                listed = True\n"),
]

TESTS = {
    "M3787": f"{_MOVED}[absent] {_MOVED}[ours]",
    "M3788": f"{_U}test_an_nsg_of_our_name_without_our_tag_in_another_group_is_neither_read_nor_written",
    "M3789": f"{_U}test_a_listing_that_fails_is_said_never_released[rg-new] "
             f"{_U}test_a_listing_that_fails_is_said_never_released[rg-old]",
    "M4022": f"{_U}test_the_listing_is_read_once_for_several_nics_and_regions",
    "M4023": f"{_U}test_two_quarantines_of_ours_left_unproven_are_both_kept_for_the_retry",
    "M4024": " ".join(f"{_U}test_a_release_by_its_state_lists_nothing_more[{x}]"
                      for x in ("config", "env", "fallback", "quarantine")),
    "M4397": f"{_U}test_an_older_name_without_hash_outside_the_configured_group_is_never_taken",
    "M4398": " ".join(f"{_U}test_a_release_by_its_state_says_released_when_the_listing_is_refused[{x}]"
                      for x in ("config", "env", "fallback", "quarantine")),
    "M4399": f"{_U}test_the_listing_is_the_turned_guards_too",
    "M4612": f"{_U}test_the_retry_after_the_release_took_the_nic_out_of_quarantine_still_judges_the_listing_by_hash",
    "M4613": f"{_U}test_the_reset_never_takes_a_name_without_hash_on_the_quarantine_the_listing_found",
    "M4614": f"{_U}test_an_older_state_without_the_mark_reads_as_before[retry] "
             f"{_U}test_an_older_state_without_the_mark_reads_as_before[reset]",
}
