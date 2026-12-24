# Evaluate on your infrastructure — read-only on Azure

[← Back to the README](../../README.md)

**The guide, step by step and replayed from zero** (French): [`docs/demarrer/bleu.md`](../demarrer/bleu.md) — one path (Docker, `make profile-discover`), checked first by `make doctor`. Below, the same evaluation in short.

The fastest, safest way to see Glorfindel: point it at your existing Log Analytics Workspace with **read-only** credentials and watch a week of recommendations. It detects and reasons on your real signals but **cannot change anything on Azure** — no Contributor role, no write API. The pitch to a colleague: *"see what I'd have done on your real signals; I can't touch a thing."*

**What leaves your machine.** Read-only on Azure is not "nothing leaves":
- **To the model's provider** (Anthropic by default), on each decision: the detection's rows — log excerpts, with the VM's name and resource id, addresses, user and process names as the logs hold them —, the results of the investigative queries, the incident's context, a few similar past decisions from the local memory (real ones, stored less than 90 days ago — `memory.max_age_days`; none on a grave technique — ransomware, destruction, exfiltration —, nor when a VM is released after a restore) and the VM's isolation state. With the enquiry's loop switched on (`GLORFINDEL_ENQUIRY=loop`, off by default — `fixed`, today's enquiry, unchanged), more leaves: at each of the enquiry's turns (at most five a decision), the detection's row, the technique's sheet of hypotheses, the reads it may ask and every read done with its rows (at most ten a read, each value cut: `Syslog`, `Perf`, `Heartbeat`, the backup vault's jobs and activity log), and the last enquiry on the same VM and rule (never on a grave technique); then the same reads, with their state, in the decision's message ([`docs/raisonnement.md`](../raisonnement.md) §10.4). Proposing a detection rule (`glorfindel propose-rules`, the purple loop) sends the technique and the columns of your log tables (`getschema`). The model's answer is a proposal: deterministic guards decide what may run, whatever it says (the [threat model](../design/modele-de-menace.md), « Le fournisseur du modèle »).
- **To your alert channel**, if you set one: each card, to the webhook or the Discord bot.
- **Nowhere else**: the memory (ChromaDB) and its embedding model run locally; Eregion sends no telemetry of its own.

**Nothing to install on your VMs.** Eregion installs no agent and no package on a customer's VMs: it reads what Azure Monitor already collects in your Log Analytics workspace (`Perf`, `Syslog`, `Heartbeat`, the Activity log), and acts through Azure's APIs; the cut of a VM's open sessions, at an isolation, is a command run through Run Command, by the VM's own Azure agent. auditd (AUD1, WRT1) is an optional enrichment, for the bench and acceptance runs only: off by default (`auditd_enabled`, `auditd_write_watch_enabled` in Celebrimbor's `terraform.tfvars`), set on the bench's VMs only. If you already run an EDR, Eregion should read it first, before anything is added to a VM: Defender for Cloud's and Sentinel's alerts as signals, by the workspace it already reads (DEF1, a design, nothing switched on: [`docs/design/alertes-hebergeur.md`](../design/alertes-hebergeur.md)).

To keep the logs in-house, run a local model: `GLORFINDEL_LLM_MODEL=ollama/<model>` (and `GLORFINDEL_LLM_BASE_URL`), or `--model ollama/<model>` on `glorfindel watch` — or a provider under your own contract (Azure OpenAI in your tenant). Validated models, and how to compare them on your cases: `make llm-compare` (« Cost of running Glorfindel », below).

**1. Create a Reader-only service principal** (no write permission anywhere):

```bash
az ad sp create-for-rbac --name "glorfindel-eval" --role Reader \
    --scopes /subscriptions/<SUBSCRIPTION_ID>
az role assignment create --assignee <appId> \
    --role "Log Analytics Reader" --scope /subscriptions/<SUBSCRIPTION_ID>
```

**2. Install and wire the credentials** — this short path runs Glorfindel from the venv, which reads `AZURE_CLIENT_*` (the guide's Docker path sets `GLORFINDEL_AZURE_CLIENT_*` and `EREGION_CONSOLE_AZURE_CLIENT_*` instead, one pair per container):

```bash
git clone https://github.com/grootcyber/eregion && cd eregion && make install
export AZURE_CLIENT_ID=<eval-sp-app-id>
export AZURE_CLIENT_SECRET=<eval-sp-secret>
export AZURE_TENANT_ID=<tenant-id>
export AZURE_SUBSCRIPTION_ID=<subscription-id>
export ANTHROPIC_API_KEY=<key>      # or GLORFINDEL_LLM_MODEL=ollama/<model> + GLORFINDEL_LLM_BASE_URL
```

**3. Point Glorfindel at your workspace** — the LAW ID lives in `glorfindel-config.yaml`, **not** an env var (there is no `AZURE_WORKSPACE_ID`):

```bash
cp glorfindel-config.yaml.example glorfindel-config.yaml
# set monitoring_backends[0].workspace_id to your LAW customer ID:
#   az monitor log-analytics workspace show -g <rg> -n <name> --query customerId -o tsv
# A single azure_monitor backend is enough — the rules bind to it automatically.
```

> Skip step 3 and detection silently never fires — `watch` resolves the workspace from this file only.

> **If you'll use `restore_from_backup` (T1486 recovery)**, also set `restore_staging_storage` on the `azure_backup_vault` backend. Azure restores a VM by first writing the recovered disks to a *throwaway* storage account, then attaching them — this is **not** the vault's storage, just a scratch area in the VM's region (any Standard LRS account). Restoring from the *immutable vault tier* (the copy ransomware can't have touched) requires it. Detection and isolation don't; without it, only `restore` stops — with a message explaining exactly this.

**4. Run observe-only** (`human_only` default — nothing executes):

```bash
export GLORFINDEL_READ_ONLY=1
mkdir -p runs && .venv/bin/glorfindel watch runs/ --rules glorfindel/rules/azure/detection_rules.yaml   # terminal 1
.venv/bin/eregion console                                                                           # terminal 2, same variables
```

`GLORFINDEL_READ_ONLY=1` guarantees no write API is ever called; `human_only` holds every recommended action *before* the connector is touched (you see `mode_hold` escalations, never permission errors).

**5. Read the recommendations** — the value is in what Glorfindel *would* have done:
- **The Eregion console** (`eregion console` → http://localhost:7007; formerly the War Room, `glorfindel war-room` still works) — an overview, then a page per agent: **Glorfindel** (live cards, `OBSERVE-ONLY` badge, each escalation with the held action + confidence + forensic steps, the cards to judge), **Annatar** and **Gothmog** (what they ran and what Glorfindel made of it — greyed until this host holds their runs), and **Config**. Glorfindel is always there; Annatar and Gothmog require it. It listens on `127.0.0.1` by default (Docker publishes `127.0.0.1:7007`) and always asks for a token — the console can trigger real Azure actions. At its first start without `EREGION_CONSOLE_TOKEN`, it draws one and keeps it in `~/.eregion/console/token` (mode 600), its own directory, which no other service mounts. The token is never printed, so it never reaches the containers' logs: `make console-url` gives the URL to open (`make glorfindel-start` runs it), from the environment's token or that file. A session lasts 12 hours; `make console-rotate` draws a new token and ends every session of the former one (on Imladris (formerly H0), whose `host.env` sets the token, `make imladris-console-rotate` turns it from the workstation, and `#deploy` reminds to do it again 90 days later). To choose the token, set `EREGION_CONSOLE_TOKEN` (its former name, `GLORFINDEL_WARROOM_TOKEN`, is still read); scripts send `Authorization: Bearer <token>`. It answers under `localhost` / `127.0.0.1` only, or a name listed in `EREGION_CONSOLE_HOSTS` (compose passes it), and refuses a change from another origin. Design: [`docs/design/console.md`](../design/console.md).
- **`glorfindel pending`** — same on the CLI.

> ⚠ **For the first observe run, disable `data-exfiltration-blob`** — it fires on `PutBlobCount >= 1` from any RFC-1918 source, too noisy on real workloads. Turn it off in your own layer of rules, never in the shipped base (an update replaces it): `mkdir -p ~/.glorfindel && printf 'disable: [data-exfiltration-blob]\n' >> ~/.glorfindel/client_rules.yaml`, before the watch starts — it reads the rules at startup; `glorfindel rules` shows it off. The other rules are safe to leave on. A hosted watch's own writes to its return channel (`EREGION_WATCH_CHANNEL`) never fire it: they are set aside by the watch's identity, its container and its objects only, and counted on the rule (SLF1).

## Cost of running Glorfindel, and the model

**Cost of running Glorfindel on existing infrastructure**: LLM API only (Anthropic default) — ~$0.05–0.10 per run (<$2/month for regular testing). **Free, local and air-gapped with Ollama** — validated with a real-model harness (`scripts/llm_smoke.py`), scored on *integration* (valid tool-calls) and *judgment* (act on clear threats, escalate on ambiguous). Compare several models side by side in one command: `make llm-compare` (or a single model: `make llm-smoke MODEL=ollama/<model> [RUNS=5]`).

Local-model verdict (6 models × 3 runs over 8 cases — the 5 TTPs Annatar can launch plus 3 ambiguous/sub-threshold traps, 2026-07):

| Model | Integration | Judgment | Overconf err |
|---|---|---|---|
| `qwen2.5` | 24/24 | 20/24 | 4 |
| `gemma4` | 24/24 | 19/24 | 5 |
| `command-r7b` | 22/24 | 18/24 | 4 |
| `qwen3` | 23/24 | 17/24 | 6 |
| `gemma3` | 24/24 | 17/24 | 7 |
| `qwen3.5` | **0/24** | 0/24 | **unusable** — never emits a tool-call under Ollama |

**The model must support tool-calling** — and newer isn't safer: the newest model here (`qwen3.5`) fails completely, and the harness catches it in seconds. `mistral-nemo` and `llama3.1` also work; `llama3.2-3b` is too weak.

**Calibration matters as much as judgment — and confidence is not a safety mechanism.** The harness scores whether a model's self-reported confidence earns the autonomy gate's trust (`confidence < 0.7 → escalate`), counting *overconfident errors* (wrong **and** confidence ≥ 0.7 — the ones the gate can't catch). The revealing cases are **sub-threshold look-alikes**: a 5 MB/s disk write (149× below the real ransomware) or a `sudo apt-get update` (routine admin, not priv-esc). On easy cases the models look perfectly calibrated; on these, *every* usable model over-acts — it isolates the VM — and does so *more* confidently when wrong than when right (`conf|wrong` ≈ 0.90–0.98 vs `conf|correct` ≈ 0.79–0.87). The 0.7 gate is structurally blind to this. It's also a signal that is **characterized** (a `MaxWrite` value *is* a recognized indicator) yet **sub-threshold**, so the uncharacterized-signal guardrail doesn't fire either — the failure slips between both gates.

One reassurance the harness deliberately strips away: in production these two cases never reach `decide()` at all. The detection rules floor the magnitude themselves (`MaxWrite > 50 MB/s`, `FailedAttempts ≥ 10`), so the deterministic RulePoller filters a sub-threshold signal *before* the model ever sees it. The harness injects the row directly to probe the model **in isolation** — the right way to measure raw judgment, but stricter than the running system. The residual real-world risk is therefore not `decide` but a *weakly-thresholded, LLM-authored* detection rule: the magnitude floor belongs in rule-authoring, not in the decision step.

That sounds alarming but its blast radius is bounded **by design, not by trusting the model**: the over-reaction here is `isolate_vm`, which is **reversible**; the destructive gate blocks truly destructive actions *regardless* of confidence; and autonomy is resolved **per asset** — the default is `human_only` (nothing runs unattended), `non_disruptive` is opt-in per non-critical asset, and `allow_destructive` is a separate axis. With proper alerting an over-isolation is a page and a one-click release, not a loss. So the practical takeaway is not "pick the model with zero overconfident errors" (harder tests show none stays at zero) but **never delegate safety to LLM confidence** — gate it on action reversibility, asset criticality, mode, and alerting. This eval empirically validates *why* `human_only` is the default. Run `make llm-compare` and read the `overconf err` column.

[← Back to the README](../../README.md)
