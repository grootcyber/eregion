"""Stratus Red Team adapter (R2): invoke a PINNED Stratus binary by technique id to drive the
warmup → detonate → revert → cleanup cycle on the enrolled bench — no home-grown offensive
logic. The adapter never writes an attack: it resolves a technique id against a CLOSED
allow-list (the catalog's ``engine: stratus`` entries) and, for a resolved technique, hands the
runner the exact argv of each phase of Stratus's own cycle. An injector runs those phases from
an armed Orodruin, every phase journaled and capped by the contract
(``annatar/executors/stratus_host.py``).

Where the Atomic adapter (``annatar/engines/atomic.py``) runs a shell test inside a target VM,
Stratus attacks the Azure control plane: each technique provisions its own prerequisites,
detonates against the cloud API and tears them down. Its activity shows in the Azure Activity
Log (detection lot AL1); the real bench run is ID1 (#281).

Fail closed, like the Atomic adapter:
  - a technique id not shaped ``azure.<tactic>.<name>`` is refused — we run only Azure
    control-plane techniques (an aws/gcp/kubernetes id, a path separator, an option-looking
    segment, never reach a process argv);
  - a technique id not on the catalog's closed allow-list is refused (the catalog is the
    contract; an id Stratus knows but the catalog does not is not ours to run);
  - the Stratus binary is checked against its sha256 in ``annatar/stratus/PIN`` at resolve time,
    and the injector (annatar/executors/stratus_host.py) re-checks it BEFORE EVERY phase (not
    only once per run): a binary that is not the pinned one, or one swapped mid-run, runs
    nothing. We pin the binary we exec; the upstream archive's published sha256 sits beside it
    as provenance (annatar/stratus/PIN);
  - the read-only Graph probe a technique declares is held to a GET of a Microsoft Graph read
    path — never a write — so verifying the initial state can only read the directory.

Orodruin has no Internet (docs/design/orodruin-contract.md). Stratus's ``warmup`` provisions
with Terraform, which would otherwise download the Terraform binary and the provider plugins.
Both are staged by ``make stratus-build`` and pinned (annatar/stratus/PIN); only the image of
``make orodruin-push-dev`` carries them (SBM1): without the binary, ``resolve`` refuses.
``airgap_env`` points Stratus at them offline (a run-scoped ``HOME`` with the pre-installed
Terraform, a filesystem mirror of the providers and the plugin cache), so once they are there
``terraform init`` never reaches the network.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from eregion_core.experiment import is_ready

STRATUS_DIR = Path(__file__).resolve().parents[1] / "stratus"

# We run two Stratus platforms: ``azure`` (the Azure resource control plane) and ``entra-id``
# (the Entra ID directory plane, RID2) — never aws/gcp/kubernetes. A Stratus technique id is
# ``platform.tactic.name``, each of tactic/name a lower-case word of [a-z0-9] with '-' between
# inner words; the catalog's closed allow-list is still what a run is held to.
_TECHNIQUE_ID = re.compile(
    r"^(?:azure|entra-id)\.[a-z0-9]+(?:-[a-z0-9]+)*\.[a-z0-9]+(?:-[a-z0-9]+)*$")

# The cycle, in order — Stratus's own verbs, mapped onto the injector interface
# (prepare, inject, revert, clean up). ``cleanup`` always runs last, whatever the rest did.
PHASES = ("warmup", "detonate", "revert", "cleanup")

# A PIN line: "#   <sha256>  <label>" (same shape as annatar/atomics/PIN).
_PIN_LINE = re.compile(r"^#\s+([0-9a-f]{64})\s+(\S+)\s*$")
# The label of the binary the adapter execs; the other PIN lines are provenance / staging.
BINARY_LABEL = "stratus"

# A Microsoft Graph read path a probe may name: a v1.0 path (optionally with a query), fetched
# with GET only. The read-only guarantee is the GET method the executor hard-codes; this just
# pins Graph v1.0 and rejects anything malformed — no scheme, no host, no whitespace, no
# control character — so a probe can only read the directory.
_GRAPH_READ = re.compile(r"^/v1\.0/[A-Za-z0-9$()',./_=&?:@%+-]+$")


class StratusError(ValueError):
    """The technique cannot be run faithfully — refused before anything runs."""


@dataclass
class GraphProbe:
    """A read-only Microsoft Graph check of the initial state, run before ``detonate`` and after
    ``cleanup``. ``read`` is a Graph v1.0 path fetched with GET; ``expect_absent`` says the
    initial state is the target NOT existing (an empty listing) — the technique creates it, the
    cleanup removes it. Held to a read path, so the probe can only read."""

    name: str
    read: str
    expect_absent: bool = True

    def request(self) -> tuple[str, str]:
        """``(method, path)`` — always GET; raises if ``read`` is not a Graph read path."""
        if not _GRAPH_READ.fullmatch(self.read or ""):
            raise StratusError(
                f"graph probe {self.name!r}: {self.read!r} is not a Microsoft Graph v1.0 read "
                "path — a probe can only read the directory (GET), never change it"
            )
        return "GET", self.read

    def holds(self, body: dict) -> bool:
        """Does the initial state hold, given the Graph answer? An empty ``value`` list (or no
        object) means the target is absent; a non-empty one means it is present."""
        value = body.get("value") if isinstance(body, dict) else None
        present = bool(value) if isinstance(value, list) else bool(body)
        return (not present) if self.expect_absent else present


@dataclass
class StratusPhase:
    """One phase of the cycle, resolved to the exact process argv the injector will run."""

    name: str
    argv: list[str]
    label: str


@dataclass
class ResolvedTechnique:
    """One Stratus technique, resolved to the phases the runner will invoke and its read-only
    initial-state probe — ready to run, or refused."""

    technique_id: str
    tactic: str
    ttp: str
    name: str
    binary_digest: str
    phases: list[StratusPhase] = field(default_factory=list)
    graph_probe: GraphProbe | None = None

    def phase(self, name: str) -> StratusPhase:
        for p in self.phases:
            if p.name == name:
                return p
        raise StratusError(f"no phase {name!r} in {self.technique_id}")


def pinned_digests(stratus_dir: Path | None = None) -> dict[str, str]:
    """``{label: sha256}`` as ``PIN`` records them — ``{}`` when there is no PIN."""
    stratus_dir = stratus_dir or STRATUS_DIR
    try:
        text = (stratus_dir / "PIN").read_text(encoding="utf-8")
    except OSError:
        return {}
    return {m.group(2): m.group(1) for m in map(_PIN_LINE.match, text.splitlines()) if m}


def verify_binary(binary_path: str | Path, stratus_dir: Path | None = None) -> str:
    """The sha256 of the staged Stratus binary, checked against ``annatar/stratus/PIN`` at run
    time (SEC5): a binary that is not the pinned one refuses before any phase runs. Returns the
    digest."""
    path = Path(binary_path)
    try:
        raw = path.read_bytes()
    except OSError as e:
        raise StratusError(
            f"the Stratus binary at {path} cannot be read ({type(e).__name__}) — not run; stage "
            "it into the Orodruin image (annatar/stratus/README.md)"
        ) from e
    pinned = pinned_digests(stratus_dir).get(BINARY_LABEL)
    if pinned is None:
        raise StratusError(
            f"annatar/stratus/PIN records no sha256 for the Stratus binary ({BINARY_LABEL!r}) "
            "— not run"
        )
    digest = hashlib.sha256(raw).hexdigest()
    if digest != pinned:
        raise StratusError(
            "the Stratus binary does not match its sha256 in annatar/stratus/PIN — not the "
            "pinned binary (v2.39.0); not run"
        )
    return digest


def _stratus_entries(catalog: dict | None = None) -> dict[str, dict]:
    """``{engine_ref: entry}`` for every catalog technique on the ``stratus`` engine — the
    closed allow-list. Loads the shared catalog when none is given (best effort: ``{}``)."""
    if catalog is None:
        from annatar.campaign.catalog import load_catalog
        catalog = load_catalog()
    out: dict[str, dict] = {}
    for entry in catalog.values():
        if entry.get("engine") == "stratus" and entry.get("engine_ref"):
            out[str(entry["engine_ref"])] = entry
    return out


def allowed_techniques(catalog: dict | None = None) -> set[str]:
    """The closed allow-list: the Stratus technique ids the catalog vouches for AND marks ready —
    ``implemented`` or ``proven`` (``eregion_core.experiment.is_ready``, V31, #889). A ``planned``
    entry is not on it (fail closed on the rest)."""
    return {tid for tid, entry in _stratus_entries(catalog).items()
            if is_ready(entry.get("status"))}


def _not_ready(tid: str, entry: dict) -> str:
    """Why a catalog entry is not one an injector plays (its status), or "" (V31, V-17)."""
    status = entry.get("status")
    if is_ready(status):
        return ""
    return (f"technique {tid!r} has status {status!r} in the catalog — only an 'implemented' or "
            "'proven' technique runs; not run")


def _graph_probe(entry: dict) -> GraphProbe | None:
    """The entry's read-only initial-state probe, or ``None``. Its shape is held (fail closed):
    a mapping with a ``name`` and a ``read`` path, an optional boolean ``expect_absent``."""
    spec = entry.get("graph_probe")
    if spec is None:
        return None
    if not isinstance(spec, dict):
        raise StratusError("graph_probe must be a mapping (name, read, expect_absent)")
    name, read = spec.get("name"), spec.get("read")
    if not isinstance(name, str) or not name.strip():
        raise StratusError("graph_probe needs a name")
    if not isinstance(read, str) or not read.strip():
        raise StratusError(f"graph_probe {name!r} needs a Graph v1.0 read path")
    absent = spec.get("expect_absent", True)
    if not isinstance(absent, bool):
        raise StratusError(f"graph_probe {name!r}: expect_absent must be true or false")
    probe = GraphProbe(name=name.strip(), read=read.strip(), expect_absent=absent)
    probe.request()   # hold it to a read path now (fail closed before any run)
    return probe


def _lookup(technique_id: str, catalog: dict | None) -> tuple[str, dict]:
    """``(technique_id, entry)`` for a technique on the closed allow-list — the two fail-closed
    checks shared by ``resolve`` and ``describe``: the id is an Azure or Entra ID Stratus id, and
    it is one the catalog vouches for. Raises ``StratusError`` otherwise, before anything runs."""
    tid = (technique_id or "").strip()
    if not _TECHNIQUE_ID.fullmatch(tid):
        raise StratusError(
            f"technique id {technique_id!r} is not an 'azure.<tactic>.<name>' or "
            "'entra-id.<tactic>.<name>' Stratus id (lower-case, dot-separated) — refused, never "
            "sent to a process"
        )
    entries = _stratus_entries(catalog)
    entry = entries.get(tid)
    if entry is None:
        raise StratusError(
            f"technique {tid!r} is not on the catalog's closed allow-list "
            f"({sorted(entries) or '(none)'}) — not ours to run"
        )
    return tid, entry


def resolve(technique_id: str, *, binary_path: str | Path,
            stratus_dir: Path | None = None, catalog: dict | None = None) -> ResolvedTechnique:
    """Resolve a Stratus technique id to the phases to run — or refuse (fail closed).

    ``binary_path`` is the staged Stratus binary; its sha256 is checked against the PIN here,
    so a resolved technique already carries a verified binary."""
    tid, entry = _lookup(technique_id, catalog)
    why = _not_ready(tid, entry)
    if why:
        raise StratusError(why)   # V31: refused before the binary, the arming, any phase
    digest = verify_binary(binary_path, stratus_dir)
    binary = str(binary_path)
    phases = [
        StratusPhase(name=name, argv=[binary, name, tid], label=f"stratus {name} {tid}")
        for name in PHASES
    ]
    return ResolvedTechnique(
        technique_id=tid,
        tactic=str(entry.get("tactic") or ""),
        ttp=str(entry.get("ttp") or ""),
        name=str(entry.get("name") or tid),
        binary_digest=digest,
        phases=phases,
        # A DIRECTORY technique (entra-id.*) carries NO Graph probe: it runs in the dedicated
        # throwaway tenant, where Orodruin reads nothing (TEN2, § 4a — "non vérifié : tenant dédié,
        # Orodruin n'y lit rien"). The read-only probe is Orodruin's identity reading the real
        # tenant's directory; cross-tenant that would be a bridge § 7 forbids, so there is none.
        graph_probe=None if is_directory_technique(tid) else _graph_probe(entry),
    )


def describe(technique_id: str, *, catalog: dict | None = None) -> dict:
    """What a dry run shows, from the catalog alone — no binary check, no process. Raises
    ``StratusError`` if the id is not in the catalog (the same fail-closed checks). V31: it shows
    the entry's status, and ``refused`` says why a real run would refuse it (a ``planned``
    entry), so the dry run and the run say the same thing."""
    tid, entry = _lookup(technique_id, catalog)
    return {
        "technique_id": tid,
        "status": str(entry.get("status") or ""),
        "refused": _not_ready(tid, entry),
        "ttp": str(entry.get("ttp") or ""),
        "tactic": str(entry.get("tactic") or ""),
        "name": str(entry.get("name") or tid),
        "phases": list(PHASES),
        # None for a directory technique: no Graph probe in the dedicated tenant (TEN2, § 4a).
        "graph_probe": None if is_directory_technique(tid) else _graph_probe(entry),
    }


# Stratus's own override for the Terraform binary it runs (runner.go, EnvVarStratusTerraformBinaryPath):
# set it and Stratus uses that binary (when it is >= its TerraformVersion) instead of downloading one.
STRATUS_TERRAFORM_BINARY_ENV = "STRATUS_TERRAFORM_BINARY_PATH"


def airgap_env(run_home: str | Path, *, terraform_binary: str | Path | None = None,
               terraformrc: str | Path | None = None) -> dict[str, str]:
    """The offline environment Stratus runs its warmup Terraform with — no network.

    ``run_home`` is a WRITABLE, run-scoped ``HOME``: Stratus writes its state under
    ``<run_home>/.stratus-red-team/<technique>/`` (internal/state/state.go: ``os.UserHomeDir()`` +
    ``.stratus-red-team``), so it must be writable — the staged ``/opt/stratus/home`` is read-only
    in the image, which is why the executor builds a fresh HOME per run (R2BS).

    ``terraform_binary`` is the pinned Terraform staged read-only in the image. Passed as
    ``STRATUS_TERRAFORM_BINARY_PATH`` (runner.go), Stratus runs it — it is 1.3.10, its ``>=`` check
    passes — and never downloads one; the binary is only executed, so a read-only path is fine.
    ``terraformrc`` (``TF_CLI_CONFIG_FILE``, a filesystem mirror of the providers that excludes
    direct installs) keeps ``terraform init`` off the registry; Stratus leaves its plugin cache at
    its default under the writable HOME. Stratus passes the inherited environment through to
    Terraform (pkg/stratus/runner/terraform.go), so these reach ``terraform init``.

    These are overrides layered over the closed list of inherited names (V31: PATH, the locale, the
    CA bundle — never the rest of the process environment, nor Orodruin's credentials); the
    injector merges them with the run's identity (annatar/executors/stratus_host.py)."""
    env = {"HOME": str(run_home)}
    if terraform_binary is not None:
        env[STRATUS_TERRAFORM_BINARY_ENV] = str(terraform_binary)
    if terraformrc is not None:
        env["TF_CLI_CONFIG_FILE"] = str(terraformrc)
    return env


# The warmup's Terraform authenticates to Azure through the azurerm provider. On an armed Orodruin
# the hardened container carries ONLY the host's SYSTEM-ASSIGNED managed identity — no
# service-principal credential, no Azure CLI — so the provider, which otherwise finds no credential
# offline, must be told to use that identity: ``ARM_USE_MSI`` with the subscription and tenant (the
# IMDS token names neither). The azurerm provider reads these from its ``ARM_*`` schema (MSI1, #608).
ARM_USE_MSI_ENV = "ARM_USE_MSI"
ARM_SUBSCRIPTION_ENV = "ARM_SUBSCRIPTION_ID"
ARM_TENANT_ENV = "ARM_TENANT_ID"
# A service-principal credential in the environment means a run authenticating by it (a developer's
# ``.envrc``) — MSI is then NOT forced over it. Every service principal carries a CLIENT ID, whatever
# the secret form (password, certificate, federated/OIDC token); the host's system-assigned managed
# identity carries none (orodruin.env sets no AZURE_CLIENT_*), so a client id — or any explicit SP
# secret — means "a credential is configured, leave the provider's auth alone".
_SP_CREDENTIAL_ENV = (
    "ARM_CLIENT_ID", "AZURE_CLIENT_ID",                              # every SP carries a client id
    "ARM_CLIENT_SECRET", "AZURE_CLIENT_SECRET",                      # by password
    "ARM_CLIENT_CERTIFICATE_PATH", "AZURE_CLIENT_CERTIFICATE_PATH",  # by certificate
    "ARM_USE_OIDC", "AZURE_FEDERATED_TOKEN_FILE",                    # by federated / OIDC token
)
# The subscription and tenant the managed identity acts in (the IMDS token names neither). Read from
# the ARM_* names first, then Eregion's own: AZURE_SUBSCRIPTION_ID is mandatory; the bench tenant is
# EREGION_TENANT_ID (the name Orodruin's contract uses), but a control-plane technique with no Graph
# probe may leave it unset, so AZURE_TENANT_ID is accepted too.
_SUBSCRIPTION_SRC = ("ARM_SUBSCRIPTION_ID", "AZURE_SUBSCRIPTION_ID")
_TENANT_SRC = ("ARM_TENANT_ID", "EREGION_TENANT_ID", "AZURE_TENANT_ID")


def _first_set(environ: Mapping[str, str], names) -> str | None:
    """The first of ``names`` whose value is set and not blank — whitespace is not a value, stripped
    the same way ``graph_declared`` strips the tenant (``eregion_core/orodruin.py``)."""
    for name in names:
        value = (environ.get(name) or "").strip()
        if value:
            return value
    return None


def azure_provider_env(environ: Mapping[str, str]) -> dict[str, str]:
    """Tell Terraform's azurerm provider to authenticate the warmup by the HOST's managed identity.

    On an armed Orodruin no service-principal credential is in the environment — the hardened
    container holds only the host's system-assigned managed identity — and the provider finds no
    credential offline (no SP secret, no Azure CLI), so it must be told to use that identity:
    ``ARM_USE_MSI`` with the subscription and tenant (the IMDS token names neither). When a
    service-principal credential IS present (a client id, a secret, a certificate or a federated
    token — a developer run) nothing is set and the provider's own auth is left to resolve it; MSI
    is never forced over a configured credential. Both the subscription and the tenant must be
    named, else nothing is set: a half-configured provider would fail less clearly than the
    unchanged one — so a control-plane technique that leaves ``EREGION_TENANT_ID`` unset must name
    the tenant another way (``infra/orodruin/orodruin.env.example``).

    STG1 (#1980): the Stratus executor no longer calls it — a control-plane phase runs only under
    the dedicated identity (``stratus_run_env``) and refuses without it, never on the host's managed
    identity. Kept, with its tests, as MSI1's measured rule for a provider on a managed-identity
    host; a caller added again must not reopen the Stratus fallback (STG1's mutants)."""
    if any((environ.get(k) or "").strip() for k in _SP_CREDENTIAL_ENV):
        return {}
    sub = _first_set(environ, _SUBSCRIPTION_SRC)
    tenant = _first_set(environ, _TENANT_SRC)
    if not (sub and tenant):
        return {}
    return {ARM_USE_MSI_ENV: "true", ARM_SUBSCRIPTION_ENV: sub, ARM_TENANT_ENV: tenant}


# R2c pièce 4: when the dedicated Stratus identity is configured, the Stratus run authenticates AS
# STRATUS by the federated exchange (the FIC posed by R2BGc), on the DEDICATED subscription — never
# Orodruin's managed identity (MSI1: the IMDS is blocked from the sandbox, pièce 3) nor the bench
# subscription. Orodruin's managed-identity assertion is fetched on the HOST (where the IMDS is
# reachable), written to a file and mounted into the sandbox container; the provider exchanges it
# for a Stratus token against login.microsoftonline.com, which the sandbox network reaches. The
# exact OIDC env names (azurerm's ARM_OIDC_*, the Go SDK's AZURE_FEDERATED_*) are confirmed at the
# real run (ID1, #281); both families are set here.
STRATUS_CLIENT_ID_ENV = "EREGION_STRATUS_CLIENT_ID"
STRATUS_SUBSCRIPTION_ENV = "EREGION_STRATUS_SUBSCRIPTION"
STRATUS_ASSERTION_FILE_ENV = "EREGION_STRATUS_ASSERTION_FILE"


def stratus_run_env(environ: Mapping[str, str]) -> dict[str, str]:
    """The auth overrides for a Stratus run under its dedicated identity. Empty when
    ``EREGION_STRATUS_SUBSCRIPTION`` is not set — the executor then REFUSES the control-plane phase
    (STG1, #1980: no fallback to the host's managed identity; ``stratus_host._env``). Set, the run
    authenticates AS STRATUS by the federated exchange, on the dedicated subscription (never
    Orodruin's managed identity nor the bench subscription): its client id, the assertion token
    file (fetched on the host, mounted in) and the tenant must ALL be present — else it RAISES
    rather than fall back to the managed identity or the bench (the v1 blocker, fail closed). Both
    the ARM_* (azurerm) and AZURE_* (the Go SDK's azidentity) OIDC names are set; the exact ones
    are confirmed at the bench (ID1, #281)."""
    sub = _first_set(environ, (STRATUS_SUBSCRIPTION_ENV,))
    if not sub:
        return {}
    client_id = _first_set(environ, (STRATUS_CLIENT_ID_ENV,))
    token_file = _first_set(environ, (STRATUS_ASSERTION_FILE_ENV,))
    tenant = _first_set(environ, _TENANT_SRC)
    if not (client_id and token_file and tenant):
        raise RuntimeError(
            "EREGION_STRATUS_SUBSCRIPTION is set but the federated identity is incomplete "
            "(EREGION_STRATUS_CLIENT_ID, EREGION_STRATUS_ASSERTION_FILE, the tenant) — refusing to "
            "fall back to the managed identity or the bench subscription")
    return {
        "ARM_USE_OIDC": "true",
        "ARM_CLIENT_ID": client_id, "AZURE_CLIENT_ID": client_id,
        "ARM_TENANT_ID": tenant, "AZURE_TENANT_ID": tenant,
        "ARM_SUBSCRIPTION_ID": sub, "AZURE_SUBSCRIPTION_ID": sub,
        "ARM_OIDC_TOKEN_FILE_PATH": token_file, "AZURE_FEDERATED_TOKEN_FILE": token_file,
    }


# ── TEN2 (#857): a DIRECTORY (Entra ID) technique runs in a dedicated, throwaway TENANT ────────
# docs/design/tenant-test-annuaire.md. A directory technique (platform ``entra-id.*``) needs
# privileged Graph WRITES at warmup (create an application + its service principal, assign a
# directory role, add a secret). Orodruin's contract refuses — rightly — any Graph write on the
# real tenant (``EREGION_TENANT_ID``): such a right is tenant-wide, so granting it on the real
# directory would put the whole directory in the blast radius. A directory technique runs instead
# under a NATIVE APPLICATION of a DEDICATED tenant — a throwaway directory where a write is without
# consequence on the real one. The structural boundary is the tenant frontier itself: a credential
# of an application of tenant B cannot mint a Graph token for tenant A (§ 3). This is distinct from
# R2b's control-plane guard, which bounds a dedicated SUBSCRIPTION within Orodruin's OWN tenant.
STRATUS_DIR_TENANT_ENV = "EREGION_STRATUS_DIR_TENANT"
STRATUS_DIR_CLIENT_ID_ENV = "EREGION_STRATUS_DIR_CLIENT_ID"
STRATUS_DIR_CLIENT_SECRET_ENV = "EREGION_STRATUS_DIR_CLIENT_SECRET"
STRATUS_DIR_CERT_PATH_ENV = "EREGION_STRATUS_DIR_CLIENT_CERTIFICATE_PATH"
# The real (bench) tenant — the name Orodruin's contract uses (eregion_core/orodruin.py,
# GRAPH_DECLARED_ENV). It is the managed identity's tenant: the dedicated tenant must differ from
# it, and so must the native-app credential (the verifiable control, § 4).
REAL_TENANT_ENV = "EREGION_TENANT_ID"
# Orodruin's managed-identity client id, if any is in the environment (a system-assigned identity
# sets none; a developer run or a service principal may), AND R2b's dedicated Stratus identity
# (EREGION_STRATUS_CLIENT_ID): the directory credential must differ from EVERY one of them — never
# Orodruin's identity, never the control-plane identity, acting in the directory (§ 4).
_MI_CLIENT_SRC = ("ARM_CLIENT_ID", "AZURE_CLIENT_ID", STRATUS_CLIENT_ID_ENV)

# A tenant id is an Entra ID GUID. The directory-run guard requires one for the dedicated tenant AND
# for every inherited real-tenant value, and refuses anything else (fail closed): a non-GUID — a
# verified-domain name, a blank, a path — could otherwise slip past the non-equality check and let a
# directory write reach the real tenant.
_GUID = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def is_directory_technique(technique_id: str) -> bool:
    """A Stratus technique that acts in the Entra ID DIRECTORY (platform ``entra-id``), not the
    Azure resource control plane (``azure``). A directory technique runs cross-tenant, in the
    dedicated tenant (TEN2, #857); a control-plane one keeps R2b's subscription path."""
    return (technique_id or "").strip().lower().startswith("entra-id.")


def _real_tenants(environ: Mapping[str, str]) -> list[tuple[str, str]]:
    """Every inherited real-tenant value the dedicated tenant must differ from — not
    ``EREGION_TENANT_ID`` alone, but all the tenant sources (``_TENANT_SRC`` plus the contract's
    ``EREGION_TENANT_ID``): a stray ``ARM_TENANT_ID`` / ``AZURE_TENANT_ID`` pointing at the real
    tenant must refuse a directory run too. ``[(source_name, value), …]``, de-duplicated by value
    (case-insensitive), order of first appearance."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for name in (*_TENANT_SRC, REAL_TENANT_ENV):
        tenant = (environ.get(name) or "").strip()
        if tenant and tenant.lower() not in seen:
            out.append((name, tenant))
            seen.add(tenant.lower())
    return out


def assert_directory_tenant(environ: Mapping[str, str], technique_id: str) -> None:
    """The directory-run guard (TEN2, #857, docs/design/tenant-test-annuaire.md § 4) — the refusal
    that fires BEFORE any cloud call. Inert for a non-directory technique. For a directory
    technique it RAISES unless ``EREGION_STRATUS_DIR_TENANT`` is set, is a tenant GUID, AND differs
    from EVERY inherited real-tenant value (``EREGION_TENANT_ID`` and the other tenant sources):
    never write the real directory. It is the hardened mirror of R2b's subscription non-equality
    refusal. A GUID is required both sides (fail closed) so a non-GUID — a verified-domain name, a
    blank, a path — cannot slip a real-directory write past the comparison. A blank dedicated
    tenant, a non-GUID either side, no real tenant to prove against, or an equality all refuse."""
    if not is_directory_technique(technique_id):
        return
    dir_tenant = (environ.get(STRATUS_DIR_TENANT_ENV) or "").strip()
    if not dir_tenant:
        raise RuntimeError(
            f"a directory technique ({technique_id}) requires {STRATUS_DIR_TENANT_ENV} — the "
            "dedicated test tenant — set to a tenant other than the real one; it is unset, so the "
            "run refuses before any cloud call (TEN2: never write the real directory)")
    if not _GUID.fullmatch(dir_tenant):
        raise RuntimeError(
            f"a directory technique ({technique_id}): {STRATUS_DIR_TENANT_ENV} is not a tenant "
            f"GUID ({dir_tenant!r}) — refused before any cloud call (fail closed: only a GUID can "
            "be proven different from the real tenant, never a verified-domain name)")
    reals = _real_tenants(environ)
    if not reals:
        raise RuntimeError(
            f"a directory technique ({technique_id}) requires {REAL_TENANT_ENV} (the real tenant) "
            f"set, to prove {STRATUS_DIR_TENANT_ENV} differs from it — no tenant source is set, so "
            "the non-equality cannot be proven; the run refuses before any cloud call (fail closed)")
    for name, value in reals:
        if not _GUID.fullmatch(value):
            raise RuntimeError(
                f"a directory technique ({technique_id}): {name} is not a tenant GUID ({value!r}) "
                f"— the non-equality with {STRATUS_DIR_TENANT_ENV} cannot be proven; the run "
                "refuses before any cloud call (fail closed)")
        if dir_tenant.lower() == value.lower():
            raise RuntimeError(
                f"a directory technique ({technique_id}): {STRATUS_DIR_TENANT_ENV} equals the real "
                f"tenant ({name}) — a directory write there would reach the real directory. The run "
                "refuses before any cloud call (TEN2: the dedicated tenant must be another one)")


def stratus_dir_env(environ: Mapping[str, str], *, technique_id: str) -> dict[str, str]:
    """The auth overrides for a DIRECTORY (Entra ID) Stratus run, against the DEDICATED tenant and
    its native application (TEN2, #857, § 3). Empty for a non-directory technique — the control
    plane keeps its own path (``stratus_run_env`` / MSI1). For a directory technique it first runs
    the directory-run guard (``assert_directory_tenant`` — refuse before any cloud call), then
    hands the subprocess the native application's credential pointing at the dedicated tenant: its
    tenant, its client id, and a client SECRET or a CERTIFICATE path (delivered by Orodruin's
    process OUTSIDE the sandbox, § 3) — never Orodruin's managed identity (the IMDS is blocked from
    the sandbox), never the real tenant. An incomplete credential RAISES (fail closed). The
    verifiable control (§ 4): the tenant and client id of the credential differ from the managed
    identity's — the real tenant (the guard) and any configured Orodruin client id (below)."""
    if not is_directory_technique(technique_id):
        return {}
    assert_directory_tenant(environ, technique_id)   # refuse before any cloud call
    tenant = _first_set(environ, (STRATUS_DIR_TENANT_ENV,))
    client_id = _first_set(environ, (STRATUS_DIR_CLIENT_ID_ENV,))
    secret = _first_set(environ, (STRATUS_DIR_CLIENT_SECRET_ENV,))
    cert = _first_set(environ, (STRATUS_DIR_CERT_PATH_ENV,))
    if not client_id or not (secret or cert):
        raise RuntimeError(
            f"{STRATUS_DIR_TENANT_ENV} is set but the native application's credential is incomplete "
            f"({STRATUS_DIR_CLIENT_ID_ENV} and one of {STRATUS_DIR_CLIENT_SECRET_ENV} / "
            f"{STRATUS_DIR_CERT_PATH_ENV}) — refusing to fall back to the managed identity or the "
            "real tenant (fail closed)")
    if secret and cert:
        raise RuntimeError(
            f"both {STRATUS_DIR_CLIENT_SECRET_ENV} and {STRATUS_DIR_CERT_PATH_ENV} are set — give "
            "the native application EXACTLY ONE credential (a secret OR a certificate), never both "
            "(fail closed: an ambiguous credential is a configuration error)")
    # Differ from EVERY inherited client id (Orodruin's managed identity AND R2b's control-plane
    # identity) — compared across all of _MI_CLIENT_SRC, not just the first set: a system-assigned
    # identity sets no ARM_/AZURE_CLIENT_ID, but EREGION_STRATUS_CLIENT_ID may still be present.
    for name in _MI_CLIENT_SRC:
        other = (environ.get(name) or "").strip()
        if other and client_id.lower() == other.lower():
            raise RuntimeError(
                f"the directory credential's client id equals an inherited identity's ({name}) — "
                "a directory technique must act as its dedicated native application, never "
                "Orodruin's managed identity nor the control-plane identity (TEN2: the credential "
                "must differ from the managed identity, § 4)")
    env = {
        "ARM_TENANT_ID": tenant, "AZURE_TENANT_ID": tenant,
        "ARM_CLIENT_ID": client_id, "AZURE_CLIENT_ID": client_id,
    }
    if secret:
        env["ARM_CLIENT_SECRET"] = secret
        env["AZURE_CLIENT_SECRET"] = secret
    if cert:
        # TEN2b: a PKCS#12 bundle (.pfx, no password, `openssl pkcs12 -export -legacy`). The SAME path
        # feeds hashicorp/azuread, which the directory techniques' Terraform warmup runs with no
        # provider block (ARM_CLIENT_CERTIFICATE_PATH: PKCS#12 only, never PEM — azuread 2.53.1 docs),
        # and the Go SDK (AZURE_CLIENT_CERTIFICATE_PATH: PEM or PKCS#12, but not a PKCS#12 whose MAC is
        # SHA-256, OpenSSL 3's default without -legacy — azidentity's ParseCertificates).
        env["ARM_CLIENT_CERTIFICATE_PATH"] = cert
        env["AZURE_CLIENT_CERTIFICATE_PATH"] = cert
    return env
