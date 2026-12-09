"""What the core reads of a connector beyond its actions (CTR5, #1375; docs/design/contrats-publics.md,
§2.4 and §3.5): declared in the interface, each with a default that claims nothing (Q9.1).

Two kinds, both inherited by `CloudConnector` (glorfindel/providers/interface.py):
- `Verifications`: the checks and reads the core calls directly — the readiness, the audit, the posture,
  the reassertion, the enquiry, the console. Without the adapter's own, a check answers « not
  verifiable » (``ok`` False, with the reason), a sweep or a removal says it did nothing, a read raises
  `NotProvided`: never « ready », never « nothing there ».
- `Hooks`: what the reassertion follows when the adapter can — the session cut after an isolation, the
  orphan rules, an altered quarantine, an older version's isolation, the subnet's NSG read again before a
  perimeter pair is put back (RSM3, CTR5b), the move of the blocks per address into the grouped pair (BLK2b4)
  —, the cut of a blocked address's
  sessions after a login seen from it (ISO6b, glorfindel/block_cut.py), and the isolation that withdraws the
  signal's forensic source from its forensic access (ISO10b: without it, a plain `isolate_vm`, said). The core
  reads each through `provided(connector, name)` (interface.py): the interface's default is no hook, so the
  pass that would use it does nothing, and the readiness and the console say what is not followed (`unprovided`).
  Called anyway, a default raises `NotProvided`, which says what it does not do.

`VERIFIES` and `FOLLOWS` are what the readiness says of an adapter that lacks a member (the product's
output, in English). Public for an adapter written in the repository (Q9); no adapter is loaded from
outside it before the 1.x.
"""
from __future__ import annotations

# What is not verified, or not read, without the adapter's own (`Verifications`).
VERIFIES = {
    "check_permissions": "the rights its identity holds on the VM",
    "check_nsg_access": "the network rules that govern the VM (an allow before a deny)",
    "check_backup_points": "the VM's recovery points in its vault",
    "check_compute_access": "the reads of the VM and its disks a snapshot needs",
    "list_backup_items": "the vault's protected items",
    "vm_os": "the VM's operating system (a Windows VM keeps its open sessions)",
    "vm_power": "the VM's power state (a VM without Heartbeat off, or blind)",
    "sweep_vm_rules": "the sweep of Glorfindel's rules on one VM",
    "remove_orphan_rule": "the removal of an orphan rule",
    "recent_changes": "who wrote the VM's network card lately",
    "enquiry_reads": "the platform's reads of the enquiry",
    "private_ip_owners": "which VM holds a private address",
    "control_topology": "what a card of the control plane is filed on",
    "client_network": "the client's networks (the exposed zone)",
    "permission_mode": "the regime of its credentials (read only or read write)",
    "plan_probation_rule": "where a probation's ports rule goes (LEV4)",
    "place_probation_rule": "the probation's ports rule, placed and read back (LEV4)",
    "remove_probation_rule": "the probation's ports rule taken off (LEV4)",
    "probation_rule_state": "whether the probation's ports rule is still there (LEV4)",
    "lift_unreadable": "what a lift by Glorfindel alone can't read before it deletes (BLK1c)",
}

# What is not followed without the adapter's own (`Hooks`): the pass that would use it does nothing.
FOLLOWS = {
    "find_dormant_isolations": "an older version's isolation left on a network group",
    "followed_drains": "the session cut after an isolation",
    "superseded_drains": "the session cut after an isolation",
    "forget_superseded": "the session cut after an isolation",
    "drop_drain": "the session cut after an isolation",
    "drain_asked_at": "the session cut after an isolation",
    "follow_drain": "the session cut after an isolation",
    "nic_left_addresses": "the proof that a VM left an orphan rule's addresses",
    "vm_left_addresses": "the proof that a VM left an orphan rule's addresses",
    "find_orphan_rules": "the orphan rules (a rule of Glorfindel's left on what it no longer guards)",
    "nsg_listing": "one listing of the network groups shared by a pass of the reassertion",
    "find_altered_quarantines": "a quarantine group altered by someone else",
    "read_quarantine": "a quarantine group read again when the listing missed it",
    "outside_subscription": "a quarantine group outside the account it reads",
    "drain_blocked_ip": "the cut of the sessions a blocked address holds open, after a login seen from it",
    "isolate_withholding": "the signal's forensic source withdrawn from its isolation (ISO10b)",
    "perimeter_nsg_now": "the subnet's NSG read again before a perimeter pair is put back (RSM3)",
    "migrate_grouped": "the move of a VM's blocks per address into its grouped pair (BLK2b4)",
}


class NotProvided(NotImplementedError):
    """A member of the interface the adapter does not implement: what it does not do, said."""


def not_done(adapter, name: str) -> str:
    """What `name` does not do on this adapter, in a sentence."""
    who = type(adapter).__name__
    if name in FOLLOWS:
        return f"{who}: {name} not provided — {FOLLOWS[name]}: not followed"
    return f"{who}: {name} not provided — {VERIFIES[name]}: not verifiable"


class Verifications:
    """The checks and reads the core calls directly (§2.4): each default claims nothing."""

    def check_permissions(self, resource_id: str) -> dict:
        """The rights the identity holds on the VM, read without writing: {"ok", "missing", "beyond",
        "error"}. Default: not verifiable — the readiness says « rights not verifiable », a reserve."""
        return {"ok": False, "error": not_done(self, "check_permissions")}

    def check_nsg_access(self, resource_id: str) -> dict:
        """The network rules that govern the VM, read: {"ok", "precedence", "error"}. Default: not
        verifiable."""
        return {"ok": False, "error": not_done(self, "check_nsg_access")}

    def check_backup_points(self, resource_id: str, vault: str = "", vault_rg: str = "") -> dict:
        """The vault and a recent recovery point of the VM, read: {"ok", "error", …}. Default: not
        verifiable."""
        return {"ok": False, "error": not_done(self, "check_backup_points")}

    def check_compute_access(self, resource_id: str) -> dict:
        """The reads of the VM and its disks a snapshot needs: {"ok", "error"}. Default: not
        verifiable."""
        return {"ok": False, "error": not_done(self, "check_compute_access")}

    def list_backup_items(self, vault: str = "", resource_group: str = "") -> list[dict]:
        """The vault's protected items, read: [{"resource_id", "latest_age_h", …}]. Default: raises
        NotProvided, never an empty vault."""
        raise NotProvided(not_done(self, "list_backup_items"))

    def vm_os(self, resource_id: str) -> str:
        """"linux" or "windows", "" when the provider can't tell. Default: raises NotProvided."""
        raise NotProvided(not_done(self, "vm_os"))

    def vm_power(self, resource_id: str) -> str:
        """The VM's power state (`running`, `stopped`, `deallocated`…), '' when the provider says none (DET1).
        Default: raises NotProvided — never « stopped », which would make a blind VM off."""
        raise NotProvided(not_done(self, "vm_power"))

    def sweep_vm_rules(self, resource_id: str, dry_run: bool = False) -> dict:
        """Glorfindel's rules on one VM taken off (`dry_run`: listed only): {"deleted",
        "kept_perimeter", "failed"}. Default: nothing taken off, and said failed."""
        return {"deleted": [], "kept_perimeter": [], "failed": [not_done(self, "sweep_vm_rules")]}

    def remove_orphan_rule(self, orphan: dict) -> dict:
        """One orphan rule taken off, under the locks of the VMs it cuts: {"removed", "why", …}.
        Default: not removed, said why."""
        return {"removed": False, "why": not_done(self, "remove_orphan_rule")}

    def lift_unreadable(self, ip: str, resource_id: str) -> str:
        """What a lift by Glorfindel alone (a block of the Internet's expiry or cap, glorfindel/internet_lift.py)
        can't read before it deletes — the VM, an NSG the block may lie on —, read only: "" when everything
        reads, else why (BLK1c). Default: not verifiable — every such lift held, its rules kept, said."""
        return not_done(self, "lift_unreadable")

    def recent_changes(self, resource_uri: str, minutes: int = 60) -> list[str]:
        """Who wrote this resource lately, best effort: one line per write. Default: raises
        NotProvided, never « nobody »."""
        raise NotProvided(not_done(self, "recent_changes"))

    def enquiry_reads(self, resource_id: str, at, *, vault: str = "", vault_rg: str = "", only=None,
                      now=None) -> tuple[dict, int]:
        """The enquiry's reads of the platform on one VM (glorfindel/enquiry/lecteur.py): ({read id:
        Reading}, the calls made). Default: raises NotProvided — the read is never run."""
        raise NotProvided(not_done(self, "enquiry_reads"))

    def private_ip_owners(self) -> dict[str, str]:
        """Private address → the VM's resource id, for every card the provider lists. Default: raises
        NotProvided, never an empty map (which would say « nobody holds it »)."""
        raise NotProvided(not_done(self, "private_ip_owners"))

    def control_topology(self) -> dict:
        """What a card of the control plane is filed on (glorfindel/card_target.py). Default: raises
        NotProvided, never an empty map."""
        raise NotProvided(not_done(self, "control_topology"))

    def client_network(self) -> dict:
        """The client's networks, read (glorfindel/client_network.py). Default: raises NotProvided."""
        raise NotProvided(not_done(self, "client_network"))

    def permission_mode(self) -> str:
        """"read_only" or "read_write", as the adapter runs. Default: "unknown", never « read_write »."""
        return "unknown"

    def plan_probation_rule(self, resource_id: str) -> dict:
        """Where a probation's ports rule goes (LEV4, docs/design/levee-probation.md §7), read only: {"needed",
        "placed" (it can be), "why", "ports", "placements"}. Default: needed and not placeable — the lift held
        (case 7), never « not needed »."""
        return {"needed": True, "placed": False, "why": not_done(self, "plan_probation_rule"), "placements": []}

    def place_probation_rule(self, resource_id: str, before_write=None) -> dict:
        """The ports rule placed and read back BEFORE the quarantine goes (§7.5): {"status": "placed" |
        "not_needed" | "held" | "dry_run", "placements", "why"}. Default: held, nothing written."""
        return {"status": "held", "placements": [], "why": not_done(self, "place_probation_rule")}

    def remove_probation_rule(self, resource_id: str, placements) -> dict:
        """The ports rule taken off and read gone: {"removed", "failed"}. Default: nothing removed, said."""
        return {"removed": [], "failed": [not_done(self, "remove_probation_rule")]}

    def probation_rule_state(self, resource_id: str, placements) -> str:
        """'present' | 'absent' | 'displaced' (there, out of its place since the placing — its precedence, its
        card's addresses or subnet, a card added the internet reaches: an alert, never moved) | 'unknown'.
        Default: 'unknown', never « present »."""
        return "unknown"


class Hooks:
    """What the reassertion follows when the adapter can (§2.4, the hooks): read by `provided`, each
    default raises NotProvided, which says what it does not follow."""

    def find_dormant_isolations(self, nsgs: list | None = None, said=()) -> list[dict]:
        """The network groups holding an older version's isolation and governing nothing (ORPH2)."""
        raise NotProvided(not_done(self, "find_dormant_isolations"))

    def followed_drains(self) -> list[str]:
        """The VMs whose session cut this process follows (DRN1)."""
        raise NotProvided(not_done(self, "followed_drains"))

    def superseded_drains(self) -> list[tuple[str, str]]:
        """The session cuts asked again before their end: (resource id, when asked)."""
        raise NotProvided(not_done(self, "superseded_drains"))

    def forget_superseded(self, resource_id: str, asked_at: str) -> None:
        """One superseded session cut, closed: forgotten."""
        raise NotProvided(not_done(self, "forget_superseded"))

    def drop_drain(self, resource_id: str) -> None:
        """The follower of one VM's session cut, dropped."""
        raise NotProvided(not_done(self, "drop_drain"))

    def drain_asked_at(self, resource_id: str) -> str | None:
        """When the session cut this process follows for the VM was asked."""
        raise NotProvided(not_done(self, "drain_asked_at"))

    def follow_drain(self, resource_id: str, asked_at: str | None = None) -> dict | None:
        """The session cut of the VM, read again: its outcome, or None while it runs."""
        raise NotProvided(not_done(self, "follow_drain"))

    def nic_left_addresses(self, nic_id: str, ips: list[str], vm_id: str = "") -> bool:
        """The network card proven gone from these addresses (gone, read without them, or off the VM)."""
        raise NotProvided(not_done(self, "nic_left_addresses"))

    def vm_left_addresses(self, vm_id: str, ips: list[str]) -> bool:
        """The VM proven gone from these addresses, by its cards."""
        raise NotProvided(not_done(self, "vm_left_addresses"))

    def find_orphan_rules(self, nsgs: list | None = None) -> list[dict]:
        """Glorfindel's rules that cut what no state of it guards any longer."""
        raise NotProvided(not_done(self, "find_orphan_rules"))

    def nsg_listing(self) -> list:
        """The network groups, listed once for a pass of the reassertion."""
        raise NotProvided(not_done(self, "nsg_listing"))

    def find_altered_quarantines(self, nsgs: list | None = None) -> list[dict]:
        """The quarantine groups whose rules someone else changed."""
        raise NotProvided(not_done(self, "find_altered_quarantines"))

    def read_quarantine(self, nsg_id: str) -> dict | None:
        """One quarantine group read again, when the listing missed it."""
        raise NotProvided(not_done(self, "read_quarantine"))

    def outside_subscription(self, resource_id: str) -> str | None:
        """The account a resource is in, when it is not the one the adapter reads; None otherwise."""
        raise NotProvided(not_done(self, "outside_subscription"))

    def drain_blocked_ip(self, resource_id: str, ip: str) -> dict:
        """The sessions `ip` holds open on the VM cut, that address alone, after a block whose address the watch
        saw log in (ISO6b, glorfindel/block_cut.py): {"status": "drained" | "partial" | "pending" | "failed" |
        "unsupported", …}. Not provided: the block's outcome says « unsupported », the block not verified."""
        raise NotProvided(not_done(self, "drain_blocked_ip"))

    def isolate_withholding(self, resource_id: str, addresses: list[str]) -> dict:
        """`isolate_vm`, the given addresses — the signal's own, declared forensic sources — withdrawn from
        the forensic access of this isolation only, and their sessions not spared by its drain (ISO10b): the
        outcome of `isolate_vm`, with `forensic_withheld` saying what was withdrawn, where, and what was not.
        The release gives them back."""
        raise NotProvided(not_done(self, "isolate_withholding"))

    def perimeter_nsg_now(self, resource_id: str) -> str | None:
        """« rg/name » of the NSG the VM's primary card's subnet carries now, None when it carries none; a read
        that fails raises (RSM3). What a put-back of the reassertion asks before it writes a perimeter pair: never
        on an NSG other than the one its entry records (`reassert_gone.refused_elsewhere`, read through
        `provided(…, on_class=True)`). Not provided: the put-back asks nothing, as before — never None (« no NSG
        », every put-back refused) nor the NSG recorded (a check that is none)."""
        raise NotProvided(not_done(self, "perimeter_nsg_now"))

    def migrate_grouped(self, resource_id: str) -> dict:
        """The VM's blocks per address moved into its grouped pair, in every mode — the form only, never a block
        (BLK2-Q1, BLK2b4): {status, resource_id, migrated, kept, failed}. Asked by the watch's pass before each
        reassertion (`glorfindel/response/grouped_migration.py`, read through `provided(…, on_class=True)`). Not
        provided: nothing moves, the pairs per address stay as they are — the form of an adapter without a grouped
        pair."""
        raise NotProvided(not_done(self, "migrate_grouped"))
