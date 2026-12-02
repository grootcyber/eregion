# Validated TTPs (Azure, real runs)

[← Back to the README](../../README.md)

| TTP | Scenario | Detection source | Detection time | Action | RTO |
|-----|----------|-----------------|----------------|--------|-----|
| T1486 | Ransomware VM | Perf disk write anomaly | 141.6 s (12 Nov; 70.3 s on 9 Nov; 55–71s in June) | `isolate_vm` (autonomous, verified at 463.1 s) → restore approved by a human → release by Imladris (formerly H0) | **27m55s** (12 Nov; 21m29s in June) |
| T1041 | Data exfiltration | StorageBlobLogs (PutBlob, RFC-1918) | ~79–108s* | `isolate_vm` (internal IP) | — |
| T1110.001 | SSH brute force | Syslog DCR (auth facility) | ~58s | `block_suspicious_ip` | — |
| T1548.003 | Sudo privilege escalation | Syslog DCR (auth facility) | ~40s | `isolate_vm` (OS-level compromise) | — |
| T1110+T1548 | Parallel multi-signal | Syslog DCR | 41s / 59s | `block_suspicious_ip` → `isolate_vm` (incident context) | — |
| T1136.001 | Account creation (purple loop) | Syslog DCR (authpriv) | 21–49s | `snapshot` + escalate (confidence < 0.7) | — |

\* T1041: StorageBlobLogs ingestion latency is variable on the Azure side, not the query. Functional SLA, monitored.

**An isolation or a block decided on a line the VM writes waits for a proof from another source** (SEC-A3b, [docs/design/corroboration.md](../design/corroboration.md)). Any local user of a VM writes `Syslog` under the tag it chooses: a brute force, a sudo or an account read there no longer makes Glorfindel act alone on that line alone — the action is held on a card until a source the VM does not write proves it: since SEC-A3f, the VNet flow logs' blobs prove a brute force connection by connection (an established connection of the address to sshd, its source port the one sshd wrote, more than a handshake each way); the kernel's audit log comes with a lot of its own. `Perf` and `StorageBlobLogs` detections act as before; the snapshot stays autonomous, once a VM and an hour. Declare the sources in `glorfindel-config.yaml` (`corroboration:`, [docs/operations.md](../operations.md)).

**Since 0.6.4, T1486 no longer isolates alone** (RDW1, [docs/glorfindel.md](../glorfindel.md), « Le plafond par la règle »). A backup writes as fast as an encryption: on the bench (20 Nov), a benign sustained write fired `ransomware-disk-write` and the model proposed `isolate_vm` at 80 %. The rule now carries a ceiling: on the write rate alone, Glorfindel takes a snapshot (alone in `non_disruptive`, one click in `human_only`) and writes a card that keeps the model's proposal and proposes the isolation, approvable in one click; the isolation is a human's gesture from that card, never run alone. It comes back alone with a fact that corroborates, measured on the bench in a later lot. The row above is the measure of 12 Nov, before the ceiling.

Glorfindel chose the right action on all six by reasoning from raw signal indicators — not from a TTP→action table.

## Caught in the wild

On 2026-06-14, Glorfindel detected a **real SSH brute force** against the exposed sandbox VM — a genuine internet attacker (26 failed attempts), not an Annatar scenario. Running in `human_only` / observe-only mode, it:

- detected the attack from live Log Analytics Syslog data;
- ran `investigate` → found `successful_auth_from_ip` empty → the brute force **failed**, attacker still outside;
- recommended `block_suspicious_ip`, **not** `isolate_vm` — isolating an uncompromised VM would be an over-reaction;
- escalated the recommendation as `mode_hold` without acting (observe mode holds the action before any write).

The full pipeline — rule → detection → investigate → decide → escalate — held on authentic adversarial traffic, outside the Annatar→Glorfindel loop. The real case even surfaced a bug no scripted run had found (the escalation didn't carry the source IP), fixed the same day.

[← Back to the README](../../README.md)
