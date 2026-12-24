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

**Status — v0.8.12.** Glorfindel runs on Azure, hosted next to the bench, and responds there: on two bench VMs it may act alone, reversibly (`non_disruptive`); everywhere else a human decides (`human_only`, the default). The full loop runs (0.3): from Orodruin, a public technique (Atomic Red Team) and a declared fault (Chaos Studio) on enrolled targets only, what Glorfindel saw measured and reported. 0.4 held the isolation path to its invariants; the 0.4.x releases harden its edges — the console, the log lines, the channels — and its core: the decision, the local state, the injectors. 0.5 measures the loop on real traffic, adds correlation, and closes a second security counter-audit; 0.6 defends identity, 0.7 has the model reason in the enquiry, from a knowledge base that learns, and from 0.8.0 only the watch writes (below). Released versions and what changed: [`CHANGELOG.md`](CHANGELOG.md); milestones, lots and the five indicators the project is judged by: [`ROADMAP.md`](ROADMAP.md) (French). Security: how to report a vulnerability is in [`SECURITY.md`](SECURITY.md), the boundaries and what holds them in the [threat model](docs/design/modele-de-menace.md) (French).

**From 0.8.0, only the watch writes.** The console and the Discord bot act neither on Azure nor on Glorfindel's local state: each of their gestures — an approval, a verdict, an acknowledgement — is a request signed by their own key, which the watch checks and runs, the restore and identity executors aside, both off by default ([the signed action queue](docs/operations.md#la-file-dactions-signée--les-clés-des-services-fs1b-563--fs1c-571--fsd1-1597--fs1e-1599), French). Hence one step at install, even read-only: the console's key pinned at the watch (step 5 below). The restore from a button stays off by default (not to be turned on before TOT1c, #1792).

**The core — a model's decision, bounded by code.** On a VM's detection, the action is chosen by an **LLM** (provider-agnostic via LiteLLM — Anthropic, OpenAI, Azure OpenAI, Mistral, Gemini, Ollama, self-hosted), never by a TTP→action table. It reasons over the signal, enriched by follow-up queries run *before* deciding — a fixed set, chosen by code from the detected row, each bounded to the VM; the model does not pick them —, over **past real decisions** (a local memory, ChromaDB: the same rule and VM first, never an exercise, none on a grave technique, no fine-tuning) and production-validated few-shot examples. What the model may not decide, code decides: a control-plane or identity detection gets its card from code, without a model call, and a deterministic floor (B3a) proposes an isolation, never executes it. Deterministic guards wrap the model: a **confidence gate** (low confidence → forced escalation), the asset's **autonomy mode** (`human_only` by default) and a **safety graph** that blocks destructive actions without human approval regardless of what the model proposes. *(Annatar runs fixed scenarios deterministically and also has a generative campaign layer — `annatar campaign plan` composes an ATT&CK kill-chain from a shared technique catalog, optionally LLM-planned, and materializes replayable scenarios.)*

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

Annatar's techniques and Gothmog's faults on the left, the targets Celebrimbor enrolled on the right: a wire drawn from one to the other is judged as Orodruin will judge it, and the console launches nothing. The tour, its board and its video, on sample data: [`docs/guide/dagorlad.md`](docs/guide/dagorlad.md). How to use the board (French): [`docs/dagorlad.md`](docs/dagorlad.md).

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

The response, detection, purple-team and posture loops, how an isolation is verified on Azure, and the code's layout: [`docs/guide/architecture.md`](docs/guide/architecture.md).

## Quick start — evaluate read-only on Azure

**The guide, step by step and replayed from zero** (French): [`docs/demarrer/bleu.md`](docs/demarrer/bleu.md) — one path (Docker, `make profile-discover`), checked first by `make doctor`. Below, the same evaluation in short; each step explained, with the restore's staging account and why that rule goes off first: [`docs/guide/evaluate.md`](docs/guide/evaluate.md).

The fastest, safest way to see Glorfindel: point it at your existing Log Analytics Workspace with **read-only** credentials and watch a week of recommendations. It detects and reasons on your real signals but **cannot change anything on Azure** — no Contributor role, no write API. The pitch to a colleague: *"see what I'd have done on your real signals; I can't touch a thing."*

```bash
# 1. A Reader-only service principal (no write permission anywhere)
az ad sp create-for-rbac --name "glorfindel-eval" --role Reader \
    --scopes /subscriptions/<SUBSCRIPTION_ID>
az role assignment create --assignee <appId> \
    --role "Log Analytics Reader" --scope /subscriptions/<SUBSCRIPTION_ID>

# 2. Install, and the credentials
git clone https://github.com/grootcyber/eregion && cd eregion && make install
export AZURE_CLIENT_ID=<eval-sp-app-id> AZURE_CLIENT_SECRET=<eval-sp-secret>
export AZURE_TENANT_ID=<tenant-id> AZURE_SUBSCRIPTION_ID=<subscription-id>
export ANTHROPIC_API_KEY=<key>      # or GLORFINDEL_LLM_MODEL=ollama/<model> + GLORFINDEL_LLM_BASE_URL

# 3. Your workspace: monitoring_backends[0].workspace_id, in this file only
cp glorfindel-config.yaml.example glorfindel-config.yaml

# 4. Observe only: human_only holds every action, no write API is ever called;
#    the noisy data-exfiltration-blob rule off for a first run, in your own layer of rules
mkdir -p ~/.glorfindel && printf 'disable: [data-exfiltration-blob]\n' >> ~/.glorfindel/client_rules.yaml
export GLORFINDEL_READ_ONLY=1
mkdir -p runs && .venv/bin/glorfindel watch runs/ --rules glorfindel/rules/azure/detection_rules.yaml   # terminal 1
.venv/bin/eregion console                                                                           # terminal 2, same variables

# 5. To judge the cards (✓ Right / ✗ Wrong), even read-only: a verdict is a request signed by the console's key,
#    drawn at its start — pin it at the watch, then restart the watch (terminal 1) with it
make queue-keys     # prints: export EREGION_QUEUE_KEYS=console=ed25519:…  (and the key's fingerprint)
```

Until that key is pinned, the watch says at its start which key is missing, and refuses every verdict and acknowledgement (`no_key_pinned`), which the page says; `EREGION_ACTION_QUEUE=0` turns the queue off, verdicts included. With Docker (`make profile-discover`), the printed line goes in `.envrc`, then `make glorfindel-restart`: [`docs/demarrer/bleu.md`](docs/demarrer/bleu.md), step 5.

**Read-only on Azure is not "nothing leaves".** On each decision, the detection's rows — log excerpts, with the VM's name, addresses, user and process names — go to the model's provider (Anthropic by default); to keep them in-house, run a local model (`ollama/<model>`). Nothing is installed on your VMs, and Eregion sends no telemetry of its own. What leaves, exactly: [`docs/guide/evaluate.md`](docs/guide/evaluate.md#evaluate-on-your-infrastructure--read-only-on-azure).

## Documentation

| Guide | What it holds |
|---|---|
| [Evaluate on your infrastructure](docs/guide/evaluate.md) | Read-only on Azure, step by step; what leaves your machine; the cost, and the local models measured |
| [Usage profiles](docs/guide/profiles.md) | What you add to Glorfindel, and the command that starts it (French pages: [`docs/profils/`](docs/profils/README.md)) |
| [Try it in a sandbox](docs/guide/sandbox.md) | The disposable bench, its cost, the install with one principal per service, a first attack from Orodruin |
| [Using Glorfindel standalone](docs/guide/standalone.md) | `glorfindel-config.yaml`, the rules and their layers, a signal written by hand, the audit before going live |
| [Autonomy model](docs/guide/autonomy.md) | What runs alone and what waits for a human, the modes, readiness, the breaker, how Glorfindel reasons, the Discord bot |
| [CLI reference](docs/guide/cli.md) | Every command, and the environment variables |
| [How it works](docs/guide/architecture.md) | The loops, the verified isolation and its diagram, the layout of the code |
| [Validated TTPs](docs/guide/ttps.md) | The techniques run for real on Azure, their times, and an attack caught in the wild |
| [How we prove it](docs/guide/proofs.md) | Invariants, mutation, the bench, and the tests |
| [Operational notes](docs/guide/operations.md) | Glorfindel required before any run, the detection sources and their latency, the identity executor's contract |
| [Extending Glorfindel](docs/guide/extending.md) | A detection source, a cloud provider |
| [Dagorlad, the exercise board](docs/guide/dagorlad.md) | The board's tour on sample data |
| [Remove Eregion](docs/guide/remove.md) | Everything to take away, on the host and on Azure |

**In French**, the guides replayed from zero (`docs/demarrer/`): [observe read-only in 15 minutes](docs/demarrer/bleu.md), [the full bench, from an attack to its proof](docs/demarrer/banc.md), [drive the bench from a phone](docs/demarrer/mobile.md), [what is left to replay on Azure](docs/demarrer/a-rejouer.md). The diagrams: [`docs/architecture.md`](docs/architecture.md); the operator's reference: [`docs/operations.md`](docs/operations.md).

**Security.** To report a vulnerability: [`SECURITY.md`](SECURITY.md) (a private advisory on GitHub — never the details in a public issue). The boundaries, who is trusted at each, and what holds them: [`docs/design/modele-de-menace.md`](docs/design/modele-de-menace.md) (French).

**Contributing.** See [CONTRIBUTING.md](CONTRIBUTING.md). The project is developed with Claude Code: [docs/elrond.md](docs/elrond.md) describes how roadmap lots are dispatched to subagents and reviewed.

## License

Apache 2.0 — see [LICENSE](LICENSE).

---

*Annatar corrupts from within. Glorfindel always returns.*
