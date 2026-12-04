"""DET1e (#1576): a query of several tabular results read by the measure as the watch reads it (eregion_core/
rule_routing.py, `carried_columns`, `source_tables`; glorfindel/detection_reliability.py; docs/design/
detection-fiable.md, §1).

The rule poller reads every table a query returns, their rows flattened (`MonitorDetector.run_query`): a query
`A; B` hands it the rows of `A` and of `B`. The load of the data plane refuses it (SEC-A4c, `explain`); the
measure of the control plane read the last expression only — `B`'s keys said of `A`'s rows too. Reproduced on
origin/main (00bc5022): `AzureActivity | project OperationNameValue; AzureActivity | project _ResourceId` was read
as carrying `_ResourceId`, its stopped VM off and the measure reliable, while the rule poller filed the lines of `A`
on no VM. One rule now, the load's (`_one_result`): a query of more than one result does not tell its keys nor its
source — the measure's cell unknown, never reliable, never off, never `none`.

No Azure, no model: synthetic lines handed to the rule poller's `_targets` and `_route`, fake readers.
"""
from __future__ import annotations

import pytest

from eregion_core.rule_routing import Unreadable, carried_columns, explain, source_tables
from glorfindel import detection_reliability as det
from tests.unit.test_detection_reliability import _asset, _cell, _live, _measure, _status, _vm, VM_A, VM_B
from tests.unit.test_detection_reliability_coverage import _activity_count, _b, _routed_by_the_poller, _stopped

_NO_ID = {"OperationNameValue": "MICROSOFT.COMPUTE/VIRTUALMACHINES/WRITE"}

SEVERAL = [
    # the first result drops the key the last keeps: its lines name no VM
    "AzureActivity | project OperationNameValue; AzureActivity | project _ResourceId, OperationNameValue",
    # the first keeps it, the last drops it: the lines of the first are routed
    "AzureActivity | project _ResourceId; AzureActivity | summarize n = count() by OperationNameValue",
    # a `let` and a `set` between are no result; two expressions still are two
    "let Recent = AzureActivity | where TimeGenerated > ago(1h); set notruncation; Recent | project "
    "OperationNameValue; Recent | project _ResourceId",
    # the same expression twice: two tables all the same
    "AzureActivity | project _ResourceId; AzureActivity | project _ResourceId",
    # a trailing `;` and blanks: still two
    "AzureActivity | project OperationNameValue ;\n  AzureActivity | project _ResourceId ;  ",
]


@pytest.mark.parametrize("query", SEVERAL)
def test_a_query_of_several_results_does_not_tell_its_keys_nor_its_source(query):
    """The load refuses it on the data plane (one result, read whole); the measure's reading, the same rule: its
    keys and its source not told (None), never the last expression's."""
    assert explain(query)[1] == "more than one tabular result: the watch reads every table"
    assert carried_columns(query) is None
    assert source_tables(query) is None


@pytest.mark.parametrize("query, columns", [
    ("let Recent = AzureActivity | where TimeGenerated > ago(1h); Recent | project _ResourceId", {"_ResourceId"}),
    ("set notruncation; AzureActivity | project _ResourceId", {"_ResourceId"}),
    ("declare query_parameters(n:int = 3); AzureActivity | project _ResourceId", {"_ResourceId"}),
    ("AzureActivity | project _ResourceId;", {"_ResourceId"}),
    ("AzureActivity | summarize n = count() by OperationNameValue", set()),
])
def test_one_result_among_statements_that_return_none_is_still_read(query, columns):
    """The positive witness: a `let`, a `set`, a `declare`, a trailing `;` return no table — one result, read as
    before, its source told."""
    assert set(carried_columns(query)) == columns
    assert source_tables(query) == frozenset({"AzureActivity"})


def test_no_result_at_all_is_not_told():
    """A query of `let`s only returns nothing the reading can follow: not told, as before."""
    assert carried_columns("let x = AzureActivity | project _ResourceId;") is None
    assert source_tables("let x = AzureActivity;") is None


def test_the_measure_reads_a_rule_of_several_results_unknown_never_off_never_reliable(tmp_path):
    """The finding, end to end: the first result's lines carry no id — the rule poller files them on no VM — while
    the last's would. The measure said `resource`, B stopped off and the measure reliable (code 0); now its keys are
    not told — B unknown, never off; A unknown, never reliable (M9581, M9583)."""
    rule = _activity_count(query=SEVERAL[0])
    assets = [_asset(), _b()]
    assert _routed_by_the_poller([rule], assets, _NO_ID, tmp_path) == {rule.name: ["unattributed"]}
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped())
    c = _cell(r, rule.name, "vm-example-02")
    assert (c["attribution"], c["routed"], c["state"]) == ("unknown", "unknown", det.UNKNOWN)
    assert c["why"][0] == ("its query's text does not tell which columns its lines carry: whether one names a VM, "
                           "not told")
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and r["counts"]["off"] == 0
    assert _vm(r)["verdict"] == det.UNKNOWN
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def test_the_measure_never_says_none_where_the_first_result_s_lines_are_routed(tmp_path):
    """The other way: the last result names no VM, the first's lines are routed to B by the rule poller. Read on the
    last expression, the cell said `none` and B blind; now not told — never `none`, never blind on its account."""
    rule = _activity_count(query=SEVERAL[1])
    assets = [_asset(), _b(beat=60)]
    assert _routed_by_the_poller([rule], assets, {"_ResourceId": VM_B}, tmp_path) == {rule.name: [VM_B.lower()]}
    r = _measure([rule], assets=assets, status=_status([rule]), live=_live(vms=(VM_A, VM_B)))
    c = _cell(r, rule.name, "vm-example-02")
    assert (c["attribution"], c["routed"]) == ("unknown", "unknown")
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and r["verdict"] == det.UNKNOWN


def test_a_rule_whose_keys_are_not_told_is_never_reliable_whatever_else_holds(tmp_path, monkeypatch):
    """The measure's guard, apart from the reading (M9584): a rule whose keys are not told (`route_keys` None),
    its VM fed, polled and running — the cell unknown, the VM and the measure never reliable."""
    rule = _activity_count()
    monkeypatch.setattr(det, "route_keys", lambda _rule: None)
    r = _measure([rule], assets=[_asset()], status=_status([rule]))
    assert _cell(r, rule.name)["state"] == det.UNKNOWN
    assert _vm(r)["verdict"] == det.UNKNOWN and r["verdict"] != det.RELIABLE
    assert det.exit_code(r) == det.EXIT_UNKNOWN


def test_a_string_not_closed_stays_unreadable_at_load():
    """The load's reading still raises on a string not closed, before counting the results."""
    with pytest.raises(Unreadable):
        explain("AzureActivity | where Caller == 'x; AzureActivity | project _ResourceId")
