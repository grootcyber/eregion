"""DET1d, fourth round (#1561): the measure says a way by address, or a VM off, only on a text it reads whole
(eregion_core/rule_routing.py, glorfindel/detection_reliability.py; docs/design/detection-fiable.md, §3, §6).

The Opus review and Codex's cross review of the third round found, each reproduced on its head (1e486200): an
admitted form followed by an operator (`… == ""`, `… in (…)`) read as the form; a complement that fills with
nothing (`take_anyif(CallerIpAddress, false)`, `iif(true, …)`); a `~~~` literal not masked, its `;` moving the
source; a storage table's lines tried by the VM's id because a `let` of AzureActivity made the rule the control
plane's; a name in brackets glued to `project-away`. Each gave a deallocated VM off, the measure reliable or the
VM said off, while the rule poller files the line unattributed. The family is closed the strict way: what the
measure does not read whole is unknown.

No Azure, no model: synthetic lines handed to the rule poller's `_targets` and `_route`, fake readers, a clock in
the test's hand.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from eregion_core.rule_routing import (SHIPPED_ADDRESS_FILLS, Unreadable, address_rewritten, carried_columns, explain,
                                       fingerprint, mask, names_in_brackets, refusal, source_tables)
from glorfindel import detection_reliability as det
from glorfindel.detection_rules import DetectionRule
from glorfindel.log_freshness import table_of
from tests.unit.test_detection_reliability import (IP_A, VM_A, VM_B, WS, _asset, _cell, _measure, _owners, _shipped,
                                                   _status, _vm)
from tests.unit.test_detection_reliability_coverage import IP_B, STORAGE, _activity_count, _b, _stopped
from tests.unit.test_detection_reliability_sources import _data, _poller_routes

BENCH = Path(det.__file__).resolve().parents[1] / "infra" / "glorfindel-host" / "client_rules.bench.yaml"
BOTH = {IP_A: VM_A.lower(), IP_B: VM_B.lower()}
PORT = 'tostring(split(CallerIpAddress, ":")[0])'
_FILL = ("AzureActivity | summarize arg_max(TimeGenerated, *), N = take_anyif(CallerIpAddress, {take}) by "
         "CorrelationId | extend Fill = isempty(CallerIpAddress) | extend CallerIpAddress = {fill} "
         "| project CallerIpAddress")


def _fill(take="isnotempty(CallerIpAddress)", fill="iif(Fill, N, CallerIpAddress)") -> str:
    return _FILL.format(take=take, fill=fill)


def _unknown_never_off(rule, line, tmp_path, owners=BOTH) -> None:
    """The rule poller files `line` unattributed; the measure, A and B mapped and B deallocated: B's way not told,
    unknown — never off, the measure never reliable."""
    assets = [_asset(), _b()]
    assert _poller_routes(rule, assets, line, owners, tmp_path) == ["unattributed"]
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped(), owners=_owners(owners))
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "unknown"
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and r["counts"]["off"] == 0
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def _blind_never_off(rule, line, tmp_path, owners=None) -> None:
    """The rule poller files `line` unattributed; the measure, B unmapped and deallocated: blind, never off."""
    assets = [_asset(), _b()]
    owners = {IP_A: VM_A.lower()} if owners is None else owners
    assert _poller_routes(rule, assets, line, owners, tmp_path) == ["unattributed"]
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped(), owners=_owners(owners))
    assert _cell(r, rule.name, "vm-example-02")["routed"] in ("no", "")
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND and r["counts"]["off"] == 0
    assert r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND


# ── 1. an admitted form read whole, never the start of an expression that goes on (Opus 1, Codex 1) ──

@pytest.mark.parametrize("address", [
    f'{PORT} == ""',
    f'{PORT} in ("10.0.0.4")',
    "iif(Fill, N, CallerIpAddress) == \"\"",
])
def test_an_admitted_address_form_followed_by_an_operator_is_written(address, tmp_path):
    """`CallerIpAddress` then holds a boolean, which the rule poller never reads as an address (M9477)."""
    query = _fill(fill=address) if address.startswith("iif") else \
        f"AzureActivity | extend CallerIpAddress = {address} | project CallerIpAddress"
    assert address_rewritten(query) and carried_columns(query) == {"CallerIpAddress"}
    _unknown_never_off(_activity_count(query=query), {"CallerIpAddress": False}, tmp_path)


@pytest.mark.parametrize("address", [f'{PORT} == ""', f'{PORT} in ("10.0.0.4")'])
def test_a_storage_rule_whose_port_form_goes_on_is_refused_never_off(address, tmp_path):
    """The data plane's reading (`explain`) shares the form: the rule refused at load, its lines name no VM — B
    blind, never off (M9477)."""
    rule = _data(f"StorageBlobLogs | extend CallerIpAddress = {address} | project _ResourceId, CallerIpAddress")
    assert explain(rule.query)[0] == frozenset() and refusal(rule.query)
    _blind_never_off(rule, {"_ResourceId": STORAGE, "CallerIpAddress": False}, tmp_path, owners=BOTH)


@pytest.mark.parametrize("query", [
    f"AzureActivity | extend CallerIpAddress = {PORT} | project CallerIpAddress",
    f"AzureActivity | extend CallerIpAddress = {PORT}, Kept = 1 | project CallerIpAddress",
    f"let L = AzureActivity | extend CallerIpAddress = {PORT};\nL | project CallerIpAddress",
])
def test_the_admitted_forms_read_whole_stay_a_way_by_address(query):
    """The positive witness of the port: the form, whole, before a `,`, a `|`, a `;` or the end — B mapped, off. The
    complement's witness is the shipped rules' text (section 2)."""
    assert not address_rewritten(query)
    rule = _activity_count(query=query)
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped(), owners=_owners(BOTH))
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "yes"
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF


# ── 2. a complement read on the shipped rules' whole text only (Codex 2, XR-DET1d4, fifth round) ─────

# The shipped rules that fill the caller's address from another line of the operation: six by `iif(Fill, …)`, one
# by `iif(OtherCaller, …)` — the two orders —, and the bench's copy of the first.
FILLS = ("nsg-change-outside-glorfindel", "role-assignment-write", "snapshot-by-unexpected-caller",
         "restorepoint-by-unexpected-caller", "run-command-by-glorfindel-outside-isolation",
         "run-command-by-external-caller", "bastion-shareable-link-created")
SLASHED = {IP_A: VM_A.lower(), IP_B: VM_B.lower() + "/"}


def _shipped_rule(name: str, bench=False) -> DetectionRule:
    return next(r for r in (_bench() if bench else _shipped()) if r.name == name)


def _by_address(rule) -> tuple[str, str, dict]:
    """(B's routed, B's verdict, the measure): B deallocated and held as `id/` — a line by id reaches none (DET1b) —,
    its address mapped to that entry: the measure on the way by address alone."""
    r = _measure([rule], assets=[_asset(), _b(VM_B + "/")], status=_status([rule]), power=_stopped(),
                 owners=_owners(SLASHED))
    return _cell(r, rule.name, "vm-example-02")["routed"], _vm(r, "vm-example-02")["verdict"], r


@pytest.mark.parametrize("name, bench", [(n, False) for n in FILLS] + [("nsg-change-outside-glorfindel", True)])
def test_a_shipped_fill_read_whole_stays_a_way_by_address(name, bench):
    """The positive witness, both orders of the `iif`: the shipped text, a comment and its blanks laid out otherwise
    — the same text normalized —, B reached by its address: off, never unknown (M9488)."""
    rule = _shipped_rule(name, bench)
    laid_out = replace(rule, query="// a copy\n" + "  \n ".join(rule.query.split("\n")))
    for r in (rule, laid_out):
        assert not address_rewritten(r.query) and fingerprint(r.query) in SHIPPED_ADDRESS_FILLS
        assert _by_address(r)[:2] == ("yes", det.OFF)


@pytest.mark.parametrize("name, old, new", [
    ("nsg-change-outside-glorfindel", "Named and isnotempty(CallerIpAddress)",
     "Named and isnotempty(CallerIpAddress) and false"),
    ("nsg-change-outside-glorfindel", "| extend Fill = not(Named) and Callers == 1", "| extend Fill = true"),
    ("nsg-change-outside-glorfindel", "| where Succeeded > 0", "| mv-expand NamedCallerIp | where Succeeded > 0"),
    ("nsg-change-outside-glorfindel", '"MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/WRITE"', '"x"'),
    ("restorepoint-by-unexpected-caller", "OtherCaller and isnotempty(CallerIpAddress)",
     "OtherCaller and isempty(CallerIpAddress)"),
    ("restorepoint-by-unexpected-caller", "| extend OtherCaller = not(AzureBackup)",
     "| extend OtherCaller = false and not(AzureBackup)"),
])
def test_a_shipped_fill_changed_is_no_shipped_fill(name, old, new):
    """One shipped text changed — the predicate of its `take_anyif`, the condition of its `iif`, its complement
    rewritten, a value — is no longer the shipped rule, its fill line intact: its way by address not told, B unknown,
    never off (M9480)."""
    rule = _shipped_rule(name)
    assert old in rule.query
    changed = replace(rule, query=rule.query.replace(old, new, 1))
    assert address_rewritten(changed.query) and fingerprint(changed.query) not in SHIPPED_ADDRESS_FILLS
    routed, verdict, r = _by_address(changed)
    assert (routed, verdict) == ("unknown", det.UNKNOWN) and r["counts"]["off"] == 0
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def test_the_fills_the_measure_reads_are_the_shipped_rules(monkeypatch):
    """The code's set and the shipped texts are one: each shipped or bench rule that writes the caller's address
    (other than the port taken off) is in it, and it holds nothing else — a shipped rule changed turns this red."""
    import eregion_core.rule_routing as rr
    monkeypatch.setattr(rr, "SHIPPED_ADDRESS_FILLS", frozenset())
    writers = {r.name + (" (bench)" if bench else ""): fingerprint(r.query)
               for bench, rules in ((False, _shipped()), (True, _bench())) for r in rules if address_rewritten(r.query)}
    monkeypatch.undo()
    assert sorted(writers) == sorted(FILLS + ("nsg-change-outside-glorfindel (bench)",))
    assert set(writers.values()) == SHIPPED_ADDRESS_FILLS, writers


@pytest.mark.parametrize("query", [
    _fill(take="false"),
    _fill(take="true"),
    _fill(take="1 == 1"),
    _fill(take="isnotempty(CallerIpAddress)) == \"\" , M = count("),
    _fill(fill="iif(true, N, CallerIpAddress)"),
    _fill(fill="iif(false, CallerIpAddress, N)"),
    _fill(fill="iif(1, N, CallerIpAddress)"),
    # The forms the fourth round admitted, then XR-DET1d4's: the shipped form, not a shipped text.
    _fill(),
    _fill(fill="iif(Fill, CallerIpAddress, N)"),
    "AzureActivity | summarize arg_max(TimeGenerated, *), NamedCallerIp = take_anyif(CallerIpAddress, "
    "isnotempty(CallerIpAddress) and false) by CorrelationId | extend Fill = true "
    "| extend CallerIpAddress = iif(Fill, NamedCallerIp, CallerIpAddress) | project CallerIpAddress",
    "let Always = true;\n" + _fill(fill="iif(Always, N, CallerIpAddress)"),
    _FILL.replace("| extend Fill = isempty(CallerIpAddress) ", "| extend Keep = false ").format(
        take="isnotempty(CallerIpAddress)", fill="iif(Keep, CallerIpAddress, N)"),
    _fill(take="isempty(CallerIpAddress)"),
    _fill().replace("AzureActivity |", "AzureActivity | where isempty(CallerIpAddress) |", 1),
    _fill().replace("by CorrelationId |", "by CorrelationId | mv-expand N |", 1),
    "let Other = AzureActivity | project CorrelationId, N = Caller;\n" + _FILL.replace(
        ", N = take_anyif(CallerIpAddress, {take})", "").replace(
        "by CorrelationId |", "by CorrelationId | lookup Other on CorrelationId |").format(
        fill="iif(Fill, N, CallerIpAddress)"),
])
def test_a_complement_that_fills_with_nothing_said_is_unknown(query, tmp_path):
    """A complement other than a shipped rule's whole text — `N` taken under a constant or a predicate always false,
    filled under a literal or a name bound to one, `N` rewritten (`mv-expand`, `lookup`), the shipped form itself
    —: what fills the address not told — the line without an address unattributed, B unknown, never off (M9479,
    M9480)."""
    assert address_rewritten(query)
    _unknown_never_off(_activity_count(query=query), {"CallerIpAddress": ""}, tmp_path)


# ── 3. a multi-line literal masked before comments and statements (Codex 3) ──────────────────────────

def test_a_tilde_literal_hides_its_semicolon_and_its_comment(tmp_path):
    """`~~~x; Syslog … //~~~` is a string: the lines come from StorageBlobLogs, as the freshness reads it — by their
    address only, B unmapped blind, never off (M9481)."""
    rule = _data("StorageBlobLogs | where OperationName != ~~~x; Syslog | project _ResourceId //~~~")
    assert source_tables(rule.query) == {"StorageBlobLogs"} and table_of(rule) == "StorageBlobLogs"
    assert det.source_table(rule) == "StorageBlobLogs" and det.by_storage(rule)
    _blind_never_off(rule, {"_ResourceId": STORAGE, "CallerIpAddress": f"{IP_B}:52114"}, tmp_path)


def test_a_tilde_literal_not_closed_is_unreadable():
    with pytest.raises(Unreadable):
        mask("Syslog | where SyslogMessage has ~~~x | project _ResourceId")
    assert address_rewritten("AzureActivity | where a == ~~~x") and source_tables("Syslog | where a == ~~~x") is None


# ── 4. a storage table's lines by their address only, whatever the plane (Codex 4) ──────────────────

def test_a_storage_rule_after_a_let_of_azure_activity_is_never_tried_by_the_vm_s_id(tmp_path):
    """The `let` of AzureActivity makes the rule the control plane's; its lines still come from StorageBlobLogs and
    name the account — B blind, never off (M9482)."""
    rule = _data("let Cached = AzureActivity | take 1;\nStorageBlobLogs | project _ResourceId")
    assert det.plane(rule) == "control" and det.source_table(rule) == "StorageBlobLogs" and det.by_storage(rule)
    _blind_never_off(rule, {"_ResourceId": STORAGE}, tmp_path)


# ── 5. a name in brackets, glued to its operator or not: not told (Codex 5, Opus limit 3) ───────────

ESCAPED = "['_Resource" + chr(92) + "u0049d']"


@pytest.mark.parametrize("query", [
    "AzureActivity | project _ResourceId | project-away['_ResourceId']",
    "AzureActivity | project _ResourceId | project-away ['_ResourceId']",
    "AzureActivity | project _ResourceId | project-away" + ESCAPED,
    "AzureActivity | project _ResourceId | project-keep['OperationNameValue']",
    "AzureActivity | project-rename Saved=['_ResourceId'] | project Saved",
    # Opus r4, 1: a name in brackets that is not one plain string — an operand the measure does not read in full.
    "AzureActivity | project _ResourceId | project-away [h'_ResourceId']",
    "AzureActivity | project _ResourceId | project-away[h'_ResourceId']",
    "AzureActivity | project _ResourceId | project-away ['_Resource' 'Id']",
    "AzureActivity | project _ResourceId | project-away['_Resource' 'Id']",
    "AzureActivity | project-rename Saved = [h'_ResourceId'] | project Saved",
    "AzureActivity | project [h'_ResourceId'], OperationNameValue",
    # Glued to an operator that is no projection: a name too, never an index.
    "AzureActivity | summarize count() by['_ResourceId']",
])
def test_a_control_name_in_brackets_is_not_told(query, tmp_path):
    """The line without `_ResourceId` unattributed; B unknown, never off — an operand of a projection not read in
    full leaves the keys not told, never passed over (M9483, M9485, M9486, M9487)."""
    assert names_in_brackets(query) and carried_columns(query) is None
    _unknown_never_off(_activity_count(query=query), {"OperationNameValue": "x"}, tmp_path)


@pytest.mark.parametrize("query", [
    'Syslog | project-away ["_ResourceId"]',
    'Syslog | project-away["_ResourceId"]',
    'Syslog | project-rename Saved = ["_ResourceId"]',
    "Syslog | project-away [h'_ResourceId']",
    "Syslog | project-away['_Resource' 'Id']",
    "Syslog | project-away ['_Resource' 'Id']",
    "Syslog | project-rename Saved = [h'_ResourceId']",
])
def test_a_data_name_in_brackets_is_not_told_in_the_measure(query, tmp_path):
    """The load's reading (`explain`, SEC-A4) does not follow the brackets and keeps `_ResourceId` — another lot;
    the measure does not take it, whatever the form in brackets: B unknown, never off (M9478, M9484)."""
    rule = _data(query)
    assert explain(query)[0] == {"_ResourceId"} and det.route_keys(rule) is None
    _unknown_never_off(rule, {"SyslogMessage": "x"}, tmp_path)


@pytest.mark.parametrize("query", [
    "AzureActivity | extend P = split(OperationNameValue, '/')[0] | project _ResourceId, P",
    "AzureActivity | extend A = tostring(parse_json(Claims)['appid']) | project _ResourceId, A",
    "AzureActivity | extend A = Properties['appid'] | project _ResourceId, A",
])
def test_an_index_is_no_name_in_brackets(query):
    """An index glued to its expression; one after a space is read as a name, not told — stricter (§6)."""
    assert not names_in_brackets(query) and carried_columns(query) == {"_ResourceId"}
    spaced = query.replace("['appid']", " ['appid']")
    assert spaced == query or (names_in_brackets(spaced) and carried_columns(spaced) is None)


# ── 6. the shipped rules and the bench's, read as before ──────────────────────────────────────────

def _bench() -> list[DetectionRule]:
    data = yaml.safe_load(BENCH.read_text(encoding="utf-8"))
    return [DetectionRule(name=r["name"], source=r.get("source") or "azure_monitor", workspace_id=WS,
                          query=r["query"], ttp=r.get("ttp", ""), resource_id="", auto_apply=True,
                          monitoring_backend_name="law-main")
            for r in data["rules"] if r.get("enabled", True)]


_DATA = ("data", "Syslog", {"_ResourceId"})
_CONTROL = ("control", "AzureActivity", {"_ResourceId", "CallerIpAddress"})
SHIPPED = {
    "ransomware-disk-write": ("data", "Perf", {"_ResourceId"}),
    "data-exfiltration-blob": ("data", "StorageBlobLogs", {"CallerIpAddress"}),
    **{n: _DATA for n in ("ssh-brute-force", "sudo-privilege-escalation", "auditd-sensitive-root-command",
                          "t1136-001-local-account-creation-linux-v1", "t1053-003-cron-crontab-replace",
                          "t1070-002-log-tamper", "t1059-004-shell-from-world-writable")},
    **{n: _CONTROL for n in ("nsg-change-outside-glorfindel", "role-assignment-write", "snapshot-by-unexpected-caller",
                             "restorepoint-by-unexpected-caller", "run-command-by-glorfindel-outside-isolation",
                             "run-command-by-external-caller", "bastion-shareable-link-created")},
    **{n: ("identity", "AuditLogs", set()) for n in ("entra-credential-added", "entra-app-consent",
                                                     "entra-privileged-role-assigned")},
    "entra-sp-unusual-signin": ("identity", "AADServicePrincipalSignInLogs", set()),
}
BENCH_RULES = {
    "sudo-privilege-escalation": _DATA,
    "nsg-change-outside-glorfindel": _CONTROL,
    "entra-sp-unusual-signin": ("identity", "AADServicePrincipalSignInLogs", set()),
    "auditd-sensitive-root-command": _DATA,
    "entra-credential-added-dir-tenant": ("identity", "AuditLogs", set()),
}


@pytest.mark.parametrize("rules, expected", [(_shipped, SHIPPED), (_bench, BENCH_RULES)], ids=["shipped", "bench"])
def test_the_shipped_and_bench_rules_are_read_as_before(rules, expected):
    """The 20 shipped rules and the bench's 5: the same plane, table and keys as on the third round's head
    (1e486200), no address rewritten, no name in brackets — only the storage table by its address."""
    got = {r.name: (det.plane(r), det.source_table(r), set(det.route_keys(r))) for r in rules()}
    assert got == expected
    for rule in rules():
        assert not address_rewritten(rule.query) and not names_in_brackets(rule.query), rule.name
        assert det.by_storage(rule) is (rule.name == "data-exfiltration-blob"), rule.name
