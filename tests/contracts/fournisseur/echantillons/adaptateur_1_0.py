"""CTR2 (#1350), rewritten by CTR5 (#1375) before the freeze (Q12): an adapter written against the provider
interface 1.0 — only what the interface requires: each abstract method with its signature, the three
attributes the core reads, a declaration of capabilities in the common vocabulary with the major it holds.
Everything else (the checks, the reads, the hooks) it leaves to the interface's defaults.
tests/unit/test_contracts.py loads it as the core would: it must still build, declare, set its attributes,
accept every call the interface's signatures allow, and each default must do what DEFAULTS records — none
says « ready », none « nothing there ».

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
    interface_major=1,
)


class SampleDetector(DetectionConnector):
    def poll_alert(self, query, since, timeout_s, interval_s=10.0, match_row=None):
        return None


class SampleConnector(CloudConnector):
    CAPABILITIES = CAPABILITIES

    def __init__(self, dry_run: bool = True, read_only: bool = True):
        self.dry_run, self.read_only, self.account_id = dry_run, read_only, ""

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
# (tests/unit/contracts.py, `defaults_seen`): what each one does is DEFAULTS. A default that starts to
# say something else — « verified » where it said « no claim », « ok » where it said « not verifiable »,
# an empty listing where it raised — turns the sample red.
_VM = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-sample/providers/"
       "Microsoft.Compute/virtualMachines/vm-sample")
_NIC = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-sample/providers/"
        "Microsoft.Network/networkInterfaces/nic-sample")
_NSG = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-sample/providers/"
        "Microsoft.Network/networkSecurityGroups/nsg-sample")
_SINCE = "2026-11-30T00:00:00+00:00"
CALLS = {
    "verify_release": {"resource_id": _VM},
    "list_recovery_points": {"resource_id": _VM},
    "observed_restore": {"resource_id": _VM, "since": _SINCE},
    "observed_actors": {"resource_id": _VM, "since": _SINCE, "rules_at_isolation": []},
    "dossier_reads": {"resource_id": _VM, "at": _SINCE},
    "observed_rights": {"principal_ids": ["00000000-0000-0000-0000-000000000002"], "resource_id": _VM},
    # LEV3: the excuses of the door's gestures — by default, none.
    "door_excused": {"read": {"verdict": "none", "actors": []}},
    "vm_gone": {"resource_id": _VM},
    "set_aside": {"rule_name": "sample-rule", "rows": [{"Computer": "vm-sample"}]},
    "run_query": {"query": "Heartbeat | take 1"},
    # CTR5: the checks and reads the core calls.
    "check_permissions": {"resource_id": _VM},
    "check_nsg_access": {"resource_id": _VM},
    "check_backup_points": {"resource_id": _VM, "vault": "rsv-sample", "vault_rg": "rg-sample"},
    "check_compute_access": {"resource_id": _VM},
    "list_backup_items": {"vault": "rsv-sample", "resource_group": "rg-sample"},
    "vm_os": {"resource_id": _VM},
    "vm_power": {"resource_id": _VM},
    "sweep_vm_rules": {"resource_id": _VM, "dry_run": True},
    "remove_orphan_rule": {"orphan": {"nsg_id": _NSG, "rule": "glorfindel-sample"}},
    "recent_changes": {"resource_uri": _NIC},
    # BLK1c: what a lift by Glorfindel alone can't read before it deletes — by default, not verifiable: held.
    "lift_unreadable": {"ip": "203.0.113.9", "resource_id": _VM},
    "enquiry_reads": {"resource_id": _VM, "at": _SINCE, "only": ["sample"]},
    "private_ip_owners": {},
    "control_topology": {},
    "client_network": {},
    "permission_mode": {},
    # CTR5: the hooks the reassertion follows.
    "find_dormant_isolations": {"nsgs": []},
    "followed_drains": {},
    "superseded_drains": {},
    "forget_superseded": {"resource_id": _VM, "asked_at": _SINCE},
    "drop_drain": {"resource_id": _VM},
    "drain_asked_at": {"resource_id": _VM},
    "follow_drain": {"resource_id": _VM, "asked_at": _SINCE},
    "nic_left_addresses": {"nic_id": _NIC, "ips": ["10.0.0.4"], "vm_id": _VM},
    "vm_left_addresses": {"vm_id": _VM, "ips": ["10.0.0.4"]},
    "find_orphan_rules": {"nsgs": []},
    "nsg_listing": {},
    "find_altered_quarantines": {"nsgs": []},
    "read_quarantine": {"nsg_id": _NSG},
    "outside_subscription": {"resource_id": _NSG},
    # ISO6b: the cut of a blocked address's sessions — by default, never « drained ».
    "drain_blocked_ip": {"resource_id": _VM, "ip": "203.0.113.9"},
    # ISO10b: the isolation that withdraws the signal's forensic source — by default, not provided.
    "isolate_withholding": {"resource_id": _VM, "addresses": ["203.0.113.9"]},
    # CTR5b: the subnet's NSG read again before a perimeter pair is put back — by default, not provided: the
    # put-back asks nothing, never « no NSG » nor the NSG its entry records.
    "perimeter_nsg_now": {"resource_id": _VM},
    # BLK2b4: the move of a VM's blocks per address into its grouped pair — by default, not provided: nothing moves.
    "migrate_grouped": {"resource_id": _VM},
    # LEV4: the probation's ports rule — by default, held and never « placed » nor « present ».
    "plan_probation_rule": {"resource_id": _VM},
    "place_probation_rule": {"resource_id": _VM},
    "remove_probation_rule": {"resource_id": _VM, "placements": []},
    "probation_rule_state": {"resource_id": _VM, "placements": []},
}
DEFAULTS = {
    "SampleConnector": {
        "check_backup_points": {"returns": '{\'ok\': False, \'error\': "SampleConnector: check_backup_points not provided — the VM\'s recovery points in its vault: not verifiable"}'},
        "check_compute_access": {"returns": "{'ok': False, 'error': 'SampleConnector: check_compute_access not provided — the reads of the VM and its disks a snapshot needs: not verifiable'}"},
        "check_nsg_access": {"returns": "{'ok': False, 'error': 'SampleConnector: check_nsg_access not provided — the network rules that govern the VM (an allow before a deny): not verifiable'}"},
        "check_permissions": {"returns": "{'ok': False, 'error': 'SampleConnector: check_permissions not provided — the rights its identity holds on the VM: not verifiable'}"},
        "client_network": {"raises": "NotProvided: SampleConnector: client_network not provided — the client's networks (the exposed zone): not verifiable"},
        "control_topology": {"raises": 'NotProvided: SampleConnector: control_topology not provided — what a card of the control plane is filed on: not verifiable'},
        "dossier_reads": {"raises": 'NotImplementedError: SampleConnector: no dossier reads'},
        "drain_asked_at": {"raises": 'NotProvided: SampleConnector: drain_asked_at not provided — the session cut after an isolation: not followed'},
        "drop_drain": {"raises": 'NotProvided: SampleConnector: drop_drain not provided — the session cut after an isolation: not followed'},
        "enquiry_reads": {"raises": "NotProvided: SampleConnector: enquiry_reads not provided — the platform's reads of the enquiry: not verifiable"},
        "find_altered_quarantines": {"raises": 'NotProvided: SampleConnector: find_altered_quarantines not provided — a quarantine group altered by someone else: not followed'},
        "find_dormant_isolations": {"raises": "NotProvided: SampleConnector: find_dormant_isolations not provided — an older version's isolation left on a network group: not followed"},
        "find_orphan_rules": {"raises": "NotProvided: SampleConnector: find_orphan_rules not provided — the orphan rules (a rule of Glorfindel's left on what it no longer guards): not followed"},
        "follow_drain": {"raises": 'NotProvided: SampleConnector: follow_drain not provided — the session cut after an isolation: not followed'},
        "followed_drains": {"raises": 'NotProvided: SampleConnector: followed_drains not provided — the session cut after an isolation: not followed'},
        "forget_superseded": {"raises": 'NotProvided: SampleConnector: forget_superseded not provided — the session cut after an isolation: not followed'},
        "list_backup_items": {"raises": "NotProvided: SampleConnector: list_backup_items not provided — the vault's protected items: not verifiable"},
        "list_recovery_points": {"raises": 'NotImplementedError: SampleConnector: no recovery points to list'},
        "nic_left_addresses": {"raises": "NotProvided: SampleConnector: nic_left_addresses not provided — the proof that a VM left an orphan rule's addresses: not followed"},
        "nsg_listing": {"raises": 'NotProvided: SampleConnector: nsg_listing not provided — one listing of the network groups shared by a pass of the reassertion: not followed'},
        "observed_actors": {"raises": 'NotImplementedError: SampleConnector: no actors to observe'},
        "observed_restore": {"raises": 'NotImplementedError: SampleConnector: no restore to observe'},
        "observed_rights": {"raises": 'NotImplementedError: SampleConnector: no rights to observe'},
        "door_excused": {"returns": "{'verdict': 'none', 'actors': []}"},
        "outside_subscription": {"raises": 'NotProvided: SampleConnector: outside_subscription not provided — a quarantine group outside the account it reads: not followed'},
        "drain_blocked_ip": {"raises": 'NotProvided: SampleConnector: drain_blocked_ip not provided — the cut of the sessions a blocked address holds open, after a login seen from it: not followed'},
        "isolate_withholding": {"raises": "NotProvided: SampleConnector: isolate_withholding not provided — the signal's forensic source withdrawn from its isolation (ISO10b): not followed"},
        "perimeter_nsg_now": {"raises": "NotProvided: SampleConnector: perimeter_nsg_now not provided — the subnet's NSG read again before a perimeter pair is put back (RSM3): not followed"},
        "migrate_grouped": {"raises": "NotProvided: SampleConnector: migrate_grouped not provided — the move of a VM's blocks per address into its grouped pair (BLK2b4): not followed"},
        "permission_mode": {"returns": "'unknown'"},
        "place_probation_rule": {"returns": '{\'status\': \'held\', \'placements\': [], \'why\': "SampleConnector: place_probation_rule not provided — the probation\'s ports rule, placed and read back (LEV4): not verifiable"}'},
        "plan_probation_rule": {"returns": '{\'needed\': True, \'placed\': False, \'why\': "SampleConnector: plan_probation_rule not provided — where a probation\'s ports rule goes (LEV4): not verifiable", \'placements\': []}'},
        "probation_rule_state": {"returns": "'unknown'"},
        "remove_probation_rule": {"returns": '{\'removed\': [], \'failed\': ["SampleConnector: remove_probation_rule not provided — the probation\'s ports rule taken off (LEV4): not verifiable"]}'},
        "private_ip_owners": {"raises": 'NotProvided: SampleConnector: private_ip_owners not provided — which VM holds a private address: not verifiable'},
        "read_quarantine": {"raises": 'NotProvided: SampleConnector: read_quarantine not provided — a quarantine group read again when the listing missed it: not followed'},
        "lift_unreadable": {"returns": "\"SampleConnector: lift_unreadable not provided — what a lift by Glorfindel alone can't read before it deletes (BLK1c): not verifiable\""},
        "recent_changes": {"raises": "NotProvided: SampleConnector: recent_changes not provided — who wrote the VM's network card lately: not verifiable"},
        "remove_orphan_rule": {"returns": "{'removed': False, 'why': 'SampleConnector: remove_orphan_rule not provided — the removal of an orphan rule: not verifiable'}"},
        "superseded_drains": {"raises": 'NotProvided: SampleConnector: superseded_drains not provided — the session cut after an isolation: not followed'},
        "sweep_vm_rules": {"returns": '{\'deleted\': [], \'kept_perimeter\': [], \'failed\': ["SampleConnector: sweep_vm_rules not provided — the sweep of Glorfindel\'s rules on one VM: not verifiable"]}'},
        "verify_release": {"returns": "{'verified': None, 'method': 'not_implemented'}"},
        "vm_gone": {"returns": 'None'},
        "vm_left_addresses": {"raises": "NotProvided: SampleConnector: vm_left_addresses not provided — the proof that a VM left an orphan rule's addresses: not followed"},
        "vm_os": {"raises": "NotProvided: SampleConnector: vm_os not provided — the VM's operating system (a Windows VM keeps its open sessions): not verifiable"},
        "vm_power": {"raises": "NotProvided: SampleConnector: vm_power not provided — the VM's power state (a VM without Heartbeat off, or blind): not verifiable"},
    },
    "SampleDetector": {
        "run_query": {"returns": '[]'},
        "set_aside": {"returns": "([{'Computer': 'vm-sample'}], None)"},
    },
}
