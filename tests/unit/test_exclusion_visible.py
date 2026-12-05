"""CFG2 (#1128): a VM `exceptions[]` takes never vanishes in silence from the console.

The maintainer's remark of 23/11 (docs/design/configuration-console.md, §1.5): `exclude_all` took a VM out
of every rule applied to all VMs, and the console said it nowhere but in a green « exclue » of its audit —
which also counted a rule written for the VM, that still watches it. Here: `exceptions[].reason`, read
strictly; what an exclusion takes and what still watches the VM (glorfindel/exclusions.py); the audit line
in yellow, and right; /api/state and /api/exclusions; the card greyed with its band, the Overview's count.
Nothing is written. No Azure, no LLM.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from glorfindel.config import ConfigError, ExceptionConfig, GlorfindelConfig, _parse_config
from glorfindel.exclusions import exclusion_of, exclusions

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "eregion_console" / "static"
_RID = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-dev-01"
# EXC2 (#1626, r1): no rule written for the VM — the rules applied to every VM no longer watch it, but a
# control-plane rule may still card what touches it (its disk, an NSG) on its group or NSG (RulePoller._route).
_NOTHING_WRITTEN = ("no rule written for it: no rule applied to every VM watches it; "
                    "a control-plane rule may still card its group or NSG")


class _Rule:
    def __init__(self, name, *, auto_apply=True, resource_id="", enabled=True, asset_name="", query="Syslog | x",
                 backend="law"):
        self.name, self.auto_apply, self.resource_id = name, auto_apply, resource_id
        self.enabled, self.asset_name, self.query, self.ttp = enabled, asset_name, query, "T0000"
        self.monitoring_backend_name = backend


_AUTO = [_Rule("ransomware-disk-write", query="Perf | x"), _Rule("ssh-brute-force"),
         _Rule("off", enabled=False)]
_OWN = _Rule("pinned-here", auto_apply=False, resource_id=_RID.upper())
_ELSEWHERE = _Rule("pinned-elsewhere", auto_apply=False, resource_id=_RID + "-other")


def _cfg(*entries) -> GlorfindelConfig:
    return GlorfindelConfig(exceptions=[ExceptionConfig(**e) for e in entries])


# ── the reason, read strictly ────────────────────────────────────────────────────────────────

def test_a_reason_is_read_and_kept():
    cfg = _parse_config({"exceptions": [{"asset_pattern": "vm-dev-01", "exclude_all": True,
                                         "reason": "  VM de dev, recréée chaque nuit "}]})
    assert cfg.exceptions[0].reason == "VM de dev, recréée chaque nuit"
    assert _parse_config({"exceptions": [{"asset_pattern": "vm"}]}).exceptions[0].reason == ""


@pytest.mark.parametrize("bad, said", [
    (42, "un texte est attendu"), (["a"], "un texte est attendu"),
    ("deux\nlignes", "une seule ligne"), ("x" * 201, "au plus 200"),
    ("deux\u2028lignes", "une seule ligne"), ("deux\u2029lignes", "une seule ligne"),
    ("deux\u0085lignes", "une seule ligne"),
])
def test_a_reason_of_the_wrong_kind_refuses_the_file(bad, said):
    with pytest.raises(ConfigError) as exc:
        _parse_config({"exceptions": [{"asset_pattern": "vm", "reason": bad}]})
    assert "exceptions[0].reason" in str(exc.value) and said in str(exc.value)


def test_the_doc_says_an_older_version_refuses_the_reason():
    ops = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    assert "`exceptions` (`asset_pattern`, `exclude_all`, `exclude_rules`, `reason`)" in ops
    assert "une version d'avant CFG2 refuse le fichier" in ops


# ── what an exclusion takes, and what still watches the VM ───────────────────────────────────

def test_a_pattern_takes_the_vm_and_the_band_says_so():
    view = exclusion_of(_cfg({"asset_pattern": "VM-DEV-*", "exclude_all": True}), "vm-dev-01", _RID, _AUTO)
    assert view is not None and view["all"] and view["rules"] == ["ransomware-disk-write", "ssh-brute-force"]
    assert view["entries"] == [{"pattern": "VM-DEV-*", "reason": "", "by_pattern": True}]
    assert view["said"].startswith("EXCLUDED from all 2 rules applied to every VM, and from the posture checks")
    assert "by the pattern VM-DEV-*" in view["said"] and "no reason given (written by hand)" in view["said"]
    assert exclusion_of(_cfg({"asset_pattern": "vm-prod-*", "exclude_all": True}), "vm-dev-01", _RID, _AUTO) is None


def test_a_partial_exclusion_is_never_read_as_a_total_one():
    view = exclusion_of(_cfg({"asset_pattern": "vm-dev-01", "exclude_rules": ["ssh-brute-force"],
                              "reason": "bruit du bastion"}), "vm-dev-01", _RID, _AUTO)
    assert not view["all"] and view["rules"] == ["ssh-brute-force"] and not view["posture"]
    assert view["said"].startswith("EXCLUDED from ssh-brute-force (1 of the 2 rules applied to every VM)")
    assert "“bruit du bastion”" in view["said"] and "no rule written for it" not in view["said"]
    out = exclusions(_cfg({"asset_pattern": "vm-dev-01", "exclude_rules": ["ssh-brute-force"]}), _AUTO,
                     [("vm-dev-01", _RID)])
    assert out["count"] == {"vms": 1, "all": 0, "partial": 1, "posture": 0, "without_effect": 0}


def test_the_band_names_the_rules_written_for_the_vm_that_still_watch_it():
    rules = [*_AUTO, _OWN, _ELSEWHERE]
    view = exclusion_of(_cfg({"asset_pattern": "vm-dev-01", "exclude_all": True, "reason": "labo"}),
                        "vm-dev-01", _RID, rules)
    assert view["still_watching"] == ["pinned-here"]
    assert "1 rule written for it still watches it: pinned-here" in view["said"]
    assert "no rule written for it" not in view["said"]
    alone = exclusion_of(_cfg({"asset_pattern": "vm-dev-01", "exclude_all": True}), "vm-dev-01", _RID, _AUTO)
    assert alone["still_watching"] == [] and _NOTHING_WRITTEN in alone["said"]
    # The VM known by its name only (no resource id): a rule written for it, by the end of its id.
    by_name = _Rule("by-name", auto_apply=False, resource_id=_RID.upper(), asset_name="VM-DEV-01")
    assert exclusion_of(_cfg({"asset_pattern": "vm-dev-01", "exclude_all": True}), "vm-dev-01", "",
                        [*_AUTO, by_name])["still_watching"] == ["by-name"]


def test_a_rule_without_a_resource_id_never_watches_the_vm():
    """The review of CFG2: `assets: [vm-dev-01]` absent from the `assets:` section gives a rule whose
    resource id is empty — RulePoller._targets watches nothing for it; the band never says it does."""
    orphan = _Rule("orphan", auto_apply=False, resource_id="", asset_name="vm-dev-01")
    for rid in (_RID, ""):
        view = exclusion_of(_cfg({"asset_pattern": "vm-dev-01", "exclude_all": True}), "vm-dev-01", rid,
                            [*_AUTO, orphan])
        assert view["still_watching"] == [] and _NOTHING_WRITTEN in view["said"]


def test_the_rules_applied_to_every_vm_are_those_of_its_backend():
    rules = [*_AUTO, _Rule("other-backend-rule", backend="prom")]
    cfg = _cfg({"asset_pattern": "vm-dev-01", "exclude_all": True})
    assert exclusion_of(cfg, "vm-dev-01", _RID, rules, "law")["auto_total"] == 2
    assert exclusion_of(cfg, "vm-dev-01", _RID, rules, "prom")["auto_total"] == 1
    assert exclusion_of(cfg, "vm-dev-01", _RID, rules)["auto_total"] == 3        # its backend unknown: all
    out = exclusions(cfg, rules, [("vm-dev-01", _RID, "prom")])
    assert out["vms"]["vm-dev-01"]["said"].startswith("EXCLUDED from all 1 rule applied to every VM")


def test_a_name_no_rule_bears_is_said_and_an_entry_no_vm_matches_is_counted():
    view = exclusion_of(_cfg({"asset_pattern": "vm-dev-01", "exclude_rules": ["ssh-brute-forse"]}),
                        "vm-dev-01", _RID, _AUTO)
    assert view["rules"] == [] and view["unknown"] == ["ssh-brute-forse"]
    assert view["said"].startswith("ENTRY WITHOUT EFFECT")          # EXC4 (#1634): never « EXCLUDED »
    assert "names no rule: ssh-brute-forse" in view["said"]
    out = exclusions(_cfg({"asset_pattern": "vm-lab-*", "exclude_all": True}), _AUTO, [("vm-dev-01", _RID)])
    assert out["vms"] == {} and out["count"]["vms"] == 0 and out["idle_entries"] == ["vm-lab-*"]


def test_the_counts_take_each_vm_once():
    cfg = _cfg({"asset_pattern": "vm-*", "exclude_all": True}, {"asset_pattern": "vm-a", "exclude_rules": ["x"]})
    out = exclusions(cfg, _AUTO, [("vm-a", ""), ("vm-b", ""), ("vm-a", ""), ("web", "")])
    assert sorted(out["vms"]) == ["vm-a", "vm-b"]
    assert out["count"] == {"vms": 2, "all": 2, "partial": 0, "posture": 0, "without_effect": 0}


# ── the audit line: yellow, and right ────────────────────────────────────────────────────────

def test_the_audit_never_counts_a_rule_written_for_the_vm_excluded():
    from glorfindel.audit import rule_coverage
    cfg = _cfg({"asset_pattern": "vm-dev-*", "exclude_all": True})
    cov = {r["name"]: r["state"] for r in rule_coverage([*_AUTO, _OWN], _RID, {"perf": True, "syslog": True}, {},
                                                        cfg.is_excluded)}
    assert cov == {"ransomware-disk-write": "excluded", "ssh-brute-force": "excluded", "off": "disabled",
                   "pinned-here": "covered"}


def test_the_audit_line_of_an_excluded_vm_is_yellow_with_its_reason(monkeypatch):
    from glorfindel import audit
    from glorfindel.audit import AuditCheck
    cfg = _cfg({"asset_pattern": "vm-dev-01", "exclude_rules": ["ssh-brute-force"], "reason": "bruit du bastion"})
    monkeypatch.setattr(audit, "_load_rules", lambda: ([*_AUTO, _OWN], cfg))
    monkeypatch.setattr("glorfindel.detection_rules._load_status", lambda: {})
    seen = [AuditCheck("detection", "Disk write sampling", "ok", "", data={"present": True}),
            AuditCheck("detection", "Syslog", "ok", "", data={"present": True})]
    line = audit._check_rule_coverage(_RID, seen)
    assert line.status == "warn"
    assert "excluded by `exceptions[]` (“bruit du bastion”): ssh-brute-force" in line.message
    assert "exceptions[]" in line.fix
    # EXC2 (#1626, r1): read again at the watch's next pass since CFG5 — and the posture checks with it (EXC3, #1633).
    assert "at startup" not in line.fix and "next start" not in line.fix
    assert "at its next pass (every minute), without a restart, the posture checks with it" in line.fix
    monkeypatch.setattr(audit, "_load_rules", lambda: ([*_AUTO, _OWN], _cfg()))
    assert audit._check_rule_coverage(_RID, seen).status == "ok"
    no_reason = _cfg({"asset_pattern": "vm-dev-01", "exclude_all": True})
    monkeypatch.setattr(audit, "_load_rules", lambda: ([*_AUTO, _OWN], no_reason))
    assert "excluded by `exceptions[]` (no reason given): ransomware-disk-write, ssh-brute-force" in \
        audit._check_rule_coverage(_RID, seen).message


# ── the console: /api/state, /api/exclusions ─────────────────────────────────────────────────

@pytest.fixture()
def client(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    import eregion_console.api as api
    from glorfindel.discovery import AssetRegistry, DiscoveredAsset

    from .console_client import console
    monkeypatch.delenv("GLORFINDEL_WARROOM_TOKEN", raising=False)
    rules = tmp_path / "detection_rules.yaml"
    rules.write_text("rules:\n"
                     "  - name: ssh-brute-force\n    ttp: T1110\n    monitoring_backend: law\n    query: \"Syslog | project _ResourceId\"\n"
                     "  - name: ransomware-disk-write\n    ttp: T1486\n    monitoring_backend: law\n    query: \"Perf | project _ResourceId\"\n")
    monkeypatch.setattr(api, "_base_rules_path", lambda: rules)
    AssetRegistry().update([DiscoveredAsset("vm-dev-01", _RID, "law", "2026-11-24T09:00:00+00:00"),
                            DiscoveredAsset("vm-web-01", _RID.replace("vm-dev-01", "vm-web-01"), "law",
                                            "2026-11-24T09:00:00+00:00")])
    return console()


def _with(monkeypatch, cfg):
    from glorfindel.config import MonitoringBackendConfig
    cfg.monitoring_backends = [MonitoringBackendConfig(name="law", type="azure_monitor", workspace_id="ws")]
    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", lambda *a, **k: cfg)


def test_the_state_carries_each_excluded_vm_and_its_band(client, monkeypatch):
    _with(monkeypatch, _cfg({"asset_pattern": "vm-dev-*", "exclude_all": True, "reason": "<b>dev</b>"}))
    x = client.get("/api/state").json()["exclusions"]
    assert x["error"] == "" and sorted(x["vms"]) == ["vm-dev-01"]
    assert x["vms"]["vm-dev-01"]["said"].startswith("EXCLUDED from all 2 rules applied to every VM")
    assert "“<b>dev</b>”" in x["vms"]["vm-dev-01"]["said"]          # raw here: the page escapes it
    assert x["count"] == {"vms": 1, "all": 1, "partial": 0, "posture": 0, "without_effect": 0}


def test_the_overview_route_counts_and_says_what_it_cannot_read(client, monkeypatch):
    _with(monkeypatch, _cfg({"asset_pattern": "vm-web-01", "exclude_rules": ["ssh-brute-force"]},
                            {"asset_pattern": "vm-lab-*", "exclude_all": True}))
    x = client.get("/api/exclusions").json()
    assert x["count"] == {"vms": 1, "all": 0, "partial": 1, "posture": 0, "without_effect": 0}
    assert x["idle_entries"] == ["vm-lab-*"] and x["without_effect"] == []

    def boom(*a, **k):
        raise ConfigError("exceptions[0].reason : un texte est attendu, pas 42")
    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", boom)
    x = client.get("/api/exclusions").json()
    assert x["count"] is None and x["vms"] == {} and "un texte est attendu" in x["error"]
    assert "un texte est attendu" in client.get("/api/state").json()["exclusions"]["error"]


def test_no_rules_file_is_said_never_read_as_nothing_watching(client, monkeypatch):
    import eregion_console.api as api
    _with(monkeypatch, _cfg({"asset_pattern": "vm-dev-*", "exclude_all": True}))
    monkeypatch.setattr(api, "_base_rules_path", lambda: None)
    x = client.get("/api/exclusions").json()
    assert x["error"] == "rules file not found" and x["count"] is None and x["vms"] == {}


# ── the page: the card greyed and its band, the Overview's count ─────────────────────────────

JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
HTML = (STATIC / "glorfindel.html").read_text(encoding="utf-8")
OV = (STATIC / "overview.js").read_text(encoding="utf-8")


def _body(src: str, head: str) -> str:
    assert head in src, head
    return src.split(head, 1)[1].split("\n}\n", 1)[0]


def test_the_card_of_an_excluded_vm_is_greyed_with_its_chip_and_band():
    card = _body(JS, "function _renderAssetNode(")
    assert "${isExpanded ? 'expanded' : ''}${_exclusionTakes(vm_name) ? ' excluded' : ''}\"" in card
    # SKY10 (#1290): the head's badges in one line — the chip after the stale badge, the priority's mark folded only.
    assert "${staleBadge}${_exclusionChip(vm_name)}`" in card
    assert "${isExpanded && !oor ? '' : _priorityMark(priority, modeBadge)}" in card
    assert "      ${isExpanded ? '' : _addrLine(net)}\n      ${_exclusionBand(vm_name)}\n" in card
    band = _body(JS, "function _exclusionBand(name) {")
    assert "${_attr(x.said)}</div>" in band and 'title="${_attr(_EXCL_TIP)}"' in band
    chip = _body(JS, "function _exclusionChip(name) {")
    assert "x.effect === false ? 'ENTRY WITHOUT EFFECT' : x.all ? 'EXCLUDED' : 'PARTLY EXCLUDED'" in chip
    assert "return Object.hasOwn(vms, name) ? vms[name] : null;" in _body(JS, "function _exclusionOf(name) {")
    assert ".node-asset.excluded { border-style: dashed; }" in HTML and ".excl-band {" in HTML


def test_exclusions_not_read_are_said_in_guardrails():
    # GRD1 (#1364): in the section Guardrails, RELAXED BY YOU — never a band above the cards any more.
    gr = (STATIC / "guardrails.js").read_text(encoding="utf-8")
    assert "`exceptions[] not read: ${_attr(x.error)}`" in _body(gr, "function _grExclusions(x) {")
    assert "_exclusionsBand" not in JS and "      ${_auditBand()}\n" in _body(JS, "function renderInfra() {")


def test_the_overview_counts_the_excluded_vms():
    assert "  lines.push(exclusionLine());\n" in _body(OV, "function glorfindelRow(s) {")
    line = _body(OV, "function exclusionLine() {")
    assert "⚠ exceptions[] not read: ${esc(x.error || 'no count')}" in line
    assert "excluded from the rules applied to every VM ▸" in line and "${Number(x.count.all)} from every one" in line
    assert "${idle.map(esc).join(', ')}" in line
    assert "get('/api/exclusions')," in _body(OV, "async function refresh() {")


# ── EXC2 (#1626): every text that says an exclusion says what it does ─────────────────────────────────
# An exclusion takes a VM out of the rules applied to every VM, never out of a rule written for it; the watch
# reads it again without a restart (CFG5). Nothing says « detection rules » whole, nothing says « restart ».

def _const(src: str, name: str) -> str:
    head = f"const {name} = '"
    assert head in src, name
    return src.split(head, 1)[1].split("';\n", 1)[0]


def test_the_card_tip_says_what_an_exclusion_takes_and_that_no_restart_is_needed():
    tip = _const(JS, "_EXCL_TIP")
    assert "out of the rules applied to every VM, never out of a rule written for it" in tip
    assert "that rule still watches it" in tip
    assert "at its next pass (every minute), without a restart" in tip
    # EXC3 (#1633): the PostureChecker reloads the applied configuration too — no « next start » left.
    assert "without a restart; the posture checks with it" in tip and "next start" not in tip
    assert "held until confirmed" in tip
    assert "restart." not in tip and "from its start" not in tip


def test_the_overview_and_guardrails_never_say_an_excluded_vm_leaves_detection():
    line = _body(OV, "function exclusionLine() {")
    assert "excluded from detection rules" not in line
    assert "a rule written for a VM still watches it" in line
    gr = _const((STATIC / "guardrails.js").read_text(encoding="utf-8"), "_GR_EXCLUSIONS")
    assert "the rules applied to every VM that their line names" in gr
    assert "a rule written for a VM still watches it" in gr


def test_the_example_and_the_docs_say_no_restart_and_what_still_watches():
    example = (ROOT / "glorfindel-config.yaml.example").read_text(encoding="utf-8")
    assert "restart it after" not in example and "No restart: the watch reads a change at its" in example
    assert "a rule\n# written for the VM (assets: [<resource_id>]) still watches it" in example
    ops = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    assert "une exclusion écrite depuis attend son redémarrage" not in ops
    assert "Elle prend effet sans redémarrage, au passage suivant de\n  la watch" in ops
    # EXC3 (#1633): the PostureChecker reloads the applied configuration too — no « next start » for the posture.
    assert "the posture checks with it (EXC3)" in example and "next start" not in example
    assert "les contrôles\n  de posture avec elle (EXC3" in ops
    assert "qui la prennent au prochain démarrage" not in ops and "le `PostureChecker` garde" not in ops
    guide = (ROOT / "docs" / "guide" / "architecture.md").read_text(encoding="utf-8")
    assert "to exclude VMs from auto-discovery" not in guide


# ── EXC4 (#1634): no VM counted excluded that is not; an entry without effect, said ─────────────────────────
# An entry that names the VM but takes nothing from it — a name no rule bears, a rule written for the VM (an
# exclusion never takes it), no rule at all — leaves every rule applied to every VM watching it: its card says
# « entry without effect », never « EXCLUDED », and the Overview counts it apart.

def _one(entry, rules=_AUTO, backend=""):
    return exclusions(_cfg({"asset_pattern": "vm-dev-01", **entry}), rules, [("vm-dev-01", _RID, backend)])


def test_a_name_no_rule_bears_excludes_nothing_and_is_never_counted():
    out = _one({"exclude_rules": ["ssh-brute-forse"]})
    view = out["vms"]["vm-dev-01"]
    assert view["effect"] is False and view["rules"] == [] and view["unknown"] == ["ssh-brute-forse"]
    assert view["said"].startswith("ENTRY WITHOUT EFFECT: exceptions[] names this VM but takes nothing from it — "
                                   "every rule applied to every VM still watches it")
    assert "names no rule: ssh-brute-forse" in view["said"] and "EXCLUDED" not in view["said"]
    assert out["count"] == {"vms": 0, "all": 0, "partial": 0, "posture": 0, "without_effect": 1}
    assert out["without_effect"] == ["vm-dev-01"]


def test_a_rule_written_for_the_vm_alone_excludes_nothing_and_is_never_counted():
    out = _one({"exclude_rules": ["pinned-here"], "reason": "bruit"}, [*_AUTO, _OWN])
    view = out["vms"]["vm-dev-01"]
    assert view["effect"] is False and view["rules"] == [] and view["unknown"] == []
    assert view["not_taken"] == ["pinned-here"] and view["still_watching"] == ["pinned-here"]
    assert view["said"].startswith("ENTRY WITHOUT EFFECT")
    assert ("names what an exclusion cannot take from it (a rule written for a VM, disabled, or of another "
            "backend): pinned-here") in view["said"]
    assert "1 rule written for it still watches it: pinned-here" in view["said"] and "“bruit”" in view["said"]
    assert out["count"]["vms"] == 0 and out["count"]["partial"] == 0 and out["without_effect"] == ["vm-dev-01"]


def test_a_rule_disabled_or_of_another_backend_is_not_taken():
    rules = [*_AUTO, _Rule("other-backend-rule", backend="prom")]
    for name, backend in (("off", "law"), ("other-backend-rule", "law")):
        out = _one({"exclude_rules": [name]}, rules, backend)
        assert out["vms"]["vm-dev-01"]["effect"] is False and out["vms"]["vm-dev-01"]["not_taken"] == [name]
        assert out["count"]["vms"] == 0 and out["without_effect"] == ["vm-dev-01"]


def test_an_entry_that_names_no_rule_excludes_nothing():
    out = _one({"exclude_rules": []})
    view = out["vms"]["vm-dev-01"]
    assert view["effect"] is False and view["said"].endswith("its entry names no rule")
    assert out["count"]["vms"] == 0 and out["without_effect"] == ["vm-dev-01"]


def test_a_real_exclusion_is_counted_and_a_name_beside_it_it_cannot_take_is_said():
    out = _one({"exclude_rules": ["ssh-brute-force", "pinned-here"]}, [*_AUTO, _OWN])
    view = out["vms"]["vm-dev-01"]
    assert view["effect"] is True and view["rules"] == ["ssh-brute-force"] and view["not_taken"] == ["pinned-here"]
    assert view["said"].startswith("EXCLUDED from ssh-brute-force (1 of the 2 rules applied to every VM)")
    assert out["count"] == {"vms": 1, "all": 0, "partial": 1, "posture": 0, "without_effect": 0}
    assert out["without_effect"] == []
    total = _one({"exclude_all": True}, [])                   # no rule applied to every VM: the posture still taken
    assert total["vms"]["vm-dev-01"]["effect"] is True and total["count"]["all"] == 1


def test_the_posture_checks_alone_are_counted_apart_never_as_a_rule_applied_to_every_vm():
    """The review of EXC2 (r2): `exclude_rules: [posture]` alone was counted « from some » rules."""
    out = _one({"exclude_rules": ["posture"]})
    view = out["vms"]["vm-dev-01"]
    assert view["effect"] is True and view["posture"] and view["rules"] == []
    assert view["said"].startswith("EXCLUDED from the posture checks only: every rule applied to every VM still "
                                   "watches it — ")
    assert out["count"] == {"vms": 1, "all": 0, "partial": 0, "posture": 1, "without_effect": 0}
    both = _one({"exclude_rules": ["ssh-brute-force", "posture"]})["vms"]["vm-dev-01"]["said"]
    assert both.startswith("EXCLUDED from ssh-brute-force (1 of the 2 rules applied to every VM), and from the "
                           "posture checks")


def test_the_overview_route_lists_the_vms_named_by_an_entry_without_effect(client, monkeypatch):
    _with(monkeypatch, _cfg({"asset_pattern": "vm-web-01", "exclude_rules": ["ssh-brute-forse"]},
                            {"asset_pattern": "vm-dev-01", "exclude_rules": ["ssh-brute-force"]}))
    x = client.get("/api/exclusions").json()
    assert x["count"] == {"vms": 1, "all": 0, "partial": 1, "posture": 0, "without_effect": 1}
    assert x["without_effect"] == ["vm-web-01"] and x["vms"]["vm-web-01"]["effect"] is False


def test_the_overview_counts_only_what_an_entry_takes_and_says_the_rest_apart():
    line = _body(OV, "function exclusionLine() {")
    assert "const n = Number(x.count.all) + Number(x.count.partial), p = Number(x.count.posture) || 0;" in line
    assert "if (!n && !p && !without.length && !idle.length) return '';" in line
    assert "excluded from the posture checks only ▸" in line
    assert "named by an entry without effect: ${without.map(esc).join(', ')}" in line
    assert "${vms}${posture}${noEffect}${none}" in line
    assert "Number(x.count.vms)" not in line


def test_the_card_of_an_entry_without_effect_is_never_greyed_and_guardrails_never_lists_it():
    takes = _body(JS, "function _exclusionTakes(name) {")
    assert "return !!x && x.effect !== false;" in takes
    gr = _body((STATIC / "guardrails.js").read_text(encoding="utf-8"), "function _grExclusions(x) {")
    assert "Object.entries(x.vms || {}).filter(([, v]) => !v || v.effect !== false)" in gr


def test_the_chip_of_an_entry_without_effect_never_takes_the_glyph_nor_the_tip_of_an_exclusion():
    """The review of EXC4 (r1): ⊘ and the tip « An exclusion takes the VM out of … » said an exclusion on a card
    not greyed. A fixed text, in English: nothing from outside written raw."""
    chip = _body(JS, "function _exclusionChip(name) {")
    assert "const [glyph, tip] = x.effect === false ? ['⚠', _EXCL_NONE_TIP] : ['⊘', _EXCL_TIP];" in chip
    assert 'title="${_attr(tip)}">${glyph} ${word}</span>' in chip and "⊘ ${word}" not in chip
    none = _const(JS, "_EXCL_NONE_TIP")
    assert "names the VM but takes nothing from it: every rule applied to every VM still watches it" in none
    assert "An exclusion takes" not in none and "${" not in none


def test_two_vms_of_one_name_on_two_backends_are_said_excluded_never_without_effect(tmp_path, monkeypatch):
    """The review of EXC4 (r1): `web` in g1 on `prom`, in g2 on `law`; the watch excludes by name on every
    backend, so `web`@g1 leaves `rule-on-b`. One backend kept per name said the entry « without effect » — the
    dangerous way. In doubt, said excluded: every rule applied to every VM counted."""
    from eregion_console import config_state
    from glorfindel.config import MonitoringBackendConfig
    monkeypatch.setenv("HOME", str(tmp_path))
    rules = tmp_path / "detection_rules.yaml"
    rules.write_text("rules:\n"
                     "  - name: rule-on-b\n    ttp: T1110\n    monitoring_backend: prom\n    query: \"up\"\n"
                     "  - name: ssh-brute-force\n    ttp: T1110\n    monitoring_backend: law\n"
                     "    query: \"Syslog | project _ResourceId\"\n")
    cfg = _cfg({"asset_pattern": "web", "exclude_rules": ["rule-on-b"]})
    cfg.monitoring_backends = [MonitoringBackendConfig(name="law", type="azure_monitor", workspace_id="ws"),
                               MonitoringBackendConfig(name="prom", type="azure_monitor", workspace_id="ws2")]
    rid = _RID.replace("vm-dev-01", "web")
    for order in (("prom", "law"), ("law", "prom")):           # whichever is discovered last
        discovered = [{"name": "web", "resource_id": rid.replace("/rg/", f"/g{i}/"), "monitoring_backend": b}
                      for i, b in enumerate(order, 1)]
        x = config_state.exclusions(cfg, discovered, [], [], rules)
        assert x["error"] == "", x["error"]
        view = x["vms"]["web"]
        assert view["effect"] is True and view["rules"] == ["rule-on-b"], view
        assert x["count"]["vms"] == 1 and x["without_effect"] == []
        assert "ENTRY WITHOUT EFFECT" not in view["said"]
    one = config_state.exclusions(cfg, [{"name": "web", "resource_id": rid, "monitoring_backend": "law"}],
                                  [], [], rules)                # one backend: its own rules only, as the watch
    assert one["vms"]["web"]["effect"] is False and one["vms"]["web"]["not_taken"] == ["rule-on-b"]
