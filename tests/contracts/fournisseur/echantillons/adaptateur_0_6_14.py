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


# The defaults of the interface this adapter inherits as they are, called with these fixed arguments
# (tests/unit/contracts.py, `defaults_seen`): what each one did on 30/11 is DEFAULTS. A default that
# starts to say something else — « verified » where it said « no claim » — turns the sample red.
_VM = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-sample/providers/"
       "Microsoft.Compute/virtualMachines/vm-sample")
_SINCE = "2026-11-30T00:00:00+00:00"
CALLS = {
    "verify_release": {"resource_id": _VM},
    "list_recovery_points": {"resource_id": _VM},
    "observed_restore": {"resource_id": _VM, "since": _SINCE},
    "observed_actors": {"resource_id": _VM, "since": _SINCE},
    "dossier_reads": {"resource_id": _VM, "at": _SINCE},
    "observed_rights": {"principal_ids": ["00000000-0000-0000-0000-000000000002"], "resource_id": _VM},
    "vm_gone": {"resource_id": _VM},
    "set_aside": {"rule_name": "sample-rule", "rows": [{"Computer": "vm-sample"}]},
    "run_query": {"query": "Heartbeat | take 1"},
}
DEFAULTS = {
    "SampleConnector": {
        "verify_release": {"returns": "{'verified': None, 'method': 'not_implemented'}"},
        "list_recovery_points": {"raises": "NotImplementedError: SampleConnector: no recovery points to list"},
        "observed_restore": {"raises": "NotImplementedError: SampleConnector: no restore to observe"},
        "observed_actors": {"raises": "NotImplementedError: SampleConnector: no actors to observe"},
        "dossier_reads": {"raises": "NotImplementedError: SampleConnector: no dossier reads"},
        "observed_rights": {"raises": "NotImplementedError: SampleConnector: no rights to observe"},
        "vm_gone": {"returns": "None"},
    },
    "SampleDetector": {
        "set_aside": {"returns": "([{'Computer': 'vm-sample'}], None)"},
        "run_query": {"returns": "[]"},
    },
}
