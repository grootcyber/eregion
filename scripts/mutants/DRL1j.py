"""DRL1j (#1905): the weekly drill's ``_ready`` — a cold start's floor (its start, not the budget alone)
held by a test, and a Heartbeat read but dropped said once per bound of a target's wait: the beat, its
floor, now + the clocks' skew, the bound it misses. Found by the review of DRL1i. M6114–M6116, each
caught by tests/unit/test_scheduled_drill.py.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids); its paths
as plain strings.
"""
DRILL = "eregion_core/scheduled_drill.py"
D = "tests/unit/test_scheduled_drill.py::"

_COLD = D + "test_a_cold_start_never_takes_the_beat_from_before_its_start"
_AFTER = D + "test_a_cold_start_takes_its_first_beat_after_its_start_and_says_the_one_before_dropped"
_FUTURE = D + "test_a_beat_from_the_future_is_said_once_with_the_ceiling_it_passes"
_OLD = D + "test_a_beat_too_old_is_said_once_with_the_floor_it_misses"

MUTANTS = [
    ("M6114", "a cold start's floor forgotten: the last beat of a VM stopped minutes before the occurrence "
     "taken for its start's, the wire played on a target whose agent does not beat yet (DRL1j)", DRILL,
     "            floor = max(since, now - timedelta(seconds=self.ready_wait_s))\n",
     "            floor = now - timedelta(seconds=self.ready_wait_s)\n"),
    ("M6115", "a Heartbeat read but dropped never said: a skip from the clock reads as one from no beat at "
     "all (DRL1j)", DRILL,
     "            self.say(literal(f\"[drill] {rid.rsplit('/', 1)[-1]}: Heartbeat {_stamp(beat)} dropped, "
     "{bound} — \"\n"
     "                             f\"floor {_stamp(floor)}, now + {CLOCK_SKEW_S} s {_stamp(ceiling)}\")[:200])\n",
     "            pass\n"),
    ("M6116", "the dropped beat said again at each read: twenty lines over the 10 min wait (DRL1j)", DRILL,
     "        if bound not in said:\n",
     "        if True:\n"),
]
TESTS = {
    "M6114": f"{_COLD} {_AFTER}",
    "M6115": f"{_AFTER} {_FUTURE} {_OLD}",
    "M6116": f"{_FUTURE} {_OLD}",
}
