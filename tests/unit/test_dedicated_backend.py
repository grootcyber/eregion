"""TEN3 (#1380): a monitoring backend read only by the rules that name it (`dir_tenant`,
glorfindel/dedicated_backends.py) — its two traps closed, the other rules and readers unchanged, an
unreadable workspace said unreadable. No Azure, no model: detectors faked, `dry_run` where a poller runs."""
from __future__ import annotations

import dataclasses
import re
import textwrap
from pathlib import Path

import pytest
import yaml

from glorfindel import dedicated_backends as dedicated
from glorfindel.config import _parse_config, load_glorfindel_config
from glorfindel.detection_rules import (
    DetectionRule,
    MonitoringBackend,
    RulePoller,
    inert_reason,
    load_config,
)

ROOT = Path(__file__).resolve().parents[2]
SHIPPED = ROOT / "glorfindel" / "rules" / "azure" / "detection_rules.yaml"
WATCH = {"name": "law-watch", "type": "azure_monitor", "workspace_id": "ws-watch"}
DEDICATED = {"name": "dir_tenant", "type": "azure_monitor", "workspace_id": "ws-dedicated"}


def _gcfg(*backends):
    return _parse_config({"monitoring_backends": [dict(b) for b in backends]})


def _rules_file(tmp_path, rules) -> Path:
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump({"rules": rules}, sort_keys=False), encoding="utf-8")
    return path


def _rule(name, **kw):
    return {"name": name, "ttp": "T0000", "assets": ["auto"], "query": kw.pop("query", "AuditLogs | where "
            "TimeGenerated > ago(1h) | project EventId, TimeGenerated"), **kw}


def _load(tmp_path, rules, *backends):
    return load_config(_rules_file(tmp_path, rules), glorfindel_cfg=_gcfg(*backends), client_layer=False)


# ── the config: a reserved name kept apart ──────────────────────────────────────────────────────────

def test_the_config_keeps_a_dedicated_backend_apart_from_the_watchs():
    """Every reader of `monitoring_backends` (discovery, enquiry, health, readiness, proposals, doctor) never
    sees it: it is in `dedicated_backends` alone."""
    cfg = _gcfg(DEDICATED, WATCH)
    assert [b.name for b in cfg.monitoring_backends] == ["law-watch"]
    assert [(b.name, b.workspace_id) for b in cfg.dedicated_backends] == [("dir_tenant", "ws-dedicated")]
    assert [b.at for b in cfg.monitoring_backends] == [1] and cfg.dedicated_backends[0].at == 0


def test_without_it_the_config_reads_as_before():
    cfg = _gcfg(WATCH)
    assert [b.name for b in cfg.monitoring_backends] == ["law-watch"] and cfg.dedicated_backends == []


def test_the_reserved_name_ignores_case_and_blanks():
    assert dedicated.is_dedicated("dir_tenant") and dedicated.is_dedicated(" DIR_Tenant ")
    assert not dedicated.is_dedicated("law-watch") and not dedicated.is_dedicated("") \
        and not dedicated.is_dedicated(None) and not dedicated.is_dedicated("dir_tenant_2")


# ── a rule that names it: its workspace, and it alone ─────────────────────────────────────────────

def test_a_rule_that_names_it_queries_the_dedicated_workspace(tmp_path):
    cfg = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant"),
                           _rule("plain", source="azure_entra")], WATCH, DEDICATED)
    by = {r.name: r for r in cfg.rules}
    assert (by["named"].workspace_id, by["named"].monitoring_backend_name, by["named"].enabled) == \
        ("ws-dedicated", "dir_tenant", True)
    assert (by["plain"].workspace_id, by["plain"].monitoring_backend_name) == ("ws-watch", "law-watch")


def test_the_poller_reads_the_dedicated_workspace_and_no_other(tmp_path, monkeypatch):
    """The poller's detector for the rule is built on the dedicated workspace — the same client as the
    watch's (detector_for), no other credential; each query of the pass goes there."""
    cfg = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant")],
                WATCH, DEDICATED)
    [rule] = cfg.rules
    made = []

    class _Det:
        def __init__(self, **kw):
            made.append(kw.get("workspace_id"))

        def run_query(self, query, timespan=None):
            return []

    monkeypatch.setattr("glorfindel.detection_rules.detector_for", lambda source, **kw: _Det(**kw))
    p = RulePoller([rule], lambda s: None, dry_run=True)
    p.poll_once(rule)
    p.poll_once(rule)
    assert made == ["ws-dedicated"]


# ── trap 1: never a fallback on another workspace ─────────────────────────────────────────────────

def test_a_rule_naming_it_absent_is_disabled_said_and_never_falls_back(tmp_path):
    cfg = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant")], WATCH)
    [r] = cfg.rules
    assert (r.enabled, r.workspace_id) == (False, "")
    assert dedicated.missing_note("named", "dir_tenant") in cfg.notes
    assert "never replaced by another workspace" in dedicated.missing_note("named", "dir_tenant")


def test_a_rule_naming_it_in_another_case_never_falls_back(tmp_path):
    [r] = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="DIR_TENANT")], WATCH).rules
    assert (r.enabled, r.workspace_id) == (False, "")


def test_a_rule_naming_it_absent_is_off_whatever_its_source(tmp_path):
    """Of a source whose type is not Log Analytics' (no workspace check of its own): off all the same."""
    [r] = _load(tmp_path, [_rule("named", source="prometheus", monitoring_backend="dir_tenant",
                                 query="Perf | where TimeGenerated > ago(10m) | project _ResourceId")],
                WATCH).rules
    assert r.enabled is False


def test_a_rule_naming_another_absent_backend_still_falls_back(tmp_path):
    """Case 2 kept for every name but a reserved one (an approved rule naming a renamed backend)."""
    [r] = _load(tmp_path, [_rule("renamed", source="azure_entra", monitoring_backend="law-old")],
                WATCH, DEDICATED).rules
    assert (r.enabled, r.workspace_id, r.monitoring_backend_name) == (True, "ws-watch", "law-watch")


def test_rules_check_says_why_a_rule_on_an_absent_dedicated_backend_does_not_run(tmp_path):
    from glorfindel.rule_check import binding_problem
    [r] = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant")], WATCH).rules
    assert "dedicated backend 'dir_tenant' absent" in binding_problem(r)
    assert "(dedicated_backends)" in binding_problem(r)
    assert "never on another workspace" in binding_problem(r)


# ── trap 2: never an implicit candidate ───────────────────────────────────────────────────────────

def test_it_never_makes_a_rule_that_names_no_backend_ambiguous(tmp_path):
    for order in ((WATCH, DEDICATED), (DEDICATED, WATCH)):
        [r] = _load(tmp_path, [_rule("plain", source="azure_entra")], *order).rules
        assert (r.enabled, r.workspace_id, r.monitoring_backend_name) == (True, "ws-watch", "law-watch")


def test_alone_it_is_never_taken_by_a_rule_that_names_none(tmp_path):
    [r] = _load(tmp_path, [_rule("plain", source="azure_entra")], DEDICATED).rules
    assert (r.enabled, r.workspace_id) == (False, "")


def test_the_shipped_rules_name_no_backend_and_load_the_same_with_it_declared():
    """Measured on the shipped base: no rule names a backend; with `dir_tenant` declared, first or last,
    each loads exactly as without it."""
    raw = yaml.safe_load(SHIPPED.read_text(encoding="utf-8"))
    assert raw["rules"] and not [r["name"] for r in raw["rules"]
                                 if r.get("monitoring_backend") or r.get("monitoring_backends")]

    def shipped(*backends):
        cfg = load_config(SHIPPED, glorfindel_cfg=_gcfg(*backends), client_layer=False)
        return [dataclasses.asdict(r) for r in cfg.rules], cfg.notes

    before = shipped(WATCH)
    assert before[0] and all(r["workspace_id"] == "ws-watch" for r in before[0] if r["enabled"])
    assert shipped(WATCH, DEDICATED) == before and shipped(DEDICATED, WATCH) == before


def test_no_backend_but_a_dedicated_one_is_no_backend_for_the_health():
    rules = [DetectionRule(name="plain", source="azure_monitor", workspace_id="", query="Perf", ttp="",
                           resource_id="", enabled=False)]
    assert inert_reason(rules, [MonitoringBackend(name="dir_tenant", type="azure_monitor",
                                                  workspace_id="ws-dedicated")]) == "no_backend"
    assert inert_reason(rules, [MonitoringBackend(name="law-watch", type="azure_monitor",
                                                  workspace_id="ws-watch")]) == "no_rule_reaches_a_backend"


def test_a_watch_with_the_dedicated_backend_alone_is_inert_said_no_backend(tmp_path):
    """No backend of its own: no discovery, the watch's park unread — inert, though a rule reads the dedicated
    workspace (the banner and the health card say it)."""
    from glorfindel.detection_rules import detection_inert
    cfg = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant")], DEDICATED)
    assert [(r.workspace_id, r.enabled) for r in cfg.rules] == [("ws-dedicated", True)]
    assert detection_inert(cfg.rules) is True
    assert inert_reason(cfg.rules, cfg.backends) == "no_backend"
    both = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant"),
                            _rule("plain", source="azure_entra")], WATCH, DEDICATED)
    assert detection_inert(both.rules) is False and inert_reason(both.rules, both.backends) == ""


def test_a_dedicated_backend_written_in_another_case_is_the_same_backend(tmp_path):
    upper = {**DEDICATED, "name": "DIR_TENANT"}
    [r] = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant")],
                WATCH, upper).rules
    assert (r.enabled, r.workspace_id, r.monitoring_backend_name) == (True, "ws-dedicated", "DIR_TENANT")
    assert dedicated.alike("law-watch", {"law-watch": object()}) is None


def test_a_data_plane_rule_on_it_is_said_to_watch_no_vm(tmp_path):
    cfg = _load(tmp_path, [_rule("data", source="azure_monitor", monitoring_backend="dir_tenant",
                                 query="Perf | where TimeGenerated > ago(10m) | project _ResourceId"),
                           _rule("ident", source="azure_entra", monitoring_backend="dir_tenant")],
                WATCH, DEDICATED)
    assert dedicated.data_plane_note("data", "dir_tenant") in cfg.notes
    assert dedicated.data_plane_note("ident", "dir_tenant") not in cfg.notes


# ── the other readers never read it ───────────────────────────────────────────────────────────────

def test_the_discovery_never_reads_it(monkeypatch):
    from glorfindel import discovery
    seen = []
    monkeypatch.setattr(discovery, "_discover_from_backend", lambda b: seen.append(b.name) or [])
    svc = discovery.DiscoveryService(_gcfg(DEDICATED, WATCH), discovery.AssetRegistry(), dry_run=False)
    svc._discover_all()
    assert seen == ["law-watch"]


def test_the_enquiry_the_proposals_and_the_readiness_take_the_watchs_workspace(monkeypatch):
    """Its fallbacks read `monitoring_backends`: the dedicated one, even first in the file, is never one."""
    from glorfindel import audit, signal_origin
    cfg = _gcfg(DEDICATED, WATCH)
    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", lambda *a, **k: cfg)
    assert signal_origin.config_workspace() == "ws-watch"
    assert signal_origin.config_workspace("ws-dedicated") == ""
    assert signal_origin.configured_workspaces() == frozenset({"ws-watch"})
    assert audit._workspace_id() == "ws-watch"


def test_the_logs_freshness_never_reads_it(tmp_path):
    from glorfindel import log_freshness
    cfg = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant"),
                           _rule("plain", source="azure_entra")], WATCH, DEDICATED)
    assert log_freshness.wanted(cfg.rules) == [("ws-watch", "AuditLogs")]


def test_the_readiness_coverage_never_counts_its_rules(tmp_path):
    from glorfindel.audit import rule_coverage
    cfg = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant"),
                           _rule("plain", source="azure_entra")], WATCH, DEDICATED)
    cov = rule_coverage(cfg.rules, "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/"
                        "virtualMachines/vm-a", {}, {"named": {"last_error": "403"}})
    assert [r["name"] for r in cov] == ["plain"]


def test_an_approved_rule_is_never_bound_to_it(tmp_path, monkeypatch):
    from glorfindel.proposed_rules import rule_from_proposal
    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", lambda *a, **k: _gcfg(WATCH, DEDICATED))
    rules = _rules_file(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant"),
                                   _rule("plain", source="azure_entra")])
    proposal = {"rule_name": "proposed", "ttp": "T0000", "explanation": "x", "resource_id": "/x/vm-a",
                "workspace_id": "", "query": "Perf", "source": "azure_monitor", "interval_s": 60}
    assert rule_from_proposal(proposal, rules)["monitoring_backends"] == ["law-watch"]
    named = rule_from_proposal({**proposal, "workspace_id": "ws-dedicated"}, rules)
    assert named.get("monitoring_backends") != ["dir_tenant"]


def test_the_relaxed_view_keeps_each_backends_place_in_the_file(tmp_path):
    from datetime import datetime, timezone
    from glorfindel import relaxed
    path = tmp_path / "glorfindel-config.yaml"
    path.write_text(textwrap.dedent("""\
        monitoring_backends:
          - name: dir_tenant
            workspace_id: "ws-dedicated"
          - name: law-watch
            workspace_id: "ws-watch"
            discovery: {enabled: false}
        """), encoding="utf-8")
    [cut] = relaxed.compute(datetime(2026, 11, 30, tzinfo=timezone.utc), path)["entries"]
    assert (cut["object"], cut["where"]) == ("law-watch", "monitoring_backends[1].discovery.enabled")


# ── an unreadable workspace said unreadable ───────────────────────────────────────────────────────

class _Failing:
    def run_query(self, query, timespan=None):
        raise RuntimeError("(AuthorizationFailed) access denied")


def _poll_failing(rule) -> str:
    p = RulePoller([rule], lambda s: None, dry_run=True)
    p._detector = lambda r: _Failing()
    assert p.poll_once(rule) == []
    return p.status_snapshot()[0]["last_error"]


def test_an_unreadable_dedicated_workspace_is_said_unreadable(tmp_path):
    [rule] = _load(tmp_path, [_rule("named", source="azure_entra", monitoring_backend="dir_tenant")],
                   WATCH, DEDICATED).rules
    said = _poll_failing(rule)
    assert said.startswith("dedicated workspace 'dir_tenant' unreadable") and "not 'no match'" in said
    assert "AuthorizationFailed" in said


def test_another_rules_error_is_said_as_before(tmp_path):
    [rule] = _load(tmp_path, [_rule("plain", source="azure_entra")], WATCH, DEDICATED).rules
    assert _poll_failing(rule) == "(AuthorizationFailed) access denied"


# ── no real identifier ────────────────────────────────────────────────────────────────────────────

_GUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)


def _section(text: str, start: str) -> str:
    head = text.index(start)
    nxt = text.find("\n## ", head + 1), text.find("\n### ", head + 1)
    ends = [n for n in nxt if n != -1]
    return text[head:min(ends) if ends else len(text)]


def _entries_of(lot: str) -> list[str]:
    """A lot's changelog entries, wherever they are: in its fragment under changes/ before the
    release, in CHANGELOG.md after it — `make release` removes the fragment (REL071, #1408)."""
    sources = sorted((ROOT / "changes").glob("*.md")) + [ROOT / "CHANGELOG.md"]
    entries = []
    for source in sources:
        lines = source.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if line.startswith("- **") and f"({lot}," in line:
                end = next((j for j in range(i + 1, len(lines)) if not lines[j].startswith("  ")), len(lines))
                entries.append("\n".join(lines[i:end]))
    return entries


def test_no_real_identifier_of_the_dedicated_workspace_in_the_repository():
    """The example holds the template only; the lot's doc and changelog entry hold no GUID nor ARM id."""
    example = (ROOT / "glorfindel-config.yaml.example").read_text(encoding="utf-8")
    block = example[example.index("# - name: dir_tenant"):].split("\n\n", 1)[0]
    assert 'workspace_id: "<dir-tenant-workspace-guid>"' in block
    entries = _entries_of("TEN3")
    assert entries, "TEN3's changelog entry, in its fragment or in CHANGELOG.md"
    texts = [block, *entries,
             _section((ROOT / "docs" / "operations.md").read_text(encoding="utf-8"), "### Le workspace dédié"),
             (ROOT / "glorfindel" / "dedicated_backends.py").read_text(encoding="utf-8"),
             Path(__file__).read_text(encoding="utf-8")]
    for text in texts:
        assert not _GUID.search(text)
        assert not re.search(r"/subscriptions/[0-9a-f]{8}", text, re.I)


def test_the_example_declares_it_only_in_a_comment():
    """Copying the example never declares it: dormant until the operator writes its value."""
    cfg = load_glorfindel_config(ROOT / "glorfindel-config.yaml.example")
    assert cfg.dedicated_backends == [] and "dir_tenant" not in [b.name for b in cfg.monitoring_backends]


@pytest.mark.parametrize("name", sorted(dedicated.DEDICATED_BACKENDS))
def test_each_reserved_name_is_documented(name):
    assert f"`{name}`" in (ROOT / "docs" / "glorfindel.md").read_text(encoding="utf-8")
