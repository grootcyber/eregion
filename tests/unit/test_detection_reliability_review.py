"""DET1b (#1537): the measure of reliable detection, against the cases the cross review found it could say
`reliable` wrongly (glorfindel/detection_reliability.py; docs/design/detection-fiable.md, §6).

Each finding first reproduced on origin/main's code, then held here — never `reliable` where the measure does
not know: a discovery read partly (M9306, M9307), a VM asked for and absent (M9306), a workspace's freshness lent
to another (M9308), a VM excluded from every rule and read stopped (M9309), a target written with a trailing
« / » (M9310, M9311), a rule by address whose address no map routes (M9312, M9313), a rule replaced under its
name (M9314), a power read that does not answer (M9315). The eighth, the Heartbeat absent, does not reproduce:
held here as it is.

No Azure, no model: the shipped rules bound to a fake workspace, the watch's files where the conftest redirects
them, fake readers, a clock in the test's hand.
"""
from __future__ import annotations

import json
import threading

import pytest
from click.testing import CliRunner

from glorfindel import detection_reliability as det
from glorfindel.config import ExceptionConfig, GlorfindelConfig
from glorfindel.detection_rules import DetectionRule, RowAttribution, RulePoller, proven_keys, ran_fingerprint
from glorfindel.discovery import AssetRegistry, DiscoveredAsset, read_strict
from tests.unit.test_detection_reliability import (IP_A, NOW, SHIPPED, VM_A, VM_B, WS, _asset, _at, _cell,
                                                   _freshness, _live, _measure, _owners, _power, _shipped, _status,
                                                   _vm, _Workspace, watch_files)  # noqa: F401 — the fixture

WS_B = "11111111-1111-1111-1111-111111111111"


class _Lines:
    """What `print_report` writes, kept."""

    def __init__(self):
        self.lines: list[str] = []

    def print(self, text=""):
        self.lines.append(str(text))

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def _text(report) -> str:
    from glorfindel.detection_reliability_cli import print_report
    out = _Lines()
    print_report(report, console=out)
    return out.text


# ── 1. the discovery read partly ──────────────────────────────────────────────────────────────

def _entries(*extra) -> list[dict]:
    return [{"name": "vm-example-01", "resource_id": VM_A, "monitoring_backend": "law-main", "last_seen": _at(60)},
            *extra]


def test_a_discovery_read_partly_is_said_and_never_measures_reliable(tmp_path):
    """The watch's own read stops at a bad entry and says nothing (AssetRegistry._load, unchanged): the VMs
    before it, alone. The measure reads the file whole (read_strict): a bad entry said, the measure unknown at
    best (M9306, M9307)."""
    f = tmp_path / "discovered_assets.json"
    f.write_text(json.dumps(_entries({"name": "vm-example-02", "unknown_key": 1})))
    assert len(AssetRegistry(f).all()) == 1                       # the watch's read: a part, silently
    assets, error = read_strict(f)
    assert [a.name for a in assets] == ["vm-example-01"] and error == "1 of 2 entries unreadable"
    r = _measure(assets=assets, discovery_error=error)
    assert _vm(r)["verdict"] == det.RELIABLE                      # the VM read is measured as it is…
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN      # …the scope is not known
    assert "discovery not read whole" in r["scope_unknown"][0] and "Detection UNKNOWN" in _text(r)
    # A field of another type, a file of another form, unreadable, absent: each said.
    f.write_text(json.dumps(_entries({"name": 2, "resource_id": VM_B, "monitoring_backend": "law-main",
                                      "last_seen": _at(60)})))
    assert read_strict(f)[1] == "1 of 2 entries unreadable"
    f.write_text(json.dumps({"vm": "x"}))
    assert read_strict(f) == ([], "not a list of assets")
    f.write_text("[{")
    assert read_strict(f) == ([], "unreadable (JSONDecodeError)")
    assert read_strict(tmp_path / "none.json")[1].startswith("absent")
    f.write_text(json.dumps(_entries()))
    assert read_strict(f)[1] == ""
    # A blind VM keeps the measure blind: the scope only ever lowers `reliable`.
    r = _measure(assets=assets, discovery_error=error, live=_live(vms=()))
    assert r["verdict"] == det.BLIND


@pytest.mark.usefixtures("watch_files")
def test_the_command_reads_the_discovery_whole(monkeypatch):
    from glorfindel import detectors, discovery
    from glorfindel import detection_reliability_cli as dcli
    from glorfindel.cli import cli
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    ws = _Workspace({"Perf": [{"ResourceKey": VM_A.lower(), "LastIngest": now}],
                     "Syslog": [{"ResourceKey": VM_A.lower(), "LastIngest": now}]})
    monkeypatch.setattr(detectors, "detector_for", lambda source, **kw: ws)
    monkeypatch.setattr(dcli, "_azure_readers", lambda: (lambda rid: "running", lambda: {IP_A: VM_A}))
    path = discovery._CACHE_FILE
    path.write_text(json.dumps(json.loads(path.read_text()) + [{"name": "vm-example-02"}]))
    res = CliRunner().invoke(cli, ["rules", "reliability", "--rules", str(SHIPPED), "--live", "--json"])
    report = json.loads(res.output)
    assert report["verdict"] == det.UNKNOWN and res.exit_code == det.EXIT_UNKNOWN, res.output
    assert report["discovery_error"] == "1 of 2 entries unreadable"


# ── 2. a VM asked for and absent ──────────────────────────────────────────────────────────────

def test_a_vm_asked_for_and_absent_makes_the_measure_unknown_at_best():
    """The verdict, the text and the exit code agree: never `reliable` with a VM asked for missing (M9306)."""
    r = _measure(names=["vm-example-01", "vm-example-02"])
    assert r["missing"] == ["vm-example-02"] and _vm(r)["verdict"] == det.RELIABLE
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN
    text = _text(r)
    assert "no targeted VM named vm-example-02" in text and "Detection UNKNOWN" in text
    assert "RELIABLE —" not in text
    # Every VM asked for absent: nothing measured, exit 1.
    r = _measure(names=["vm-example-02"])
    assert (r["verdict"], det.exit_code(r)) == (det.NOTHING, det.EXIT_BLIND)


# ── 3. the freshness of a workspace, per workspace ────────────────────────────────────────────

def _on(rules, name, ws):
    for r in rules:
        if r.name == name:
            r.workspace_id = ws
    return rules


def test_a_workspace_s_freshness_is_never_lent_to_another():
    """LOGF1 per (workspace, table): a rule of workspace B, B never read, is unknown — never A's fresh date; B
    silent while A is fresh, blind; A failing never makes B unknown (M9308)."""
    rules = _on(_shipped(), "nsg-change-outside-glorfindel", WS_B)
    c = _cell(_measure(rules, status=_status(rules)), "nsg-change-outside-glorfindel")
    assert (c["fed"], c["state"]) == ("unknown", det.UNKNOWN) and "in its workspace" in c["why"][0]
    both = _freshness()
    both["reads"].update(_freshness(ws=WS_B, AzureActivity={"last": _at(40 * 3600), "error": None})["reads"])
    c = _cell(_measure(rules, status=_status(rules), freshness=both), "nsg-change-outside-glorfindel")
    assert (c["fed"], c["state"]) == ("silent", det.BLIND)
    a_failed = _freshness(AzureActivity={"last": None, "error": "HTTP 403"})
    a_failed["reads"].update(_freshness(ws=WS_B)["reads"])
    c = _cell(_measure(rules, status=_status(rules), freshness=a_failed), "nsg-change-outside-glorfindel")
    assert c["state"] == det.WATCHED
    # A raw read of another form, a date without a zone: unknown, never fresh.
    odd = _freshness(AzureActivity={"last": "2026-12-02T11:00:00", "error": None})
    assert _cell(_measure(freshness=odd), "nsg-change-outside-glorfindel")["state"] == det.UNKNOWN
    assert _cell(_measure(freshness={"tables": {}}), "nsg-change-outside-glorfindel")["fed"] == "unknown"


# ── 4. choice 5 before choice 3 ───────────────────────────────────────────────────────────────

def test_a_vm_excluded_from_every_rule_and_read_stopped_is_blind():
    """No rule watches it, and its power reads stopped: blind (choice 5), its power said beside — never off,
    never left out of the verdict (M9309). Excluded from one rule only, it is off as before (choice 3)."""
    every = GlorfindelConfig(exceptions=[ExceptionConfig(asset_pattern="vm-example-02", exclude_all=True,
                                                         reason="a test")])
    two = [_asset(), _asset("vm-example-02", VM_B, beat=7200)]
    power = {**_power(vms=(VM_A,)), **_power("stopped", vms=(VM_B,))}
    r = _measure(assets=two, cfg=every, power=power)
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.BLIND and vm["why"][0] == "no rule watches it"
    assert "power state stopped" in vm["why"][1]
    assert r["verdict"] == det.BLIND and r["counts"]["off"] == 0 and det.exit_code(r) == det.EXIT_BLIND
    one = GlorfindelConfig(exceptions=[ExceptionConfig(asset_pattern="vm-example-02",
                                                       exclude_rules=["ssh-brute-force"])])
    r = _measure(assets=two, cfg=one, power=power)
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF and r["verdict"] == det.RELIABLE


# ── 5. the id written with a trailing « / » ───────────────────────────────────────────────────

def _poller_with(asset_id, tmp_path):
    rule = next(r for r in _shipped() if r.name == "ssh-brute-force")
    registry = AssetRegistry(tmp_path / "assets.json")
    registry.update([DiscoveredAsset(name="vm-example-01", resource_id=asset_id, monitoring_backend="law-main",
                                     last_seen=_at(60))])
    p = RulePoller([rule], lambda sig: None, dry_run=True)
    p._registry = registry
    return p, rule


def test_a_target_with_a_trailing_slash_is_blind_as_the_rule_poller_routes_it(tmp_path):
    """The same line — Syslog of the VM, by its id as Azure writes it: the rule poller holds the VM by the id the
    discovery wrote; written with a « / », it routes the line to none, and the measure says the VM blind, never
    reliable (M9310). Without the « / », both route it."""
    line = {"_ResourceId": VM_A, "SyslogMessage": "a line"}
    for asset_id, routed, verdict in ((VM_A + "/", False, det.BLIND), (VM_A, True, det.RELIABLE)):
        p, rule = _poller_with(asset_id, tmp_path)
        targets = p._targets(rule)
        _, target = RowAttribution(targets, keys=proven_keys(rule.query)).attribute(line)
        assert (target is not None) == routed
        assert bool(p._route(rule, [line], targets)) == routed
        r = _measure(assets=[_asset(rid=asset_id)], live=_live(vms=(line["_ResourceId"],)))
        assert _cell(r, "ssh-brute-force")["fed"] == "fresh"         # the line arrived, for the VM
        assert _cell(r, "ssh-brute-force")["routed"] == ("yes" if routed else "no")
        assert _vm(r)["verdict"] == verdict
    assert "trailing « / »" in " ".join(_cell(_measure(assets=[_asset(rid=VM_A + "/")]), "ssh-brute-force")["why"])


def test_a_rule_written_for_a_vm_routes_by_its_own_id():
    """A rule written for one VM: the poller holds the VM by the rule's id, never the discovery's."""
    own = DetectionRule(name="own", source="azure_monitor", workspace_id=WS, ttp="T0000", resource_id=VM_B + "/",
                        query="Syslog | where TimeGenerated > ago(10m) | project _ResourceId, SyslogMessage",
                        asset_name="vm-example-02", monitoring_backend_name="law-main")
    rules = _shipped() + [own]
    r = _measure(rules, status=_status(rules), live=_live(vms=(VM_A, VM_B)))
    assert _cell(r, "own", "vm-example-02")["routed"] == "no" and _vm(r, "vm-example-02")["verdict"] == det.BLIND


def test_the_instance_view_is_read_by_the_vm_s_own_id():
    """`_parse_vm_resource_id` takes the last segment: after a « / », empty. The power read takes the VM's own
    id, its case kept (M9311)."""
    asked: list = []
    out = det.read_power([{"resource_id": VM_A + "/"}, {"resource_id": VM_B + "/extensions/x"}],
                         lambda rid: asked.append(rid) or "running")
    assert asked == [VM_A, VM_B] and out[VM_A.lower()]["state"] == "running"
    assert det.own_id(VM_A.upper() + "//") == VM_A.upper() and det.vm_id_of(VM_A + "/") == VM_A.lower()


# ── 6. a rule by address ──────────────────────────────────────────────────────────────────────

def test_a_rule_by_address_needs_an_address_the_poller_s_map_routes_to_the_vm():
    """The exfiltration rule names its VM by the caller's address (L21): an address two VMs hold is left out of
    the map, an appliance's names none. No address of the map routes to the VM: blind (M9312). The map not
    read, or unreadable: unknown (M9313). Read as the rule poller reads it (`RowAttribution`)."""
    rule = "data-exfiltration-blob"
    assert _cell(_measure(), rule)["routed"] == "yes"
    for owners in ({}, {IP_A: "appliance:" + VM_A.lower()}, {"10.0.0.5": VM_B.lower()}):
        r = _measure(owners=_owners(owners))
        c = _cell(r, rule)
        assert (c["routed"], c["state"]) == ("no", det.BLIND) and "private address" in c["why"][0]
        assert r["verdict"] == det.BLIND
    for owners, said in ((None, "not read"), (_owners(error="HTTP 403 — Forbidden"), "unreadable (HTTP 403"),
                         ({"owners": None, "error": None}, "unreadable (not a map")):
        c = _cell(_measure(owners=owners), rule)
        assert (c["routed"], c["state"]) == ("unknown", det.UNKNOWN) and said in c["why"][0]
    # « ip:port », as StorageBlobLogs writes it, is read by the same reading.
    rule_obj = next(r for r in _shipped() if r.name == rule)
    att = RowAttribution([(VM_A, "vm-example-01")], owners=lambda: {IP_A: VM_A.lower()},
                         keys=proven_keys(rule_obj.query))
    assert att.attribute({"CallerIpAddress": IP_A + ":52114"})[1] is not None


def test_the_address_map_read_says_a_failure():
    hang = threading.Event()
    assert det.read_owners(lambda: {IP_A: VM_A}) == {"owners": {IP_A: VM_A.lower()}, "error": None}
    assert "no response" in det.read_owners(lambda: hang.wait(5), 0.2)["error"]
    hang.set()
    assert det.read_owners(lambda: (_ for _ in ()).throw(PermissionError("denied")))["owners"] is None
    assert det.read_owners(lambda: None)["error"] == "not a map of addresses"


# ── 7. the rule replaced under its name ───────────────────────────────────────────────────────

def test_a_rule_s_state_is_the_state_of_the_query_and_workspace_that_ran():
    """The watch writes, with each rule's state, the fingerprint of its workspace and query (`ran`): a rule
    replaced under the same name, or bound to another workspace, is unknown until its own pass — never the
    old one's `ok` (M9314)."""
    old = _shipped()
    status = _status(old)
    new = _shipped()
    for r in new:
        if r.name == "ssh-brute-force":
            r.query += "\n| where 1 == 0"
    c = _cell(_measure(new, status=status), "ssh-brute-force")
    assert (c["working"], c["state"]) == (det.UNMATCHED, det.UNKNOWN) and "replaced under its name" in c["why"][0]
    moved = _on(_shipped(), "ssh-brute-force", WS_B)
    assert _cell(_measure(moved, status=status), "ssh-brute-force")["working"] == det.UNMATCHED
    before = {k: {kk: vv for kk, vv in v.items() if kk != "ran"} for k, v in status.items()}   # a watch before
    assert _cell(_measure(old, status=before), "ssh-brute-force")["state"] == det.UNKNOWN
    # The watch stopped: stalled, blind, whatever ran.
    late = _status(new, ago=3600)
    assert _cell(_measure(new, status=late), "ssh-brute-force")["state"] == det.BLIND


class _Det:
    def __init__(self, error=None):
        self.error = error

    def run_query(self, query, timespan=None):
        if self.error:
            raise self.error
        return []


def test_the_watch_writes_what_ran_with_each_rule_s_state():
    rule = next(r for r in _shipped() if r.name == "ssh-brute-force")
    for detector in (_Det(), _Det(RuntimeError("HTTP 400"))):
        p = RulePoller([rule], lambda sig: None, dry_run=True)
        p._detector = lambda r, d=detector: d
        p.poll_once(rule)
        assert p._status[rule.name]["ran"] == ran_fingerprint(rule)
    p._say_error(rule, "poll failed: boom")
    assert p._status[rule.name]["ran"] == ran_fingerprint(rule)
    other = DetectionRule(**{**rule.__dict__, "workspace_id": WS_B})
    assert ran_fingerprint(other) != ran_fingerprint(rule)


# ── 8. the Heartbeat absent: not reproduced ───────────────────────────────────────────────────

def test_a_vm_without_heartbeat_is_judged_by_its_own_lines():
    """A VM named by a rule only has no Heartbeat (the discovery does not hold it). Its own lines arriving, it is
    not blind: reliable. Its own lines silent: blind; not read: unknown — never reliable. Same for a discovered VM
    whose Heartbeat date is unreadable. No case of a blind VM said reliable: the finding does not reproduce."""
    own = DetectionRule(name="own", source="azure_monitor", workspace_id=WS, ttp="T0000", resource_id=VM_B,
                        query="Syslog | where TimeGenerated > ago(10m) | project _ResourceId, SyslogMessage",
                        asset_name="vm-example-02", monitoring_backend_name="law-main")
    rules = _shipped() + [own]
    verdicts = [_vm(_measure(rules, status=_status(rules), live=live), "vm-example-02")["verdict"]
                for live in (_live(vms=(VM_A, VM_B)), _live(vms=(VM_A,)), None)]
    assert verdicts == [det.RELIABLE, det.BLIND, det.UNKNOWN]
    odd = DiscoveredAsset(name="vm-example-01", resource_id=VM_A, monitoring_backend="law-main", last_seen="")
    assert [_vm(_measure(assets=[odd], live=live))["verdict"] for live in (_live(), _live(vms=()), None)] == \
        [det.RELIABLE, det.BLIND, det.UNKNOWN]


# ── the minors ────────────────────────────────────────────────────────────────────────────────

def test_a_fresh_date_beside_an_error_is_never_fed():
    """A read that answered with an error and a fresh date (a partial answer): unknown (M9219's other side)."""
    live = _live(Syslog={"error": "partial: one shard failed", "last": {VM_A.lower(): _at(30)}})
    c = _cell(_measure(live=live), "ssh-brute-force")
    assert (c["fed"], c["state"]) == ("unknown", det.UNKNOWN)


def test_a_power_read_that_does_not_answer_makes_the_measure_unknown():
    """A VM without Heartbeat whose power read hangs: unknown, the measure too, exit 3 — the timeout carried
    to the verdict as the 403 is (M9315)."""
    hang = threading.Event()
    timed_out = det.read_power([{"resource_id": VM_B}], lambda rid: hang.wait(5), 0.2)
    hang.set()
    r = _measure(assets=[_asset(), _asset("vm-example-02", VM_B, beat=1200)],
                 power={**_power(vms=(VM_A,)), **timed_out})
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.UNKNOWN and "no response" in vm["why"][0] and "no response" in vm["power_error"]
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def test_the_text_says_the_reads_attempted_and_a_power_read_failed():
    """With --live, the reads are attempted, never said done; a power read that failed is shown, even when a
    fresh Heartbeat makes it moot."""
    power = {VM_A.lower(): {"state": None, "error": "HTTP 403 — Forbidden"}}
    r = _measure(power=power)
    assert _vm(r)["verdict"] == det.RELIABLE
    text = _text(r)
    assert "power unreadable (HTTP 403" in text and "reads attempted (--live)" in text
    assert "power state read (--live)" not in text
    assert NOW and "not read (--live reads them)" in _text(_measure(live=None))
