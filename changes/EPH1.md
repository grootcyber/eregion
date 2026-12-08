### Added
- **Two disposable bench VMs for a dated bench, set up and torn down by a targeted apply** (EPH1, #1880;
  `docs/operations.md`, "Les VM jetables du banc (EPH1)"). `infra/terraform/topo_ephemeral.tf` adds the
  `ephemeral` topology: two VMs in `rg-celebrimbor`, each with its own VNet and subnet NSG (Glorfindel's
  rules kept on a re-apply, `ignore_changes`), the monitoring agent and the bench DCR (discovery through
  Heartbeat), and protection in the bench vault (daily policy). They are not enrolled and always on. The
  topology stays `enabled: false` in `config.yaml`. `make celebrimbor-plan|up|down TOPO=ephemeral` passes
  only its `-target`s (`TOPO_TARGETS_ephemeral`); a mixed `TOPO=` list is refused before terraform, after
  the subscription guard. While the state holds the disposable VMs, `make celebrimbor-up` refuses any
  apply that is not targeted on them (no `TOPO`, `multinic`, `sharednsg`: the topology is off there,
  the apply would destroy them) before `terraform apply`; without them in the state, nothing changes.
  Nothing in the file references a managed bench resource: the resource group, the DCR, the vault and its
  policy are read by name, so a target pulls nothing from the bench.
  `make celebrimbor-ephemeral-backup` asks for a first recovery point when the apply comes after the
  nightly backup. On the Imladris side, `ephemeral_vms` (in `ephemeral.auto.tfvars`, ignored by git, with
  an `.example`) adds the VMs, for their lifetime, to both the session-drain list and the restore
  neutralisation list, VM by VM. An empty list changes nothing; every terraform test of Imladris pins it
  empty, so a local run stays green while the workstation's file is filled. A VM already in a committed
  list (any case), a name given twice or a path instead of a name are refused at plan. Not on these VMs:
  the VNet flow log (no flow corroboration there) and the `/mnt/testdata` data disk.
  - Tests: `tests/unit/test_bench_ephemeral.py`, `tests/unit/test_glorfindel_host.py`,
    `tests/unit/test_bench_flow_logs.py`; `infra/terraform/tests/ephemeral_target.tftest.hcl` (every bench
    resource poisoned, the targeted plan passes), `infra/terraform/tests/ephemeral.tftest.hcl`,
    `infra/glorfindel-host/tests/ephemeral.tftest.hcl`; mutants M5676 to M5679 (`scripts/mutants/EPH1.py`).
