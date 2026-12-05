"""ISO20 (#1720, R-C14, R-D19): the watch's own writes never escalated as another's. M395: the removal of an orphan
not noted — its delete, under Glorfindel's identity on a rule no state names, a critical card for the watch's own
gesture (R-C14). M396: the removal noted after the call, and only when Azure answered — a removal whose answer is
lost is left without its note. M397: the note taken for any operation on the rule — its identity putting a rule
back under that name dropped as the removal. M398: the removal's window ignored — the delete of a rule given that
name again, long after, dropped. M399: `poll_alert` reads what Glorfindel wrote once, before its wait, as on main —
a block placed and lifted during the wait is a detection (R-D19).
Measured by tests/unit/test_own_writes_sweep.py: the rows kept and the cards, from the fake's journal.
"""
_ACT = "glorfindel/providers/azure/activity.py"
_RM = "glorfindel/providers/azure/own_removal.py"
_SWEEP = "glorfindel/providers/azure/sweep.py"
_T = "tests/unit/test_own_writes_sweep.py::"

MUTANTS = [
    ("M395", "the removal of an orphan rule by the watch not noted: its delete lands under Glorfindel's identity on "
             "a rule no state names — « NSG changed outside Glorfindel », critical, for its own gesture (ISO20, R-C14)",
     _SWEEP,
     '        own_removal.note(orphan["nsg_id"], orphan["rule"])     # ISO20: its own delete, noted before the call\n',
     "        pass\n"),
    ("M396", "the removal noted after the call, and only when Azure answered: a removal whose answer is lost (the "
             "rule gone, the call failed) is left without its note — a card for its own write (ISO20)",
     _SWEEP,
     '        own_removal.note(orphan["nsg_id"], orphan["rule"])     # ISO20: its own delete, noted before the call\n'
     '        err = self._delete_rule(nsg_rg, nsg_name, orphan["rule"])\n',
     '        err = self._delete_rule(nsg_rg, nsg_name, orphan["rule"])\n'
     '        if err is None:\n'
     '            own_removal.note(orphan["nsg_id"], orphan["rule"])\n'),
    ("M397", "a removal's note taken for any operation on that rule: its identity writing a rule back under that "
             "name is dropped as the removal — a write its credential makes elsewhere, silent (ISO20)",
     _RM,
     "    if op != DELETE or at is None or not removals:\n",
     "    if at is None or not removals:\n"),
    ("M398", "the removal's window ignored: the delete of that rule by its identity, long before or long after the "
             "removal (a rule given that name again), dropped while the note is remembered (ISO20)",
     _RM,
     "    return any(t - SKEW_S <= at <= t + LATE_S for t in removals.get(target.rstrip(\"/\").lower(), ()))\n",
     "    return bool(removals.get(target.rstrip(\"/\").lower()))\n"),
    ("M399", "poll_alert reads what Glorfindel wrote once, before its wait (main before ISO20): a block placed and "
             "lifted while the wait is under way leaves its rows a detection (R-D19)",
     _ACT,
     "        self.recorded()\n"
     "        self.drains()\n"
     "        kept: list[dict] = []\n"
     "\n"
     "        def keep(row):\n"
     "            # What it wrote, read as each row of its identity is judged — not once before the wait (ISO20,\n"
     "            # R-D19): a block placed and lifted while the wait is under way is its own when its rows come.\n"
     "            mine = bool(own & caller_ids(row))\n"
     "            row_kept = _keep(row, own, self.recorded() if mine else frozenset(), self.drains,\n"
     "                             own_removal.noted(time.time(), RECORDED_TTL_S) if mine else {})\n",
     "        recorded = self.recorded()\n"
     "        self.drains()\n"
     "        kept: list[dict] = []\n"
     "\n"
     "        def keep(row):\n"
     "            row_kept = _keep(row, own, recorded, self.drains)\n"),
]
TESTS = {
    "M395": f"{_T}test_the_removal_of_an_orphan_by_the_watch_is_its_own",
    "M396": f"{_T}test_a_removal_whose_answer_is_lost_is_noted_still",
    "M397": f"{_T}test_a_write_of_the_rule_just_taken_off_by_its_identity_stays_critical",
    "M398": f"{_T}test_a_row_out_of_the_removals_window_stays",
    "M399": f"{_T}test_a_block_placed_and_lifted_during_the_wait_is_its_own",
}
