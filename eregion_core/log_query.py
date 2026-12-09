"""The one reader of a Log Analytics query's answer outside Glorfindel (DRL1h, #1897): Gothmog's probes
(``gothmog/engines/chaos_studio.py``) and the weekly drill's Heartbeat (``eregion_core/scheduled_drill.py``).

A query answers in one of two forms, and both are read:
- the direct API (``api.loganalytics.io``): ``tables`` / ``columns`` / ``name`` / ``rows``;
- through ARM (``…/workspaces/<ws>/api/query``, the one way out of Orodruin's closed egress):
  ``Tables`` / ``Columns`` / ``ColumnName`` / ``Rows`` — measured on 19/10 (Gothmog) and again on 08/12,
  when the drill, which read only the first form, found no Heartbeat on a VM that sent one every minute.

The first table alone is the query's result. ARM adds others after it: the visualization (``Table_1``)
and the query's status (``Table_2``, whose ``Timestamp`` is the hour of the query, never of a row): read
by position, they would give a false freshness. Its columns are read by name, never by position.

An answer with no table or no row is ``[]``; one that is no query's answer (not an object, a first table
that is not one, a row that is not a list) raises ``ValueError`` (DRL1i): its caller says it unreadable —
Gothmog's probe ``unreadable``, the drill's Heartbeat read again — never « no row ».
"""
from __future__ import annotations


def rows(body) -> list[dict]:
    """The first table's rows, each as ``{column: value}`` — [] when the answer holds no table or no
    row; ``ValueError`` when it is malformed."""
    if not isinstance(body, dict):
        raise ValueError(f"a query's answer is an object, not {type(body).__name__}")
    tables = body.get("tables") or body.get("Tables") or []
    if not isinstance(tables, list):
        raise ValueError(f"a query's tables are a list, not {type(tables).__name__}")
    if not tables:
        return []
    t = tables[0]
    if not isinstance(t, dict):
        raise ValueError(f"a query's first table is an object, not {type(t).__name__}")
    columns = t.get("columns") or t.get("Columns") or []
    found = t.get("rows") or t.get("Rows") or []
    if not isinstance(columns, list) or not isinstance(found, list):
        raise ValueError("a query's first table holds its columns and rows in lists")
    if not all(isinstance(row, list) for row in found):
        raise ValueError("a row of a query's first table is a list")
    cols = [(c.get("name") or c.get("ColumnName")) if isinstance(c, dict) else None for c in columns]
    return [dict(zip(cols, row)) for row in found]
