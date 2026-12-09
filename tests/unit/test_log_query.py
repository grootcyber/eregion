"""The one reader of a Log Analytics query's answer outside Glorfindel (DRL1h, #1897;
eregion_core/log_query.py): Gothmog's probes and the weekly drill's Heartbeat read through it.

The two forms are written here as Azure gives them — the direct API's (``tables``, ``columns``, ``name``,
``rows``) and ARM's (``Tables``, ``Columns``, ``ColumnName``, ``Rows``, measured on 19/10 and on 08/12),
with the tables ARM adds after the result. No Azure.
"""
from __future__ import annotations

import pytest

from eregion_core import log_query

ARM = {"Tables": [
    {"TableName": "Table_0", "Columns": [{"ColumnName": "Computer", "ColumnType": "string"},
                                         {"ColumnName": "LastSeen", "ColumnType": "datetime"}],
     "Rows": [["vm-a", "2026-12-08T19:43:39.7677518Z"], ["vm-b", None]]},
    {"TableName": "Table_1", "Columns": [{"ColumnName": "Value"}], "Rows": [['{"Visualization":null}']]},
    {"TableName": "Table_2", "Columns": [{"ColumnName": "Timestamp"}, {"ColumnName": "SeverityName"}],
     "Rows": [["2026-12-08T19:44:28.6377935Z", "Info"]]},
]}
DIRECT = {"tables": [
    {"name": "PrimaryResult", "columns": [{"name": "Computer", "type": "string"},
                                          {"name": "LastSeen", "type": "datetime"}],
     "rows": [["vm-a", "2026-12-08T19:43:39.7677518Z"], ["vm-b", None]]},
]}
EXPECTED = [{"Computer": "vm-a", "LastSeen": "2026-12-08T19:43:39.7677518Z"},
            {"Computer": "vm-b", "LastSeen": None}]


@pytest.mark.parametrize("body", [ARM, DIRECT], ids=["arm", "direct"])
def test_both_forms_give_the_first_tables_rows_by_column_name(body):
    assert log_query.rows(body) == EXPECTED


def test_only_the_first_table_is_read_never_the_status_after_it():
    found = log_query.rows(ARM)
    assert all(set(r) == {"Computer", "LastSeen"} for r in found)
    assert not any("Timestamp" in r or "Value" in r for r in found)


def test_columns_are_read_by_name_whatever_their_order():
    swapped = {"Tables": [{"Columns": [{"ColumnName": "LastSeen"}, {"ColumnName": "Computer"}],
                           "Rows": [["2026-12-08T19:43:39Z", "vm-a"]]}]}
    assert log_query.rows(swapped) == [{"LastSeen": "2026-12-08T19:43:39Z", "Computer": "vm-a"}]


def test_no_vm_matched_is_one_row_of_null_as_arm_answers_it():
    empty = {"Tables": [{"Columns": [{"ColumnName": "LastSeen"}], "Rows": [[None]]}, *ARM["Tables"][1:]]}
    assert log_query.rows(empty) == [{"LastSeen": None}]


@pytest.mark.parametrize("body", [
    {}, {"Tables": []}, {"tables": None},
    {"Tables": [{"Columns": [{"ColumnName": "LastSeen"}]}]},
    {"Tables": [{"Columns": [{"ColumnName": "LastSeen"}], "Rows": []}, *ARM["Tables"][1:]]},
], ids=["empty", "no-table", "tables-null", "no-rows", "rows-empty"])
def test_an_answer_with_no_table_or_no_row_gives_none(body):
    assert log_query.rows(body) == []


@pytest.mark.parametrize("body", [
    None, "x", [], 42,
    {"Tables": "x"}, {"Tables": [None]}, {"Tables": ["Table_0"]},
    {"Tables": [{"Columns": [{"ColumnName": "LastSeen"}], "Rows": [None]}]},
    {"Tables": [{"Columns": [{"ColumnName": "LastSeen"}], "Rows": ["not a row"]}]},
    {"Tables": [{"Columns": [{"ColumnName": "LastSeen"}], "Rows": [["2026-12-08T19:43:39Z"], None]}]},
    {"Tables": [{"Columns": [{"ColumnName": "LastSeen"}], "Rows": "x"}]},
    {"tables": [{"columns": "LastSeen", "rows": [["2026-12-08T19:43:39Z"]]}]},
], ids=["null", "string", "list", "number", "tables-string", "table-null", "table-string", "row-null",
        "row-string", "a-row-null-after-one", "rows-string", "columns-string"])
def test_an_answer_that_is_no_querys_answer_raises_never_no_row(body):
    """DRL1i: malformed is unreadable, never « no row » — Gothmog's probe says ``unreadable`` (as its
    reader did before DRL1h), the drill reads the Heartbeat again."""
    with pytest.raises(ValueError):
        log_query.rows(body)
