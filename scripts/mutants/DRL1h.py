"""DRL1h (#1897): the weekly drill reads the Heartbeat in the form ARM answers (``Tables``, ``Columns``,
``ColumnName``, ``Rows``), through one reader of a Log Analytics query's answer shared with Gothmog
(eregion_core/log_query.py) — measured on 08/12: the drill read only the direct API's form, found no
Heartbeat, and skipped every occurrence not_ready, its target up or not (docs/design/drill-banc.md §6.2).
M6036–M6040, each caught by tests/unit/test_log_query.py or tests/unit/test_scheduled_drill.py.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids); its paths
as plain strings.
"""
READER = "eregion_core/log_query.py"
DRILL = "eregion_core/scheduled_drill.py"
Q = "tests/unit/test_log_query.py::"
D = "tests/unit/test_scheduled_drill.py::"

_FORMS = Q + "test_both_forms_give_the_first_tables_rows_by_column_name"
_ARM_HOUR = D + "test_the_heartbeat_is_table_0_of_arms_answer_in_utc_by_the_drills_one_query"
_PLAYS = D + "test_an_occurrence_whose_running_target_beats_plays_it_with_the_real_reader"
_NONE = D + "test_no_heartbeat_in_table_0_is_none_whatever_the_status_table_says"
_NEVER = D + "test_a_target_that_never_beats_is_not_ready_though_the_status_table_is_fresh"

MUTANTS = [
    ("M6036", "the shared reader without ARM's form (``Tables``): the drill finds no Heartbeat on a VM up, "
     "every occurrence skipped not_ready (DRL1h)", READER,
     '    tables = body.get("tables") or body.get("Tables") or []\n',
     '    tables = body.get("tables") or []\n'),
    ("M6037", "the Heartbeat read by position, the first time of any table: Table_0 null, the query's status "
     "hour (Table_2) taken for a fresh Heartbeat (DRL1h)", DRILL,
     "        first = log_query.rows(body)\n"
     '        return _utc((first[0] if first else {}).get("LastSeen"))\n',
     '        for t in body.get("Tables") or body.get("tables") or []:\n'
     '            for r in t.get("Rows") or t.get("rows") or []:\n'
     "                if r and _utc(r[0]):\n"
     "                    return _utc(r[0])\n"
     "        return None\n"),
    ("M6038", "the shared reader reads another table than the first: ARM's status, never the result (DRL1h)",
     READER, "    t = tables[0]\n", "    t = tables[-1]\n"),
    ("M6039", "a null LastSeen (no VM matched) gives an hour: a target that never beats taken as ready "
     "(DRL1h)", DRILL,
     "    if not isinstance(value, str) or not value:\n        return None\n",
     "    if not isinstance(value, str) or not value:\n        return _now()\n"),
    ("M6040", "the shared reader half in ARM's form: its columns named by ``name`` only, never "
     "``ColumnName`` — no column found (DRL1h)", READER,
     '(c.get("name") or c.get("ColumnName"))', 'c.get("name")'),
]
TESTS = {
    "M6036": f"{_FORMS} {_ARM_HOUR} {_PLAYS}",
    "M6037": f"{_NONE} {_NEVER}",
    "M6038": f"{_FORMS} {_ARM_HOUR}",
    "M6039": f"{_NONE} {_NEVER}",
    "M6040": f"{_FORMS} {_ARM_HOUR}",
}
