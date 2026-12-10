# Try it in a sandbox — full attack/defense loop (optional)

[← Back to the README](../../README.md)

Want to watch the **red→blue loop** end to end (Annatar attacks, Glorfindel responds and recovers)? The Terraform sandbox below provisions a disposable target for exactly that. **Not needed to evaluate on your own infra** — that's the read-only path, [Evaluate on your infrastructure](evaluate.md#evaluate-on-your-infrastructure--read-only-on-azure). Glorfindel gets one service principal per service, each with only the rights its code uses, on the bench's resource groups — never Contributor on the subscription; Annatar attacks from Orodruin, with the managed identity `make orodruin-up` gives it, per enrolled VM.

## 1. Deploy the test infrastructure

> **Skip this step if you already have Azure VMs, a Log Analytics Workspace, and NSGs.**
> The Terraform provisions **Celebrimbor** — a disposable, modular test infrastructure for running
> Annatar attack simulations safely (Celebrimbor is the builder; Annatar=red, Glorfindel=blue).
> Glorfindel works on any existing Azure infrastructure — the test infra is not a prerequisite.

Everything is provisioned by Terraform — Log Analytics Workspace, VM, NSG, Backup vault, Data Collection Rule, StorageBlobLogs diagnostic settings, and Managed Identity role assignment. The stack is namespaced by Terraform workspace (`INSTANCE=`), so parallel ephemeral stacks coexist.

```bash
cp infra/terraform/terraform.tfvars.example infra/terraform/terraform.tfvars
# edit terraform.tfvars — set your SSH public key and notification email
make celebrimbor-up          # baseline (vm-celebrimbor-gondolin, law-celebrimbor-amonsul, rsv-celebrimbor-erebor);
                             # the plan is shown and asks for « yes » — YES=1 applies it unread
make celebrimbor-output      # → glorfindel-config.yaml fragment (workspace_id, vault) — no copy-paste
# → full test infrastructure in one command (~5 min). make celebrimbor-down to tear it down.
```

**What gets deployed** (all in one resource group, enrolled as the bench: `eregion-target=celebrimbor`, `eregion-zone=bench`):

| Resource | SKU | Purpose |
|---|---|---|
| Linux VM | Standard_D2as_v6 (2 vCPU, 8 GB) | Attack target |
| Managed disk | Standard LRS 32 GB | Test data volume |
| Log Analytics Workspace | PerGB2018 | Detection source |
| Data Collection Rule | — | Perf + Syslog → LAW |
| Recovery Services Vault | Standard LRS | VM backup for restore |
| Storage account | Standard LRS | Exfiltration target (T1041) |
| NSG | — | Isolation + IP block |
| Public IP | Standard Static | SSH access |

Optional, off by default (IDI1): a **test identity in Entra ID** — a single-tenant application and its service principal, no secret, no right — the target of a public identity technique, still to be chosen. An identity carries no ARM tag, so it is enrolled by two keys, one per plane: the application's own Graph tags (`eregion-target=celebrimbor`, `eregion-zone=bench`) **and** the bench's resource group naming it (`eregion-identities`); either key alone enrolls nothing. `entra_test_identity_enabled = true`, then `make celebrimbor-identity-plan` / `celebrimbor-identity-up` (`docs/operations.md`, « L'identité de test du banc (IDI1) »).

Optional, off by default (IDI1b): **test users in Entra ID**, held by the bench's **restricted administrative unit** — the target of IR1's user verbs. A user carries no tags either, so it is enrolled by two halves: the unit holding it (its id pinned, never looked up by name) **and** the custom security attribute `Eregion.eregionTarget` / `eregionZone` on the user; no role, no group, no licence. The azuread provider cannot make a unit restricted nor define an attribute set: `make celebrimbor-unit-prepare` does it through Microsoft Graph, then `entra_bench_unit_enabled = true` and `make celebrimbor-users-plan` / `celebrimbor-users-up` (`docs/operations.md`, « Les utilisateurs de test du banc (IDI1b) »).

Optional, off by default (BRO1): a **read-only identity for the Claude session « Banc »**, which reads the bench's detections and reports without asking the maintainer each time — never for a code lot. A single-tenant application and its service principal, holding **Log Analytics Reader on the bench's workspace alone**; it signs in with a certificate whose private key is drawn on the operator's machine (`make celebrimbor-reader-key`, 30 days by default) and never enters the Terraform state. `bench_reader_enabled = true`, then `make celebrimbor-reader-plan` / `celebrimbor-reader-up` / `celebrimbor-reader-profile`; the session signs in and queries with `scripts/bench_reader.py`, which refuses inside a code session (`docs/operations.md`, « L'identité de lecture du banc (BRO1, #614) »).

**Cost of the test sandbox** (West Europe, pay-as-you-go — only if you deploy the Terraform):

| Item | Monthly cost |
|---|---|
| VM compute (~6h/day, auto-shutdown at 23:00 UTC) | ~$10–15 |
| Disks + Public IP (always billed) | ~$7 |
| Azure Backup (daily, 7-day retention) | ~$5–10 |
| Log Analytics (<1 GB/month for test runs) | <$3 |
| Storage account | <$1 |
| **Total sandbox** | **~$25–35/month** |

> The VM auto-shuts down at 23:00 UTC daily. Start it before each run: `az vm start -g rg-celebrimbor -n vm-celebrimbor-gondolin`. Compute is only billed when running.

## 2. Install Eregion

**Option A — local (dev)**

Base install is the same `make install` as the [eval section](evaluate.md#evaluate-on-your-infrastructure--read-only-on-azure). The difference for the sandbox: Glorfindel acts (isolates, blocks, snapshots, restores once you approve), so it needs write rights — only those, on the bench's resource groups. Five custom roles (`infra/identities/`) and one principal per service: the watch gets Reader + Log Analytics Reader + **Eregion Glorfindel Response**, and **Eregion Glorfindel Session Drain** (Run Command, to cut the sessions of a VM it isolates) on each VM it defends (an explicit list: `session_drain_vms` on Imladris (formerly H0)), never on a group; the console and the bot also get **Eregion Glorfindel Restore** (a restore is always a human's), with **Restore Neutralize** on each VM the restore defends and **Restore Staging** (the staging account's keys) on that one account — the full commands, the rotation of the secrets and how to retire a former shared principal: [`docs/operations.md`](../operations.md), « Identités Azure ».

```bash
git clone https://github.com/grootcyber/eregion && cd eregion && make install
cp .envrc.example .envrc   # fill in ANTHROPIC_API_KEY + Azure creds

SUB=$(az account show --query id -o tsv); RG=rg-celebrimbor   # read, never typed (az account set first for another one)
GUID='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
if printf %s "$SUB" | grep -qE "$GUID"; then    # not a GUID (az login missing): nothing runs
  for r in response restore session-drain restore-neutralize restore-staging; do
    sed "s|<SUBSCRIPTION_ID>|$SUB|" infra/identities/glorfindel-$r.json > /tmp/eregion-role-$r.json
    az role definition create --role-definition @/tmp/eregion-role-$r.json
  done
  az ad sp create-for-rbac --name "eregion-glorfindel-watch"     # → GLORFINDEL_AZURE_CLIENT_ID / _SECRET
  az role assignment create --assignee <appId> --role Reader --scope /subscriptions/$SUB/resourceGroups/$RG
  az role assignment create --assignee <appId> --role "Eregion Glorfindel Response" \
    --scope /subscriptions/$SUB/resourceGroups/$RG
  az role assignment create --assignee <appId> --role "Eregion Glorfindel Session Drain" \
    --scope <id of each VM it defends>    # VM by VM, never the group
else echo "SUB is not a GUID: az login, then run the block again"; fi
# … the console and the bot the same way, plus "Eregion Glorfindel Restore" (docs/operations.md)
```

**Option B — Docker**

```bash
make build              # builds eregion-annatar + eregion-glorfindel images
make annatar-shell      # 🔴 interactive shell — alias: ar
make glorfindel-shell   # 🔵 interactive shell — alias: gf
```

**Option C — Docker Compose (watch + console together)**

```bash
make glorfindel-start   # start watch + the console → http://localhost:7007  (refuses to start without AZURE_SUBSCRIPTION_ID; ALLOW_NO_AZURE=1 for a demo)
make glorfindel-logs    # tail service logs
make glorfindel-dev     # auto-reload on code change (docker compose watch)
make glorfindel-stop    # stop all services
```

State, history, and ChromaDB model cache are persisted on the host (`~/.glorfindel/`, `~/.cache/chroma/`; `~/.annatar/` holds only Annatar's shell: its `.bashrc` and its history).

The images run **non-root** as your own UID/GID (baked in by `make build` via `id -u`/`id -g`), so the container and your local `glorfindel` CLI share the same host state without ownership clashes. Upgrading from an older root-built image once? Reclaim the files it wrote with `make fix-state-ownership`.

## 3. Run your first attack/defense loop

**No attack is launched from your machine.** Here the injectors stay passive: `annatar list`, `annatar validate`, `annatar run … --dry-run`, `gothmog preflight`; a real run is refused — no live watch here, or Orodruin's contract `passive` — and touches nothing. A real attack runs from **Orodruin**, the disposable host of the injectors, on enrolled targets only, behind a live Glorfindel watch whose signed heartbeat Orodruin reads on the return channel — today the hosted watch, Imladris (a watch on your machine cannot reach Orodruin yet).

The whole order, from zero — Celebrimbor, the identities, Imladris, Orodruin and its pinned keys, the enrollment, a first attack and its proof, the teardown — with the cost and the time of each step, is the bench guide (French): [`docs/demarrer/banc.md`](../demarrer/banc.md). `make doctor PROFILE=bench` says what is missing before the first attack. To drive the bench from a phone — always the same commands, typed on the workstation through a private network and an SSH server that takes a hardware-held key alone (`make bench-run`, `make bench-restore`, `make imladris-tunnel-check`), and to open the console of Imladris there through the workstation's tunnel, armed on demand for 12 hours at most (`make imladris-tunnel-on`, `make imladris-tunnel-off`) — see [`docs/demarrer/mobile.md`](../demarrer/mobile.md) (French).

Once the bench, Imladris and Orodruin stand, the first attack (T1136.001, a pinned Atomic Red Team test, on gondolin) and its proof:

```bash
make orodruin-check                      # armed
make orodruin-campaign-plan CAMPAIGN_TARGET=<resource id of vm-celebrimbor-gondolin> \
  CAMPAIGN_DECLARED=annatar/campaign/declared/bl1-reponse.yaml      # → the campaign's id
make orodruin-campaign-run CAMPAIGN=<id>                             # the verdict: detected, missed or unknown
make imladris-campaign-report CAMPAIGN=<id>                          # the report, written on Imladris
make imladris-tunnel                                                 # the console: the Annatar page
```

Before and after a replayed run, two read-only targets read the bench for you, and print no identifier: `make bench-preflight TARGET=<vm>` checks Imladris, its CD, Orodruin's contract, the pairs, the target's mode and quarantine, its last recovery point and each principal's effective rights, one line ✓/⚠/✗ each (exit 1 on a ✗); `make bench-report RUN=<run_id>` composes the run's chronology — the figures from T0, the Run Commands by caller role, the vault's jobs — in Markdown and JSON (`runs/bench/`); `make bench-run` composes it once the run's cycle is written on Imladris, `make bench-restore` once the lift is read (bounded, 10 and 30 min). The preflight also checks the target's calm (started 10 min ago, no Run Command for 10 min: a ✗ that says the minutes left, never a wait) and refuses a VM that carries a Run Command since its last restore (« restore first »); once the request is confirmed, `make bench-run` keeps the newest recovery point only if it was taken after the last restore and outside every quarantine, else takes one through the console's 📸 route by a short pinned port forward, waits for its job (60 min at most) and runs the preflight again (BNC3b). The ransomware guide uses both (`docs/banc-t1486.md`, steps 0 and 8; French).

## 4. Simulate locally (no Azure required)

```bash
python scripts/simulate_annatar.py            # normal flow
python scripts/simulate_annatar.py --ids-gap  # detection_timeout flow
```

The script writes the run's signals to a temporary file, then runs `glorfindel respond <file> --dry-run` on it (no watch needed; a model key, no Azure credential). It no longer goes through `runs/`: the watch only takes the events an injector emits there (`attack_started`, `detection_missed`), and refuses the simulated `detection` and `recovery_complete`. The simulated `recovery_complete` is not Glorfindel's own (`glorfindel restore --wait` emits that one), so the release it proposes is held for a human.

[← Back to the README](../../README.md)
