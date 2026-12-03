"""DET1d, third round (#1561): the table a rule's lines come from, and the address a query writes
(glorfindel/detection_reliability.py, eregion_core/rule_routing.py; docs/design/detection-fiable.md, §1, §3, §6).

The Opus review and Codex's cross review of the second round found, each first reproduced on its head (a816a523):
the table read as the first of the query's first statement — a `let` it only uses (`let Known = Heartbeat …;
StorageBlobLogs | …`) read for its freshness and its storage nature, a stopped VM off and a running one reliable,
code 0; a union of tables of two natures read by its first; an address the query writes (`extend CallerIpAddress =
""`) read as a way by address, A reliable and B off. The table is the source of the last statement; several
tables, or a source not told: unknown; an address written otherwise than the shipped rules write it: its way by
address unknown.

No Azure, no model: synthetic lines handed to the rule poller's `_targets` and `_route`, fake readers, a clock in
the test's hand.
"""
from __future__ import annotations

import pytest

from eregion_core.rule_routing import address_rewritten, carried_columns, source_tables
from glorfindel import detection_reliability as det
from glorfindel.detection_rules import DetectionRule, RulePoller
from glorfindel.discovery import AssetRegistry
from tests.unit.test_detection_reliability import (IP_A, VM_A, VM_B, WS, _asset, _at, _cell, _live, _measure,
                                                   _owners, _power, _shipped, _status, _vm)
from tests.unit.test_detection_reliability_coverage import (IP_B, STORAGE, _activity_count, _b, _routed_by_the_poller,
                                                            _rule, _stopped)

_BLOB = "StorageBlobLogs | where not(CallerIpAddress in (Known)) " \
        "| project TimeGenerated, _ResourceId, CallerIpAddress, OperationName"
LETS = [
    "let Known = Heartbeat | distinct ComputerIP;\n" + _BLOB,
    "let Unused = Syslog | count;\nStorageBlobLogs | project _ResourceId, CallerIpAddress",
]


def _data(query: str, name="client-rule") -> DetectionRule:
    return DetectionRule(name=name, source="azure_monitor", workspace_id=WS, ttp="T1041", resource_id="",
                         auto_apply=True, monitoring_backend_name="law-main", query=query)


def _poller_routes(rule, assets, line, owners, tmp_path) -> list[str]:
    """The keys the rule poller routes `line` to, the private-address map it reads `owners`."""
    registry = AssetRegistry(tmp_path / "assets.json")
    registry.update(list(assets))
    p = RulePoller([rule], lambda sig: None, dry_run=True, ip_owners=lambda: owners)
    p._registry = registry
    return sorted(p._route(rule, [dict(line)], p._targets(rule)))


def _fresh(*tables) -> dict:
    """`--live`: each table fresh for both VMs."""
    return {**_live(vms=(VM_A, VM_B)),
            **{(WS, t): {"error": None, "last": {v.lower(): _at(300) for v in (VM_A, VM_B)}} for t in tables}}


# ── 1. the table is the source of the last statement, never a `let`'s (Opus 1, Codex 1) ────────────

@pytest.mark.parametrize("query", LETS)
def test_a_storage_rule_after_a_let_routes_by_its_address_only_stopped_or_running(query, tmp_path):
    """A storage line names the account: B's address absent from the map, the rule poller routes it to none. B
    deallocated: blind, never off; B running, its lines fresh: blind, never reliable — a `let` it only uses is not
    its table (M9472)."""
    rule = _data(query)
    assert det.source_table(rule) == "StorageBlobLogs" and det.by_storage(rule)
    assets = [_asset(), _b()]
    line = {"_ResourceId": STORAGE, "CallerIpAddress": f"{IP_B}:52114", "OperationName": "PutBlob"}
    assert _poller_routes(rule, assets, line, {IP_A: VM_A.lower()}, tmp_path) == ["unattributed"]
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped())
    c = _cell(r, rule.name, "vm-example-02")
    assert c["table"] == "StorageBlobLogs" and c["routed"] == "no"
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND and r["counts"]["off"] == 0
    assert r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND
    r = _measure([rule], assets=[_asset(), _b(beat=60)], status=_status([rule]), power=_power(),
                 live=_fresh("Heartbeat", "StorageBlobLogs"))
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND and r["verdict"] == det.BLIND


def test_a_let_named_as_the_source_is_read_through(tmp_path):
    """`let T = StorageBlobLogs | …; T | project …`: the lines come from StorageBlobLogs — by their address only,
    B unmapped blind, never off (M9475)."""
    rule = _data("let T = StorageBlobLogs | where OperationName == 'PutBlob';\nT | project _ResourceId, "
                 "CallerIpAddress")
    assert det.source_table(rule) == "StorageBlobLogs"
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped())
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "no"
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND and r["counts"]["off"] == 0


def test_a_let_of_heartbeat_before_a_syslog_rule_reads_its_syslog():
    """`let K = Heartbeat | distinct Computer;` before the shipped `ssh-brute-force`: its lines are Syslog's, read
    as the rule alone — A silent in Syslog, its Heartbeat fresh: blind both, never reliable."""
    ssh = _rule("ssh-brute-force")
    led = _data("let K = Heartbeat | distinct Computer;\n" + ssh.query, name=ssh.name)
    live = {**_live(vms=()), (WS, "Heartbeat"): {"error": None, "last": {VM_A.lower(): _at(300)}}}
    for rule in (ssh, led):
        r = _measure([rule], status=_status([rule]), live=live)
        c = _cell(r, rule.name)
        assert (c["table"], c["by"], c["fed"]) == ("Syslog", "vm", "silent")
        assert r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND


@pytest.mark.parametrize("query", [
    "union Syslog, StorageBlobLogs | where _ResourceId has 'storageAccounts' | project _ResourceId",
    "union StorageBlobLogs, Syslog | project _ResourceId",
])
def test_a_union_of_two_tables_is_unknown_never_off_nor_blind(query, tmp_path):
    """Lines of two tables (a storage table's naming the account, Syslog's the VM): which names a VM is not told —
    unknown, never off (M9473), never blind where Syslog's line routes."""
    rule = _data(query)
    assert det.source_table(rule) is None and not det.by_storage(rule)
    assets = [_asset(), _b()]
    assert _routed_by_the_poller([rule], assets, {"_ResourceId": STORAGE}, tmp_path)[rule.name] == ["unattributed"]
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped())
    c = _cell(r, rule.name, "vm-example-02")
    assert c["routed"] == "unknown" and c["table"] == ""
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and r["counts"]["off"] == 0
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def test_a_union_of_one_table_or_a_let_of_it_is_that_table():
    assert source_tables("union Syslog, (Syslog | where Facility == 'auth') | project _ResourceId") == {"Syslog"}
    assert source_tables("let S = Syslog | where 1 == 1;\nunion S, Syslog | project _ResourceId") == {"Syslog"}
    assert source_tables("datatable(a:int)[1] | take 1") is None
    assert source_tables("union withsource=T Syslog, Perf | take 1") is None
    assert source_tables("union Sys* | take 1") is None
    # A union after a `|`, or of a stage in parentheses with another table: not one table — the data plane
    # refuses both at load (`routing_refusal`), the control plane does not read them (`carried_columns`).
    assert source_tables("StorageBlobLogs | union Syslog | project _ResourceId") is None
    assert source_tables("union (StorageBlobLogs | where 1 == 1), Syslog | project _ResourceId") == \
        {"StorageBlobLogs", "Syslog"}


def test_the_shipped_rules_read_the_table_they_read_before():
    """The positive witness: every shipped rule (none with a `let` before its source), its table as before."""
    from glorfindel.log_freshness import table_of
    for rule in _shipped():
        assert det.source_table(rule) == table_of(rule), rule.name
    blob = _rule("data-exfiltration-blob")
    assert det.table_and_by(blob) == ("StorageBlobLogs", "workspace") and det.by_storage(blob)
    assert det.table_and_by(_rule("ssh-brute-force")) == ("Syslog", "vm")


# ── 2. an address the query writes is no way by address (Codex 2) ─────────────────────────────────

def test_an_address_written_empty_is_unknown_never_a_way_by_address(tmp_path):
    """`extend CallerIpAddress = ""`: the rule poller files the line unattributed. A and B mapped, B deallocated:
    unknown both, never A reliable nor B off (M9474)."""
    rule = _activity_count(query='AzureActivity | extend CallerIpAddress = "" | project CallerIpAddress')
    assert address_rewritten(rule.query) and carried_columns(rule.query) == {"CallerIpAddress"}
    assets = [_asset(), _b()]
    both = {IP_A: VM_A.lower(), IP_B: VM_B.lower()}
    assert _poller_routes(rule, assets, {"CallerIpAddress": ""}, both, tmp_path) == ["unattributed"]
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped(), owners=_owners(both))
    assert {c["routed"] for v in r["vms"] for c in v["rules"]} == {"unknown"}
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and r["counts"]["off"] == 0
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def test_an_address_written_keeps_a_way_by_id_established_apart():
    """`_ResourceId` kept as Azure wrote it: the line by id routes to B — off, said apart."""
    rule = _activity_count(query='AzureActivity | extend CallerIpAddress = "" | project _ResourceId, CallerIpAddress')
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped())
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "yes"
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF


@pytest.mark.parametrize("query", [
    "AzureActivity | extend CallerIpAddress = tostring(split(CallerIpAddress, ':')[0]) | project CallerIpAddress",
    "AzureActivity | summarize arg_max(TimeGenerated, *), NamedIp = take_anyif(CallerIpAddress, "
    "isnotempty(CallerIpAddress)) by CorrelationId | extend Fill = isempty(CallerIpAddress) "
    "| extend CallerIpAddress = iif(Fill, NamedIp, CallerIpAddress) | project CallerIpAddress",
])
def test_an_address_written_as_the_shipped_rules_write_it_is_a_way_by_address(query):
    """The port taken off, or the address of another line of the operation: an address Azure wrote — B mapped and
    deallocated, off."""
    assert not address_rewritten(query)
    rule = _activity_count(query=query)
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped(),
                 owners=_owners({IP_A: VM_A.lower(), IP_B: VM_B.lower()}))
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "yes"
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF


# An admissible complement: `N` taken from a line of the operation by a condition that reads a column, filled under
# a condition named and defined (`Fill`) — the witness that `N` rewritten is no complement (Codex, fourth round).
_FILL = ("AzureActivity | summarize arg_max(TimeGenerated, *), N = take_anyif(CallerIpAddress, "
         "isnotempty(CallerIpAddress)) by CorrelationId | extend Fill = isempty(CallerIpAddress) {}"
         "| extend CallerIpAddress = iif(Fill, N, CallerIpAddress) | project CallerIpAddress")


@pytest.mark.parametrize("query", [
    "AzureActivity | extend CallerIpAddress = iif(Fill, '10.0.0.5', CallerIpAddress) | project CallerIpAddress",
    _FILL.format("| extend N = 'x' "),
    "AzureActivity | project-rename CallerIpAddress = Caller | project CallerIpAddress",
    "AzureActivity | extend ['CallerIpAddress'] = Caller | project CallerIpAddress",
    "AzureActivity | extend['CallerIpAddress'] = Caller | project CallerIpAddress",
])
def test_an_address_written_otherwise_is_rewritten(query):
    assert address_rewritten(query)


def test_n_rewritten_takes_an_admissible_complement_to_unknown():
    """The same complement, `N` rewritten after its `take_anyif`: not an address Azure wrote — B mapped and
    deallocated, off before, unknown after, never off."""
    owners = _owners({IP_A: VM_A.lower(), IP_B: VM_B.lower()})
    for extra, routed, verdict in (("", "yes", det.OFF), ("| extend N = 'x' ", "unknown", det.UNKNOWN)):
        rule = _activity_count(query=_FILL.format(extra))
        assert address_rewritten(rule.query) is (routed == "unknown")
        r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped(), owners=owners)
        assert _cell(r, rule.name, "vm-example-02")["routed"] == routed
        assert _vm(r, "vm-example-02")["verdict"] == verdict


def test_the_shipped_rules_write_no_address_the_measure_does_not_read():
    """Each shipped rule keeps its keys, and its address as Azure wrote it."""
    for rule in _shipped():
        assert not address_rewritten(rule.query), rule.name
    assert {r.name: det.route_keys(r) for r in _shipped() if det.plane(r) == "control"} == {
        r.name: frozenset({"_ResourceId", "CallerIpAddress"}) for r in _shipped() if det.plane(r) == "control"}


# ── 3. what reads as a one-line fix ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("op", ["join kind=inner", "lookup kind=leftouter"])
def test_a_right_side_closed_right_before_on_is_read(op):
    """`(…)on`, with no space: the right side read as with one."""
    left = "AzureActivity | project _ResourceId, OperationNameValue | "
    right = " (AzureActivity | project OperationNameValue){}on $left.OperationNameValue == $right.OperationNameValue"
    for gap in ("", " "):
        assert carried_columns(left + op + right.format(gap)) == {"_ResourceId"}


@pytest.mark.parametrize("gap", ["", " "])
def test_a_name_escaped_in_brackets_is_not_told(gap):
    """A name in brackets with a backslash escape (`u0049`, the letter I: `_ResourceId` to KQL), glued to its
    operator or not: not decoded, not told — never kept as carried (M9476); a name in brackets plain, not told
    either (DET1d, fourth round)."""
    escaped = "['_Resource" + chr(92) + "u0049d']"
    assert carried_columns("AzureActivity | project _ResourceId | project-away" + gap + escaped) is None
    assert carried_columns("AzureActivity | project _ResourceId | project-away" + gap + "['_ResourceId']") is None
