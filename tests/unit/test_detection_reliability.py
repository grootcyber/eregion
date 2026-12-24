"""DET1 (#1518): reliable detection on the targeted VMs, defined and measured (glorfindel/detection_reliability.py,
`glorfindel rules reliability`).

No Azure, no model: the shipped rules bound to a fake workspace, the watch's files written where the
conftest redirects them (its discovery, its rules' state, its freshness, its cards), a fake Log Analytics
reader for `--live`, a clock in the test's hand.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from glorfindel import detection_reliability as det
from glorfindel.config import ExceptionConfig, GlorfindelConfig, MonitoringBackendConfig
from glorfindel.detection_rules import DetectionRule
from glorfindel.discovery import DiscoveredAsset

SHIPPED = Path(det.__file__).resolve().parent / "rules" / "azure" / "detection_rules.yaml"
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc).timestamp()
WS = "00000000-0000-0000-0000-000000000000"
SUB = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-example"
VM_A = f"{SUB}/providers/Microsoft.Compute/virtualMachines/vm-example-01"
VM_B = f"{SUB}/providers/Microsoft.Compute/virtualMachines/vm-example-02"
NSG = f"{SUB}/providers/Microsoft.Network/networkSecurityGroups/nsg-example"


def _at(seconds_ago: float) -> str:
    return datetime.fromtimestamp(NOW - seconds_ago, timezone.utc).isoformat()


def _shipped() -> list[DetectionRule]:
    data = yaml.safe_load(SHIPPED.read_text(encoding="utf-8"))
    return [DetectionRule(name=r["name"], source=r.get("source") or "azure_monitor", workspace_id=WS,
                          query=r["query"], ttp=r.get("ttp", ""), resource_id="", auto_apply=True,
                          interval_s=float(r.get("interval_s", 30)), monitoring_backend_name="law-main")
            for r in data["rules"] if r.get("enabled", True)]


def _asset(name="vm-example-01", rid=VM_A, beat=60.0, kind="vm") -> DiscoveredAsset:
    return DiscoveredAsset(name=name, resource_id=rid, monitoring_backend="law-main", last_seen=_at(beat),
                           kind=kind)


def _status(rules, ago=20.0, cfg=None, **over) -> dict:
    """The watch's `rule_status.json`: each rule polled `ago` seconds ago, by the query, workspace and targeting
    loaded here, over `cfg`'s exceptions (`ran`, DET1b)."""
    from glorfindel.detection_rules import ran_fingerprint
    return {r.name: {"last_poll": _at(ago), "ran": ran_fingerprint(r, cfg), **over.get(r.name, {})}
            for r in rules}


def _freshness(ago=120.0, ws=WS, **tables) -> dict:
    """The watch's `log_freshness.json`: its raw reads per (workspace, table), as LOGF1 writes them."""
    base = {t: {"last": _at(ago), "error": None} for t in ("Perf", "Syslog", "StorageBlobLogs", "AzureActivity")}
    reads = {f"{ws}|{t}": {"workspace": ws, "table": t, "read_at": _at(60), **e}
             for t, e in {**base, **tables}.items()}
    return {"read_at": _at(60), "silent_after_hours": 24, "tables": {**base, **tables}, "reads": reads}


IP_A = "10.0.0.4"


def _owners(owners=None, error=None) -> dict:
    """The private-address map the rule poller reads, as `read_owners` gives it: VM_A's address its own."""
    return {"owners": {IP_A: VM_A.lower()} if owners is None and error is None else owners, "error": error}


def _live(ago=300.0, vms=(VM_A,), **tables) -> dict:
    base = {(WS, t): {"error": None, "last": {v.lower(): _at(ago) for v in vms}} for t in ("Perf", "Syslog")}
    base.update({(WS, t): v for t, v in tables.items()})
    return base


def _power(state="running", vms=(VM_A, VM_B)) -> dict:
    return {v.lower(): {"state": state, "error": None} for v in vms}


def _measure(rules=None, assets=None, live="default", power="default", owners="default", **kw) -> dict:
    rules = _shipped() if rules is None else rules
    if power == "default":
        power = None if live is None else _power()
    if owners == "default":
        owners = None if live is None else _owners()
    return det.measure(rules, assets=[_asset()] if assets is None else assets,
                       status=kw.pop("status", _status(rules, cfg=kw.get("cfg"))),
                       freshness=kw.pop("freshness", _freshness()),
                       live=_live() if live == "default" else live, power=power, owners=owners, now=NOW, **kw)


def _vm(report, name="vm-example-01") -> dict:
    return next(v for v in report["vms"] if v["name"] == name)


def _cell(report, rule, name="vm-example-01") -> dict:
    return next(c for c in _vm(report, name)["rules"] if c["rule"] == rule)


# ── the definition, on the shipped base ───────────────────────────────────────────────────────

def test_the_shipped_rules_are_read_as_their_lines_name_a_vm():
    by = {r.name: (det.table_and_by(r), det.attribution(r)) for r in _shipped()}
    assert by["ssh-brute-force"] == (("Syslog", "vm"), "resource")
    assert by["ransomware-disk-write"] == (("Perf", "vm"), "resource")
    assert by["data-exfiltration-blob"] == (("StorageBlobLogs", "workspace"), "address")   # L21: by address
    assert by["nsg-change-outside-glorfindel"] == (("AzureActivity", "workspace"), "resource")


def test_every_rule_fed_polling_and_naming_its_vm_makes_the_vm_reliable():
    r = _measure()
    assert r["verdict"] == det.RELIABLE and det.exit_code(r) == det.EXIT_OK
    vm = _vm(r)
    assert vm["verdict"] == det.RELIABLE and vm["why"] == []
    assert {c["state"] for c in vm["rules"]} == {det.WATCHED}
    # The identity plane concerns the tenant, no VM: listed apart, never a cell.
    assert "entra-app-consent" in r["tenant_rules"]
    assert not any(c["rule"].startswith("entra-") for c in vm["rules"])


def test_without_live_a_vm_s_own_lines_are_unverified_never_reliable():
    """The watch's freshness is per table: a line from another VM keeps Syslog fresh. Without a read by
    the VM's resource id, the VM's feed is not known — the measure is never `reliable` (M9221)."""
    r = _measure(live=None)
    assert _cell(r, "ssh-brute-force")["fed"] == "unverified"
    assert _cell(r, "ssh-brute-force")["state"] == det.UNKNOWN
    assert _cell(r, "nsg-change-outside-glorfindel")["state"] == det.WATCHED      # the workspace's table
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN


def test_a_per_vm_read_that_failed_is_unknown_never_silent_nor_fresh():
    """A 403 on Syslog says nothing of the VM (M9219)."""
    r = _measure(live=_live(Syslog={"error": "HTTP 403 — Forbidden", "last": {}}))
    c = _cell(r, "ssh-brute-force")
    assert (c["fed"], c["state"]) == ("unknown", det.UNKNOWN)
    assert "403" in c["why"][0]
    assert r["verdict"] == det.UNKNOWN


def test_a_vm_whose_own_lines_stopped_is_blind_past_the_threshold():
    """Its last Syslog line two hours ago, the threshold an hour: blind; with --fresh-hours 3, fed (M9220)."""
    live = _live(Syslog={"error": None, "last": {VM_A.lower(): _at(7200)}})
    r = _measure(live=live)
    c = _cell(r, "ssh-brute-force")
    assert (c["fed"], c["state"]) == ("silent", det.BLIND) and "2 h ago" in c["why"][0]
    assert _vm(r)["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND
    assert _cell(_measure(live=live, fresh_h=3.0), "ssh-brute-force")["state"] == det.WATCHED
    # No line of this VM in the window (another VM's only): silent too.
    other = _live(Syslog={"error": None, "last": {VM_B.lower(): _at(10)}})
    assert _cell(_measure(live=other), "ssh-brute-force")["fed"] == "silent"


def test_a_rule_the_watch_stopped_polling_is_blind():
    """Polled ten minutes ago, every 30 s: stalled (M9222). Four minutes: within the floor of five."""
    rules = _shipped()
    late = _status(rules, **{"ssh-brute-force": {"last_poll": _at(600)}})
    c = _cell(_measure(rules, status=late), "ssh-brute-force")
    assert (c["working"], c["state"]) == ("stalled", det.BLIND)
    ok = _status(rules, **{"ssh-brute-force": {"last_poll": _at(240)}})
    assert _cell(_measure(rules, status=ok), "ssh-brute-force")["working"] == "ok"
    never = {k: v for k, v in _status(rules).items() if k != "ssh-brute-force"}
    assert _cell(_measure(rules, status=never), "ssh-brute-force")["working"] == "never"


def test_a_failed_query_is_blind_a_failed_reading_step_is_not():
    """The query failed: nothing read (M9223). A reading step after it failed: the rows read as they came."""
    rules = _shipped()
    failed = _status(rules, **{"ssh-brute-force": {"last_error": "(BadArgumentError) 400 the query is invalid"}})
    c = _cell(_measure(rules, status=failed), "ssh-brute-force")
    assert (c["working"], c["state"]) == ("error", det.BLIND)
    # ING2: the hours of the signals could not be written, once the signals had left — said, never blind (M10088).
    for fault in ("correlation: TimeoutError: slow", "signal_timing: OSError: [Errno 28] No space left on device"):
        step = _status(rules, **{"ssh-brute-force": {"last_error": fault}})
        c = _cell(_measure(rules, status=step), "ssh-brute-force")
        assert (c["working"], c["state"]) == ("degraded", det.WATCHED) and "reading step" in c["why"][0]
        assert fault in c["why"][0]


def test_an_error_s_ids_are_never_shown():
    rules = _shipped()
    failed = _status(rules, **{"ssh-brute-force": {"last_error": f"workspace {WS} at https://example.invalid/x"}})
    text = json.dumps(_measure(rules, status=failed))
    assert WS not in text.replace(VM_A, "").replace(VM_A.lower(), "") and "example.invalid" not in text


def test_a_rule_whose_lines_name_no_vm_is_blind():
    """A query that keeps neither `_ResourceId` nor the caller's address routes no line to any VM (M9224)."""
    rule = DetectionRule(name="by-host", source="azure_monitor", workspace_id=WS, ttp="T0000", resource_id="",
                         query="Syslog | where TimeGenerated > ago(10m) | summarize n = count() by Computer",
                         auto_apply=True, monitoring_backend_name="law-main")
    r = _measure([rule], status=_status([rule]))
    c = _cell(r, "by-host")
    assert (c["attribution"], c["state"]) == ("none", det.BLIND)
    assert r["verdict"] == det.BLIND


def test_a_vm_no_rule_watches_is_blind():
    """Excluded from every rule (`exceptions[]`): each cell set aside, said — and the VM blind, never
    reliable (M9225). Excluded from one rule only: that cell set aside, the VM measured on the others."""
    every = GlorfindelConfig(exceptions=[ExceptionConfig(asset_pattern="vm-example-01", exclude_all=True,
                                                         reason="a test")])
    r = _measure(cfg=every)
    assert {c["state"] for c in _vm(r)["rules"]} == {det.SET_ASIDE}
    assert _vm(r)["verdict"] == det.BLIND and _vm(r)["why"] == ["no rule watches it"] + [
        f"{c['rule']}: excluded from this VM (exceptions[])" for c in _vm(r)["rules"]]     # each rule, why (DET1c)
    one = GlorfindelConfig(exceptions=[ExceptionConfig(asset_pattern="vm-example-01",
                                                       exclude_rules=["ssh-brute-force"])])
    r = _measure(cfg=one)
    assert _cell(r, "ssh-brute-force")["state"] == det.SET_ASIDE
    assert _vm(r)["verdict"] == det.RELIABLE
    # A VM of another backend: no rule of the watch's backend concerns it.
    stray = DiscoveredAsset(name="vm-example-02", resource_id=VM_B, monitoring_backend="other",
                            last_seen=_at(60))
    assert _vm(_measure(assets=[stray], live=_live(vms=(VM_B,))), "vm-example-02")["verdict"] == det.BLIND


def test_nothing_measured_is_never_reliable():
    """No targeted VM, or every one off: `nothing`, exit 1 (M9226)."""
    r = _measure(assets=[])
    assert (r["verdict"], det.exit_code(r)) == (det.NOTHING, det.EXIT_BLIND)
    r = _measure(assets=[_asset(beat=3600)], power=_power("deallocated"))
    assert _vm(r)["verdict"] == det.OFF and r["verdict"] == det.NOTHING and det.exit_code(r) == 1


def test_an_off_vm_is_said_apart_and_the_others_measured():
    """No Heartbeat, its power state stopped (or deallocated): off, said apart (02/12, « lire l'alimentation »)."""
    power = {**_power(vms=(VM_A,)), **_power("stopped", vms=(VM_B,))}
    r = _measure(assets=[_asset(), _asset("vm-example-02", VM_B, beat=7200)], power=power)
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.OFF and "power state stopped" in vm["why"][0] and vm["power"] == "stopped"
    assert r["verdict"] == det.RELIABLE and r["counts"]["off"] == 1


def test_a_running_vm_without_heartbeat_is_blind():
    """Its agent or its DCR stopped: the VM runs and sends nothing — blind, never off (M9256)."""
    r = _measure(assets=[_asset(), _asset("vm-example-02", VM_B, beat=1200)], power=_power("running"))
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.BLIND and "running, no Heartbeat: its agent or its DCR stopped" in vm["why"][0]
    assert r["verdict"] == det.BLIND and det.exit_code(r) == det.EXIT_BLIND


def test_a_vm_without_heartbeat_and_no_power_read_is_never_off():
    """Without --live: « run with --live to tell », the measure unknown at best (M9255). A power read that
    failed, or a state in between: unknown, never off (M9257)."""
    two = [_asset(), _asset("vm-example-02", VM_B, beat=1200)]
    r = _measure(assets=two, live=None)
    vm = _vm(r, "vm-example-02")
    assert vm["verdict"] == det.UNKNOWN and "run with --live to tell" in vm["why"][0]
    assert "off, or its agent / its DCR stopped" in vm["why"][0] and det.exit_code(r) == det.EXIT_UNKNOWN
    failed = det.read_power([{"resource_id": VM_B}], lambda rid: (_ for _ in ()).throw(PermissionError("403")))
    r = _measure(assets=two, power={**_power(vms=(VM_A,)), **failed})
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN and "unreadable" in _vm(r, "vm-example-02")["why"][0]
    assert r["verdict"] == det.UNKNOWN and det.exit_code(r) == det.EXIT_UNKNOWN
    r = _measure(assets=two, power={**_power(vms=(VM_A,)), **_power("starting", vms=(VM_B,))})
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN
    r = _measure(assets=two, power=_power(vms=(VM_A,)))           # not read for that VM
    assert _vm(r, "vm-example-02")["verdict"] == det.UNKNOWN


def test_the_power_reads_say_a_failure_and_skip_an_arc_machine():
    arc = f"{SUB}/providers/Microsoft.HybridCompute/machines/arc-example-01"
    hang = threading.Event()
    states = {VM_A: "Running", VM_B: hang}

    def reader(rid):
        v = states[rid]
        if isinstance(v, threading.Event):
            v.wait(5)
        return v
    out = det.read_power([{"resource_id": VM_A}, {"resource_id": VM_B}, {"resource_id": arc}], reader, 0.2)
    hang.set()
    assert out[VM_A.lower()] == {"state": "running", "error": None}
    assert out[VM_B.lower()]["state"] is None and "no response" in out[VM_B.lower()]["error"]
    assert arc.lower() not in out
    assert det.read_power([{"resource_id": VM_A}], lambda rid: "")[VM_A.lower()]["state"] is None


def test_an_arc_machine_is_blind_and_says_why():
    """The rule poller routes a line by an Azure VM's id only (SEC-A4): an Arc machine is blind, its lines
    under its own id or not (M9260)."""
    arc = f"{SUB}/providers/Microsoft.HybridCompute/machines/arc-example-01"
    assert det.vm_id_of(arc + "/extensions/x") == arc.lower()
    r = _measure(assets=[_asset("arc-example-01", arc)], live=_live(vms=(arc,)))
    vm = _vm(r, "arc-example-01")
    assert vm["verdict"] == det.BLIND and "Arc machine" in vm["why"][0]


def test_a_vm_without_a_resource_id_is_blind():
    r = _measure(assets=[_asset(rid="")])
    assert _vm(r)["verdict"] == det.BLIND and "resource id" in _vm(r)["why"][0]


def test_a_rule_without_a_workspace_is_blind():
    rules = _shipped()
    for rule in rules:
        if rule.name == "ssh-brute-force":
            rule.enabled, rule.workspace_id = False, ""
    c = _cell(_measure(rules), "ssh-brute-force")
    assert (c["working"], c["state"]) == ("unbound", det.BLIND)


def test_a_table_the_vm_does_not_send_is_read_in_the_watch_s_freshness():
    silent = _freshness(AzureActivity={"last": _at(30 * 3600), "error": None})
    c = _cell(_measure(freshness=silent), "nsg-change-outside-glorfindel")
    assert (c["fed"], c["state"]) == ("silent", det.BLIND)
    failed = _freshness(AzureActivity={"last": None, "error": "HTTP 403"})
    assert _cell(_measure(freshness=failed), "nsg-change-outside-glorfindel")["state"] == det.UNKNOWN
    # A table the budget left out keeps its last read (LogFreshness._read): read by it. Left out before its
    # first read: unknown.
    from glorfindel.log_freshness import DEFERRED
    deferred = _freshness(AzureActivity={"last": _at(600), "error": None, "deferred_at": _at(30)})
    assert _cell(_measure(freshness=deferred), "nsg-change-outside-glorfindel")["state"] == det.WATCHED
    unread = _freshness(AzureActivity={"last": None, "error": DEFERRED, "deferred_at": _at(30)})
    assert _cell(_measure(freshness=unread), "nsg-change-outside-glorfindel")["state"] == det.UNKNOWN
    assert _cell(_measure(freshness=None), "nsg-change-outside-glorfindel")["fed"] == "unknown"


def test_last_fired_and_last_proof_come_from_the_cards():
    """A card outside an exercise is a firing; inside one (B2), a proof — on the VM it names, or one its
    target covers (an NSG, AL1c). A card without a time zone is never placed."""
    cards = [
        {"id": "1", "rule_name": "ssh-brute-force", "resource_id": VM_A, "source": "real",
         "last_seen": _at(3600), "escalation_type": "recommendation", "signal_id": "rule-x"},
        {"id": "2", "rule_name": "ssh-brute-force", "resource_id": VM_A, "source": "exercise",
         "last_seen": _at(5 * 86400), "escalation_type": "recommendation"},
        {"id": "3", "rule_name": "ssh-brute-force", "resource_id": VM_A, "source": "exercise",
         "last_seen": "2026-12-02T11:00:00", "escalation_type": "recommendation"},     # no zone: never placed
        {"id": "4", "rule_name": "nsg-change-outside-glorfindel", "resource_id": NSG, "source": "exercise",
         "target": {"kind": "nsg", "id": NSG, "vms": [VM_A]}, "last_seen": _at(40 * 86400)},
    ]
    r = _measure(cards=cards)
    ssh = _cell(r, "ssh-brute-force")
    assert ssh["fired"] == _at(3600) and ssh["proof"] == _at(5 * 86400) and ssh["proof_age_days"] == 5.0
    nsg = _cell(r, "nsg-change-outside-glorfindel")
    assert nsg["fired"] is None and nsg["proof_age_days"] == 40.0
    assert nsg["state"] == det.WATCHED                     # a stale proof never makes a cell blind
    assert _cell(r, "sudo-privilege-escalation")["proof"] is None


def test_vm_names_narrow_the_measure_and_a_name_matching_none_fails():
    assets = [_asset(), _asset("vm-example-02", VM_B)]
    r = _measure(assets=assets, names=["VM-EXAMPLE-02"], live=_live(vms=(VM_A, VM_B)))
    assert [v["name"] for v in r["vms"]] == ["vm-example-02"]
    r = _measure(assets=assets, names=["vm-unknown"])
    assert r["missing"] == ["vm-unknown"] and det.exit_code(r) == det.EXIT_BLIND


# ── the per-VM read ───────────────────────────────────────────────────────────────────────────

class _Workspace:
    def __init__(self, answer):
        self.answer, self.queries = answer, []

    def run_query(self, query, timespan=None):
        self.queries.append((query, timespan))
        table = query.split("\n", 1)[0]
        value = self.answer.get(table)
        if isinstance(value, BaseException):
            raise value
        if isinstance(value, threading.Event):
            value.wait(5)
            return []
        return value or []


def test_the_live_query_is_fixed_by_the_code():
    q = det.live_query("Syslog")
    assert q.startswith("Syslog\n| where TimeGenerated > ago(24h)")
    assert "by ResourceKey = tolower(_ResourceId)" in q and "max(ingestion_time())" in q
    with pytest.raises(ValueError):
        det.live_query("Syslog | take 1")


def test_live_reads_each_vm_table_once_and_says_a_failure():
    rules = _shipped()
    pairs = det.live_pairs(rules, [{"name": "vm-example-01", "resource_id": VM_A, "backend": "law-main",
                                    "discovered": True}])
    assert sorted(pairs) == [(WS, "Perf"), (WS, "Syslog")]          # never AzureActivity nor storage
    ws = _Workspace({"Syslog": [{"ResourceKey": VM_A.lower() + "/extensions/x", "LastIngest": _at(30)},
                                {"ResourceKey": "", "LastIngest": _at(10)}],
                     "Perf": RuntimeError(f"denied for {WS}")})
    out = det.read_live(pairs, lambda w: ws, NOW, timeout_s=2)
    assert out[(WS, "Syslog")] == {"error": None, "last": {VM_A.lower(): _at(30)}}
    assert out[(WS, "Perf")]["last"] == {} and WS not in out[(WS, "Perf")]["error"]
    assert len(ws.queries) == 2


def test_a_live_read_that_does_not_answer_is_an_error():
    hang = threading.Event()
    out = det.read_live([(WS, "Syslog")], lambda w: _Workspace({"Syslog": hang}), NOW, timeout_s=0.2)
    hang.set()
    assert "no response" in out[(WS, "Syslog")]["error"]


# ── the command, on the watch's files ─────────────────────────────────────────────────────────

@pytest.fixture
def watch_files(tmp_path, monkeypatch):
    """The watch's files, written where the conftest redirects them; the config with one backend. The
    conftest does not redirect `log_freshness.json`, which lies under HOME: HOME this test's own (WCF1,
    #1625) — written in the suite's HOME, shared by every worker, it was read by the console's tests."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    import glorfindel.config as config
    from glorfindel import detection_rules, escalations, log_freshness
    from glorfindel.discovery import AssetRegistry
    gcfg = GlorfindelConfig(monitoring_backends=[MonitoringBackendConfig(name="law-main", type="azure_monitor",
                                                                         workspace_id=WS)])
    monkeypatch.setattr(config, "load_glorfindel_config", lambda *a, **k: gcfg)
    AssetRegistry().update([DiscoveredAsset(name="vm-example-01", resource_id=VM_A, monitoring_backend="law-main",
                                            last_seen=datetime.now(timezone.utc).isoformat())])
    rules = _shipped()
    detection_rules._save_status({r.name: {"last_poll": datetime.now(timezone.utc).isoformat(),
                                           "ran": detection_rules.ran_fingerprint(r)} for r in rules})
    fresh = _freshness()
    for e in (*fresh["tables"].values(), *fresh["reads"].values()):
        e["last"] = datetime.now(timezone.utc).isoformat()
    log_freshness.state_file().parent.mkdir(parents=True, exist_ok=True)
    log_freshness.state_file().write_text(json.dumps(fresh))
    escalations._STORE.parent.mkdir(parents=True, exist_ok=True)
    escalations._STORE.write_text("")
    return gcfg


def test_the_command_measures_the_watch_s_files_read_only(watch_files, monkeypatch):
    from glorfindel import detectors
    from glorfindel.cli import cli
    now = datetime.now(timezone.utc).isoformat()
    ws = _Workspace({"Perf": [{"ResourceKey": VM_A.lower(), "LastIngest": now}],
                     "Syslog": [{"ResourceKey": VM_A.lower(), "LastIngest": now}]})
    monkeypatch.setattr(detectors, "detector_for", lambda source, **kw: ws)
    from glorfindel import detection_reliability_cli as dcli
    asked: list = []
    monkeypatch.setattr(dcli, "_azure_readers", lambda: (lambda rid: asked.append(rid) or "running",
                                                         lambda: asked.append("map") or {"10.0.0.4": VM_A}))
    res = CliRunner().invoke(cli, ["rules", "reliability", "--rules", str(SHIPPED), "--live", "--json"])
    report = json.loads(res.output)
    assert report["verdict"] == det.RELIABLE and res.exit_code == 0, res.output
    assert len(ws.queries) == 2 and asked == [VM_A, "map"] and report["vms"][0]["power"] == "running"
    res = CliRunner().invoke(cli, ["rules", "reliability", "--rules", str(SHIPPED)])
    assert res.exit_code == det.EXIT_UNKNOWN
    assert "Detection UNKNOWN" in res.output and "vm-example-01" in res.output


def test_a_config_the_watch_refuses_measures_nothing(monkeypatch):
    import glorfindel.config as config
    from glorfindel.cli import cli

    def refused(*a, **k):
        raise config.ConfigError("an unknown key")
    monkeypatch.setattr(config, "load_glorfindel_config", refused)
    res = CliRunner().invoke(cli, ["rules", "reliability", "--rules", str(SHIPPED), "--json"])
    assert res.exit_code == 1 and json.loads(res.output)["load_error"].startswith("strict validation")


def test_imladris_detection_runs_the_measure_live_in_the_watch_s_container():
    """Jonathan's gesture (docs/design/detection-fiable.md, §4): the target runs the command read-only in
    the watch's container, with --live, and refuses a VM name that is not one."""
    text = (Path(det.__file__).resolve().parents[1] / "Makefile").read_text(encoding="utf-8")
    recipe = text.split("\nimladris-detection: imladris-known\n", 1)[1].split("\n\n", 1)[0]
    assert "docker exec eregion-watch glorfindel rules reliability --live" in recipe
    assert '*[!A-Za-z0-9._-]*) echo "invalid VM name' in recipe


# ── the rules that concern a VM: as the rule poller routes them (RulePoller._targets) ─────────

def _legacy(backend="") -> DetectionRule:
    return DetectionRule(name="legacy", source="azure_monitor", workspace_id=WS, ttp="T0000", resource_id="",
                         query="Syslog | where TimeGenerated > ago(10m) | project _ResourceId, SyslogMessage",
                         auto_apply=True, monitoring_backend_name=backend)


def test_an_auto_rule_on_no_backend_concerns_no_vm():
    """The inline form an approval wrote before P1: the watch routes it to no discovered VM — never a cell
    watched; said in `unrouted_rules` (M9258). With every other rule excluded, the VM is blind."""
    every = GlorfindelConfig(exceptions=[ExceptionConfig(asset_pattern="vm-example-01", exclude_all=True,
                                                         reason="a test")])
    rules = _shipped() + [_legacy()]
    r = _measure(rules, status=_status(rules), cfg=every)
    assert "legacy" not in {c["rule"] for c in _vm(r)["rules"]} and "legacy" in r["unrouted_rules"]
    assert _vm(r)["verdict"] == det.BLIND and r["verdict"] == det.BLIND
    other = _legacy("law-other")
    assert not det.concerns(other, {"backend": "law-main", "discovered": True, "resource_id": VM_A})


def test_a_vm_named_by_a_rule_only_is_watched_by_that_rule_only():
    """A VM a rule names by its id, the discovery holding none: no `auto` rule routes to it (the registry
    never lists it) — only the rule written for it (M9259)."""
    own = DetectionRule(name="own", source="azure_monitor", workspace_id=WS, ttp="T0000", resource_id=VM_B,
                        query="Syslog | where TimeGenerated > ago(10m) | project _ResourceId, SyslogMessage",
                        asset_name="vm-example-02", monitoring_backend_name="law-main")
    rules = _shipped() + [own]
    r = _measure(rules, status=_status(rules), live=_live(vms=(VM_A, VM_B)))
    vm = _vm(r, "vm-example-02")
    assert [c["rule"] for c in vm["rules"]] == ["own"] and vm["verdict"] == det.RELIABLE
    assert "ssh-brute-force" in {c["rule"] for c in _vm(r)["rules"]}


def test_a_vm_id_written_with_a_trailing_slash_is_still_found():
    r = _measure(assets=[_asset(rid=VM_A + "/")])
    assert _cell(r, "ssh-brute-force")["fed"] == "fresh"


# ── the adapter's read: the power state, in the instance view ────────────────────────────────

def test_the_power_read_refuses_a_vm_of_another_subscription():
    """The read keeps (resource group, name) and runs in the watch's subscription: a VM of another one,
    whose namesake there lies deallocated, would be said off while it runs blind. It is refused, never
    read (the subscription guard, as for verify_isolation) — read_power then makes it unknown."""
    from types import SimpleNamespace

    from glorfindel.actions import AzureConnector, WrongSubscriptionError
    asked: list = []
    c = AzureConnector.__new__(AzureConnector)
    c.dry_run = False
    c._subscription_id = "11111111-1111-1111-1111-111111111111"
    c._ensure_clients = lambda: None
    c._compute = SimpleNamespace(virtual_machines=SimpleNamespace(
        instance_view=lambda rg, name: asked.append((rg, name))))
    with pytest.raises(WrongSubscriptionError):
        c.vm_power(VM_A)
    assert asked == []


def test_the_azure_adapter_reads_the_power_state_in_the_instance_view():
    from types import SimpleNamespace

    from glorfindel.actions import AzureConnector
    from glorfindel.providers.azure.power import power_of
    view = SimpleNamespace(statuses=[SimpleNamespace(code="ProvisioningState/succeeded"),
                                     SimpleNamespace(code="PowerState/deallocated")])
    asked: list = []
    c = AzureConnector.__new__(AzureConnector)
    c.dry_run = False
    c._subscription_id = "00000000-0000-0000-0000-000000000000"
    c._ensure_clients = lambda: None
    c._compute = SimpleNamespace(virtual_machines=SimpleNamespace(
        instance_view=lambda rg, name: asked.append((rg, name)) or view))
    assert c.vm_power(VM_A) == "deallocated" and asked == [("rg-example", "vm-example-01")]
    assert power_of(SimpleNamespace(statuses=[])) == ""
    c.dry_run = True
    assert c.vm_power(VM_A) == ""
