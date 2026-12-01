"""SEC-A3d (#1372): the audit channel on the bench — audit.log read by the agent as a text log, to a table of its own.

Read from the files, no Azure, no Terraform needed (docs/design/corroboration.md, §2.3, channel A; §3.9; Q1):
  - off by default, switched by a Terraform variable in terraform.tfvars, never from the tracked config.yaml
    nor on in the example; without auditd, nothing (and the plan warns);
  - one contract (infra/terraform/audit_channel.yaml), read by the Terraform (the table, the text-log DCR, its
    transformation), by the script laid on the VM (scripts/audit_channel.sh, its variables written by the
    Terraform) and by the reader to come (SEC-A3e): the file, its rights, the stream, the table, its columns,
    the types kept, the identity watches — written once, the same in the three;
  - the script, run in bash with its system paths moved under tmp and its commands stubbed: the identity
    rules, auditd.conf's log_file, log_group, name_format, the file's and the folder's rights, all checked —
    a rule not loaded, a right not set, a group refused: the extension fails; each control stops the script
    with its message on its own, without AUD1's `set -e` before it (SEC-A3d1, #1392);
  - the rule's DCR stays as it is; the Make targets touch the channel alone, never with a `-var`.
The same contract, planned against fake providers: infra/terraform/tests/audit_channel.tftest.hcl.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TF = ROOT / "infra/terraform"
CONTRACT = TF / "audit_channel.yaml"
CHANNEL_TF = TF / "audit_channel.tf"
SCRIPT = TF / "scripts/audit_channel.sh"


def _contract() -> dict:
    return yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))


def _variable(name: str) -> str:
    text = (TF / "variables.tf").read_text(encoding="utf-8")
    m = re.search(rf'(?ms)^variable "{name}" \{{\n(.*?)^\}}', text)
    assert m, name
    return m.group(1)


def _code(path: Path) -> str:
    """A Terraform file without its comments: what it does, not what it says."""
    return "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))


# ── Off by default ───────────────────────────────────────────────────────────────────────────────────

def test_off_by_default_switched_by_a_variable_and_without_effect_off_auditd():
    body = _variable("audit_channel_enabled")
    assert re.search(r"(?m)^\s*type\s*=\s*bool\s*$", body) and re.search(r"(?m)^\s*default\s*=\s*false\s*$", body)
    assert re.search(r"(?m)^\s*nullable\s*=\s*false\s*$", body)
    code = _code(CHANNEL_TF)
    assert "audit_channel     = var.auditd_enabled && var.audit_channel_enabled" in code
    assert "condition     = !var.audit_channel_enabled || var.auditd_enabled" in code
    cfg = yaml.safe_load((TF / "config.yaml").read_text(encoding="utf-8"))
    assert "audit_channel" not in cfg
    example = (TF / "terraform.tfvars.example").read_text(encoding="utf-8")
    assert re.search(r"(?m)^# audit_channel_enabled\s*=\s*true", example)
    assert not re.search(r"(?m)^\s*audit_channel_(enabled|log_group)\s*=", example)


def test_the_log_group_is_adm_or_root():
    body = _variable("audit_channel_log_group")
    assert re.search(r'(?m)^\s*default\s*=\s*"adm"\s*$', body)
    assert 'contains(["adm", "root"], var.audit_channel_log_group)' in body
    assert set(_contract()["file_mode"]) == set(_contract()["dir_mode"]) == {"adm", "root"}


def test_every_resource_is_gated_by_the_flag():
    code = _code(CHANNEL_TF)
    blocks = re.findall(r'(?m)^resource "(\w+)" "(\w+)" \{\n\s*(count|for_each)\s*=\s*(.*)$', code)
    assert {(t, n) for t, n, _, _ in blocks} == {
        ("azurerm_log_analytics_workspace_table_custom_log", "audit_channel"),
        ("azurerm_monitor_data_collection_rule", "audit_channel"),
        ("azurerm_monitor_data_collection_rule_association", "audit_channel"),
    }
    assert code.count('resource "') == 3
    for _, _, kind, value in blocks:
        assert value.strip() in ("local.audit_channel ? 1 : 0", "local.audit_channel_vms"), value
    assert "audit_channel_vms = { for k, v in local.vms : k => v if local.audit_channel }" in code
    # No new provider: azurerm alone, no azapi.
    assert "azapi" not in code


def test_the_rule_s_dcr_stays_as_it_is():
    assert "audit_channel" not in (TF / "monitoring.tf").read_text(encoding="utf-8")
    assert "audit" not in (TF / "vm.tf").read_text(encoding="utf-8")


# ── No VM identity writes to the table (review of SEC-A3d, round 1) ──────────────────────────────────
# Monitoring Metrics Publisher on a DCR is the Logs Ingestion API's right (Telemetry/Write); a VM's identity
# is taken through IMDS by any local account, and through an ingestion endpoint that reaches the DCR it would
# write a forged USER_CMD the transformation keeps. The agent needs no role: its managed identity and the
# association. So no role assignment of the module, whatever its principal, at the channel's DCR, at its
# table, or at the workspace — but the bench's read identity (BRO1), which is no VM's — nor above them (the
# group, the subscription: test_bench_flow_logs.py refuses those for every assignment).

_CHANNEL_SCOPES = re.compile(r"azurerm_monitor_data_collection_rule\.audit_channel\b|"
                             r"azurerm_log_analytics_workspace_table_custom_log\.audit_channel\b|"
                             r"azurerm_log_analytics_workspace\.celebrimbor\b")
_VM = re.compile(r"azurerm_linux_virtual_machine\.\w+(\[[^]]*\])?\.identity")
# The one assignment on the workspace, by name, and its principal: the bench's read identity, never a VM's.
_WORKSPACE_READERS = {"bench_reader": "azuread_service_principal.bench_reader[0].object_id"}


def _module_texts() -> dict[str, str]:
    return {f.name: f.read_text(encoding="utf-8") for f in sorted(TF.glob("*.tf"))}


def _assignments(texts: dict[str, str]):
    """Every `resource "azurerm_role_assignment"` of the module: (file, name, scope, principal), braces matched."""
    found = []
    for fname, text in texts.items():
        for m in re.finditer(r'(?m)^resource "azurerm_role_assignment" "([\w-]+)" \{', text):
            depth, i = 1, m.end()
            while depth:
                depth += {"{": 1, "}": -1}.get(text[i], 0)
                i += 1
            body = text[m.end():i - 1]
            attr = {k: re.search(rf"(?m)^\s*{k}\s*=\s*(.+)$", body) for k in ("scope", "principal_id")}
            found.append((fname, m.group(1), attr["scope"].group(1).strip(), attr["principal_id"].group(1).strip()))
    return found


def _through_locals(value: str, texts: dict[str, str]) -> str:
    """A scope or a principal through a local, read through it: its expression, wherever it is defined."""
    m = re.fullmatch(r"local\.(\w+)", value)
    if not m:
        return value
    d = re.search(rf"(?m)^\s*{m.group(1)}\s*=\s*(.+)$", "\n".join(texts.values()))
    return d.group(1).strip() if d else value


def _refused(texts: dict[str, str]) -> list[str]:
    refused = []
    for f, n, scope, principal in _assignments(texts):
        scope, principal = _through_locals(scope, texts), _through_locals(principal, texts)
        if _CHANNEL_SCOPES.search(scope) and _WORKSPACE_READERS.get(n) != principal:
            refused.append(f"{f}: {n} at {scope} for {principal}")
        elif _CHANNEL_SCOPES.search(scope) and _VM.search(principal):
            refused.append(f"{f}: {n} gives a VM's identity a role at {scope}")
    for f, text in texts.items():
        if re.search(r"Microsoft\.Authorization/roleAssignments", text, re.I):
            refused.append(f"{f}: a role assignment through azapi")
    return refused


def test_no_vm_identity_is_granted_the_channel_the_table_nor_the_workspace():
    texts = _module_texts()
    assert _refused(texts) == []
    # Not vacuous: the VMs' assignments are read (the agent's on the rule's DCR, the exercises' write).
    names = {n for _, n, _, p in _assignments(texts) if _VM.search(p)}
    assert {"ama_dcr", "vm_storage_exfil", "multinic_ama_dcr", "sharednsg_ama_dcr"} <= names
    assert "audit_channel_ama_dcr" not in {n for _, n, _, _ in _assignments(texts)}


_PROBE = """
locals {
  p = azurerm_linux_virtual_machine.baseline["gondolin"].identity[0].principal_id
  s = azurerm_monitor_data_collection_rule.audit_channel[0].id
}

resource "azurerm_role_assignment" "probe" {
  scope                = SCOPE
  role_definition_name = "Monitoring Metrics Publisher"
  principal_id         = PRINCIPAL
}
"""


@pytest.mark.parametrize("scope,principal", [
    ("azurerm_monitor_data_collection_rule.audit_channel[0].id",
     "azurerm_linux_virtual_machine.baseline[each.key].identity[0].principal_id"),
    ("azurerm_log_analytics_workspace_table_custom_log.audit_channel[0].id",
     "azurerm_linux_virtual_machine.baseline[each.key].identity[0].principal_id"),
    ("azurerm_log_analytics_workspace.celebrimbor.id",
     "azurerm_linux_virtual_machine.sharednsg[each.key].identity[0].principal_id"),
    ("local.s", "local.p"),
    ("azurerm_monitor_data_collection_rule.audit_channel[0].id", "var.any_principal"),
], ids=["the-dcr", "the-table", "the-workspace", "through-locals", "any-principal"])
def test_the_probe_is_refused(scope, principal):
    texts = {**_module_texts(), "probe.tf": _PROBE.replace("SCOPE", scope).replace("PRINCIPAL", principal)}
    assert [r for r in _refused(texts) if "probe" in r], (scope, principal)


# ── One contract ─────────────────────────────────────────────────────────────────────────────────────

def test_the_contract_is_the_design_s():
    c = _contract()
    assert c["file"] == "/var/log/audit/audit.log" and c["owner"] == "root"
    assert c["table"] == "EregionAudit_CL" and c["stream"] == "Custom-EregionAudit"
    # Learn's text-log columns; TimeGenerated is the ingestion time, never the event's (§3.4).
    assert c["columns"] == [{"name": "TimeGenerated", "type": "datetime"}, {"name": "Computer", "type": "string"},
                            {"name": "FilePath", "type": "string"}, {"name": "RawData", "type": "string"}]
    # The types SEC-A3e reads (§2.1, §3.9), and no other: PROCTITLE (a string the user chooses) stays home.
    assert c["types"] == ["USER_AUTH", "USER_LOGIN", "USER_CMD", "ADD_USER", "SYSCALL", "EXECVE", "PATH"]
    assert all(re.fullmatch(r"[A-Z_]+", t) for t in c["types"])
    # Root writes; the group may read, never write; the others nothing.
    for modes in (c["file_mode"], c["dir_mode"]):
        for mode in modes.values():
            assert int(mode, 8) & 0o022 == 0 and int(mode, 8) & 0o007 == 0, mode
    assert c["file_mode"] == {"adm": "0640", "root": "0600"} and c["dir_mode"] == {"adm": "0750", "root": "0700"}
    # A start-of-record format with a space: a string a user chooses is written in hex when it holds one.
    assert " " in c["record_start_timestamp_format"]
    assert c["identity_key"] == "identity"
    assert c["identity_files"] == ["/etc/group", "/etc/passwd", "/etc/gshadow", "/etc/shadow", "/etc/security/opasswd"]


def test_the_terraform_reads_the_contract_and_names_nothing_of_its_own():
    code = _code(CHANNEL_TF)
    assert 'audit_channel_contract = yamldecode(file("${path.module}/audit_channel.yaml"))' in code
    for word in ("EregionAudit", "/var/log/audit", "USER_CMD", "identity\"", "/etc/passwd"):
        assert word not in code, word
    # The type read at the line's head, never a substring (§3.9); the contract's types and columns alone.
    assert '"| extend AuditType = extract(@\\"^type=([A-Z_]+) msg=audit\\\\(\\", 1, RawData)",' in code
    assert "local.audit_channel_contract.types" in code and "local.audit_channel_contract.columns" in code
    assert 'kind                = "Linux"' in code and 'format        = "text"' in code
    assert 'output_stream = "Custom-${local.audit_channel_contract.table}"' in code
    assert 'plan         = "Analytics"' in code


def test_the_extension_runs_the_channel_last_aud1_s_script_untouched_off():
    tf = (TF / "auditd.tf").read_text(encoding="utf-8")
    assert "auditd_script = (local.auditd_write_watch || local.audit_channel) ? join(\"\", concat(" in tf
    assert ': file("${path.module}/scripts/auditd.sh")\n' in tf
    code = _code(TF / "auditd.tf")
    assert code.index("scripts/auditd_write.sh") < code.index("local.audit_channel_script_vars") \
        < code.index("scripts/audit_channel.sh")
    code = _code(CHANNEL_TF)
    for var in ("AUDIT_CHANNEL_FILE", "AUDIT_CHANNEL_GROUP", "AUDIT_CHANNEL_KEY", "AUDIT_CHANNEL_IDENTITY"):
        assert f'"{var}=\\"' in code, var
        assert f"${var}" in SCRIPT.read_text(encoding="utf-8"), var


def test_the_script_s_modes_are_the_contract_s():
    text = SCRIPT.read_text(encoding="utf-8")
    c = _contract()
    for group in ("adm", "root"):
        m = re.search(rf"(?m)^  {group}\)\s+AUDIT_CHANNEL_FILE_MODE=(\d+); AUDIT_CHANNEL_DIR_MODE=(\d+) ;;$", text)
        assert m, group
        assert m.groups() == (c["file_mode"][group].lstrip("0"), c["dir_mode"][group].lstrip("0"))
    assert 'echo "-w $f -p wa -k $AUDIT_CHANNEL_KEY"' in text
    assert "audit_channel_set name_format NONE" in text and "audit_channel_set write_logs yes" in text
    assert not text.startswith("#!") and "set -euo pipefail" not in text    # a fragment, after auditd.sh


# ── The script, run ──────────────────────────────────────────────────────────────────────────────────

# auditctl -l: the watches written in the rules file, as auditctl prints them.
_LOADED = 'auditctl() { grep "^-w " "$RULES" || true; }\n'
_ONE_LOST = 'auditctl() { grep "^-w " "$RULES" | tail -n +2 || true; }\n'
# chown recorded (the test is not root), stat answering with it and the real mode.
_STUBS = r'''augenrules() { echo "augenrules $*" >> "$LOG"; }
service() { echo "service $*" >> "$LOG"; }
getent() { [ -z "${GETENT_ABSENT:-}" ] && { [ "$2" = adm ] || [ "$2" = root ]; }; }
chown() { [ "$2" = "${CHOWN_SKIP:-}" ] && return 0; printf '%s\n' "$1" > "$OWNERS/$(echo "$2" | tr / _)"; }
stat() {
  local fmt="$2"; shift 2
  for p in "$@"; do
    local o; o=$(cat "$OWNERS/$(echo "$p" | tr / _)" 2>/dev/null || echo nobody:nogroup)
    local m; m=$(command stat -c %a "$p")
    case "$fmt" in
      '%U:%G %a') echo "$o $m" ;;
      *) echo "$p $o $m" ;;
    esac
  done
}
'''


# What would run after the fragment: printed only if the script did not stop.
_AFTER = "after the channel"


def _run(tmp_path, group="adm", identity=None, auditctl=_LOADED, conf="log_group = root\nname_format = HOSTNAME\n",
         chown_works=True, strict=True, chown_skip="", group_absent=False):
    """The fragment run in bash. `strict`: after AUD1's `set -euo pipefail`, as in the extension; without it,
    the fragment alone, its controls standing on their own (SEC-A3d1). `chown_skip`: one path whose owner is
    never set; `group_absent`: the log group missing on the VM."""
    for d in ("rules.d", "owners", "log/audit", "etc"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    (tmp_path / "auditd.conf").write_text(conf, encoding="utf-8")
    log_file = tmp_path / "log/audit/audit.log"
    log_file.write_text("", encoding="utf-8")
    if identity is None:
        identity = f"{tmp_path / 'etc/passwd'} {tmp_path / 'etc/shadow'} {tmp_path / 'absent/opasswd'}"
    text = SCRIPT.read_text(encoding="utf-8")
    text = text.replace("/etc/audit/rules.d", str(tmp_path / "rules.d"))
    text = text.replace("/etc/audit/auditd.conf", str(tmp_path / "auditd.conf"))
    stubs = _STUBS if chown_works else _STUBS.replace('printf', ': printf')
    head = (f'AUDIT_CHANNEL_FILE="{log_file}"\nAUDIT_CHANNEL_GROUP="{group}"\n'
            f'AUDIT_CHANNEL_KEY="identity"\nAUDIT_CHANNEL_IDENTITY="{identity}"\n')
    script = tmp_path / "run.sh"
    script.write_text(("set -euo pipefail\n" if strict else "") + stubs + auditctl + head + text
                      + f'echo "{_AFTER}"\n', encoding="utf-8")
    env = {**os.environ, "LOG": str(tmp_path / "log.txt"), "OWNERS": str(tmp_path / "owners"),
           "RULES": str(tmp_path / "rules.d/56-eregion-identity.rules"), "CHOWN_SKIP": chown_skip,
           "GETENT_ABSENT": "1" if group_absent else ""}
    res = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True, timeout=30)
    return res, log_file


bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash absent")


@bash
def test_the_script_lays_the_identity_watches_the_conf_and_the_rights(tmp_path):
    res, log_file = _run(tmp_path)
    assert res.returncode == 0, res.stderr
    rules = (tmp_path / "rules.d/56-eregion-identity.rules").read_text(encoding="utf-8")
    assert [r for r in rules.splitlines() if r.startswith("-w ")] == [
        f"-w {tmp_path / 'etc/passwd'} -p wa -k identity", f"-w {tmp_path / 'etc/shadow'} -p wa -k identity"]
    assert "absent is not on the VM" in res.stderr
    conf = (tmp_path / "auditd.conf").read_text(encoding="utf-8")
    assert re.search(rf"(?m)^log_file = {re.escape(str(log_file))}$", conf)
    assert re.search(r"(?m)^log_group = adm$", conf) and "log_group = root" not in conf
    assert re.search(r"(?m)^name_format = NONE$", conf) and "HOSTNAME" not in conf
    assert re.search(r"(?m)^write_logs = yes$", conf)
    assert oct(log_file.stat().st_mode & 0o777) == "0o640"
    assert oct(log_file.parent.stat().st_mode & 0o777) == "0o750"
    log = (tmp_path / "log.txt").read_text(encoding="utf-8")
    assert "augenrules --load" in log and "service auditd restart" in log


@bash
def test_root_alone_reads_with_the_root_group(tmp_path):
    res, log_file = _run(tmp_path, group="root")
    assert res.returncode == 0, res.stderr
    assert oct(log_file.stat().st_mode & 0o777) == "0o600"
    assert oct(log_file.parent.stat().st_mode & 0o777) == "0o700"
    assert re.search(r"(?m)^log_group = root$", (tmp_path / "auditd.conf").read_text(encoding="utf-8"))


@bash
def test_a_group_neither_adm_nor_root_is_refused(tmp_path):
    res, _ = _run(tmp_path, group="users")
    assert res.returncode != 0 and "refused" in res.stderr


@bash
def test_a_watch_not_loaded_fails_the_extension(tmp_path):
    res, _ = _run(tmp_path, auditctl=_ONE_LOST)
    assert res.returncode != 0


@bash
def test_rights_not_set_fail_the_extension(tmp_path):
    """The rights are checked after they are set: an owner that is not root fails, never a silent channel."""
    res, _ = _run(tmp_path, chown_works=False)
    assert res.returncode != 0


# SEC-A3d1 (#1392): each control of the channel stops the script and says what it read — the group, the file's
# rights, the folder's, the watches' count — alone or after AUD1's `set -e`; one control fails at a time.
_FAILS = {
    "the-group": (dict(group_absent=True), "SEC-A3d: group 'adm' is not on the VM"),
    "the-file": (dict(chown_skip="FILE"), "SEC-A3d: FILE is 'nobody:nogroup 640', not 'root:adm 640'"),
    "the-folder": (dict(chown_skip="DIR"), "SEC-A3d: DIR is 'nobody:nogroup 750', not 'root:adm 750'"),
    "the-watches": (dict(auditctl=_ONE_LOST), "SEC-A3d: 1 identity watches loaded, 2 written"),
}
_MESSAGES = ("is not on the VM\n", "', not 'root:", "identity watches loaded")


@bash
@pytest.mark.parametrize("strict", [False, True], ids=["alone", "after-aud1-s-set-e"])
@pytest.mark.parametrize("control", list(_FAILS))
def test_each_control_stops_the_script_with_its_message(tmp_path, control, strict):
    log_file = tmp_path / "log/audit/audit.log"
    kwargs, message = _FAILS[control]
    paths = {"FILE": str(log_file), "DIR": str(log_file.parent)}
    kwargs = {k: paths.get(v, v) if isinstance(v, str) else v for k, v in kwargs.items()}
    res, _ = _run(tmp_path, strict=strict, **kwargs)
    message = message.replace("FILE", paths["FILE"]).replace("DIR", paths["DIR"])
    assert res.returncode == 1, (res.returncode, res.stderr)
    assert res.stderr.splitlines()[-1] == message, res.stderr
    assert _AFTER not in res.stdout
    # One control said, the one that failed: the script stopped there.
    assert sum(res.stderr.count(m) for m in _MESSAGES) == 1, res.stderr


@bash
@pytest.mark.parametrize("strict", [False, True], ids=["alone", "after-aud1-s-set-e"])
@pytest.mark.parametrize("group", ["adm", "root"])
def test_the_script_passes_when_everything_is_right(tmp_path, group, strict):
    res, log_file = _run(tmp_path, group=group, strict=strict)
    assert res.returncode == 0, res.stderr
    assert res.stdout.splitlines()[-1] == _AFTER
    assert not any(m in res.stderr for m in _MESSAGES), res.stderr
    mode = {"adm": ("640", "750"), "root": ("600", "700")}[group]
    assert f"{log_file.parent} root:{group} {mode[1]}" in res.stdout
    assert f"{log_file} root:{group} {mode[0]}" in res.stdout


def test_the_controls_are_the_fragment_s_own_never_a_set_e():
    """Each control ends in its own exit; no `set -e` laid by the fragment, which would change the scripts before it."""
    text = SCRIPT.read_text(encoding="utf-8")
    assert not re.search(r"(?m)^\s*set\s+-", text)
    assert not re.search(r"(?m)^test ", text)
    assert text.count('" >&2; exit 1; }\n') == 4


@bash
def test_an_empty_conf_gets_every_key(tmp_path):
    res, log_file = _run(tmp_path, conf="")
    assert res.returncode == 0, res.stderr
    conf = (tmp_path / "auditd.conf").read_text(encoding="utf-8")
    for key in ("log_file", "log_group", "write_logs", "name_format"):
        assert len(re.findall(rf"(?m)^{key} = ", conf)) == 1, key


# ── The plan, the Make targets, the docs ─────────────────────────────────────────────────────────────

def test_the_terraform_test_plans_the_cases_and_the_old_ones_stay_hermetic():
    text = (TF / "tests/audit_channel.tftest.hcl").read_text(encoding="utf-8")
    for run in ("off_nothing_is_added_and_the_script_is_aud1_s", "on_without_auditd_nothing_is_posed_and_the_plan_says_so",
                "on_the_table_the_dcr_and_the_script_say_the_contract", "on_with_wrt1_aud1_then_wrt1_then_the_channel",
                "refused_a_log_group_that_is_neither_adm_nor_root"):
        assert f'run "{run}"' in text, run
    for f in (TF / "tests").glob("*.tftest.hcl"):
        top = re.search(r"(?ms)^variables \{\n(.*?)^\}", f.read_text(encoding="utf-8"))
        if top and re.search(r"(?m)^  auditd_enabled\s*=", top.group(1)):
            assert re.search(r"(?m)^  audit_channel_enabled\s*= false$", top.group(1)), f.name


def test_the_bench_targets_touch_the_channel_alone():
    make = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert ("AUDIT_CHANNEL_TARGETS = -target=azurerm_virtual_machine_extension.auditd "
            "-target=azurerm_log_analytics_workspace_table_custom_log.audit_channel "
            "-target=azurerm_monitor_data_collection_rule.audit_channel "
            "-target=azurerm_monitor_data_collection_rule_association.audit_channel\n") in make
    assert "role_assignment" not in make[make.index("AUDIT_CHANNEL_TARGETS ="):].split("\n")[0]
    for target in ("celebrimbor-audit-channel-plan", "celebrimbor-audit-channel-up"):
        recipe = make[make.index(f"\n{target}:"):]
        recipe = recipe[:recipe.index("\n\n")]
        assert "$(CELEBRIMBOR_SUB_GUARD)" in recipe and "$(AUDIT_CHANNEL_TARGETS)" in recipe and "-var" not in recipe


def test_the_docs_say_the_gestures_the_rights_and_the_way_back():
    ops = (ROOT / "docs/operations.md").read_text(encoding="utf-8")
    start = ops.index("## Le canal d'audit au banc (SEC-A3d, #1372)")
    section = ops[start:ops.index("\n## ", start + 1)]
    for word in ("make celebrimbor-audit-channel-plan", "make celebrimbor-audit-channel-up", "EregionAudit_CL",
                 "/var/log/audit/audit.log", "0640", "root:adm", "audit_channel_log_group", "CR9", "CR11",
                 "Revenir en arrière", "M3", "CR17", "403", "4 to add", "Aucun rôle à l'identité des VM",
                 "points d'entrée", "Mesurée le 01/12", "indiscernable", "détail hors du dépôt",
                 "été revue le 01/12"):
        assert word in section, word
    # DOC14 (#1453): the bench gestures stay neutral, no socket path nor probe line in the public docs.
    for word in ("default_fluent.socket", "default_json.socket", "eregion-sec-a3d-probe", "type=USER_CMD"):
        assert word not in section, word
    design = (ROOT / "docs/design/corroboration.md").read_text(encoding="utf-8")
    assert "infra/terraform/audit_channel.yaml" in design
    assert "le canal A ne corrobore plus rien, et Q1 est revue le 01/12" in design
    assert "les points d'entrée locaux de l'agent, ouverts à tout compte ; détail hors du dépôt" in design
    for word in ("srw-rw-rw-", "default_fluent", "default_json", "default_influx", "28230", "13005"):
        assert word not in design, word
    threats = (ROOT / "docs/design/modele-de-menace.md").read_text(encoding="utf-8")
    assert "les points d'entrée locaux de l'agent acceptent l'écriture d'un compte sans privilège" in threats
    assert "Q1 a été revue le 01/12" in threats and "default_fluent.socket" not in threats
