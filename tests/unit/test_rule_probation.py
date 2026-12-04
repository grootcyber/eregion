"""LEV4 (#690; docs/design/levee-probation.md §6.2): the heightened watch of a VM in probation lives in the rules
file, never in the prompt.

`assets: [probation]`: the rule runs only on the VMs in probation — none, no query. `probation_query`: its
variant there, the base query on the others. A detection of either carries `context.probation_rule`. A
suspended probation (the VM in quarantine) is not one. The client's layer may declare both (P1). Every
identifier is made up. No Azure, no model.
"""
from __future__ import annotations

from datetime import datetime, timezone

from glorfindel import probation, rule_probation
from glorfindel.detection_rules import DetectionRule, RulePoller, load_config

WS = "00000000-0000-4000-8000-0000000000aa"
NOW = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


def _vm(name):
    return f"/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/{name}"


class _Asset:
    def __init__(self, name):
        self.name, self.resource_id = name, _vm(name)


class _Registry:
    def __init__(self, *names):
        self.assets = [_Asset(n) for n in names]

    def for_backend(self, _name):
        return self.assets

    def all(self):
        return self.assets


class _Det:
    def __init__(self, rows):
        self.rows, self.queries = rows, []

    def run_query(self, query, timespan=None):
        self.queries.append(query)
        return [r for r in self.rows if r.get("_q", "base") == ("probation" if "PROBATION" in query else "base")]


def _rule(**kw):
    base = dict(name="ransomware-disk-write", source="azure_monitor", workspace_id=WS, ttp="T1486",
                resource_id="", interval_s=30.0, auto_apply=True,
                query="Perf | where TimeGenerated > ago(10m) | summarize MaxWrite=max(CounterValue) by Computer, "
                      "_ResourceId")
    base.update(kw)
    return DetectionRule(**base)


def _poll(rule, rows, *names):
    sent = []
    p = RulePoller([rule], sent.append)
    det = _Det(rows)
    p._detector = lambda r: det
    p._registry, p._cfg = _Registry(*names), None
    for variant in rule_probation.variants(rule):
        p.poll_once(variant)
    return sent, det


def _in_probation(name):
    probation.start(_vm(name), verdict={"kind": "probation"}, incident={}, now=NOW)


def _row(name, q="base"):
    return {"Computer": name, "_ResourceId": _vm(name), "MaxWrite": 9e7, "_q": q}


# ── assets: [probation] ────────────────────────────────────────────────────────────────────────

def test_a_probation_rule_runs_no_query_when_no_vm_is_in_probation():
    sent, det = _poll(_rule(probation_only=True), [_row("vm-a")], "vm-a", "vm-b")
    assert det.queries == [] and sent == []


def test_a_probation_rule_runs_only_on_the_vms_in_probation_and_says_so():
    _in_probation("vm-a")
    sent, det = _poll(_rule(probation_only=True), [_row("vm-a"), _row("vm-b")], "vm-a", "vm-b")
    assert len(det.queries) == 1
    assert [s["resource_id"] for s in sent] == [_vm("vm-a")] and sent[0]["context"]["probation_rule"] is True


def test_a_suspended_probation_is_not_one_for_the_rules():
    _in_probation("vm-a")
    probation.suspend(_vm("vm-a"), "reisolated")
    sent, det = _poll(_rule(probation_only=True), [_row("vm-a")], "vm-a")
    assert det.queries == [] and sent == []


# ── probation_query ────────────────────────────────────────────────────────────────────────────

def test_the_variant_runs_on_the_vms_in_probation_the_base_query_on_the_others():
    _in_probation("vm-a")
    rule = _rule(probation_query="Perf | where 'PROBATION' != '' | summarize by Computer, _ResourceId")
    rows = [_row("vm-a", "probation"), _row("vm-b", "probation"), _row("vm-a"), _row("vm-b")]
    sent, det = _poll(rule, rows, "vm-a", "vm-b")
    assert len(det.queries) == 2
    by_vm = {(s["resource_id"], bool(s["context"].get("probation_rule"))) for s in sent}
    assert by_vm == {(_vm("vm-a"), True), (_vm("vm-b"), False)}


def test_without_a_vm_in_probation_only_the_base_query_runs():
    rule = _rule(probation_query="Perf | where 'PROBATION' != ''")
    sent, det = _poll(rule, [_row("vm-a")], "vm-a")
    assert len(det.queries) == 1 and "PROBATION" not in det.queries[0]
    assert len(sent) == 1 and "probation_rule" not in sent[0]["context"]


def test_a_rule_without_probation_fields_runs_as_it_is():
    rule = _rule()
    assert rule_probation.variants(rule) == [rule]


def test_an_unreadable_probation_state_runs_the_variant_on_every_vm_and_keeps_the_base():
    probation.PROBATION_DIR.mkdir(parents=True, exist_ok=True)
    (probation.PROBATION_DIR / "broken.json").write_text("{nope")
    targets = [(_vm("vm-a"), "vm-a")]
    assert rule_probation.scoped(targets, rule_probation.ONLY) == targets
    assert rule_probation.scoped(targets, rule_probation.EXCEPT) == targets


# ── The rules file ─────────────────────────────────────────────────────────────────────────────

BASE = f"""\
monitoring_backends:
  - name: law-main
    type: azure_monitor
    workspace_id: {WS}
rules:
  - name: t1136-001-local-account-creation-linux-v1
    ttp: T1136.001
    assets: [auto]
    query: |
      Syslog | where SyslogMessage has "new user:" | summarize by Computer, _ResourceId
"""


def _load(tmp_path, client: str):
    from glorfindel.config import GlorfindelConfig, MonitoringBackendConfig
    base = tmp_path / "detection_rules.yaml"
    base.write_text(BASE)
    layer = tmp_path / "client.yaml"
    layer.write_text(client)
    cfg = GlorfindelConfig(monitoring_backends=[
        MonitoringBackendConfig(name="law-main", type="azure_monitor", workspace_id=WS)])
    return load_config(base, glorfindel_cfg=cfg, client_layer=layer)


def test_the_clients_layer_declares_both_fields(tmp_path):
    out = _load(tmp_path, """\
rules:
  - name: probation-crontab
    ttp: T1053.003
    assets: [probation]
    query: |
      Syslog | where SyslogMessage has "crontab" | summarize by Computer, _ResourceId
  - name: disk-write
    ttp: T1486
    assets: [auto]
    query: |
      Perf | summarize MaxWrite=max(CounterValue) by Computer, _ResourceId | where MaxWrite > 50000000
    probation_query: |
      Perf | summarize MaxWrite=max(CounterValue) by Computer, _ResourceId | where MaxWrite > 25000000
""")
    rules = {r.name: r for r in out.rules}
    assert rules["probation-crontab"].probation_only and rules["probation-crontab"].auto_apply
    assert "25000000" in rules["disk-write"].probation_query and not rules["disk-write"].probation_only


def test_the_layer_refuses_probation_beside_named_assets(tmp_path):
    out = _load(tmp_path, """\
rules:
  - name: mixed
    ttp: T1053.003
    assets: [probation, vm-a]
    query: |
      Syslog | summarize by Computer, _ResourceId
""")
    assert "mixed" not in {r.name for r in out.rules}
    assert any("stands alone" in n for n in out.notes)


def test_a_variant_on_a_probation_rule_is_ignored_and_said():
    notes = []
    only, query = rule_probation.fields({"name": "x", "assets": ["probation"], "probation_query": "Perf"}, notes,
                                        lambda q: None)
    assert only and query == "" and "ignored" in notes[0]


def test_a_variant_the_routing_refuses_is_dropped_and_said():
    notes = []
    only, query = rule_probation.fields({"name": "x", "probation_query": "Perf"}, notes, lambda q: "no VM column")
    assert not only and query == "" and "refused" in notes[0]
