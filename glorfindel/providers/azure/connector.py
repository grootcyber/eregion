"""AzureConnector: the Azure implementation of CloudConnector, assembled from one mixin
per concern, and the two guards every write goes through — the subscription guard
(third review, T1) and the VM lock (moved from actions.py, A1).
"""
from __future__ import annotations

import os
import threading

from glorfindel.providers.azure.away import AwayRulesMixin
from glorfindel.providers.azure.backup import BackupMixin
from glorfindel.providers.azure.block_drain import BlockDrainMixin
from glorfindel.providers.azure.block_holders import BlockHoldersMixin
from glorfindel.providers.azure.blocks import BlockMixin
from glorfindel.providers.azure.capabilities import CAPABILITIES as AZURE_CAPABILITIES
from glorfindel.providers.azure.client_network import ClientNetworkMixin
from glorfindel.providers.azure.door import DoorMixin
from glorfindel.providers.azure.door_rights import DoorRightsMixin
from glorfindel.providers.azure.dormant import DormantMixin
from glorfindel.providers.azure.dossier_reads import DossierReadsMixin
from glorfindel.providers.azure.forensic_withhold import ForensicWithholdMixin
from glorfindel.providers.azure.gone import GoneVmMixin
from glorfindel.providers.azure.isolation import IsolationMixin
from glorfindel.providers.azure.network import NetworkMixin
from glorfindel.providers.azure.older import OlderIsolationMixin
from glorfindel.providers.azure.perimeter import PerimeterMixin
from glorfindel.providers.azure.perimeter_list import PerimeterListMixin
from glorfindel.providers.azure.power import PowerMixin
from glorfindel.providers.azure.probation_rule import ProbationRuleMixin
from glorfindel.providers.azure.quarantine import QuarantineMixin
from glorfindel.providers.azure.readers import ReadersMixin
from glorfindel.providers.azure.recovery import RecoveryMixin
from glorfindel.providers.azure.release import ReleaseMixin
from glorfindel.providers.azure.release_origin import ReleaseOriginMixin
from glorfindel.providers.azure.reset_bare import ResetBareMixin
from glorfindel.providers.azure.restore import RestoreMixin
from glorfindel.providers.azure.run_command import DrainFollowMixin
from glorfindel.providers.azure.sweep import SweepMixin
from glorfindel.providers.azure.unblock import UnblockMixin
from glorfindel.providers.azure.unblock_away import UnblockAwayMixin
from glorfindel.providers.azure.grouped_block import GroupedBlockMixin
from glorfindel.providers.azure.grouped_guards import GroupedGuardsMixin
from glorfindel.providers.azure.grouped_lift import GroupedLiftMixin
from glorfindel.providers.azure.grouped_migrate import GroupedMigrateMixin
from glorfindel.providers.azure.verify import VerifyMixin
from glorfindel.providers.azure.verify_block import VerifyBlockMixin
from glorfindel.providers.interface import CloudConnector
from glorfindel.response.ids import _parse_vm_resource_id, _subscription_of, NotAVmId, standalone_vm_id
from glorfindel.response.locks import _vm_lock, writer_wait_s
from glorfindel.response.policy import WrongSubscriptionError


class AzureConnector(
    NetworkMixin,
    QuarantineMixin,
    IsolationMixin,
    ForensicWithholdMixin,
    DrainFollowMixin,
    ReleaseMixin,
    ReleaseOriginMixin,
    GoneVmMixin,
    AwayRulesMixin,
    OlderIsolationMixin,
    VerifyMixin,
    BlockMixin,
    BlockHoldersMixin,
    BlockDrainMixin,
    VerifyBlockMixin,
    UnblockMixin,
    UnblockAwayMixin,
    GroupedBlockMixin,
    GroupedLiftMixin,
    GroupedMigrateMixin,
    GroupedGuardsMixin,
    PerimeterMixin,
    PerimeterListMixin,
    BackupMixin,
    RestoreMixin,
    RecoveryMixin,
    DoorMixin,
    DoorRightsMixin,
    DossierReadsMixin,
    SweepMixin,
    DormantMixin,
    ResetBareMixin,
    ReadersMixin,
    PowerMixin,
    ClientNetworkMixin,
    ProbationRuleMixin,
    CloudConnector,
):
    """Azure implementation of CloudConnector.

    Mutating actions act on the resource_id they are given. Scope control lives
    upstream, not in a tag allowlist: the per-asset autonomy mode (human_only by
    default) decides whether an action runs at all, and GLORFINDEL_READ_ONLY blocks
    every write (_guard_write). A defender limited to resources tagged as test targets
    would not defend production; the inscription (`eregion-target`, its zone) gates
    the injectors only (eregion_core/inscription.py).
    """

    ISOLATION_RULE_NAME = "glorfindel-isolation-deny-all"
    ISOLATION_PRIORITY = 100
    CAPABILITIES = AZURE_CAPABILITIES      # MC0: what this adapter can do, read by the readiness check

    def __init__(self, dry_run: bool = False, read_only: bool | None = None):
        self.dry_run = dry_run
        # read_only: when the SP only has Reader/Log Analytics Reader, write actions
        # cannot run. human_only mode never calls them, so detection-only deployments
        # work on read-only credentials. Declared via GLORFINDEL_READ_ONLY=1 (the
        # operator knows the SP's role; auto-detection isn't reliable without a write).
        if read_only is None:
            # Any value but a clear "off" keeps it read-only (G2): a typo never turns the
            # writes on.
            from glorfindel.config import read_only_requested
            read_only = read_only_requested()
        self.read_only = read_only
        self._credential = None
        self._subscription_id = None
        self._network = None
        self._compute = None
        self._clients_lock = threading.Lock()

    @property
    def account_id(self) -> str | None:
        """The subscription it acts in, None until its clients are built (the interface's name, CTR5)."""
        return getattr(self, "_subscription_id", None)

    def permission_mode(self) -> str:
        """Return the effective permission regime: 'read_only' or 'read_write'."""
        return "read_only" if self.read_only else "read_write"

    def _guard_write(self, action: str) -> None:
        """Block a mutating action when running on read-only credentials.

        Raised lazily, only when an action is actually attempted — never at init,
        so detection-only (human_only) deployments start cleanly on Reader creds.
        """
        if self.read_only:
            raise PermissionError(
                f"Action '{action}' impossible : credentials lecture seule "
                "(GLORFINDEL_READ_ONLY). Glorfindel détecte et recommande mais ne peut "
                "pas agir. Utilisez un SP avec droits d'écriture pour exécuter les actions."
            )

    def _ensure_clients(self) -> None:
        # Double-checked locking: the lazy SDK import + client creation must be
        # thread-safe. audit.run() and the watch poll threads can call this
        # concurrently; without the lock, simultaneous first-calls trigger parallel
        # imports of azure.core and one thread sees a half-initialised module
        # (ImportError: cannot import name 'Pipeline'). _network is assigned LAST so
        # the lock-free fast path only passes when both clients are fully built.
        if self._network is not None:
            return
        with self._clients_lock:
            if self._network is not None:
                return
            import os
            from azure.identity import DefaultAzureCredential
            from azure.mgmt.network import NetworkManagementClient
            from azure.mgmt.compute import ComputeManagementClient

            sub_id = os.environ.get("AZURE_SUBSCRIPTION_ID")
            if not sub_id:
                raise RuntimeError("AZURE_SUBSCRIPTION_ID is not set")
            # FS1g: a service that must hold its own principal only (the restore executor) gives an
            # explicit credential — never DefaultAzureCredential's chain, the VM's managed identity in it.
            credential = getattr(self, "explicit_credential", None) or DefaultAzureCredential()
            compute = ComputeManagementClient(credential, sub_id)
            network = NetworkManagementClient(credential, sub_id)
            self._credential = credential
            self._subscription_id = sub_id
            self._compute = compute
            self._network = network  # assign last — gate for the fast path


def _same_subscription(method):
    """Refuse to act on (or vouch for) a VM of another subscription (third review, T1).

    The resource ids are reduced to (resource group, name) and every client runs in
    AZURE_SUBSCRIPTION_ID. With a Log Analytics workspace shared by several
    subscriptions, a VM discovered in subscription B was isolated in subscription A —
    on the homonymous VM if one exists. Until clients exist per subscription, the
    action is refused, and the cycle escalates it as action_failed."""
    import functools

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if not self.dry_run:
            rid = kwargs.get("resource_id") or next(
                (a for a in args if isinstance(a, str) and a.lower().startswith("/subscriptions/")), "")
            # The subscription the clients run in — read without building them, so the
            # read-only guard and its clear message still come first.
            target = _subscription_of(rid)
            mine = self._subscription_id or os.environ.get("AZURE_SUBSCRIPTION_ID", "")
            if target and mine and target.lower() != mine.lower():
                raise WrongSubscriptionError(
                    f"{rid.rsplit('/', 1)[-1]} est dans l'abonnement {target}, Glorfindel agit dans "
                    f"{mine} : action refusée (elle viserait une autre VM, ou aucune). "
                    "Agir depuis une instance configurée pour cet abonnement.")
        return method(self, *args, **kwargs)
    return wrapper


def _one_writer(method):
    """Hold the VM's lock for the whole write (see _vm_lock)."""
    import functools

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        rid = kwargs.get("resource_id") or next(
            (a for a in args if isinstance(a, str) and a.lower().startswith("/subscriptions/")), "")
        if self.dry_run or not rid:
            return method(self, *args, **kwargs)
        with _vm_lock(rid.rstrip("/").rsplit("/", 1)[-1], timeout=writer_wait_s()):   # bounded (SEC-H)
            return method(self, *args, **kwargs)
    return wrapper


def _a_vm_id(method):
    """A standalone VM's id or nothing (ISO17, R-A14): the actions aimed at a VM take the last segment of their
    `resource_id` as the VM's name — a scale set's instance, a NIC's or a disk's id named a VM, and that VM was
    isolated. Refused before any read, any write and any lock (this guard is the outermost); the id passed on
    without its trailing slash. A record kept under such an id (an older version's) is named, with the id that
    lifts it — read locally, nothing written."""
    import functools
    import inspect

    signature = inspect.signature(method)

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if self.dry_run:
            return method(self, *args, **kwargs)
        bound = signature.bind(self, *args, **kwargs)
        given = bound.arguments.get("resource_id")
        try:
            bound.arguments["resource_id"] = standalone_vm_id(given)
        except NotAVmId as exc:
            raise NotAVmId(f"{exc}{_kept_under(given)}") from None
        return method(*bound.args, **bound.kwargs)
    return wrapper


def _a_vm_id_or_unknown(method):
    """ISO23d (the cross-review of ISO23c, B2): `vm_gone` of an id that is not a standalone VM's — a NIC's, one
    without its leading slash (the subscription's guard reads none in it), one with a segment after the name —
    answers None, « can't tell », before any read and before the subscription's guard: never « deleted » (A0),
    a lift of a VM there never without its probation. The trailing slash taken off (`standalone_vm_id`): the
    read of `…/web/` named no VM, and its 404 said a VM there deleted."""
    import functools

    @functools.wraps(method)
    def wrapper(self, resource_id, *args, **kwargs):
        if self.dry_run:
            return method(self, resource_id, *args, **kwargs)
        try:
            resource_id = standalone_vm_id(resource_id)
        except NotAVmId:
            return None
        return method(self, resource_id, *args, **kwargs)
    return wrapper


def _kept_under(given) -> str:
    """What the local records keep under an id that is no VM's, and the gesture: '' when nothing."""
    from glorfindel.response.state import _load_block_entries, _load_isolation_state
    try:
        _, name = _parse_vm_resource_id(given)
        what = [w for w, kept in (("an isolation", _load_isolation_state(given)),
                                  ("a block", _load_block_entries(given))) if kept]
    except Exception:
        return ""
    if not what or not name:
        return ""
    rg = _parse_vm_resource_id(given)[0]
    vm = f"/subscriptions/{_subscription_of(given)}/resourceGroups/{rg}/providers/Microsoft.Compute/virtualMachines/{name}"
    return (f". {' and '.join(what)} of VM {name} {'are' if len(what) > 1 else 'is'} recorded under this id (an older version's): lift it with the "
            f"VM's own id, {vm} — the release reads every rule of the VM on Azure and takes Glorfindel's off")


def _orphan_writer(method):
    """remove_orphan_rule (SEC3, N-07) through the same two guards as the other writes: the
    subscription of the NSG it writes, then the lock of every VM the rule cuts, held for
    the whole write — sorted, as the sweep takes them (re-entrant: the sweep's pass
    already holds them). It was safe through its one caller only."""
    import contextlib
    import functools

    @functools.wraps(method)
    def wrapper(self, orphan, *args, **kwargs):
        if self.dry_run or not isinstance(orphan, dict):
            return method(self, orphan, *args, **kwargs)
        nsg_id = str(orphan.get("nsg_id") or "")
        target = _subscription_of(nsg_id)
        mine = self._subscription_id or os.environ.get("AZURE_SUBSCRIPTION_ID", "")
        if target and mine and target.lower() != mine.lower():
            raise WrongSubscriptionError(
                f"{nsg_id.rstrip('/').rsplit('/', 1)[-1]} est dans l'abonnement {target}, Glorfindel "
                f"agit dans {mine} : retrait refusé.")
        victims = sorted({(h.get("vm_id") or h.get("nic_id") or "").rstrip("/").rsplit("/", 1)[-1]
                          for h in orphan.get("cut") or [] if isinstance(h, dict)} - {""})
        with contextlib.ExitStack() as stack:
            for vm in victims:
                stack.enter_context(_vm_lock(vm, timeout=writer_wait_s()))
            return method(self, orphan, *args, **kwargs)
    return wrapper


AzureConnector.remove_orphan_rule = _orphan_writer(AzureConnector.remove_orphan_rule)
for _name in ("isolate_vm", "release_isolation", "block_suspicious_ip", "unblock_ip", "sweep_vm_rules"):
    setattr(AzureConnector, _name, _one_writer(getattr(AzureConnector, _name)))
# ISO6b: the cut of a blocked address's sessions writes on the VM too (its Run Command, its block's entry).
AzureConnector.drain_blocked_ip = _one_writer(AzureConnector.drain_blocked_ip)
for _name in ("isolate_vm", "release_isolation", "verify_isolation", "verify_release",
              "block_suspicious_ip", "unblock_ip", "verify_block_ip", "snapshot",
              "restore_from_backup", "drain_connections", "drain_blocked_ip", "sweep_vm_rules", "check_permissions",
              "observed_restore", "observed_actors", "observed_rights", "vm_power"):
    if hasattr(AzureConnector, _name):
        setattr(AzureConnector, _name, _same_subscription(getattr(AzureConnector, _name)))
# ISO23c: the clients read the id's group and name in their own subscription — another one's VM is refused, never
# « gone » (its homonym missing here proves nothing of it).
AzureConnector.vm_gone = _same_subscription(AzureConnector.vm_gone)
AzureConnector.vm_gone = _a_vm_id_or_unknown(AzureConnector.vm_gone)     # ISO23d: outermost, before any read
# Last, so outermost: refused before the subscription's guard, the VM's lock and any read (ISO17).
for _name in ("isolate_vm", "release_isolation", "block_suspicious_ip", "unblock_ip", "drain_connections",
              "drain_blocked_ip", "sweep_vm_rules"):
    setattr(AzureConnector, _name, _a_vm_id(getattr(AzureConnector, _name)))
def _migration_gate(method):
    """BLK2b4b (Off1, On3): the migration's switch, its dry run and its host read first, outermost — off, nothing
    read, no lock taken, nothing written (on main, every call); away from the watch (`grouped_host` set by the CLI,
    BLK2-Q5), refused: the migration is the watch's alone."""
    import functools

    @functools.wraps(method)
    def wrapper(self, resource_id: str) -> dict:
        from glorfindel.providers.azure.grouped_names import grouped_on
        out = {"status": "off", "resource_id": resource_id, "migrated": [], "kept": [], "failed": []}
        if not grouped_on():
            return out
        if self.dry_run:
            return {**out, "status": "dry_run"}
        if getattr(self, "grouped_host", ""):
            return {**out, "status": "refused", "refused": "the migration into the grouped pair is the watch's "
                    "alone (BLK2-Q5): this host is not the watch's — nothing read, nothing written"}
        return method(self, resource_id)
    return wrapper


# BLK2b4: the migration into the grouped pair rewrites the VM's lists — under its lock, in its subscription, a
# VM's id refused before any of it (the same order as the writers above); its gate outermost (BLK2b4b).
AzureConnector.migrate_grouped = _a_vm_id(_same_subscription(_one_writer(AzureConnector.migrate_grouped)))
AzureConnector.migrate_grouped = _migration_gate(AzureConnector.migrate_grouped)


def explicit_credential(environ):
    """FS1g: the restore executor's own principal, and nothing else — its certificate
    (``AZURE_CLIENT_CERTIFICATE_PATH``, its key drawn on the host), alone: never a client secret (CERT3, #1557:
    a bearer credential, long-lived, that copies — a secret beside the certificate is not even read), never
    DefaultAzureCredential, whose chain reaches the VM's managed identity (the watch's). Its authority pinned
    (CERT2: never AZURE_AUTHORITY_HOST's), the region turned off on the credential built (`central_only`), none
    while a regional setting is present. Raises ValueError when no whole pair is there, RegionalRefused (a
    ValueError) when a regional setting is (the executor refuses to start before)."""
    from glorfindel.providers.azure.authority import AUTHORITY, central_only, refuse_regional
    whose = "the restore executor's credential"
    tenant, client = environ.get("AZURE_TENANT_ID", "").strip(), environ.get("AZURE_CLIENT_ID", "").strip()
    cert = environ.get("AZURE_CLIENT_CERTIFICATE_PATH", "").strip()
    if not (tenant and client and cert):
        raise ValueError("no whole principal of its own: a tenant, a client id and its certificate "
                         "(AZURE_CLIENT_CERTIFICATE_PATH) — a client secret is not accepted")
    refuse_regional(whose, environ)
    from azure.identity import CertificateCredential
    credential = CertificateCredential(tenant, client, authority=AUTHORITY, certificate_path=cert)
    return central_only(credential, whose)
