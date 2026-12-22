"""SUI4 (#2161): the follow-ups of VRS1's, QSB1's and SUI3's reviews — no behaviour changed, what was left unguarded
now held.

M3082 passes our quarantine NSG of the region in silence when its rules cannot be read (no rule handed by its `get`
nor by the listing, their own read refused): `verify_release` without state said `verified: True` on a read that did
not happen. M3083 drops the `Listed` envelope of an NSG of `nsgs_left` kept for a NIC still in our quarantine
(`_left_nsgs`): the listing's mark lost from the partial state, the retry that takes the NIC out of quarantine (the
listing read no more) free to take another host's pair under a name without the hash. M3084 drops it in `_kept`
itself, whatever kept the NSG. M3082–M3084."""
_RR = "glorfindel/providers/azure/regional_reads.py"
_AWAY = "glorfindel/providers/azure/away.py"
_V = "tests/unit/test_verify_regional_quarantine.py::"
_R = "tests/unit/test_release_regional_quarantine.py::"

MUTANTS = [
    ("M3082", "our quarantine NSG of the region, its rules unreadable, passed in silence: `verify_release` without "
     "state says `verified: True` on a read that did not happen (SUI4, VRS1)", _RR,
     '            unknown.append(f"{nic}: {q_rg}/{q_name}, {REGIONAL_WHY}: rules unreadable, release not verified")\n',
     "            pass\n"),
    ("M3083", "the `Listed` envelope of an NSG of `nsgs_left` dropped when kept for a NIC still in our quarantine: "
     "the listing's mark lost, the retry judges a name without the hash there as its own (SUI4, QSB1 review r2)",
     _AWAY,
     '                    keep_away.setdefault(t0["nic_id"].rstrip("/"), []).append(_kept(a))\n',
     '                    keep_away.setdefault(t0["nic_id"].rstrip("/"), []).append(list(a))\n'),
    ("M3084", "the `Listed` envelope dropped by `_kept`, whatever kept the NSG: the partial state never marks the "
     "listing's, the retry and the reset judge a name without the hash as their own (SUI4, QSB1 review r2)", _AWAY,
     "    return q if isinstance(q, Listed) else list(q)\n",
     "    return list(q)\n"),
]

TESTS = {
    "M3082": f"{_V}test_its_rules_unreadable_are_never_verified",
    "M3083": f"{_R}test_a_nic_still_in_quarantine_keeps_the_listings_mark_on_what_its_state_left",
    "M3084": f"{_R}test_the_retry_after_the_release_took_the_nic_out_of_quarantine_still_judges_the_listing_by_hash "
             f"{_R}test_the_reset_never_takes_a_name_without_hash_on_the_quarantine_the_listing_found",
}
