# Using Glorfindel standalone

[← Back to the README](../../README.md)

Glorfindel doesn't require Annatar. Its main standalone path — **continuous detection** — is [**Evaluate on your infrastructure**](evaluate.md#evaluate-on-your-infrastructure--read-only-on-azure) (it polls the rules, auto-discovers assets, runs posture checks, and recommends or acts per the mode you set). Two more standalone uses below: manual signal injection and a pre-deployment audit.

`glorfindel-config.yaml` is the single source of truth for infrastructure connection details:
- `monitoring_backends` — LAW workspace IDs, Prometheus endpoints, etc. One reserved name, `dir_tenant`, makes a dedicated backend: read only by the rules that name it (`monitoring_backend: dir_tenant`), never by the discovery, the enquiry or the health, never taken by a rule that names no backend; a rule that names it while it is absent is disabled, and said (TEN3, `docs/glorfindel.md`, « Un backend dédié »).
- `action_backends` — Recovery Services Vault for restore
- `exceptions` — fnmatch patterns to opt specific VMs out of the rules applied to every discovered VM (a rule written for a VM still watches it)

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

[← Back to the README](../../README.md)
