"""DRL2a (#1909): the image reads the drill's rhythm in the arming, and bounds it
(docs/design/drill-rythme.md §12, Q-R1 to Q-R4). M6141–M6146.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
SD = "eregion_core/scheduled_drill.py"
DRILL = "eregion_core/drill.py"
ARMING = "eregion_core/drill_arming.py"
T = "tests/unit/test_scheduled_drill.py::"

MUTANTS = [
    ("M6141", "the 23 h between two occurrences weakened to 22 h: yesterday's slot started late and today's "
     "both play within a day (DRL2a)", SD,
     "MIN_GAP_S = 23 * 3600\n",
     "MIN_GAP_S = 22 * 3600\n"),
    ("M6142", "a slot played plays again: the registry's slots never compared, only the gap (DRL2a)", SD,
     "        if self.planned in self.slots_played:\n",
     "        if False:\n"),
    ("M6143", "a rhythm out of the image's cap accepted: the arming's days and hour never judged (DRL2a)", ARMING,
     '    _rhythm(doc, "the arming")\n',
     ""),
    ("M6144", "a permit of another rhythm than the arming's accepted: only its drill, fingerprint and time "
     "compared (DRL2a)", SD,
     "        if permit != da.permit_of(self.armed):\n",
     "        if any(permit[f] != self.armed[f] for f in da.PERMIT_FIELDS):\n"),
    ("M6145", "a DRL1 arming (no rhythm) no longer falls back on the drill file's: the reader requires days and "
     "at, the bench disarmed by the new image (DRL2a)", ARMING,
     '    _exact(doc, ARMED_FIELDS, "the arming", RHYTHM_FIELDS)\n',
     '    _exact(doc, ARMED_FIELDS + RHYTHM_FIELDS, "the arming")\n'),
    ("M6146", "next() skips the days armed after this one: the next occurrence said a week away (DRL2a)", DRILL,
     "        return self._slot(now, 1)\n",
     "        return self.occurrence(now) + timedelta(days=7)\n"),
]
TESTS = {
    "M6141": T + "test_a_daily_rhythm_played_22_h_50_ago_on_yesterdays_slot_is_too_soon",
    "M6142": T + "test_a_slot_played_is_never_played_again_though_its_line_is_weeks_old",
    "M6143": T + "test_an_arming_out_of_the_images_cap_is_disarmed_and_nothing_runs",
    "M6144": T + "test_a_permit_of_another_rhythm_than_the_armings_is_refused_and_says_it",
    "M6145": T + "test_a_drl1_arming_and_permit_play_at_the_files_rhythm_unchanged",
    "M6146": T + "test_a_rhythm_of_two_days_says_its_next_day_never_a_week_away",
}
