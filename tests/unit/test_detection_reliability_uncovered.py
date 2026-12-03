"""DET1c (#1556): a VM read stopped that no rule covers is blind, whether it is excluded, not routed or named by
no line (glorfindel/detection_reliability.py, `judge_vm`; docs/design/detection-fiable.md, §1 and §5 choice 5).

The maintainer's decision of 03/12, « aveugle dans les deux cas »: one criterion, « no rule covers it » — each
of its cells set aside (`exceptions[]`), its rule's lines naming no VM (attribution `none`) or the rule poller
routing none of its lines to it (`routed: no`) —, before the leave of the power (choice 5 before choice 3).
Off, said apart, only when at least one rule routes a line to it; its routing not told, never off (M9414–M9416).

No Azure, no model: the shipped rules bound to a fake workspace, fake readers, a clock in the test's hand.
"""
from __future__ import annotations

import pytest

from glorfindel import detection_reliability as det
from glorfindel.config import ExceptionConfig, GlorfindelConfig
from glorfindel.detection_rules import DetectionRule
from tests.unit.test_detection_reliability import (VM_A, VM_B, WS, _asset, _cell, _measure, _owners, _power,
                                                   _shipped, _status, _vm, watch_files)  # noqa: F401 — the fixture

STOPPED = ("stopped", "deallocated")


def _data_plane() -> list[DetectionRule]:
    """The shipped rules a VM sends the lines of (Syslog, Perf by its id; the blob logs by its address); the
    control plane's, by the resource an operation names or the address that made the call, measured apart
    (tests/unit/test_detection_reliability_coverage.py, DET1d)."""
    return [r for r in _shipped() if det.plane(r) == "data"]


def _by_host(name="by-host") -> DetectionRule:
    """A query that keeps neither `_ResourceId` nor the caller's address: its lines name no VM."""
    return DetectionRule(name=name, source="azure_monitor", workspace_id=WS, ttp="T0000", resource_id="",
                         query="Syslog | where TimeGenerated > ago(10m) | summarize n = count() by Computer",
                         auto_apply=True, monitoring_backend_name="law-main")


def _two(rid_b=VM_B):
    """vm-example-01 on and watched; vm-example-02 without Heartbeat for two hours."""
    return [_asset(), _asset("vm-example-02", rid_b, beat=7200)]


def _stopped(state: str) -> dict:
    return {**_power(vms=(VM_A,)), **_power(state, vms=(VM_B,))}


def _measured(rules, state, rid_b=VM_B, **kw):
    r = _measure(rules, assets=_two(rid_b), status=_status(rules, cfg=kw.get("cfg")), power=_stopped(state), **kw)
    return r, _vm(r, "vm-example-02")


def _blind_and_counted(r, vm, state):
    assert vm["verdict"] == det.BLIND and vm["why"][0] == "no rule watches it"
    assert vm["why"][-1] == f"no Heartbeat for 2 h in the discovery; power state {state}"   # its power, said beside
    assert vm["power"] == state
    assert r["counts"]["off"] == 0 and r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND


@pytest.mark.parametrize("state", STOPPED)
def test_a_stopped_vm_its_rules_route_none_of_its_lines_to_is_blind(state):
    """The discovery wrote its id with a trailing « / »: the rule poller routes none of its lines (by id) to it,
    and its private address routes to no VM (by address) — `routed: no` on every cell. Nothing watches it when
    it runs again: blind, its power said beside, never off nor left out of the verdict (M9414)."""
    r, vm = _measured(_data_plane(), state, rid_b=VM_B + "/")
    assert {c["routed"] for c in vm["rules"]} == {"no"}
    _blind_and_counted(r, vm, state)
    assert any("ssh-brute-force: " in w and "trailing slash" in w for w in vm["why"])       # each rule, why
    assert any("data-exfiltration-blob: " in w and "private address" in w for w in vm["why"])


@pytest.mark.parametrize("state", STOPPED)
def test_a_stopped_vm_whose_rules_name_no_vm_is_blind(state):
    """Every rule's lines name no VM (attribution `none`): none is ever routed to it — blind (M9415)."""
    rules = [_by_host(), _by_host("by-host-2")]
    r, vm = _measured(rules, state)
    assert {c["attribution"] for c in vm["rules"]} == {"none"}
    _blind_and_counted(r, vm, state)
    assert any(w.startswith("by-host: its lines name no VM") for w in vm["why"])


@pytest.mark.parametrize("state", STOPPED)
def test_a_stopped_vm_excluded_unrouted_and_unnamed_is_blind(state):
    """One rule set aside for it (`exceptions[]`), one written for it with a trailing « / » (`routed: no`), one
    whose lines name no VM: no rule covers it — one criterion, the excluded case's (M9309, M9414, M9415)."""
    own = DetectionRule(name="own", source="azure_monitor", workspace_id=WS, ttp="T0000", resource_id=VM_B + "/",
                        query="Syslog | where TimeGenerated > ago(10m) | project _ResourceId, SyslogMessage",
                        asset_name="vm-example-02", monitoring_backend_name="law-main")
    ssh = next(r for r in _shipped() if r.name == "ssh-brute-force")
    cfg = GlorfindelConfig(exceptions=[ExceptionConfig(asset_pattern="vm-example-02",
                                                       exclude_rules=["ssh-brute-force"])])
    r, vm = _measured([ssh, own, _by_host()], state, cfg=cfg)
    states = {c["rule"]: (c["state"], c.get("routed"), c.get("attribution")) for c in vm["rules"]}
    assert states == {"ssh-brute-force": (det.SET_ASIDE, None, None), "own": (det.BLIND, "no", "resource"),
                      "by-host": (det.BLIND, "", "none")}
    _blind_and_counted(r, vm, state)
    assert vm["why"][1:4] == ["ssh-brute-force: excluded from this VM (exceptions[])",     # each rule, why
                              f"own: {'; '.join(_cell(r, 'own', 'vm-example-02')['why'])}",
                              "by-host: its lines name no VM: none is ever routed to this one"]


@pytest.mark.parametrize("state", STOPPED)
def test_a_stopped_vm_one_rule_routes_to_is_off_as_before(state):
    """One rule routes its lines to it, the others none: off, said apart (choice 3, unchanged), the measure on
    the VMs that run. Written with a trailing « / », the control plane's rules route none of its lines to it
    either (DET1d): blind, as the rule poller routes them."""
    ssh = next(r for r in _shipped() if r.name == "ssh-brute-force")
    rules = [ssh, _by_host()]
    r, vm = _measured(rules, state)
    assert _cell(r, "ssh-brute-force", "vm-example-02")["routed"] == "yes"
    assert vm["verdict"] == det.OFF and f"power state {state}: off, said apart" in vm["why"][0]
    assert r["counts"]["off"] == 1 and r["verdict"] == det.BLIND               # by-host: vm-example-01 blind too
    r, vm = _measured(_data_plane() + [r_ for r_ in _shipped() if det.plane(r_) == "control"], state,
                      rid_b=VM_B + "/")
    assert {c["routed"] for c in vm["rules"]} == {"no"}
    _blind_and_counted(r, vm, state)


def test_a_stopped_vm_whose_routing_is_not_told_is_never_off():
    """Its only rule by address, the private-address map unreadable: whether a rule routes a line to it is not
    told — unknown, never off, never left out of the verdict (M9416). The map read, its address routed: off."""
    blob = next(r for r in _shipped() if r.name == "data-exfiltration-blob")
    r, vm = _measured([blob], "deallocated", owners=_owners(error="HTTP 403 — Forbidden"))
    assert _cell(r, blob.name, "vm-example-02")["routed"] == "unknown"
    assert vm["verdict"] == det.UNKNOWN and vm["why"][0].endswith("power state deallocated")
    assert "whether a rule routes a line to it and polls is not told" in vm["why"][-1]
    assert _vm(r)["verdict"] == det.UNKNOWN and r["verdict"] == det.UNKNOWN     # the map unreadable for both
    assert r["counts"]["unknown"] == 2 and r["counts"]["off"] == 0 and det.exit_code(r) == det.EXIT_UNKNOWN
    r, vm = _measured([blob], "deallocated", owners=_owners({"10.0.0.4": VM_A.lower(), "10.0.0.5": VM_B.lower()}))
    assert vm["verdict"] == det.OFF and r["verdict"] == det.RELIABLE
    # One rule told to route its lines to it (by id), the other's routing not told: off, said apart (M9423).
    ssh = next(r_ for r_ in _shipped() if r_.name == "ssh-brute-force")
    r, vm = _measured([ssh, blob], "deallocated", owners=_owners(error="HTTP 403 — Forbidden"))
    assert [c["routed"] for c in vm["rules"]] == ["yes", "unknown"]
    assert vm["verdict"] == det.OFF and r["counts"]["off"] == 1


def test_a_running_vm_whose_routing_is_not_told_stays_blind():
    """The same VM, running without Heartbeat (its agent or its DCR stopped): blind, never softened to unknown
    by its routing not told (M9422)."""
    blob = next(r for r in _shipped() if r.name == "data-exfiltration-blob")
    r, vm = _measured([blob], "running", owners=_owners(error="HTTP 403 — Forbidden"))
    assert _cell(r, blob.name, "vm-example-02")["routed"] == "unknown"
    assert vm["verdict"] == det.BLIND and "running, no Heartbeat" in vm["why"][0]
    assert r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND


def test_a_running_vm_no_rule_covers_says_each_rule_s_reason():
    """With its Heartbeat: blind as before, « no rule watches it » first, then each rule's reason."""
    r = _measure([_by_host()], status=_status([_by_host()]))
    assert _vm(r)["verdict"] == det.BLIND and _vm(r)["why"][0] == "no rule watches it"
    assert _vm(r)["why"][1].startswith("by-host: its lines name no VM")
