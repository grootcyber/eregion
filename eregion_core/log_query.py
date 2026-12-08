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
"""
from __future__ import annotations


def rows(body) -> list[dict]:
    """The first table's rows, each as ``{column: value}`` — [] when the answer holds no table."""
    if not isinstance(body, dict):
        return []
    tables = body.get("tables") or body.get("Tables") or []
    if not isinstance(tables, list) or not tables or not isinstance(tables[0], dict):
        return []
    t = tables[0]
    cols = [(c.get("name") or c.get("ColumnName")) if isinstance(c, dict) else None
            for c in t.get("columns") or t.get("Columns") or []]
    return [dict(zip(cols, row)) for row in t.get("rows") or t.get("Rows") or [] if isinstance(row, list)]
