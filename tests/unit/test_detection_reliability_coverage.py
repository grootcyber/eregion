"""DET1d (#1561): the measure of reliable detection computes whether a rule covers a VM as the rule poller routes
its lines (glorfindel/detection_reliability.py; docs/design/detection-fiable.md, §1, §5 choice 5, §6).

The cross review of DET1c found cells said covering where the watch routes nothing, and the reverse: the control
plane covering any VM by default (a VM discovered `id/`, a rule whose lines name no VM), one VM's two discovery
entries measured on the first only, a data rule with two keys tried by its id only. Each case first reproduced on
origin/main's code, then held here, most of them end to end — a rule the watch admits, a line through the rule
poller's `_route`, then the measure's verdict. And the maintainer's decision of 03/12, « Aveugle, les 4 cas »: a VM
read stopped whose covering rules all poll nothing (`unbound`, `error`, `stalled`, `never`) is blind; their state
not told (`unmatched`), unknown — never off.

No Azure, no model: the shipped rules bound to a fake workspace, a registry in the test's directory, fake readers,
a clock in the test's hand.
"""
from __future__ import annotations

import dataclasses

import pytest

from glorfindel import detection_reliability as det
from glorfindel.config import ExceptionConfig, GlorfindelConfig
from glorfindel.detection_rules import DetectionRule, RulePoller, routing_refusal
from glorfindel.discovery import AssetRegistry, DiscoveredAsset
from tests.unit.test_detection_reliability import (IP_A, VM_A, VM_B, WS, _asset, _at, _cell, _live, _measure,
                                                   _owners, _power, _shipped, _status, _vm)

IP_B = "10.0.0.5"
STORAGE = VM_A.split("/providers/")[0] + "/providers/Microsoft.Storage/storageAccounts/stexample"


def _rule(name: str) -> DetectionRule:
    return next(r for r in _shipped() if r.name == name)


def _control() -> list[DetectionRule]:
    return [r for r in _shipped() if det.plane(r) == "control"]


def _routed_by_the_poller(rules, assets, line, tmp_path, cfg=None) -> dict[str, list[str]]:
    """Rule name → the keys the rule poller routes `line` to (`_targets`, then `_route`), over a registry holding
    `assets` (the watch's discovery)."""
    registry = AssetRegistry(tmp_path / "assets.json")
    registry.update(list(assets))
    out = {}
    for rule in rules:
        p = RulePoller([rule], lambda sig: None, dry_run=True)
        p._registry, p._cfg = registry, cfg
        out[rule.name] = sorted(p._route(rule, [dict(line)], p._targets(rule)))
    return out


def _b(rid=VM_B, beat=7200, name="vm-example-02", backend="law-main") -> DiscoveredAsset:
    return DiscoveredAsset(name=name, resource_id=rid, monitoring_backend=backend, last_seen=_at(beat))


def _stopped(state="deallocated") -> dict:
    return {**_power(vms=(VM_A,)), **_power(state, vms=(VM_B,))}


# ── 1. the control plane covers a VM only when the watch routes a line of it to the VM ───────────

def test_a_control_line_naming_a_vm_discovered_with_a_slash_reaches_none_and_the_vm_is_blind(tmp_path):
    """B discovered under `id/`, stopped: a line of the control plane naming B's id as Azure writes it is dropped by
    the rule poller (a VM it knows, not among the targets it holds). No rule covers B: blind, never off nor the
    measure reliable (M9437)."""
    line = {"_ResourceId": VM_B + "/extensions/CustomScript", "CallerIpAddress": "203.0.113.7"}
    assets = [_asset(), _b(VM_B + "/")]
    assert all(keys == [] for keys in _routed_by_the_poller(_control(), assets, line, tmp_path).values())
    r = _measure(_control(), assets=assets, status=_status(_control()), power=_stopped())
    assert {c["routed"] for c in _vm(r, "vm-example-02")["rules"]} == {"no"}
    assert _vm(r, "vm-example-02")["verdict"] == det.BLIND and r["counts"]["off"] == 0
    assert r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND


def test_a_control_line_naming_a_vm_held_by_its_id_reaches_it_and_the_stopped_vm_is_off(tmp_path):
    """The positive witness: B held by its id as Azure writes it, the same line routed to B — off, said apart, the
    measure on A reliable."""
    line = {"_ResourceId": VM_B + "/extensions/CustomScript", "CallerIpAddress": "203.0.113.7"}
    assets = [_asset(), _b()]
    assert set(map(tuple, _routed_by_the_poller(_control(), assets, line, tmp_path).values())) == {(VM_B.lower(),)}
    r = _measure(_control(), assets=assets, status=_status(_control()), power=_stopped())
    assert {c["routed"] for c in _vm(r, "vm-example-02")["rules"]} == {"yes"}
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF and r["verdict"] == det.RELIABLE


def _activity_count(name="activity-count", query=None) -> DetectionRule:
    return DetectionRule(name=name, source="azure_activity", workspace_id=WS, ttp="T0000", resource_id="",
                         query=query or "AzureActivity | where TimeGenerated > ago(10m) "
                                        "| summarize n = count() by OperationNameValue",
                         auto_apply=True, monitoring_backend_name="law-main")


def test_a_control_rule_whose_lines_name_no_vm_covers_none_end_to_end(tmp_path):
    """A rule the watch admits (`routing_refusal` says nothing on the control plane) whose lines keep no resource
    nor address: the rule poller files each line unattributed, on no VM. B stopped: blind, never off (M9436); the
    same reason as a data rule naming no VM (M9415, held by its unit test)."""
    rule = _activity_count()
    assert routing_refusal(rule.source, rule.query) == ""
    line = {"OperationNameValue": "MICROSOFT.COMPUTE/VIRTUALMACHINES/WRITE", "n": 3}
    assert _routed_by_the_poller([rule], [_asset(), _b()], line, tmp_path) == {rule.name: ["unattributed"]}
    r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped())
    assert _cell(r, rule.name, "vm-example-02")["attribution"] == "none"
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.BLIND and vm["why"][0] == "no rule watches it" and r["counts"]["off"] == 0


def test_a_control_rule_whose_text_does_not_tell_its_columns_is_unknown_never_off():
    """A control query whose text the reading does not follow (`evaluate`, a key written after a `summarize`):
    whether its lines name a VM is not told — the cell unknown, B stopped unknown, never off; A unknown, never
    reliable (M9436)."""
    for query in ("AzureActivity | where TimeGenerated > ago(10m) | evaluate bag_unpack(Properties)",
                  "AzureActivity | summarize n = count() by OperationNameValue | extend _ResourceId = 'x'"):
        rule = _activity_count(query=query)
        r = _measure([rule], assets=[_asset(), _b()], status=_status([rule]), power=_stopped())
        c = _cell(r, rule.name, "vm-example-02")
        assert (c["attribution"], c["routed"]) == ("unknown", "unknown")
        assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and r["counts"]["off"] == 0
        assert _vm(r)["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def test_the_shipped_control_rules_carry_both_keys():
    """The shipped control rules keep `_ResourceId` and `CallerIpAddress`: read by the resource first."""
    for rule in _control():
        assert det.route_keys(rule) == frozenset({"_ResourceId", "CallerIpAddress"}), rule.name
        assert det.attribution(rule) == "resource"


@pytest.mark.parametrize("query, columns", [
    ("AzureActivity", {"_ResourceId", "ResourceId", "CallerIpAddress"}),
    ("AzureActivity | where Level == 'Error' | project Caller, ResourceId", {"ResourceId"}),
    ("AzureActivity | summarize n = count() by OperationNameValue", set()),
    ("AzureActivity | summarize n = count() by _ResourceId, CallerIpAddress", {"_ResourceId", "CallerIpAddress"}),
    ("AzureActivity | evaluate bag_unpack(Properties)", None),
    ("AzureActivity | summarize n = count() by OperationNameValue | extend _ResourceId = 'x'", None),
    ("AzureActivity | count", None),
])
def test_the_columns_a_control_query_carries_are_read_from_its_text(query, columns):
    """What a control query's lines can carry of the routing columns (`rule_routing.carried_columns`): its table's,
    as its stages keep them; a stage the reading does not follow, or a key written where the table's is gone, not
    told (None) — never a VM's id by default."""
    from eregion_core.rule_routing import carried_columns
    got = carried_columns(query)
    assert (None if got is None else set(got)) == columns


# ── 2. one VM, two discovery entries ──────────────────────────────────────────────────────────

def test_one_vm_discovered_twice_is_measured_on_each_entry(tmp_path):
    """B discovered under `id/` then under `id`, both on the backend of the only rule: the rule poller holds both
    and routes B's line to `id` — B is not blind; two entries, the scope not told: unknown (M9438)."""
    ssh = _rule("ssh-brute-force")
    assets = [_asset(), _b(VM_B + "/", beat=60), _b(VM_B, beat=60)]
    assert _routed_by_the_poller([ssh], assets, {"_ResourceId": VM_B}, tmp_path) == {ssh.name: [VM_B.lower()]}
    r = _measure([ssh], assets=assets, status=_status([ssh]), live=_live(vms=(VM_A, VM_B)))
    assert _cell(r, ssh.name, "vm-example-02")["routed"] == "yes"
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.UNKNOWN and "2 discovery entries" in vm["why"][0]
    assert vm["aliases"] == [{"name": "vm-example-02", "resource_id": VM_B, "backend": "law-main"}]


def test_one_vm_discovered_twice_its_routed_entry_on_another_backend_is_blind(tmp_path):
    """`id/` on the rule's backend, `id` on another no rule reads: the rule poller holds `id/` alone and routes
    none of B's lines — blind, in either order."""
    ssh = _rule("ssh-brute-force")
    for entries in ([_b(VM_B + "/", beat=60), _b(VM_B, beat=60, backend="law-other")],
                    [_b(VM_B, beat=60, backend="law-other"), _b(VM_B + "/", beat=60)]):
        assets = [_asset(), *entries]
        assert _routed_by_the_poller([ssh], assets, {"_ResourceId": VM_B}, tmp_path) == {ssh.name: []}
        r = _measure([ssh], assets=assets, status=_status([ssh]), live=_live(vms=(VM_A, VM_B)))
        assert _vm(r, "vm-example-02")["verdict"] == det.BLIND, entries


def test_one_vm_discovered_twice_each_entry_keeps_its_own_exceptions(tmp_path):
    """Two entries under two names, each excluded or not by its own: the entry `id/` (`vm-old`) excluded, the rule
    poller holds `id` and routes B's line to it — not blind, unknown (two entries); the entry `id` excluded, it
    holds `id/` alone and routes none — blind."""
    ssh = _rule("ssh-brute-force")
    assets = [_asset(), _b(VM_B + "/", beat=60, name="vm-old"), _b(VM_B, beat=60)]
    for excluded, routed, verdict in (("vm-old", [VM_B.lower()], det.UNKNOWN), ("vm-example-02", [], det.BLIND)):
        cfg = GlorfindelConfig(exceptions=[ExceptionConfig(asset_pattern=excluded, exclude_rules=[ssh.name])])
        assert _routed_by_the_poller([ssh], assets, {"_ResourceId": VM_B}, tmp_path, cfg) == {ssh.name: routed}
        r = _measure([ssh], assets=assets, status=_status([ssh], cfg=cfg), live=_live(vms=(VM_A, VM_B)), cfg=cfg)
        b = next(v for v in r["vms"] if det.vm_id_of(v["resource_id"]) == VM_B.lower())
        assert b["verdict"] == verdict, excluded


# ── 3. a data rule with two keys ──────────────────────────────────────────────────────────────

def _blob_two_keys() -> DetectionRule:
    return DetectionRule(name="blob-two-keys", source="azure_monitor", workspace_id=WS, ttp="T1041",
                         resource_id="", auto_apply=True, monitoring_backend_name="law-main",
                         query="StorageBlobLogs | where TimeGenerated > ago(10m) "
                               "| project TimeGenerated, _ResourceId, CallerIpAddress, OperationName")


def test_a_data_rule_with_two_keys_routes_by_address_when_its_id_does_not(tmp_path):
    """`_ResourceId` and `CallerIpAddress` kept: a storage line names the account, not a VM — the rule poller
    routes it by the address that made the call, through the map it reads. B held as `id/`, its address mapped to
    it: routed, never `no` (M9439). The map unreadable: unknown, never `no`; read and routing to none: `no`."""
    rule = _blob_two_keys()
    assert det.route_keys(rule) == frozenset({"_ResourceId", "CallerIpAddress"})
    held = (VM_B + "/").lower()
    owners = {IP_A: VM_A.lower(), IP_B: held}
    line = {"_ResourceId": STORAGE, "CallerIpAddress": f"{IP_B}:52114"}
    registry = AssetRegistry(tmp_path / "assets.json")
    registry.update([_asset(), _b(VM_B + "/")])
    p = RulePoller([rule], lambda sig: None, dry_run=True, ip_owners=lambda: owners)
    p._registry = registry
    assert sorted(p._route(rule, [line], p._targets(rule))) == [held]
    assets = [_asset(), _b(VM_B + "/")]
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped(), owners=_owners(owners))
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "yes"
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped(),
                 owners=_owners(error="HTTP 403 — Forbidden"))
    assert _cell(r, rule.name, "vm-example-02")["routed"] == "unknown"
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN
    r = _measure([rule], assets=assets, status=_status([rule]), power=_stopped())
    c = _cell(r, rule.name, "vm-example-02")
    assert c["routed"] == "no" and any("storage account" in w for w in c["why"])
    assert any("private address" in w for w in c["why"]) and _vm(r, "vm-example-02")["verdict"] == det.BLIND


def test_the_address_map_is_read_for_every_rule_that_routes_by_address():
    """`--live` reads the map for a rule whose lines may route by address — a rule by address alone, a data rule
    with two keys, the control plane's —, never for a rule by id alone."""
    vms, _, _ = det.targeted([_asset()], _shipped())
    assert not det.needs_owners([_rule("ssh-brute-force")], vms)
    for rule in (_rule("data-exfiltration-blob"), _blob_two_keys(), _control()[0]):
        assert det.needs_owners([rule], vms), rule.name
    assert not det.needs_owners([_control()[0]], [])


# ── 7. a VM read stopped whose covering rules poll nothing (the decision of 03/12) ───────────────

def _ssh_in(state: str):
    """ssh-brute-force, the only rule, in `state` as the watch's files say it."""
    ssh = _rule("ssh-brute-force")
    if state == "unbound":
        ssh = dataclasses.replace(ssh, workspace_id="")
    status = _status([ssh])
    if state == "error":
        status[ssh.name]["last_error"] = "HTTP 500 — Internal Server Error"
    elif state == "stalled":
        status = _status([ssh], ago=7200)
    elif state == "never":
        status = {}
    elif state == "unmatched":
        status[ssh.name]["ran"] = "another query"
    return ssh, status


@pytest.mark.parametrize("state", ["unbound", "error", "stalled", "never"])
def test_a_stopped_vm_whose_rules_poll_nothing_is_blind(state):
    """« Aveugle, les 4 cas »: the stop excuses the want of the VM's lines, never a rule that does not run — no
    rule watches it when it runs again (M9440)."""
    ssh, status = _ssh_in(state)
    r = _measure([ssh], assets=[_asset(), _b()], status=status, power=_stopped("stopped"))
    assert _cell(r, ssh.name, "vm-example-02")["working"] == state
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.BLIND and vm["why"][0] == "no rule watches it"
    assert vm["why"][-1] == "no Heartbeat for 2 h in the discovery; power state stopped"
    assert r["counts"]["off"] == 0 and det.exit_code(r) == det.EXIT_BLIND


def test_a_stopped_vm_whose_rule_s_state_is_not_told_is_unknown_never_off():
    """Its only rule's state another query's (`unmatched`): whether it polls is not told — unknown, never off
    (M9441)."""
    ssh, status = _ssh_in("unmatched")
    r = _measure([ssh], assets=[_asset(), _b()], status=status, power=_stopped("stopped"))
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.UNKNOWN and "not told" in vm["why"][-1]
    assert r["counts"]["off"] == 0 and det.exit_code(r) == det.EXIT_UNKNOWN


def test_a_stopped_vm_one_rule_polls_for_is_off_the_other_failing():
    """One rule polling (`ok`), the other's query failing (`error`): a rule covers it — off, said apart."""
    ssh, sudo = _rule("ssh-brute-force"), _rule("sudo-privilege-escalation")
    status = _status([ssh, sudo])
    status[sudo.name]["last_error"] = "HTTP 500 — Internal Server Error"
    r = _measure([ssh, sudo], assets=[_asset(), _b()], status=status, power=_stopped("stopped"))
    assert [c["working"] for c in _vm(r, "vm-example-02")["rules"]] == ["ok", "error"]
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF and r["counts"]["off"] == 1
