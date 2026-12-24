# How it works

[← Back to the README](../../README.md)

**Response loop** — on a detection, Glorfindel first runs targeted investigative queries (which process is writing at 147 MB/s? is a backup agent present?) to enrich the signal before the LLM decides. It then reasons about the observed indicators, past cycles from ChromaDB (none on a grave technique, such as ransomware or exfiltration), and current incident context to choose the minimum effective response. Actions are verified via Azure API. Every cycle is stored in ChromaDB — no fine-tuning required.

**Detection loop** — `detection_rules.yaml` defines continuous polling rules (KQL, PromQL, SPL…). VMs are auto-discovered via LAW Heartbeat — no `resource_id` to maintain. Glorfindel polls independently of any attack simulation.

**Purple team loop** — detection authoring is LLM-generated but **grounded**: anchored on a shared technique catalog *and* the real schema of your log tables (`getschema`), so queries reference columns that actually exist — never hallucinated. Reactively, a missed attack triggers a proposed query; proactively, `glorfindel propose-rules` authors detection for uncovered techniques *before* any attack (cold-start). Every result is a **proposal** — judged as soon as it is proposed: one whose rows would not say which VM they are about (no `_ResourceId`) is recorded unapprovable, with its reason, and never offered — `glorfindel approve-rule <id>` applies the others; the deterministic poller runs the ratified rule (generative at authoring, deterministic at runtime). The rules get better with each cycle.

**Posture loop** — after each discovery cycle, Glorfindel checks that it can actually defend each VM: backup linked and recent, NSG accessible. Missing capabilities are escalated immediately with the exact `az` command to fix them — before an incident, not during.

**Autonomy — two independent gates.** First, a **trust ladder resolved per asset**: Glorfindel starts **observe-only** (`human_only`, the default — every action is recommended, nothing executes), and you grant it autonomy asset by asset as you learn to trust its reasoning. Second, a **hard safety line the graph enforces regardless of mode or LLM output**: destructive actions (restore, delete) always require human approval; reversible ones (isolate, block, snapshot) may run autonomously and are verified via Azure API. The two axes are orthogonal — even in an autonomous mode, destructive stays gated. *(Setup and the full mode table are in [Autonomy model](autonomy.md#autonomy-model).)*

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

## Architecture

```
glorfindel-config.yaml    → infrastructure config (workspace IDs, RSV, exceptions) — not versioned
                             monitoring_backends: LAW workspace GUID, discovery interval
                             action_backends: RSV vault name + resource group
                             exceptions: fnmatch patterns that take VMs out of the rules applied to every VM
                             (never out of a rule written for the VM, nor out of the discovery)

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
  experiment.schema.json → the scenario and fault schema, applied at the run (schema_version required, CTR4)
  scenario.schema.json → a pointer to it, for an editor that names it

infra/terraform/           → Celebrimbor: modular, namespaced, disposable test infra (VM, NSG, Log Analytics, Backup, DCR)
```

[← Back to the README](../../README.md)
