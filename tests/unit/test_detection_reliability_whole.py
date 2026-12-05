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
                                       fingerprint, mask, names_in_brackets, refusal, source_tables, strips_port)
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


IP6_B = "fd00::4"
PORT_OFF = f"AzureActivity | extend CallerIpAddress = {PORT} | project CallerIpAddress"


CUT = "its query takes the port off the caller's address, cutting it at its first ':': this VM's address comes out as"


def test_the_port_taken_off_cuts_an_ipv6_and_the_stopped_vm_is_blind_never_off(tmp_path):
    """XR-DET1d7, reproduced on f5d0ec84: B's only address `fd00::4`, the port taken off — the rule poller gets
    `fd00` and files the line unattributed (the raw line reaches B); the measure routed the map's raw address: B
    off, the measure reliable, code 0. Now each address as the query leaves it: routed no — never a case without
    attribution —, the cut said, B blind, code 1 (M9499; XR-DET1d8, ninth round: pinned)."""
    rule = _activity_count(query=PORT_OFF)
    assert strips_port(rule.query) and not address_rewritten(rule.query)
    owners = {IP_A: VM_A.lower(), IP6_B: VM_B.lower()}
    assert _poller_routes(rule, [_asset(), _b()], {"CallerIpAddress": IP6_B}, owners, tmp_path) != ["unattributed"]
    _blind_never_off(rule, {"CallerIpAddress": IP6_B.split(":")[0]}, tmp_path, owners=owners)
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped(), owners=_owners(owners))
    cell = _cell(r, rule.name, "vm-example-02")
    assert cell["routed"] == "no"
    assert "; ".join(cell["why"]) == f"{CUT} 'fd00', which the rule poller does not route to it: none of its " \
        "lines by address reaches it"
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND and r["counts"]["off"] == 0
    assert r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND == 1


def test_the_cut_is_said_as_the_query_leaves_it_never_a_family_guessed():
    """A key of several ':' in the map (`10.0.0.4:443:extra`, synthetic): the rule poller takes the raw string,
    then, the port taken off, `10.0.0.4`, which is not B's — B blind; the reason says the cut and what it leaves,
    never an IPv6 (XR-DET1d8, minor)."""
    rule = _activity_count(query=PORT_OFF)
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped(),
                 owners=_owners({"10.0.0.4:443:extra": VM_B.lower()}))
    why = "; ".join(_cell(r, rule.name, "vm-example-02")["why"])
    assert f"{CUT} '10.0.0.4'," in why and "IPv6" not in why
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND


def test_the_port_taken_off_leaves_the_way_by_id_of_an_ipv6_only_vm(tmp_path):
    """XR-DET1d8's counter-example: the port taken off, the query keeping `_ResourceId` too, B stopped with
    `fd00::4` alone — the cut takes only its way by address: the rule poller routes the line naming B's id to B,
    the measure says yes by the id, B off, code 0, rightly."""
    rule = _activity_count(query=f"AzureActivity | extend CallerIpAddress = {PORT} | project _ResourceId, "
                                 "CallerIpAddress")
    assert strips_port(rule.query) and not address_rewritten(rule.query)
    owners = {IP_A: VM_A.lower(), IP6_B: VM_B.lower()}
    line = {"_ResourceId": VM_B, "CallerIpAddress": IP6_B.split(":")[0]}
    assert _poller_routes(rule, [_asset(), _b()], line, owners, tmp_path) == [VM_B.lower()]
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped(), owners=_owners(owners))
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "yes"
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF
    assert r["verdict"] == det.RELIABLE and det.exit_code(r) == det.EXIT_OK


@pytest.mark.parametrize("query, b_ips, value", [
    (PORT_OFF, (IP_B,), IP_B),                                            # an IPv4, the port taken off: bare
    ("AzureActivity | project CallerIpAddress", (IP_B,), f"{IP_B}:443"),  # an IPv4 as it came, with its port
    ("AzureActivity | project CallerIpAddress", (IP_B,), IP_B),           # an IPv4 as it came, without
    ("AzureActivity | project CallerIpAddress", (IP6_B,), IP6_B),         # an IPv6, kept whole
    (PORT_OFF, (IP6_B, IP_B), IP_B),                                      # dual stack: its IPv4 holds
])
def test_the_way_by_address_holds_where_the_port_cut_leaves_the_address(query, b_ips, value, tmp_path):
    """The positive witnesses of the eighth round: an IPv4 with or without its port, an IPv6 no query cuts, a dual
    stack VM by its IPv4 — the line the rule poller reads reaches B, the measure says yes, B off (M9499). The map's
    address and the line's value apart (XR-DET1d8): the query that keeps the column hands the rule poller the raw
    `10.0.0.5:443`, which it routes to B by taking the port off itself (M9500). The IPv4 witnesses try the rule
    poller, not the measure: for an IPv4, the measure cutting the map's key or not gives the same `yes` (XR-DET1d9).
    The witness that tells the measure's cut apart is M9499's, `fd00::4` cut to `fd00`
    (`test_the_port_taken_off_cuts_an_ipv6_and_the_stopped_vm_is_blind_never_off`)."""
    rule = _activity_count(query=query)
    owners = {IP_A: VM_A.lower(), **{ip: VM_B.lower() for ip in b_ips}}
    line = {"CallerIpAddress": value}                     # the query's output: the port off, or as it came
    assert _poller_routes(rule, [_asset(), _b()], line, owners, tmp_path) == [VM_B.lower()]
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped(), owners=_owners(owners))
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "yes"
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF


def test_the_shipped_storage_rule_keeps_its_verdict_by_an_ipv4_and_cuts_an_ipv6():
    """The shipped rule that takes the port off (`data-exfiltration-blob`) keeps only private IPv4 callers (its
    regex) before the cut: B by its IPv4, off as before; by an IPv6 alone, no line of it reaches B — blind."""
    blob = _shipped_rule("data-exfiltration-blob")
    assert strips_port(blob.query)
    for b_ip, verdict in ((IP_B, det.OFF), (IP6_B, det.BLIND)):
        owners = {IP_A: VM_A.lower(), b_ip: VM_B.lower()}
        r = _measure([blob], assets=[_asset(), _b()], status=_status([blob]), power=_stopped(),
                     owners=_owners(owners))
        assert _vm(r, "vm-example-02")["verdict"] == verdict, b_ip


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


def test_the_fills_the_measure_reads_are_the_shipped_rules():
    """The code's set and the shipped texts are one: each shipped or bench rule that writes the caller's address
    (other than the port taken off) is in it, and it holds nothing else — a shipped rule changed turns this red."""
    import eregion_core.rule_routing as rr
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rr, "SHIPPED_ADDRESS_FILLS", frozenset())
        writers = {r.name + (" (bench)" if bench else ""): fingerprint(r.query)
                   for bench, rules in ((False, _shipped()), (True, _bench()))
                   for r in rules if address_rewritten(r.query)}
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
    # Opus r5, 1-2: prefixed or joined, out of a projection — `parse`, `parse-where`, `mv-expand` write it.
    "AzureActivity | parse OperationNameValue with [h'_ResourceId'] '/' * | project _ResourceId",
    "AzureActivity | parse-where OperationNameValue with [h'_ResourceId'] '/' * | project _ResourceId",
    "AzureActivity | mv-expand [h'_ResourceId'] = pack_array('x') | project _ResourceId",
    "AzureActivity | mv-expand ['_Resource' 'Id'] = pack_array('x') | project _ResourceId",
    "AzureActivity | parse OperationNameValue with [h'CallerIpAddress'] '/' * | project CallerIpAddress",
    # XR-DET1d6: glued to an operator's option — never an index (seventh round).
    "AzureActivity | mv-expand kind=array[h'_ResourceId'] = pack_array('not-a-vm') | project _ResourceId",
    "AzureActivity | mv-expand kind=array[h'CallerIpAddress'] = pack_array('') | project CallerIpAddress",
    "AzureActivity | mv-expand with_itemindex=i[h'_ResourceId'] = pack_array('x') | project _ResourceId",
    "AzureActivity | mv-expand bagexpansion=array kind=array[@'_ResourceId'] = pack_array('x') | project _ResourceId",
    "AzureActivity | mv-apply kind=array['_Resource' 'Id'] = pack_array('x') on (take 1) | project _ResourceId",
    "AzureActivity | parse kind=regex[h'_ResourceId'] with * 'x' | project _ResourceId",
    # No brackets: an operand of a projection the measure does not read in full, its own guard (sixth round).
    "AzureActivity | project _ResourceId | project-away @'_ResourceId'",
    "AzureActivity | project-rename Saved = tostring(_ResourceId) | project Saved",
    "AzureActivity | project tostring(_ResourceId), OperationNameValue",
])
def test_a_control_name_in_brackets_is_not_told(query, tmp_path):
    """The line without `_ResourceId` unattributed; B unknown, never off — an operand of a projection not read in
    full leaves the keys not told, never passed over; a name prefixed or joined in brackets, wherever it stands —
    glued to an operator's option too —, a name (M9483, M9485, M9486, M9487, M9489, M9495)."""
    assert names_in_brackets(query) and carried_columns(query) is None
    _unknown_never_off(_activity_count(query=query), {"OperationNameValue": "x"}, tmp_path)


_REFUSED_AT_LOAD = frozenset()
_LOADED = frozenset({"_ResourceId"})


@pytest.mark.parametrize("query, at_load", [
    ('Syslog | project-away ["_ResourceId"]', _REFUSED_AT_LOAD),
    ('Syslog | project-away["_ResourceId"]', _REFUSED_AT_LOAD),
    ('Syslog | project-rename Saved = ["_ResourceId"]', _REFUSED_AT_LOAD),
    ("Syslog | project-away [h'_ResourceId']", _REFUSED_AT_LOAD),
    ("Syslog | project-away['_Resource' 'Id']", _REFUSED_AT_LOAD),
    ("Syslog | project-away ['_Resource' 'Id']", _REFUSED_AT_LOAD),
    ("Syslog | project-rename Saved = [h'_ResourceId']", _REFUSED_AT_LOAD),
    # Opus r5, 1-2: out of a projection.
    ("Syslog | parse SyslogMessage with [h'_ResourceId'] ' ' * | project _ResourceId, SyslogMessage", _REFUSED_AT_LOAD),
    ("Syslog | parse-where SyslogMessage with [h'_ResourceId'] ' ' * | project _ResourceId, SyslogMessage",
     _REFUSED_AT_LOAD),
    ("Syslog | mv-expand [h'_ResourceId'] = pack_array('x') | project _ResourceId, SyslogMessage", _REFUSED_AT_LOAD),
    # XR-DET1d6: glued to an operator's option (seventh round).
    ("Syslog | mv-expand kind=array[h'_ResourceId'] = pack_array('not-a-vm') | project _ResourceId, SyslogMessage",
     _REFUSED_AT_LOAD),
    ("Syslog | mv-expand with_itemindex=i[h'_ResourceId'] = pack_array('x') | project _ResourceId, SyslogMessage",
     _REFUSED_AT_LOAD),
    ("Syslog | mv-apply kind=array[H'_ResourceId'] = pack_array('x') on (take 1) | project _ResourceId, SyslogMessage",
     _REFUSED_AT_LOAD),
    # No brackets: an operand of a projection not read in full (sixth round) — loaded, the measure not told.
    ("Syslog | project-away @'_ResourceId'", _LOADED),
    ("Syslog | project-rename Saved = tostring(_ResourceId)", _LOADED),
])
def test_a_data_name_in_brackets_is_not_told_in_the_measure(query, at_load, tmp_path):
    """The measure does not take the keys, whatever the form in brackets, wherever it stands, glued to an operator's
    option too: B unknown, never off (M9478, M9484, M9489, M9495). The load's reading (`explain`), told case by case:
    it refuses each name in brackets, by the same reading of the brackets (SEC-A4c, test_rule_routing_brackets.py);
    an operand not read in full, with no bracket, still loads with `_ResourceId`."""
    rule = _data(query)
    assert det.route_keys(rule) is None                     # the measure: not told
    assert explain(query)[0] == at_load                     # the load: as told for the case
    _unknown_never_off(rule, {"SyslogMessage": "x"}, tmp_path)


@pytest.mark.parametrize("bracket", ["[h'_ResourceId']", "['_ResourceId']"])
@pytest.mark.parametrize("line, plane", [
    ({"_ResourceId": "not-a-vm"}, "AzureActivity"),
    ({"_ResourceId": "not-a-vm", "SyslogMessage": "x"}, "Syslog"),
])
def test_the_name_glued_to_kind_array_is_reproduced_unknown_on_both_planes(line, plane, bracket, tmp_path):
    """XR-DET1d6, reproduced on 4f0c54d2: `mv-expand kind=array[h'_ResourceId'] = pack_array('not-a-vm')` — the
    line names no VM, the rule poller files it unattributed; the measure said B off (code 0). Now not told: B
    unknown, never off, on both planes (M9495); the plain bracket too (XR-DET1d7: its verdict, on both planes)."""
    query = (f"{plane} | mv-expand kind=array{bracket} = pack_array('not-a-vm') "
             f"| project _ResourceId{', SyslogMessage' if plane == 'Syslog' else ''}")
    rule = _activity_count(query=query) if plane == "AzureActivity" else _data(query)
    assert names_in_brackets(query) and det.route_keys(rule) is None
    _unknown_never_off(rule, line, tmp_path)


@pytest.mark.parametrize("bracket", ["[h'CallerIpAddress']", "['CallerIpAddress']"])
def test_a_caller_glued_to_kind_array_is_an_address_written(bracket):
    """XR-DET1d6: the caller's address written by `mv-expand kind=array[h'CallerIpAddress'] = …` is written; the
    plain bracket too, a name by the end of the operator's options alone — the witness of its classification,
    which the column reading's fallback (`_BRACKETED`) does not hide (XR-DET1d7, M9495, M9498)."""
    query = f"AzureActivity | mv-expand kind=array{bracket} = pack_array('') | project CallerIpAddress"
    assert names_in_brackets(query) and address_rewritten(query)


@pytest.mark.parametrize("query, rule", [
    ("AzureActivity | extend A = Properties[h'appid'] | project _ResourceId, A", "M9496"),
    ("AzureActivity | extend A = parse_json(Claims)[H'appid'] | project _ResourceId, A", "M9496"),
    ("AzureActivity | extend A = Properties['app' 'id'] | project _ResourceId, A", "M9496"),
    ("AzureActivity | extend A = Properties[@'appid'] | project _ResourceId, A", "M9497"),
    ("AzureActivity | mv-expand kind=array['_ResourceId'] = pack_array('x') | project _ResourceId", "M9498"),
    ("AzureActivity | mv-expand with_itemindex = i ['_ResourceId'] = pack_array('x') | project _ResourceId", ""),
    ("AzureActivity | parse kind=regex flags=U['_ResourceId'] with * 'x' | project _ResourceId", "M9498"),
])
def test_a_bracket_prefixed_joined_or_after_an_option_is_a_name_wherever_it_stands(query, rule):
    """Seventh round, stricter: a bracket prefixed (`h`, `H`, `@`) or of several strings is a name even glued to an
    expression — an index of a dynamic is never written so in the rules read —, and a plain one glued to the end of
    an operator's options names its column: not told (M9496, M9497, M9498)."""
    assert names_in_brackets(query) and carried_columns(query) is None, rule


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
    "entra-identity-write-dir-tenant": ("identity", "AuditLogs", set()),   # IR1d
}


@pytest.mark.parametrize("rules, expected", [(_shipped, SHIPPED), (_bench, BENCH_RULES)], ids=["shipped", "bench"])
def test_the_shipped_and_bench_rules_are_read_as_before(rules, expected):
    """The 20 shipped rules and the bench's 6: the same plane, table and keys as on the third round's head
    (1e486200), no address rewritten, no name in brackets — only the storage table by its address."""
    got = {r.name: (det.plane(r), det.source_table(r), set(det.route_keys(r))) for r in rules()}
    assert got == expected
    for rule in rules():
        assert not address_rewritten(rule.query) and not names_in_brackets(rule.query), rule.name
        assert det.by_storage(rule) is (rule.name == "data-exfiltration-blob"), rule.name


@pytest.mark.parametrize("query", [
    "AzureActivity | extend ['Caller' 'IpAddress'] = 'x' | project _ResourceId, CallerIpAddress",
    "AzureActivity | extend [h'CallerIpAddress'] = 'x' | project _ResourceId, CallerIpAddress",
    "AzureActivity | extend [@'CallerIpAddress'] = 'x' | project _ResourceId, CallerIpAddress",
])
def test_a_name_in_brackets_is_read_as_its_strings_joined(query):
    """A name prefixed (`h`, `@`) or in several strings is the name KQL reads — its strings joined: the address it
    writes is written (M9490)."""
    assert names_in_brackets(query) and address_rewritten(query)


# ── 7. a shipped text by its notation, and the bench's copy before its GUID (Opus r5, sixth round) ────

GUID = "00000000-0000-4000-8000-000000000001"


@pytest.mark.parametrize("a, b", [
    ('print x = "\\n"', 'print x = @"\\n"'),
    ("print x = 'a'", 'print x = "a"'),
    ("print x = 'a'", "print x = ~~~a~~~"),
    ('print x = @"a"', "print x = @'a'"),
])
def test_two_notations_of_one_string_are_two_texts(a, b):
    """The fingerprint keeps each literal as written: one string in two notations — an escape read or not — is two
    texts (M9491)."""
    assert mask(a)[0] == mask(b)[0] and fingerprint(a) != fingerprint(b)


def test_comments_and_blanks_leave_the_fingerprint():
    assert fingerprint('print x = "a" // one\n') == fingerprint('print   x =\n  "a"')


def test_a_shipped_fill_with_a_literal_written_otherwise_is_no_shipped_fill():
    """`@"Success"` for `"Success"` in the shipped NSG rule: another text, its way by address not told (M9491)."""
    rule = _shipped_rule("nsg-change-outside-glorfindel")
    changed = replace(rule, query=rule.query.replace('"Success"', '@"Success"', 1))
    assert changed.query != rule.query and fingerprint(changed.query) not in SHIPPED_ADDRESS_FILLS
    assert address_rewritten(changed.query)
    assert _by_address(changed)[:2] == ("unknown", det.UNKNOWN)


def _loaded(environ: dict, client_layer: Path = BENCH) -> DetectionRule:
    from glorfindel.detection_rules import load_config, shipped_rules_path
    rule = next(r for r in load_config(shipped_rules_path(), client_layer=client_layer, environ=environ).rules
                if r.name == "nsg-change-outside-glorfindel")
    # No workspace in the test's config: the one the measure's rules poll, as `_shipped` gives it.
    return replace(rule, workspace_id=WS, monitoring_backend_name="law-main", auto_apply=True, resource_id="",
                   enabled=True)


def _bench_copy() -> dict:
    """The bench's copy of the shipped NSG rule, as the bench's file writes it."""
    data = yaml.safe_load(BENCH.read_text(encoding="utf-8"))
    return next(r for r in data["rules"] if r["name"] == "nsg-change-outside-glorfindel")


def _layer(tmp_path: Path, *entries: dict) -> Path:
    path = tmp_path / "client_rules.yaml"
    path.write_text(yaml.safe_dump({"rules": list(entries)}, sort_keys=False), encoding="utf-8")
    return path


def test_the_bench_copy_with_its_guid_stays_a_way_by_address():
    """The bench's copy as the watch loads it, the canary's GUID put in by CAN2: the measure reads the text as the
    bench wrote it — the shipped fill — and B is reached by its address: off, never unknown (M9492, M9493)."""
    rule = _loaded({"EREGION_RULE_CANARY_APPID": GUID})
    assert GUID in rule.query and "${" not in rule.query and fingerprint(rule.query) not in SHIPPED_ADDRESS_FILLS
    assert "${EREGION_RULE_CANARY_APPID}" in rule.query_as_written
    assert fingerprint(rule.query_as_written) in SHIPPED_ADDRESS_FILLS
    assert _by_address(rule)[:2] == ("yes", det.OFF)


def test_the_bench_copy_without_its_guid_is_the_shipped_rule():
    """No GUID: CAN2 sets the copy aside, the shipped rule runs, as written — nothing before it to read."""
    rule = _loaded({})
    assert rule.query_as_written == "" and fingerprint(rule.query) in SHIPPED_ADDRESS_FILLS
    assert _by_address(rule)[:2] == ("yes", det.OFF)


def test_a_bench_copy_changed_is_read_by_its_own_text(tmp_path):
    """XR-DET1d6: a copy of the bench's file, `Callers == 1` changed in it, loaded by `load_config` with a GUID: the
    change is in the query run and in the text before the GUID, which is no shipped fill — B unknown, never off."""
    entry = _bench_copy()
    assert entry["query"].count("Callers == 1") == 1
    changed = {**entry, "query": entry["query"].replace("Callers == 1", "Callers >= 1")}
    rule = _loaded({"EREGION_RULE_CANARY_APPID": GUID}, _layer(tmp_path, changed))
    assert "Callers >= 1" in rule.query and "Callers == 1" not in rule.query and GUID in rule.query
    assert "Callers >= 1" in rule.query_as_written and "${EREGION_RULE_CANARY_APPID}" in rule.query_as_written
    assert fingerprint(rule.query_as_written) not in SHIPPED_ADDRESS_FILLS and address_rewritten(rule.query_as_written)
    assert _by_address(rule)[:2] == ("unknown", det.UNKNOWN)


def test_the_text_before_the_guids_is_the_merged_entry_s_only(tmp_path):
    """XR-DET1d6: two entries of one name in the client's layer — the first takes the GUID by `env_guids`, the last,
    which wins, writes it in its query without `env_guids`: their queries run the same, yet the last gets no text
    before the GUIDs — never the first entry's (M9494)."""
    first = _bench_copy()
    last = {k: v for k, v in first.items() if k != "env_guids"}
    last["query"] = first["query"].replace("${EREGION_RULE_CANARY_APPID}", GUID)
    rule = _loaded({"EREGION_RULE_CANARY_APPID": GUID}, _layer(tmp_path, first, last))
    assert rule.query == last["query"] and rule.layer == "client"
    assert rule.query_as_written == ""
    # The other way round, the last entry the one that took the GUID: its own text.
    rule = _loaded({"EREGION_RULE_CANARY_APPID": GUID}, _layer(tmp_path, last, first))
    assert rule.query == last["query"] and rule.query_as_written == first["query"]


def test_the_text_before_the_guids_is_only_the_entry_that_took_them():
    """The text before the GUIDs only for the very entry the GUIDs went into: never another entry of that name,
    its query the same or not, nor a rule of another name (M9494)."""
    from glorfindel.detection_rules import _as_written
    took = {"name": "r", "query": "with the GUID"}
    written = {"r": ("as written", took)}
    assert _as_written(written, took) == "as written"
    assert _as_written(written, {"name": "r", "query": "with the GUID"}) == ""
    assert _as_written(written, {"name": "r", "query": "another"}) == ""
    assert _as_written(written, {"name": "s", "query": "with the GUID"}) == ""
