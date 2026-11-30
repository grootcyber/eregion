"""CTR2 (#1350): an adapter written against the provider interface as it is on 30/11 (0.6.14) — only
what the interface declares, each abstract method with the signature it has that day, a declaration
of capabilities in the common vocabulary. tests/unit/test_contracts.py loads it as the core would:
it must still build, declare, and accept every call the interface's signatures allow.

Never imported by the product; it touches no cloud."""
from __future__ import annotations

from glorfindel.providers.interface import (
    NETWORK_RULES,
    Capability,
    CloudConnector,
    DetectionConnector,
    ProviderCapabilities,
)

CAPABILITIES = ProviderCapabilities(
    provider="sample",
    capabilities=(Capability(NETWORK_RULES, ("isolate_vm", "release_isolation", "block_suspicious_ip")),),
)


class SampleDetector(DetectionConnector):
    def poll_alert(self, query, since, timeout_s, interval_s=10.0, match_row=None):
        return None


class SampleConnector(CloudConnector):
    CAPABILITIES = CAPABILITIES

    def isolate_vm(self, resource_id):
        return {"verified": False}

    def release_isolation(self, resource_id):
        return {"verified": False}

    def block_suspicious_ip(self, ip, resource_id, scope="vm", replace=False, threat_port=None):
        return {"verified": False}

    def snapshot(self, resource_id, vault="", wait=True, vault_rg=""):
        return ""

    def verify_isolation(self, resource_id):
        return {"verified": False}

    def verify_snapshot(self, snap_id):
        return {}

    def restore_from_backup(self, resource_id, vault="", before_attack_time=None, wait=True,
                            staging_storage="", vault_rg=""):
        return {}

    def verify_block_ip(self, ip, resource_id):
        return {"verified": False}

    def unblock_ip(self, ip, resource_id):
        return {}

    def restore_job_status(self, vault, vault_rg, job_name):
        return "Unknown"
