# Eregion — Cloud Detection & Response, for teams without a SOC

**And the proof it works: measured in shadow on your production, with attacks and failures replayed on a disposable copy.**

Three agents form a closed loop: Annatar attacks, Gothmog breaks, Glorfindel detects and responds. Open source, for cloud workloads — on-call humans and workstations stay with a team or a managed SOC. Azure today; a provider interface is planned for AWS and GCP (the LLM layer is already provider-agnostic).

- **Glorfindel** (blue) — the product. It does two jobs on your cloud logs:
  - **Detects** — continuous rule-based polling (KQL / PromQL …), auto-discovers your assets from their own telemetry (no inventory to maintain), and proposes a new detection rule when an attack slips through (purple-team loop).
  - **Responds** — reasons from the raw signal to choose the minimum effective action and verifies it via the cloud API.
- **Annatar** (red) — launches real MITRE ATT&CK attacks to prove the defense actually works. Today its own scenarios on Azure; from 0.3, adapters to public attack libraries (Atomic Red Team first, then Stratus Red Team) — no home-grown offensive logic.
- **Gothmog** (faults — first fault measured on the bench, 19/10) — declared failures run by a public chaos engine (Azure Chaos Studio first): benign noise Glorfindel must not act on, its own dependencies failing (it must fail closed), a recovery timed.
- Around them, the workshop: **Celebrimbor** builds and enrolls the disposable bench (Terraform); **Orodruin** hosts the injectors, with a guardrail contract checked at startup and a one-command kill switch.

> **Production rule** — never a fault or a destructive action on a real workload. In production, only non-destructive techniques on enrolled VMs, and the full chain on an empty sentinel VM; destructive techniques and faults stay on the reference bench or a twin. *(Coded: every enrolled target carries its zone — `bench`, `twin` or `production` — and every injector goes through one guard, `eregion_core/inscription.py`; anything unknown is refused.)*

**Status — v0.7.2.** Glorfindel runs on Azure, hosted next to the bench, and responds there: on two bench VMs it may act alone, reversibly (`non_disruptive`); everywhere else a human decides (`human_only`, the default). The full loop runs (0.3): from Orodruin, a public technique (Atomic Red Team) and a declared fault (Chaos Studio) on enrolled targets only, what Glorfindel saw measured and reported. 0.4 held the isolation path to its invariants; the 0.4.x releases harden its edges — the console, the log lines, the channels — and its core: the decision, the local state, the injectors. 0.5 measures the loop on real traffic, adds correlation, and closes a second security counter-audit. Released versions and what changed: [`CHANGELOG.md`](CHANGELOG.md); milestones, lots and the five indicators the project is judged by: [`ROADMAP.md`](ROADMAP.md) (French). Security: how to report a vulnerability is in [`SECURITY.md`](SECURITY.md), the boundaries and what holds them in the [threat model](docs/design/modele-de-menace.md) (French).

**The core — a model's decision, bounded by code.** On a VM's detection, the action is chosen by an **LLM** (provider-agnostic via LiteLLM — Anthropic, OpenAI, Azure OpenAI, Ollama, self-hosted), never by a TTP→action table. It reasons over the signal, enriched by follow-up queries run *before* deciding — a fixed set, chosen by code from the detected row, each bounded to the VM; the model does not pick them —, over **past real decisions** (a local memory, ChromaDB: the same rule and VM first, never an exercise, no fine-tuning) and production-validated few-shot examples. What the model may not decide, code decides: a control-plane or identity detection gets its card from code, without a model call, and a deterministic floor (B3a) proposes an isolation, never executes it. Deterministic guards wrap the model: a **confidence gate** (low confidence → forced escalation), the asset's **autonomy mode** (`human_only` by default) and a **safety graph** that blocks destructive actions without human approval regardless of what the model proposes. *(Annatar runs fixed scenarios deterministically and also has a generative campaign layer — `annatar campaign plan` composes an ATT&CK kill-chain from a shared technique catalog, optionally LLM-planned, and materializes replayable scenarios.)*

> **Observe-only by default** — Glorfindel recommends, you decide. Grant it autonomy per asset as you build trust.
> With autonomous containment enabled, measured on the bench on 12 November 2026 (run `20261112T091448Z-b218`, [`docs/banc-t1486.md`](docs/banc-t1486.md), French): **a ransomware VM detected in 141.6 s, quarantined 19.5 s later, its isolation verified on Azure at 7 min 43 s; restored service in 27 min 55 s** (detection, isolation and restore, the human's wait excluded) — the only human step is approving the backup restore. The figures of 9 June 2026 (~1 min to contain, 21m29s to restored service) came from an older architecture, before Imladris (formerly H0), Orodruin and Dagorlad.

**[Watch the loop: an interactive replay →](https://grootcyber.github.io/eregion/replay/)** A ransomware simulation on a bench VM, met in `human_only` (you approve each step), `non_disruptive` (Glorfindel contains alone, a human restores) or the planned `full_auto`. The guards, the quarantine, the proof read back from Azure, and what reaches you on Discord and in the console, in their real formats; times marked measured come from the runs below, the rest is illustrative.

[![The replay, in non_disruptive: Glorfindel swaps every NIC to its quarantine NSG through Azure Resource Manager, and the autonomous action reaches the operator's Discord](docs/replay/preview.png)](https://grootcyber.github.io/eregion/replay/)

**[Where each part stands: the public manual →](https://grootcyber.github.io/eregion/manuel/)** Eregion component by component, as bricks: what is released, what is on `main`, what is in progress and what is planned, release by release. Its source is [`docs/manuel/modules.yaml`](docs/manuel/modules.yaml), which every lot's pull request updates; the page reads the state of the pull requests and issues from GitHub's public API when it loads. A security lot appears there under a neutral title only.

**[Eregion by role: a sheet per reader →](https://grootcyber.github.io/eregion/adoption/)** For a CISO, a CDIO, a CTO, a security engineer, an SRE, a DPO, an MSSP, an auditor or an insurer, an executive: what they fear, what changes for them, three proofs, a five-minute demo, their objection and the next step — and what the project does not promise. Every figure comes from [`docs/proofs.json`](docs/proofs.json), with its date and its source in the repository; `python3 scripts/adoption.py check` refuses one without them.

![Glorfindel's page on sample data: the 360° sky grouped by resource group — Glorfindel at the centre with its DETECT, PROTECT and RECOVER arcs, the bench's VMs as planets around their group's sun, dotted lines for the cards that wait for a human — beside To judge, the live feed, the guardrails and the legend](docs/images/glorfindel/sky.webp)

*Glorfindel's page, on sample data. The 360° sky, grouped by resource group: Glorfindel at the centre, its three modules around it; each VM a planet of its group's sun, its colour what waits on it — purple a card to approve, blue a detection to judge (here on the group itself: its sun is blue). A dotted line is a card that waits for a human, a solid one an action done. To judge, the live feed and the guardrails beside it; on a phone, the same page under four tabs. Rendered by [`scripts/console_shots_glorfindel.py`](scripts/console_shots_glorfindel.py) from the sample bench, as Dagorlad's captures are (`make console-shots`).*

**Measured on the Eregion bench**, not on the sample data above — the overview's five indicators, in observe-only (27 October 2026). Over 30 days: nothing contained alone — human-only —, but Glorfindel would have contained 3 of the 5 attacks it detected (shadow); detection in 107 s and a decision in 2 min (medians); 0 % of the 20 isolations and blocks it recommended on real traffic were judged wrong; 4 of the 5 implemented techniques proven in the last 30 days. Each figure is dated and sourced in [`docs/proofs.json`](docs/proofs.json).

## Dagorlad, the exercise board

![Dagorlad: a wire drawn and its verdict, a refused one removed, a destructive one that asks for its target's name, then the request and the command it gives](docs/images/dagorlad/loop.webp)

- **The red side and the blue side**: Annatar's techniques and Gothmog's faults on the left; Glorfindel and the targets Celebrimbor enrolled, with their zone and autonomy mode, on the right.
- **Draw a wire** from a red card to a target: the server judges it as Orodruin will (enrollment, zone, the production rule, a live watch) and says what to expect — the rule that detects, its delay, what Glorfindel may do — or why it is refused, with a stable code.
- **« Request run from Orodruin »** writes a request and gives a command: you carry it to Orodruin, where the name of each destructive target is typed; Orodruin judges it again and runs the wires one after the other. The console launches nothing; « Stop all » gives Orodruin's kill switch.
- **The model is never told**: it decides as on a real attack; Glorfindel marks the card and the cycle as an exercise, and never recalls one as a precedent. The Runs view shows what it made of it, and the last proof of every technique and fault.
- **Sample data only**: these images are replayed from a fictitious bench (`make console-shots`), never a real one.

![Dagorlad's board on sample data: five wires drawn from the red cards to the enrolled targets, one refused by the production rule, one that will ask for the VM's name](docs/images/dagorlad/board.png)

The whole tour, on sample data (53 s):

https://github.com/user-attachments/assets/95f55619-2a5f-4ea0-9c8c-fbac66f78abb

How to use the board (French): [`docs/dagorlad.md`](docs/dagorlad.md).

## How it works

```mermaid
flowchart LR
    subgraph Red["Annatar — red"]
        A1["Scenario or campaign<br/>MITRE ATT#amp;CK"] --> A2["Real attack<br/>via Run Command"]
    end
    subgraph Az["Azure"]
        VM[("Target VM")] --> LAW[("Log Analytics")]
    end
    subgraph Blue["Glorfindel — blue"]
        RP["RulePoller<br/>deterministic rules"] --> INV["investigate<br/>targeted queries"]
        INV --> DEC["decide<br/>LLM + RAG memory"]
        DEC --> G{"deterministic<br/>guardrails"}
        G -->|"allowed"| EX["act"]
        EX --> VER["verify<br/>read back from Azure"]
        G -->|"held"| ESC["escalate"]
    end
    H["Human<br/>console, Discord, CLI"]
    A2 --> VM
    LAW --> RP
    EX -->|"quarantine, deny, snapshot"| VM
    ESC --> H
    H -->|"approve"| EX
    A2 -. "detection missed" .-> PR["LLM proposes a<br/>grounded rule"]
    PR --> H
    H -->|"approve-rule"| RP
    classDef red fill:#d64545,stroke:#9e2a2a,color:#ffffff
    classDef azure fill:#7b5cd6,stroke:#4f3a99,color:#ffffff
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef warn fill:#fbe3e3,stroke:#d64545,color:#7a1f1f
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    class A1,A2 red
    class VM,LAW azure
    class RP,INV,DEC,EX,PR blue
    class G,VER guard
    class ESC warn
    class H human
    style Red fill:#fdeeee,stroke:#d64545,color:#7a1f1f
    style Az fill:#f1edfc,stroke:#7b5cd6,color:#4f3a99
    style Blue fill:#eaf1fd,stroke:#2f6fd6,color:#1d4a9a
```

More diagrams — processes and shared state, the decision graph, the guardrail chain, the life of an isolation, the reassertion loop — in [`docs/architecture.md`](docs/architecture.md).

**[Interactive, zoomable diagrams →](https://grootcyber.github.io/eregion/schemas/)** — the same diagrams in colour, with pinch / Ctrl + wheel zoom, drag to pan and a full-screen view (French).

**Response loop** — on a detection, Glorfindel first runs targeted investigative queries (which process is writing at 147 MB/s? is a backup agent present?) to enrich the signal before the LLM decides. It then reasons about the observed indicators, past cycles from ChromaDB, and current incident context to choose the minimum effective response. Actions are verified via Azure API. Every cycle is stored in ChromaDB — no fine-tuning required.

**Detection loop** — `detection_rules.yaml` defines continuous polling rules (KQL, PromQL, SPL…). VMs are auto-discovered via LAW Heartbeat — no `resource_id` to maintain. Glorfindel polls independently of any attack simulation.

**Purple team loop** — detection authoring is LLM-generated but **grounded**: anchored on a shared technique catalog *and* the real schema of your log tables (`getschema`), so queries reference columns that actually exist — never hallucinated. Reactively, a missed attack triggers a proposed query; proactively, `glorfindel propose-rules` authors detection for uncovered techniques *before* any attack (cold-start). Every result is a **proposal** — judged as soon as it is proposed: one whose rows would not say which VM they are about (no `_ResourceId`) is recorded unapprovable, with its reason, and never offered — `glorfindel approve-rule <id>` applies the others; the deterministic poller runs the ratified rule (generative at authoring, deterministic at runtime). The rules get better with each cycle.

**Posture loop** — after each discovery cycle, Glorfindel checks that it can actually defend each VM: backup linked and recent, NSG accessible. Missing capabilities are escalated immediately with the exact `az` command to fix them — before an incident, not during.

**Autonomy — two independent gates.** First, a **trust ladder resolved per asset**: Glorfindel starts **observe-only** (`human_only`, the default — every action is recommended, nothing executes), and you grant it autonomy asset by asset as you learn to trust its reasoning. Second, a **hard safety line the graph enforces regardless of mode or LLM output**: destructive actions (restore, delete) always require human approval; reversible ones (isolate, block, snapshot) may run autonomously and are verified via Azure API. The two axes are orthogonal — even in an autonomous mode, destructive stays gated. *(Setup and the full mode table are in [Autonomy model](#autonomy-model) below.)*

**Verified defense — the action is checked against Azure, not assumed.** An isolation is verified on every NIC, including whether a customer ALLOW rule is evaluated before the deny; sessions that were already open are cut (an NSG rule only stops *new* connections — measured); active isolations and blocks are re-read from Azure every minute, and a change made outside Glorfindel is alerted with who made it (activity log). Isolation is just-in-time: for the time of the incident each NIC carries Glorfindel's quarantine NSG, the customer's own NSG is set aside untouched and restored on release — a `terraform apply` neither sees nor reverts it (measured on the provider, see `docs/design/module-isolation-iac.md`). The quarantine also denies Azure's DNS and IMDS, which a deny-all leaves open — measured: before, an isolated VM still resolved names and could fetch a managed-identity token; after, neither, while Run Command (used to cut sessions) still works. Investigation sources can be let in (`isolation.forensic_sources`: an address or a small prefix, validated, on SSH/RDP only). When the quarantine NSG can't be attached (an Azure Policy, missing rights) the isolation falls back on deny rules — and Azure only lets a rule deny its DNS and IMDS for *every* NIC behind an NSG (measured), so the fallback says they stay reachable rather than claim otherwise. Before an incident, `glorfindel audit` checks the rights the response needs without writing anything (Azure permissions API).

```mermaid
flowchart LR
    subgraph Before["Before"]
        N1["NIC"] --> C1["customer NSG"]
    end
    subgraph During["Isolated"]
        N2["NIC"] --> Q2["Glorfindel quarantine NSG<br/>deny all, deny Azure DNS and IMDS"]
        C2["customer NSG<br/>untouched, set aside"]
        Q2 -. "tag records the original" .-> C2
    end
    subgraph After["Released"]
        N3["NIC"] --> C3["customer NSG<br/>put back, read back"]
    end
    Before --> During --> After
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    classDef idle fill:#dff3e8,stroke:#2e9e6a,color:#14532d
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    class N1,N2,N3 data
    class C1,C3 human
    class C2 idle
    class Q2 blue
    style Before fill:#f4f7fb,stroke:#aab4c3,color:#18212b
    style During fill:#eaf1fd,stroke:#2f6fd6,color:#1d4a9a
    style After fill:#f4f7fb,stroke:#aab4c3,color:#18212b
```

Signals from different resources run in parallel threads; signals from the same resource are serialized with shared incident context.

## Validated TTPs (Azure, real runs)

| TTP | Scenario | Detection source | Detection time | Action | RTO |
|-----|----------|-----------------|----------------|--------|-----|
| T1486 | Ransomware VM | Perf disk write anomaly | 141.6 s (12 Nov; 70.3 s on 9 Nov; 55–71s in June) | `isolate_vm` (autonomous, verified at 463.1 s) → restore approved by a human → release by Imladris | **27m55s** (12 Nov; 21m29s in June) |
| T1041 | Data exfiltration | StorageBlobLogs (PutBlob, RFC-1918) | ~79–108s* | `isolate_vm` (internal IP) | — |
| T1110.001 | SSH brute force | Syslog DCR (auth facility) | ~58s | `block_suspicious_ip` | — |
| T1548.003 | Sudo privilege escalation | Syslog DCR (auth facility) | ~40s | `isolate_vm` (OS-level compromise) | — |
| T1110+T1548 | Parallel multi-signal | Syslog DCR | 41s / 59s | `block_suspicious_ip` → `isolate_vm` (incident context) | — |
| T1136.001 | Account creation (purple loop) | Syslog DCR (authpriv) | 21–49s | `snapshot` + escalate (confidence < 0.7) | — |

\* T1041: StorageBlobLogs ingestion latency is variable on the Azure side, not the query. Functional SLA, monitored.

**An isolation or a block decided on a line the VM writes waits for a proof from another source** (SEC-A3b, [docs/design/corroboration.md](docs/design/corroboration.md)). Any local user of a VM writes `Syslog` under the tag it chooses: a brute force, a sudo or an account read there no longer makes Glorfindel act alone on that line alone — the action is held on a card until a source the VM does not write proves it: since SEC-A3f, the VNet flow logs' blobs prove a brute force connection by connection (an established connection of the address to sshd, its source port the one sshd wrote, more than a handshake each way); the kernel's audit log comes with a lot of its own. `Perf` and `StorageBlobLogs` detections act as before; the snapshot stays autonomous, once a VM and an hour. Declare the sources in `glorfindel-config.yaml` (`corroboration:`, [docs/operations.md](docs/operations.md)).

**Since 0.6.4, T1486 no longer isolates alone** (RDW1, [docs/glorfindel.md](docs/glorfindel.md), « Le plafond par la règle »). A backup writes as fast as an encryption: on the bench (20 Nov), a benign sustained write fired `ransomware-disk-write` and the model proposed `isolate_vm` at 80 %. The rule now carries a ceiling: on the write rate alone, Glorfindel takes a snapshot (alone in `non_disruptive`, one click in `human_only`) and writes a card that keeps the model's proposal and proposes the isolation, approvable in one click; the isolation is a human's gesture from that card, never run alone. It comes back alone with a fact that corroborates, measured on the bench in a later lot. The row above is the measure of 12 Nov, before the ceiling.

Glorfindel chose the right action on all six by reasoning from raw signal indicators — not from a TTP→action table.

### Caught in the wild

On 2026-06-14, Glorfindel detected a **real SSH brute force** against the exposed sandbox VM — a genuine internet attacker (26 failed attempts), not an Annatar scenario. Running in `human_only` / observe-only mode, it:

- detected the attack from live Log Analytics Syslog data;
- ran `investigate` → found `successful_auth_from_ip` empty → the brute force **failed**, attacker still outside;
- recommended `block_suspicious_ip`, **not** `isolate_vm` — isolating an uncompromised VM would be an over-reaction;
- escalated the recommendation as `mode_hold` without acting (observe mode holds the action before any write).

The full pipeline — rule → detection → investigate → decide → escalate — held on authentic adversarial traffic, outside the Annatar→Glorfindel loop. The real case even surfaced a bug no scripted run had found (the escalation didn't carry the source IP), fixed the same day.

## Usage profiles

Eregion is self-hosted, on your machine or in a VM of yours. **Glorfindel is always there**: it is the product. A profile is what you add to it. Annatar and Gothmog never run without it: they check its watch is alive before acting.

Each profile has a `docker compose` profile, a Make target and a page in [`docs/profils/`](docs/profils/README.md) (in French).

| Profile | The question | Runs | Start |
|---|---|---|---|
| Discover | be defended first, in observation | Glorfindel (watch + console) | `make profile-discover` |
| Does my detection work? | is a real attack seen? | + Annatar | `make profile-detection` |
| Does my infrastructure hold? | is a fault lived through? | + Gothmog | `make profile-resilience` |
| Proven defense | the proof at any time (like Imladris, formerly H0, the bench's hosted Glorfindel) | everything | `make profile-proven` |
| Several teams | one defense per team, nothing mixed | one Glorfindel per team | `make team-start TEAM=<name>` |

**Where the injectors act.** They act only from an armed Orodruin, the disposable host of the injectors. On your machine they stay passive: validate, list, `--dry-run`, and `gothmog preflight`.

**Each component runs alone in CI.** This is a technical separation, not a product sold alone. Glorfindel, Annatar, Gothmog and the shared core are each tested with the other components absent ([`components.yml`](.github/workflows/components.yml), `make components-check`).

## Evaluate on your infrastructure — read-only on Azure

**The guide, step by step and replayed from zero** (French): [`docs/demarrer/bleu.md`](docs/demarrer/bleu.md) — one path (Docker, `make profile-discover`), checked first by `make doctor`. Below, the same evaluation in short.

The fastest, safest way to see Glorfindel: point it at your existing Log Analytics Workspace with **read-only** credentials and watch a week of recommendations. It detects and reasons on your real signals but **cannot change anything on Azure** — no Contributor role, no write API. The pitch to a colleague: *"see what I'd have done on your real signals; I can't touch a thing."*

**What leaves your machine.** Read-only on Azure is not "nothing leaves":
- **To the model's provider** (Anthropic by default), on each decision: the detection's rows — log excerpts, with the VM's name and resource id, addresses, user and process names as the logs hold them —, the results of the investigative queries, the incident's context, a few similar past decisions from the local memory (real ones, stored less than 90 days ago — `memory.max_age_days`) and the VM's isolation state. With the enquiry's loop switched on (`GLORFINDEL_ENQUIRY=loop`, off by default — `fixed`, today's enquiry, unchanged), more leaves: at each of the enquiry's turns (at most five a decision), the detection's row, the technique's sheet of hypotheses, the reads it may ask and every read done with its rows (at most ten a read, each value cut: `Syslog`, `Perf`, `Heartbeat`, the backup vault's jobs and activity log), and the last enquiry on the same VM and rule; then the same reads, with their state, in the decision's message ([`docs/raisonnement.md`](docs/raisonnement.md) §10.4). Proposing a detection rule (`glorfindel propose-rules`, the purple loop) sends the technique and the columns of your log tables (`getschema`). The model's answer is a proposal: deterministic guards decide what may run, whatever it says (the [threat model](docs/design/modele-de-menace.md), « Le fournisseur du modèle »).
- **To your alert channel**, if you set one: each card, to the webhook or the Discord bot.
- **Nowhere else**: the memory (ChromaDB) and its embedding model run locally; Eregion sends no telemetry of its own.

**Nothing to install on your VMs.** Eregion installs no agent and no package on a customer's VMs: it reads what Azure Monitor already collects in your Log Analytics workspace (`Perf`, `Syslog`, `Heartbeat`, the Activity log), and acts through Azure's APIs; the cut of a VM's open sessions, at an isolation, is a command run through Run Command, by the VM's own Azure agent. auditd (AUD1, WRT1) is an optional enrichment, for the bench and acceptance runs only: off by default (`auditd_enabled`, `auditd_write_watch_enabled` in Celebrimbor's `terraform.tfvars`), set on the bench's VMs only. If you already run an EDR, Eregion should read it first, before anything is added to a VM: Defender for Cloud's and Sentinel's alerts as signals, by the workspace it already reads (DEF1, a design, nothing switched on: [`docs/design/alertes-hebergeur.md`](docs/design/alertes-hebergeur.md)).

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
- **The Eregion console** (`eregion console` → http://localhost:7007; formerly the War Room, `glorfindel war-room` still works) — an overview, then a page per agent: **Glorfindel** (live cards, `OBSERVE-ONLY` badge, each escalation with the held action + confidence + forensic steps, the cards to judge), **Annatar** and **Gothmog** (what they ran and what Glorfindel made of it — greyed until this host holds their runs), and **Config**. Glorfindel is always there; Annatar and Gothmog require it. It listens on `127.0.0.1` by default (Docker publishes `127.0.0.1:7007`) and always asks for a token — the console can trigger real Azure actions. At its first start without `EREGION_CONSOLE_TOKEN`, it draws one and keeps it in `~/.eregion/console/token` (mode 600), its own directory, which no other service mounts. The token is never printed, so it never reaches the containers' logs: `make console-url` gives the URL to open (`make glorfindel-start` runs it), from the environment's token or that file. A session lasts 12 hours; `make console-rotate` draws a new token and ends every session of the former one (on Imladris, whose `host.env` sets the token, `make imladris-console-rotate` turns it from the workstation, and `#deploy` reminds to do it again 90 days later). To choose the token, set `EREGION_CONSOLE_TOKEN` (its former name, `GLORFINDEL_WARROOM_TOKEN`, is still read); scripts send `Authorization: Bearer <token>`. It answers under `localhost` / `127.0.0.1` only, or a name listed in `EREGION_CONSOLE_HOSTS` (compose passes it), and refuses a change from another origin. Design: [`docs/design/console.md`](docs/design/console.md).
- **`glorfindel pending`** — same on the CLI.

> ⚠ **For the first observe run, disable `data-exfiltration-blob`** — it fires on `PutBlobCount >= 1` from any RFC-1918 source, too noisy on real workloads. Turn it off in your own layer of rules, never in the shipped base (an update replaces it): `mkdir -p ~/.glorfindel && printf 'disable: [data-exfiltration-blob]\n' >> ~/.glorfindel/client_rules.yaml`, before the watch starts — it reads the rules at startup; `glorfindel rules` shows it off. The other rules are safe to leave on. A hosted watch's own writes to its return channel (`EREGION_WATCH_CHANNEL`) never fire it: they are set aside by the watch's identity, its container and its objects only, and counted on the rule (SLF1).

---

## Try it in a sandbox — full attack/defense loop (optional)

Want to watch the **red→blue loop** end to end (Annatar attacks, Glorfindel responds and recovers)? The Terraform sandbox below provisions a disposable target for exactly that. **Not needed to evaluate on your own infra** — that's the read-only path above. Glorfindel gets one service principal per service, each with only the rights its code uses, on the bench's resource groups — never Contributor on the subscription; Annatar attacks from Orodruin, with the managed identity `make orodruin-up` gives it, per enrolled VM.

### 1. Deploy the test infrastructure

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

Optional, off by default (BRO1): a **read-only identity for the Claude session « Banc »**, which reads the bench's detections and reports without asking the maintainer each time — never for a code lot. A single-tenant application and its service principal, holding **Log Analytics Reader on the bench's workspace alone**; it signs in with a certificate whose private key is drawn on the operator's machine (`make celebrimbor-reader-key`, 30 days by default) and never enters the Terraform state. `bench_reader_enabled = true`, then `make celebrimbor-reader-plan` / `celebrimbor-reader-up` / `celebrimbor-reader-profile`; the session signs in and queries with `scripts/bench_reader.py`, which refuses inside a code session (`docs/operations.md`, « L'identité de lecture du banc (BRO1) »).

**Cost of the test sandbox** (West Europe, pay-as-you-go — only if you deploy the Terraform):

| Item | Monthly cost |
|---|---|
| VM compute (~6h/day, auto-shutdown at 23:00 UTC) | ~$10–15 |
| Disks + Public IP (always billed) | ~$7 |
| Azure Backup (daily, 7-day retention) | ~$5–10 |
| Log Analytics (<1 GB/month for test runs) | <$3 |
| Storage account | <$1 |
| **Total sandbox** | **~$25–35/month** |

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

> The VM auto-shuts down at 23:00 UTC daily. Start it before each run: `az vm start -g rg-celebrimbor -n vm-celebrimbor-gondolin`. Compute is only billed when running.

### 2. Install Eregion

**Option A — local (dev)**

Base install is the same `make install` as the eval section above. The difference for the sandbox: Glorfindel acts (isolates, blocks, snapshots, restores once you approve), so it needs write rights — only those, on the bench's resource groups. Five custom roles (`infra/identities/`) and one principal per service: the watch gets Reader + Log Analytics Reader + **Eregion Glorfindel Response**, and **Eregion Glorfindel Session Drain** (Run Command, to cut the sessions of a VM it isolates) on each VM it defends (an explicit list: `session_drain_vms` on Imladris), never on a group; the console and the bot also get **Eregion Glorfindel Restore** (a restore is always a human's), with **Restore Neutralize** on each VM the restore defends and **Restore Staging** (the staging account's keys) on that one account — the full commands, the rotation of the secrets and how to retire a former shared principal: [`docs/operations.md`](docs/operations.md), « Identités Azure ».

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

### 3. Run your first attack/defense loop

**No attack is launched from your machine.** Here the injectors stay passive: `annatar list`, `annatar validate`, `annatar run … --dry-run`, `gothmog preflight`; a real run is refused — no live watch here, or Orodruin's contract `passive` — and touches nothing. A real attack runs from **Orodruin**, the disposable host of the injectors, on enrolled targets only, behind a live Glorfindel watch whose signed heartbeat Orodruin reads on the return channel — today the hosted watch, Imladris (a watch on your machine cannot reach Orodruin yet).

The whole order, from zero — Celebrimbor, the identities, Imladris, Orodruin and its pinned keys, the enrollment, a first attack and its proof, the teardown — with the cost and the time of each step, is the bench guide (French): [`docs/demarrer/banc.md`](docs/demarrer/banc.md). `make doctor PROFILE=bench` says what is missing before the first attack. To drive the bench from a phone — always the same commands, typed on the workstation through a private network and an SSH server that takes a hardware-held key alone (`make bench-run`, `make bench-restore`, `make imladris-tunnel-check`), and to open the console of Imladris there through the workstation's tunnel, armed on demand for 12 hours at most (`make imladris-tunnel-on`, `make imladris-tunnel-off`) — see [`docs/demarrer/mobile.md`](docs/demarrer/mobile.md) (French).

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

### 4. Simulate locally (no Azure required)

```bash
python scripts/simulate_annatar.py            # normal flow
python scripts/simulate_annatar.py --ids-gap  # detection_timeout flow
```

The script writes the run's signals to a temporary file, then runs `glorfindel respond <file> --dry-run` on it (no watch needed; a model key, no Azure credential). It no longer goes through `runs/`: the watch only takes the events an injector emits there (`attack_started`, `detection_missed`), and refuses the simulated `detection` and `recovery_complete`. The simulated `recovery_complete` is not Glorfindel's own (`glorfindel restore --wait` emits that one), so the release it proposes is held for a human.

## Using Glorfindel standalone

Glorfindel doesn't require Annatar. Its main standalone path — **continuous detection** — is the **Evaluate on your infrastructure** section above (it polls the rules, auto-discovers assets, runs posture checks, and recommends or acts per the mode you set). Two more standalone uses below: manual signal injection and a pre-deployment audit.

`glorfindel-config.yaml` is the single source of truth for infrastructure connection details:
- `monitoring_backends` — LAW workspace IDs, Prometheus endpoints, etc. One reserved name, `dir_tenant`, makes a dedicated backend: read only by the rules that name it (`monitoring_backend: dir_tenant`), never by the discovery, the enquiry or the health, never taken by a rule that names no backend; a rule that names it while it is absent is disabled, and said (TEN3, `docs/glorfindel.md`, « Un backend dédié »).
- `action_backends` — Recovery Services Vault for restore
- `exceptions` — fnmatch patterns to opt specific VMs out of auto-discovered rules

`detection_rules.yaml` contains only detection rules (KQL queries, TTPs, backend references). VMs are discovered dynamically via LAW Heartbeat — no `resource_id` or `workspace_id` needed inline. It is the **shipped base**: nothing writes it, an update replaces it. Your own rules — approved after a miss, overriding a base rule (same name), or turning one off (`disable: [<name>]`) — live in the client's layer, `~/.glorfindel/client_rules.yaml`, loaded over the base; `glorfindel rules` shows each rule and its layer. A client rule copied from a base rule can carry `base_sha256`, the fingerprint of the whole shipped rule it copied: when an update changes that rule, the load sets the stale copy aside and the shipped rule loads in its place (drift, said) — unless the shipped rule would not load either (disabled), then the copy keeps running, and that is said too. A client rule can take an identifier from the watch's environment rather than the file — `env_guids: [EREGION_RULE_<NAME>]`, `${EREGION_RULE_<NAME>}` in its query, replaced at load by a value checked to be a GUID; absent or invalid, the shipped rule of its name runs, and that is said (CAN2: how the bench sets its azurerm canary aside). Exporting a rule generalised, without any identifier, to propose it upstream is left to a later lot (P2), reviewed by a human before anything is sent. **A rule's rows must say which VM they are about** (SEC-A4): a rule of the data plane keeps `_ResourceId` in its last `project` or `summarize … by` (or, for a storage call made from a VM, `CallerIpAddress`) — never `Computer` alone, which root on the VM chooses. One that keeps neither is refused at load, in any layer, and its approval is refused with the reason; the control-plane and Entra rules are filed on what their rows name and are not concerned. A storage call made from the address of a VM that forwards packets (IP forwarding: a hub's firewall that SNATs) names no VM: every action is held, the card says to look in the appliance's logs (`docs/glorfindel.md`, « L'attribution d'une ligne »).

**Manual signal injection** — write a `detection` signal directly:
```bash
echo '{
  "signal_id": "test-001", "event": "detection", "ttp": "T1486",
  "severity": "critical", "resource_id": "/subscriptions/.../vm-name",
  "resource_type": "vm", "provider": "azure", "timestamp": "2026-01-01T00:00:00Z",
  "raw_signal": {}, "context": {"run_id": "test"}
}' >> runs/test_signals.jsonl
glorfindel respond runs/test_signals.jsonl
```
`respond` reads each line's fields by the watch's admission: an unknown field is ignored and said, an event that is neither an injector's (`attack_started`, `detection_missed`) nor the defender's (`detection`, `detection_timeout`, `recovery_complete`) is refused, and so is a line whose `signal_format` is another major than 1 (absent, it reads 1). The line's contract and its published schema: `schemas/signal.schema.json` (`docs/design/contrats-publics.md`, §3.2).

**Pre-deployment audit** — before going live, verify that Glorfindel can act:
```bash
glorfindel audit --all   # checks NSG access, backup vault, compute permissions, and what the detection rules can see of each VM
```
Annatar is only needed if you want to run controlled attack scenarios and measure detection time against a real attack baseline.

## Autonomy model

Glorfindel operates under strict autonomy rules. The graph enforces them regardless of what the LLM proposes.

**Autonomous** (reversible, no human approval):
`isolate_vm` (rules + open sessions cut), `release_isolation`, `snapshot`, `block_suspicious_ip`

Under the quarantine, the cut of the open sessions (Run Command) can outlast the watch's 300 s wait (302 s on the bench, 09/11): the isolation is then verified on the NSG, and the cut followed on Azure, one card « session cut pending » until it ends, or a card that says it was refused, left sessions open, or never ended; whatever its end, one message closes it (304 s on 12/11), in the VM's Discord thread when the bot is configured, else by the webhook, and the console's ISOLATED badge says it ([`docs/glorfindel.md`](docs/glorfindel.md), « La coupure suivie sur Azure »).

**Human required** (destructive or irreversible):
`restore_from_backup`, `delete_resource`, `wipe_storage`, `modify_network_rule`, `escalate_permissions`

**Proposed unknown**: Glorfindel proposes freely in snake_case, escalates automatically — human validates and the action gets codified for future runs.

> The graph is defensive by design: even if the LLM proposes a destructive action without `escalate=True`, the routing blocks it.

### Autonomy modes

Three modes, resolved per asset. The default is intentionally conservative.

| Mode | Behavior |
|------|----------|
| `human_only` | Everything escalated as a recommendation — no autonomous action, including reversible ones. Default. |
| `non_disruptive` | The four autonomous actions — isolate (`isolate_vm`), block an address (`block_suspicious_ip`), snapshot, lift the isolation (`release_isolation`) — run alone; only the destructive ones (delete, wipe, restore) wait for a human. An isolation is not a card because of this mode: when it becomes one, a guard held it and the card names it (the confidence, the rule's ceiling, the telemetry, the breaker of the actions…). |
| `full_auto` | Deferred — value rejected by config validation. |

Modes resolve per asset via `glorfindel-config.yaml` (fnmatch pattern matching, case ignored as Azure ignores it in a VM's name; tied entries that disagree give the most prudent mode). Run `non_disruptive` on test VMs, `human_only` on production assets, in the same `watch` session.

The file's section `assets:` (`default_mode`, `allow_destructive`, `list`) gives each VM or pattern a mode, a **priority**, or both: `essential` (its grave detections keep part of the model budget's reserve), `standard` (the default) or `quiet` (a label). The priority sets what Glorfindel spends on a VM and its rank among the grave detections that wait for the model (after their gravity, PRT3) — never what it detects, decides or does alone. The former section `autonomy:` (`critical: true` for `essential`) is read until 1.0, with a note; `glorfindel config migrate` rewrites it as `assets:`, at equal values ([`docs/operations.md`](docs/operations.md), « Configuration »; [`docs/design/classification.md`](docs/design/classification.md)).

**The gate's exceptions** (PRT3): after three « False alarm » verdicts on one VM, one rule and one motif (exactly the same sudo line of a short allowlist of programs, without a terminal, only a date in a file's name changing), Glorfindel proposes an exception on a card; accepted (`glorfindel exception accept <card>`, or the console), for seven days, it sets those detections aside without a call to the model — each one counted and said in the console and `glorfindel report`, never silent. It breaks by itself on a grave technique, another motif or a jump of volume, and never sets aside a grave technique; a script, a root shell or a command of the sensitive list never has a motif ([`docs/glorfindel.md`](docs/glorfindel.md), « La porte qui trie »).

**Who writes the file** (CFG5): behind `EREGION_CONFIG_QUEUE=1` (with the signed action queue), the console asks a change of mode as a signed request and the watch alone writes `glorfindel-config.yaml`, its history and what it applies (`runs/glorfindel/config/`); what relaxes — by hand, by a push, by the CLI — is held until confirmed on the host (`glorfindel config held`, `glorfindel config confirm`). Off (the default), the console writes the mode as before, and the watch still says each change in the history ([`docs/operations.md`](docs/operations.md), « La configuration demandée par la file »; [`docs/design/configuration-console.md`](docs/design/configuration-console.md), §4.6).

**A configured mode is an intention; readiness decides.** However a VM becomes autonomous (its own switch in the console, a pattern, the global default, `watch --mode`), it acts alone only once Glorfindel has checked it can actually defend it: rights to isolate (permissions API), session cut available, no customer ALLOW evaluated before a block, a VM type it supports. The watch checks each VM in an autonomous mode as soon as discovery finds it, then at the posture cadence:

| Readiness | What happens |
|---|---|
| Ready | Acts alone, nothing to confirm |
| Reserves (e.g. no Run Command right: open sessions survive) | Stays in `human_only`; one card asks you to read and accept the reserves (console *Review & turn on*, or `glorfindel activate <vm>`) |
| Not ready (no right to isolate, read-only credentials) | Stays in `human_only`, with the fix |

A reserve that appears after activation puts the VM back in `human_only`, with an alert. So setting the global default to `non_disruptive` is safe for VMs created later: none of them acts alone without that check.

**The breaker of the actions** (DJA1): beyond 5 isolations or blocks gone alone in 15 minutes across the fleet, critical VMs included, every new one becomes a card asking whether it is real, and a critical alert goes out; the snapshot still runs alone. The real and the exercises keep separate counts: a burst of exercises never holds a real action. Approving one card gives the autonomy back to its incident only (the same rule, the same source); the breaker re-arms 15 minutes after it tripped and trips again, with a new alert, if the burst goes on; an unreadable state never releases it. `glorfindel status` says where it stands, and so does the console ([`docs/glorfindel.md`](docs/glorfindel.md), « Le disjoncteur des actions »).

> **First demo tip** — to see autonomous containment in action, start with:
> ```bash
> glorfindel watch runs/ --mode non_disruptive
> ```
> The default `human_only` is the right setting for production assets — it generates detection + recommendations without acting. Switch per-asset once you've seen a few cycles and trust the reasoning. Each VM still passes the readiness check above before it acts alone.

### Observe-only mode

Run with read-only credentials — detect threats and generate recommendations, never call write APIs.

```bash
export GLORFINDEL_READ_ONLY=1   # Azure Reader + Log Analytics Reader SP
glorfindel watch runs/           # detects, investigates, recommends — never writes
```

The console and Discord bot still work — every escalation includes the recommended action and suggested forensic steps. No write risk for a first evaluation: give a peer read-only access to your LAW and let them observe a week of Glorfindel decisions before granting the response role, on the groups it defends (what still leaves the machine: [above](#evaluate-on-your-infrastructure--read-only-on-azure)).

The full read-only evaluation walkthrough (Reader SP → workspace config → observe) is the **Evaluate on your infrastructure** section near the top of this README.

**How Glorfindel reasons** — it follows a validated reasoning chain from raw signal indicators, not a TTP→action lookup table. The system prompt contains production-verified examples of correct reasoning:

```
Signal: MaxWrite=147 MB/s sustained 8 min
→ Encryption active. VM still on network — may spread or exfiltrate before restore.
→ Cycle 1: isolate_vm (autonomous — severs network immediately)
→ Cycle 2: restore_from_backup (escalate — disk encrypted, human confirms)

Signal: PutBlob, CallerIP=10.x.x.x (RFC-1918)
→ Internal VM uploaded data. Disk intact. Block_ip won't work on internal IP.
→ isolate_vm (reversible, severs exfil channel)

Signal: FailedAttempts=47, SourceIP=185.x.x.x (external)
→ Attacker probing, VM uncompromised. Don't disrupt the VM.
→ block_suspicious_ip (reversible, VM stays online)

Signal: sudo success, USER=root confirmed
→ OS-level access. Disk likely intact. Cut remote foothold.
→ isolate_vm (reversible, forensics later if needed)
```

Before deciding, Glorfindel runs `investigate` — targeted KQL queries based on what's in the signal: which process is writing at 147 MB/s? is a backup agent present? did the brute-force IP succeed? what ran as root after the escalation? The LLM receives both the original signal and this investigative context, making the distinction between ransomware and a legitimate backup job **observable rather than inferred**.

This is few-shot reasoning on enriched signals, not a routing table. The LLM can deviate on ambiguous signals — the examples anchor validated cases. The safety net is the graph: destructive actions are blocked without `escalate=true` regardless of LLM output, and `verify_action` confirms via Azure API.

When an escalation fires, `glorfindel pending` shows **context-aware next steps generated by the LLM** — referencing the specific signal indicators, past cycle history from ChromaDB, and the resource state.

`GLORFINDEL_WEBHOOK_URL` sends two distinct notifications: escalations (`:rotating_light:` — human action required) and autonomous actions (`:robot_face:` — `isolate_vm ✓`, `block_suspicious_ip ✓`, etc.). A disruptive action Glorfindel takes alone (`isolate_vm`, `block_suspicious_ip`), once verified, also makes a card to judge (JUG1): it enters TO JUDGE and the count of the disruptive actions taken wrongly, one per action, with nothing to approve on it; its announcement names it.

The exercise card that is the detection the weekly drill expects — its rule, on its target, in time, the first of its wire — carries a **proposed verdict** (VP1, [`docs/design/drill-banc.md`](docs/design/drill-banc.md) §8.2), computed by the watch from the drill's copy in its own image: in TO JUDGE and in the bot's thread, **Confirm** makes it your verdict, **Refuse** erases it. Until then it is never counted, and it compares the detection only — the decision stays yours to judge.

**Interactive Discord bot** (`glorfindel bot`): creates one thread per VM (`🔴 vm-name`) and posts escalations as structured embeds. Buttons:
- **✓ Acknowledge** — marks escalation resolved, archives thread when done
- **📋 Command** — shows the CLI command to run (ephemeral)
- **🔄 Restore** — executes `glorfindel restore` directly from Discord (for `restore_from_backup` and `low_confidence` escalations)
- **↩️ Revert** — executes `glorfindel reset` directly from Discord (for `verification_failed`) — full reset (isolation + IP blocks)

A `/pending` slash command lists open escalations, to the allowed users only (the same list as the buttons, below). Set `DISCORD_PING_ROLE` to notify an on-call role on thread creation, and at each action Glorfindel takes alone (its card to judge, JUG1). When the bot has both its token and `DISCORD_CHANNEL_ID`, escalation webhook notifications are suppressed (bot handles them in threads), and so are the autonomous actions' announcements: the card, the announcement and the closure of a session cut all go in the VM's thread (JUG1, DRN2); but when the bot falls silent (its heartbeat, `~/.glorfindel/bot_heartbeat.json`, absent or older than 3 min), the watch's webhook announces an action taken alone in the channel, once, pinging `DISCORD_PING_ROLE` alone, and the bot, back, never posts it twice (JUG2) — a session cut's closure too, without a ping, and never holding the watch's loop: the fallback runs in a thread of its own, each post bounded to 10 s, three tries at most (JUG2b); a channel without a token runs no bot, so the webhook still posts and `glorfindel watch` warns at startup when nothing alerts. In Docker Compose, only the bot's container gets the token: the watch and the War Room get `GLORFINDEL_DISCORD_BOT` (`1` when the token is set, never its value).

**Who may click**: only the Discord users in `DISCORD_ALLOWED_USERS` or members of a role in `DISCORD_ALLOWED_ROLES` (ids, comma-separated). Anyone else gets an ephemeral refusal, logged by the bot. **Closed by default**: with neither set, every button refuses — the buttons judge, acknowledge and run restores, and Discord shows them to whoever reads the channel; the War Room (behind its token) still judges every card.

## CLI reference

```bash
# Glorfindel
glorfindel watch runs/                          # real-time response during an Annatar run
glorfindel watch runs/ --rules glorfindel/rules/azure/detection_rules.yaml  # + continuous detection polling
glorfindel audit <resource_id>                  # remediation readiness: NSG, backup, IAM
glorfindel audit --all                          # audit all discovered VMs
glorfindel approve-rule <id>                    # apply a proposed rule to the client's layer (~/.glorfindel/client_rules.yaml)
glorfindel rules                                # rules loaded: the shipped base, then the client's layer over it
glorfindel reject-rule <id>                     # dismiss a proposed rule without applying it
glorfindel propose-rules [--ttp T..]            # proactively author detection for uncovered techniques (cold-start)
glorfindel respond runs/annatar/<run_id>_signals.jsonl  # post-run processing
# ── Remediation actions — choose the right scope ─────────────────────────────
#
# VM state after an incident:
#   isolated  = NSG deny-all rule applied (isolate_vm)
#   blocked   = NSG deny rule for a specific IP (block_suspicious_ip)
#
# Use the minimum scope:
glorfindel release <resource_id> --yes          # lift isolation only (post-restore, VM back online)
glorfindel unblock <ip> <resource_id> --yes     # remove one IP block (e.g. after T1110)
glorfindel isolate <group>/<name> --yes         # contain by hand (CMD1): a held card approved from a terminal, or no card —
                                                #   the console's approval, its guards (the watch's perimeter, never a VM a card
                                                #   is only anchored on, AL1), under the VM's lock, verified after; lifted by release
glorfindel block <ip> <group>/<name> --yes      # block one host address by hand (CMD1), --scope vm (default) or subnet; never
                                                #   a range, a tag, a never_block address nor one of the client's network
                                                #   (SEC2b: its VNets, its public IPs, its named networks); verified after;
                                                #   lifted by unblock
# Both say a held card of the same gesture and leave it pending (ack it once verified); --dry-run checks the guards and
# reads the VM's zone: reads only, nothing written on Azure.
# Both say the VM's enrollment zone on one line before the prompt (CMD1b), read as the console reads it (its tags and
# its group's): bench, twin, or production said a real load; not enrolled, an unknown zone or tags unreadable said
# as such, never taken for the bench; a dry run reads it too; with --scope subnet, the named VM's zone only (its
# neighbours' unread, said); the read waits 20 s at most. Said, never refused: no zone, no failed read stops the
# gesture or changes its exit code.
# A check that does not hold, a write landed in part, or a session cut still running with no watch on this host to
# reread it: a verification_failed card, exit 2. The gesture is noted in runs/console where the CLI can write it; in
# the watch's container runs/console is mounted read-only: not noted there, said once (as for release and unblock).
# Their state is this host's ~/.glorfindel: with the watch on Imladris, run them in its container
# (docker exec -it eregion-watch glorfindel …; without -it the prompt reads an end of file) — from a workstation,
# the watch there never rereads it (it is said), and the two hosts share no VM lock.
glorfindel reset <resource_id> --yes           # reset: release isolation + unblock all IPs
glorfindel snapshot <resource_id> --yes         # on-demand Recovery Services Vault backup (~5-20min)
glorfindel restore <resource_id> --yes          # Azure Backup restore: newest point before the attack on THIS VM (--before, with its time zone — a time without one is refused, never guessed —, else its card's first detection — an exercise card: its run's attack_started; unknown → asked)
glorfindel jobs <vm-name> [--refresh]           # snapshot/restore job status
glorfindel list                                 # all VMs with active actions (isolation + blocked IPs)
glorfindel list --ids                           # the same with their full ARM ids (this terminal only)
# What the CLI shows a human never carries a subscription's id (MSK2; the TUI too, MSK2c): a VM by its name and group, Azure's
# errors, the decision rendered, the cards and proposed rules of `pending` and the reasons of `activate`
# included; a suggested command names the VM by `<group>/<name>` (MSK3b: never its name alone, which a VM of
# that name in another group could take) only when it comes back to the same resource. The signal,
# the journals and the watch's own log lines (`glorfindel watch`, docker logs: the machine's) keep the full id.
#
# Console buttons:    ↩️ Release (isolated) | ↩️ Unblock (that IP alone) | ⟳ Reset (both)
# TUI keyboard:       x:release  u:unblock  v:reset  r:restore
glorfindel pending                              # list pending escalations
glorfindel pending --watch                      # stay running, print new escalations as they arrive
glorfindel ack <escalation_id>                  # acknowledge an escalation (its id, or its first 6+ characters)
glorfindel ack --all                            # acknowledge all pending escalations
glorfindel verdict <id> right|wrong|unsure [--cause false_alarm|too_strong]   # was the recommendation right? (observation, docs/observation.md)
glorfindel report --since 4w                    # verdicts by action and rule, false rate of disruptive recommendations
glorfindel check-ttl                            # escalate isolations older than TTL (default 4h): a card each, never a release
glorfindel memory-stats                         # the memory the switch opens (GLORFINDEL_MEMORY, MEM2), its
                                                # cycles, and those its age bound leaves out
glorfindel bot                                  # start the interactive Discord bot
glorfindel dashboard                            # full-screen TUI: resources + feed + escalations
eregion console [--sections annatar,gothmog]    # web console on http://localhost:7007 (pip install -e '.[console]' from the clone); loopback by default, always a token (drawn at the first start, or EREGION_CONSOLE_TOKEN)
eregion coverage [--json] [--check]             # the coverage matrix from runs/ (C1): each technique and fault, its last proof and state; --check exits 1 on a regression

# Annatar — acts only from an armed Orodruin (docs/demarrer/banc.md); here: list, validate, --dry-run
annatar validate --all                                            # check every scenario (or one: a path or a name); exits 1 if one is invalid
annatar run annatar/scenarios/azure/ransomware-vm.yaml            # run a scenario (--dry-run available)
annatar run annatar/scenarios/azure/data-exfiltration.yaml
annatar run annatar/scenarios/azure/lateral-movement.yaml
annatar run annatar/scenarios/azure/privilege-escalation.yaml
annatar run annatar/scenarios/azure/account-creation.yaml        # T1136.001 (purple-loop test)
# annatar run ... --skip-preflight                        # bypass VM state check (power + isolation)
# annatar run ... --without-glorfindel                    # development run with no live watch — said in the report
annatar campaign plan --target <resource_id> [--llm]      # compose a kill-chain → materialize scenarios
annatar campaign run <campaign_id>                        # execute a planned campaign (sequential, budgeted)
gothmog run vm-shutdown --yes [--without-glorfindel]      # a declared fault, from an armed Orodruin

# LLM provider — default: Anthropic Claude
ANTHROPIC_API_KEY=...               # required for default Anthropic provider
# GLORFINDEL_LLM_MODEL=anthropic/claude-sonnet-5-5  # default (eregion_core/models.py)
# GLORFINDEL_LLM_MODEL=openai/gpt-4o               # OpenAI
# GLORFINDEL_LLM_MODEL=azure/gpt-4o                # Azure OpenAI (+ AZURE_API_KEY, AZURE_API_BASE)
# GLORFINDEL_LLM_MODEL=mistral/mistral-large-latest # Mistral cloud (EU) (+ MISTRAL_API_KEY)
# GLORFINDEL_LLM_MODEL=ollama/command-r7b          # local / air-gapped — must be tool-capable
# GLORFINDEL_LLM_BASE_URL=http://localhost:11434    # self-hosted / Ollama endpoint

# Azure — one principal per service (V-17, docs/operations.md « Identités Azure »);
# empty: no service principal (the VM's managed identity if there is one), never AZURE_CLIENT_* (SEC11)
GLORFINDEL_AZURE_CLIENT_ID=...          # the watch (+ _SECRET)
EREGION_CONSOLE_AZURE_CLIENT_ID=...     # the console (+ _SECRET)
GLORFINDEL_BOT_AZURE_CLIENT_ID=...      # the Discord bot (+ _SECRET)
AZURE_TENANT_ID=...
AZURE_SUBSCRIPTION_ID=...

# Optional — webhook (one-way)
GLORFINDEL_WEBHOOK_URL=...          # Slack / Teams / Discord — escalations + autonomous actions
                                    # Discord: use https://discord.com/api/webhooks/<id>/<token>/slack

# Optional — Discord bot (interactive, bidirectional)
DISCORD_BOT_TOKEN=...               # Bot token from discord.com/developers/applications
DISCORD_CHANNEL_ID=...              # Channel ID (right-click → Copy Channel ID, Developer Mode on)
DISCORD_PING_ROLE=...               # Role ID to ping on new incident thread, and at each action taken alone (JUG1) (optional)
DISCORD_ALLOWED_USERS=...           # User IDs allowed to click the buttons (comma-separated)
DISCORD_ALLOWED_ROLES=...           # Role IDs allowed to click; both empty → every button refuses

GLORFINDEL_KEEP_ISOLATED=1          # forensic mode — VM stays isolated after restore
GLORFINDEL_ISOLATION_TTL_H=4        # isolation TTL in hours (default: 4): past it, a ttl_exceeded card — never an automatic release; 0: every isolation escalated at once (as check-ttl --ttl 0); negative or unreadable: check-ttl refuses it (code 1), the watch says it and keeps 4 h
GLORFINDEL_RECOVERY_INTERVAL_S=60   # the watch reads on Azure the recovery of a VM it isolated, restored from another host (default: 60 s; 0: never)
GLORFINDEL_INCIDENT_TTL_S=300       # incident grouping window in seconds (default: 300)
GLORFINDEL_CONFIDENCE_THRESHOLD=0.7 # min LLM confidence for autonomous action (default: 0.7 — below this, escalate; unreadable or outside [0, 1]: every autonomous action is held). The base: each action's threshold is then learned from the verdicts and the bench (raised alone, lowered only on a card a human accepts, never under 0.6 — CAL1, docs/raisonnement.md §2.7)
GLORFINDEL_LLM_TIMEOUT_S=120        # bound on one model call, per attempt (default: 120 s; a hung provider ends as a cycle_failed card)
GLORFINDEL_DECISION_DRAWS=3         # draws that must agree before a disruptive autonomous action (default: 3, 2 to 10; unreadable, 1 or above 10: every disruptive autonomous action, and every release, is held)
GLORFINDEL_OWN_CALLERS=<id>,<id>    # Glorfindel's identities on Azure (the console's and the bot's appIds, V-17), besides its token and AZURE_CLIENT_ID: its own writes in the Activity Log are not escalated (AL1); in Entra ID's logs nothing is left out under them, they are marked critical (C2)
```

See [.envrc.example](.envrc.example) for a ready-to-fill template with provider examples.

## Architecture

```
glorfindel-config.yaml    → infrastructure config (workspace IDs, RSV, exceptions) — not versioned
                             monitoring_backends: LAW workspace GUID, discovery interval
                             action_backends: RSV vault name + resource group
                             exceptions: fnmatch patterns to exclude VMs from auto-discovery

glorfindel/
  agent.py             → LangGraph graph (10 nodes): load_context → [poll_detection|propose_detection_rule]
                         → confirm_facts → investigate → decide → execute_action → verify_action → store_cycle
                         investigate: requêtes KQL ciblées selon contenu signal (process list,
                           backup agent check, auth success, root commands post-escalation)
                           → enrichit raw_signal.investigative_context avant le LLM
                         LLM reasons from enriched signal indicators + few-shot anchors
                         propose_detection_rule: authors a rule ONLY when the TTP has none.
                           A miss on a covered TTP = detection prevented (isolation, ingestion
                           latency, backend down) → `detection_blocked` escalation, no duplicate rule
  config.py            → GlorfindelConfig + load_glorfindel_config() + ExceptionConfig
                         AutonomyConfig: resolve(vm) the mode, level_of(vm) the priority (PRI2a)
  config_assets.py     → the section assets: and the former autonomy:, read strictly into one model
  config_migrate.py    → glorfindel config migrate: autonomy: → assets:, at equal values (and back)
  config_history.py    → CFG5: the configuration's history (runs/glorfindel/config/history.jsonl), each change its line
  config_applied.py    → CFG5: what the watch applies (applied.json); behind EREGION_CONFIG_QUEUE, what relaxes held
  config_requests.py   → CFG5: a request of the configuration from the signed queue, applied by the watch alone
  discovery.py         → AssetRegistry (thread-safe, disk-persisted) + DiscoveryService (background thread)
                         LAW Heartbeat query → replace_for_backend() evicts deleted VMs
  posture.py           → PostureChecker: backup linked, backup recent, NSG reachable — per discovered VM
                         Escalates posture_gap with exact az fix command. Dedup: pending → skip.
  actions.py           → the import path of the response: every name below is still imported from here (A1)
  response/            → provider-neutral core: action sets and errors, resource ids, local state, locks
  providers/           → the provider interface (MC0): CloudConnector, DetectionConnector, declared capabilities
    azure/             → the only adapter, the only place the Azure SDK is imported: AzureConnector (isolate,
                         release, block, unblock, snapshot, verify_*, audit checks), one module per concern;
                         AzureMonitorDetector; AzureActivityDetector (the Activity Log, detection only); capabilities.py
  detectors.py         → detector_for(): the detection source registry
  detection_rules.py   → DetectionRule + RulePoller: continuous polling, auto-apply via discovered assets
                         load_config(path, glorfindel_cfg=None) — workspace_id from glorfindel-config.yaml
  audit.py             → AuditCheck, AuditResult, run(): NSG / backup / compute readiness checks, and detection coverage
                         (disk write counter and cadence, Syslog, each rule that covers the VM: sees data, blind, in error)
  proposed_rules.py    → record/pending/approve()/reject(): detection rule proposal lifecycle (approve → client's layer)
  rule_layers.py       → the client's layer of rules (P1): write, migrate rules approved before P1
  detection_authoring.py → grounded LLM rule authoring (technique catalog + real LAW getschema) — reactive on a miss, proactive via propose-rules
  campaign_replay.py   → blue-side closing of the generative purple loop: auto-activation + replay
  jobs.py              → snapshot/restore job state shared by CLI + console (active_jobs/<vm>.json)
  rules/azure/
    detection_rules.yaml → the shipped base (never written: the client's rules live in ~/.glorfindel/client_rules.yaml,
                           loaded over it — same name replaces, `disable:` turns a base rule off)
                           rules only: KQL queries, TTP tags, backend references
                           assets: [auto] + monitoring_backends: [law-celebrimbor-amonsul] per rule (optional — omit for single-LAW)
                           no workspace_id, no resource_id, no asset declarations
  incidents.py         → IncidentRegistry: groups signals by resource_id within a TTL window
  memory.py            → CycleMemory: ChromaDB with confidence + past_cycles_used metadata
  cli.py               → watch (its loop: glorfindel/watch/), respond, restore, release, unblock, reset,
                         snapshot, jobs, list,
                         pending, ack, audit, approve-rule, reject-rule, propose-rules, rules,
                         migrate-rules, check-ttl,
                         bot, dashboard (war-room: hidden alias of `eregion console`)
  watch/               → the watch's loop, its state in objects, each part tested alone (WCH1)
  escalations.py       → persistent escalation log (~/.glorfindel/escalations.jsonl)
                         types: low_confidence, destructive_action, verification_failed,
                                proposed_rule, proposed_action, posture_gap,
                                mode_hold, write_blocked, action_failed,
                                detection_blocked
  bot.py               → Discord bot: one thread per VM, Ack/Restore/Revert buttons, /pending command
  tui.py               → Rich full-screen TUI: resources + feed + escalations, keyboard shortcuts a/r/v

eregion_console/       → the Eregion console (`eregion console`, docs/design/console.md)
  api.py               → FastAPI: the pages (/, /glorfindel, /dagorlad — Board and Runs —, /config; /annatar and
                         /gothmog lead to Dagorlad's Runs), the token
                         (EREGION_CONSOLE_TOKEN, else GLORFINDEL_WARROOM_TOKEN), Glorfindel's API
                         (/api/state, /api/feed WS, /api/config, /api/audit, /api/discovered, /api/pending/rules,
                         /api/autonomy/{vm}, /api/action/{release,revert,restore,ack,approve-rule,approve/<id>,…}),
                         the injectors' (/api/exercises, /api/campaigns, /api/catalog, /api/coverage, /api/channel, GET only;
                         Dagorlad's one write, POST /api/dagorlad/requests: a request for Orodruin in the console's own
                         directory, carried by `make orodruin-exercise REQUEST=<id>` — never a launch, DG-b),
                         /api/sections; /atelier and /api/atelier/* redirect
  sections.py          → which sections are active: Glorfindel always, Annatar and Gothmog when this host
                         holds their runs, or as --sections / EREGION_CONSOLE_SECTIONS chooses
  cli.py               → `eregion console [--host] [--port] [--sections]`, `eregion coverage [--json] [--check]`
  coverage.py          → the coverage matrix (C1): per technique and fault, last run, last proof, state, evolution
  static/              → console.js + console.css (the shared header), overview.html, injector.html
                         (Annatar's and Gothmog's pages), exercises.js (what Glorfindel did in an exercise),
                         each page's script as a file (overview.js, glorfindel.js, injector.js: the CSP
                         runs no inline script nor handler, #257),
                         glorfindel.html — TO JUDGE (the only place a card is judged), expandable VM cards,
                         live feed, action buttons; INFRASTRUCTURE banner: credentials regime
                         (OBSERVE-ONLY ↔ ACTIVE) + autonomy mode; per-card autonomy badge → capability
                         popover; read-only guards; OFFLINE badge; parametrized Approve & execute;
                         BACKUP section per card; DETECT / PROTECT / RECOVER nodes; /config: Azure, LLM,
                         global autonomy mode, the sections

annatar/
  runner/engine.py    → setup → integrity check → attack → emit attack_started → purple-team feedback thread
  runner/parser.py    → Scenario dataclass (detection: timeout + prerequisites + hints)
  campaign/           → generative red layer: planner (compose an ATT&CK kill-chain from the catalog,
                        optionally LLM-planned) + synthesizer (materialize replayable scenarios) +
                        runner (sequential, budgeted, blind-loop) + scope guard. CLI: annatar campaign plan|run
  signals/emitter.py  → normalized JSONL signal emitter (the Signal contract: eregion_core/signals.py, shared with Glorfindel)
  scenarios/azure/
    ransomware-vm.yaml          → T1486 (detection: timeout + prerequisites + hints)
    data-exfiltration.yaml      → T1041
    lateral-movement.yaml       → T1110.001
    privilege-escalation.yaml   → T1548.003
    account-creation.yaml       → T1136.001 (purple-loop test — no initial rule, rule proposed then approved)

> **Annatar never uses SSH.** Scripts are pushed to the VM via Azure Run Command (Azure VM Agent
> over the Wire Protocol — control plane only). The VM needs no SSH access and no public IP for
> Annatar to work. The only credential required is the Service Principal used for the Azure SDK.

schemas/
  scenario.schema.json → JSON Schema for IDE validation of scenario YAML files

infra/terraform/           → Celebrimbor: modular, namespaced, disposable test infra (VM, NSG, Log Analytics, Backup, DCR)
```

## Extending Glorfindel

### Adding a detection source (Prometheus, Datadog, Splunk, Sentinel, ...)

**1. Implement `DetectionConnector` and register it in the factory:**

In its provider's adapter (`glorfindel/providers/<name>/`, the only place its SDK may be imported), added to the registry of `glorfindel/detectors.py` — closed: a source is added by a pull request, none is loaded from outside the repository:

```python
# glorfindel/providers/prometheus/detector.py
class PrometheusDetector(DetectionConnector):   # glorfindel.providers.interface
    def __init__(self, workspace_id: str):   # workspace_id = Prometheus endpoint
        self.endpoint = workspace_id

    def poll_alert(
        self, query: str, since: float, timeout_s: float, interval_s: float = 10.0, match_row=None,
    ) -> tuple[float, dict] | None:
        # Poll until a row match_row accepts (the first row, without one) or timeout_s expires
        # Return (elapsed_seconds, that_row) or None
        ...

# glorfindel/detectors.py
DETECTORS: dict[str, type[DetectionConnector]] = {
    # … the sources already there, one line each
    "prometheus": PrometheusDetector,
}
```

The result row is what the LLM sees to decide — include `CallerIpAddress` or `SourceIP` for internal/external IP routing to work correctly, and `_ResourceId` (or `CallerIpAddress`) so the row names its VM: a rule of the data plane without either is refused at load (SEC-A4). The `RulePoller` uses `interval_s` from each rule; `poll_detection` uses a tight 10s loop for `attack_started` signals.

**2. Add the query language to `detection_authoring.py`** (one map, which `agent.py` reads as `_SOURCE_LANGUAGES`):

```python
# glorfindel/detection_authoring.py — SOURCE_LANGUAGES
SOURCE_LANGUAGES["prometheus"] = "PromQL"
```

This ensures the LLM proposes queries in the right language when `detection_missed` fires.

**3. Add a backend in `glorfindel-config.yaml` and a rule in `detection_rules.yaml`** (a new `type` is first added to `_MONITORING_TYPES` in `glorfindel/config.py`: the config refuses a type nothing reads):

```yaml
# glorfindel-config.yaml
monitoring_backends:
  - name: prometheus-local
    type: prometheus
    workspace_id: "http://prometheus:9090"
    discovery:
      enabled: false   # Prometheus discovery not yet implemented
```

```yaml
# detection_rules.yaml
- name: high-cpu-anomaly
  description: "Sustained CPU saturation — possible cryptomining or ransomware"
  ttp: T1496
  monitoring_backends: [prometheus-local]
  assets: [auto]
  interval_s: 30
  query: |
    rate(node_cpu_seconds_total{mode!="idle"}[5m]) > 0.9
```

### Adding a cloud provider (AWS, GCP, ...)

One adapter per provider under `glorfindel/providers/<name>/`, the only place its SDK is imported (a test in CI fails otherwise). It implements `CloudConnector` and declares its capabilities (`glorfindel/providers/interface.py`), with the major of the provider interface it holds: the readiness check reads which rights an isolation, a block or a session cut needs from that declaration, and an adapter of another major is refused. Everything else the core reads is declared in the interface with a default that claims nothing: what an adapter leaves to it, the readiness says, « not verifiable » or « not followed », never « ready » (`CONTRIBUTING.md`, « How to add a cloud provider »).

```python
class AwsConnector(CloudConnector):
    CAPABILITIES = ProviderCapabilities(provider="aws", capabilities=(...), interface_major=1)

    def isolate_vm(self, resource_id: str) -> dict: ...
    def block_suspicious_ip(
        self, ip: str, resource_id: str, scope: str = "vm", replace: bool = False, threat_port: int | None = None,
    ) -> dict: ...
    def release_isolation(self, resource_id: str) -> dict: ...
```

The agent logic, scenarios, and RAG memory are provider-agnostic — they don't change. The connector itself is more than a stub, though: real isolation has to handle the provider's network topology (on Azure that means NIC-level vs subnet NSGs, multi-NIC VMs, and rule priorities — see `glorfindel/providers/azure/`). Budget for the connector, not a one-liner.

## Operational notes

**Annatar and Gothmog require Glorfindel.** Before each run — each run of a campaign too — and before any call to the cloud, `annatar run`, `annatar campaign run`, `gothmog run` and `gothmog preflight` read the watch's heartbeat: the return channel when `EREGION_WATCH_CHANNEL` is set (the watch hosted on Imladris, seen from Orodruin), else `~/.glorfindel/watch_heartbeat` (a watch on the same host). With no heartbeat younger than 90 s (and none dated more than 10 s ahead), the run is refused, exits 1, and says how old the last heartbeat is, or that there was never one — nothing was touched. `--without-glorfindel` (Make targets on Orodruin: `WITHOUT_GLORFINDEL=1`) runs anyway, for development: the report says so (`metrics.without_glorfindel`, « detection not measured, by choice »), the detection is not waited for, Imladris accepts the report, and the console shows it apart from `unknown`. A campaign run that way says so in its manifest, resumes only the same way, and has no analysis report, here or on Imladris (« campaign without Glorfindel: no detection report, by choice »); an aborted campaign exits 1. A `--dry-run` needs no watch. The heartbeat names the watch's perimeter — a digest of the subscription it reads — and the injector compares it with its own: a live watch of another subscription is refused (SEC5). And the heartbeat is signed by the watch's own key (SEC19): the injector believes it only verified with the public key pinned on its side, `EREGION_WATCH_KEY` (`make watch-key`, `make imladris-watch-key`; in `orodruin.env` on Orodruin) — unsigned, signed by another key, replayed, or no key pinned: refused, the reason said (`docs/design/watch-key.md`). The gate is read again before each action of a run, and `annatar clean` goes through it too; `--without-glorfindel` is refused in zone `production` and written to Orodruin's journal.

**Before each run**, `annatar run` automatically checks that the VM is running and not isolated by Glorfindel. If either check fails, the run aborts with the exact fix command. Use `--skip-preflight` to bypass.

**Exit code**: `annatar run` exits 0 only when the run went through (detected, missed or not measured) or with `--dry-run`; any refusal (no live Glorfindel watch, Orodruin passive, target not enrolled, dirty start, an atomic the adapter refuses, preflight, invalid scenario) or error (no observable effect, initial state not restored) exits 1, with one line and a hint — so a script or a CI chaining runs can stop on it.

To check manually:
```bash
glorfindel list                            # active isolations + blocked IPs
glorfindel reset <resource_id> --yes      # release isolation + unblock all IPs
```

**NSG isolation blocks Azure Monitor Agent** (outbound deny-all). If the VM stays isolated, the next run will hit `detection_timeout` instead of `detection`. Always release before running the next scenario.

**Block IP rules persist** between runs. After a `block_suspicious_ip` action (T1110), the NSG rule stays until explicitly removed. Running `isolate_vm` on a VM with an existing block rule at priority 200 will conflict — always unblock between runs.

**Syslog detection latency**: ~40-60s nominal. Scenario timeout set to 300s for margin (DCR ingestion can vary).

**StorageBlobLogs**: near-realtime (seconds). `AzureNetworkAnalytics_CL` (Traffic Analytics) is unusable for detection — 10-60 min latency.

**Azure's Activity Log (`AzureActivity`), detection only** (AL1): shipped rules watch the control plane — an NSG or one of its rules changed by someone other than Glorfindel (T1562.007), a role assigned (T1098.003), a disk snapshot or download access (T1578.001), a restore point or its disks' download URLs (AL2), Glorfindel's own Run Command outside an isolation's session drain (SID1), and since AL3 a Run Command on a VM by any caller other than Glorfindel (T1651) and a Bastion shareable link (T1133) — those two read every operation, refused attempts included, the card saying it failed; no caller is excluded by default, so an operator's or Annatar's Run Command is a card too, and Glorfindel's own session drain is a card of no rule. A row on a VM the discovery does not know (another subscription) is a card on its resource group, never dropped. A detection on them is always escalated (`control_plane_change`), with no action recommended, by a decision the code builds — the model is not called; each operation has its card, **filed on what it is about** (AL1c), never on a VM it has nothing to do with: an NSG and the VMs it covers, the VM of a snapshot's source disk when Azure still says it, a role's scope, else the resource group — and what the row could not say is written on the card. Glorfindel's own writes are left out: its identity (read from its token — under `az login`, the user's object id only —, `AZURE_CLIENT_ID`, `GLORFINDEL_OWN_CALLERS`) doing an operation it declares on a resource that is its own; its identity on anything else is kept, critical; someone else writing one of Glorfindel's rules is the gravest case, marked critical. The table reaches the workspace only through a **diagnostic setting on the subscription** (category Administrative) — not by default; without it these rules see nothing. Its ingestion takes minutes: the rules look back one hour. For the bench, `activity_log_enabled = true` in `infra/terraform/terraform.tfvars`, then `make celebrimbor-logs-plan` and `make celebrimbor-logs-up` (ID1; free ingestion; rights, test operations and measurement queries in `docs/operations.md`).

**Entra ID's logs (`AuditLogs`, `AADServicePrincipalSignInLogs`), detection only** (C2, defensive half): four shipped rules (`source: azure_entra`) watch identities — a credential added to an application or a service principal (T1098.001), a consent to an application (T1528), a privileged directory role assigned (T1098.003), a service principal signing in from an address never seen in its 14-day baseline (T1078.004). Each carries its thresholds and exclusions; the adapter applies those in code (failures, non-privileged roles, a principal without history). A detection is always escalated (`identity_change`) with its steps — who, what, how to revoke — by a decision the code builds: the model is never called (no UPN reaches its provider), and no action ever runs on an identity; the card is filed on the identity (the application, the principal, the user), never on a VM (AL1c). Glorfindel's own identity, as the actor or the target, is never left out: marked, critical. The logs reach the workspace only through a **diagnostic setting on the tenant** (not by default) — `infra/terraform/entra_logs.tf` proposes it, disabled: `entra_logs_enabled = true` in `infra/terraform/terraform.tfvars`, applied under `az login` by an Entra Security Administrator, with the same Make targets (ID1). It sends the whole tenant's audit and service principal sign-in logs, billed per GB (estimated under 2 USD a month on the bench); whether exporting sign-in logs needs Entra ID P1 or P2 is to be measured.

**The identity executor's contract** (IR1b, the response to come, IR1c): a separate service, never the watch, that will act on an identity only on a human's signed approval. At its start it reads its own Graph token, then its rights again on Graph, read only, against a closed list — `Application.ReadWrite.OwnedBy` and `User.RevokeSessions.All`, and directory roles scoped to the bench (Directory Readers, User Administrator on the bench's administrative unit only); any right that lets it grant itself privileges, or any other, makes it passive and it refuses to start (`glorfindel identity-contract`). Its application sits in Imladris's Terraform, off by default, its permissions consented by the operator at apply (`docs/operations.md`, « L'exécuteur d'identité »). No verb is written yet.

**Each scenario's `detection` block** contains `prerequisites` (verification queries to run before launching), `hints` (purple-team context sent to Glorfindel on `detection_missed`), `timeout` (hard stop for the feedback watcher), and optionally `time_max` (declared SLA). Detection queries and configuration live in `detection_rules.yaml` — not in the scenario.

**Before each run, run the prerequisite queries** in your monitoring system. If any returns no rows, detection will time out.

**Before deploying Glorfindel**, verify remediation readiness:
```bash
glorfindel audit --all   # NSG / backup vault / compute — surfaces IAM gaps with fix commands
```

The audit also checks **NSG precedence**: NSG rules apply the first match by ascending priority, so an `Allow` rule numbered lower than Glorfindel's deny lets its traffic through an isolation or an IP block. Keep your own allow rules at priority 1000 or higher; Glorfindel places its denies in 100–999.

## How we prove it

A claim such as "the VM is isolated" must be true, not likely. Each layer of evidence sees what the others can't — the full picture, with what each layer has found, is in [`docs/design/preuves.md`](docs/design/preuves.md) (French).

```mermaid
flowchart BT
    U["Unit tests<br/>~12,000, 6 min"]
    I["Property-based invariants<br/>in-memory Azure, a moving world,<br/>faults, two writers at once"]
    M["Mutation check<br/>real past bugs re-injected"]
    L["Cross-process locks<br/>real flock"]
    B["Celebrimbor bench<br/>Azure and Terraform behaviour measured"]
    C["azurerm canary<br/>daily on 3.x, 4.x, 5.x"]
    R["Real runs<br/>6 TTPs, measured RTO"]
    U --> I --> M
    L --> I
    B --> C
    B --> R
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef azure fill:#7b5cd6,stroke:#4f3a99,color:#ffffff
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    class U,L data
    class I blue
    class M guard
    class B,C azure
    class R human
```

- **Invariants** — fourteen properties checked after every step of thousands of random sequences: never more reachable than designed, the customer's configuration never changed by Glorfindel (also checked by author, from a journal of every API write), no success claimed on a falsehood, no effect on another VM, the local state always agreeing with Azure, two concurrent writers ending as if one ran after the other, a vanished block put back or reported… The oracles are the test's own — what was released, lost or written, and when — never the markers the code leaves. 500 sequences per push, 10,000 every night.
- **Mutation** — the invariants caught 1 of 17 re-injected bugs before the customer's world moved in the fake Azure; they catch nearly all of them now. A **control set** of 16 plausible bugs, never used to shape the tests, measures how well the suite finds bugs it was not taught: 3 of 16 caught when it was introduced, 10 of 16 now. Over thirty defects that no code review had seen were found this way, and fixed — the worst one emptied the shared quarantine NSG on a second release.
- **Measurement first** — no Azure or Terraform behaviour is assumed: it is measured on the bench (e.g. DNS and IMDS reachable from an "isolated" VM, `terraform apply` not reverting a NIC's NSG swap), and the canary re-checks the provider every day.

## Tests

```bash
make install          # the locked dependencies, hashes checked (requirements/dev.txt) — as CI and the image
pytest
# ~12,000 tests (about six minutes) — 0 Azure calls, 0 LLM calls, 0 writes to ~/.glorfindel
GLORFINDEL_INVARIANT_EXAMPLES=5000 pytest tests/unit/test_invariants.py   # deep run (~8 min)
python scripts/mutation_check.py --examples 500 --rounds 2                # measure the invariants
python scripts/mutation_night.py --list                                   # the mutants only a machine kills, by night
```

The suite is hermetic by construction: `tests/unit/conftest.py` redirects every `~/.glorfindel` path to a temp directory and ignores any local `glorfindel-config.yaml`, and the run fails if a test writes in the repository's folder (a `runs/` left at the root, say), from collection on. What that guard sees, what it does not (a C library's writes once a file is open, a subprocess below the root) and its limits (another process creating a file at the root of the main checkout fails the run wrongly; a `TMPDIR` or `--basetemp` inside the repository; only `tests/unit/` is guarded) are in the docstring of `nothing_written_in_the_repository` and in `docs/operations.md`. CI (`.github/workflows/ci.yml`) installs the locked dependencies (`requirements/dev.txt`, every file checked against its hash — the Glorfindel image installs `requirements/glorfindel.txt`, the injectors' image `requirements/annatar.txt`, the same versions; `make lock` regenerates them, `docs/operations.md`) and runs `ruff check` + `pytest` on Python 3.11 and 3.12, plus the state and identity tests on macOS (case-insensitive file system). When a pull request touches what goes into an image, `.github/workflows/images.yml` builds Glorfindel's image and the injectors' (never pushed) and checks inside each, without network: `--version`, the imports Imladris's preflight checks, the example config under the strict reading (`make images-check` locally; `docs/operations.md`, « La CI des images »). On the head of every push to `main`, `.github/workflows/publish.yml` publishes both images to GHCR (`ghcr.io/grootcyber/eregion-glorfindel`, `-annatar`, public), proven before the push, with a SLSA provenance and an SBOM attested and a keyless signature (sigstore, GitHub's OIDC). Imladris's CD no longer builds: it pulls the release's image by its digest once cosign has verified that it was signed and attested by that workflow, on `main`, at the release's commit; Orodruin gets the injectors' image verified the same way on the operator's machine (`docs/operations.md`, « Les images publiées »).

**Invariant tests** (`tests/unit/test_invariants.py`, Hypothesis): random customer networks in an in-memory Azure (`tests/unit/fake_azure.py` — NSG evaluation, policies, regions, case-insensitive names) and random sequences of isolate / release / block (VM and perimeter) / unblock / reassert / verify / `reset --from-azure`, with faults anywhere — a throttled call or API, a crash before a write or after it, a lost role (every write refused), a full disk — while the customer's world moves: rules added, narrowed or removed, an NSG deleted, an IP changed, a policy set, a VM deleted, a `terraform apply`, a NIC redeployed, a VM created on a deleted VM's address, Glorfindel's own rules or tags edited by hand (narrowed, or turned into an allow, moved behind a customer allow, given another protocol or target), another host writing a NIC right after Glorfindel did, an isolation left by an older version, the configuration changed or unreadable, the clock moving on, the local state lost. Fourteen properties must hold whatever happens: no VM more reachable than its owner designed it; the customer's configuration is what the customer last wrote, and Glorfindel only writes what is its own; no success claimed on a falsehood (every verification is checked at every step); an operation on one VM changes nothing for another (homonyms included); the reassertion never opens anything; one state file per VM; from any state, release brings every VM back to its design, or keeps it in quarantine and says what is unknown; what an operation leaves on Azure is in its state; a release that has started is never undone; the configuration is honoured; two operations at once end as one after the other; a VM of another subscription is never acted on; a vanished block is put back or reported; an orphan rule cutting a live VM off is reported, then taken off by the watch's pass when that VM runs in `non_disruptive` (a card only in `human_only`) — nothing else moves, and after it every live VM is back to its design. 500 sequences per push (failing sequences found at night are replayed first), 10,000 every night on Linux and macOS (`.github/workflows/invariants.yml`); the sequences found are kept as fixed examples (`tests/unit/test_invariant_regressions.py`).

**Mutation check** (`scripts/mutation_check.py`, weekly in `.github/workflows/mutants.yml` for the mutants whose target runs an invariant machine and the control set (CI10b), red as soon as a counted mutant survives a round outside the known survivors, each with its written reason — CI6e): re-introduces, one at a time, 41 bugs Glorfindel really had and checks the invariants catch each of them — plus, for each lot since the eighth pass, the bugs its specification names, measured by that lot's own tests (the six of the inscription, O0, and the two of the `CLAUDE.md` budget, DX1: all caught). At the push budget, 22 are caught by the random sequences in every round and the others by their fixed sequence at every push (one is covered by a unit test, two are equivalent since the code changed). `--control` measures the 16 bugs of the control set, never used to shape the generation: 10 caught in every round. Before each release, the **release gate** (`.github/workflows/release-gate.yml`, CI6) runs every test with 2 000 invariant sequences, every mutant at 500 sequences, control set included — two rounds where chance plays (Hypothesis, the races), one elsewhere, the CD's mutants on the tests that catch them (`scripts/mutants/narrowed.json`, `--narrow FILE`; CI10a) — in shards cut on the durations the gate measured (`--shard K/N`, then `--total`; `scripts/mutants/durations.json`, `--update-durations`, `--plan N`), the Terraform tests, and macOS, which informs and never blocks (the total no longer waits for it, CI10b); `make release-draft` refuses until it is green on main's tree (`docs/operations.md`, « La porte de release »). Every night, `.github/workflows/mutants-night.yml` measures a seventh of the mutants only an invariant machine kills (`scripts/mutation_night.py`: those whose target reaches a machine's test and nothing else, or whose fixed tests miss them) at the gate's 500 sequences on three seeds drawn, says each `CAUGHT n/n`, `flaky` or `SURVIVES`, and opens an issue for a fragile one with the command that replays it (MUT7; `docs/design/preuves.md`, « Les mutants fragiles, de la nuit à la séquence figée »).

Coverage: the 10 LangGraph nodes (incl. confirm_facts and the propose_detection_rule branch), routing rules, signal schema, safety guard, YAML parser, ChromaDB memory, CLI escalation flow, detection rules (RulePoller + auto-apply + eviction), proposed rules lifecycle, grounded detection authoring, campaign planner/synthesizer/runner + replay, audit readiness checks, GlorfindelConfig + ExceptionConfig, AssetRegistry + DiscoveryService (replace-on-refresh, self-evicting threads), PostureChecker (dedup, re-escalation).

## Remove Eregion

Nothing of Eregion stays behind once these are gone. **First, nothing isolated or blocked**: `glorfindel list` must be empty — release or unblock what it lists (`glorfindel reset <resource_id> --yes`), or the VMs stay in quarantine once Glorfindel is gone.

- **Containers and images**: `make glorfindel-stop`, then `docker rmi eregion-glorfindel eregion-annatar`.
- **Local state**, on each host that ran it: `~/.glorfindel/` (isolation and block state, escalations, the console's token, the approved rules, the discovered assets, and the memory of past decisions, `~/.glorfindel/cycles/`), `~/.annatar/` (the `.bashrc` and the history of Annatar's shell), `~/.eregion/` (the campaign reports' index), `~/.cache/chroma/` (the embedding model) and `runs/` in the clone.
- **On Azure**: the quarantine NSGs Glorfindel created (`nsg-glorfindel-quarantine-<region>`, tagged `managed-by=glorfindel`), once no NIC carries one; the service principals — one per service, and a former shared one if you had it — with their role assignments (`az role assignment list --assignee <appId> --all`, then `az ad sp delete --id <appId>` and `az ad app delete --id <appId>`), then the two custom roles once nothing holds them (`az role definition delete --name "Eregion Glorfindel Response"`, the same for `"Eregion Glorfindel Restore"` and `"Eregion Glorfindel Session Drain"`); a diagnostic setting you added for Glorfindel (Activity Log, Entra ID). The bench and Orodruin, if you built them: `make celebrimbor-down CONFIRM=<instance>`, `make orodruin-down`.
- **Elsewhere**: the Discord bot and webhooks you created for it; your provider's API key.

## Security

To report a vulnerability: [`SECURITY.md`](SECURITY.md) (a private advisory on GitHub — never the details in a public issue). The boundaries, who is trusted at each, and what holds them: [`docs/design/modele-de-menace.md`](docs/design/modele-de-menace.md) (French).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The project is developed with Claude Code: [docs/elrond.md](docs/elrond.md) describes how roadmap lots are dispatched to subagents and reviewed.

## License

Apache 2.0 — see [LICENSE](LICENSE).

---

*Annatar corrupts from within. Glorfindel always returns.*
