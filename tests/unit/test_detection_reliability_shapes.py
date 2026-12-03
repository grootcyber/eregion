"""DET1d, second round (#1561): the forms of a query the measure reads as the watch routes them, and the VM the
discovery holds twice (glorfindel/detection_reliability.py, eregion_core/rule_routing.py; docs/design/
detection-fiable.md, §1, §3, §6).

The Opus review and Codex's cross review of the first round found, each first reproduced on its head (3848fab2):
a key in brackets dropped or renamed still read as carried (off and « reliable », code 0); a storage line read by
its id, which names the account; a routing key written and read as Azure's; a VM discovered twice counted off,
and its second name lost to `--vm`; a join, a heterogeneous union, `project ['…']`, `arg_max` read `none` (blind)
where the watch routes. A form the measure reads is read as the watch routes it; one it cannot read is unknown,
never off, never `none`.

No Azure, no model: synthetic lines handed to the rule poller's `_targets` and `_route`, fake readers, a clock in
the test's hand.
"""
from __future__ import annotations

import pytest

from eregion_core.rule_routing import carried_columns
from glorfindel import detection_reliability as det
from tests.unit.test_detection_reliability import IP_A, VM_A, VM_B, _asset, _cell, _live, _measure, _owners, \
    _shipped, _status, _vm
from tests.unit.test_detection_reliability_coverage import (IP_B, STORAGE, _activity_count, _b, _blob_two_keys,
                                                            _routed_by_the_poller, _rule, _stopped)


def _blind_not_off(r, name="vm-example-02") -> None:
    assert _vm(r, name)["verdict"] == det.BLIND and r["counts"]["off"] == 0
    assert r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND


# ── 1. a key in brackets, dropped or renamed (Codex, blocking) ──────────────────────────────────

@pytest.mark.parametrize("tail, line", [
    ("| project-away ['_ResourceId']", {"OperationNameValue": "MICROSOFT.COMPUTE/VIRTUALMACHINES/WRITE"}),
    ('| project-away ["_ResourceId"]', {"OperationNameValue": "MICROSOFT.COMPUTE/VIRTUALMACHINES/WRITE"}),
    ("| project-rename SavedId = ['_ResourceId']",
     {"SavedId": VM_B, "OperationNameValue": "MICROSOFT.COMPUTE/VIRTUALMACHINES/WRITE"}),
])
def test_a_key_in_brackets_dropped_or_renamed_is_not_told_and_the_stopped_vm_is_never_off(tail, line, tmp_path):
    """`['_ResourceId']` is the column `_ResourceId`: dropped or renamed, its lines name no VM — the rule poller
    files the line unattributed. A name in brackets is not told (DET1d, fourth round: KQL may decode it): B
    deallocated, unknown, never off; the measure never reliable."""
    rule = _activity_count(query="AzureActivity | project _ResourceId, OperationNameValue " + tail)
    assets = [_asset(), _b()]
    assert _routed_by_the_poller([rule], assets, line, tmp_path) == {rule.name: ["unattributed"]}
    assert carried_columns(rule.query) is None
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped())
    assert _cell(r, rule.name, "vm-example-02")["attribution"] == "unknown"
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and r["counts"]["off"] == 0
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


# ── 2. a storage line names the account: by its address only (Opus 1) ─────────────────────────────

def test_a_storage_rule_with_two_keys_never_routes_by_the_vm_s_id(tmp_path):
    """B held by its id, its address absent from the map: the rule poller routes none of the rule's lines to B (the
    line's `_ResourceId` is the storage account's). B stopped: blind, never off — and its address mapped: off
    (M9463)."""
    rule = _blob_two_keys()
    assets = [_asset(), _b()]
    line = {"_ResourceId": STORAGE, "CallerIpAddress": f"{IP_B}:52114"}
    from glorfindel.discovery import AssetRegistry
    from glorfindel.detection_rules import RulePoller
    for owners, routed in (({IP_A: VM_A.lower()}, ["unattributed"]), ({IP_A: VM_A.lower(), IP_B: VM_B.lower()},
                                                                       [VM_B.lower()])):
        registry = AssetRegistry(tmp_path / "assets.json")
        registry.update(assets)
        p = RulePoller([rule], lambda sig: None, dry_run=True, ip_owners=lambda o=owners: o)
        p._registry = registry
        assert sorted(p._route(rule, [line], p._targets(rule))) == routed
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped())
    c = _cell(r, rule.name, "vm-example-02")
    assert c["routed"] == "no" and any("storage account" in w for w in c["why"])
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND and r["counts"]["off"] == 0
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped(),
                 owners=_owners({IP_A: VM_A.lower(), IP_B: VM_B.lower()}))
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "yes"
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF


# ── 3. a routing key written (Opus 3) ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("query", [
    "AzureActivity | extend _ResourceId = 'not a vm' | project _ResourceId",
    "AzureActivity | project _ResourceId = OperationNameValue, CallerIpAddress",
    "AzureActivity | extend ResourceId = Caller | project ResourceId",
    "AzureActivity | extend ['_ResourceId'] = 'not a vm' | project _ResourceId",
])
def test_a_resource_key_written_is_not_told_never_carried(query):
    """A `_ResourceId` or `ResourceId` the query writes is not the one Azure wrote: not told, the stopped VM
    unknown, never off (M9464)."""
    assert carried_columns(query) is None
    rule = _activity_count(query=query)
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped())
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "unknown"
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and r["counts"]["off"] == 0


def test_the_caller_address_written_as_the_shipped_rules_write_it_is_carried():
    """The one write admitted: the caller's address, as the shipped control rules write it."""
    assert carried_columns("AzureActivity | extend CallerIpAddress = tostring(split(CallerIpAddress, ':')[0])") \
        == frozenset({"_ResourceId", "ResourceId", "CallerIpAddress"})


# ── 4. a VM discovered twice is never off (Codex) ────────────────────────────────────────────────

def _twice(first_slash: bool, second_name="vm-example-02"):
    a, b = _b(VM_B + "/"), _b(VM_B, name=second_name)
    return [_asset(), a, b] if first_slash else [_asset(), b, a]


@pytest.mark.parametrize("first_slash", [True, False])
def test_a_stopped_vm_discovered_twice_is_unknown_never_off(first_slash):
    """SSH polling, B deallocated and held twice (`id/` and `id`, one backend), in either order: its scope not
    told, unknown — never counted off; B alone asked, the measure unknown (code 3), never `nothing` (M9465)."""
    ssh = _rule("ssh-brute-force")
    assets = _twice(first_slash)
    r = _measure([ssh], assets=assets, status=_status([ssh]), power=_stopped(), live=_live(vms=(VM_A,)))
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.UNKNOWN and r["counts"]["off"] == 0
    assert any("discovery entries" in w for w in vm["why"]) and not any("off, said apart" in w for w in vm["why"])
    r = _measure([ssh], assets=assets, status=_status([ssh]), power=_stopped(), live=_live(vms=(VM_A,)),
                 names=["vm-example-02"])
    assert [v["name"] for v in r["vms"]] == ["vm-example-02"] and r["counts"]["off"] == 0
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def test_a_stopped_vm_discovered_twice_that_no_entry_covers_stays_blind():
    """`id/` on the rule's backend, `id` on another: no entry routed — blind, as before."""
    ssh = _rule("ssh-brute-force")
    assets = [_asset(), _b(VM_B + "/"), _b(VM_B, backend="law-other")]
    r = _measure([ssh], assets=assets, status=_status([ssh]), power=_stopped(), live=_live(vms=(VM_A,)))
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND and r["counts"]["off"] == 0


# ── 5. `--vm` by each of a VM's names (Codex) ────────────────────────────────────────────────────

@pytest.mark.parametrize("first_slash", [True, False])
@pytest.mark.parametrize("asked", ["vm-old", "vm-example-02"])
def test_vm_asked_by_either_of_its_discovery_names_is_found(first_slash, asked):
    """B held as `vm-example-02` and `vm-old`, in either order: asked by either name, one VM, with all its entries,
    none missing (M9466)."""
    vms, _, missing = det.targeted(_twice(first_slash, second_name="vm-old"), [_rule("ssh-brute-force")], [asked])
    assert missing == [] and len(vms) == 1 and det.vm_id_of(vms[0]["resource_id"]) == VM_B.lower()
    assert {vms[0]["name"], *(a["name"] for a in vms[0]["aliases"])} == {"vm-example-02", "vm-old"}
    ssh = _rule("ssh-brute-force")
    r = _measure([ssh], assets=_twice(first_slash, second_name="vm-old"), status=_status([ssh]), power=_stopped(),
                 names=[asked])
    assert r["missing"] == [] and r["counts"]["vms"] == 1 and r["vms"][0]["verdict"] == det.UNKNOWN
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


# ── 6. forms read as the watch routes them, or not told — never `none` where a line is routed ─────

@pytest.mark.parametrize("query, columns", [
    ("AzureActivity | project ['_ResourceId']", None),
    ('AzureActivity | project ["_ResourceId"], OperationNameValue', None),
    ("AzureActivity | summarize arg_max(_ResourceId, TimeGenerated)", {"_ResourceId"}),
    ("AzureActivity | summarize arg_min(_ResourceId, TimeGenerated) by OperationNameValue", {"_ResourceId"}),
    ("AzureActivity | project OperationNameValue | join kind=inner (AzureActivity | project OperationNameValue, "
     "_ResourceId) on OperationNameValue | project _ResourceId", None),
    ("let WithId = AzureActivity | project _ResourceId; let WithoutId = AzureActivity | project OperationNameValue;"
     " union WithId, WithoutId", None),
    ("AzureActivity | join kind=inner (AzureActivity | project OperationNameValue) on OperationNameValue",
     {"_ResourceId", "ResourceId", "CallerIpAddress"}),
    ("AzureActivity | project _ResourceId | join kind=leftsemi (AzureActivity) on _ResourceId", {"_ResourceId"}),
    ("let A = AzureActivity | project _ResourceId; let B = AzureActivity | project _ResourceId; union A, B",
     {"_ResourceId"}),
    ("AzureActivity | project OperationNameValue | join kind=inner (AzureActivity | summarize n = count() by "
     "OperationNameValue) on OperationNameValue", set()),
    ("let H = AzureActivity | summarize n = count() by OperationNameValue; AzureActivity "
     "| summarize m = count() by OperationNameValue | join kind=inner H on OperationNameValue", set()),
    ("AzureActivity | project OperationNameValue | join kind=fullouter (AzureActivity | project OperationNameValue)"
     " on OperationNameValue", None),
    ("AzureActivity | project OperationNameValue | join kind=inner (AzureActivity | evaluate bag_unpack(Properties))"
     " on OperationNameValue", None),
    ("AzureActivity | extend CallerIpAddress = 5 | union AzureActivity", None),
])
def test_the_forms_of_a_control_query_are_read_or_not_told(query, columns):
    """What it can determine — the column `arg_max` maximizes, a join that adds no key, a union whose
    operands carry the same — read; a join whose right side may bring a key, a union whose operands differ, a name
    in brackets (DET1d, fourth round): not told (None), never the empty set."""
    got = carried_columns(query)
    assert (None if got is None else set(got)) == columns


@pytest.mark.parametrize("query", [
    "AzureActivity | project ['_ResourceId']",
    "AzureActivity | summarize arg_max(_ResourceId, TimeGenerated)",
    "AzureActivity | project OperationNameValue | join kind=inner (AzureActivity | project OperationNameValue, "
    "_ResourceId) on OperationNameValue | project _ResourceId",
    "let WithId = AzureActivity | project _ResourceId; let WithoutId = AzureActivity | project OperationNameValue;"
    " union WithId, WithoutId",
])
def test_a_control_line_the_watch_routes_to_the_vm_is_never_said_to_name_none(query, tmp_path):
    """The rule poller routes the line `{_ResourceId: B}` to B: the measure never says its lines name no VM —
    routed, or not told."""
    rule = _activity_count(query=query)
    assets = [_asset(), _b(beat=60)]
    assert _routed_by_the_poller([rule], assets, {"_ResourceId": VM_B}, tmp_path) == {rule.name: [VM_B.lower()]}
    r = _measure([rule], assets=assets, status=_status([rule]), live=_live(vms=(VM_A, VM_B)))
    c = _cell(r, rule.name, "vm-example-02")
    assert c["attribution"] != "none" and c["routed"] in ("yes", "unknown")
    assert _vm(r, "vm-example-02")["verdict"] != det.BLIND


def test_the_shipped_rules_not_of_the_data_plane_are_read_as_before():
    """The shipped control rules write the caller's address and keep Azure's id: both keys; the tenant's name no
    VM (a join whose right side, read, carries no key): the empty set — as on the first round's head."""
    control = [r for r in _shipped() if det.plane(r) == "control"]
    tenant = [r for r in _shipped() if det.plane(r) == "identity"]
    assert control and tenant
    for rule in control:
        assert det.route_keys(rule) == frozenset({"_ResourceId", "CallerIpAddress"}), rule.name
    for rule in tenant:
        assert det.route_keys(rule) == frozenset(), rule.name
