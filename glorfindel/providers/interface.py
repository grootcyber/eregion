"""The provider interface (MC0): what Glorfindel asks of a cloud, and what each cloud
declares it can do.

A provider is one adapter (`glorfindel/providers/<name>/`), the only place its SDK is
imported (`tests/unit/test_provider_boundary.py`). It implements `CloudConnector` and
declares its capabilities: each one names the response actions it serves and the
rights it needs. The readiness check reads that declaration — which rights a VM's
isolation, blocks and session cut need — instead of knowing a cloud's permission names.
Azure is the adapter of production (`glorfindel/providers/azure/`), AWS one written against a
simulated world (`glorfindel/providers/aws/`, MC1).

Everything the core reads of a connector is declared here (CTR5, Q9.1): the actions, the
checks and reads it calls (`Verifications`), the hooks the reassertion follows when the adapter
can (`Hooks`, read through `provided`), and three attributes. What an adapter leaves to the
interface's defaults is said by the readiness (`unprovided`): « not verifiable », « not
followed », never « ready ». Three members stay Azure's own, out of the contract (`OUT_OF_CONTRACT`).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from glorfindel.providers.declared import FOLLOWS, VERIFIES, Hooks, NotProvided, Verifications

__all__ = ["INTERFACE_VERSION", "OUT_OF_CONTRACT", "Capability", "CloudConnector", "DetectionConnector",
           "InterfaceRefused", "NotProvided", "ProviderCapabilities", "capabilities_of", "provided",
           "unprovided"]

# The number of the provider interface (CTR2, #1350; docs/design/contrats-publics.md, §3.5): the
# signatures below, which methods are abstract, the capabilities' form and common names. MAJOR.MINOR,
# its own, never Eregion's version. Public for an adapter written in the repository (Q9). Frozen at
# the release 1.0.0 (Q12): until then the fingerprint table (tests/contracts/fournisseur/) is
# rewritten, the number stays 1.0. Each adapter declares the major it holds
# (`ProviderCapabilities.interface_major`); `capabilities_of` refuses another one (CTR5).
INTERFACE_VERSION = (1, 0)

# Read by the core, Azure's own, out of the contract (Q9): the restore executor's own principal, set on
# the AzureConnector it builds (glorfindel/restore_executor.py), the console's NSG inventory, and who is the
# authority on a grouped pair, set by the CLI on the AzureConnector it builds (glorfindel/grouped_host.py,
# BLK2-Q5).
OUT_OF_CONTRACT = frozenset({"explicit_credential", "list_nsgs", "grouped_host"})


class InterfaceRefused(TypeError):
    """An adapter of another major of the provider interface than this Glorfindel's: refused."""


@dataclass(frozen=True)
class Capability:
    """One thing a provider can do for Glorfindel, in the common vocabulary
    (docs/architecture.md): `name` is stable (the readiness check reads it), `actions`
    the response actions it serves, `rights` what the identity must hold — read without
    writing anything (`check_permissions`). Empty `rights`: not checked by the readiness."""

    name: str
    actions: tuple[str, ...]
    rights: frozenset[str] = frozenset()
    note: str = ""


@dataclass(frozen=True)
class ProviderCapabilities:
    """Everything one provider declares, and the major of the provider interface it holds
    (`interface_major`, required: `capabilities_of` refuses another one)."""

    provider: str
    capabilities: tuple[Capability, ...]
    interface_major: int = field(kw_only=True)

    def get(self, name: str) -> Capability | None:
        return next((c for c in self.capabilities if c.name == name), None)

    def rights(self, name: str) -> frozenset[str]:
        """The rights a capability needs; none if the provider doesn't declare it."""
        cap = self.get(name)
        return cap.rights if cap else frozenset()

    def available(self, name: str, missing_rights) -> bool:
        """Declared, and none of its rights is among `missing_rights`."""
        cap = self.get(name)
        return cap is not None and not (set(missing_rights) & cap.rights)


# The common names (docs/architecture.md, « Le vocabulaire commun »).
NETWORK_QUARANTINE = "network_quarantine"    # isolate by a quarantine group of the provider's
NETWORK_RULES = "network_rules"              # isolate by rules, block an address
SESSION_DRAIN = "session_drain"              # cut the sessions an isolation leaves open
RESTORE_POINT = "restore_point"              # snapshot, restore


def capabilities_of(connector=None) -> ProviderCapabilities:
    """What the connector's provider declares: on the instance when it carries a
    declaration, else on its class — `__class__`, which a `MagicMock(spec=AzureConnector)`
    reports as AzureConnector. A connector that is no CloudConnector (a plain test double,
    or none at all: the audit) reads as the adapter of production, Azure; a CloudConnector
    that declares nothing is a programming error. A declaration of another major of the
    interface than INTERFACE_VERSION's is refused (InterfaceRefused): its adapter was written
    against another contract (CTR5)."""
    declared = getattr(connector, "CAPABILITIES", None)
    if not isinstance(declared, ProviderCapabilities):
        declared = getattr(getattr(connector, "__class__", type(connector)), "CAPABILITIES", None)
    if isinstance(declared, ProviderCapabilities):
        return _held(declared)
    if isinstance(connector, CloudConnector):
        raise TypeError(f"{type(connector).__name__} declares no capabilities (CAPABILITIES)")
    from glorfindel.providers.azure.capabilities import CAPABILITIES
    return _held(CAPABILITIES)


def _held(declared: ProviderCapabilities) -> ProviderCapabilities:
    """The declaration, when it holds this Glorfindel's major of the interface; refused otherwise."""
    major = declared.interface_major
    if isinstance(major, bool) or not isinstance(major, int) or major != INTERFACE_VERSION[0]:
        raise InterfaceRefused(
            f"the provider “{declared.provider}” holds the provider interface {major!r}, this Glorfindel "
            f"reads {INTERFACE_VERSION[0]}: refused (an adapter is written against the major it declares)")
    return declared


def provided(connector, name: str, *, on_class: bool = False):
    """The connector's own `name`, bound, or None when it leaves it to the interface's default (CTR5):
    the way the core reads a hook — a pass whose hook is not provided does nothing, and the readiness
    says it. A member the connector does not have at all (a plain test double): None too.
    `on_class`: provided only when the connector's class carries its own — a double that answers every name (a
    `MagicMock`, with a spec or not) or holds it on the instance alone provides nothing. How the reassertion
    asks `perimeter_nsg_now` (RSM3, CTR5b): a connector that can't say is asked nothing, never refused."""
    if on_class and getattr(type(connector), name, None) in (None, getattr(CloudConnector, name, None)):
        return None
    found = getattr(connector, name, None)
    if found is None or name in getattr(connector, "__dict__", {}):
        return found
    default = getattr(CloudConnector, name, None)
    if default is not None and getattr(type(connector), name, None) is default:
        return None
    return found


def unprovided(connector) -> dict[str, list[str]]:
    """What the connector leaves to the interface's defaults (CTR5): {"verifies": the checks and reads
    it does not do, "follows": the hooks it does not follow} — what the readiness and the console say.
    A connector that is no CloudConnector (a test double) reads as Azure, as `capabilities_of`: none."""
    if not isinstance(connector, CloudConnector):
        return {"verifies": [], "follows": []}
    return {"verifies": [n for n in VERIFIES if provided(connector, n) is None],
            "follows": [n for n in FOLLOWS if provided(connector, n) is None]}


class DetectionConnector(ABC):
    """Provider-agnostic interface for polling alert/detection sources.

    `plane`: "data" (what runs in a workload: Perf, Syslog, storage logs), "control"
    (what is done TO the cloud's resources: Azure's Activity Log — AL1) or "identity" (what
    is done to identities: Entra ID's audit and sign-in logs — C2). A control-plane or an
    identity detection never leads to an autonomous action (`decide` builds its decision
    without the model: an escalation, no action).
    `backend_type`: the monitoring backend type it reads ("" — its own source name).
    `min_lookback_s`: the shortest window a rule on it may look back (ingestion latency);
    a shorter one is said at load."""

    plane = "data"
    backend_type = ""
    min_lookback_s = 0.0

    @abstractmethod
    def poll_alert(
        self,
        query: str,
        since: float,
        timeout_s: float,
        interval_s: float = 10.0,
        match_row=None,
    ) -> tuple[float, dict] | None:
        """Poll until the query returns results or timeout expires.

        since: Unix timestamp — only match events after this time.
        match_row: optional predicate; only a row it accepts counts as a match (the
        first accepted row is returned). None = the first row of the result.
        Returns (elapsed_seconds, first_result_row_as_dict) or None on timeout.
        """
        ...

    @classmethod
    def set_aside(cls, rule_name: str, rows: list[dict]) -> tuple[list[dict], dict | None]:
        """MID1 (#981): the rows of a shipped rule this source knows to be no finding, set aside
        before any routing — (the rows that stay cards, what was said: ``rows`` set aside, ``config``
        a problem of its configuration, ``reason``; None when the source sets nothing aside for this
        rule). The RulePoller counts it in the rule's status. Default: nothing."""
        return rows, None

    def run_query(self, query: str, timespan=None) -> list[dict]:
        """Run a query and return ALL result rows (not just the first).

        Used for discovery queries (e.g. Heartbeat) and campaign replay. timespan is
        an optional (start_dt, end_dt) window. Default implementation returns an empty
        list — backends that support it override this.
        """
        return []


class CloudConnector(Verifications, Hooks, ABC):
    """Provider-agnostic interface. Azure now, AWS/GCP later.

    Each implementation sets `CAPABILITIES` (see capabilities_of), and on each instance the three
    attributes the core reads: `dry_run` (nothing is written, nothing read on the provider),
    `read_only` (its credentials can't write: every write refused), `account_id` (the provider's
    account it acts in — an Azure subscription, an AWS account —, "" or None while not known). The
    checks, reads and hooks it inherits (glorfindel/providers/declared.py) each claim nothing."""

    CAPABILITIES: ProviderCapabilities | None = None
    dry_run: bool
    read_only: bool
    account_id: str | None

    @abstractmethod
    def isolate_vm(self, resource_id: str) -> dict:
        """Block all inbound/outbound traffic on the VM's NIC. Fully reversible."""
        ...

    @abstractmethod
    def release_isolation(self, resource_id: str) -> dict:
        """Remove the isolation NSG rule applied by isolate_vm."""
        ...

    @abstractmethod
    def block_suspicious_ip(
        self, ip: str, resource_id: str, scope: str = "vm", replace: bool = False,
        threat_port: int | None = None,
    ) -> dict:
        """Add deny rule for this IP. scope="vm" (this VM only) | "subnet" (all VMs).
        replace=True (with scope="subnet"): promote — apply the subnet rule, then drop
        the now-redundant VM-scoped rule (create-then-delete → no protection gap)."""
        ...

    @abstractmethod
    def snapshot(
        self, resource_id: str, vault: str = "", wait: bool = True,
        vault_rg: str = "",
    ) -> str:
        """Take an on-demand RSV backup snapshot.

        wait=True: blocks until job completes (~5-20 min). Use for CLI setup workflow.
        wait=False: fire-and-forget — returns job_id immediately. The agent always uses
        it: a blocking snapshot holds the VM's (serialized) signal queue for the whole
        backup — 4h25 on an initial full backup in a real run.
        vault_rg: the vault's resource group (central vault ≠ VM RG); empty → VM's RG.
        """
        ...

    @abstractmethod
    def verify_isolation(self, resource_id: str) -> dict:
        """Confirm that isolation rules are active on EVERY NIC of the VM."""
        ...

    def verify_release(self, resource_id: str) -> dict:
        """Confirm that NO isolation rule remains on any NIC of the VM.

        Not `not verify_isolation()`: that is False as soon as ONE NIC is uncovered, so
        its negation would call a VM released while another NIC is still cut off.
        Default for connectors that don't implement it: no claim (verified=None).
        """
        return {"verified": None, "method": "not_implemented"}

    @abstractmethod
    def verify_snapshot(self, snap_id: str) -> dict:
        """Confirm that a snapshot was actually created."""
        ...

    @abstractmethod
    def restore_from_backup(
        self,
        resource_id: str,
        vault: str = "",
        before_attack_time: str | None = None,
        wait: bool = True,
        staging_storage: str = "",
        vault_rg: str = "",
    ) -> dict:
        """Trigger an Azure Backup OriginalLocation restore. Human-approved action.

        before_attack_time: ISO8601 timestamp — selects the most recent recovery point
        that predates the attack, avoiding restoration of a post-attack backup. Required
        (SEC4c): without it the restore is refused, never the newest point.
        wait=False: returns after triggering the restore job, without polling.
          VM stays deallocated; caller must start it and emit recovery_complete manually.
        vault_rg: the vault's resource group (central vault ≠ VM RG); empty → VM's RG.
        """
        ...

    def list_recovery_points(self, resource_id: str, vault: str = "", vault_rg: str = "") -> list[dict]:
        """The VM's recovery points, read only (SEC4c): [{"name", "time" (ISO 8601 UTC),
        "vault_tier"}], newest first. A provider that can't list them says so."""
        raise NotImplementedError(f"{type(self).__name__}: no recovery points to list")

    def observed_restore(self, resource_id: str, since: str, vault: str = "", vault_rg: str = "") -> dict:
        """The last restore of this VM the provider ran since `since` (ISO 8601), read only
        (REC1): {"job": None}, or facts each with its author — the job, its type, the point it
        restored, the VM's power state and OS disk, the Run Commands of the control plane's log
        and who ran them, what the guest last said — glorfindel/recovery_watch.py decides what
        they prove. A provider that can't read it says so."""
        raise NotImplementedError(f"{type(self).__name__}: no restore to observe")

    def observed_actors(self, resource_id: str, since: str, until: str = "", disks=(),
                        rules_at_isolation=None) -> dict:
        """Who acted on the VM by the control plane since `since`, read only (LEV2): the gestures
        of a closed table — on the VM, its children, disks, network cards, the rules of the
        network groups that govern it, its identity —, each with its author, whatever its status.
        `rules_at_isolation`: the rules the isolation's state recorded, a gesture on them read
        against. {"verdict": "none" | "seen" | "unreadable", "actors", …}: a read cut or failed is
        unreadable, never « nobody ». The lift's rule judges them (LEV3, glorfindel/response/lift.py)."""
        raise NotImplementedError(f"{type(self).__name__}: no actors to observe")

    def door_excused(self, read: dict, **context) -> dict:
        """Each gesture of `read` (``observed_actors``'s) excused for what it is — its caller's own
        operation, on its own target, in its own moment — or a third party's (LEV3, §4.2: the provider
        knows its operations and its own identity). `context`: ``iso`` (the isolation's state),
        ``job_start``, ``job_end`` (epochs), ``windows`` ([(start, end)] of the exercise windows that
        name the VM), ``expected`` ({operation: {ids}}). Default: nothing excused — every actor is a
        third party, the lift held (the prudent way)."""
        return read

    def dossier_reads(self, resource_id: str, at, *, vault: str = "", vault_rg: str = "", only=None,
                      now=None) -> tuple[dict, int]:
        """The dossier's reads of the platform on one VM, anchored on the signal's hour `at`, read only
        (DOS4): ({read id: glorfindel.enquiry.catalog.Reading}, the calls made), the reads of
        glorfindel/enquiry/platform.py. A read that fails is `echec`, never empty. A provider that can't
        read them says so: the dossier says each unreadable."""
        raise NotImplementedError(f"{type(self).__name__}: no dossier reads")

    def observed_rights(self, principal_ids, resource_id: str, scopes=(), deleted: bool | None = None,
                        reading=None) -> dict:
        """Whether an actor keeps a right on the VM that opens the door again, read only (LEV2):
        {"verdict": "held" | "absent" | "unreadable", …}. What can't be read whole (a group, an
        eligibility, a deleted principal) is unreadable, never absent."""
        raise NotImplementedError(f"{type(self).__name__}: no rights to observe")

    def vm_gone(self, resource_id: str) -> bool | None:
        """The VM no longer exists on the provider (its own read answers « not found »): True;
        read: False; can't tell: None — never gone on a guess (A0); a VM outside the account or
        subscription the connector reads in is never gone: refused, or can't tell (ISO23c). The reassertion
        says a VM gone on
        a card of its own, and writes nothing for it (Q6, RSM3). Default: can't tell."""
        return None

    @abstractmethod
    def verify_block_ip(self, ip: str, resource_id: str) -> dict:
        """Confirm that the deny rule for this IP is active on the NSG."""
        ...

    @abstractmethod
    def unblock_ip(self, ip: str, resource_id: str) -> dict:
        """Remove the deny rules created by block_suspicious_ip for this IP."""
        ...

    @abstractmethod
    def restore_job_status(self, vault: str, vault_rg: str, job_name: str) -> str:
        """The provider's status of a restore job ("InProgress", "Completed", "Failed",
        "Cancelled"…), read in the vault's group. The job tracker (glorfindel/jobs.py)
        reconciles its records with it."""
        ...
