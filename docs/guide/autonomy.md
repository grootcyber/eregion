# Autonomy model

[← Back to the README](../../README.md)

Glorfindel operates under strict autonomy rules. The graph enforces them regardless of what the LLM proposes.

**Autonomous** (reversible, no human approval):
`isolate_vm` (rules + the host's open TCP sessions cut; containers, kernel tunnels and UDP not seen), `release_isolation`, `snapshot`, `block_suspicious_ip`

Under the quarantine, the cut of the open sessions (Run Command) can outlast the watch's 300 s wait (302 s on the bench, 09/11): the isolation is then verified on the NSG, and the cut followed on Azure, one card « session cut pending » until it ends, or a card that says it was refused, left sessions open, or never ended; whatever its end, one message closes it (304 s on 12/11), in the VM's Discord thread when the bot is configured, else by the webhook, and the console's ISOLATED badge says it ([`docs/glorfindel.md`](../glorfindel.md), « La coupure suivie sur Azure »).

**Human required** (destructive or irreversible):
`restore_from_backup`, `delete_resource`, `wipe_storage`, `modify_network_rule`, `escalate_permissions`

**Proposed unknown**: Glorfindel proposes freely in snake_case, escalates automatically — human validates and the action gets codified for future runs.

> The graph is defensive by design: even if the LLM proposes a destructive action without `escalate=True`, the routing blocks it.

## Autonomy modes

Three modes, resolved per asset. The default is intentionally conservative.

| Mode | Behavior |
|------|----------|
| `human_only` | Everything escalated as a recommendation — no autonomous action, including reversible ones. Default. |
| `non_disruptive` | The four autonomous actions — isolate (`isolate_vm`), block an address (`block_suspicious_ip`), snapshot, lift the isolation (`release_isolation`) — run alone; only the destructive ones (delete, wipe, restore) wait for a human. An isolation is not a card because of this mode: when it becomes one, a guard held it and the card names it (the confidence, the rule's ceiling, the telemetry, the breaker of the actions…). |
| `full_auto` | Deferred — value rejected by config validation. |

Modes resolve per asset via `glorfindel-config.yaml` (fnmatch pattern matching, case ignored as Azure ignores it in a VM's name; tied entries that disagree give the most prudent mode). Run `non_disruptive` on test VMs, `human_only` on production assets, in the same `watch` session.

The file's section `assets:` (`default_mode`, `allow_destructive`, `list`) gives each VM or pattern a mode, a **priority**, or both: `essential` (its grave detections keep part of the model budget's reserve), `standard` (the default) or `quiet` (a label). The priority sets what Glorfindel spends on a VM and its rank among the grave detections that wait for the model (after their gravity, PRT3) — never what it detects, decides or does alone. The former section `autonomy:` (`critical: true` for `essential`) is read until 1.0, with a note; `glorfindel config migrate` rewrites it as `assets:`, at equal values ([`docs/operations.md`](../operations.md), « Configuration »; [`docs/design/classification.md`](../design/classification.md)).

**The gate's exceptions** (PRT3): after three « False alarm » verdicts on one VM, one rule and one motif (exactly the same sudo line of a short allowlist of programs, without a terminal, only a date in a file's name changing), Glorfindel proposes an exception on a card; accepted (`glorfindel exception accept <card>`, or the console), for seven days, it sets those detections aside without a call to the model — each one counted and said in the console and `glorfindel report`, never silent. It breaks by itself on a grave technique, another motif or a jump of volume, and never sets aside a grave technique; a script, a root shell or a command of the sensitive list never has a motif ([`docs/glorfindel.md`](../glorfindel.md), « La porte qui trie »).

**Who writes the file** (CFG5): behind `EREGION_CONFIG_QUEUE=1` (with the signed action queue), the console asks a change of mode as a signed request and the watch alone writes `glorfindel-config.yaml`, its history and what it applies (`runs/glorfindel/config/`); what relaxes — by hand, by a push, by the CLI — is held until confirmed on the host (`glorfindel config held`, `glorfindel config confirm`). Off (the default), the mode still goes through the signed queue whenever it is on (FS1f, #1600): the console mounts the file read-only and never writes it, and the readiness reserves you accept travel in the request, noted by the watch, which checks the VM again itself; the queue off (`EREGION_ACTION_QUEUE=0`), the console refuses a change of mode and points to the watch's CLI on its host (`glorfindel activate`). The watch still says each change in the history ([`docs/operations.md`](../operations.md), « La configuration demandée par la file »; [`docs/design/configuration-console.md`](../design/configuration-console.md), §4.6).

**A configured mode is an intention; readiness decides.** However a VM becomes autonomous (its own switch in the console, a pattern, the global default, `watch --mode`), it acts alone only once Glorfindel has checked it can actually defend it: rights to isolate (permissions API), session cut available, no customer ALLOW evaluated before a block, a VM type it supports. The watch checks each VM in an autonomous mode as soon as discovery finds it, then at the posture cadence:

| Readiness | What happens |
|---|---|
| Ready | Acts alone, nothing to confirm |
| Reserves (e.g. no Run Command right: open sessions survive) | Stays in `human_only`; one card asks you to read and accept the reserves (console *Review & turn on*, or `glorfindel activate <vm>`) |
| Not ready (no right to isolate, read-only credentials) | Stays in `human_only`, with the fix |

A reserve that appears after activation puts the VM back in `human_only`, with an alert. So setting the global default to `non_disruptive` is safe for VMs created later: none of them acts alone without that check.

**The breaker of the actions** (DJA1): beyond 5 isolations or blocks gone alone in 15 minutes across the fleet, critical VMs included, every new one becomes a card asking whether it is real, and a critical alert goes out; the snapshot still runs alone. The real and the exercises keep separate counts: a burst of exercises never holds a real action. Approving one card gives the autonomy back to its incident only (the same rule, the same source); the breaker re-arms 15 minutes after it tripped and trips again, with a new alert, if the burst goes on; an unreadable state never releases it. `glorfindel status` says where it stands, and so does the console ([`docs/glorfindel.md`](../glorfindel.md), « Le disjoncteur des actions »).

> **First demo tip** — to see autonomous containment in action, start with:
> ```bash
> glorfindel watch runs/ --mode non_disruptive
> ```
> The default `human_only` is the right setting for production assets — it generates detection + recommendations without acting. Switch per-asset once you've seen a few cycles and trust the reasoning. Each VM still passes the readiness check above before it acts alone.

## Observe-only mode

Run with read-only credentials — detect threats and generate recommendations, never call write APIs.

```bash
export GLORFINDEL_READ_ONLY=1   # Azure Reader + Log Analytics Reader SP
glorfindel watch runs/           # detects, investigates, recommends — never writes
```

The console and Discord bot still work — every escalation includes the recommended action and suggested forensic steps. No write risk for a first evaluation: give a peer read-only access to your LAW and let them observe a week of Glorfindel decisions before granting the response role, on the groups it defends (what still leaves the machine: [Evaluate on your infrastructure](evaluate.md#evaluate-on-your-infrastructure--read-only-on-azure)).

The full read-only evaluation walkthrough (Reader SP → workspace config → observe) is [**Evaluate on your infrastructure**](evaluate.md#evaluate-on-your-infrastructure--read-only-on-azure).

**How Glorfindel decides** — from raw signal indicators and explicit criteria, not a TTP→action lookup table, and it justifies each decision in a few sentences. The system prompt contains production-verified examples of correct decisions:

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

This is a few-shot decision on enriched signals, not a routing table. The LLM can deviate on ambiguous signals — the examples anchor validated cases. The safety net is the graph: destructive actions are blocked without `escalate=true` regardless of LLM output, and `verify_action` confirms via Azure API.

When an escalation fires, `glorfindel pending` shows **context-aware next steps generated by the LLM** — referencing the specific signal indicators, past cycle history from ChromaDB, and the resource state.

`GLORFINDEL_WEBHOOK_URL` sends two distinct notifications: escalations (`:rotating_light:` — human action required) and autonomous actions (`:robot_face:` — `isolate_vm ✓`, `block_suspicious_ip ✓`, etc.). A disruptive action Glorfindel takes alone (`isolate_vm`, `block_suspicious_ip`), once verified, also makes a card to judge (JUG1): it enters TO JUDGE and the count of the disruptive actions taken wrongly, one per action, with nothing to approve on it; its announcement names it.

The exercise card that is the detection the weekly drill expects — its rule, on its target, in time, the first of its wire — carries a **proposed verdict** (VP1, [`docs/design/drill-banc.md`](../design/drill-banc.md) §8.2), computed by the watch from the drill's copy in its own image: in TO JUDGE and in the bot's thread, **Confirm** makes it your verdict, **Refuse** erases it. Until then it is never counted, and it compares the detection only — the decision stays yours to judge.

**Interactive Discord bot** (`glorfindel bot`): creates one thread per VM (`🔴 vm-name`) and posts escalations as structured embeds. Buttons:
- **✓ Acknowledge** — marks escalation resolved, archives thread when done
- **📋 Command** — shows the CLI command to run (ephemeral)
- **🔄 Restore** — executes `glorfindel restore` directly from Discord (for `restore_from_backup` and `low_confidence` escalations)
- **↩️ Revert** — executes `glorfindel reset` directly from Discord (for `verification_failed`) — full reset (isolation + IP blocks)

A `/pending` slash command lists open escalations, to the allowed users only (the same list as the buttons, below). Set `DISCORD_PING_ROLE` to notify an on-call role on thread creation, and at each action Glorfindel takes alone (its card to judge, JUG1). When the bot has both its token and `DISCORD_CHANNEL_ID`, escalation webhook notifications are suppressed (bot handles them in threads), and so are the autonomous actions' announcements: the card, the announcement and the closure of a session cut all go in the VM's thread (JUG1, DRN2); but when the bot falls silent (its heartbeat, `~/.glorfindel/bot_heartbeat.json`, absent or older than 3 min), the watch's webhook announces an action taken alone in the channel, once, pinging `DISCORD_PING_ROLE` alone, and the bot, back, never posts it twice (JUG2) — a session cut's closure too, without a ping, and never holding the watch's loop: the fallback runs in a thread of its own, each post bounded to 10 s, three tries at most (JUG2b); a channel without a token runs no bot, so the webhook still posts and `glorfindel watch` warns at startup when nothing alerts. In Docker Compose, only the bot's container gets the token: the watch and the War Room get `GLORFINDEL_DISCORD_BOT` (`1` when the token is set, never its value).

**Who may click**: only the Discord users in `DISCORD_ALLOWED_USERS` or members of a role in `DISCORD_ALLOWED_ROLES` (ids, comma-separated). Anyone else gets an ephemeral refusal, logged by the bot. **Closed by default**: with neither set, every button refuses — the buttons judge, acknowledge and run restores, and Discord shows them to whoever reads the channel; the War Room (behind its token) still judges every card.

[← Back to the README](../../README.md)
