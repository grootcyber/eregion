# CLI reference

[← Back to the README](../../README.md)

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
# Their state is this host's ~/.glorfindel: with the watch on Imladris (formerly H0), run them in its container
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
# GLORFINDEL_LLM_MODEL=gemini/gemini-4-neon        # Google AI Studio (+ GEMINI_API_KEY)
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
GLORFINDEL_ISOLATION_TTL_H=4        # isolation TTL in hours (default: 4): past it, a ttl_exceeded card — never an automatic release; 0: every isolation escalated at once (as check-ttl --ttl 0); negative or unreadable, or infinite (inf): check-ttl refuses it (code 1), the watch says it and keeps 4 h
GLORFINDEL_RECOVERY_INTERVAL_S=60   # the watch reads on Azure the recovery of a VM it isolated, restored from another host (default: 60 s; 0: never)
GLORFINDEL_INCIDENT_TTL_S=300       # incident grouping window in seconds (default: 300)
GLORFINDEL_CONFIDENCE_THRESHOLD=0.7 # min LLM confidence for autonomous action (default: 0.7 — below this, escalate; unreadable or outside [0, 1]: every autonomous action is held). The base: each action's threshold is then learned from the verdicts and the bench (raised alone, lowered only on a card a human accepts, never under 0.6 — CAL1, docs/raisonnement.md §2.7)
GLORFINDEL_LLM_TIMEOUT_S=120        # bound on one model call, per attempt (default: 120 s; a hung provider ends as a cycle_failed card)
GLORFINDEL_DECISION_DRAWS=3         # draws that must agree before a disruptive autonomous action (default: 3, 2 to 10; unreadable, 1 or above 10: every disruptive autonomous action, and every release, is held)
GLORFINDEL_OWN_CALLERS=<id>,<id>    # Glorfindel's identities on Azure, besides its token and AZURE_CLIENT_ID: its own writes in the Activity Log are not escalated (AL1); in Entra ID's logs nothing is left out under them, they are marked critical (C2). Since FS1d, never the console's nor the bot's: they only read
GLORFINDEL_SERVICE_PRINCIPALS=<id>,<id>  # the console's and the bot's client ids (set by docker-compose.yml for the watch, FS1d): never a target of the identity response, marked critical in Entra ID's logs and on the Activity Log's cards — never set aside (AL1)
```

See [.envrc.example](../../.envrc.example) for a ready-to-fill template with provider examples.

[← Back to the README](../../README.md)
