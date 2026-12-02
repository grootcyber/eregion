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


def _status(rules, ago=20.0, **over) -> dict:
    return {r.name: {"last_poll": _at(ago), **over.get(r.name, {})} for r in rules}


def _freshness(ago=120.0, **tables) -> dict:
    base = {t: {"last": _at(ago), "error": None} for t in ("Perf", "Syslog", "StorageBlobLogs", "AzureActivity")}
    return {"read_at": _at(60), "silent_after_hours": 24, "tables": {**base, **tables}}


def _live(ago=300.0, vms=(VM_A,), **tables) -> dict:
    base = {(WS, t): {"error": None, "last": {v.lower(): _at(ago) for v in vms}} for t in ("Perf", "Syslog")}
    base.update({(WS, t): v for t, v in tables.items()})
    return base


def _measure(rules=None, assets=None, live="default", **kw) -> dict:
    rules = _shipped() if rules is None else rules
    return det.measure(rules, assets=[_asset()] if assets is None else assets,
                       status=kw.pop("status", _status(rules)), freshness=kw.pop("freshness", _freshness()),
                       live=_live() if live == "default" else live, now=NOW, **kw)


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
    step = _status(rules, **{"ssh-brute-force": {"last_error": "correlation: TimeoutError: slow"}})
    c = _cell(_measure(rules, status=step), "ssh-brute-force")
    assert (c["working"], c["state"]) == ("degraded", det.WATCHED) and "reading step" in c["why"][0]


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
    assert _vm(r)["verdict"] == det.BLIND and _vm(r)["why"] == ["no rule watches it"]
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
    r = _measure(assets=[_asset(beat=3600)])
    assert _vm(r)["verdict"] == det.OFF and r["verdict"] == det.NOTHING and det.exit_code(r) == 1


def test_an_off_vm_is_said_apart_and_the_others_measured():
    r = _measure(assets=[_asset(), _asset("vm-example-02", VM_B, beat=7200)])
    assert _vm(r, "vm-example-02")["verdict"] == det.OFF and "Heartbeat" in _vm(r, "vm-example-02")["why"][0]
    assert r["verdict"] == det.RELIABLE and r["counts"]["off"] == 1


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
    # A table the budget left out keeps its date: read by it.
    from glorfindel.log_freshness import DEFERRED
    deferred = _freshness(AzureActivity={"last": _at(600), "error": DEFERRED, "deferred": True})
    assert _cell(_measure(freshness=deferred), "nsg-change-outside-glorfindel")["state"] == det.WATCHED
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
    pairs = det.live_pairs(rules, [{"name": "vm-example-01", "resource_id": VM_A, "backend": "law-main"}])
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
def watch_files(monkeypatch):
    """The watch's files, written where the conftest redirects them; the config with one backend."""
    import glorfindel.config as config
    from glorfindel import detection_rules, escalations, log_freshness
    from glorfindel.discovery import AssetRegistry
    gcfg = GlorfindelConfig(monitoring_backends=[MonitoringBackendConfig(name="law-main", type="azure_monitor",
                                                                         workspace_id=WS)])
    monkeypatch.setattr(config, "load_glorfindel_config", lambda *a, **k: gcfg)
    AssetRegistry().update([DiscoveredAsset(name="vm-example-01", resource_id=VM_A, monitoring_backend="law-main",
                                            last_seen=datetime.now(timezone.utc).isoformat())])
    rules = _shipped()
    detection_rules._save_status({r.name: {"last_poll": datetime.now(timezone.utc).isoformat()} for r in rules})
    fresh = _freshness()
    for e in fresh["tables"].values():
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
    res = CliRunner().invoke(cli, ["rules", "reliability", "--rules", str(SHIPPED), "--live", "--json"])
    report = json.loads(res.output)
    assert report["verdict"] == det.RELIABLE and res.exit_code == 0, res.output
    assert len(ws.queries) == 2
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
