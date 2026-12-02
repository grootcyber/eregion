# Extending Glorfindel

[← Back to the README](../../README.md)

## Adding a detection source (Prometheus, Datadog, Splunk, Sentinel, ...)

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

## Adding a cloud provider (AWS, GCP, ...)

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

[← Back to the README](../../README.md)
