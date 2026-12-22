"""Imladris: what goes to the hosted Glorfindel keeps it an observer.

The config pushed to the VM is human_only whatever the local one says, and the VM's
Terraform grants it read rights on the bench only, without enrolling it as a target.
"""
import json
import importlib.util
import os
import re
from pathlib import Path

import pytest

from glorfindel.config import _parse_autonomy

HOST = Path(__file__).resolve().parents[2] / "infra" / "glorfindel-host"
_spec = importlib.util.spec_from_file_location("host_config", HOST / "host_config.py")
host_config = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(host_config)


def test_pushed_config_is_human_only_for_every_asset():
    local = {
        "monitoring_backends": [{"type": "azure_monitor"}],
        "exceptions": [{"asset_pattern": "vm-x", "exclude_all": True}],
        "autonomy": {
            "default": "non_disruptive",
            "assets": [{"match": "vm-celebrimbor-*", "mode": "non_disruptive"}],
            "allow_destructive": ["vm-celebrimbor-*"],
        },
    }
    out, report = host_config.host_config(local)
    autonomy = _parse_autonomy(out["autonomy"])
    assert autonomy.default == "human_only"
    assert autonomy.assets == [] and autonomy.allow_destructive == []
    assert out["monitoring_backends"] == local["monitoring_backends"]
    assert out["exceptions"] == local["exceptions"]
    assert local["autonomy"]["default"] == "non_disruptive"  # the local file is untouched
    assert ("*", "human_only", "", "Imladris's config unread: every VM in human_only") in report


# ── BL1c (02/11): each VM's mode on H0 kept by the push, never a bolder one ─────────────────

GONDOLIN, BREE, NEW = "vm-celebrimbor-gondolin", "vm-celebrimbor-bree", "vm-celebrimbor-new"
LOCAL = {"monitoring_backends": [{"type": "azure_monitor"}],
         "autonomy": {"default": "non_disruptive", "allow_destructive": ["vm-*"],
                      "assets": [{"match": NEW, "mode": "non_disruptive"},
                                 {"match": GONDOLIN, "mode": "human_only"}]}}


def _h0(**autonomy):
    import yaml
    return yaml.safe_dump({"monitoring_backends": [{"type": "azure_monitor"}],
                           "autonomy": {"default": "human_only", **autonomy}})


def _push(tmp_path, capsys, h0_text, *flags):
    """host_config.py as `make imladris-push` runs it: Imladris's config read through ssh
    into a file (empty when unread), the config sent, and what it says. No release read: the
    former format, which every release reads (PRI2b; tests/unit/test_host_config_assets.py)."""
    import yaml
    src, dst, h0 = tmp_path / "local.yaml", tmp_path / "out.yaml", tmp_path / "h0.yaml"
    src.write_text(yaml.safe_dump(LOCAL), encoding="utf-8")
    if h0_text is not None:
        h0.write_text(h0_text, encoding="utf-8")
    assert host_config.main([str(src), str(dst), "--h0", str(h0), *flags]) == 0
    out = yaml.safe_load(dst.read_text(encoding="utf-8"))
    autonomy = _parse_autonomy(out["autonomy"])          # what the watch on H0 will read
    said = capsys.readouterr().out
    return {vm: autonomy.resolve(vm) for vm in (GONDOLIN, BREE, NEW)}, autonomy, said


def test_the_push_keeps_each_vm_s_mode_in_place_on_h0(tmp_path, capsys):
    """M2363: gondolin and bree in non_disruptive on Imladris (its posture on the bench) stay so; the
    local config never makes one bolder (gondolin human_only there: Imladris's kept), a VM Imladris does not
    know stays human_only (the local non_disruptive never reaches Imladris), and so does the default.
    Each VM is said, with the mode sent and where it comes from."""
    h0 = _h0(assets=[{"match": GONDOLIN, "mode": "non_disruptive"},
                     {"match": BREE, "mode": "non_disruptive"}])
    modes, autonomy, said = _push(tmp_path, capsys, h0)
    assert modes == {GONDOLIN: "non_disruptive", BREE: "non_disruptive", NEW: "human_only"}
    assert autonomy.default == "human_only" and autonomy.allow_destructive == []
    lines = {line.split()[0]: line for line in said.splitlines()[1:]}
    assert "non_disruptive" in lines[GONDOLIN] and "kept from Imladris" in lines[GONDOLIN]
    assert "non_disruptive" in lines[BREE] and "kept from Imladris" in lines[BREE]
    assert "human_only" in lines[NEW] and "unknown to Imladris" in lines[NEW]


@pytest.mark.parametrize("h0_text, why", [
    (None, "absent, empty or unread"),                      # the file is not there / ssh read nothing
    ("", "absent, empty or unread"),
    ("autonomy: [unclosed\n", "unreadable (YAML)"),
    ("- a list\n- not a config\n", "of an unknown shape"),
    ("autonomy:\n  assets: {vm-celebrimbor-gondolin: non_disruptive}\n",
     "of an unknown shape (autonomy.assets is not a list)"),
], ids=["absent", "empty", "not-yaml", "a-list", "assets-not-a-list"])
def test_an_unread_h0_config_sends_every_vm_human_only_and_says_so(tmp_path, capsys, h0_text, why):
    """M2364: Imladris's config absent, unreadable or of another shape — nothing of it is trusted:
    every VM in human_only, as before BL1c, and the push says why."""
    modes, _, said = _push(tmp_path, capsys, h0_text)
    assert set(modes.values()) == {"human_only"}
    assert f"Imladris's config {why}: every VM in human_only" in said


def test_a_pattern_on_h0_is_never_carried_and_a_name_twice_is_the_first(tmp_path, capsys):
    """M2368: a pattern on Imladris (which the watch reads) is not carried — every VM it matches would
    be made bolder: those VMs go to human_only, said; the same name twice: the first, the one Imladris
    resolves."""
    h0 = _h0(assets=[{"match": "vm-celebrimbor-*", "mode": "non_disruptive"},
                     {"match": BREE, "mode": "human_only"},
                     {"match": BREE, "mode": "non_disruptive"}])
    modes, autonomy, said = _push(tmp_path, capsys, h0)
    assert modes == {GONDOLIN: "human_only", BREE: "human_only", NEW: "human_only"}
    assert "a pattern on Imladris, its mode not carried" in said


def test_human_only_puts_every_vm_back_in_one_gesture(tmp_path, capsys):
    """M2366: HUMAN_ONLY=1 (--human-only), the emergency gesture: every VM back to human_only
    whatever Imladris holds, each said."""
    h0 = _h0(assets=[{"match": GONDOLIN, "mode": "non_disruptive"},
                     {"match": BREE, "mode": "non_disruptive"}])
    modes, autonomy, said = _push(tmp_path, capsys, h0, "--human-only")
    assert set(modes.values()) == {"human_only"} and autonomy.assets == []
    assert "HUMAN_ONLY=1: every VM back to human_only" in said
    assert GONDOLIN in said and said.count("HUMAN_ONLY=1") == 3


@pytest.mark.parametrize("autonomy, why", [
    ({"default": "full_auto", "assets": [{"match": GONDOLIN, "mode": "non_disruptive"}]},
     "of an unknown shape (autonomy.default outside the known modes)"),
    ({"assets": [{"match": GONDOLIN, "mode": "non_disruptive", "until": "x"}]},
     "of an unknown shape (an entry of autonomy.assets has other keys than match, mode and critical)"),
    # PRT2: critical read strictly, as the watch reads it — a text is no boolean.
    ({"assets": [{"match": GONDOLIN, "mode": "non_disruptive", "critical": "true"}]},
     "of an unknown shape (an entry of autonomy.assets whose critical is neither true nor false)"),
    ({"assets": [{"match": GONDOLIN, "mode": "non_disruptive"}], "ttl": 3},
     "of an unknown shape (autonomy: a key more)"),
    # One entry the watch refuses refuses the whole config: gondolin is not kept beside it.
    ({"assets": [{"match": GONDOLIN, "mode": "non_disruptive"}, {"match": BREE, "mode": "full_auto"}]},
     "of an unknown shape (an entry of autonomy.assets outside the known modes)"),
    ({"assets": [{"match": GONDOLIN, "mode": "non_disruptive"}, {"match": BREE, "mode": 3}]},
     "of an unknown shape (an entry of autonomy.assets outside the known modes)"),
    ({"assets": [{"match": GONDOLIN, "mode": "non_disruptive"}, {"match": "  ", "mode": "human_only"}]},
     "of an unknown shape (an entry of autonomy.assets has no match)"),
    ({"assets": [{"match": GONDOLIN, "mode": "non_disruptive"}, {"match": 5, "mode": "human_only"}]},
     "of an unknown shape (an entry of autonomy.assets has no match)"),
    ({"assets": [{"match": GONDOLIN, "mode": "non_disruptive"}, "not a rule"]},
     "of an unknown shape (an entry of autonomy.assets is not a table match, mode)"),
    # PRI2b: the two lists the former reader let through, refused by the watch.
    ({"assets": {}}, "of an unknown shape (autonomy.assets is not a list)"),
    ({"allow_destructive": "vm-*"}, "of an unknown shape (autonomy.allow_destructive is not a list of names)"),
], ids=["default-unknown", "entry-extra-key", "entry-critical-text", "autonomy-extra-key", "entry-full-auto",
        "entry-mode-not-text", "entry-match-blank", "entry-match-not-text", "entry-not-a-table",
        "assets-empty-table", "destructive-a-text"])
def test_a_config_the_watch_would_refuse_keeps_no_mode(tmp_path, capsys, autonomy, why):
    """M2365, M2369, M2781, M2784 (BL1c reviews): what Glorfindel's strict reading refuses at
    the watch's start — a default outside the known modes, a key more in autonomy or in an
    entry, an entry whose mode is unknown or not text, whose match is blank or not text, an
    entry that is not a table — is no config whose modes are kept: every VM in human_only, said.
    Never one VM dropped and the others kept: from no watch to a watch that acts."""
    import yaml
    from glorfindel.config import ConfigError
    with pytest.raises(ConfigError):                    # the watch would not start on it
        _parse_autonomy(autonomy)
    modes, _, said = _push(tmp_path, capsys, yaml.safe_dump({"autonomy": autonomy}))
    assert set(modes.values()) == {"human_only"}
    assert f"Imladris's config {why}: every VM in human_only" in said


def test_a_critical_object_is_never_lost_by_a_push(tmp_path, capsys, monkeypatch):
    """PRT2 (#1160): criticality only tightens — critical on Imladris or in the local config, it is critical
    in the config pushed, its mode as before (a pattern, a VM Imladris does not know, HUMAN_ONLY=1:
    human_only); a VM critical nowhere stays as it was."""
    import sys
    monkeypatch.setattr(sys.modules[__name__], "LOCAL", {**LOCAL, "autonomy": {**LOCAL["autonomy"], "assets": [
        {"match": NEW, "mode": "non_disruptive", "critical": True}, {"match": GONDOLIN, "mode": "human_only"}]}})
    h0 = _h0(assets=[{"match": GONDOLIN, "mode": "non_disruptive", "critical": True},
                     {"match": "vm-celebrimbor-db-*", "mode": "human_only", "critical": True},
                     {"match": BREE, "mode": "non_disruptive"}])
    modes, autonomy, said = _push(tmp_path, capsys, h0)
    assert modes == {GONDOLIN: "non_disruptive", BREE: "non_disruptive", NEW: "human_only"}
    assert {r.match for r in autonomy.assets if r.critical} == {GONDOLIN, NEW, "vm-celebrimbor-db-*"}
    assert not autonomy.is_critical(BREE) and autonomy.is_critical("vm-celebrimbor-db-01")
    _, autonomy, said = _push(tmp_path, capsys, h0, "--human-only")
    assert {r.mode for r in autonomy.assets} == {"human_only"} and autonomy.critical_count() == 3
    assert said.count("HUMAN_ONLY=1") == 4          # the gesture said for each VM, as before


def test_what_h0_s_config_says_reaches_the_terminal_printable_only(tmp_path, capsys):
    """A name read on Imladris, shown by the push, never carries an escape sequence to the operator's
    terminal: every character that is not printable is shown as « ? »."""
    h0 = _h0(assets=[{"match": "vm-\x1b[2J\x1b]0;evil\x07x", "mode": "non_disruptive"}])
    _, _, said = _push(tmp_path, capsys, h0)
    assert "\x1b" not in said and "\x07" not in said
    assert "vm-?[2J?]0;evil?x" in said


def test_the_modes_host_config_knows_are_glorfindel_s():
    """host_config.py imports nothing of Glorfindel (it runs beside the Makefile): the modes it
    carries are Glorfindel's own, full_auto (deferred) left out, and so are the priorities and the
    keys its strict reading accepts, for the two formats (PRI2b, PR5) — their order too."""
    from glorfindel.config import (_ASSETS_ENTRY_KEYS, _ASSETS_KEYS, _AUTONOMY_ASSET_KEYS, _AUTONOMY_KEYS,
                                   REASON_MAX, VALID_AUTONOMY_MODES, VALID_PRIORITIES)
    assert set(host_config.KNOWN_MODES) == VALID_AUTONOMY_MODES
    assert host_config.KNOWN_PRIORITIES == VALID_PRIORITIES
    assert host_config.AUTONOMY_KEYS == _AUTONOMY_KEYS
    assert host_config.AUTONOMY_ASSET_KEYS == _AUTONOMY_ASSET_KEYS
    assert host_config.ASSETS_KEYS == _ASSETS_KEYS
    assert host_config.ASSET_KEYS == _ASSETS_ENTRY_KEYS
    assert host_config.REASON_MAX == REASON_MAX


def test_host_terraform_reads_the_bench_and_is_no_target():
    tf = (HOST / "main.tf").read_text(encoding="utf-8")
    roles = re.findall(r'role_definition_name\s*=\s*"([^"]+)"', tf)
    assert sorted(roles) == ["Eregion Glorfindel Restore Neutralize", "Eregion Glorfindel Restore Staging",
                             "Eregion Glorfindel Session Drain",
                             "Eregion Glorfindel Session Drain", "Log Analytics Reader", "Reader"]
    # SEC11 (R-03, after its review): the session drain on each VM of an explicit list, each read
    # on Azure (a typo fails the plan), never on the group; the list kept in the repository.
    drain = tf.split('resource "azurerm_role_assignment" "session_drain"', 1)[1].split("\n}", 1)[0]
    assert "for_each             = data.azurerm_virtual_machine.session_drain" in drain
    assert "scope                = each.value.id" in drain and "bench.id" not in drain
    vms = tf.split('data "azurerm_virtual_machine" "session_drain"', 1)[1].split("\n}", 1)[0]
    assert "for_each            = toset(local.session_drain_vms_all)" in vms
    assert "resource_group_name = data.azurerm_resource_group.bench.name" in vms
    # Never the VMs found by a tag (the enrolment tag says where an injector acts, not what Glorfindel
    # defends): the one azurerm_resources is the staging account's, by its type and name (RST1).
    assert re.findall(r'data "azurerm_resources" "(\w+)"', tf) == ["restore_staging"]
    assert "required_tags" not in tf and "eregion-target\" =" not in tf
    variables = (HOST / "variables.tf").read_text(encoding="utf-8")
    assert re.search(r'variable "session_drain_vms" \{[^}]*default\s*=\s*\[\]', variables)
    kept = (HOST / "session_drain.auto.tfvars").read_text(encoding="utf-8")
    assert re.search(r'^session_drain_vms = \["vm-celebrimbor-gondolin", "vm-celebrimbor-bree"\]$', kept, re.M)
    assert "SESSION_DRAIN" not in (HOST.parents[1] / "Makefile").read_text(encoding="utf-8")
    # Kept in the repository although *.tfvars is ignored: its own exception in .gitignore.
    ignore = (HOST.parents[1] / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "!infra/glorfindel-host/session_drain.auto.tfvars" in ignore
    assert not re.search(r'"eregion-(target|zone)"\s*=', tf)
    assert 'source_address_prefix      = var.operator_cidr' in tf


def test_the_restore_s_neutralization_goes_to_each_vm_it_defends_never_to_h0():
    """SEC17: « Eregion Glorfindel Restore Neutralize » on each VM of restore_vms, each read on
    Azure, for each principal that restores — never on the group, never Imladris's own identity; the
    list kept in the repository, the principals never (M3217)."""
    tf = (HOST / "main.tf").read_text(encoding="utf-8")
    res = tf.split('resource "azurerm_role_assignment" "restore_neutralize"', 1)[1].split("\n}\n", 1)[0]
    assert "for_each             = local.restore_neutralize" in res
    assert "scope                = data.azurerm_virtual_machine.restore[each.value.vm].id" in res
    assert "bench.id" not in res and "principal_id         = each.value.principal" in res
    assert "!= lower(azurerm_linux_virtual_machine.host.identity[0].principal_id)" in res
    vms = tf.split('data "azurerm_virtual_machine" "restore"', 1)[1].split("\n}", 1)[0]
    assert "for_each            = toset(local.restore_vms_all)" in vms
    assert "resource_group_name = data.azurerm_resource_group.bench.name" in vms
    assert "setproduct(keys(local.restore_principals_all), local.restore_vms_all)" in tf
    variables = (HOST / "variables.tf").read_text(encoding="utf-8")
    assert re.search(r'variable "restore_vms" \{[^}]*default\s*=\s*\[\]', variables)
    principals = variables.split('variable "restore_principals"', 1)[1].split("\n}\n", 1)[0]
    assert "  default     = {}\n" in principals and "type        = map(string)" in principals
    kept = (HOST / "restore.auto.tfvars").read_text(encoding="utf-8")
    assert re.search(r'^restore_vms = \["vm-celebrimbor-gondolin", "vm-celebrimbor-bree"\]$', kept, re.M)
    ignore = (HOST.parents[1] / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "!infra/glorfindel-host/restore.auto.tfvars" in ignore
    assert not [ln for ln in ignore if "restore_principals" in ln and ln.startswith("!")]
    example = (HOST / "principals.auto.tfvars.example").read_text(encoding="utf-8")
    assert re.findall(r'"([0-9a-f-]{36})"', example) == ["00000000-0000-0000-0000-000000000000"] * 3


def test_the_staging_account_s_keys_go_to_that_account_alone_for_each_principal_never_to_h0():
    """RST1 (#680): a restore checks `listKeys` on the staging account (403
    LinkedAuthorizationFailed on the bench, 09/11) — « Eregion Glorfindel Restore Staging » on that
    one account, read on Azure in the bench's group, for each principal that restores; never on
    the group (it holds other storage accounts), never Imladris's identity; the account kept in the
    repository; the role file listKeys alone."""
    tf = (HOST / "main.tf").read_text(encoding="utf-8")
    res = tf.split('resource "azurerm_role_assignment" "restore_staging"', 1)[1].split("\n}\n", 1)[0]
    assert 'for_each             = var.restore_staging_storage == "" ? {} : local.restore_principals_all' in res
    assert "scope                = data.azurerm_resources.restore_staging[0].resources[0].id" in res
    assert 'role_definition_name = "Eregion Glorfindel Restore Staging"' in res
    assert "bench.id" not in res and "principal_id         = each.value\n" in res
    assert "!= lower(azurerm_linux_virtual_machine.host.identity[0].principal_id)" in res
    # Read by its type and name, never by azurerm_storage_account: that one reads the account's keys
    # and would write them in H0's state (RST1 review); exactly one found, or the plan fails.
    assert 'data "azurerm_storage_account"' not in tf
    account = tf.split('data "azurerm_resources" "restore_staging"', 1)[1].split("\n}\n", 1)[0]
    assert 'type                = "Microsoft.Storage/storageAccounts"' in account
    assert "name                = var.restore_staging_storage" in account
    assert "resource_group_name = data.azurerm_resource_group.bench.name" in account
    assert "condition     = length(self.resources) == 1" in account
    variables = (HOST / "variables.tf").read_text(encoding="utf-8")
    block = variables.split('variable "restore_staging_storage"', 1)[1].split("\n}\n", 1)[0]
    assert '  default     = ""\n' in block and 'regex("^[a-z0-9]{3,24}$"' in block
    kept = (HOST / "restore.auto.tfvars").read_text(encoding="utf-8")
    assert re.search(r'^restore_staging_storage = "stcelebrimborstaging"$', kept, re.M)
    role = json.loads((HOST.parents[0] / "identities" / "glorfindel-restore-staging.json").read_text(encoding="utf-8"))
    assert role["Name"] == "Eregion Glorfindel Restore Staging"
    assert role["Actions"] == ["Microsoft.Storage/storageAccounts/listKeys/action"]


def test_the_watch_reads_the_flows_blobs_on_that_account_alone_and_only_when_asked():
    """SEC-A3f (#1405): « Storage Blob Data Reader » for Imladris's identity, on the flows' account alone (read in
    the bench's group by its type and name, exactly one), never on the group, never a write; disabled by default,
    its tfvars ignored by git (an example only)."""
    tf = (HOST / "flow_blobs_reader.tf").read_text(encoding="utf-8")
    res = tf.split('resource "azurerm_role_assignment" "flow_blobs_reader"', 1)[1].split("\n}\n", 1)[0]
    assert "count                = var.flow_blobs_read_enabled ? 1 : 0" in res
    assert "scope                = data.azurerm_resources.flow_blobs[0].resources[0].id" in res
    assert 'role_definition_name = "Storage Blob Data Reader"' in res and "bench.id" not in res
    assert "principal_id         = azurerm_linux_virtual_machine.host.identity[0].principal_id" in res
    assert 'data "azurerm_storage_account"' not in tf and tf.count("azurerm_role_assignment") == 1
    account = tf.split('data "azurerm_resources" "flow_blobs"', 1)[1].split("\n}\n", 1)[0]
    assert 'type                = "Microsoft.Storage/storageAccounts"' in account
    assert "resource_group_name = data.azurerm_resource_group.bench.name" in account
    assert "condition     = length(self.resources) == 1" in account
    variables = (HOST / "variables.tf").read_text(encoding="utf-8")
    flag = variables.split('variable "flow_blobs_read_enabled"', 1)[1].split("\n}\n", 1)[0]
    assert flag.rstrip().endswith("  default     = false")
    name = variables.split('variable "flow_blobs_storage"', 1)[1].split("\n}\n", 1)[0]
    assert '  default     = ""\n' in name and 'regex("^[a-z0-9]{3,24}$"' in name
    assert not (HOST / "flow_blobs_reader.auto.tfvars").exists()
    assert "flow_blobs_read_enabled = true" in (HOST / "flow_blobs_reader.auto.tfvars.example").read_text("utf-8")


def test_the_console_of_a_workstation_gets_the_session_drain_vm_by_vm():
    """SEC17 review (M3264): the console isolates what a human approves in its own process, and
    the session drain runs under its identity — once Run Command leaves the Restore role, it gets
    the drain on each VM of session_drain_vms, never on the group, never Imladris's identity; not the bot."""
    tf = (HOST / "main.tf").read_text(encoding="utf-8")
    res = tf.split('resource "azurerm_role_assignment" "session_drain_principals"', 1)[1].split("\n}\n", 1)[0]
    assert "for_each             = local.session_drain_others" in res
    assert "scope                = data.azurerm_virtual_machine.session_drain[each.value.vm].id" in res
    assert 'role_definition_name = "Eregion Glorfindel Session Drain"' in res and "bench.id" not in res
    assert "!= lower(azurerm_linux_virtual_machine.host.identity[0].principal_id)" in res
    assert "setproduct(keys(var.session_drain_principals), local.session_drain_vms_all)" in tf
    example = (HOST / "principals.auto.tfvars.example").read_text(encoding="utf-8")
    drain = example.split("session_drain_principals = {", 1)[1].split("}", 1)[0]
    assert "console" in drain and "bot" not in drain


@pytest.mark.parametrize("var", ["session_drain_vms", "restore_vms"])
def test_a_vm_named_twice_in_another_case_is_refused_at_the_plan(var):
    """SEC17 (AUC review, M3218, M3219): ["vm-a", "VM-A"] passed the validation, and the second
    assignment failed at the apply (409) — Azure ignores a VM name's case; so does the list."""
    variables = (HOST / "variables.tf").read_text(encoding="utf-8")
    block = variables.split(f'variable "{var}"', 1)[1].split("\n}\n", 1)[0]
    assert f"length(var.{var}) == length(distinct([for n in var.{var} : lower(n)]))" in block


def test_the_ephemeral_vms_join_both_lists_and_no_committed_list_names_them():
    """EPH1 (#1880, M5679): the disposable VMs of a dated bench join the session drain AND the
    neutralization before a restore, VM by VM, for their life — empty by default (the plan of before),
    a name already listed refused at the plan (the case ignored), and no committed list naming them:
    the filled list lives in ephemeral.auto.tfvars, ignored by git, on the operator's workstation for
    the bench alone (tests/unit/test_bench_ephemeral.py, in a git checkout only: a mutant's copy has no
    .git); the committed example carries the two names of the public Terraform (EPH1b)."""
    tf = (HOST / "main.tf").read_text(encoding="utf-8")
    assert "session_drain_vms_all = concat(var.session_drain_vms, var.ephemeral_vms)" in tf
    assert "restore_vms_all       = concat(var.restore_vms, var.ephemeral_vms)" in tf
    # Every reader of the two lists goes through the joined ones: no var.*_vms left elsewhere.
    assert tf.count("var.session_drain_vms") == 1 and tf.count("var.restore_vms") == 1
    assert tf.count("var.ephemeral_vms") == 2
    for name in ("session_drain", "restore"):
        data = tf.split(f'data "azurerm_virtual_machine" "{name}"', 1)[1].split("\n}", 1)[0]
        joined = f"local.{name}_vms_all"
        assert f"condition     = length({joined}) == length(distinct([for n in {joined} : lower(n)]))" in data
    variables = (HOST / "variables.tf").read_text(encoding="utf-8")
    block = variables.split('variable "ephemeral_vms"', 1)[1].split("\n}\n", 1)[0]
    assert "  type        = list(string)\n  default     = []\n" in block
    assert "length(var.ephemeral_vms) == length(distinct([for n in var.ephemeral_vms : lower(n)]))" in block
    example = (HOST / "ephemeral.auto.tfvars.example").read_text(encoding="utf-8")
    assert re.search(r'^ephemeral_vms = \["vm-celebrimbor-ephemeral-a", "vm-celebrimbor-ephemeral-b"\]$', example, re.M)
    # The committed lists name no disposable VM.
    for kept in ("session_drain.auto.tfvars", "restore.auto.tfvars"):
        assert "ephemeral" not in (HOST / kept).read_text(encoding="utf-8")


def test_every_terraform_test_of_imladris_empties_the_ephemeral_list():
    """EPH1 (#1880), the review: the workstation carries a filled ephemeral.auto.tfvars for a dated
    bench's life, and terraform test reads it. Every tftest of Imladris pins ephemeral_vms = [] in its
    root variables block, so a local run stays green that weekend; a run that fills it does so itself."""
    tests = sorted((HOST / "tests").glob("*.tftest.hcl"))
    assert len(tests) >= 10
    for path in tests:
        text = path.read_text(encoding="utf-8")
        root = text.split("\nvariables {\n", 1)[1].split("\n}\n", 1)[0]
        assert re.search(r"^  ephemeral_vms\s+= \[\]$", root, re.M), path.name


_spec_env = importlib.util.spec_from_file_location("host_env", HOST / "host_env.py")
host_env = importlib.util.module_from_spec(_spec_env)
_spec_env.loader.exec_module(host_env)


def test_host_env_carries_no_azure_secret_and_is_read_only():
    operator = {
        "AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "key",
        "AZURE_CLIENT_ID": "sp", "AZURE_CLIENT_SECRET": "secret", "AZURE_TENANT_ID": "t",
        "GLORFINDEL_AZURE_CLIENT_SECRET": "secret2", "DISCORD_BOT_TOKEN": "bot",
        "GLORFINDEL_WEBHOOK_URL": "https://hook", "GLORFINDEL_READ_ONLY": "",
    }
    env = host_env.host_env(operator)
    assert not [k for k in env if "CLIENT" in k or "TENANT" in k]
    assert env["DISCORD_BOT_TOKEN"] == "bot"  # the VM runs the bot
    assert env["GLORFINDEL_READ_ONLY"] == "1"
    assert env["GLORFINDEL_DISCOVERY_RETENTION_H"] == "168"   # gondolin, off, stays a week
    assert env["GLORFINDEL_WEBHOOK_URL"] == "https://hook"
    # UI-1c: a new host gets the console's token under its name, never the former one.
    assert len(env["EREGION_CONSOLE_TOKEN"]) >= 24 and "GLORFINDEL_WARROOM_TOKEN" not in env


def test_host_env_carries_the_analysis_model_to_the_watch():
    """IA1: the hosted watch writes the campaign reports with the analysis model, never
    Glorfindel's. Set by the operator, it reaches host.env, then the watch through compose (a
    model's name, no secret: the common block); unset, it stays out (the code's default,
    another model than Glorfindel's). Before, it was never copied: on Imladris, only by hand."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "key",
                "GLORFINDEL_LLM_MODEL": "anthropic/claude-haiku-5-5",
                "EREGION_ANALYSIS_MODEL": "anthropic/claude-opus-4-7"}
    env = host_env.host_env(operator)
    assert env["EREGION_ANALYSIS_MODEL"] == "anthropic/claude-opus-4-7"
    rendered = {s: {k: _interpolate(v, env) for k, v in e.items()} for s, e in _compose_env().items()}
    assert rendered["watch"]["EREGION_ANALYSIS_MODEL"] == "anthropic/claude-opus-4-7"
    del operator["EREGION_ANALYSIS_MODEL"]
    assert "EREGION_ANALYSIS_MODEL" not in host_env.host_env(operator)


def test_every_host_env_variable_reaches_the_containers():
    """docker compose passes an explicit list (`x-env`), not the whole .env: a variable that
    host.env carries but the list omits never reaches the watch. #160 added
    EREGION_WATCH_CHANNEL to host.env and not to the list — the hosted watch would never
    have published its heartbeat (found 20/10, before deployment)."""
    passed = set().union(*_compose_env().values())
    operator = {k: "x" for k in host_env.COPIED} | {"GLORFINDEL_LLM_MODEL": "anthropic/x"}
    carried = set(host_env.host_env(operator))
    assert carried - passed == set()


# ── OL1 (#525) : la clé du fournisseur du modèle configuré, seule ───────────────────────────
# The oracle is written here, never read from eregion_core/models.py: what LiteLLM reads for
# each provider (its prefix in GLORFINDEL_LLM_MODEL), on H0, where the watch runs in a container.
_BASE = "GLORFINDEL_LLM_BASE_URL"
PROVIDER_CASES = [
    ("", {}, ("ANTHROPIC_API_KEY",)),                                  # the default's
    ("anthropic/claude-sonnet-4-6", {}, ("ANTHROPIC_API_KEY",)),
    ("openai/gpt-4o", {}, ("OPENAI_API_KEY",)),
    ("azure/gpt-4o", {}, ("AZURE_API_KEY", "AZURE_API_BASE")),
    # The watch passes the base URL as `base_url`, which LiteLLM takes for Azure's address.
    ("azure/gpt-4o", {_BASE: "https://example.openai.azure.com"}, ("AZURE_API_KEY",)),
    ("mistral/mistral-large-latest", {}, ("MISTRAL_API_KEY",)),
    ("gemini/gemini-4-neon", {}, ("GEMINI_API_KEY",)),                    # DEP7 (#2171)
    # Local: no key, but an address — LiteLLM's default, localhost, is the watch's container.
    ("ollama/llama3.1", {}, (_BASE,)),
    ("ollama_chat/llama3.1", {}, (_BASE,)),
    # An OpenAI-compatible model served at the base URL (self-hosted): nothing.
    ("openai/mistral-7b", {_BASE: "http://my-server:8000"}, ()),
    # A base URL never waives a provider's own key (a proxy in front of Anthropic still takes it).
    ("anthropic/claude-sonnet-4-6", {_BASE: "http://proxy:4000"}, ("ANTHROPIC_API_KEY",)),
]


@pytest.mark.parametrize("model, extra, needed", PROVIDER_CASES)
def test_host_env_requires_only_the_key_of_the_models_provider(model, extra, needed):
    """#525: ANTHROPIC_API_KEY was required whatever the model — even ollama/…, whose logs
    never leave. Now only what the provider reads; each one missing is named, never a value."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "GLORFINDEL_LLM_MODEL": model, **extra,
                **{k: f"fake-{k.lower()}" for k in needed}}
    env = host_env.host_env(operator)          # nothing else is asked: no Anthropic key by default
    assert {k: env[k] for k in needed} == {k: operator[k] for k in needed}   # carried to the watch
    for k in needed:
        with pytest.raises(SystemExit) as exc:
            host_env.host_env({key: v for key, v in operator.items() if key != k})
        message = str(exc.value)
        assert k in message and "GLORFINDEL_LLM_MODEL" in message
        assert "fake-" not in message and (not model or model not in message)


@pytest.mark.parametrize("model", ["cohere/command-r", "claude-sonnet-4-6", "anthropic/",
                                   "sk-ant-fake-secret-pasted-here", "bedrock/anthropic.claude"])
def test_host_env_refuses_an_unknown_provider_with_the_list_never_the_value(model):
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "GLORFINDEL_LLM_MODEL": model,
                "ANTHROPIC_API_KEY": "fake-key", "OPENAI_API_KEY": "fake-key"}
    with pytest.raises(SystemExit) as exc:
        host_env.host_env(operator)
    message = str(exc.value)
    assert "GLORFINDEL_LLM_MODEL" in message and "no known provider" in message
    assert all(p in message for p in ("anthropic", "openai", "azure", "mistral", "gemini", "ollama"))
    assert model not in message and "fake-key" not in message


def test_the_subscription_is_still_required_beside_the_model():
    with pytest.raises(SystemExit) as exc:
        host_env.host_env({"GLORFINDEL_LLM_MODEL": "ollama/llama3.1", _BASE: "http://ollama:11434"})
    assert "AZURE_SUBSCRIPTION_ID" in str(exc.value)


def test_check_holds_a_host_env_to_the_models_provider(tmp_path, capsys):
    """make imladris-push runs `--check`: a host.env whose model lacks its provider's
    variable is refused before the push, named, never a value; a local model needs no key."""
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nGLORFINDEL_LLM_MODEL=ollama/llama3.1\n",
                    encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        host_env.check(str(path))
    assert _BASE in str(exc.value) and "fake-token" not in str(exc.value)
    path.write_text(path.read_text(encoding="utf-8") + f"{_BASE}=http://ollama:11434\n", encoding="utf-8")
    assert host_env.check(str(path)) == 0                  # no ANTHROPIC_API_KEY in it
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        host_env.check(str(path))                          # the default model: Anthropic's key
    assert "ANTHROPIC_API_KEY" in str(exc.value)
    assert "fake-token" not in capsys.readouterr().out


def test_a_local_model_without_the_analysis_key_is_said_not_refused(tmp_path, monkeypatch, capsys):
    """The analysis model (Haiku by default) writes the campaign reports, never a decision: a
    local decision model with no Anthropic key writes host.env, and says the reports would fail."""
    for k in list(host_env.COPIED):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub")
    monkeypatch.setenv("GLORFINDEL_LLM_MODEL", "ollama/llama3.1")
    monkeypatch.setenv(_BASE, "http://ollama:11434")
    _never_target_env(monkeypatch)                     # NT1: the list given, nothing else said
    host_env.main(str(tmp_path / "a.env"))
    err = capsys.readouterr().err
    assert "ANTHROPIC_API_KEY" in err and "campaign reports" in err.lower()
    assert "ANTHROPIC_API_KEY" not in (tmp_path / "a.env").read_text(encoding="utf-8")
    # A local analysis model is said too: the analysis never passes the base URL, it would call
    # the watch's container (analysis/campaign_report.py, analysis/triage.py).
    monkeypatch.setenv("EREGION_ANALYSIS_MODEL", "ollama/qwen3")
    host_env.main(str(tmp_path / "b.env"))
    err = capsys.readouterr().err
    assert "is local" in err and _BASE in err and "campaign reports" in err.lower()
    # A provider's model with its key: nothing to say.
    monkeypatch.setenv("EREGION_ANALYSIS_MODEL", "openai/gpt-4o")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key")
    host_env.main(str(tmp_path / "c.env"))
    assert capsys.readouterr().err == ""
    assert "OPENAI_API_KEY=fake-key" in (tmp_path / "c.env").read_text(encoding="utf-8")


@pytest.mark.parametrize("model, extra, carried", [
    ("anthropic/claude-sonnet-4-6", {}, {"ANTHROPIC_API_KEY"}),
    # The analysis model's provider too (Haiku by default: Anthropic's key).
    ("openai/gpt-4o", {}, {"OPENAI_API_KEY", "ANTHROPIC_API_KEY"}),
    ("mistral/mistral-large-latest", {"EREGION_ANALYSIS_MODEL": "mistral/mistral-small-latest"},
     {"MISTRAL_API_KEY"}),
    # AZURE_API_VERSION with azure/… only.
    ("azure/gpt-4o", {"EREGION_ANALYSIS_MODEL": "azure/gpt-4o-mini"},
     {"AZURE_API_KEY", "AZURE_API_BASE", "AZURE_API_VERSION"}),
    ("ollama/llama3.1", {_BASE: "http://ollama:11434", "EREGION_ANALYSIS_MODEL": "openai/gpt-4o"},
     {"OPENAI_API_KEY"}),
    ("gemini/gemini-4-neon", {}, {"GEMINI_API_KEY", "ANTHROPIC_API_KEY"}),     # DEP7: the analysis' default too
])
def test_host_env_carries_no_other_providers_key(model, extra, carried):
    """An operator's .envrc may hold every provider's key: host.env — Imladris, then the watch —
    carries only those of the configured models' providers (the decision's, the analysis')."""
    keys = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "MISTRAL_API_KEY", "GEMINI_API_KEY", "AZURE_API_KEY",
            "AZURE_API_BASE", "AZURE_API_VERSION")
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "GLORFINDEL_LLM_MODEL": model, **extra,
                **{k: f"fake-{k.lower()}" for k in keys}}
    env = host_env.host_env(operator)
    assert {k for k in keys if k in env} == carried


@pytest.mark.parametrize("lines, refused", [
    # compose removes a pair of quotes: an empty pair is an empty key.
    ('ANTHROPIC_API_KEY=""\n', "ANTHROPIC_API_KEY"),
    # compose keeps « # à remplir » as the value: a comment is no key.
    ("ANTHROPIC_API_KEY=   # à remplir\n", "ANTHROPIC_API_KEY"),
    ('GLORFINDEL_LLM_MODEL="ollama/llama3.1"\nGLORFINDEL_LLM_BASE_URL=""\n', _BASE),
    # Quoted, the model and the address are the watch's: accepted.
    ("GLORFINDEL_LLM_MODEL='ollama/llama3.1'\nGLORFINDEL_LLM_BASE_URL=\"http://ollama:11434\"\n", None),
    ('ANTHROPIC_API_KEY="fake-key"\n', None),
])
def test_check_reads_the_models_variables_as_compose_gives_them_to_the_watch(tmp_path, lines, refused):
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\n" + lines, encoding="utf-8")
    if refused is None:
        assert host_env.check(str(path)) == 0
        return
    with pytest.raises(SystemExit) as exc:
        host_env.check(str(path))
    assert refused in str(exc.value) and "fake-" not in str(exc.value)


# ── M-3 (#183) : un environnement par conteneur ───────────────────────────────────────────
# The oracle is written here, never read from docker-compose.yml: who must receive each
# secret, and what each container still needs to work.
SECRETS = {
    "DISCORD_BOT_TOKEN": {"bot"},
    # The console's token, and its former name (H0's host.env): the console alone.
    "EREGION_CONSOLE_TOKEN": {"war-room"},
    "GLORFINDEL_WARROOM_TOKEN": {"war-room"},
    # D1: Annatar's campaign planner (`--llm`) too, as on Orodruin; never Gothmog.
    "ANTHROPIC_API_KEY": {"watch", "annatar"}, "OPENAI_API_KEY": {"watch"},
    "MISTRAL_API_KEY": {"watch"}, "GEMINI_API_KEY": {"watch"}, "AZURE_API_KEY": {"watch"},
    # The service principal (empty on H0: managed identity): the watch, the War Room's
    # « Approve & execute », the bot's Restore / Revert buttons. D1: the injectors receive
    # theirs under the same name, filled from ANNATAR_AZURE_CLIENT_SECRET, never Glorfindel's
    # (tests/unit/test_profiles.py).
    # CERT3 (#1557): never the restore executor — its certificate alone (AZURE_CLIENT_CERTIFICATE_PATH).
    "AZURE_CLIENT_SECRET": {"watch", "war-room", "bot", "annatar", "gothmog"},
    # A webhook URL carries its token: the watch (decisions, actions) and the War Room (cards
    # it records), never the bot.
    "GLORFINDEL_WEBHOOK_URL": {"watch", "war-room"},
}
NEEDED = {
    "watch": {"AZURE_SUBSCRIPTION_ID", "ANTHROPIC_API_KEY", "GLORFINDEL_LLM_MODEL", "GLORFINDEL_READ_ONLY",
              "EREGION_EXERCISE_CHANNEL", "EREGION_WATCH_CHANNEL", "EREGION_ANALYSIS_MODEL",
              "DISCORD_CHANNEL_ID", "GLORFINDEL_DISCORD_BOT", "GLORFINDEL_WEBHOOK_URL",
              "GLORFINDEL_DISCOVERY_RETENTION_H",
              # JUG2: the bot mute, the watch's webhook pings this role for an action taken alone.
              "DISCORD_PING_ROLE"},
    # SEC1: the names the console answers under, besides the loopback ones.
    "war-room": {"EREGION_CONSOLE_TOKEN", "GLORFINDEL_WARROOM_TOKEN", "EREGION_CONSOLE_HOSTS",
                 "AZURE_SUBSCRIPTION_ID", "GLORFINDEL_READ_ONLY",
                 "GLORFINDEL_LLM_MODEL", "GLORFINDEL_APPROVAL_MAX_AGE_H", "GLORFINDEL_BACKUP_VAULT",
                 "EREGION_EXERCISE_CHANNEL", "EREGION_WATCH_CHANNEL", "DISCORD_CHANNEL_ID",
                 "GLORFINDEL_DISCORD_BOT",
                 # STP3: the dedicated subscription held enrolled in Runs, as the watch reads it.
                 "EREGION_STRATUS_SUBSCRIPTION", "EREGION_PROTECTED_SUBSCRIPTIONS"},
    "bot": {"DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID", "DISCORD_PING_ROLE", "DISCORD_ALLOWED_USERS",
            "DISCORD_ALLOWED_ROLES", "AZURE_SUBSCRIPTION_ID", "GLORFINDEL_READ_ONLY"},
    # D1: the injectors read the watch's heartbeat on the return channel (V1) and publish their
    # windows on the exercise channel.
    "annatar": {"AZURE_SUBSCRIPTION_ID", "EREGION_WATCH_CHANNEL", "EREGION_EXERCISE_CHANNEL",
                "ANNATAR_LLM_MODEL"},
    "gothmog": {"AZURE_SUBSCRIPTION_ID", "EREGION_WATCH_CHANNEL", "EREGION_EXERCISE_CHANNEL",
                "EREGION_BENCH_WORKSPACE"},
    # FS1g: the restore executor — the queue's flag, its pair (CERT3: its certificate), the services' public
    # keys, its copy of the bot's allowed users, the vault.
    "restore": {"AZURE_SUBSCRIPTION_ID", "EREGION_RESTORE_QUEUE", "GLORFINDEL_BACKUP_VAULT", "EREGION_QUEUE_KEYS",
                "AZURE_CLIENT_ID", "AZURE_TENANT_ID", "AZURE_CLIENT_CERTIFICATE_PATH", "DISCORD_ALLOWED_USERS",
                "DISCORD_ALLOWED_ROLES"},
    # IR1ci: the identity executor — its switch, its two tenants compared, the test tenant's subscription
    # and audit group, its application and certificate, the never_target lists, the pinned public keys
    # (the operator's: IR1ch).
    "identity": {"EREGION_IDENTITY_QUEUE", "EREGION_IDENTITY_TENANT_ID", "EREGION_TENANT_ID",
                 "EREGION_IDENTITY_SUBSCRIPTION_ID", "EREGION_IDENTITY_RG", "EREGION_IDENTITY_EXECUTOR_CLIENT_ID",
                 "EREGION_IDENTITY_EXECUTOR_CERTIFICATE", "EREGION_DIR_TENANT_NEVER_TARGET",
                 "EREGION_WATCH_KEY", "EREGION_QUEUE_KEYS", "EREGION_OPERATOR_KEY"},
}
_SECRET_WORDS = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|WEBHOOK|SAS", re.I)


def _compose_env() -> dict[str, dict[str, str]]:
    """service → {variable: the ${…} it is filled from}, as docker compose builds it."""
    import yaml

    compose = yaml.safe_load((HOST.parents[1] / "docker-compose.yml").read_text(encoding="utf-8"))
    out = {}
    for name, service in compose["services"].items():
        env = service.get("environment") or {}
        assert isinstance(env, dict), f"{name}: environment as a mapping"
        out[name] = {k: str(v) for k, v in env.items()}
    return out


def test_each_container_receives_only_its_secrets():
    env = _compose_env()
    assert set(env) == {"watch", "bot", "war-room", "annatar", "gothmog", "restore", "identity"}
    for secret, owners in SECRETS.items():
        assert {s for s, e in env.items() if secret in e} == owners, secret
    # A new secret-looking variable must be placed above, never handed to every container.
    passed = set().union(*env.values())
    unplaced = {v for v in passed if _SECRET_WORDS.search(v) and v not in SECRETS}
    # EREGION_WATCH_KEY: the watch's PUBLIC key, pinned by the injectors and the console (SEC19).
    # EREGION_QUEUE_KEYS: the console's and the bot's PUBLIC keys, pinned by the watch alone (FS1b).
    # EREGION_OPERATOR_KEY: the operator's PUBLIC key, pinned by the identity executor alone (IR1ch).
    # EREGION_IDENTITY_KEY: identity's PUBLIC key, pinned by the watch, which reads its receipts (IR1d),
    # and by the console, which says on the card what came of a request (IR1ce).
    # EREGION_RESTORE_KEY: the restore executor's PUBLIC key, pinned by the watch alone, which believes its
    # receipts to set its writes aside (TOT1, AL1).
    assert unplaced <= {"AZURE_API_BASE", "AZURE_API_VERSION", "EREGION_WATCH_KEY", "EREGION_QUEUE_KEYS",
                        "EREGION_OPERATOR_KEY", "EREGION_IDENTITY_KEY", "EREGION_RESTORE_KEY"}, unplaced
    # Never at the restore executor itself — the key that signs is not the one that believes.
    assert {s for s, e in env.items() if "EREGION_RESTORE_KEY" in e} == {"watch"}
    # FS1g: the restore executor pins them too — its own copy, for its own queue; IR1ci: the identity
    # executor, the console's key for its requests.
    assert {s for s, e in env.items() if "EREGION_QUEUE_KEYS" in e} == {"watch", "restore", "identity"}
    assert {s for s, e in env.items() if "EREGION_OPERATOR_KEY" in e} == {"identity"}
    # IR1d: never at identity itself — the key that signs is not the one that believes.
    assert "EREGION_IDENTITY_KEY" not in env["identity"]
    assert {s for s, e in env.items() if "EREGION_IDENTITY_KEY" in e} == {"watch", "war-room"}
    for service, needed in NEEDED.items():
        assert needed - set(env[service]) == set(), service
    # No container takes the whole .env: env_file would hand it every secret.
    import yaml
    compose = yaml.safe_load((HOST.parents[1] / "docker-compose.yml").read_text(encoding="utf-8"))
    assert not any("env_file" in s for s in compose["services"].values())


def _interpolate(spec: str, dotenv: dict) -> str:
    """What docker compose puts in the container for `${VAR:-default}` (VAR, or the default
    when VAR is empty) and `${VAR:+word}` (word when VAR is set and not empty, else "") — or
    a literal value. `docker compose config` renders both so (measured, 26/10)."""
    m = re.fullmatch(r"\$\{(\w+)(?::([-+])([^}]*))?\}", spec)
    if not m:
        return spec
    value = dotenv.get(m.group(1)) or ""
    if m.group(2) == "+":
        return m.group(3) if value else ""
    return value or (m.group(3) or "")


def test_the_generated_host_env_reaches_each_container_with_only_its_secrets():
    """host.env (host_env.py) is the one .env compose reads on Imladris: render each container's
    environment from it as compose would, then look for every secret's value."""
    # OL1: host.env carries the keys of the models' providers only — two here, both checked.
    operator = {k: f"value-of-{k}" for k in host_env.COPIED} | {
        "GLORFINDEL_LLM_MODEL": "openai/x", "EREGION_ANALYSIS_MODEL": "anthropic/y"}
    dotenv = host_env.host_env(operator)
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    values = {s: set(e.values()) for s, e in rendered.items()}
    secrets = {k: dotenv[k] for k in dotenv if k in SECRETS}
    assert set(secrets) >= {"DISCORD_BOT_TOKEN", "EREGION_CONSOLE_TOKEN", "ANTHROPIC_API_KEY",
                            "OPENAI_API_KEY", "GLORFINDEL_WEBHOOK_URL"}
    for secret, value in secrets.items():
        assert {s for s, v in values.items() if value in v} == SECRETS[secret], secret
    assert rendered["bot"]["DISCORD_ALLOWED_USERS"] == "value-of-DISCORD_ALLOWED_USERS"
    assert rendered["watch"]["DISCORD_CHANNEL_ID"] == rendered["war-room"]["DISCORD_CHANNEL_ID"] \
        == "value-of-DISCORD_CHANNEL_ID"
    # They learn that the bot runs, never its token: "1" with the token, "" without.
    assert rendered["watch"]["GLORFINDEL_DISCORD_BOT"] == rendered["war-room"]["GLORFINDEL_DISCORD_BOT"] == "1"
    dotenv["DISCORD_BOT_TOKEN"] = ""
    assert _interpolate(_compose_env()["watch"]["GLORFINDEL_DISCORD_BOT"], dotenv) == ""


# ── NT1 (#583) : la liste never_target, à la watch seule ─────────────────────────────────────
# The oracle is written here, never read from host_env.py nor docker-compose.yml: the three
# variables of eregion_core/never_target.py that H0 lacked (IR1b), and each one's Terraform output.
OPERATOR_OID = "00000000-0000-0000-0000-0000000000a1"
ORODRUIN_OID, H0_OID = "00000000-0000-0000-0000-0000000000b1", "00000000-0000-0000-0000-0000000000b2"
EXECUTOR_OID, EXECUTOR_APP = "00000000-0000-0000-0000-0000000000c1", "00000000-0000-0000-0000-0000000000c2"
STRANGER = "00000000-0000-0000-0000-0000000000d1"
DIR_OID = "00000000-0000-0000-0000-0000000000e1"    # IR1ci: an identity of the test tenant
NEVER_TARGET_ENV = {
    "EREGION_OPERATOR_OBJECT_ID": OPERATOR_OID,
    "EREGION_PROTECTED_IDENTITIES": f"{ORODRUIN_OID},{H0_OID},{EXECUTOR_OID}",
    "EREGION_IDENTITY_EXECUTOR_CLIENT_ID": EXECUTOR_APP,
    "EREGION_DIR_TENANT_NEVER_TARGET": DIR_OID,
}
# Empty as long as the identity executor is not applied in the test tenant: information, never a warning.
QUIET = {"EREGION_IDENTITY_EXECUTOR_CLIENT_ID", "EREGION_DIR_TENANT_NEVER_TARGET"}
NEVER_TARGET_SOURCES = {
    "EREGION_OPERATOR_OBJECT_ID": "terraform -chdir=infra/orodruin output -raw operator_object_id",
    "EREGION_PROTECTED_IDENTITIES": "terraform -chdir=infra/orodruin output -raw protected_identities",
    # IR1ci: the executor's application in the test tenant, an output of infra/dir-tenant (window B).
    "EREGION_IDENTITY_EXECUTOR_CLIENT_ID":
        "make -s dir-tenant-output NAME=dir_tenant_identity_client_id",
    # IR1ca, IR1ci: the test tenant's own list.
    "EREGION_DIR_TENANT_NEVER_TARGET":
        "make -s dir-tenant-output NAME=dir_tenant_never_target",
}


def _never_target_env(monkeypatch):
    for k, v in NEVER_TARGET_ENV.items():
        monkeypatch.setenv(k, v)


def test_the_never_target_list_reaches_the_watch_alone():
    """M4200–M4203: the watch receives each variable of the list, filled from its own name — and
    no other service but the identity executor, which judges what it owns against the same list
    (IR1ci): neither the console nor the bot reads it, and the injectors have theirs on Orodruin
    (orodruin.env). IR1ci: the test tenant's list too (EREGION_DIR_TENANT_NEVER_TARGET, IR1ca)."""
    env = _compose_env()
    for name in NEVER_TARGET_ENV:
        assert {s for s, e in env.items() if name in e} == {"watch", "identity"}, name
        assert env["watch"][name] == env["identity"][name] == f"${{{name}:-}}", name


def test_host_env_carries_the_never_target_list_readable_to_the_watch():
    """M4204, M4202: from the operator's environment to host.env, then to the watch as compose
    renders it — the list is readable there (an operator named, no typo) and covers each id it was
    given, the executor's application and principal both; a stranger stays a possible target. No
    other container receives one of the ids."""
    from eregion_core.never_target import NeverTarget

    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key", **NEVER_TARGET_ENV}
    dotenv = host_env.host_env(operator)
    assert {k: dotenv[k] for k in NEVER_TARGET_ENV} == NEVER_TARGET_ENV
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    never = NeverTarget.from_env(rendered["watch"])
    assert never.refusal() == ""
    assert all(never.covers(oid) for oid in (OPERATOR_OID, ORODRUIN_OID, H0_OID, EXECUTOR_OID, EXECUTOR_APP))
    assert not never.covers(STRANGER)
    for service in ("war-room", "bot", "annatar", "gothmog"):
        values = " ".join(rendered[service].values())
        assert not [oid for oid in (OPERATOR_OID, H0_OID, EXECUTOR_APP) if oid in values], service


def test_host_env_says_a_missing_never_target_variable_and_still_writes(tmp_path, monkeypatch, capsys):
    """M4206: written without the list, host.env is written all the same — each variable said
    with its Terraform output; with it, nothing is said."""
    for k in list(host_env.COPIED):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    assert host_env.main(str(tmp_path / "a.env")) == 0
    err = capsys.readouterr().err
    for name, source in NEVER_TARGET_SOURCES.items():
        assert f"{name} is empty" in err and source in err, name
    assert "requires human execution" in err
    _never_target_env(monkeypatch)
    assert host_env.main(str(tmp_path / "b.env")) == 0
    assert capsys.readouterr().err == ""
    written = host_env.read_env(tmp_path / "b.env")
    assert {k: written[k] for k in NEVER_TARGET_ENV} == NEVER_TARGET_ENV


@pytest.mark.parametrize("lines, said", [
    # None of them: each one said, with its source — the push goes on.
    ("", set(NEVER_TARGET_ENV)),
    ("".join(f"{k}={v}\n" for k, v in NEVER_TARGET_ENV.items()), set()),
    # Quoted, as compose removes the quotes: read as the watch receives them.
    ("".join(f'{k}="{v}"\n' for k, v in NEVER_TARGET_ENV.items()), set()),
    # The executor not enabled: its client id empty, said alone.
    (f"EREGION_OPERATOR_OBJECT_ID={OPERATOR_OID}\nEREGION_PROTECTED_IDENTITIES={H0_OID}\n"
     f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID=\nEREGION_DIR_TENANT_NEVER_TARGET={DIR_OID}\n",
     {"EREGION_IDENTITY_EXECUTOR_CLIENT_ID"}),
    # IR1ci: the test tenant's list empty (identity not applied there yet), said alone, as information.
    (f"EREGION_OPERATOR_OBJECT_ID={OPERATOR_OID}\nEREGION_PROTECTED_IDENTITIES={H0_OID}\n"
     f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID={EXECUTOR_APP}\n", {"EREGION_DIR_TENANT_NEVER_TARGET"}),
    # A value that is only a comment, which compose keeps as « # … »: no id, said empty.
    (f"EREGION_OPERATOR_OBJECT_ID=   # à remplir\nEREGION_PROTECTED_IDENTITIES={H0_OID}\n"
     f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID={EXECUTOR_APP}\nEREGION_DIR_TENANT_NEVER_TARGET={DIR_OID}\n",
     {"EREGION_OPERATOR_OBJECT_ID"}),
], ids=["none", "all", "quoted", "no-executor", "no-test-tenant-list", "a-comment"])
def test_check_says_a_missing_never_target_variable_without_refusing(tmp_path, capsys, lines, said):
    """M4205, M4206, M4209: `--check` (make imladris-push) says each variable of the list
    the watch would receive empty, with its Terraform output — and never refuses: an unreadable
    list leaves every verb a human's step, closed, not a breakdown."""
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n" + lines, encoding="utf-8")
    assert host_env.check(str(path)) == 0
    err = capsys.readouterr().err
    assert {name for name in NEVER_TARGET_ENV if f"{name} is empty" in err} == said
    # The executor's client id empty (not enabled: nothing to do) is information, not a warning; the
    # test tenant's list too (IR1ci).
    assert err.count("⚠") == len(said - QUIET)       # nothing else said: no typo seen
    for name in QUIET:
        assert (f"ℹ {name} is empty" in err) is (name in said), name
    for name in said:
        assert NEVER_TARGET_SOURCES[name] in err, name
    assert "fake-" not in err


def test_check_says_an_entry_that_is_no_object_id_never_its_value(tmp_path, capsys):
    """M4207, M4208: a typo in the list — read strictly by the watch, it refuses every identity —
    is said as such, the variable named, never the value (a secret pasted in the wrong line)."""
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n"
                    f"EREGION_OPERATOR_OBJECT_ID={OPERATOR_OID}\n"
                    f"EREGION_PROTECTED_IDENTITIES={H0_OID},fake-pasted-secret\n"
                    f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID={EXECUTOR_APP}\n", encoding="utf-8")
    assert host_env.check(str(path)) == 0
    err = capsys.readouterr().err
    assert "EREGION_PROTECTED_IDENTITIES contains 1 entries that are not object IDs" in err
    assert "cannot read" in err and NEVER_TARGET_SOURCES["EREGION_PROTECTED_IDENTITIES"] in err
    assert "fake-" not in err and H0_OID not in err
    assert "EREGION_OPERATOR_OBJECT_ID" not in err and "EREGION_IDENTITY_EXECUTOR_CLIENT_ID" not in err


# ── CAN2 (#605) : l'appid du canari azurerm, à la watch et à la console ─────────────────────
CANARY_APP = "00000000-0000-0000-0000-00000000ca17"     # placeholder, never a real id


def test_the_canary_s_appid_reaches_the_watch_and_the_console_alone():
    """The bench's copy of nsg-change-outside-glorfindel takes it from the watch's environment; the
    console shows the rules as the watch loads them. Copied from the operator's environment into
    host.env like the rest; neither the bot nor the injectors receive it."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key", "EREGION_RULE_CANARY_APPID": CANARY_APP}
    dotenv = host_env.host_env(operator)
    assert dotenv["EREGION_RULE_CANARY_APPID"] == CANARY_APP
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    assert {s for s, e in rendered.items() if CANARY_APP in e.values()} == {"watch", "war-room"}
    assert "EREGION_RULE_CANARY_APPID" not in host_env.host_env({k: v for k, v in operator.items()
                                                                 if k != "EREGION_RULE_CANARY_APPID"})


RESTORER = "00000000-0000-0000-0000-0000000e5701"     # REC1: placeholder, never a real id


def test_the_restoring_principals_reach_the_watch_alone():
    """REC1 (#668): the watch compares the activity log's callers with them (recovery_watch.py):
    copied from the operator's environment into host.env like the rest; no other service gets them."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key",
                "GLORFINDEL_RESTORE_PRINCIPALS": RESTORER}
    dotenv = host_env.host_env(operator)
    assert dotenv["GLORFINDEL_RESTORE_PRINCIPALS"] == RESTORER
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    assert {s for s, e in rendered.items() if RESTORER in e.values()} == {"watch"}


@pytest.mark.parametrize("value, said", [
    (CANARY_APP, False), (f'"{CANARY_APP}"', False), ("", False),
    ("fake-not-a-guid", True), (CANARY_APP + "0", True),
])
def test_check_says_a_canary_appid_that_is_no_guid_never_its_value(tmp_path, capsys, value, said):
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n"
                    f"EREGION_OPERATOR_OBJECT_ID={OPERATOR_OID}\nEREGION_PROTECTED_IDENTITIES={H0_OID}\n"
                    f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID={EXECUTOR_APP}\n"
                    f"EREGION_RULE_CANARY_APPID={value}\n", encoding="utf-8")
    assert host_env.check(str(path)) == 0                      # never refused
    err = capsys.readouterr().err
    assert ("EREGION_RULE_CANARY_APPID is not a GUID" in err) is said
    assert "fake-" not in err and (not value or value not in err)


# ── MID1 (#981) : le principal « Managed Service Identity » du tenant, à la watch seule ──────
MSI_ACTOR = "00000000-0000-0000-0000-00000000f001"     # placeholder, never a real id


def test_the_msi_principal_reaches_the_watch_alone():
    """Entra's adapter reads it in the watch's environment (entra_msi.actor_id): copied from the
    operator's environment into host.env like the rest; no other service gets it."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key",
                "EREGION_ENTRA_MSI_ACTOR_ID": MSI_ACTOR}
    dotenv = host_env.host_env(operator)
    assert dotenv["EREGION_ENTRA_MSI_ACTOR_ID"] == MSI_ACTOR
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    assert {s for s, e in rendered.items() if MSI_ACTOR in e.values()} == {"watch"}
    assert "EREGION_ENTRA_MSI_ACTOR_ID=" in (HOST / "host.env.example").read_text()


@pytest.mark.parametrize("value, refused", [
    (MSI_ACTOR, False), (MSI_ACTOR.upper(), False), (f'"{MSI_ACTOR}"', False), ("", False),
    ("Managed-Service-Identity", True), (MSI_ACTOR + "0", True), (f"{MSI_ACTOR},{OPERATOR_OID}", True),
])
def test_check_refuses_an_msi_principal_that_is_no_object_id_never_its_value(tmp_path, capsys, value, refused):
    """MID1: `--check` (make imladris-push) accepts the variable — a GUID, quoted or not, or empty — and
    refuses a value that is no object id, the variable named, never the value."""
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n"
                    f"EREGION_OPERATOR_OBJECT_ID={OPERATOR_OID}\nEREGION_PROTECTED_IDENTITIES={H0_OID}\n"
                    f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID={EXECUTOR_APP}\n"
                    f"EREGION_ENTRA_MSI_ACTOR_ID={value}\n", encoding="utf-8")
    if refused:
        with pytest.raises(SystemExit) as exc:
            host_env.check(str(path))
        said = str(exc.value)
        assert "EREGION_ENTRA_MSI_ACTOR_ID is no object id" in said and value not in said
        # The way back is the README's step that writes the id by the shell — never a command that prints it.
        assert "“Le principal Managed Service Identity (MID1)”" in said and "az ad sp list --filter" in said
        assert "az ad sp show" not in said
    else:
        assert host_env.check(str(path)) == 0
        assert "EREGION_ENTRA_MSI_ACTOR_ID" not in capsys.readouterr().err


def test_main_refuses_an_msi_principal_that_is_no_object_id(tmp_path, monkeypatch):
    for k in list(host_env.COPIED):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    monkeypatch.setenv("EREGION_ENTRA_MSI_ACTOR_ID", "fake-not-an-id")
    with pytest.raises(SystemExit) as exc:
        host_env.main(str(tmp_path / "a.env"))
    assert "EREGION_ENTRA_MSI_ACTOR_ID" in str(exc.value) and "fake-" not in str(exc.value)
    assert not (tmp_path / "a.env").exists()




def test_orodruin_s_identity_reaches_the_watch_alone():
    """SLF2 (#1010): the watch reads it (own_channel.of_env) to set Orodruin's writes in its exercise
    channel aside — copied into host.env like the rest; no other service gets it."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key",
                "EREGION_ORODRUIN_PRINCIPAL_ID": ORODRUIN_OID}
    dotenv = host_env.host_env(operator)
    assert dotenv["EREGION_ORODRUIN_PRINCIPAL_ID"] == ORODRUIN_OID
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    assert {s for s, e in rendered.items() if ORODRUIN_OID in e.values()} == {"watch"}
    assert "EREGION_ORODRUIN_PRINCIPAL_ID=" in (HOST / "host.env.example").read_text()
    readme = (HOST / "README.md").read_text()
    assert "**L'identité d'Orodruin (SLF2)**" in readme
    assert "terraform -chdir=infra/orodruin output -no-color -raw principal_id" in readme


@pytest.mark.parametrize("value, refused", [
    (ORODRUIN_OID, False), (ORODRUIN_OID.upper(), False), (f'"{ORODRUIN_OID}"', False), ("", False),
    ("not-an-object-id", True), (ORODRUIN_OID + "0", True), (f"{ORODRUIN_OID},{OPERATOR_OID}", True),
])
def test_check_refuses_an_orodruin_identity_that_is_no_object_id_never_its_value(tmp_path, capsys, value, refused):
    """SLF2: `--check` (make imladris-push) accepts the variable — a GUID, quoted or not, or empty — and
    refuses a value that is no object id, the variable named, never the value."""
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n"
                    f"EREGION_OPERATOR_OBJECT_ID={OPERATOR_OID}\nEREGION_PROTECTED_IDENTITIES={H0_OID}\n"
                    f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID={EXECUTOR_APP}\n"
                    f"EREGION_ORODRUIN_PRINCIPAL_ID={value}\n", encoding="utf-8")
    if refused:
        with pytest.raises(SystemExit) as exc:
            host_env.check(str(path))
        said = str(exc.value)
        assert "EREGION_ORODRUIN_PRINCIPAL_ID is no object id" in said and value not in said
        assert "“L'identité d'Orodruin (SLF2)”" in said
    else:
        assert host_env.check(str(path)) == 0
        assert "EREGION_ORODRUIN_PRINCIPAL_ID" not in capsys.readouterr().err


def test_main_refuses_an_orodruin_identity_that_is_no_object_id(tmp_path, monkeypatch):
    for k in list(host_env.COPIED):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    monkeypatch.setenv("EREGION_ORODRUIN_PRINCIPAL_ID", "fake-not-an-id")
    with pytest.raises(SystemExit) as exc:
        host_env.main(str(tmp_path / "a.env"))
    assert "EREGION_ORODRUIN_PRINCIPAL_ID" in str(exc.value) and "fake-" not in str(exc.value)
    assert not (tmp_path / "a.env").exists()


def test_main_reads_the_list_as_the_watch_receives_it(tmp_path, monkeypatch, capsys):
    """Review 5b: `terraform output` without `-raw` gives the list quoted — what compose unwraps.
    Written unwrapped, it is neither refused nor said as a typo, and the watch reads it whole."""
    from eregion_core.never_target import NeverTarget

    for k in list(host_env.COPIED):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    _never_target_env(monkeypatch)
    monkeypatch.setenv("EREGION_PROTECTED_IDENTITIES", f'"{ORODRUIN_OID},{H0_OID}"')
    assert host_env.main(str(tmp_path / "a.env")) == 0
    assert capsys.readouterr().err == ""
    written = host_env.read_env(tmp_path / "a.env")
    assert written["EREGION_PROTECTED_IDENTITIES"] == f"{ORODRUIN_OID},{H0_OID}"
    never = NeverTarget.from_env({k: written[k] for k in NEVER_TARGET_ENV})
    assert never.refusal() == "" and never.covers(ORODRUIN_OID) and never.covers(H0_OID)


# ── NT1, review: nothing a value carries is injected into host.env ──────────────────────────
# Measured by the review with `docker compose config`: a line break in a value adds variables
# compose reads (the signed queue switched on, with a key from that value); a quote left open
# makes compose refuse the whole file — no service starts on H0. Every copied value, not only
# the list's.
_INJECTED = f"{H0_OID}\nEREGION_ACTION_QUEUE=1\nEREGION_QUEUE_KEYS=console:fake-planted-key"


@pytest.mark.parametrize("name, value, held", [
    ("EREGION_PROTECTED_IDENTITIES", _INJECTED, "a line break"),
    ("EREGION_PROTECTED_IDENTITIES", f"{H0_OID}\rEREGION_ACTION_QUEUE=1", "a carriage return"),
    ("GLORFINDEL_WEBHOOK_URL", 'https://example.invalid/fake-hook"', "a quote"),
    ("DISCORD_CHANNEL_ID", '"', "a quote"),
    ("EREGION_OPERATOR_OBJECT_ID", f"'{OPERATOR_OID}", "a quote"),
    # Second review: unwrapped, `'a$HOME'` is written `a$HOME`, which compose interpolates.
    ("DISCORD_CHANNEL_ID", "'fake-a$HOME'", "a dollar sign"),
    ("GLORFINDEL_WEBHOOK_URL", "https://example.invalid/fake-${HOME}", "a dollar sign"),
    ("EREGION_OPERATOR_OBJECT_ID", f"{OPERATOR_OID}\\", "a backslash"),
], ids=["line-break", "carriage-return", "quote-inside", "quote-alone", "single-quote-open",
        "dollar-in-quotes", "dollar", "backslash"])
def test_host_env_refuses_a_value_that_would_inject_into_host_env(tmp_path, monkeypatch, name, value, held):
    """M4230–M4232, M4234, M4243, M4244: refused — the variable named, never its value — and
    nothing written. Refusing a value badly written is not refusing an absent one: the list's
    absence is still said."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key", **NEVER_TARGET_ENV,
                name: value}
    with pytest.raises(SystemExit) as exc:
        host_env.host_env(operator)
    message = str(exc.value)
    assert message.startswith(f"{name} holds") and held in message
    assert "fake-" not in message and H0_OID not in message and OPERATOR_OID not in message
    assert "HOME" not in message
    for k in list(host_env.COPIED):
        monkeypatch.delenv(k, raising=False)
    for k, v in operator.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(SystemExit):
        host_env.main(str(tmp_path / "host.env"))
    assert not (tmp_path / "host.env").exists()


def test_host_env_writes_a_sane_value_and_unwraps_one_pair_of_quotes():
    """A sane value passes as it is (a URL with its ?, & and =); one pair of quotes around a value
    is what compose removes: written without it, the same value reaches the watch."""
    url = "https://example.invalid/api/webhooks/1/fake-x?wait=true&a=b"
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key", **NEVER_TARGET_ENV,
                "GLORFINDEL_WEBHOOK_URL": url, "DISCORD_CHANNEL_ID": "'123'"}
    out = host_env.host_env(operator)
    assert out["GLORFINDEL_WEBHOOK_URL"] == url and out["DISCORD_CHANNEL_ID"] == "123"
    assert {k: out[k] for k in NEVER_TARGET_ENV} == NEVER_TARGET_ENV


_OPEN, _ESCAPE = "opens a quote it never closes", "holds a backslash inside quotes"


@pytest.mark.parametrize("line, refused, why", [
    ('EREGION_PROTECTED_IDENTITIES="\n', "EREGION_PROTECTED_IDENTITIES", _OPEN),
    (f'EREGION_OPERATOR_OBJECT_ID="{OPERATOR_OID}\n', "EREGION_OPERATOR_OBJECT_ID", _OPEN),
    ("GLORFINDEL_WEBHOOK_URL='https://example.invalid/fake-hook\n", "GLORFINDEL_WEBHOOK_URL", _OPEN),
    # Second review, measured: compose reads `\"` as an escaped quote — the value never closes;
    # followed by another line, compose takes it into the value (READ_ONLY arrives empty).
    ('EREGION_PROTECTED_IDENTITIES="fake-abc\\"\n', "EREGION_PROTECTED_IDENTITIES", _ESCAPE),
    ('EREGION_PROTECTED_IDENTITIES="fake-abc\\"\nGLORFINDEL_READ_ONLY=1"\n', "EREGION_PROTECTED_IDENTITIES",
     _ESCAPE),
    ("DISCORD_CHANNEL_ID='fake-a\\'\n", "DISCORD_CHANNEL_ID", _ESCAPE),
    # Closed, a « # » inside quotes and a comment after them: compose reads both.
    ('GLORFINDEL_WEBHOOK_URL="https://example.invalid/fake-x#y"\n', None, None),
    (f'EREGION_OPERATOR_OBJECT_ID="{OPERATOR_OID}"   # note\n', None, None),
    ("DISCORD_CHANNEL_ID=123\n", None, None),
], ids=["quote-alone", "double-open", "single-open", "escaped-close", "escaped-then-a-line",
        "single-escaped", "closed-with-hash", "closed-then-comment", "sane"])
def test_check_refuses_a_quote_its_line_never_closes(tmp_path, capsys, line, refused, why):
    """M4233, M4242: compose refuses a whole host.env with a quoted value left open (« unterminated
    quoted value », measured), and reads a backslash inside quotes as an escape: `--check` refuses
    both before the push — the variable named, never the value; a closed one, or none, passes."""
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n" + line, encoding="utf-8")
    if refused is None:
        assert host_env.check(str(path)) == 0
        return
    with pytest.raises(SystemExit) as exc:
        host_env.check(str(path))
    message = str(exc.value)
    assert f"{refused} {why}" in message
    assert "fake-" not in message and OPERATOR_OID not in message


def test_the_example_names_each_never_target_variable_and_its_source():
    """host.env.example carries the three, empty, each one's Terraform output written above it."""
    lines = (HOST / "host.env.example").read_text(encoding="utf-8").splitlines()
    values = host_env.read_env(HOST / "host.env.example")
    for name, source in NEVER_TARGET_SOURCES.items():
        assert values.get(name) == "", name
        at = lines.index(f"{name}=")
        above = []                                   # the comment lines just above it
        while at > 0 and lines[at - 1].startswith("#"):
            at -= 1
            above.insert(0, lines[at].lstrip("# "))
        comment = " ".join(above)
        assert source.rsplit(" ", 1)[1] in comment, name           # its Terraform output, named
        if name == "EREGION_PROTECTED_IDENTITIES":
            assert "identity_executor_object_id" in comment         # the executor's principal too


@pytest.mark.parametrize("dotenv", [
    {"GLORFINDEL_WARROOM_TOKEN": "fake-h0-token"},                 # H0's host.env, before UI-1c
    {"EREGION_CONSOLE_TOKEN": "fake-h0-token"},                    # a new host's
    {"EREGION_CONSOLE_TOKEN": "", "GLORFINDEL_WARROOM_TOKEN": "fake-h0-token"},
])
def test_either_name_of_the_token_reaches_the_console_through_compose(monkeypatch, dotenv):
    """UI-1c: no forced rename. Rendered as compose renders it, the console's environment
    gives `console_token()` the host.env's token under either name — and no other container
    receives it."""
    from eregion_console import api

    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    for name in ("EREGION_CONSOLE_TOKEN", "GLORFINDEL_WARROOM_TOKEN"):
        monkeypatch.setenv(name, rendered["war-room"][name])
    assert api.console_token() == "fake-h0-token"
    assert not [s for s in ("watch", "bot") if "fake-h0-token" in rendered[s].values()]


def test_host_env_warns_when_nobody_may_press_the_buttons(tmp_path, monkeypatch, capsys):
    for k in list(host_env.COPIED):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "bot")
    _never_target_env(monkeypatch)                     # NT1: the list given, nothing else said
    host_env.main(str(tmp_path / "a.env"))
    assert "fail closed" in capsys.readouterr().err
    monkeypatch.setenv("DISCORD_ALLOWED_USERS", "111")
    host_env.main(str(tmp_path / "b.env"))
    assert capsys.readouterr().err == ""
    assert "DISCORD_ALLOWED_USERS=111" in (tmp_path / "b.env").read_text()


_ESC = {"resource_id": "/x/vm", "action": "isolate_vm", "escalation_type": "mode_hold",
        "reason": "held", "run_id": "r"}


def _discord_env(monkeypatch, **env):
    for k in ("DISCORD_BOT_TOKEN", "GLORFINDEL_DISCORD_BOT", "DISCORD_CHANNEL_ID", "GLORFINDEL_WEBHOOK_URL"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)


@pytest.mark.parametrize("env, to_webhook", [
    # H0: the watch has the channel and GLORFINDEL_DISCORD_BOT=1 (compose), not the token.
    ({"GLORFINDEL_DISCORD_BOT": "1", "DISCORD_CHANNEL_ID": "42"}, False),
    # Outside compose (docker run, a local shell): the token itself.
    ({"DISCORD_BOT_TOKEN": "t", "DISCORD_CHANNEL_ID": "42"}, False),
    # A channel without a token runs no bot: the webhook posts (review of M-3).
    ({"DISCORD_CHANNEL_ID": "42"}, True),
    ({"DISCORD_CHANNEL_ID": "42", "GLORFINDEL_DISCORD_BOT": ""}, True),
    # A token without a channel: the bot refuses to start (bot.run) — the webhook posts.
    ({"GLORFINDEL_DISCORD_BOT": "1"}, True),
    ({}, True),
])
def test_the_watch_leaves_the_cards_to_the_bot_only_when_a_bot_runs(monkeypatch, env, to_webhook):
    """The watch no longer receives DISCORD_BOT_TOKEN: compose tells it the token is set
    (GLORFINDEL_DISCORD_BOT), and the bot needs its channel too. Otherwise every card would
    also go to the webhook — or, with a channel alone, go nowhere."""
    from glorfindel import escalations

    posted = []
    monkeypatch.setattr("requests.post", lambda url, **kw: posted.append(url))
    _discord_env(monkeypatch, GLORFINDEL_WEBHOOK_URL="https://hook.example/x", **env)
    escalations._notify(dict(_ESC))
    assert posted == (["https://hook.example/x"] if to_webhook else [])


def _watch_banner(monkeypatch):
    """`glorfindel watch`'s startup banner, up to its permission regime (a fake agent in
    human_only stops it there): no Azure, no model, no loop."""
    import io
    from types import SimpleNamespace

    from click.testing import CliRunner
    from rich.console import Console

    from glorfindel import cli

    class _Stop(Exception):
        pass

    def _stop():
        raise _Stop

    class _Agent:
        def __init__(self, **kw):
            self.autonomy = SimpleNamespace(default="human_only", assets=[])
            self.config_error = ""
            self.connector = SimpleNamespace(permission_mode=_stop)

    monkeypatch.setattr("glorfindel.agent.GlorfindelAgent", _Agent)
    monkeypatch.setenv("GLORFINDEL_DEBUG", "1")       # the CLI re-raises _Stop as it is
    out = io.StringIO()
    monkeypatch.setattr(cli, "console", Console(file=out, width=200))
    with CliRunner().isolated_filesystem():
        Path("runs").mkdir()
        res = CliRunner().invoke(cli.cli, ["watch", "runs", "--dry-run"])
    assert isinstance(res.exception, _Stop), res.output
    return out.getvalue()


@pytest.mark.parametrize("env, warned", [
    ({"DISCORD_CHANNEL_ID": "42"}, True),          # a channel alone alerts no one: said
    ({}, True),
    ({"GLORFINDEL_DISCORD_BOT": "1", "DISCORD_CHANNEL_ID": "42"}, False),
    ({"DISCORD_CHANNEL_ID": "42", "GLORFINDEL_WEBHOOK_URL": "https://hook.example/x"}, False),
])
def test_the_watch_says_when_no_escalation_reaches_anyone(monkeypatch, env, warned):
    """An escalation always goes somewhere, or the watch says it does not."""
    _discord_env(monkeypatch, **env)
    banner = _watch_banner(monkeypatch)
    assert ("no alerting configured" in banner) is warned, banner


def test_empty_service_principal_vars_leave_room_for_the_managed_identity():
    """docker compose passes AZURE_CLIENT_ID="" on the hosted VM: azure-identity then builds
    ClientSecretCredential("") and never reaches the managed identity (measured, 16/10)."""
    from glorfindel.cli import _drop_empty_service_principal_env

    environ = {"AZURE_CLIENT_ID": "", "AZURE_CLIENT_SECRET": " ", "AZURE_TENANT_ID": "",
               "AZURE_SUBSCRIPTION_ID": "sub"}
    assert _drop_empty_service_principal_env(environ) == [
        "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_TENANT_ID"]
    assert environ == {"AZURE_SUBSCRIPTION_ID": "sub"}

    real = {"AZURE_CLIENT_ID": "app", "AZURE_CLIENT_SECRET": "s", "AZURE_TENANT_ID": "t"}
    assert _drop_empty_service_principal_env(real) == [] and len(real) == 3


def test_empty_vars_no_longer_break_the_credential_chain(monkeypatch):
    from azure.identity import EnvironmentCredential

    from glorfindel.cli import _drop_empty_service_principal_env

    for k in ("AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_TENANT_ID"):
        monkeypatch.setenv(k, "")
    import os
    _drop_empty_service_principal_env(os.environ)
    EnvironmentCredential()  # raised ValueError("client_id should be …") before


def test_check_holds_the_configurations_flag_and_the_files_mounts_together():
    """CFG5 (#1319), FS1f (#1600): the configuration's flag reads « 1 » only, never with the action queue off; the
    file's mounts are compose's defaults whatever the flag (the watch rw, the console ro) — the old ones set by
    hand (the watch ro: every mode refused; the console rw: a writer left) said before the push."""
    on = {"EREGION_CONFIG_QUEUE": "1", "EREGION_ACTION_QUEUE": "1"}
    assert host_env.config_queue_problems({}) == []
    assert host_env.config_queue_problems(on) == []
    assert host_env.config_queue_problems({"EREGION_CONFIG_WATCH_MOUNT": "rw", "EREGION_CONFIG_CONSOLE_MOUNT": "ro"}) == []
    assert host_env.config_queue_problems({**on, "EREGION_ACTION_QUEUE": ""}) == []     # FSD1: the queue's default
    assert len(host_env.config_queue_problems({**on, "EREGION_ACTION_QUEUE": "0"})) == 1
    old = {"EREGION_CONFIG_WATCH_MOUNT": "ro", "EREGION_CONFIG_CONSOLE_MOUNT": "rw"}    # CFG5's defaults
    assert len(host_env.config_queue_problems(old)) == 2
    for env in ({}, on):
        said = host_env.config_queue_problems({**env, "EREGION_CONFIG_CONSOLE_MOUNT": "rw"})
        assert len(said) == 1 and said[0].startswith("EREGION_CONFIG_CONSOLE_MOUNT='rw': ro"), said
        said = host_env.config_queue_problems({**env, "EREGION_CONFIG_WATCH_MOUNT": "ro"})
        assert len(said) == 1 and said[0].startswith("EREGION_CONFIG_WATCH_MOUNT='ro': rw"), said
    assert host_env.config_queue_problems({"EREGION_CONFIG_QUEUE": "yes"})[0].startswith("EREGION_CONFIG_QUEUE=")
    example = (HOST / "host.env.example").read_text(encoding="utf-8")
    for var in (*on, *host_env.CONFIG_MOUNTS):
        assert f"\n{var}=\n" in example, var


# ── INJ1 (#1586): Orodruin's identity for the lift, from the operator's environment to the watch ──
INJECTOR_OID = "00000000-0000-0000-0000-0000000000c1"   # placeholder, never a real id
_PIN = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="           # bytes 0..31: no one's key
# What an Imladris in place holds, written by hand over the weeks (fake values): what neither
# make imladris-env nor make imladris-env-injector may lose — a quoted value, a comment, a blank line,
# a value with « = » and a trailing comment kept as they are.
_IN_PLACE = ("# host.env of an Imladris in place (fake values)\n"
             "AZURE_SUBSCRIPTION_ID=sub\n"
             "EREGION_CONSOLE_TOKEN=fake-console-token-drawn-once\n"
             "ANTHROPIC_API_KEY=fake-key\n"
             f"EREGION_OPERATOR_OBJECT_ID={OPERATOR_OID}\n"
             f"EREGION_PROTECTED_IDENTITIES=\"{ORODRUIN_OID},{H0_OID}\"\n"
             f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID={EXECUTOR_APP}\n"
             "\n"
             "# the signed queue, by hand (FS1)\n"
             "EREGION_ACTION_QUEUE=1\n"
             f"EREGION_QUEUE_KEYS=console=ed25519:{_PIN},bot=ed25519:{_PIN}   # two keys, public\n"
             "EREGION_WATCH_KEY=fake-watch-key\n"
             "EREGION_HARNESS_KEY=fake-harness-key\n"
             f"EREGION_IDENTITY_TENANT_ID={STRANGER}\n"
             "GLORFINDEL_READ_ONLY=1\n")


def _operator_env(monkeypatch, **extra):
    for k in list(host_env.COPIED):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    for k, v in extra.items():
        monkeypatch.setenv(k, v)


def test_orodruin_s_identity_for_the_lift_reaches_the_watch_alone():
    """INJ1: copied from the operator's environment into host.env like GLORFINDEL_RESTORE_PRINCIPALS, received
    by the watch alone (LEV3 reads it there, lift.injector_principals); absent, nothing written."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key",
                "GLORFINDEL_INJECTOR_PRINCIPALS": INJECTOR_OID}
    dotenv = host_env.host_env(operator)
    assert dotenv["GLORFINDEL_INJECTOR_PRINCIPALS"] == INJECTOR_OID
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    assert {s for s, e in rendered.items() if INJECTOR_OID in e.values()} == {"watch"}
    assert rendered["watch"]["GLORFINDEL_INJECTOR_PRINCIPALS"] == INJECTOR_OID
    absent = host_env.host_env({k: v for k, v in operator.items() if k != "GLORFINDEL_INJECTOR_PRINCIPALS"})
    assert "GLORFINDEL_INJECTOR_PRINCIPALS" not in absent
    assert "\nGLORFINDEL_INJECTOR_PRINCIPALS=\n" in (HOST / "host.env.example").read_text(encoding="utf-8")


_INJECTOR_CASES = [
    (INJECTOR_OID, False), (INJECTOR_OID.upper(), False), (f'"{INJECTOR_OID}"', False), ("", False),
    (f"{INJECTOR_OID},{ORODRUIN_OID}", False), (f"{INJECTOR_OID}, {ORODRUIN_OID}", False),
    ("fake-not-an-id", True), (INJECTOR_OID + "0", True), (f"{INJECTOR_OID},fake-not-an-id", True),
    (",", True), (f"{INJECTOR_OID};{ORODRUIN_OID}", True), (INJECTOR_OID[:-1], True),
]


@pytest.mark.parametrize("value, refused", _INJECTOR_CASES)
def test_check_refuses_an_injector_list_that_is_no_object_ids_never_its_value(tmp_path, capsys, value, refused):
    """INJ1: `--check` (make imladris-push, make imladris-env-injector) reads the list as LEV3 does — split on
    commas, each entry stripped — and refuses one entry that is no GUID, the variable named, never the value."""
    path = tmp_path / "host.env"
    path.write_text(_IN_PLACE + f"GLORFINDEL_INJECTOR_PRINCIPALS={value}\n", encoding="utf-8")
    if refused:
        with pytest.raises(SystemExit) as exc:
            host_env.check(str(path))
        said = str(exc.value)
        assert "GLORFINDEL_INJECTOR_PRINCIPALS is no list of object ids" in said and "fake-" not in said
        assert (len(value) < 2 or value not in said) and "make orodruin-principal" in said
    else:
        assert host_env.check(str(path)) == 0
        assert "GLORFINDEL_INJECTOR_PRINCIPALS" not in capsys.readouterr().err


@pytest.mark.parametrize("value, refused", _INJECTOR_CASES)
def test_main_writes_the_injector_list_or_refuses_it_writing_nothing(tmp_path, monkeypatch, value, refused):
    _operator_env(monkeypatch, GLORFINDEL_INJECTOR_PRINCIPALS=value)
    _never_target_env(monkeypatch)
    dst = tmp_path / "a.env"
    if refused:
        with pytest.raises(SystemExit) as exc:
            host_env.main(str(dst))
        assert "GLORFINDEL_INJECTOR_PRINCIPALS" in str(exc.value) and "fake-" not in str(exc.value)
        assert not dst.exists()
        return
    assert host_env.main(str(dst)) == 0
    written = host_env.read_env(dst)
    if value:
        assert written["GLORFINDEL_INJECTOR_PRINCIPALS"] == value.strip('"')
    else:
        assert "GLORFINDEL_INJECTOR_PRINCIPALS" not in written
    assert host_env.check(str(dst)) == 0


def test_main_never_touches_a_host_env_in_place_and_says_the_gesture_that_adds(tmp_path, monkeypatch):
    """INJ1, measured: make imladris-env refuses an existing host.env — every byte kept — so the gesture
    loses nothing; it says how to add Orodruin's identity there without rewriting the file."""
    _operator_env(monkeypatch, GLORFINDEL_INJECTOR_PRINCIPALS=INJECTOR_OID)
    dst = tmp_path / "host.env"
    dst.write_bytes(_IN_PLACE.encode())
    with pytest.raises(SystemExit) as exc:
        host_env.main(str(dst))
    assert dst.read_bytes() == _IN_PLACE.encode()
    said = str(exc.value)
    assert "nothing written" in said and "make imladris-env-injector" in said
    assert "fake-" not in said and INJECTOR_OID not in said


def test_written_whole_again_a_host_env_would_lose_its_lines_written_by_hand(tmp_path, monkeypatch):
    """INJ1, the measure behind --add: what make imladris-env writes is the operator's environment, never what
    an Imladris in place holds — the console's token is drawn again and the lines written by hand are gone."""
    _operator_env(monkeypatch, GLORFINDEL_INJECTOR_PRINCIPALS=INJECTOR_OID)
    _never_target_env(monkeypatch)
    fresh, old = tmp_path / "fresh.env", tmp_path / "old.env"
    assert host_env.main(str(fresh)) == 0
    old.write_text(_IN_PLACE, encoding="utf-8")
    was, now = host_env.read_env(old), host_env.read_env(fresh)
    assert now["EREGION_CONSOLE_TOKEN"] != was["EREGION_CONSOLE_TOKEN"]
    lost = {"EREGION_QUEUE_KEYS", "EREGION_WATCH_KEY", "EREGION_HARNESS_KEY", "EREGION_IDENTITY_TENANT_ID"}
    assert not lost & set(now) and lost <= set(was)
    # FSD1: and the queue turned off (FS1e: no gesture yet) — a first Imladris's host.env, never one in place.
    assert was["EREGION_ACTION_QUEUE"] == "1" and now["EREGION_ACTION_QUEUE"] == "0"


def _add(tmp_path, monkeypatch, capsys, value, text=_IN_PLACE, mode=0o640):
    _operator_env(monkeypatch)
    if value is not None:
        monkeypatch.setenv("GLORFINDEL_INJECTOR_PRINCIPALS", value)
    dst = tmp_path / "host.env"
    dst.write_bytes(text.encode())
    dst.chmod(mode)
    try:
        rc = host_env.add("GLORFINDEL_INJECTOR_PRINCIPALS", str(dst))
    finally:
        out = capsys.readouterr()
    return dst, rc, out


def test_add_appends_the_one_line_and_keeps_every_other_byte(tmp_path, monkeypatch, capsys):
    """INJ1: make imladris-env-injector on an Imladris in place — the line appended, the file before it kept
    to the byte (token, queue keys, identity's lines, comments, quotes), its mode kept; then --check passes.
    Said: the key, never the value."""
    dst, rc, out = _add(tmp_path, monkeypatch, capsys, INJECTOR_OID)
    assert rc == 0
    assert dst.read_bytes() == (_IN_PLACE + f"GLORFINDEL_INJECTOR_PRINCIPALS={INJECTOR_OID}\n").encode()
    assert oct(dst.stat().st_mode & 0o777) == "0o640"
    assert host_env.check(str(dst)) == 0
    assert "GLORFINDEL_INJECTOR_PRINCIPALS added" in out.out and INJECTOR_OID not in out.out + out.err
    assert [p.name for p in tmp_path.iterdir()] == ["host.env"]       # nothing left beside it


def test_add_replaces_the_line_in_place_and_drops_its_later_ones(tmp_path, monkeypatch, capsys):
    """INJ1: the key there already — its first line replaced where it stands, any later one dropped (compose
    reads the last line of a key: a later stale one would win); a file without a last line break gets one."""
    head, tail = _IN_PLACE.split("EREGION_ACTION_QUEUE=1\n")
    text = (head + f"GLORFINDEL_INJECTOR_PRINCIPALS={ORODRUIN_OID}\nEREGION_ACTION_QUEUE=1\n" + tail
            + "GLORFINDEL_INJECTOR_PRINCIPALS=fake-stale\n# GLORFINDEL_INJECTOR_PRINCIPALS=kept, a comment")
    dst, rc, out = _add(tmp_path, monkeypatch, capsys, f'"{INJECTOR_OID}"', text=text)
    assert rc == 0 and "replaced" in out.out
    assert dst.read_text(encoding="utf-8") == (
        head + f"GLORFINDEL_INJECTOR_PRINCIPALS={INJECTOR_OID}\nEREGION_ACTION_QUEUE=1\n" + tail
        + "# GLORFINDEL_INJECTOR_PRINCIPALS=kept, a comment")
    assert host_env.read_env(dst)["GLORFINDEL_INJECTOR_PRINCIPALS"] == INJECTOR_OID
    dst.write_text(_IN_PLACE.rstrip("\n"), encoding="utf-8")
    assert host_env.add("GLORFINDEL_INJECTOR_PRINCIPALS", str(dst)) == 0
    assert dst.read_text(encoding="utf-8") == _IN_PLACE + f"GLORFINDEL_INJECTOR_PRINCIPALS={INJECTOR_OID}\n"


def test_add_keeps_a_crlf_file_to_the_byte(tmp_path, monkeypatch, capsys):
    """INJ1, review: a host.env in CRLF keeps its `\r` — read as bytes, no newline translation; the key's
    line replaced where it stands, every other line as it was."""
    crlf = _IN_PLACE.replace("\n", "\r\n")
    head, tail = crlf.split("EREGION_ACTION_QUEUE=1\r\n")
    text = head + "GLORFINDEL_INJECTOR_PRINCIPALS=fake-stale\r\nEREGION_ACTION_QUEUE=1\r\n" + tail
    dst, rc, out = _add(tmp_path, monkeypatch, capsys, INJECTOR_OID, text=text)
    assert rc == 0 and "replaced" in out.out
    assert dst.read_bytes() == (head + f"GLORFINDEL_INJECTOR_PRINCIPALS={INJECTOR_OID}\n"
                                + "EREGION_ACTION_QUEUE=1\r\n" + tail).encode()
    dst.write_bytes(crlf.encode())
    assert host_env.add("GLORFINDEL_INJECTOR_PRINCIPALS", str(dst)) == 0
    assert dst.read_bytes() == (crlf + f"GLORFINDEL_INJECTOR_PRINCIPALS={INJECTOR_OID}\n").encode()


def test_add_removes_a_leftover_and_never_writes_through_a_link(tmp_path, monkeypatch, capsys):
    """INJ1, review: the file beside host.env, left by an interrupted run (a SIGKILL before the rename) or
    planted as a link, is removed first — never written through, never left; the write then goes through."""
    outside = tmp_path / "outside"
    outside.write_text("untouched\n", encoding="utf-8")
    beside = tmp_path / host_env.ADD_TMP
    beside.symlink_to(outside)
    dst, rc, _ = _add(tmp_path, monkeypatch, capsys, INJECTOR_OID)
    assert rc == 0 and outside.read_text(encoding="utf-8") == "untouched\n"
    assert dst.read_bytes() == (_IN_PLACE + f"GLORFINDEL_INJECTOR_PRINCIPALS={INJECTOR_OID}\n").encode()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["host.env", "outside"]
    beside.write_text("fake-leftover\n", encoding="utf-8")
    assert host_env.add("GLORFINDEL_INJECTOR_PRINCIPALS", str(dst)) == 0
    assert not beside.exists() and oct(dst.stat().st_mode & 0o777) == "0o640"



def _short_writes(monkeypatch, starts: bytes, then: str) -> None:
    """os.write as a disk nearly full gives it (ATW1, #1608), on the file whose bytes start with `starts`
    alone (any other descriptor written as usual): a write(2) takes fewer bytes than asked, without an error.
    `then`: "chunks" — five bytes at most each time, every byte written in the end; "zero" — half of the
    first write taken, the next ones none (0 returned); "enospc" — half, then ENOSPC."""
    import errno
    real, held = os.write, set()

    def write(fd, data):
        data = bytes(data)
        if fd not in held and not data.startswith(starts):
            return real(fd, data)
        if then == "chunks":
            held.add(fd)
            return real(fd, data[:5])
        if fd not in held:
            held.add(fd)
            return real(fd, data[:len(data) // 2])
        if then == "zero":
            return 0
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(host_env.os, "write", write)


def test_add_writes_every_byte_through_short_writes(tmp_path, monkeypatch, capsys):
    """ATW1 (#1608): a write(2) may take fewer bytes than asked, without an error — the rest written after
    it, until the last byte: host.env whole, its mode kept, nothing left beside it."""
    _short_writes(monkeypatch, b"# host.env of an Imladris in place", "chunks")
    dst, rc, _ = _add(tmp_path, monkeypatch, capsys, INJECTOR_OID)
    assert rc == 0
    assert dst.read_bytes() == (_IN_PLACE + f"GLORFINDEL_INJECTOR_PRINCIPALS={INJECTOR_OID}\n").encode()
    assert oct(dst.stat().st_mode & 0o777) == "0o640"
    assert [p.name for p in tmp_path.iterdir()] == ["host.env"]


@pytest.mark.parametrize("then", ["zero", "enospc"])
def test_a_short_write_never_leaves_host_env_cut_short(tmp_path, monkeypatch, capsys, then):
    """ATW1 (#1608): half of host.env written, then nothing more (a write that takes 0 bytes, or ENOSPC) —
    --add raises; host.env stays as it was to the byte, its mode kept, nothing left beside it (the lines
    written by hand are what the gesture keeps: a cut file renamed over it would lose them)."""
    _short_writes(monkeypatch, b"# host.env of an Imladris in place", then)
    with pytest.raises(OSError):
        _add(tmp_path, monkeypatch, capsys, INJECTOR_OID)
    dst = tmp_path / "host.env"
    assert dst.read_bytes() == _IN_PLACE.encode()
    assert oct(dst.stat().st_mode & 0o777) == "0o640"
    assert [p.name for p in tmp_path.iterdir()] == ["host.env"]


def test_the_file_written_beside_host_env_is_ignored_by_git(tmp_path):
    """INJ1, review: the repository is public, and the file --add writes beside host.env holds all of it until
    it is renamed — a SIGKILL there leaves it in the checkout. Read in a throwaway repository with the
    .gitignore of this tree (the mutation harness copies the tree without its .git)."""
    import shutil
    import subprocess
    if shutil.which("git") is None:
        pytest.skip("git needed")
    repo = tmp_path / "ignore"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    shutil.copy(HOST.parents[1] / ".gitignore", repo / ".gitignore")
    rel = f"infra/glorfindel-host/{host_env.ADD_TMP}"
    assert subprocess.run(["git", "check-ignore", "-q", rel], cwd=repo).returncode == 0
    assert HOST.name == "glorfindel-host" and HOST.parent.name == "infra"


@pytest.mark.parametrize("value, said", [
    (None, "is empty in your environment"), ("", "is empty in your environment"),
    ("fake-not-an-id", "is no list of object ids"), (f"{INJECTOR_OID},fake-x", "is no list of object ids"),
    (f"{INJECTOR_OID}\nEREGION_ACTION_QUEUE=1", "a line break"), (f"{INJECTOR_OID}$HOME", "a dollar sign"),
])
def test_add_refuses_and_writes_nothing(tmp_path, monkeypatch, capsys, value, said):
    with pytest.raises(SystemExit) as exc:
        _add(tmp_path, monkeypatch, capsys, value)
    assert said in str(exc.value) and "fake-" not in str(exc.value)
    assert (tmp_path / "host.env").read_bytes() == _IN_PLACE.encode()
    assert [p.name for p in tmp_path.iterdir()] == ["host.env"]


def test_add_writes_its_one_variable_into_an_existing_file_only(tmp_path, monkeypatch):
    _operator_env(monkeypatch, GLORFINDEL_INJECTOR_PRINCIPALS=INJECTOR_OID, EREGION_ACTION_QUEUE="1")
    dst = tmp_path / "host.env"
    with pytest.raises(SystemExit) as exc:
        host_env.add("GLORFINDEL_INJECTOR_PRINCIPALS", str(dst))
    assert "make imladris-env writes it whole" in str(exc.value) and not dst.exists()
    dst.write_text(_IN_PLACE, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        host_env.add("EREGION_ACTION_QUEUE", str(dst))
    assert ("--add writes GLORFINDEL_INJECTOR_PRINCIPALS, EREGION_INJECTOR_OBJECT_ID, EREGION_STRATUS_SUBSCRIPTION, "
            "EREGION_STRATUS_OBJECT_ID, EREGION_STRATUS_CLIENT_ID, EREGION_PROTECTED_SUBSCRIPTIONS, "
            "GLORFINDEL_RESTORE_PRINCIPALS only" in str(exc.value))   # WHO2, WSUB1, SUI5
    assert dst.read_text(encoding="utf-8") == _IN_PLACE


def test_the_makefile_adds_the_line_then_checks_the_file():
    """INJ1: make imladris-env-injector runs --add on HOST_ENV, then --check, as imladris-push does."""
    text = (HOST.parents[1] / "Makefile").read_text(encoding="utf-8")
    recipe = text.split("\nimladris-env-injector:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert recipe == [
        "\t@.venv/bin/python infra/glorfindel-host/host_env.py --add GLORFINDEL_INJECTOR_PRINCIPALS $(HOST_ENV)",
        "\t@.venv/bin/python infra/glorfindel-host/host_env.py --check $(HOST_ENV) >/dev/null"]


# ── SUI5 (#2164): the principals that restore, on an Imladris in place ──────────────────────
RESTORE_OID = "00000000-0000-0000-0000-0000000000d1"     # placeholders, never real ids
RESTORE_OID_2 = "00000000-0000-0000-0000-0000000000d2"


@pytest.mark.parametrize("value", [RESTORE_OID, f"{RESTORE_OID},{RESTORE_OID_2}", f'"{RESTORE_OID},{RESTORE_OID_2}"',
                                   f"'{RESTORE_OID}'", "fake-not-an-id"])
def test_add_writes_the_restore_principals_as_make_imladris_env_would(tmp_path, monkeypatch, capsys, value):
    """SUI5: `--add GLORFINDEL_RESTORE_PRINCIPALS` (make imladris-env-restore-principals) on an Imladris in place —
    its line the one make imladris-env writes for a new host.env from the same environment, to the byte, nothing
    more checked (the writing checks nothing more: the operator decides it); appended, every other byte kept;
    replaced where it stands the second time; --check passes; the key said, never the value."""
    _operator_env(monkeypatch, GLORFINDEL_RESTORE_PRINCIPALS=value)
    _never_target_env(monkeypatch)
    fresh = tmp_path / "fresh.env"
    assert host_env.main(str(fresh)) == 0
    line = next(raw for raw in fresh.read_text(encoding="utf-8").splitlines(keepends=True)
                if raw.startswith("GLORFINDEL_RESTORE_PRINCIPALS="))
    dst = tmp_path / "host.env"
    dst.write_text(_IN_PLACE, encoding="utf-8")
    capsys.readouterr()
    assert host_env.add("GLORFINDEL_RESTORE_PRINCIPALS", str(dst)) == 0
    assert dst.read_text(encoding="utf-8") == _IN_PLACE + line
    assert host_env.check(str(dst)) == 0
    out = capsys.readouterr()
    assert "GLORFINDEL_RESTORE_PRINCIPALS added" in out.out and value.strip("\"'") not in out.out + out.err
    head, tail = _IN_PLACE.split("EREGION_ACTION_QUEUE=1\n")
    dst.write_text(head + "GLORFINDEL_RESTORE_PRINCIPALS=fake-stale\nEREGION_ACTION_QUEUE=1\n" + tail, encoding="utf-8")
    assert host_env.add("GLORFINDEL_RESTORE_PRINCIPALS", str(dst)) == 0
    assert dst.read_text(encoding="utf-8") == head + line + "EREGION_ACTION_QUEUE=1\n" + tail
    assert "replaced" in capsys.readouterr().out


@pytest.mark.parametrize("value, said", [
    (None, "docs/glorfindel.md, REC1"), ("", "docs/glorfindel.md, REC1"),
    (f"{RESTORE_OID}\nEREGION_ACTION_QUEUE=1", "a line break"), (f"{RESTORE_OID}$HOME", "a dollar sign"),
])
def test_add_refuses_restore_principals_make_imladris_env_would_refuse_writing_nothing(tmp_path, monkeypatch, value,
                                                                                       said):
    """SUI5: empty in the operator's environment (its hint: REC1, never Orodruin's), or a value the writing refuses
    (`unsafe`) — refused, the variable named, never the value; host.env untouched, nothing left beside it."""
    _operator_env(monkeypatch)
    if value is not None:
        monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", value)
    dst = tmp_path / "host.env"
    dst.write_text(_IN_PLACE, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        host_env.add("GLORFINDEL_RESTORE_PRINCIPALS", str(dst))
    assert said in str(exc.value) and "GLORFINDEL_RESTORE_PRINCIPALS" in str(exc.value)
    assert RESTORE_OID not in str(exc.value) and "orodruin-principal" not in str(exc.value)
    assert dst.read_text(encoding="utf-8") == _IN_PLACE
    assert [p.name for p in tmp_path.iterdir()] == ["host.env"]


def test_the_makefile_adds_the_restore_principals_then_checks_the_file():
    """SUI5: make imladris-env-restore-principals runs --add on HOST_ENV, then --check, as imladris-env-injector
    does; its line in make help."""
    text = (HOST.parents[1] / "Makefile").read_text(encoding="utf-8")
    recipe = text.split("\nimladris-env-restore-principals:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert recipe == [
        "\t@.venv/bin/python infra/glorfindel-host/host_env.py --add GLORFINDEL_RESTORE_PRINCIPALS $(HOST_ENV)",
        "\t@.venv/bin/python infra/glorfindel-host/host_env.py --check $(HOST_ENV) >/dev/null"]
    assert "make imladris-env-restore-principals " in text and " imladris-env-restore-principals " in text


# ── WHO2 (#2021): Orodruin's identity on a card of the control plane ─────────────────────────
_INJECTOR_OBJECT_CASES = [
    (INJECTOR_OID, False), (INJECTOR_OID.upper(), False), (f'"{INJECTOR_OID}"', False), ("", False),
    (f"{INJECTOR_OID},{ORODRUIN_OID}", False), (f"{INJECTOR_OID} {ORODRUIN_OID}", False),
    ("fake-not-an-id", True), (INJECTOR_OID + "0", True), (f"{INJECTOR_OID},fake-not-an-id", True),
    (f"{INJECTOR_OID};{ORODRUIN_OID}", True), (INJECTOR_OID[:-1], True),
]


def test_the_injector_s_identity_reaches_the_watch_alone():
    """WHO2: the watch reads it (glorfindel/injector_identity.py) — copied into host.env like the rest; no other
    service gets it; host.env.example carries it, empty."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key",
                "EREGION_INJECTOR_OBJECT_ID": INJECTOR_OID}
    dotenv = host_env.host_env(operator)
    assert dotenv["EREGION_INJECTOR_OBJECT_ID"] == INJECTOR_OID
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    assert {s for s, e in rendered.items() if INJECTOR_OID in e.values()} == {"watch"}
    assert "\nEREGION_INJECTOR_OBJECT_ID=\n" in (HOST / "host.env.example").read_text()


@pytest.mark.parametrize("value, refused", _INJECTOR_OBJECT_CASES)
def test_check_refuses_an_injector_identity_that_is_no_object_ids_never_its_value(tmp_path, capsys, value, refused):
    """WHO2: `--check` (make imladris-push) reads the list as the watch does (commas or spaces) and refuses one
    entry that is no GUID — read so, the watch would know no injector — the variable named, never the value."""
    path = tmp_path / "host.env"
    path.write_text(_IN_PLACE + f"EREGION_INJECTOR_OBJECT_ID={value}\n", encoding="utf-8")
    if refused:
        with pytest.raises(SystemExit) as exc:
            host_env.check(str(path))
        said = str(exc.value)
        assert "EREGION_INJECTOR_OBJECT_ID is no list of object ids" in said and "fake-" not in said
        assert (len(value) < 2 or value not in said) and "make orodruin-principal" in said
    else:
        assert host_env.check(str(path)) == 0
        assert "EREGION_INJECTOR_OBJECT_ID" not in capsys.readouterr().err


@pytest.mark.parametrize("value, refused", _INJECTOR_OBJECT_CASES)
def test_main_writes_the_injector_identity_or_refuses_it_writing_nothing(tmp_path, monkeypatch, value, refused):
    _operator_env(monkeypatch, EREGION_INJECTOR_OBJECT_ID=value)
    _never_target_env(monkeypatch)
    dst = tmp_path / "a.env"
    if refused:
        with pytest.raises(SystemExit) as exc:
            host_env.main(str(dst))
        assert "EREGION_INJECTOR_OBJECT_ID" in str(exc.value) and "fake-" not in str(exc.value)
        assert not dst.exists()
        return
    assert host_env.main(str(dst)) == 0
    assert host_env.read_env(dst).get("EREGION_INJECTOR_OBJECT_ID", "") == value.strip('"')
    assert host_env.check(str(dst)) == 0


def test_add_writes_the_injector_identity_on_an_imladris_in_place(tmp_path, monkeypatch, capsys):
    """WHO2: `--add EREGION_INJECTOR_OBJECT_ID` — the line appended, every other byte kept; a value that is no
    object id refused, nothing written."""
    dst = tmp_path / "host.env"
    dst.write_text(_IN_PLACE, encoding="utf-8")
    monkeypatch.setenv("EREGION_INJECTOR_OBJECT_ID", INJECTOR_OID)
    assert host_env.add("EREGION_INJECTOR_OBJECT_ID", str(dst)) == 0
    assert dst.read_text(encoding="utf-8") == _IN_PLACE + f"EREGION_INJECTOR_OBJECT_ID={INJECTOR_OID}\n"
    assert host_env.check(str(dst)) == 0
    out = capsys.readouterr()
    assert "EREGION_INJECTOR_OBJECT_ID added" in out.out and INJECTOR_OID not in out.out + out.err
    monkeypatch.setenv("EREGION_INJECTOR_OBJECT_ID", "fake-not-an-id")
    with pytest.raises(SystemExit) as exc:
        host_env.add("EREGION_INJECTOR_OBJECT_ID", str(dst))
    assert "EREGION_INJECTOR_OBJECT_ID is no list of object ids" in str(exc.value)
    assert dst.read_text(encoding="utf-8") == _IN_PLACE + f"EREGION_INJECTOR_OBJECT_ID={INJECTOR_OID}\n"


# ── WSUB1 (#2052): the Stratus engine and its dedicated subscription ─────────────────────────
_DEDICATED = "00000000-0000-0000-0000-0000000000f1"     # placeholders, never real ids
_BENCH = "00000000-0000-0000-0000-0000000000f2"
_PROTECTED = "00000000-0000-0000-0000-0000000000f3"
_ENGINE_OID, _ENGINE_APP = "00000000-0000-0000-0000-0000000000f4", "00000000-0000-0000-0000-0000000000f5"
_STRATUS_OK = {"EREGION_STRATUS_SUBSCRIPTION": _DEDICATED, "EREGION_STRATUS_OBJECT_ID": _ENGINE_OID,
               "EREGION_STRATUS_CLIENT_ID": _ENGINE_APP, "EREGION_PROTECTED_SUBSCRIPTIONS": _PROTECTED}
_STRATUS_CASES = [
    ({}, ""), (_STRATUS_OK, ""), ({**_STRATUS_OK, "EREGION_STRATUS_SUBSCRIPTION": _DEDICATED.upper()}, ""),
    ({"EREGION_STRATUS_SUBSCRIPTION": ""}, ""), ({"EREGION_PROTECTED_SUBSCRIPTIONS": f"{_PROTECTED} {_BENCH}"}, ""),
    ({"EREGION_STRATUS_SUBSCRIPTION": "fake-not-a-sub"}, "EREGION_STRATUS_SUBSCRIPTION is no subscription id"),
    ({"EREGION_STRATUS_SUBSCRIPTION": _DEDICATED + "0"}, "EREGION_STRATUS_SUBSCRIPTION is no subscription id"),
    ({"EREGION_STRATUS_SUBSCRIPTION": _BENCH}, "EREGION_STRATUS_SUBSCRIPTION is AZURE_SUBSCRIPTION_ID or one"),
    ({"EREGION_STRATUS_SUBSCRIPTION": _BENCH.upper()}, "EREGION_STRATUS_SUBSCRIPTION is AZURE_SUBSCRIPTION_ID"),
    ({**_STRATUS_OK, "EREGION_STRATUS_SUBSCRIPTION": _PROTECTED}, "is AZURE_SUBSCRIPTION_ID or one of"),
    ({**_STRATUS_OK, "EREGION_STRATUS_OBJECT_ID": "fake-x"}, "EREGION_STRATUS_OBJECT_ID is no list of ids"),
    ({**_STRATUS_OK, "EREGION_STRATUS_CLIENT_ID": f"{_ENGINE_APP},fake-x"},
     "EREGION_STRATUS_CLIENT_ID is no list of ids"),
    ({**_STRATUS_OK, "EREGION_PROTECTED_SUBSCRIPTIONS": f"{_PROTECTED};{_BENCH}"},
     "EREGION_PROTECTED_SUBSCRIPTIONS is no list of ids"),
]


# STP3 (#2060): the console reads the dedicated subscription and the protected ones too, by the watch's own code,
# to hold that subscription enrolled in the Runs view; the engine's identities stay the watch's alone.
_STRATUS_READERS = {"EREGION_STRATUS_SUBSCRIPTION": {"watch", "war-room"},
                    "EREGION_PROTECTED_SUBSCRIPTIONS": {"watch", "war-room"}}


def test_the_stratus_engine_s_variables_reach_the_watch_and_the_console_alone():
    """WSUB1: the watch reads them (glorfindel/engine_exercise.py, injector_identity.py) — copied into host.env
    like the rest; host.env.example carries them, empty. STP3: the console the two subscriptions' lists, no other
    service any; no new line of host.env."""
    operator = {"AZURE_SUBSCRIPTION_ID": _BENCH, "ANTHROPIC_API_KEY": "fake-key", **_STRATUS_OK}
    dotenv = host_env.host_env(operator)
    rendered = {s: {k: _interpolate(v, dotenv) for k, v in e.items()} for s, e in _compose_env().items()}
    example = (HOST / "host.env.example").read_text()
    for name, value in _STRATUS_OK.items():
        assert dotenv[name] == value and name in host_env.ADDABLE
        assert {s for s, e in rendered.items() if e.get(name) == value} == _STRATUS_READERS.get(name, {"watch"})
        assert f"\n{name}=\n" in example


@pytest.mark.parametrize("values, said", _STRATUS_CASES)
def test_check_refuses_what_the_watch_would_refuse_never_the_value(tmp_path, values, said):
    """WSUB1: `--check` (make imladris-push) reads the engine's variables as the watch does, and refuses what
    the watch would refuse — the dedicated subscription no GUID, the watch's own or a protected one (N8), an
    entry of a list that is no GUID — the variable named, never the value."""
    path = tmp_path / "host.env"
    path.write_text(_IN_PLACE.replace("AZURE_SUBSCRIPTION_ID=sub", f"AZURE_SUBSCRIPTION_ID={_BENCH}")
                    + "".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
    if not said:
        assert host_env.check(str(path)) == 0
        return
    with pytest.raises(SystemExit) as exc:
        host_env.check(str(path))
    text = str(exc.value)
    assert said in text and "fake-" not in text and "WSUB1" in text
    assert not any(v and v.lower() in text.lower() for v in (_DEDICATED, _BENCH, _PROTECTED, _ENGINE_OID))


@pytest.mark.parametrize("values, said", _STRATUS_CASES)
def test_main_writes_the_engine_s_variables_or_refuses_them_writing_nothing(tmp_path, monkeypatch, values, said):
    _operator_env(monkeypatch, **values)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", _BENCH)
    _never_target_env(monkeypatch)
    dst = tmp_path / "a.env"
    if said:
        with pytest.raises(SystemExit) as exc:
            host_env.main(str(dst))
        assert said in str(exc.value) and not dst.exists()
        return
    assert host_env.main(str(dst)) == 0
    for name, value in values.items():
        assert host_env.read_env(dst).get(name, "") == value
    assert host_env.check(str(dst)) == 0


def test_add_reads_the_dedicated_subscription_against_the_file_s_own(tmp_path, monkeypatch, capsys):
    """WSUB1: `--add EREGION_STRATUS_SUBSCRIPTION` on an Imladris in place — N8 read against the file's
    AZURE_SUBSCRIPTION_ID and protected list, not the operator's: the bench's own refused, nothing written;
    the dedicated one appended, every other byte kept, never printed."""
    dst = tmp_path / "host.env"
    text = (_IN_PLACE.replace("AZURE_SUBSCRIPTION_ID=sub", f"AZURE_SUBSCRIPTION_ID={_BENCH}")
            + f"EREGION_PROTECTED_SUBSCRIPTIONS={_PROTECTED}\n")
    dst.write_text(text, encoding="utf-8")
    _operator_env(monkeypatch)
    for forbidden in (_BENCH, _PROTECTED):
        monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", forbidden)
        with pytest.raises(SystemExit) as exc:
            host_env.add("EREGION_STRATUS_SUBSCRIPTION", str(dst))
        assert "is AZURE_SUBSCRIPTION_ID or one of" in str(exc.value) and forbidden not in str(exc.value)
        assert dst.read_text(encoding="utf-8") == text
    monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION")
    with pytest.raises(SystemExit) as exc:
        host_env.add("EREGION_STRATUS_SUBSCRIPTION", str(dst))
    assert "is empty in your environment" in str(exc.value) and "WSUB1" in str(exc.value)
    monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", _DEDICATED)
    assert host_env.add("EREGION_STRATUS_SUBSCRIPTION", str(dst)) == 0
    assert dst.read_text(encoding="utf-8") == text + f"EREGION_STRATUS_SUBSCRIPTION={_DEDICATED}\n"
    assert host_env.check(str(dst)) == 0
    out = capsys.readouterr()
    assert "EREGION_STRATUS_SUBSCRIPTION added" in out.out and _DEDICATED not in out.out + out.err
