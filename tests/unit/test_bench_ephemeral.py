"""EPH1 (#1880): the two disposable VMs of a dated bench, set up by a TARGETED Celebrimbor apply.

`make celebrimbor-plan|up|down TOPO=ephemeral` passes -target for the resources of
infra/terraform/topo_ephemeral.tf alone. A -target pulls in what it references: so nothing in that
file may reference a managed resource of the base bench — the base is read by data sources, by name.
The Terraform tests prove it on a plan (tests/ephemeral_target.tftest.hcl: every base resource
poisoned, the targeted plan passes); this file holds what they cannot see, by reading the files:
  - the closure of the file: no managed reference out of it, nor through a local, nor a depends_on
    (a base resource with zero instances under the filter — multinic, sharednsg, a disabled option —
    has nothing to poison);
  - the -target of the Makefile = the resources of the file = the targets of both Terraform tests;
  - the poison list of ephemeral_target.tftest.hcl covers every base resource;
  - the Makefile: the subscription guard first, a targeted topology mixed with another refused
    before terraform, multinic and sharednsg unchanged, the immediate backup.
No Azure, no Terraform: `make -n`, or a fake `terraform` and `az` that record their calls.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TF_DIR = ROOT / "infra" / "terraform"
TOPO = TF_DIR / "topo_ephemeral.tf"
TARGET_TEST = TF_DIR / "tests" / "ephemeral_target.tftest.hcl"
TOPO_TEST = TF_DIR / "tests" / "ephemeral.tftest.hcl"

# A managed resource reference: `<type>.<name>`, not preceded by `data.` (nor by any word or dot).
_MANAGED = re.compile(r"(?<![\w.])((?:azurerm|azapi|azuread|random|time|tls|local|null)_\w+|null_resource|terraform_data)\.(\w+)")
_LOCAL = re.compile(r"\blocal\.(\w+)")


def _code(text: str) -> str:
    """The HCL without its comments (whole lines and trailing `#`, outside strings is enough here)."""
    return "\n".join(re.sub(r"(^|\s)#.*$", "", line) for line in text.splitlines())


def _resources(text: str) -> set[tuple[str, str]]:
    return set(re.findall(r'^resource "(\w+)" "(\w+)"', text, re.M))


def _base_files() -> list[Path]:
    return sorted(p for p in TF_DIR.glob("*.tf") if p != TOPO)


def _locals_definitions() -> dict[str, str]:
    """Every top-level local of the root module (but topo_ephemeral.tf's) → its expression."""
    defs: dict[str, str] = {}
    for path in _base_files():
        for block in re.findall(r"^locals \{\n(.*?)^\}", _code(path.read_text(encoding="utf-8")), re.M | re.S):
            parts = re.split(r"^  (\w+)\s*=", block, flags=re.M)
            for name, expr in zip(parts[1::2], parts[2::2]):
                defs[name] = expr
    return defs


def _makefile_targets() -> list[str]:
    make = (ROOT / "Makefile").read_text(encoding="utf-8")
    (line,) = re.findall(r"^TOPO_TARGETS_ephemeral = (.*)$", make, re.M)
    return re.findall(r"-target=(\S+)", line)


def _plan_targets(test: Path) -> list[list[str]]:
    text = test.read_text(encoding="utf-8")
    return [re.findall(r"^\s+(\w+\.\w+),$", block, re.M)
            for block in re.findall(r"plan_options \{\s*target = \[(.*?)\]", text, re.S)]


# ── The closure of topo_ephemeral.tf ──────────────────────────────────────────────────────────

def test_the_topology_references_no_managed_resource_out_of_itself():
    code = _code(TOPO.read_text(encoding="utf-8"))
    own = _resources(code)
    assert len(own) == 11
    refs = set(_MANAGED.findall(code))
    assert refs, "the regex reads nothing: the test would prove nothing"
    assert refs <= own, f"a -target would pull these base resources in: {sorted(refs - own)}"
    assert "depends_on" not in code and "module." not in code and "provisioner" not in code
    # The base bench, read by its name: the four data sources, each switched by the topology.
    assert set(re.findall(r'^data "(\w+)" "(\w+)"', code, re.M)) == {
        ("azurerm_resource_group", "ephemeral_bench"),
        ("azurerm_monitor_data_collection_rule", "ephemeral_bench"),
        ("azurerm_recovery_services_vault", "ephemeral_bench"),
        ("azurerm_backup_policy_vm", "ephemeral_bench"),
    }
    assert "data.azurerm_monitor_data_collection_rule.ephemeral_bench[0].id" in code
    assert "data.azurerm_backup_policy_vm.ephemeral_bench[0].id" in code
    assert "data.azurerm_recovery_services_vault.ephemeral_bench[0].name" in code


def test_no_local_the_topology_reads_leads_to_a_managed_resource():
    code = _code(TOPO.read_text(encoding="utf-8"))
    own_locals = {name for block in re.findall(r"^locals \{\n(.*?)^\}", code, re.M | re.S)
                  for name in re.findall(r"^  (\w+)\s*=", block, re.M)}
    defs = _locals_definitions()
    seen: set[str] = set()
    todo = [n for n in set(_LOCAL.findall(code)) if n not in own_locals]
    assert {"base_rg", "project", "ns", "cfg", "unenrolled_tags", "topo_enabled"} <= set(todo)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        assert name in defs, f"local.{name} not found: the closure cannot be read"
        assert not _MANAGED.findall(defs[name]), f"local.{name} reads a managed resource: {_MANAGED.findall(defs[name])}"
        todo += _LOCAL.findall(defs[name])
    assert "common_tags" in seen and "instance" in seen  # the walk went through the locals' own locals


def test_the_topology_is_off_in_the_config_and_its_vms_never_enrolled():
    config = (TF_DIR / "config.yaml").read_text(encoding="utf-8")
    assert re.search(r"^  ephemeral:\n(?:    #.*\n)*    enabled: false$", config, re.M)
    code = _code(TOPO.read_text(encoding="utf-8"))
    assert "local.unenrolled_tags" in code and "local.common_tags" not in code
    assert '"always-on" = "true"' in code
    assert "ignore_changes = [security_rule]" in code


# ── The -target of the Makefile, of both Terraform tests, and the poison list ─────────────────

def test_the_makefile_targets_are_the_resources_of_the_file_one_by_one():
    own = {f"{t}.{n}" for t, n in _resources(TOPO.read_text(encoding="utf-8"))}
    targets = _makefile_targets()
    assert len(targets) == len(set(targets)) and set(targets) == own
    for test in (TARGET_TEST, TOPO_TEST):
        plans = _plan_targets(test)
        assert plans, f"{test.name}: no targeted plan"
        for plan in plans:
            assert plan == targets, f"{test.name}: its -target are not the Makefile's"


def test_the_poison_list_covers_every_resource_of_the_base_bench():
    text = TARGET_TEST.read_text(encoding="utf-8")
    poisoned_types = set(re.findall(r'mock_resource "(\w+)" \{\s*defaults = \{ id = \{ poison = true \} \}', text))
    poisoned_addresses = set(re.findall(
        r"override_resource \{\s*target\s*= (\w+\.\w+)\s*override_during = plan\s*values\s*= \{ id = \{ poison = true \} \}",
        text))
    topo_types = {t for t, _ in _resources(TOPO.read_text(encoding="utf-8"))}
    base = set().union(*(_resources(p.read_text(encoding="utf-8")) for p in _base_files()))
    assert len(base) > 80
    missing = sorted(f"{t}.{n}" for t, n in base if t not in poisoned_types and f"{t}.{n}" not in poisoned_addresses)
    assert not missing, f"base resources a -target could pull in unseen: {missing}"
    # The topology's own types are never poisoned whole (its plan would fail for nothing), and an
    # address-by-address poison is used only where the type is shared.
    assert not poisoned_types & topo_types
    assert {a.split(".")[0] for a in poisoned_addresses} <= topo_types | {"terraform_data"}
    assert all(tuple(a.split(".")) in base for a in poisoned_addresses)


# ── The Makefile, read with `make -n` or run against a fake terraform and az ──────────────────

pytestmark_make = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


def _env(**extra) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("YES", "TOPO", "INSTANCE", "CONFIRM")}
    return {**env, **extra}


def _dry(target, *args, **extra):
    res = subprocess.run(["make", "-n", "-s", "--no-print-directory", "-C", str(ROOT), target, *args],
                         env=_env(**extra), capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    return res.stdout


def _run(tmp_path, target, *args, state=(), state_err="", state_rc=0, make_opts=(), **extra):
    """Run the recipe for real, with `terraform` and `az` faked first on the PATH (they record);
    `terraform state list` prints `state`, the addresses of the workspace's state, writes
    `state_err` on stderr and exits with `state_rc`."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "calls.log"
    log.write_text("")
    state_file = tmp_path / "state.txt"
    state_file.write_text("".join(f"{a}\n" for a in state))
    err_file = tmp_path / "state_err.txt"
    err_file.write_text(state_err)
    for tool in ("terraform", "az"):
        fake = bin_dir / tool
        fake.write_text(f'#!/bin/sh\necho "{tool} $*" >> "$FAKE_LOG"\n'
                        'case "$*" in *"state list"*) cat "$FAKE_STATE"; cat "$FAKE_STATE_ERR" >&2; '
                        'exit "$FAKE_STATE_RC";; esac\n')
        fake.chmod(0o755)
    env = _env(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", FAKE_LOG=str(log),
               FAKE_STATE=str(state_file), FAKE_STATE_ERR=str(err_file), FAKE_STATE_RC=str(state_rc),
               **extra)
    res = subprocess.run(["make", "-s", "--no-print-directory", *make_opts, "-C", str(ROOT), target, *args],
                         env=env, capture_output=True, text=True, timeout=60)
    return res.returncode, res.stdout + res.stderr, log.read_text().splitlines()


@pytestmark_make
@pytest.mark.parametrize("target,marker", [("celebrimbor-plan", ' plan -var="topo_filter=[$filter]"'),
                                            ("celebrimbor-up", ' apply -var="topo_filter=[$filter]"'),
                                            ("celebrimbor-down", "targets='")])
def test_a_targeted_topology_is_guarded_then_planned_on_its_targets_alone(target, marker):
    out = _dry(target, "TOPO=ephemeral")
    lines = out.splitlines()
    guard = next(i for i, ln in enumerate(lines) if "az account show" in ln)
    tf = next(i for i, ln in enumerate(lines) if ln.lstrip().startswith("terraform "))
    assert guard < tf, "the subscription guard does not come before terraform"
    (call,) = [ln for ln in lines if marker in ln]
    assert re.findall(r"-target=([\w.]+)", call) == _makefile_targets()
    assert "azurerm_resource_group.ephemeral" not in out
    if target == "celebrimbor-down":
        assert 'destroy $targets -var="topo_filter=[$filter]"' in out


@pytestmark_make
@pytest.mark.parametrize("target", ["celebrimbor-plan", "celebrimbor-up", "celebrimbor-down"])
def test_multinic_and_sharednsg_are_unchanged(target):
    out = _dry(target, "TOPO=multinic,sharednsg")
    assert "-target=azurerm_virtual_network.ephemeral" not in out and "az account show" not in out
    if target == "celebrimbor-down":
        assert "targets='-target=azurerm_resource_group.multinic[0] -target=azurerm_resource_group.sharednsg[0]'" in out
    else:
        assert re.search(r'(plan|apply) -var="topo_filter=\[\$filter\]";', out)


@pytestmark_make
@pytest.mark.parametrize("target", ["celebrimbor-plan", "celebrimbor-up", "celebrimbor-down"])
def test_a_targeted_topology_mixed_with_another_is_refused_before_terraform(tmp_path, target):
    code, out, calls = _run(tmp_path, target, "TOPO=ephemeral,multinic")
    assert code != 0
    assert "mixes a targeted topology (ephemeral) with others (multinic)" in out
    assert calls == []


# make splits a list on every blank (space, tab, newline, \r, \v, \f), the recipes' awk on commas
# alone: `ephemeral\t` gave ephemeral's -target, but topo_filter=["ephemeral\t"], the topology off,
# and a targeted apply that planned the destruction of the disposable VMs (EPH1b, M6025, M6026).
_BLANK_TOPOS = ["ephemeral ", "ephemeral\t", "multinic\tsharednsg", "ephemeral\n", "ephemeral\r",
                "ephemeral\v", "ephemeral\f", "ephemeral,\tmultinic"]


@pytestmark_make
@pytest.mark.parametrize("target", ["celebrimbor-plan", "celebrimbor-up", "celebrimbor-down", "celebrimbor-init"])
@pytest.mark.parametrize("topo", [",", ",,", "a,,b", "ephemeral,", ",ephemeral", "multinic,,sharednsg",
                                  *_BLANK_TOPOS])
def test_a_topo_with_an_empty_element_is_refused_before_terraform(tmp_path, target, topo):
    """The cross-review of EPH1 (B1): `TOPO=,` made an empty list, so an empty -target list, and the
    scoped branch of the down ran `terraform destroy` with no -target at all, past CONFIRM. Any TOPO
    that holds an empty element or a blank (a tab too: EPH1b) is refused before terraform, init
    included, and before az: the fake terraform and az record nothing."""
    code, out, calls = _run(tmp_path, target, f"TOPO={topo}")
    assert code != 0
    assert "holds an empty or blank element" in out and "terraform is not run" in out
    assert calls == []


@pytestmark_make
@pytest.mark.parametrize("target", ["celebrimbor-plan", "celebrimbor-up", "celebrimbor-down", "celebrimbor-init"])
@pytest.mark.parametrize("topo", ["\t", " ", "\tephemeral", " ephemeral", *_BLANK_TOPOS])
def test_a_blank_topo_from_the_environment_is_refused_before_terraform(tmp_path, target, topo):
    """EPH1b: from the environment, make keeps a leading blank too (on the command line, it strips it,
    and awk then reads the same value). `TOPO=$'\t'` exported is refused like the rest, before
    terraform and before az."""
    code, out, calls = _run(tmp_path, target, TOPO=topo)
    assert code != 0
    assert "holds an empty or blank element" in out and "terraform is not run" in out
    assert calls == []


@pytestmark_make
@pytest.mark.parametrize("topo", [",", ",,"])
def test_the_scoped_down_refuses_an_empty_target_list_even_past_the_check(tmp_path, topo):
    """Defence in depth: the check skipped (`make -o celebrimbor-topo-check`), the scoped branch of the
    down still runs no destroy without a -target."""
    code, out, calls = _run(tmp_path, "celebrimbor-down", f"TOPO={topo}",
                            make_opts=("-o", "celebrimbor-topo-check"))
    assert code != 0
    assert "no -target to pass" in out
    assert not [c for c in calls if " destroy" in c]


@pytestmark_make
def test_a_well_formed_topo_list_passes_the_check_as_before(tmp_path):
    code, out, calls = _run(tmp_path, "celebrimbor-down", "TOPO=multinic,sharednsg")
    assert code == 0, out
    (destroy,) = [c for c in calls if " destroy" in c]
    assert ("-target=azurerm_resource_group.multinic[0] -target=azurerm_resource_group.sharednsg[0]"
            in destroy)


@pytestmark_make
@pytest.mark.parametrize("jobs", [(), ("-j4",)])
def test_init_waits_for_the_topo_check_even_in_parallel(tmp_path, jobs):
    """The cross-review of EPH1 (P1): init depends on the check, so a refused TOPO runs no
    `terraform init`, called alone or under `make -j` (make 4.3 has no --shuffle to force the order)."""
    code, out, calls = _run(tmp_path, "celebrimbor-init", "TOPO=ephemeral,multinic", make_opts=jobs)
    assert code != 0 and "mixes a targeted topology" in out
    assert calls == []
    code, out, calls = _run(tmp_path, "celebrimbor-up", "TOPO=ephemeral,multinic", make_opts=jobs)
    assert code != 0 and calls == []


@pytestmark_make
def test_init_without_topo_is_unchanged(tmp_path):
    code, out, calls = _run(tmp_path, "celebrimbor-init")
    assert code == 0, out
    assert calls == ["terraform -chdir=infra/terraform init"]


_ALIVE = ['azurerm_linux_virtual_machine.ephemeral["a"]', 'azurerm_linux_virtual_machine.ephemeral["b"]',
          "azurerm_linux_virtual_machine.gondolin", "azurerm_network_security_group.celebrimbor"]
_GONE = ["azurerm_linux_virtual_machine.gondolin", "azurerm_network_security_group.celebrimbor",
         "data.azurerm_resource_group.ephemeral_bench[0]"]


@pytestmark_make
@pytest.mark.parametrize("topo", [(), ("TOPO=multinic",), ("TOPO=sharednsg",), ("TOPO=multinic,sharednsg",)])
def test_an_untargeted_apply_is_refused_while_the_disposable_vms_live(tmp_path, topo):
    """The review of EPH1: any apply that is not targeted on them (no TOPO, multinic, sharednsg) has
    the topology off, so it would destroy them. While the state holds them, it is refused before
    terraform apply."""
    code, out, calls = _run(tmp_path, "celebrimbor-up", *topo, state=_ALIVE)
    assert code != 0
    assert "The disposable bench VMs (TOPO=ephemeral) are alive" in out
    assert "make celebrimbor-down TOPO=ephemeral" in out
    assert not [c for c in calls if " apply" in c]


@pytestmark_make
@pytest.mark.parametrize("topo", [(), ("TOPO=multinic",), ("TOPO=sharednsg",)])
def test_without_the_disposable_vms_in_the_state_the_untargeted_apply_runs_as_before(tmp_path, topo):
    code, out, calls = _run(tmp_path, "celebrimbor-up", *topo, state=_GONE)
    assert code == 0, out
    (apply,) = [c for c in calls if " apply" in c]
    assert "-target" not in apply
    assert "alive" not in out


# What terraform 1.14.9 (the CI's) writes when the workspace has no state yet, local backend: on
# stderr, in colour, exit 1 (measured offline, 08/12; kept with its colour codes).
_NO_STATE = ("\x1b[31mNo state file was found!\n\nState management commands require a state file. Run this "
             "command\nin a directory where Terraform has been run or use the -state flag\nto point the "
             "command to a specific state location.\x1b[0m\x1b[0m\n")


@pytestmark_make
@pytest.mark.parametrize("state_err", ["Error: Failed to load state: open terraform.tfstate.d/default/"
                                       "terraform.tfstate: permission denied\n",
                                       "Error: Error acquiring the state lock\n", ""])
def test_the_alive_guard_closes_on_a_state_it_cannot_read(tmp_path, state_err):
    """The cross-review of EPH1 (B2): a `state list` that failed was read as "no disposable VM", and
    the apply ran, which reads the state again and may then plan their destruction. Now any failure
    but the absence of a state refuses, before terraform apply."""
    code, out, calls = _run(tmp_path, "celebrimbor-up", state_err=state_err, state_rc=1)
    assert code != 0
    assert "could not be read" in out and "Nothing is run" in out
    assert not [c for c in calls if " apply" in c]


@pytestmark_make
@pytest.mark.parametrize("topo", [(), ("TOPO=multinic",)])
def test_the_alive_guard_lets_the_first_apply_of_a_new_workspace_run(tmp_path, topo):
    code, out, calls = _run(tmp_path, "celebrimbor-up", *topo, state_err=_NO_STATE, state_rc=1)
    assert code == 0, out
    (apply,) = [c for c in calls if " apply" in c]
    assert "-target" not in apply
    assert "could not be read" not in out and "alive" not in out


@pytestmark_make
def test_the_alive_guard_reads_an_empty_state_as_no_disposable_vm(tmp_path):
    code, out, calls = _run(tmp_path, "celebrimbor-up", state=(), state_rc=0)
    assert code == 0, out
    assert [c for c in calls if " apply" in c]


@pytestmark_make
@pytest.mark.parametrize("target", ["celebrimbor-plan", "celebrimbor-down"])
def test_the_alive_guard_is_on_the_untargeted_apply_alone(target):
    # The plan stays read-only and free; the targeted ones never read the state for it.
    assert "state list" not in _dry(target, "TOPO=multinic")
    assert "state list" not in _dry("celebrimbor-up", "TOPO=ephemeral")
    assert "state list" in _dry("celebrimbor-up") and "state list" in _dry("celebrimbor-up", "TOPO=multinic")


@pytestmark_make
def test_without_the_subscription_terraform_is_not_run(tmp_path):
    code, out, calls = _run(tmp_path, "celebrimbor-up", "TOPO=ephemeral", AZURE_SUBSCRIPTION_ID="")
    assert code != 0 and "AZURE_SUBSCRIPTION_ID est vide" in out
    assert not [c for c in calls if c.startswith("terraform")]


@pytestmark_make
@pytest.mark.parametrize("instance,ns", [("default", ""), ("ci", "-ci")])
def test_the_immediate_backup_of_both_vms_guarded_first(instance, ns):
    out = _dry("celebrimbor-ephemeral-backup", f"INSTANCE={instance}")
    lines = out.splitlines()
    guard = next(i for i, ln in enumerate(lines) if "az account show" in ln)
    backup = next(i for i, ln in enumerate(lines) if "backup-now" in ln)
    assert guard < backup
    assert "for k in a b; do" in out and f"vm=vm-celebrimbor-ephemeral-$k{ns};" in out
    assert (f"az backup protection backup-now --resource-group rg-celebrimbor{ns} --vault-name "
            f"rsv-celebrimbor-erebor{ns}") in out
    assert "--backup-management-type AzureIaasVM --container-name $vm --item-name $vm --retain-until $until" in out
    assert "date -u -d '+7 days' +%d-%m-%Y" in out
    # The names the Makefile writes are the ones Terraform gives (topo_ephemeral.tf, locals.tf).
    code = TOPO.read_text(encoding="utf-8")
    assert 'name                = "vm-${local.project}-ephemeral-${each.key}${local.ns}"' in code
    assert 'name                = "rsv-${local.project}-${local.cfg.rsv_name}${local.ns}"' in code
    assert re.search(r"^rsv_name: erebor\b", (TF_DIR / "config.yaml").read_text(encoding="utf-8"), re.M)


# ── No name of a disposable VM committed on Imladris's side ───────────────────────────────────

def test_the_ephemeral_list_of_imladris_is_ignored_by_git_and_its_example_kept():
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout (a mutant's copy)")

    def ignored(rel: str) -> bool:
        done = subprocess.run(["git", "check-ignore", "-q", "--no-index", rel], cwd=ROOT,
                              capture_output=True, check=False)
        assert done.returncode in (0, 1), done.stderr
        return done.returncode == 0

    assert ignored("infra/glorfindel-host/ephemeral.auto.tfvars")
    assert not ignored("infra/glorfindel-host/ephemeral.auto.tfvars.example")
    tracked = subprocess.run(["git", "ls-files", "infra/glorfindel-host"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.split()
    assert "infra/glorfindel-host/ephemeral.auto.tfvars" not in tracked
