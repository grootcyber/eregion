"""DRL1i (#1903): the weekly drill's ``_ready`` takes a Heartbeat fresh at the moment of each decision —
never one from the future (past one Heartbeat period of clock skew, dropped by the query before its
``max`` and by ``_ready`` after it), never one older than the budget then (the floor moves with each
read); a time out of range once in UTC is no Heartbeat; the shared reader (eregion_core/log_query.py)
raises on an answer that is no query's answer — Gothmog's probe ``unreadable`` again. Found by the
cross-review of DRL1h. M6109–M6113, each caught by tests/unit/test_scheduled_drill.py,
tests/unit/test_log_query.py or tests/unit/test_gothmog.py.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids); its paths
as plain strings.
"""
READER = "eregion_core/log_query.py"
DRILL = "eregion_core/scheduled_drill.py"
Q = "tests/unit/test_log_query.py::"
D = "tests/unit/test_scheduled_drill.py::"
G = "tests/unit/test_gothmog.py::"

_FUTURE_ONLY = D + "test_a_target_whose_only_beat_is_from_the_future_is_not_ready"
_SKEW = D + "test_the_clocks_skew_is_one_heartbeat_period_never_minutes"
_HIDDEN = D + "test_a_beat_from_the_future_never_hides_a_fresh_one_the_query_drops_it"
_QUERY = D + "test_the_heartbeat_is_table_0_of_arms_answer_in_utc_by_the_drills_one_query"
_FLOOR = D + "test_the_freshness_floor_moves_with_each_read_never_the_drills_start"
_NONE = D + "test_no_heartbeat_in_table_0_is_none_whatever_the_status_table_says"
_MALFORMED = Q + "test_an_answer_that_is_no_querys_answer_raises_never_no_row"
_GOTHMOG = G + "test_a_malformed_query_answer_is_unreadable_never_no_row"

MUTANTS = [
    ("M6109", "a Heartbeat from the future taken for a fresh one: a target whose VM's clock runs minutes "
     "ahead, or a beat stamped later than now, plays its wire (DRL1i)", DRILL,
     "            if beat is not None and floor <= beat <= now + timedelta(seconds=CLOCK_SKEW_S):\n",
     "            if beat is not None and floor <= beat:\n"),
    ("M6110", "the floor of freshness frozen at the drill's start while the reads are tried again: after a "
     "503, a beat 10 min 29 s old taken for fresh at 19:00:30 (DRL1i)", DRILL,
     "            floor = max(since, now - timedelta(seconds=self.ready_wait_s))\n",
     "            floor = since\n"),
    ("M6111", "the Heartbeat's query without its filter of the future: one beat ahead hides a valid one under "
     "the max, the target skipped not_ready (DRL1i)", DRILL,
     '                                         f"| where TimeGenerated <= now() + {CLOCK_SKEW_S}s "\n', ""),
    ("M6112", "a time out of range once in UTC (9999-12-31T23:59:59-01:00) raises OverflowError from "
     "last_heartbeat, whose contract is None (DRL1i)", DRILL,
     "    except (ValueError, OverflowError):\n", "    except ValueError:\n"),
    ("M6113", "the shared reader gives [] on an answer that is not an object: « no row » where Gothmog's "
     "probe said unreadable (DRL1i)", READER,
     '        raise ValueError(f"a query\'s answer is an object, not {type(body).__name__}")\n',
     "        return []\n"),
]
TESTS = {
    "M6109": f"{_FUTURE_ONLY} {_SKEW}",
    "M6110": _FLOOR,
    "M6111": f"{_QUERY} {_HIDDEN}",
    "M6112": _NONE,
    "M6113": f"{_MALFORMED} {_GOTHMOG}",
}
