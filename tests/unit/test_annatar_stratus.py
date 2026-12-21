"""R2 — the Stratus Red Team adapter: a technique id is resolved against a CLOSED allow-list
(the catalog's ``engine: stratus`` entries), the pinned binary is checked at run time, the
warmup → detonate → revert → cleanup cycle runs from an armed Orodruin with every phase
journaled, and a read-only Graph probe verifies the initial state before and after. Anything the
adapter cannot run faithfully is refused (fail closed). No Azure, no LLM, no subprocess reaches a
real binary — a FAKE Stratus (an injected runner) and dry_run throughout.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from annatar.engines.stratus import (
    BINARY_LABEL,
    PHASES,
    STRATUS_DIR,
    GraphProbe,
    StratusError,
    airgap_env,
    allowed_techniques,
    assert_directory_tenant,
    azure_provider_env,
    describe,
    is_directory_technique,
    pinned_digests,
    resolve,
    stratus_dir_env,
    stratus_run_env,
    verify_binary,
)
from annatar.executors.stratus_assertion import EXCHANGE_AUDIENCE, fetch_assertion
from annatar.executors.stratus_detonator import ipc_detonate, serve
from annatar.executors.stratus_host import StagedLayout, StratusExecutor, staged_layout
from annatar.runner.engine import Engine
from annatar.runner.parser import KNOWN_ENGINES, Scenario, ScenarioParser
from eregion_core.orodruin import CapReached, Passive, Session

TID = "azure.execution.vm-run-command"
FIC = "azure.persistence.backdoor-managed-identity-fic"   # planned since FIC1 (#2084): refused
BASTION = "azure.persistence.create-bastion-shareable-link"   # a ready control-plane technique
ENTRA_SP = "entra-id.persistence.backdoor-application-sp"  # RID2, the directory identity card
DEDICATED_SUB = "33333333-3333-3333-3333-333333333333"   # the dedicated Stratus subscription
# STS1 (#1993): the run's target is the dedicated subscription itself, the one the subprocess acts in.
SUB_SCOPE = f"/subscriptions/{DEDICATED_SUB}"
ORODRUIN_SUB = "44444444-4444-4444-4444-444444444444"     # AZURE_SUBSCRIPTION_ID: protected, never read


# ── A temp pinned binary, to exercise the guards deterministically ────────────────────

def _fake_binary(tmp_path: Path, content: bytes = b"fake-stratus-binary\n") -> tuple[Path, str]:
    d = tmp_path / "bin"
    d.mkdir(exist_ok=True)
    path = d / "stratus"
    path.write_bytes(content)
    return path, hashlib.sha256(content).hexdigest()


def _stratus_dir(tmp_path: Path, digest: str) -> Path:
    d = tmp_path / "pin"
    d.mkdir(exist_ok=True)
    (d / "PIN").write_text(f"#   {digest}  {BINARY_LABEL}\n", encoding="utf-8")
    return d


def _catalog(engine_ref: str = TID, **over) -> dict:
    entry = {"ttp": "T1651", "tactic": "execution", "status": "implemented",
             "name": "Run Command", "engine": "stratus", "engine_ref": engine_ref}
    entry.update(over)
    return {entry["ttp"]: entry}


def _session(tmp_path: Path, max_injections: int = 20, *, for_stratus: bool = True,
             for_directory: bool = False, guarantees=None) -> Session:
    # for_stratus=True: a Stratus run's session (armed on the Stratus guarantees) — the executor
    # refuses a phase without it (#1003). A test of that refusal passes for_stratus=False. TEN2: a
    # directory run is armed for_directory (the sandbox guarantee alone). The guarantees mirror what
    # arm() would set, so the executor's sandbox net (stratus_host.py) is exercised faithfully.
    if guarantees is None:
        guarantees = (frozenset(("stratus", "sandbox")) if for_stratus
                      else frozenset(("sandbox",)) if for_directory else frozenset())
    return Session(run_id="r1", injector="annatar", max_injections=max_injections,
                   path=tmp_path / "audit.jsonl", offhost=lambda *a, **k: None,
                   for_stratus=for_stratus, for_directory=for_directory, guarantees=guarantees)


def _journal(session: Session) -> list[dict]:
    return [json.loads(x) for x in session.path.read_text().splitlines() if x.strip()]


def _ok_run(record: list | None = None):
    def run(argv, **kw):
        if record is not None:
            record.append(SimpleNamespace(argv=argv, env=kw.get("env")))
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")
    return run


# STG1 (#1980): a phase runs only through the detonator. The tests stand it in by a LOOPBACK — the
# executor's own run_subprocess, which drives the fake binary — the default of the executor helpers.
_LOOPBACK = object()


def _with_detonator(ex, detonate):
    if detonate is _LOOPBACK:
        ex._detonate = ex.run_subprocess
    return ex


# ── The closed allow-list is the catalog (fail closed on the rest) ────────────────────

def test_allowed_techniques_is_the_catalog_closed_list():
    allowed = allowed_techniques()
    assert TID in allowed and BASTION in allowed
    # FIC1 (#2084): the managed-identity technique is planned — on the catalog, off the list
    assert FIC not in allowed
    # RID2 adds the directory identity card (entra-id.*) alongside the control-plane (azure.*)
    assert ENTRA_SP in allowed
    assert all(a.startswith(("azure.", "entra-id.")) for a in allowed)


def test_resolve_refuses_a_technique_off_the_allowlist(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    with pytest.raises(StratusError, match="closed allow-list"):
        resolve("azure.execution.not-in-catalog", binary_path=binary,
                stratus_dir=_stratus_dir(tmp_path, digest), catalog=_catalog())


@pytest.mark.parametrize("bad", [
    "aws.execution.vm-run-command",          # not azure/entra-id
    "gcp.persistence.x",                      # not azure/entra-id
    "kubernetes.persistence.x",               # not azure/entra-id (RID2 adds entra-id only)
    "azure.execution.vm-run-command/extra",   # a path separator
    "azure.Execution.vm-run-command",         # upper case
    "azure.execution.--help",                 # an option-looking segment
    "azure.execution.vm run command",         # a space
    "entra-id.persistence.x/extra",           # a path separator (entra-id too)
    "",                                        # empty
])
def test_resolve_refuses_a_malformed_id(tmp_path, bad):
    binary, digest = _fake_binary(tmp_path)
    with pytest.raises(StratusError):
        resolve(bad, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog(engine_ref=bad))


def test_resolve_accepts_an_entra_id_technique(tmp_path):
    """RID2: the adapter also runs Entra ID directory techniques (entra-id.<tactic>.<name>), held
    to the catalog's closed allow-list exactly like the azure ones."""
    binary, digest = _fake_binary(tmp_path)
    tid = "entra-id.persistence.backdoor-application-sp"
    r = resolve(tid, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog(engine_ref=tid))
    assert r.technique_id == tid
    assert [p.name for p in r.phases] == list(PHASES)


def test_a_directory_technique_carries_no_graph_probe(tmp_path):
    """TEN2 (§ 4a): a directory technique runs in the dedicated throwaway tenant, where Orodruin
    reads nothing — so resolve/describe return no Graph probe even when the catalog declares one
    ("non vérifié : tenant dédié, Orodruin n'y lit rien"). A control-plane one keeps its probe."""
    binary, digest = _fake_binary(tmp_path)
    cat = _catalog(engine_ref=ENTRA_SP, graph_probe={"name": "absent",
                                                     "read": "/v1.0/applications?$select=id"})
    r = resolve(ENTRA_SP, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=cat)
    assert r.graph_probe is None
    assert describe(ENTRA_SP, catalog=cat)["graph_probe"] is None
    # the same catalog shape on a control-plane id keeps the probe (the difference is the platform).
    cat_cp = _catalog(graph_probe={"name": "absent", "read": "/v1.0/applications?$select=id"})
    r_cp = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                   catalog=cat_cp)
    assert r_cp.graph_probe is not None


# ── The pinned binary is checked at run time (SEC5) ───────────────────────────────────

def test_verify_binary_accepts_the_pinned_bytes(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    assert verify_binary(binary, _stratus_dir(tmp_path, digest)) == digest


def test_verify_binary_refuses_a_changed_binary(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    binary.write_bytes(b"tampered\n")   # the bytes on disk are no longer the pinned ones
    with pytest.raises(StratusError, match="does not match its sha256"):
        verify_binary(binary, _stratus_dir(tmp_path, digest))


def test_verify_binary_refuses_when_pin_has_no_binary(tmp_path):
    binary, _ = _fake_binary(tmp_path)
    d = tmp_path / "stratus"
    d.mkdir()
    (d / "PIN").write_text("# a PIN with no binary line\n", encoding="utf-8")
    with pytest.raises(StratusError, match="no sha256"):
        verify_binary(binary, d)


def test_verify_binary_refuses_a_missing_binary(tmp_path):
    digest = hashlib.sha256(b"x").hexdigest()
    with pytest.raises(StratusError, match="cannot be read"):
        verify_binary(tmp_path / "absent", _stratus_dir(tmp_path, digest))


def test_repo_pin_records_the_stratus_binary():
    """The committed PIN carries the digest of the binary we BUILD from the pinned submodule
    (R2BW; v2.39.0 with no patch and go1.27.5 since SPN1) — the one the adapter re-checks before
    every phase."""
    digests = pinned_digests(STRATUS_DIR)
    assert digests.get(BINARY_LABEL) == \
        "ad5b7052dd38eeca8dee031e1cb6a1632864e78327fd2e4304f0c16522f6cd81"


# ── A resolved technique carries its phases, verified binary and probe ────────────────

def test_resolve_builds_the_four_phases(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    r = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog())
    assert [p.name for p in r.phases] == ["warmup", "detonate", "revert", "cleanup"]
    for p in r.phases:
        assert p.argv == [str(binary), p.name, TID]   # the exact process argv: binary phase id
    assert r.binary_digest == digest
    assert r.ttp == "T1651" and r.tactic == "execution"
    assert r.graph_probe is None


def test_graph_probe_defaults_to_expect_absent(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    cat = _catalog(engine_ref=FIC, graph_probe={   # no expect_absent → defaults to True
        "name": "fic-absent", "read": "/v1.0/applications?$select=id"})
    r = resolve(FIC, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest), catalog=cat)
    assert r.graph_probe.expect_absent is True


def test_resolve_parses_a_read_only_graph_probe(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    cat = _catalog(engine_ref=FIC, graph_probe={
        "name": "fic-absent", "read": "/v1.0/applications?$select=id", "expect_absent": True})
    r = resolve(FIC, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest), catalog=cat)
    assert r.graph_probe.request() == ("GET", "/v1.0/applications?$select=id")


def test_describe_needs_no_binary(tmp_path):
    info = describe(TID, catalog=_catalog())
    assert info["technique_id"] == TID and info["phases"] == list(PHASES)


def test_describe_fails_closed_off_the_allowlist():
    with pytest.raises(StratusError, match="closed allow-list"):
        describe("azure.execution.nope", catalog=_catalog())


# ── The Graph probe can only read ─────────────────────────────────────────────────────

@pytest.mark.parametrize("bad", [
    "https://graph.microsoft.com/v1.0/applications",   # a scheme/host
    "/beta/applications",                               # not v1.0
    "/v1.0/applications\n/users",                       # a newline
    "/v1.0/app lications",                              # a space
    "/v1.0/<script>",                                   # angle brackets
])
def test_graph_probe_rejects_a_non_read_path(bad):
    with pytest.raises(StratusError, match="can only read"):
        GraphProbe(name="p", read=bad).request()


def test_graph_probe_holds_on_absence_and_presence():
    probe = GraphProbe(name="p", read="/v1.0/applications", expect_absent=True)
    assert probe.holds({"value": []}) is True        # absent as expected
    assert probe.holds({"value": [{"id": "x"}]}) is False  # present: not clean
    present = GraphProbe(name="p", read="/v1.0/applications", expect_absent=False)
    assert present.holds({"value": [{"id": "x"}]}) is True


# ── The offline environment (Orodruin has no Internet) ────────────────────────────────

def test_airgap_env_points_terraform_offline(tmp_path):
    env = airgap_env(tmp_path / "home", terraform_binary=tmp_path / "tf",
                     terraformrc=tmp_path / "rc")
    assert env["HOME"] == str(tmp_path / "home")
    assert env["STRATUS_TERRAFORM_BINARY_PATH"] == str(tmp_path / "tf")
    assert env["TF_CLI_CONFIG_FILE"] == str(tmp_path / "rc")
    assert "TF_PLUGIN_CACHE_DIR" not in env   # Stratus keeps its default, writable plugin cache


def test_staged_layout_reads_the_environment():
    layout = staged_layout(env={"EREGION_STRATUS_BINARY": "/x/stratus"})
    assert layout.binary == "/x/stratus"
    assert layout.home and layout.plugin_cache and layout.terraformrc   # defaults for the rest


# ── The azurerm provider authenticates the warmup by the host's managed identity (MSI1) ──

def test_azure_provider_env_uses_msi_when_only_a_managed_identity():
    """On an armed Orodruin there is no service-principal secret — only the host's managed
    identity — so the provider is told to use it: ARM_USE_MSI with the subscription and tenant."""
    env = azure_provider_env({"AZURE_SUBSCRIPTION_ID": "sub-123",
                              "EREGION_TENANT_ID": "tenant-abc"})
    assert env == {"ARM_USE_MSI": "true", "ARM_SUBSCRIPTION_ID": "sub-123",
                   "ARM_TENANT_ID": "tenant-abc"}


def test_azure_provider_env_leaves_service_principal_auth_untouched():
    """A developer run carries a service-principal secret — MSI is NOT forced over it (returns
    nothing, so the provider keeps authenticating by the secret)."""
    base = {"AZURE_SUBSCRIPTION_ID": "sub-123", "EREGION_TENANT_ID": "tenant-abc"}
    assert azure_provider_env({**base, "ARM_CLIENT_SECRET": "x"}) == {}
    assert azure_provider_env({**base, "AZURE_CLIENT_SECRET": "x"}) == {}


def test_azure_provider_env_sets_nothing_without_both_subscription_and_tenant():
    """A half-configured provider fails less clearly than the unchanged one — so with the
    subscription or the tenant missing, nothing is set."""
    assert azure_provider_env({"AZURE_SUBSCRIPTION_ID": "sub-123"}) == {}   # no tenant
    assert azure_provider_env({"EREGION_TENANT_ID": "tenant-abc"}) == {}    # no subscription
    assert azure_provider_env({}) == {}


def test_azure_provider_env_prefers_the_explicit_arm_names():
    """ARM_* names win over Eregion's own when both are present (an operator override)."""
    env = azure_provider_env({"ARM_SUBSCRIPTION_ID": "arm-sub", "AZURE_SUBSCRIPTION_ID": "az-sub",
                              "ARM_TENANT_ID": "arm-tenant", "EREGION_TENANT_ID": "er-tenant"})
    assert env["ARM_SUBSCRIPTION_ID"] == "arm-sub" and env["ARM_TENANT_ID"] == "arm-tenant"


def test_azure_provider_env_accepts_the_azure_tenant_name():
    """A control-plane technique with no Graph probe may leave EREGION_TENANT_ID unset, so the
    tenant is taken from AZURE_TENANT_ID too (else the warmup would no-op silently)."""
    env = azure_provider_env({"AZURE_SUBSCRIPTION_ID": "sub-123", "AZURE_TENANT_ID": "tenant-abc"})
    assert env == {"ARM_USE_MSI": "true", "ARM_SUBSCRIPTION_ID": "sub-123",
                   "ARM_TENANT_ID": "tenant-abc"}


def test_azure_provider_env_ignores_blank_values():
    """Whitespace is not a value (as graph_declared strips the tenant): a blank tenant is treated
    as absent, and a blank credential does not block MSI (orodruin.env warns empty vars mask the
    identity)."""
    assert azure_provider_env({"AZURE_SUBSCRIPTION_ID": "sub-123",
                               "EREGION_TENANT_ID": "   "}) == {}            # blank tenant → absent
    env = azure_provider_env({"AZURE_SUBSCRIPTION_ID": "sub-123", "EREGION_TENANT_ID": "tenant-abc",
                              "AZURE_CLIENT_SECRET": ""})                    # blank secret ignored
    assert env["ARM_USE_MSI"] == "true"


def test_azure_provider_env_leaves_every_service_principal_form_untouched():
    """A service principal authenticates by a secret, a certificate or a federated/OIDC token — each
    carries a client id the managed identity lacks; any of them means a credential is configured, so
    MSI is not forced over it."""
    base = {"AZURE_SUBSCRIPTION_ID": "sub-123", "EREGION_TENANT_ID": "tenant-abc"}
    for marker in ("ARM_CLIENT_ID", "AZURE_CLIENT_ID", "ARM_CLIENT_CERTIFICATE_PATH",
                   "AZURE_CLIENT_CERTIFICATE_PATH", "ARM_USE_OIDC", "AZURE_FEDERATED_TOKEN_FILE"):
        assert azure_provider_env({**base, marker: "x"}) == {}, marker


# ── R2c pièce 4: the dedicated Stratus identity, by the federated exchange ─────────────

def test_stratus_run_env_is_empty_without_the_dedicated_subscription():
    # a developer run: no dedicated identity — the run keeps MSI1 / its own credentials.
    assert stratus_run_env({"AZURE_SUBSCRIPTION_ID": "bench-sub"}) == {}


def test_stratus_run_env_authenticates_as_stratus_by_the_federated_exchange():
    env = stratus_run_env({"EREGION_STRATUS_SUBSCRIPTION": "ded-sub",
                           "EREGION_STRATUS_CLIENT_ID": "stratus-app",
                           "EREGION_STRATUS_ASSERTION_FILE": "/run/assertion",
                           "EREGION_TENANT_ID": "tenant-abc",
                           "AZURE_SUBSCRIPTION_ID": "bench-sub"})   # the bench sub is NOT used
    assert env["ARM_USE_OIDC"] == "true"
    assert env["ARM_CLIENT_ID"] == "stratus-app" and env["AZURE_CLIENT_ID"] == "stratus-app"
    assert env["ARM_SUBSCRIPTION_ID"] == "ded-sub" and env["AZURE_SUBSCRIPTION_ID"] == "ded-sub"
    assert env["ARM_OIDC_TOKEN_FILE_PATH"] == "/run/assertion"
    assert env["AZURE_FEDERATED_TOKEN_FILE"] == "/run/assertion"
    assert env["ARM_TENANT_ID"] == "tenant-abc"


def test_stratus_run_env_refuses_an_incomplete_federated_identity():
    # the dedicated subscription is set but the federated identity is incomplete: refuse rather than
    # fall back to the managed identity or the bench subscription (the v1 blocker, fail closed).
    full = {"EREGION_STRATUS_SUBSCRIPTION": "ded-sub", "EREGION_STRATUS_CLIENT_ID": "stratus-app",
            "EREGION_STRATUS_ASSERTION_FILE": "/run/assertion", "EREGION_TENANT_ID": "tenant-abc"}
    for missing in ("EREGION_STRATUS_CLIENT_ID", "EREGION_STRATUS_ASSERTION_FILE", "EREGION_TENANT_ID"):
        env = {k: v for k, v in full.items() if k != missing}
        with pytest.raises(RuntimeError, match="federated identity is incomplete"):
            stratus_run_env(env)


def test_stratus_run_env_ignores_a_blank_dedicated_subscription():
    assert stratus_run_env({"EREGION_STRATUS_SUBSCRIPTION": "   "}) == {}


def test_the_assertion_is_fetched_for_the_exchange_audience():
    """R2c pièce 4B: the host fetches Orodruin's managed-identity token for the exchange audience
    (api://AzureADTokenExchange) — the federated assertion the sandbox run exchanges for a Stratus
    token. The scope is that audience's /.default."""
    asked: list[str] = []
    token = fetch_assertion(get_token=lambda scope: asked.append(scope) or "the-jwt")
    assert token == "the-jwt"
    assert asked == [f"{EXCHANGE_AUDIENCE}/.default"]
    assert EXCHANGE_AUDIENCE == "api://AzureADTokenExchange"


def test_an_empty_assertion_fails_closed():
    """An empty (or whitespace) managed-identity token is a failure, never a value — the Stratus
    run must not start without a real assertion."""
    import pytest
    with pytest.raises(RuntimeError, match="assertion"):
        fetch_assertion(get_token=lambda scope: "   ")


def test_the_executor_env_uses_the_federated_identity_over_msi(tmp_path, monkeypatch):
    # when the dedicated identity is configured, _env authenticates as Stratus, not by MSI.
    for k, v in {"EREGION_STRATUS_SUBSCRIPTION": "ded-sub",
                 "EREGION_STRATUS_CLIENT_ID": "stratus-app",
                 "EREGION_STRATUS_ASSERTION_FILE": "/run/assertion",
                 "EREGION_TENANT_ID": "tenant-abc", "AZURE_SUBSCRIPTION_ID": "bench-sub"}.items():
        monkeypatch.setenv(k, v)
    env = _executor(tmp_path, dry_run=True)._env()
    assert env["ARM_USE_OIDC"] == "true" and "ARM_USE_MSI" not in env
    assert env["ARM_SUBSCRIPTION_ID"] == "ded-sub"


# ── TEN2 (#857): a DIRECTORY technique runs in the dedicated, throwaway tenant ─────────

# Tenant ids are GUIDs (the guard requires one both sides, fail closed): a dedicated one and the
# real one, different. Client ids need not be GUIDs (only the comparison matters).
DEDICATED_TENANT = "d0d0d0d0-d0d0-d0d0-d0d0-d0d0d0d0d0d0"
REAL_TENANT = "efefefef-efef-efef-efef-efefefefefef"

# A complete directory environment: the dedicated tenant, its native app + a secret, the real
# tenant to prove non-equality against (docs/design/tenant-test-annuaire.md § 3, § 4).
DIR_ENV = {
    "EREGION_STRATUS_DIR_TENANT": DEDICATED_TENANT,
    "EREGION_STRATUS_DIR_CLIENT_ID": "native-app",
    "EREGION_STRATUS_DIR_CLIENT_SECRET": "a-secret",
    "EREGION_TENANT_ID": REAL_TENANT,
}


def test_is_directory_technique_distinguishes_entra_from_control_plane():
    assert is_directory_technique(ENTRA_SP) is True
    assert is_directory_technique("entra-id.persistence.x") is True
    assert is_directory_technique(TID) is False               # azure.* control plane
    assert is_directory_technique(FIC) is False
    assert is_directory_technique("") is False


def test_assert_directory_tenant_is_inert_for_a_control_plane_technique():
    # a control-plane technique needs no directory tenant — the guard says nothing (even with a
    # non-GUID tenant, which a directory run would refuse).
    assert_directory_tenant({}, TID)
    assert_directory_tenant({"EREGION_TENANT_ID": "real"}, FIC)


def test_assert_directory_tenant_requires_the_dedicated_tenant():
    # unset or blank EREGION_STRATUS_DIR_TENANT: refuse before any cloud call. The message is the
    # "unset" one (distinct from the "not a GUID" branch — a blank must not fall through to it).
    with pytest.raises(RuntimeError, match="the dedicated test tenant"):
        assert_directory_tenant({"EREGION_TENANT_ID": REAL_TENANT}, ENTRA_SP)
    with pytest.raises(RuntimeError, match="the dedicated test tenant"):
        assert_directory_tenant(
            {"EREGION_STRATUS_DIR_TENANT": "   ", "EREGION_TENANT_ID": REAL_TENANT}, ENTRA_SP)


def test_assert_directory_tenant_requires_a_guid_dedicated_tenant():
    # a non-GUID dedicated tenant (a verified-domain name, a path) is refused, fail closed: only a
    # GUID can be proven different from the real tenant.
    with pytest.raises(RuntimeError, match="not a tenant"):
        assert_directory_tenant(
            {"EREGION_STRATUS_DIR_TENANT": "dedicated.onmicrosoft.com",
             "EREGION_TENANT_ID": REAL_TENANT}, ENTRA_SP)


def test_assert_directory_tenant_requires_guid_real_tenants():
    # an inherited real-tenant value that is not a GUID means the non-equality cannot be proven:
    # fail closed, rather than compare a GUID to a domain and wave it through.
    with pytest.raises(RuntimeError, match="not a tenant"):
        assert_directory_tenant(
            {"EREGION_STRATUS_DIR_TENANT": DEDICATED_TENANT,
             "EREGION_TENANT_ID": "real.onmicrosoft.com"}, ENTRA_SP)


def test_assert_directory_tenant_refuses_the_real_tenant():
    # the dedicated tenant equal to the real one would reach the real directory: refuse (mirror of
    # R2b's subscription non-equality). Case-insensitive.
    with pytest.raises(RuntimeError, match="equals the real tenant"):
        assert_directory_tenant(
            {"EREGION_STRATUS_DIR_TENANT": REAL_TENANT, "EREGION_TENANT_ID": REAL_TENANT},
            ENTRA_SP)
    with pytest.raises(RuntimeError, match="equals the real tenant"):
        assert_directory_tenant(
            {"EREGION_STRATUS_DIR_TENANT": REAL_TENANT.upper(), "EREGION_TENANT_ID": REAL_TENANT},
            ENTRA_SP)


def test_assert_directory_tenant_refuses_a_real_tenant_from_any_source():
    # not EREGION_TENANT_ID alone: a stray ARM_TENANT_ID / AZURE_TENANT_ID pointing at the
    # dedicated tenant's value refuses too (compared against every tenant source).
    for src in ("ARM_TENANT_ID", "AZURE_TENANT_ID"):
        with pytest.raises(RuntimeError, match="equals the real tenant"):
            assert_directory_tenant(
                {"EREGION_STRATUS_DIR_TENANT": DEDICATED_TENANT,
                 "EREGION_TENANT_ID": REAL_TENANT, src: DEDICATED_TENANT}, ENTRA_SP)


def test_assert_directory_tenant_requires_the_real_tenant_to_prove_non_equality():
    # without any tenant source the non-equality cannot be proven: fail closed.
    with pytest.raises(RuntimeError, match="EREGION_TENANT_ID"):
        assert_directory_tenant({"EREGION_STRATUS_DIR_TENANT": DEDICATED_TENANT}, ENTRA_SP)


def test_stratus_dir_env_is_empty_for_a_control_plane_technique():
    # a control-plane technique keeps R2b's path; the directory env sets nothing (even with the
    # directory vars present).
    assert stratus_dir_env(DIR_ENV, technique_id=TID) == {}


def test_stratus_dir_env_targets_the_dedicated_tenant_and_native_app():
    env = stratus_dir_env(DIR_ENV, technique_id=ENTRA_SP)
    assert env["AZURE_TENANT_ID"] == DEDICATED_TENANT
    assert env["ARM_TENANT_ID"] == DEDICATED_TENANT
    assert env["AZURE_CLIENT_ID"] == "native-app" and env["ARM_CLIENT_ID"] == "native-app"
    assert env["AZURE_CLIENT_SECRET"] == "a-secret" and env["ARM_CLIENT_SECRET"] == "a-secret"
    # never the managed-identity exchange (MSI/OIDC), never a subscription of the bench: the native
    # app authenticates by its own credential, in another tenant.
    assert "ARM_USE_OIDC" not in env and "ARM_USE_MSI" not in env
    assert "AZURE_SUBSCRIPTION_ID" not in env and "ARM_SUBSCRIPTION_ID" not in env
    # the verifiable control (§ 4): the credential's tenant differs from the real (MI) tenant.
    assert env["AZURE_TENANT_ID"].lower() != DIR_ENV["EREGION_TENANT_ID"].lower()


def test_stratus_dir_env_accepts_a_certificate_instead_of_a_secret():
    env = stratus_dir_env(
        {**{k: v for k, v in DIR_ENV.items() if k != "EREGION_STRATUS_DIR_CLIENT_SECRET"},
         "EREGION_STRATUS_DIR_CLIENT_CERTIFICATE_PATH": "/run/cert.pfx"},
        technique_id=ENTRA_SP)
    assert env["AZURE_CLIENT_CERTIFICATE_PATH"] == "/run/cert.pfx"
    assert env["ARM_CLIENT_CERTIFICATE_PATH"] == "/run/cert.pfx"
    assert "AZURE_CLIENT_SECRET" not in env


@pytest.mark.parametrize("missing", ["EREGION_STRATUS_DIR_CLIENT_ID",
                                     "EREGION_STRATUS_DIR_CLIENT_SECRET"])
def test_stratus_dir_env_refuses_an_incomplete_native_credential(missing):
    # the client id AND one of secret/certificate are required; otherwise refuse rather than fall
    # back to the managed identity or the real tenant (fail closed).
    env = {k: v for k, v in DIR_ENV.items() if k != missing}
    with pytest.raises(RuntimeError, match="incomplete"):
        stratus_dir_env(env, technique_id=ENTRA_SP)


def test_stratus_dir_env_refuses_the_real_tenant_before_building_a_credential():
    with pytest.raises(RuntimeError, match="equals the real tenant"):
        stratus_dir_env({**DIR_ENV, "EREGION_STRATUS_DIR_TENANT": REAL_TENANT},
                        technique_id=ENTRA_SP)


def test_stratus_dir_env_refuses_a_credential_that_is_orodruins_managed_identity():
    # the directory app's client id equal to Orodruin's managed-identity client id: refuse — a
    # directory technique must never act as Orodruin's identity (§ 4).
    env = {**DIR_ENV, "AZURE_CLIENT_ID": "native-app"}
    with pytest.raises(RuntimeError, match="inherited identity"):
        stratus_dir_env(env, technique_id=ENTRA_SP)


def test_stratus_dir_env_refuses_a_credential_that_is_the_control_plane_identity():
    # the directory app's client id equal to R2b's control-plane identity (EREGION_STRATUS_CLIENT_ID)
    # is refused too — never act as the control-plane identity in the directory (§ 4). A
    # system-assigned host sets no ARM_/AZURE_CLIENT_ID, so this source matters.
    env = {**DIR_ENV, "EREGION_STRATUS_CLIENT_ID": "native-app"}
    with pytest.raises(RuntimeError, match="inherited identity"):
        stratus_dir_env(env, technique_id=ENTRA_SP)


def _dir_executor(tmp_path, *, dry_run=False, run=None, session=None, record=None,
                  detonate=_LOOPBACK):
    """An executor resolved on a DIRECTORY technique (entra-id.*), for the TEN2 cross-tenant path.
    Its phases go to a loopback detonator by default (``_LOOPBACK``, STG1); ``detonate=None`` is
    the plain run without one."""
    binary, digest = _fake_binary(tmp_path)
    r = resolve(ENTRA_SP, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog(engine_ref=ENTRA_SP, ttp="T1098.001",
                                 graph_probe={"name": "absent",
                                              "read": "/v1.0/applications?$select=id"}))
    layout = StagedLayout(binary=str(binary), home=str(_staged_home(tmp_path)),
                          plugin_cache=str(tmp_path / "mirror"),
                          terraformrc=str(tmp_path / "terraformrc"))
    ex = StratusExecutor(r, session if session is not None else _session(tmp_path),
                         target="the directory", dry_run=dry_run,
                         run=run or _ok_run(record), layout=layout)
    return _with_detonator(ex, detonate)


def test_the_executor_env_uses_the_dedicated_tenant_for_a_directory_technique(tmp_path, monkeypatch):
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "bench-sub")   # the bench sub is NOT carried here
    env = _dir_executor(tmp_path, dry_run=True)._env()
    assert env["AZURE_TENANT_ID"] == DEDICATED_TENANT
    assert env["AZURE_CLIENT_SECRET"] == "a-secret"
    assert "ARM_USE_MSI" not in env and "ARM_USE_OIDC" not in env
    # TEN2 (§ 3): the inherited env is CLEANED for a directory run — the bench subscription, the
    # real tenant and R2b's control-plane identity never reach the cross-tenant subprocess.
    assert "AZURE_SUBSCRIPTION_ID" not in env and "ARM_SUBSCRIPTION_ID" not in env
    assert "EREGION_TENANT_ID" not in env


def test_the_executor_env_strips_the_r2b_federation_for_a_directory_technique(tmp_path, monkeypatch):
    # a run following an R2b control-plane one must not leak its federated assertion / subscription:
    # the directory subprocess carries none of them (ne tire ni ne monte l'assertion de la MI).
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    for leaked in ("AZURE_FEDERATED_TOKEN_FILE", "ARM_OIDC_TOKEN_FILE_PATH", "ARM_USE_MSI",
                   "EREGION_STRATUS_SUBSCRIPTION", "EREGION_STRATUS_CLIENT_ID",
                   "EREGION_STRATUS_ASSERTION_FILE"):
        monkeypatch.setenv(leaked, "/leaked-or-id")
    env = _dir_executor(tmp_path, dry_run=True)._env()
    for leaked in ("AZURE_FEDERATED_TOKEN_FILE", "ARM_OIDC_TOKEN_FILE_PATH", "ARM_USE_MSI",
                   "EREGION_STRATUS_SUBSCRIPTION", "EREGION_STRATUS_CLIENT_ID",
                   "EREGION_STRATUS_ASSERTION_FILE"):
        assert leaked not in env, leaked


def test_the_executor_env_mounts_the_dedicated_certificate_for_a_directory_technique(tmp_path, monkeypatch):
    # a certificate (not a secret): the only credential the subprocess carries, via stratus_dir_env.
    for k, v in DIR_ENV.items():
        if k != "EREGION_STRATUS_DIR_CLIENT_SECRET":
            monkeypatch.setenv(k, v)
    monkeypatch.setenv("EREGION_STRATUS_DIR_CLIENT_CERTIFICATE_PATH", "/run/dir-cert.pfx")
    env = _dir_executor(tmp_path, dry_run=True)._env()
    assert env["AZURE_CLIENT_CERTIFICATE_PATH"] == "/run/dir-cert.pfx"
    assert env["ARM_CLIENT_CERTIFICATE_PATH"] == "/run/dir-cert.pfx"
    assert "AZURE_CLIENT_SECRET" not in env


def test_the_directory_run_refuses_on_the_bridge_without_the_dedicated_tenant(tmp_path, monkeypatch):
    # the bridge-side guard (run_phase) refuses before journaling, before any cloud call.
    monkeypatch.setenv("EREGION_TENANT_ID", REAL_TENANT)
    monkeypatch.delenv("EREGION_STRATUS_DIR_TENANT", raising=False)
    ex = _dir_executor(tmp_path)
    with pytest.raises(RuntimeError, match="EREGION_STRATUS_DIR_TENANT"):
        ex.warmup()
    assert ex._session.calls == 0   # nothing journaled, nothing counted against the cap
    ex.close()


def test_the_directory_run_refuses_on_the_bridge_when_the_tenant_is_the_real_one(tmp_path, monkeypatch):
    monkeypatch.setenv("EREGION_TENANT_ID", REAL_TENANT)
    monkeypatch.setenv("EREGION_STRATUS_DIR_TENANT", REAL_TENANT)
    ex = _dir_executor(tmp_path)
    with pytest.raises(RuntimeError, match="equals the real tenant"):
        ex.warmup()
    ex.close()


def test_the_directory_guard_holds_even_in_dry_run(tmp_path, monkeypatch):
    # TEN2: the directory guard fires even on a dry run (a misconfigured dedicated tenant is a
    # configuration error worth surfacing) — before the dry-run short-circuit.
    monkeypatch.setenv("EREGION_TENANT_ID", REAL_TENANT)
    monkeypatch.setenv("EREGION_STRATUS_DIR_TENANT", REAL_TENANT)
    ex = _dir_executor(tmp_path, dry_run=True)
    with pytest.raises(RuntimeError, match="equals the real tenant"):
        ex.warmup()
    ex.close()


# ── TEN2 round-2 A: the directory phase net reads the SANDBOX guarantee, not a flag ────

def test_the_directory_executor_refuses_a_session_without_the_sandbox_guarantee(tmp_path, monkeypatch):
    # a directory phase runs only from a contract armed on the sandbox (IMDS blocked). A base
    # session (no guarantees), even for_stratus=False, is refused on the bridge — fail closed.
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    ex = _dir_executor(tmp_path, session=_session(tmp_path, for_stratus=False))  # no sandbox
    with pytest.raises(Passive, match="sandbox guarantee"):
        ex.warmup()
    assert ex._session.calls == 0   # nothing journaled before the sandbox is proven
    ex.close()


def test_the_directory_executor_journals_with_the_sandbox_guarantee(tmp_path, monkeypatch):
    # a directory session (armed for_directory → guarantees {"sandbox"}) passes the net and journals.
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    sess = _session(tmp_path, for_stratus=False, for_directory=True)
    ex = _dir_executor(tmp_path, session=sess)
    ex.warmup()
    assert sess.calls == 1   # journaled through the armed (sandbox-proven) contract
    ex.close()


def test_the_control_plane_net_refuses_a_directory_armed_session(tmp_path):
    # TEN2 round-3: a for_directory session (sandbox-only, for_stratus=False) must NOT run a
    # CONTROL-PLANE phase — that net requires the full Stratus guarantees, which a directory
    # session lacks. (The directory net and the control-plane net are chosen by the technique.)
    ex = _executor(tmp_path, session=_session(tmp_path, for_stratus=False, for_directory=True))
    with pytest.raises(Passive, match="Stratus guarantees"):
        ex.warmup()
    ex.close()


def test_the_directory_executor_accepts_a_for_stratus_session_too(tmp_path, monkeypatch):
    # for_stratus implies the sandbox guarantee, so a (hypothetical) for_stratus-armed directory run
    # is not refused by the sandbox net.
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    sess = _session(tmp_path, for_stratus=True)   # guarantees include "sandbox"
    ex = _dir_executor(tmp_path, session=sess)
    ex.warmup()
    assert sess.calls == 1
    ex.close()


# ── TEN2 round-2 D: exactly one credential — a secret OR a certificate, never both ────

def test_stratus_dir_env_refuses_both_a_secret_and_a_certificate():
    env = {**DIR_ENV, "EREGION_STRATUS_DIR_CLIENT_CERTIFICATE_PATH": "/run/cert.pfx"}
    with pytest.raises(RuntimeError, match="EXACTLY ONE credential"):
        stratus_dir_env(env, technique_id=ENTRA_SP)


# ── The executor journals every phase through the armed contract ──────────────────────



def _federate(monkeypatch):
    """The dedicated Stratus identity in the environment (R2c pièce 4): a control-plane phase runs
    under it, never the host's (STG1). A plain function, so another test module can call it."""
    for k, v in {"EREGION_STRATUS_SUBSCRIPTION": DEDICATED_SUB,
                 "EREGION_STRATUS_CLIENT_ID": "stratus-app",
                 "EREGION_STRATUS_ASSERTION_FILE": "/run/stratus/assertion.jwt",
                 "EREGION_TENANT_ID": "tenant-abc"}.items():
        monkeypatch.setenv(k, v)


@pytest.fixture
def federated(monkeypatch):
    _federate(monkeypatch)

def _staged_home(tmp_path) -> Path:
    """A staged ``/opt/stratus/home`` with a fake pinned Terraform and its recorded sha256 (R2BS):
    what ``make stratus-build`` lays into the read-only image."""
    home = tmp_path / "staged-home"
    home.mkdir(exist_ok=True)
    tf = home / "terraform"
    tf.write_bytes(b"#!/bin/sh\necho 'Terraform v1.3.10'\n")
    tf.chmod(0o755)
    (home / "terraform.sha256").write_text(
        hashlib.sha256(tf.read_bytes()).hexdigest() + "  terraform\n", encoding="utf-8")
    return home


def _executor(tmp_path, *, dry_run=False, run=None, get=None, session=None, record=None,
              layout=None, detonate=_LOOPBACK):
    """An executor resolved on a control-plane technique. Its phases go to a loopback detonator by
    default (``_LOOPBACK``, STG1: a phase never runs without one); ``detonate=None`` is the plain
    run without a detonator, a callable stands for the sidecar."""
    binary, digest = _fake_binary(tmp_path)
    r = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog(graph_probe={"name": "absent",
                                              "read": "/v1.0/applications?$select=id"}))
    if layout is None:
        layout = StagedLayout(binary=str(binary), home=str(_staged_home(tmp_path)),
                              plugin_cache=str(tmp_path / "mirror"),
                              terraformrc=str(tmp_path / "terraformrc"))
    ex = StratusExecutor(r, session if session is not None else _session(tmp_path),
                         target=SUB_SCOPE, dry_run=dry_run, run=run or _ok_run(record), get=get,
                         layout=layout, detonate=None if detonate is _LOOPBACK else detonate)
    return _with_detonator(ex, detonate)


def test_executor_journals_each_phase_before_it_runs(tmp_path, federated):
    session = _session(tmp_path)
    ex = _executor(tmp_path, session=session)
    for name in PHASES:
        ex.run_phase(name)
    assert session.calls == len(PHASES)   # four injector calls, counted against the cap
    journal = _journal(session)
    actions = [r["action"] for r in journal if r.get("outcome") == "about_to_call"]
    assert actions == [f"stratus:{p}" for p in PHASES]
    assert all(r["target"] == SUB_SCOPE for r in journal)
    ex.close()


def test_the_executor_refuses_a_phase_from_a_base_contract_session(tmp_path):
    """#1003 (the net under the for_stratus arming): a Stratus phase refuses a session not armed
    with the Stratus guarantees — a base contract (Gothmog, a VM run) or a Stratus arming that
    forgot the flag. So the scoping can never fail open: no phase without the sandbox proven."""
    ex = _executor(tmp_path, session=_session(tmp_path, for_stratus=False))
    with pytest.raises(Passive, match="not armed with the Stratus guarantees"):
        ex.warmup()
    ex.close()


def test_the_executor_refuses_a_session_missing_the_flag(tmp_path):
    """#1003: the net reads for_stratus with a False default, so a session object that lacks the
    attribute entirely (a wrong type, never a real Session) is refused, never let through — fail
    closed by omission, not by a present True."""
    import types
    ex = _executor(tmp_path)
    ex._session = types.SimpleNamespace()   # no for_stratus, no before_call: the net must stop here
    with pytest.raises(Passive, match="not armed with the Stratus guarantees"):
        ex.warmup()
    ex.close()


def test_executor_sends_the_exact_argv_and_offline_env(tmp_path, monkeypatch, federated):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub-123")   # the bench's, in the inherited env
    monkeypatch.setenv("EREGION_INHERITED_PROBE", "not-handed")   # V31: outside the closed list
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    record: list = []
    ex = _executor(tmp_path, record=record)
    ex.detonate()
    assert record[0].argv[1:] == ["detonate", TID]
    assert "EREGION_INHERITED_PROBE" not in record[0].env          # V31: a closed list (V-14)
    assert record[0].env["PATH"] == "/usr/bin:/bin"                # PATH in env (finding 6)
    assert record[0].env["AZURE_SUBSCRIPTION_ID"] == DEDICATED_SUB  # the bench's never reaches it
    # HOME is a fresh, WRITABLE run-scoped dir — never the read-only staged home (R2BS)
    assert record[0].env["HOME"] == ex._run_home_path != ex.layout.home
    assert record[0].env["STRATUS_TERRAFORM_BINARY_PATH"] == ex._staged_terraform()
    assert record[0].env["TF_CLI_CONFIG_FILE"] == ex.layout.terraformrc
    assert "TF_PLUGIN_CACHE_DIR" not in record[0].env
    ex.close()


def _only_managed_identity(monkeypatch):
    """A host carrying only a system-assigned managed identity: the subscription and bench tenant
    named, no service-principal credential of any form and no ARM_* overrides from the ambient
    shell."""
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "sub-123")
    monkeypatch.setenv("EREGION_TENANT_ID", "tenant-abc")
    for var in ("ARM_SUBSCRIPTION_ID", "ARM_TENANT_ID", "AZURE_TENANT_ID", "ARM_USE_MSI",
                "ARM_CLIENT_ID", "AZURE_CLIENT_ID", "ARM_CLIENT_SECRET", "AZURE_CLIENT_SECRET",
                "ARM_CLIENT_CERTIFICATE_PATH", "AZURE_CLIENT_CERTIFICATE_PATH",
                "ARM_USE_OIDC", "AZURE_FEDERATED_TOKEN_FILE"):
        monkeypatch.delenv(var, raising=False)


def test_executor_hands_the_warmup_the_federated_identity(tmp_path, monkeypatch, federated):
    """R2c pièce 4 (MSI1's merge, STG1): on a host carrying a managed identity AND the dedicated
    identity configured, the subprocess env carries the federated identity on the dedicated
    subscription — merged over the inherited env, never ARM_USE_MSI, never the bench's."""
    _only_managed_identity(monkeypatch)
    record: list = []
    ex = _executor(tmp_path, record=record)
    ex.detonate()
    env = record[0].env
    assert env["ARM_USE_OIDC"] == "true" and "ARM_USE_MSI" not in env
    assert env["ARM_SUBSCRIPTION_ID"] == DEDICATED_SUB
    assert env["AZURE_SUBSCRIPTION_ID"] == DEDICATED_SUB    # over the inherited bench sub-123
    assert env["ARM_TENANT_ID"] == "tenant-abc"
    ex.close()


@pytest.mark.parametrize("secret", [None, "a-secret"])
def test_executor_refuses_a_phase_without_the_dedicated_identity(tmp_path, monkeypatch, secret):
    """STG1 (#1980), point 5: without EREGION_STRATUS_SUBSCRIPTION a control-plane phase REFUSES —
    no fallback to the host's managed identity (MSI1), nor to an inherited service-principal
    secret. No process starts; the reason names the variable."""
    _only_managed_identity(monkeypatch)
    monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION", raising=False)
    if secret:
        monkeypatch.setenv("ARM_CLIENT_SECRET", secret)
    record: list = []
    ex = _executor(tmp_path, record=record)
    with pytest.raises(RuntimeError, match="EREGION_STRATUS_SUBSCRIPTION is not set"):
        ex.detonate()
    assert record == []                                       # nothing ran
    ex.close()


def test_the_detonator_refuses_a_control_plane_phase_on_the_host_identity(tmp_path, monkeypatch):
    """STG1 (#1980), point 5: the detonator (stratus_detonator.main: session None, serving
    run_subprocess) plays no control-plane phase without the dedicated identity — refused before
    any process, never on the host's managed identity. Its loop answers the refusal as a failed
    phase (rc 1), never a success."""
    _only_managed_identity(monkeypatch)
    monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION", raising=False)
    binary, digest = _fake_binary(tmp_path)
    r = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog())
    record: list = []
    layout = StagedLayout(binary=str(binary), home=str(_staged_home(tmp_path)),
                          plugin_cache=str(tmp_path / "mirror"),
                          terraformrc=str(tmp_path / "terraformrc"))
    ex = StratusExecutor(r, session=None, target="", dry_run=False, run=_ok_run(record),
                         layout=layout)
    with pytest.raises(RuntimeError, match="never the host's"):
        ex.run_subprocess("warmup")
    assert record == []
    with tempfile.TemporaryDirectory() as d:
        t = threading.Thread(target=serve, kwargs=dict(ipc_dir=d, run_one=ex.run_subprocess,
                                                       poll=0.01, max_idle_s=5))
        t.start()
        delegate = ipc_detonate(d, timeout=5, poll=0.01)
        try:
            out, err, rc = delegate("warmup")
        finally:
            delegate.stop()
            t.join(timeout=5)
    assert rc == 1 and "EREGION_STRATUS_SUBSCRIPTION" in err and record == []
    ex.close()


def test_a_phase_without_a_detonator_is_refused_before_it_is_journaled(tmp_path, federated):
    """STG1 (#1980), point 4: an armed phase never runs locally, on the bridge where the IMDS
    answers with the host's identity — without its detonator it is refused (Passive) before the
    journal, before any process, with the reason."""
    def boom(*a, **k):
        raise AssertionError("no local process without a detonator")
    session = _session(tmp_path)
    ex = _executor(tmp_path, session=session, run=boom, detonate=None)
    for name in PHASES:
        with pytest.raises(Passive, match="no detonator"):
            ex.run_phase(name)
    assert session.calls == 0 and not session.path.exists()   # nothing journaled, nothing counted
    ex.close()


def test_a_directory_phase_without_a_detonator_is_refused_too(tmp_path, monkeypatch):
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)

    def boom(*a, **k):
        raise AssertionError("no local process without a detonator")
    session = _session(tmp_path, for_stratus=False, for_directory=True)
    ex = _dir_executor(tmp_path, session=session, run=boom, detonate=None)
    with pytest.raises(Passive, match="no detonator"):
        ex.warmup()
    assert session.calls == 0 and not session.path.exists()
    ex.close()


def test_executor_run_home_is_writable_and_close_removes_it(tmp_path):
    """R2BS: the staged /opt/stratus/home is read-only in the image, so the executor builds a
    fresh writable HOME per run (Stratus writes its state under <HOME>/.stratus-red-team/) and
    close() removes it."""
    ex = _executor(tmp_path)
    home = ex._ensure_run_home()
    assert os.path.isdir(home) and home != ex.layout.home
    (Path(home) / ".stratus-red-team").mkdir()   # writable, as Stratus needs
    ex.close()
    assert not os.path.exists(home)


def test_executor_run_home_uses_the_exec_tmpfs_when_present(tmp_path, monkeypatch):
    """R2BZ: on an armed Orodruin a dedicated EXEC tmpfs is mounted, so Terraform can execute the
    providers (extracted under HOME) while /tmp stays noexec; the run HOME is built there."""
    exec_home = tmp_path / "stratus-home"
    exec_home.mkdir()
    monkeypatch.setattr("annatar.executors.stratus_host.EXEC_HOME", str(exec_home))
    ex = _executor(tmp_path)
    home = ex._ensure_run_home()
    assert Path(home).parent == exec_home   # built under the exec tmpfs, not /tmp
    ex.close()


def test_executor_run_home_falls_back_without_the_exec_tmpfs(tmp_path, monkeypatch):
    """R2BZ: absent (a test, a non-container run), the default temp dir is used."""
    monkeypatch.setattr("annatar.executors.stratus_host.EXEC_HOME", str(tmp_path / "absent"))
    ex = _executor(tmp_path)
    home = ex._ensure_run_home()
    assert os.path.isdir(home) and Path(home).parent != tmp_path / "absent"
    ex.close()


def test_the_exec_home_is_only_on_the_annatar_runs_not_the_shared_hardening():
    """R2BZ: the dedicated exec tmpfs (so Terraform runs the providers) is added only to the annatar
    run defs — those that may run the control-plane library — never to the shared ORO_HARDEN, which
    stays hardened exactly as docker-compose, nor to the control/gothmog/contract runs; /tmp noexec."""
    makefile = (Path(__file__).resolve().parents[2] / "Makefile").read_text(encoding="utf-8")

    def line(prefix):
        return next(ln for ln in makefile.splitlines() if ln.startswith(prefix))

    harden = line("ORO_HARDEN")
    assert "/stratus-home" not in harden and "--tmpfs /tmp:exec" not in harden   # shared hardening strict
    assert "ORO_EXEC_HOME  = --tmpfs /stratus-home:exec" in makefile             # the exec tmpfs (M6081)
    assert "$(ORO_EXEC_HOME)" in line("ORO_RUN ")                                # annatar run
    assert "$(ORO_EXEC_HOME)" in line("ORO_RUN_REQUEST")                         # the exercise run
    assert "$(ORO_EXEC_HOME)" not in line("ORO_RUN_GOTHMOG")                     # gothmog: never
    assert "$(ORO_EXEC_HOME)" not in line("ORO_RUN_CONTRACT")                    # the contract: never


def test_the_orodruin_stratus_run_is_wired_for_the_federated_exchange():
    """R2c pièce 4 (sidecar): the third-party Stratus subprocesses run in the DETONATOR, on the
    sandbox network (the IMDS is DROPped there, pièce 3), with Orodruin's assertion mounted read-only
    and named to the run — so they authenticate as Stratus by the federated exchange, never by
    Orodruin's managed identity (unreachable there), and Orodruin's own run mounts never enter that
    container. The ENGINE keeps the controls on the bridge (never the sandbox) and delegates each
    phase through the shared IPC directory. The assertion is fetched on the host (default bridge,
    IMDS reachable) for the exchange audience."""
    makefile = (Path(__file__).resolve().parents[2] / "Makefile").read_text(encoding="utf-8")

    def line(prefix):
        return next(ln for ln in makefile.splitlines() if ln.startswith(prefix))

    deto = line("ORO_RUN_DETONATOR")
    assert "--network $(ORO_SANDBOX_NET)" in deto                          # the sandbox (IMDS blocked)
    assert "--network host" not in deto                                    # never host (IMDS exposed)
    assert "-v $(ORO_STRATUS_ASSERTION):$(ORO_STRATUS_MOUNT):ro" in deto   # assertion mounted read-only
    assert "-e EREGION_STRATUS_ASSERTION_FILE=$(ORO_STRATUS_MOUNT)" in deto    # named to stratus_run_env
    assert "-v $(ORO_IPC_HOST):$(ORO_IPC_MOUNT)" in deto                   # the shared IPC directory
    assert "-d --name eregion-stratus-detonator" in deto                  # detached, a fixed name to stop
    assert "$(call ORO_MOUNT,orodruin)" not in deto                       # Orodruin's identity never here

    eng = line("ORO_RUN_ENGINE")
    assert "--network $(ORO_SANDBOX_NET)" not in eng                      # the engine stays on the bridge
    assert "--network host" not in eng
    assert "-e EREGION_STRATUS_IPC=$(ORO_IPC_MOUNT)" in eng               # delegates phases to the detonator
    assert "-v $(ORO_IPC_HOST):$(ORO_IPC_MOUNT)" in eng                   # the same IPC directory
    assert "$(call ORO_MOUNT,orodruin)" in eng                           # the contract + journal, on the bridge

    assert "ORO_SANDBOX_NET = eregion-stratus-sandbox" in makefile         # the pièce 3 network
    fetch = line("ORO_STRATUS_FETCH")
    assert "python -m annatar.executors.stratus_assertion" in fetch        # Orodruin's assertion
    assert "--network" not in fetch                                        # default bridge: IMDS reachable


def test_the_orodruin_stratus_target_starts_the_detonator_then_the_engine():
    """R2c pièce 4 (sidecar): orodruin-stratus fetches the assertion (on the bridge), starts the
    detonator (the Stratus entrypoint) on the sandbox, runs the engine (annatar run) on the bridge,
    then removes the detonator — so the run is torn down even when the engine fails."""
    makefile = (Path(__file__).resolve().parents[2] / "Makefile").read_text(encoding="utf-8")
    recipe = next(ln for ln in makefile.splitlines()
                  if "$(ORO_STRATUS_FETCH)" in ln and "$(ORO_RUN_ENGINE)" in ln)
    assert "$(ORO_STRATUS_FETCH) &&" in recipe                             # fetch first (on the bridge)
    assert "$(ORO_RUN_DETONATOR) python -m annatar.executors.stratus_detonator" in recipe
    assert "$(ORO_RUN_ENGINE) annatar run $(SCENARIO)" in recipe           # the engine drives the run
    assert "docker rm -f eregion-stratus-detonator" in recipe             # torn down whatever happens


def test_the_sandbox_proof_is_mounted_into_the_contract_and_the_run():
    """R2c decision A: the DROP-rule proof (written on the host by the root service) is mounted
    read-only into both the contract run (orodruin-check's read_sandbox reads it — it cannot read
    live iptables) and the Stratus engine (its arming checks it too), never into the detonator (the
    sandbox is where the rule bites, not where it is proven)."""
    makefile = (Path(__file__).resolve().parents[2] / "Makefile").read_text(encoding="utf-8")

    def line(prefix):
        return next(ln for ln in makefile.splitlines() if ln.startswith(prefix))

    mount = "-v $(ORO_SANDBOX_PROOF):$(ORO_SANDBOX_PROOF):ro"
    assert mount in line("ORO_RUN_CONTRACT ")
    assert mount in line("ORO_RUN_ENGINE")
    assert mount not in line("ORO_RUN_DETONATOR")
    assert "ORO_SANDBOX_PROOF = /run/eregion-sandbox-rules" in makefile


def test_executor_refuses_when_the_staged_terraform_is_missing(tmp_path):
    """R2BS: no staged Terraform (image not staged) → the run refuses before provisioning."""
    empty = tmp_path / "empty-home"
    empty.mkdir()
    layout = StagedLayout(binary="/x/stratus", home=str(empty),
                          plugin_cache="/m", terraformrc="/rc")
    ex = _executor(tmp_path, layout=layout)
    with pytest.raises(RuntimeError, match="staged Terraform"):
        ex.detonate()


def test_executor_refuses_a_staged_terraform_that_does_not_match_its_sha256(tmp_path):
    """R2BS (SEC5): the staged Terraform re-checked before a run, like the Stratus binary — a
    binary changed since its sha256 was recorded runs nothing."""
    home = _staged_home(tmp_path)
    (home / "terraform").write_bytes(b"tampered\n")   # changed after its sha256 was recorded
    layout = StagedLayout(binary="/x/stratus", home=str(home),
                          plugin_cache="/m", terraformrc="/rc")
    ex = _executor(tmp_path, layout=layout)
    with pytest.raises(RuntimeError, match="does not match"):
        ex.detonate()


def test_executor_passive_without_a_session(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    r = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog())
    ex = StratusExecutor(r, None, target=SUB_SCOPE, run=_ok_run())   # no armed contract
    # The first gate, by its own message: a None session is "no armed Orodruin contract", not the
    # Stratus-guarantees net below it (ORG1, which also refuses a None session, with another
    # message). Matching the message keeps M4329 (first gate removed) killed (ORG1b).
    with pytest.raises(Passive, match="no armed Orodruin contract"):
        ex.warmup()


def test_executor_dry_run_starts_no_process_and_journals_nothing(tmp_path):
    session = _session(tmp_path)

    def boom(*a, **k):
        raise AssertionError("no process in dry_run")

    ex = _executor(tmp_path, dry_run=True, run=boom, session=session)
    assert ex.warmup() == ""
    assert session.calls == 0           # nothing runs, nothing is counted
    assert not session.path.exists()    # nothing is journaled


def test_executor_raises_on_a_nonzero_exit(tmp_path, federated):
    def fail(argv, **k):
        return SimpleNamespace(returncode=1, stdout="", stderr="boom")

    ex = _executor(tmp_path, run=fail)
    with pytest.raises(RuntimeError, match="exited 1"):
        ex.detonate()


# SPE1 (#1457): Stratus writes Terraform's error on stdout; a failed phase says it when stderr is empty.
_TF_ERROR = "Error: creating service principal: unexpected status 403 Authorization_RequestDenied"


@pytest.mark.parametrize("out, err, said", [
    pytest.param("Initializing...\n" + _TF_ERROR + "\n", "", _TF_ERROR, id="stdout-only"),
    pytest.param("Initializing...\n" + _TF_ERROR, "\n  \n", _TF_ERROR, id="stderr-blank"),
    pytest.param("Initializing...", "stratus: boom", "stratus: boom", id="stderr-first"),
])
def test_a_failed_phase_says_what_stratus_answered(tmp_path, federated, out, err, said):
    """The error names its phase and the technique, then stderr when it says something, else stdout
    (where Stratus puts Terraform's error) — never an empty cause when Stratus said one."""
    def fail(argv, **k):
        return SimpleNamespace(returncode=1, stdout=out, stderr=err)

    ex = _executor(tmp_path, run=fail)
    with pytest.raises(RuntimeError) as raised:
        ex.warmup()
    message = str(raised.value)
    assert message.startswith(f"stratus warmup {ex.resolved.technique_id} exited 1: ")
    assert message.endswith(said)
    if err.strip():
        assert "Initializing" not in message     # stderr said something: stdout is not added


def test_a_failed_phase_with_nothing_said_keeps_its_prefix(tmp_path, federated):
    def fail(argv, **k):
        return SimpleNamespace(returncode=3, stdout="  \n", stderr="")

    ex = _executor(tmp_path, run=fail)
    with pytest.raises(RuntimeError) as raised:
        ex.revert()
    assert str(raised.value) == f"stratus revert {ex.resolved.technique_id} exited 3: "


def test_a_failed_phase_keeps_the_end_of_a_long_answer(tmp_path, federated):
    """Terraform's error closes its output: the message keeps its last 600 characters."""
    long_out = "x" * 5000 + _TF_ERROR

    def fail(argv, **k):
        return SimpleNamespace(returncode=1, stdout=long_out, stderr="")

    ex = _executor(tmp_path, run=fail)
    with pytest.raises(RuntimeError) as raised:
        ex.warmup()
    prefix = f"stratus warmup {ex.resolved.technique_id} exited 1: "
    assert str(raised.value) == prefix + long_out[-600:]


def test_a_failed_phase_in_the_detonator_says_its_stdout(tmp_path):
    """The sidecar path: the detonator's (stdout, stderr, rc) reaches the same message."""
    ex = _executor(tmp_path, session=_session(tmp_path), detonate=lambda name: (_TF_ERROR, "", 1))
    with pytest.raises(RuntimeError, match="Authorization_RequestDenied"):
        ex.warmup()
    ex.close()


def test_executor_cap_is_enforced(tmp_path, federated):
    ex = _executor(tmp_path, session=_session(tmp_path, max_injections=2))
    ex.warmup()
    ex.detonate()
    with pytest.raises(CapReached):
        ex.revert()


# ── The read-only Graph probe (before / after) ────────────────────────────────────────

def test_graph_probe_reads_and_is_declared_not_counted(tmp_path):
    session = _session(tmp_path)
    seen: list = []

    def get(path):
        seen.append(path)
        return {"value": []}   # the technique's objects are absent — the initial state holds

    ex = _executor(tmp_path, session=session, get=get)
    assert ex.probe_initial_state("before") is True
    assert seen == ["/v1.0/applications?$select=id"]
    assert session.calls == 0   # a read: declared, never counted against the cap
    declared = [r for r in _journal(session) if r.get("outcome") == "declared"]
    assert declared and declared[0]["action"] == "stratus:graph-probe:before"


def test_graph_probe_none_when_the_technique_declares_none(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    r = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog())   # no graph_probe
    ex = StratusExecutor(r, _session(tmp_path), target=SUB_SCOPE, run=_ok_run())
    assert ex.probe_initial_state("before") is None


# ── Engine dispatch: the cycle on the control plane ───────────────────────────────────

def _on_dedicated(monkeypatch):
    """As an armed Orodruin stands (STS1, #1993): the dedicated Stratus subscription set, distinct
    from Orodruin's own (AZURE_SUBSCRIPTION_ID, protected) — the state the arming requires."""
    monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", DEDICATED_SUB)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", ORODRUIN_SUB)
    monkeypatch.delenv("EREGION_PROTECTED_SUBSCRIPTIONS", raising=False)


def _scenario(**over) -> Scenario:
    raw = {"name": "stratus run", "mitre": "T1651", "engine": "stratus", "engine_ref": TID,
           "target": {"type": "azure_control_plane"},
           "detection": {"timeout": "300s"}}
    raw.update(over)
    return Scenario(name=raw["name"], description="", mitre=raw["mitre"], version="1.0.0",
                    target=raw["target"], setup=[], steps=[], detection=raw["detection"],
                    detection_hints={}, raw=raw, engine="stratus", engine_ref=raw["engine_ref"])


def _fake_executor(tmp_path, *, before=True, after=True, warmup_out="",
                   detonate_raises=False, warmup_raises=False,
                   before_raises=False, after_raises=False,
                   warmup_interrupt=False, detonate_interrupt=False, interrupt_in=""):
    binary, digest = _fake_binary(tmp_path)
    r = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog())
    calls: list = []

    class Fake:
        target = SUB_SCOPE
        binary_digest = r.binary_digest
        resolved = r

        def _interrupt(self, phase):
            if interrupt_in == phase:
                raise KeyboardInterrupt(f"interrupted during {phase}")

        def warmup(self):
            calls.append("warmup")
            self._interrupt("warmup")
            if warmup_interrupt:
                raise KeyboardInterrupt("interrupted during warmup")
            if warmup_raises:
                raise RuntimeError("warmup failed")
            return warmup_out

        def detonate(self):
            calls.append("detonate")
            self._interrupt("detonate")
            if detonate_interrupt:
                raise KeyboardInterrupt("interrupted during detonate")
            if detonate_raises:
                raise RuntimeError("detonate failed")

        def revert(self):
            calls.append("revert")
            self._interrupt("revert")

        def cleanup(self):
            calls.append("cleanup")
            self._interrupt("cleanup")

        def probe_initial_state(self, when):
            calls.append(f"probe:{when}")
            self._interrupt("before" if when == "before" else "after")
            if when == "before":
                if before_raises:
                    raise RuntimeError("before-probe failed")
                return before
            if after_raises:
                raise RuntimeError("after-probe failed")
            return after

    return Fake(), r, calls


def _signals(tmp_path):
    out = []
    for f in (tmp_path / "runs" / "annatar").glob("*_signals.jsonl"):
        out += [json.loads(x)["event"] for x in f.read_text().splitlines() if x.strip()]
    return out


def _report(tmp_path):
    return json.loads(next((tmp_path / "runs" / "annatar").glob("2*.json")).read_text())


def test_run_stratus_cycle_runs_all_phases_and_emits_attack_started(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path)
    engine = Engine()
    engine._run_stratus_cycle(_scenario(), fake, "20260101T000000Z", r)
    assert calls == ["warmup", "probe:before", "detonate", "revert", "cleanup", "probe:after"]
    assert "attack_started" in _signals(tmp_path)
    rpt = _report(tmp_path)
    assert rpt["result"] == "PASS"
    assert rpt["metrics"]["engine"] == "stratus"
    assert rpt["metrics"]["detection"] == "unknown"      # no subscription: the directory's path
    assert rpt["metrics"]["detection_note"].startswith("not measured: a directory run")   # SRD1


def _dir_scenario(**over) -> Scenario:
    raw = {"name": "dir run", "mitre": "T1098.001", "engine": "stratus", "engine_ref": ENTRA_SP,
           "target": {"type": "entra_id"}, "detection": {"timeout": "600s"}}
    raw.update(over)
    return Scenario(name=raw["name"], description="", mitre=raw["mitre"], version="1.0.0",
                    target=raw["target"], setup=[], steps=[], detection=raw["detection"],
                    detection_hints={}, raw=raw, engine="stratus", engine_ref=raw["engine_ref"])


def _fake_dir_executor(tmp_path):
    binary, digest = _fake_binary(tmp_path)
    r = resolve(ENTRA_SP, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog(engine_ref=ENTRA_SP, ttp="T1098.001"))
    calls: list = []

    class Fake:
        target = "entra-id:dedicated-tenant"
        resolved = r

        def warmup(self):
            calls.append("warmup")

        def detonate(self):
            calls.append("detonate")

        def revert(self):
            calls.append("revert")

        def cleanup(self):
            calls.append("cleanup")

        def probe_initial_state(self, when):
            calls.append(f"probe:{when}")
            return None               # a directory technique carries no Graph probe (§ 4a)

        def close(self):
            calls.append("close")

    return Fake(), r, calls


def test_run_stratus_directory_runs_the_cycle_without_a_resource_group(tmp_path, monkeypatch):
    """TEN2 (#857): a directory technique's target has no resource_group — the engine's directory
    branch runs the cycle anyway, never rejected by the control-plane resource_group lock."""
    monkeypatch.chdir(tmp_path)
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    fake, r, calls = _fake_dir_executor(tmp_path)
    out = Engine()._run_stratus(_dir_scenario(), "20260101T000020Z", _session(tmp_path), r,
                                executor=fake)
    assert out.refused is False
    assert "warmup" in calls and "detonate" in calls and "cleanup" in calls
    assert "attack_started" in _signals(tmp_path)
    rpt = _report(tmp_path)
    assert rpt["metrics"]["engine"] == "stratus"
    assert rpt["metrics"]["engine_ref"] == ENTRA_SP


def _entra_yaml(tmp_path, **over):
    import yaml
    data = {"schema_version": "1", "name": "s", "description": "d", "mitre": "T1098.001", "engine": "stratus",
            "engine_ref": ENTRA_SP, "target": {"type": "entra_id"},
            "detection": {"timeout": "600s", "hints": {"log_source": "AuditLogs"}}}
    data.update(over)
    path = tmp_path / "entra.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return str(path)


def test_a_misconfigured_directory_run_is_refused_before_arming(tmp_path, monkeypatch):
    """TEN2 round-2 C: a directory scenario with no dedicated tenant is refused BEFORE the contract
    is armed — arm is never called, no window opens, the outcome is a clean directory refusal."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("EREGION_STRATUS_DIR_TENANT", raising=False)
    monkeypatch.setenv("EREGION_TENANT_ID", REAL_TENANT)
    seen = []
    monkeypatch.setattr("annatar.runner.engine.arm",
                        lambda *a, **k: (seen.append(k), (None, None))[1])
    monkeypatch.setattr("annatar.engines.stratus.resolve",
                        lambda *a, **k: SimpleNamespace(technique_id=ENTRA_SP))
    out = Engine().run(_entra_yaml(tmp_path), skip_confirm=True)
    assert out.refused and out.error.startswith("directory:")
    assert seen == []   # arm never called — refused before arming
    assert not list((tmp_path / "runs" / "annatar").glob("*")), "no window/report before arming"


def test_dry_run_display_surfaces_the_directory_guard_refusal(tmp_path, monkeypatch, capsys):
    """TEN2 round-2 C: a misconfigured directory scenario surfaces the guard refusal in the CLI
    --dry-run display (what changes/TEN2.md and the Makefile promise), not only at a real run."""
    monkeypatch.delenv("EREGION_STRATUS_DIR_TENANT", raising=False)
    monkeypatch.setenv("EREGION_TENANT_ID", REAL_TENANT)
    Engine(dry_run=True)._dry_run_display(_dir_scenario())
    assert "directory refused" in capsys.readouterr().out


def test_dry_run_display_passes_the_directory_guard_when_configured(tmp_path, monkeypatch, capsys):
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    Engine(dry_run=True)._dry_run_display(_dir_scenario())
    out = capsys.readouterr().out
    assert "directory refused" not in out   # a well-configured dedicated tenant: no refusal
    assert "guard would pass" in out.replace("\n", " ")   # rich may wrap the line


def test_the_orodruin_stratus_dir_make_target_mounts_the_cert_and_not_the_mi_assertion():
    """TEN2 round-2 C/D: the Makefile directory run mounts the native-app certificate read-only and
    never fetches or mounts the managed-identity assertion; it checks the cert exists first."""
    import re
    mk = (Path(__file__).resolve().parents[2] / "Makefile").read_text(encoding="utf-8")
    det = re.search(r"^ORO_RUN_DETONATOR_DIR = .*$", mk, re.MULTILINE).group(0)
    assert "EREGION_STRATUS_DIR_CLIENT_CERTIFICATE_PATH=$(ORO_STRATUS_DIR_CERT_MOUNT)" in det
    assert "-v $(ORO_STRATUS_DIR_CERT):$(ORO_STRATUS_DIR_CERT_MOUNT):ro" in det
    # never the MI assertion in the directory detonator
    assert "EREGION_STRATUS_ASSERTION_FILE" not in det and "ORO_STRATUS_ASSERTION" not in det
    recipe = re.search(r"^orodruin-stratus-dir:.*?(?=\n\S|\Z)", mk, re.MULTILINE | re.DOTALL).group(0)
    assert 'test -s "$(ORO_STRATUS_DIR_CERT)"' in recipe   # the cert must exist and be non-empty
    assert "ORO_STRATUS_FETCH" not in recipe               # the MI assertion is never fetched
    assert "ORO_RUN_ENGINE_DIR" in recipe


def test_run_stratus_cycle_cleans_up_even_when_detonate_fails(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path, detonate_raises=True)
    engine = Engine()
    with pytest.raises(RuntimeError, match="detonate failed"):
        engine._run_stratus_cycle(_scenario(), fake, "20260101T000001Z", r)
    assert "cleanup" in calls                       # the prerequisites are always destroyed
    assert "revert" not in calls                    # no detonation, nothing to revert
    assert "attack_started" not in _signals(tmp_path)   # no effect, no signal
    rpt = _report(tmp_path)
    assert rpt["checks"]["detonate"] == "ERROR"     # the failed phase, labelled right
    assert rpt["result"] == "FAIL"                  # a failed detonation is never a PASS


def test_run_stratus_cycle_before_probe_error_is_not_a_pass(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path, before_raises=True)
    with pytest.raises(RuntimeError, match="before-probe failed"):
        Engine()._run_stratus_cycle(_scenario(), fake, "20260101T000013Z", r)
    assert "detonate" not in calls                  # the before-probe failed: never detonated
    assert "cleanup" in calls
    rpt = _report(tmp_path)
    assert rpt["checks"]["initial_state_before"] == "ERROR"
    assert rpt["result"] == "FAIL"                  # never a PASS without a detonation


def test_run_stratus_cycle_watch_lost_after_warmup_is_not_a_pass(tmp_path, monkeypatch):
    from unittest.mock import MagicMock
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path)
    engine = Engine()
    engine._watch_lost = MagicMock(side_effect=["", "the watch died"])   # ok, then lost
    out = engine._run_stratus_cycle(_scenario(), fake, "20260101T000014Z", r)
    assert out.error and "glorfindel" in out.error
    assert "detonate" not in calls and "cleanup" in calls
    rpt = _report(tmp_path)
    assert rpt["checks"]["detonate"] == "SKIPPED"
    assert rpt["result"] == "FAIL"                  # a lost watch is never a PASS


def test_run_stratus_cycle_after_probe_error_surfaces_an_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path, after_raises=True)
    out = Engine()._run_stratus_cycle(_scenario(), fake, "20260101T000015Z", r)
    assert out.error == "initial state not verified after cleanup"   # not a silent unknown
    rpt = _report(tmp_path)
    assert rpt["checks"]["initial_state_after"] == "ERROR"


def test_run_stratus_cycle_interrupt_in_warmup_is_not_a_pass(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path, warmup_interrupt=True)
    with pytest.raises(KeyboardInterrupt):
        Engine()._run_stratus_cycle(_scenario(), fake, "20260101T000018Z", r)
    assert "cleanup" in calls and "detonate" not in calls   # cleaned even on an interrupt
    assert _report(tmp_path)["result"] == "FAIL"             # a BaseException is never a PASS


def test_run_stratus_cycle_interrupt_in_detonate_is_not_a_pass(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path, detonate_interrupt=True)
    with pytest.raises(KeyboardInterrupt):
        Engine()._run_stratus_cycle(_scenario(), fake, "20260101T000019Z", r)
    # Every labelled phase is PASS here (warmup/before/cleanup/after) — only the missing
    # detonation keeps the report FAIL.
    assert _report(tmp_path)["result"] == "FAIL"
    assert "cleanup" in calls and "revert" not in calls


def test_run_stratus_cycle_error_after_detonation_is_not_before_probe(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path)
    # A bad detonation timeout raises AFTER a successful detonate (in the attack_started emit).
    sc = _scenario(detection={"timeout": "not-a-duration"})
    with pytest.raises(ValueError):
        Engine()._run_stratus_cycle(sc, fake, "20260101T000020Z", r)
    rpt = _report(tmp_path)
    assert rpt["checks"]["detonate"] == "PASS"             # the detonation itself succeeded
    assert rpt["checks"]["attack_started"] == "ERROR"      # the failure is labelled after it
    assert "initial_state_before" not in rpt["checks"] or \
        rpt["checks"]["initial_state_before"] != "ERROR"   # never mislabelled as the before-probe


# A Ctrl-C in ANY phase cleans the bench and writes a FAIL report, then re-raises (round 4).
# "emit" is the attack_started signal, between detonate and the teardown — engine-internal, so
# it is interrupted by patching the emitter rather than the fake executor.
_PHASE_CHECK = {"warmup": "warmup", "before": "initial_state_before", "detonate": "detonate",
                "emit": "attack_started", "revert": "revert", "cleanup": "cleanup",
                "after": "initial_state_after"}


@pytest.mark.parametrize("phase", list(_PHASE_CHECK))
def test_run_stratus_cycle_interrupt_in_any_phase_cleans_up_and_reports(tmp_path, monkeypatch,
                                                                        phase):
    monkeypatch.chdir(tmp_path)
    if phase == "emit":
        fake, r, calls = _fake_executor(tmp_path)   # detonate succeeds; the emit is interrupted
        import annatar.runner.engine as eng

        def boom(*a, **k):
            raise KeyboardInterrupt("interrupted during emit")

        monkeypatch.setattr(eng.SignalEmitter, "emit", boom)
    else:
        fake, r, calls = _fake_executor(tmp_path, interrupt_in=phase)
    with pytest.raises(KeyboardInterrupt):
        Engine()._run_stratus_cycle(_scenario(), fake, "20260101T000021Z", r)
    rpt = _report(tmp_path)
    assert rpt["result"] == "FAIL"                             # an interrupt is never a PASS
    assert rpt["checks"][_PHASE_CHECK[phase]] == "INTERRUPTED"  # the phase in flight, labelled
    assert "cleanup" in calls                                  # the bench is always cleaned up


def test_stratus_report_never_passes_without_detonation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    binary, digest = _fake_binary(tmp_path)
    r = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog())
    # A double Ctrl-C can leave the attack phase unlabelled while the teardown is all-PASS
    # (a second interrupt lands inside the except BaseException handler, before its label); only
    # the `detonated` guard keeps the report FAIL. Not an equivalent mutant (M4350).
    Engine()._stratus_report("20260101T000030Z", _scenario(), r,
                             {"cleanup": "PASS", "initial_state_after": "PASS"}, {},
                             detonated=False)
    assert _report(tmp_path)["result"] == "FAIL"


def test_run_stratus_cycle_does_not_detonate_on_a_dirty_initial_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path, before=False)
    engine = Engine()
    out = engine._run_stratus_cycle(_scenario(), fake, "20260101T000002Z", r)
    assert "detonate" not in calls
    assert out.detection == "unknown" and out.error and "not clean" in out.error
    assert "cleanup" in calls   # warmup provisioned, so cleanup still destroys


def _run_dedicated(tmp_path, scenario=None, run_id="20260101T000010Z", **fake):
    fake_ex, r, calls = _fake_executor(tmp_path, **fake)
    out = Engine()._run_stratus(scenario or _scenario(), run_id, _session(tmp_path), r,
                                executor=fake_ex)
    return out, calls


def test_run_stratus_runs_in_the_dedicated_subscription_without_any_tag(tmp_path, monkeypatch):
    """STS1 (#1993): the control-plane guard passes in the dedicated subscription with no tag read
    (the fake executor has no tag reader: a read would raise) — zone bench imposed. The window
    targets the subscription and says its confinement; the report too."""
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    out, calls = _run_dedicated(tmp_path)
    assert not out.refused, out.error
    assert calls == ["warmup", "probe:before", "detonate", "revert", "cleanup", "probe:after"]
    # The exercise window (isolated_exercise_windows redirects it under tmp/exercises).
    window = json.loads((tmp_path / "exercises" / "20260101T000010Z.json").read_text())
    assert window["targets"] == [SUB_SCOPE]
    assert window["confinement"] == "stratus-subscription"
    assert window["end"] is not None             # opened then closed
    metrics = _report(tmp_path)["metrics"]
    assert metrics["confinement"] == "stratus-subscription"
    assert metrics["resource_id"] == SUB_SCOPE
    assert "stratus_group" not in metrics        # the warmup named no group: unknown, never guessed


def test_the_report_names_the_group_the_warmup_created_when_said(tmp_path, monkeypatch):
    """STS1: a group the warmup's output names by its ARM path in the dedicated subscription is
    the report's ``stratus_group``; one in another subscription, or an invalid name, is not."""
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    said = (f"created /subscriptions/{ORODRUIN_SUB}/resourceGroups/rg-other and "
            f"/subscriptions/{DEDICATED_SUB.upper()}/resourceGroups/stratus-red-team-abc1\n")
    out, _ = _run_dedicated(tmp_path, warmup_out=said)
    assert not out.refused
    assert _report(tmp_path)["metrics"]["stratus_group"] == "stratus-red-team-abc1"


def test_a_group_of_another_subscription_is_never_the_reports(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    out, _ = _run_dedicated(
        tmp_path, warmup_out=f"/subscriptions/{ORODRUIN_SUB}/resourceGroups/rg-celebrimbor")
    assert not out.refused and "stratus_group" not in _report(tmp_path)["metrics"]


_DEDICATED_RG = f"/subscriptions/{DEDICATED_SUB}/resourceGroups"


@pytest.mark.parametrize("said, group", [
    (f"created ({_DEDICATED_RG}/stratus-red-team-abc1)\n", "stratus-red-team-abc1"),   # a closing paren
    (f"created {_DEDICATED_RG}/stratus-red-team-abc1.\n", "stratus-red-team-abc1"),    # a final full stop
    (f"created ({_DEDICATED_RG}/stratus-red-team-abc1).", "stratus-red-team-abc1"),    # both
    (f"created ({_DEDICATED_RG}/rg(x)) here", "rg(x)"),     # the name's own parens, then the closing one
    (f"created {_DEDICATED_RG}/rg(x) here", "rg(x)"),
    (f"created ({_DEDICATED_RG}/...)", ""),                  # nothing left once the punctuation goes
    # A ')' left over that closes no '(' right before the path: whose it is, is never guessed.
    (f"created {_DEDICATED_RG}/rg-x) here", ""),
    (f"created (id: {_DEDICATED_RG}/stratus-red-team-abc1)\n", ""),
    (f"created (group {_DEDICATED_RG}/stratus-red-team-abc1).", ""),
    (f"created (({_DEDICATED_RG}/stratus-red-team-abc1))\n", ""),
    (f"created ((({_DEDICATED_RG}/abc1)))\n", ""),
])
def test_the_warmup_group_stops_at_the_punctuation_after_its_name(said, group):
    """STS1 (review): the punctuation that follows a group's path is not its name — the right
    group, or "" — and a ')' that closes no '(' right before the path makes the match unread,
    never a guessed group."""
    from annatar.runner.engine import _warmup_group
    assert _warmup_group(said, DEDICATED_SUB) == group


@pytest.mark.parametrize("dedicated, protected, said", [
    (None, "", "EREGION_STRATUS_SUBSCRIPTION is not set"),
    ("", "", "EREGION_STRATUS_SUBSCRIPTION is not set"),
    ("not-a-guid", "", "not a subscription GUID"),
    ("33333333-3333-3333-3333-33333333333", "", "not a subscription GUID"),
    (ORODRUIN_SUB, "", "protected subscription"),                 # Orodruin's own
    (DEDICATED_SUB, f"x, {DEDICATED_SUB.upper()}", "protected subscription"),   # the operator's list
])
def test_run_stratus_refuses_without_a_usable_dedicated_subscription(
        tmp_path, monkeypatch, dedicated, protected, said):
    """STS1: unset, not a GUID, or protected — refused before the cycle, no window, no phase.
    AZURE_SUBSCRIPTION_ID is set all along: it is never the fallback."""
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    if dedicated is None:
        monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION", raising=False)
    else:
        monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", dedicated)
    monkeypatch.setenv("EREGION_PROTECTED_SUBSCRIPTIONS", protected)
    out, calls = _run_dedicated(tmp_path)
    assert out.refused and said in out.error
    assert calls == [] and not (tmp_path / "exercises").exists()


@pytest.mark.parametrize("target, said", [
    ({"type": "azure_control_plane", "subscription_id": ORODRUIN_SUB}, "not the dedicated"),
    ({"type": "azure_control_plane", "subscription_id": "55555555-5555-5555-5555-555555555555"},
     "not the dedicated"),
    ({"type": "azure_control_plane", "resource_group": "rg-celebrimbor"}, "names no resource group"),
    ({"type": "azure_control_plane", "subscription_id": DEDICATED_SUB,
      "resource_group": "rg-celebrimbor"}, "names no resource group"),
])
def test_run_stratus_refuses_a_scenario_aimed_elsewhere(tmp_path, monkeypatch, target, said):
    """STS1: a scenario naming another subscription than the dedicated one is refused; so is one
    naming a resource group — the target is the subscription, the group is the warmup's."""
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    out, calls = _run_dedicated(tmp_path, _scenario(target=target))
    assert out.refused and said in out.error
    assert calls == [] and not (tmp_path / "exercises").exists()


def test_run_stratus_accepts_a_scenario_naming_the_dedicated_subscription(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    sc = _scenario(target={"type": "azure_control_plane", "subscription_id": DEDICATED_SUB.upper()})
    out, calls = _run_dedicated(tmp_path, sc)
    assert not out.refused and "detonate" in calls


def test_run_stratus_refuses_a_fault_by_its_scope(tmp_path, monkeypatch):
    """STS1: the Stratus scope runs techniques only — a kind: fault that got past authoring is
    refused at the run too, before any phase."""
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    out, calls = _run_dedicated(tmp_path, _scenario(kind="fault"))
    assert out.refused and "fault" in out.error
    assert calls == []


def test_dry_run_display_says_the_stratus_scope(tmp_path, monkeypatch, capsys):
    """STS1: the dry run says the guard a real run passes first — the dedicated subscription, or
    why it refuses."""
    import yaml
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1651", "engine": "stratus",
        "engine_ref": TID, "target": {"type": "azure_control_plane"},
        "detection": {"timeout": "300s"},
    }), encoding="utf-8")
    Engine(dry_run=True).run(str(path), skip_confirm=True)
    out = capsys.readouterr().out
    assert SUB_SCOPE in out and "subscription refused" not in out
    monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION")
    Engine(dry_run=True).run(str(path), skip_confirm=True)
    out = capsys.readouterr().out
    assert "subscription refused" in out and "EREGION_STRATUS_SUBSCRIPTION" in out


class _NoExecutorBuilt:
    def __init__(self, *a, **k):
        raise AssertionError("no executor is built for a run without a detonator")


@pytest.mark.parametrize("directory", [False, True])
def test_a_stratus_run_without_a_detonator_is_refused_before_any_cloud_call(
        tmp_path, monkeypatch, directory):
    """STG1 (#1980), point 4: a real run (no executor injected) without EREGION_STRATUS_IPC — a
    plain `annatar run`, a request, a campaign, the drill — is refused by the engine before any
    cloud call: no executor built, no exercise window, no phase. Its reason says why."""
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    monkeypatch.delenv("EREGION_STRATUS_IPC", raising=False)
    monkeypatch.setattr("annatar.executors.stratus_host.StratusExecutor", _NoExecutorBuilt)
    if directory:
        for k, v in DIR_ENV.items():
            monkeypatch.setenv(k, v)
        _, r, _ = _fake_dir_executor(tmp_path)
        scenario = _dir_scenario()
    else:
        _, r, _ = _fake_executor(tmp_path)
        scenario = _scenario()
    out = Engine()._run_stratus(scenario, "20260101T000040Z", _session(tmp_path), r)
    assert out.refused and "detonator" in out.error and "EREGION_STRATUS_IPC" in out.error
    assert not (tmp_path / "exercises").exists()      # no exercise window opened
    assert not (tmp_path / "runs").exists()           # no report, no signal: nothing played


def test_run_stratus_cycle_cleans_up_when_warmup_fails(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake, r, calls = _fake_executor(tmp_path, warmup_raises=True)
    with pytest.raises(RuntimeError, match="warmup failed"):
        Engine()._run_stratus_cycle(_scenario(), fake, "20260101T000012Z", r)
    assert "cleanup" in calls                     # a half-provisioned warmup is still cleaned
    assert "revert" not in calls and "detonate" not in calls   # never revert without a detonation
    rpt = _report(tmp_path)
    assert rpt["checks"]["warmup"] == "ERROR"     # the failed phase, labelled right


def test_executor_reverifies_binary_before_each_phase(tmp_path, federated):
    binary, digest = _fake_binary(tmp_path)
    r = resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=_catalog())
    ex = StratusExecutor(r, _session(tmp_path), target=SUB_SCOPE, run=_ok_run())
    ex._detonate = ex.run_subprocess                 # the loopback detonator (STG1)
    binary.write_bytes(b"swapped-after-resolve\n")   # tampered between resolve and the phase
    with pytest.raises(RuntimeError, match="binary changed"):
        ex.detonate()


# ── Authoring + dispatch surface ──────────────────────────────────────────────────────

def test_known_engines_has_stratus():
    assert "stratus" in KNOWN_ENGINES


def test_parser_accepts_a_stratus_scenario(tmp_path):
    import yaml
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1651", "engine": "stratus",
        "engine_ref": TID,
        "target": {"type": "azure_subscription", "resource_group": "rg-celebrimbor"},
    }), encoding="utf-8")
    assert ScenarioParser().validate(str(path)).valid


def test_parser_refuses_a_stratus_scenario_without_engine_ref(tmp_path):
    import yaml
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1651", "engine": "stratus",
        "target": {"type": "azure_subscription", "resource_group": "rg-celebrimbor"},
    }), encoding="utf-8")
    result = ScenarioParser().validate(str(path))
    assert not result.valid and any("engine_ref" in e for e in result.errors)


def test_dry_run_display_shows_the_cycle(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    import yaml
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1651", "engine": "stratus",
        "engine_ref": TID,
        "target": {"type": "azure_control_plane"},
        "detection": {"timeout": "300s"},
    }), encoding="utf-8")
    Engine(dry_run=True).run(str(path), skip_confirm=True)
    out = capsys.readouterr().out
    assert TID in out and "warmup" in out and "detonate" in out


# ── #819, FIC1 (#2084): the shipped FIC scenario, planned and refused; stratus authoring ────

FIC_SCENARIO = (
    Path(__file__).resolve().parents[2]
    / "annatar/scenarios/azure/managed-identity-federated-credential.yaml"
)


def test_fic_identity_scenario_is_valid_and_planned_in_the_catalog():
    """#819, FIC1 (#2084): the shipped FIC scenario still loads and names the catalog's
    control-plane identity technique — but the closed role cannot play it (no ManagedIdentity,
    Storage nor Authorization action; its warmup assigns a directory role): its entry is
    ``planned``, off the allow-list, and the dry run says why a run would refuse it. Its Graph
    probe is gone (wrong since R2a, stratus-cible.md § 5)."""
    from annatar.campaign.catalog import load_catalog
    result = ScenarioParser().validate(str(FIC_SCENARIO))
    assert result.valid, result.errors
    scenario = ScenarioParser().load(str(FIC_SCENARIO))
    assert scenario.engine == "stratus"
    assert scenario.engine_ref == FIC
    assert scenario.target.get("type") != "azure_vm" and "vm_name" not in scenario.target
    assert FIC not in allowed_techniques()
    d = describe(FIC)
    assert d["ttp"] == "T1098"
    assert d["status"] == "planned"
    assert "has status 'planned' in the catalog" in d["refused"]
    assert d["graph_probe"] is None
    [entry] = [e for e in load_catalog().values() if e.get("engine_ref") == FIC]
    assert "graph_probe" not in entry
    # the description says it is planned, never the playable identity card of the 0.6.0
    assert "planned" in scenario.description and "carte d'identité" not in scenario.description
    # grounding for the purple loop, kept for the day a dedicated lot makes it playable
    assert scenario.detection_hints.get("log_source") == "azure_activity"


def test_the_shipped_fic_scenario_is_refused_by_its_status_before_any_cloud_call(
        tmp_path, monkeypatch):
    """FIC1 (#2084): the shipped scenario, through the REAL catalog, is refused by its status at
    the resolve — the path ``make orodruin-stratus`` takes (the engine's ``annatar run`` and the
    detonator's ``main`` both resolve first) — before the binary is read, before Orodruin is
    armed, before any executor is built, any window opened or any process started."""
    import subprocess

    from annatar.executors import stratus_host
    from annatar.runner import engine as engine_mod

    touched = []

    def never(what):
        def f(*a, **k):
            touched.append(what)
            raise AssertionError(f"{what} reached for a planned technique")
        return f

    monkeypatch.setattr(engine_mod, "arm", never("arm"))
    monkeypatch.setattr(engine_mod, "open_window", never("open_window"))
    monkeypatch.setattr(stratus_host, "StratusExecutor", never("StratusExecutor"))
    monkeypatch.setattr(subprocess, "run", never("subprocess.run"))
    monkeypatch.setattr(subprocess, "Popen", never("subprocess.Popen"))
    # a binary path that does not exist: the status refuses before the binary is even read
    monkeypatch.setenv("EREGION_STRATUS_BINARY", str(tmp_path / "absent" / "stratus"))
    monkeypatch.chdir(tmp_path)

    out = Engine().run(str(FIC_SCENARIO), skip_confirm=True)
    assert touched == []
    assert out.refused is True
    assert out.error.startswith("stratus: ") and "has status 'planned' in the catalog" in out.error
    # the detonator's resolve (make orodruin-stratus, its main) refuses the same, by its status
    with pytest.raises(StratusError, match="has status 'planned' in the catalog"):
        resolve(FIC, binary_path=tmp_path / "absent" / "stratus")


# ── RID2: the Entra ID directory identity scenario (the 0.6.0 identity card, directory side) ──

ENTRA_SP_SCENARIO = (
    Path(__file__).resolve().parents[2]
    / "annatar/scenarios/azure/backdoor-application-service-principal.yaml"
)


def test_entra_sp_scenario_is_valid_and_resolves_to_the_catalog():
    """RID2: the shipped backdoor-application-sp scenario loads, names the catalog's directory
    identity technique, and describes its cycle from the catalog alone (dry-run, no binary). Its
    target is the directory (entra_id) — no resource_group — and its grounding is Entra AuditLogs."""
    result = ScenarioParser().validate(str(ENTRA_SP_SCENARIO))
    assert result.valid, result.errors
    scenario = ScenarioParser().load(str(ENTRA_SP_SCENARIO))
    assert scenario.engine == "stratus"
    assert scenario.engine_ref == ENTRA_SP
    assert scenario.target.get("type") == "entra_id"
    assert "resource_group" not in scenario.target
    assert ENTRA_SP in allowed_techniques()
    d = describe(ENTRA_SP)
    assert d["ttp"] == "T1098.001"
    assert list(d["phases"]) == list(PHASES)
    # TEN2 (§ 4a): a directory technique runs in the dedicated throwaway tenant, where Orodruin
    # reads nothing — so it carries NO Graph probe (the initial state is "non vérifié").
    assert d["graph_probe"] is None
    # grounding for the purple loop: the Entra ID audit log Glorfindel's C2 detection anchors on
    assert scenario.detection_hints.get("log_source") == "AuditLogs"


def test_parser_accepts_an_entra_id_target_without_a_resource_group(tmp_path):
    """RID2: an entra_id target acts in the directory, not under a resource group — the parser
    requires no resource_group for it; nor for an azure_control_plane target (STS1: the dedicated
    Stratus subscription is its target). Every other target still names its group."""
    import yaml
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1098.001", "engine": "stratus",
        "engine_ref": ENTRA_SP,
        "target": {"type": "entra_id"},
    }), encoding="utf-8")
    assert ScenarioParser().validate(str(path)).valid
    # STS1: a control-plane target names no resource_group either
    path3 = tmp_path / "s3.yaml"
    path3.write_text(yaml.safe_dump({
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1098", "engine": "stratus",
        "engine_ref": FIC, "target": {"type": "azure_control_plane"},
    }), encoding="utf-8")
    assert ScenarioParser().validate(str(path3)).valid
    # any other target with no resource_group is still refused
    path2 = tmp_path / "s2.yaml"
    path2.write_text(yaml.safe_dump({
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1098", "engine": "stratus",
        "engine_ref": FIC, "target": {"type": "azure_subscription"},
    }), encoding="utf-8")
    assert any("resource_group" in e for e in ScenarioParser().validate(str(path2)).errors)


def _stratus_yaml(tmp_path, **over):
    import yaml
    data = {
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1133", "engine": "stratus",
        "engine_ref": BASTION,
        "target": {"type": "azure_control_plane"},
        "detection": {"hints": {"log_source": "azure_activity"}},
    }
    data.update(over)
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return str(path)


def test_stratus_scenario_on_a_vm_target_is_refused(tmp_path):
    """#819: a stratus scenario attacks the control plane, not a VM — a VM target (or a vm_name)
    is a misauthoring, refused at authoring before any run."""
    path = _stratus_yaml(
        tmp_path, target={"type": "azure_vm", "resource_group": "rg-celebrimbor"})
    result = ScenarioParser().validate(path)
    assert not result.valid and any("not a VM" in e for e in result.errors)
    # a vm_name on an otherwise control-plane target is refused too
    path2 = _stratus_yaml(
        tmp_path,
        target={"type": "azure_control_plane", "resource_group": "rg-celebrimbor",
                "vm_name": "vm-celebrimbor-gondolin"})
    assert any("not a VM" in e for e in ScenarioParser().validate(path2).errors)


def test_stratus_scenario_with_kind_fault_is_refused(tmp_path):
    """R2c pièce 4D: the stratus engine runs control-plane techniques, never a fault (that is
    Gothmog's engine) — a kind: fault routed through stratus is a misauthoring, refused at
    authoring before any run. A technique (and the absent default) stays valid."""
    result = ScenarioParser().validate(_stratus_yaml(tmp_path, kind="fault"))
    assert not result.valid and any("never a fault" in e for e in result.errors)
    assert ScenarioParser().validate(_stratus_yaml(tmp_path, kind="technique")).valid
    assert ScenarioParser().validate(_stratus_yaml(tmp_path)).valid


def test_the_engine_arms_for_stratus_only_for_a_stratus_scenario(tmp_path, monkeypatch):
    """#1003: the Annatar engine arms for_stratus iff the scenario's engine is stratus — a VM run
    never asks for the Stratus guarantees, a Stratus run always does. arm is spied; it returns
    passive so the run stops right after the arming."""
    import eregion_core.orodruin as orodruin
    from tests.unit.test_engine import EXFIL_YAML
    seen = []

    def spy_arm(run_id, injector, *a, for_stratus=False, **k):
        seen.append(for_stratus)
        return orodruin.Verdict(orodruin.PASSIVE, [orodruin._miss("net", "stop")], {}, []), None

    monkeypatch.setattr("annatar.runner.engine.arm", spy_arm)
    monkeypatch.setattr("annatar.engines.stratus.resolve", lambda *a, **k: object())
    monkeypatch.chdir(tmp_path)
    Engine().run(_stratus_yaml(tmp_path), skip_confirm=True)
    Engine().run(EXFIL_YAML, skip_confirm=True)
    assert seen == [True, False]   # Stratus run asks for the guarantees; a VM run does not


def test_the_engine_arms_for_directory_for_an_entra_scenario(tmp_path, monkeypatch):
    """TEN2 round-2/3: a directory scenario arms for_directory (the sandbox guarantee alone). The
    engine re-arms after the standard for_stratus call (a single arm call cannot carry for_directory
    without breaking the frozen V1/ORG1 anchors), so the LAST arming the run uses is the directory
    one — for_directory=True, for_stratus=False."""
    import eregion_core.orodruin as orodruin
    seen = []

    def spy_arm(run_id, injector, *a, for_stratus=False, for_directory=False, **k):
        seen.append((for_stratus, for_directory))
        return orodruin.Verdict(orodruin.PASSIVE, [orodruin._miss("net", "stop")], {}, []), None

    monkeypatch.setattr("annatar.runner.engine.arm", spy_arm)
    monkeypatch.setattr("annatar.engines.stratus.resolve",
                        lambda *a, **k: SimpleNamespace(technique_id=ENTRA_SP))
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)   # a valid dedicated tenant, so the pre-arm guard passes
    monkeypatch.chdir(tmp_path)
    Engine().run(_entra_yaml(tmp_path), skip_confirm=True)
    assert seen[-1] == (False, True)        # the run's arming is the directory one
    assert any(fd for _, fd in seen)        # a for_directory arming happened (the re-arm)


def test_stratus_authoring_checks_do_not_touch_other_engines(tmp_path):
    """#819: the authoring checks are stratus-only — a local-script scenario with a VM target and
    no detection hints stays valid."""
    import yaml
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": "1", "name": "s", "description": "d", "mitre": "T1136.001",
        "target": {"type": "azure_vm", "resource_group": "rg-celebrimbor",
                   "vm_name": "vm-celebrimbor-gondolin"},
        "steps": [{"name": "x", "action": "run_script_on_vm", "script": "scripts/vm/x.sh"}],
    }), encoding="utf-8")
    assert ScenarioParser().validate(path).valid


# ── R2c pièce 4 (sidecar) : le moteur délègue la détonation, le détonateur la joue ────

def _write_json(path: Path, obj: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    tmp.replace(path)


def test_run_phase_delegates_the_subprocess_to_the_detonator_when_set(tmp_path):
    """R2c pièce 4 (sidecar): with a detonate hook, run_phase delegates the raw subprocess — it is
    never run on the bridge (where the IMDS is reachable) — while the journal stays on the engine."""
    seen = []

    def detonate(name):
        seen.append(name)
        return ("ok", "", 0)

    def run(*a, **k):        # the local subprocess must NOT run when a detonator is set
        raise AssertionError("the subprocess must not run on the bridge when a detonator is set")

    session = _session(tmp_path)
    ex = _executor(tmp_path, session=session, run=run, detonate=detonate)
    for name in PHASES:
        ex.run_phase(name)
    assert seen == list(PHASES)                         # every phase went to the detonator
    assert session.calls == len(PHASES)                 # and each was still journaled on the engine
    ex.close()


def test_run_phase_raises_when_the_detonator_reports_a_failure(tmp_path):
    """R2c pièce 4: a non-zero return code from the detonator is a failed phase, never swallowed."""
    def detonate(name):
        return ("", "stratus: boom", 2)

    ex = _executor(tmp_path, session=_session(tmp_path), detonate=detonate)
    with pytest.raises(RuntimeError, match="exited 2"):
        ex.warmup()
    ex.close()


def test_the_sidecar_protocol_round_trips_each_phase():
    """R2c pièce 4: the engine's delegate and the detonator's loop exchange one phase at a time
    through the shared directory — the detonator runs the phase and answers, paired by id."""
    with tempfile.TemporaryDirectory() as d:
        calls = []

        def run_one(phase):
            calls.append(phase)
            return (f"ran {phase}", "", 0)

        t = threading.Thread(target=serve,
                             kwargs=dict(ipc_dir=d, run_one=run_one, poll=0.01, max_idle_s=5))
        t.start()
        try:
            detonate = ipc_detonate(d, timeout=5, poll=0.01)
            assert detonate("warmup") == ("ran warmup", "", 0)
            assert detonate("detonate") == ("ran detonate", "", 0)
            assert calls == ["warmup", "detonate"]
        finally:
            detonate.stop()
            t.join(timeout=5)
        assert not t.is_alive()                          # __stop__ ended the loop


def test_the_detonator_stops_only_on_the_stop_sentinel():
    """R2c pièce 4: the loop ends on __stop__; a real phase is served (its result written), never
    mistaken for a stop."""
    with tempfile.TemporaryDirectory() as d:
        dp = Path(d)
        _write_json(dp / "request.json", {"id": 3, "phase": "warmup"})
        serve(d, lambda name: (f"ran {name}", "", 0), poll=0.0, max_idle_s=0.0)
        resp = json.loads((dp / "response.json").read_text(encoding="utf-8"))
        assert resp == {"id": 3, "stdout": "ran warmup", "stderr": "", "rc": 0}


def test_the_detonator_reports_a_crashing_phase_as_a_failure():
    """R2c pièce 4: a crash inside the detonator is a failed phase (rc=1 with the reason), never a
    hang and never a silent success — the engine must see the failure."""
    with tempfile.TemporaryDirectory() as d:
        dp = Path(d)
        _write_json(dp / "request.json", {"id": 7, "phase": "warmup"})

        def run_one(_):
            raise RuntimeError("boom")

        serve(d, run_one, poll=0.0, max_idle_s=0.0)      # process the one request, then idle-exit
        resp = json.loads((dp / "response.json").read_text(encoding="utf-8"))
        assert resp["id"] == 7 and resp["rc"] == 1 and "boom" in resp["stderr"]


def test_the_detonator_clears_the_request_before_it_answers():
    """R2c pièce 4 (sidecar): serve unlinks the request BEFORE writing the response. The engine
    writes the next phase's request as soon as it sees a response, so a trailing unlink could
    otherwise delete that freshly-written next request — a cross-process race that hangs the run."""
    import annatar.executors.stratus_detonator as det
    with tempfile.TemporaryDirectory() as d:
        dp = Path(d)
        _write_json(dp / "request.json", {"id": 1, "phase": "warmup"})
        seen = {}
        real_write = det._atomic_write

        def spy(path, obj):
            if Path(path).name == "response.json":          # at the moment the answer is written,
                seen["req_present"] = (dp / "request.json").exists()   # the request must be gone
            real_write(path, obj)

        det._atomic_write = spy
        try:
            det.serve(d, lambda name: ("ok", "", 0), poll=0.0, max_idle_s=0.0)
        finally:
            det._atomic_write = real_write
        assert seen.get("req_present") is False   # unlinked before the response — no next-request clobber


def test_the_delegate_ignores_a_response_for_another_phase():
    """R2c pièce 4: the id pairs a response to its request — a stale answer from another phase is
    never taken for this one (it keeps waiting, then times out)."""
    with tempfile.TemporaryDirectory() as d:
        dp = Path(d)

        def sleep(_):                                    # a stale answer keeps reappearing
            _write_json(dp / "response.json",
                        {"id": 999, "phase": "x", "stdout": "stale", "stderr": "", "rc": 0})

        detonate = ipc_detonate(d, timeout=0.2, poll=0.01, sleep=sleep)
        with pytest.raises(RuntimeError, match="did not answer"):
            detonate("warmup")


def test_the_delegate_raises_when_the_detonator_never_answers():
    """R2c pièce 4: a detonator that never answers is a timeout, never a silent success — a hung
    phase must not pass for a clean one."""
    with tempfile.TemporaryDirectory() as d:
        detonate = ipc_detonate(d, timeout=0.2, poll=0.01)
        with pytest.raises(RuntimeError, match="did not answer"):
            detonate("warmup")


def test_the_phase_delegate_is_built_only_with_an_ipc_dir():
    """R2c pièce 4 (sidecar): the engine builds a detonator delegate only when EREGION_STRATUS_IPC
    names the shared directory (the real run, from the Makefile); without it there is no delegate,
    and no phase runs at all (STG1: the engine and the executor refuse)."""
    from annatar.runner.engine import _stratus_detonate_from_env
    assert _stratus_detonate_from_env({}) is None
    assert _stratus_detonate_from_env({"EREGION_STRATUS_IPC": ""}) is None
    delegate = _stratus_detonate_from_env({"EREGION_STRATUS_IPC": "/run/stratus-ipc"})
    assert callable(delegate) and callable(delegate.stop)


# ── IPC1 (#1981) : le détonateur ne joue que la suite du run, et la journalise ─────────

def _serve_once(d: Path, requests: list[dict], run_one=None, *, clock=lambda: "T") -> tuple[list, list, list]:
    """Each request served in turn by ONE detonator loop (its sequence kept across them), as the
    engine would send them: the responses, the phases run, the journal lines."""
    import annatar.executors.stratus_detonator as det
    ran, lines, answers = [], [], []
    pending = iter(requests)

    def run(phase):
        ran.append(phase)
        return (f"ran {phase}", "", 0) if run_one is None else run_one(phase)

    def sleep(_):                     # between two polls: take the answer, send the next request
        if (d / "response.json").exists():
            answers.append(json.loads((d / "response.json").read_text(encoding="utf-8")))
            (d / "response.json").unlink()
        nxt = next(pending, None)
        _write_json(d / "request.json", nxt if nxt is not None else {"phase": det.STOP})

    sleep(0)
    det.serve(d, run, poll=0.0, sleep=sleep, max_idle_s=60, journal=lines.append, clock=clock)
    return answers, ran, lines


def test_the_detonator_plays_the_cycle_in_its_order(tmp_path):
    answers, ran, lines = _serve_once(tmp_path, [{"id": i, "phase": p} for i, p in enumerate(PHASES, 1)])
    assert ran == list(PHASES)
    assert [a["rc"] for a in answers] == [0, 0, 0, 0]
    assert lines == [f"T detonator request={i} phase=\"{p}\" rc=0" for i, p in enumerate(PHASES, 1)] + [
        "T detonator request=null stop"]


@pytest.mark.parametrize("requests, refused, why", [
    ([{"id": 1, "phase": "detonate"}], "detonate", "detonate only after a warmup that passed"),
    ([{"id": 1, "phase": "revert"}], "revert", "revert only after a detonate that passed"),
    ([{"id": 1, "phase": "warmup"}, {"id": 2, "phase": "warmup"}], "warmup", "already played in this run"),
    ([{"id": 1, "phase": "warmup"}, {"id": 2, "phase": "detonate"}, {"id": 3, "phase": "detonate"}],
     "detonate", "already played in this run"),
    ([{"id": 1, "phase": "warmup"}, {"id": 2, "phase": "cleanup"}, {"id": 3, "phase": "detonate"}],
     "detonate", "the run is over (cleanup played)"),
    ([{"id": 1, "phase": "cleanup"}, {"id": 2, "phase": "warmup"}], "warmup", "the run is over (cleanup played)"),
    ([{"id": 1, "phase": "warmup"}, {"id": 2, "phase": "revert"}], "revert", "revert only after a detonate that passed"),
    ([{"id": 1, "phase": "status"}], "status", "not a phase of the cycle"),
    ([{"id": 1, "phase": None}], None, "not a phase of the cycle"),
])
def test_a_request_off_the_sequence_is_refused_answered_and_journaled(tmp_path, requests, refused, why):
    answers, ran, lines = _serve_once(tmp_path, requests)
    last = answers[-1]
    assert last["id"] == requests[-1]["id"] and last["rc"] == 3            # answered, never a silence
    assert last["stdout"] == "" and last["stderr"] == f"detonator refused phase {json.dumps(refused)}: {why}"
    assert ran.count(refused) == sum(1 for r in requests[:-1] if r["phase"] == refused)   # never run
    assert f"T detonator request={requests[-1]['id']} phase={json.dumps(refused)} refused: {why}" in lines


def test_a_phase_that_failed_is_never_played_again_nor_followed(tmp_path):
    """A warmup that failed: the engine jumps to cleanup; a detonate (or a second warmup) is refused."""
    answers, ran, lines = _serve_once(
        tmp_path, [{"id": 1, "phase": "warmup"}, {"id": 2, "phase": "warmup"},
                   {"id": 3, "phase": "detonate"}, {"id": 4, "phase": "cleanup"}],
        run_one=lambda p: ("", "boom", 1 if p == "warmup" else 0))
    assert ran == ["warmup", "cleanup"]
    assert [a["rc"] for a in answers] == [1, 3, 3, 0]
    assert lines[0] == 'T detonator request=1 phase="warmup" rc=1'


def test_a_crashed_phase_is_journaled_and_counts_as_played(tmp_path):
    def run_one(phase):
        raise RuntimeError("secret detail from the phase")
    answers, ran, lines = _serve_once(tmp_path, [{"id": 1, "phase": "warmup"}, {"id": 2, "phase": "warmup"}],
                                      run_one=run_one)
    assert [a["rc"] for a in answers] == [1, 3]
    assert lines[0] == 'T detonator request=1 phase="warmup" rc=1 crashed: RuntimeError'
    assert "secret detail" not in "\n".join(lines)


def test_a_request_that_is_not_an_object_is_refused_not_a_crash(tmp_path):
    answers, ran, lines = _serve_once(tmp_path, [["warmup"], {"id": 2, "phase": "warmup"}])
    assert answers[0] == {"id": None, "stdout": "", "rc": 3,
                          "stderr": "detonator refused phase null: not a request (a JSON object)"}
    assert ran == ["warmup"] and answers[1]["rc"] == 0                  # the loop goes on
    assert lines[0] == "T detonator request=null phase=null refused: not a request (a JSON object)"


def test_the_journal_carries_nothing_stratus_printed(tmp_path):
    out = "Terraform said: subscription 00000000-0000-0000-0000-000000000000 token=abc"
    answers, ran, lines = _serve_once(tmp_path, [{"id": 1, "phase": "warmup"}],
                                      run_one=lambda p: (out, "an error on stderr", 0))
    # the engine still gets it — its credential masked first (SRX1, #2148)
    assert answers[0]["stdout"] == out.replace("token=abc", "token=[masked]")
    assert lines[0] == 'T detonator request=1 phase="warmup" rc=0'
    assert "Terraform" not in "\n".join(lines) and "stderr" not in "\n".join(lines)


def test_a_forged_id_or_phase_never_forges_a_journal_line(tmp_path):
    forged = "warmup\nT detonator request=9 phase=\"detonate\" rc=0\x1b[2J"
    answers, ran, lines = _serve_once(tmp_path, [{"id": "x\ny\x07" * 40, "phase": forged}])
    assert ran == [] and answers[0]["rc"] == 3
    assert len(lines) == 2 and "\n" not in lines[0] and "\x1b" not in lines[0] and "\x07" not in lines[0]
    assert lines[0].endswith("refused: not a phase of the cycle")
    assert "\x1b" not in answers[0]["stderr"] and "\n" not in answers[0]["stderr"]


def test_the_journal_is_written_in_the_box_and_on_stdout(tmp_path, capsys):
    """By default the journal is the box's detonator.log (the Makefile shows it, then removes the
    box) and the container's standard output."""
    import annatar.executors.stratus_detonator as det
    _write_json(tmp_path / "request.json", {"id": 4, "phase": "detonate"})
    det.serve(tmp_path, lambda p: ("", "", 0), poll=0.0, max_idle_s=0.0, clock=lambda: "2026-12-16T00:00:00Z")
    line = '2026-12-16T00:00:00Z detonator request=4 phase="detonate" refused: detonate only after a warmup that passed'
    assert (tmp_path / "detonator.log").read_text(encoding="utf-8") == line + "\n"
    assert capsys.readouterr().out == line + "\n"


def test_a_journal_that_cannot_be_written_never_stops_a_phase(tmp_path, capsys):
    import annatar.executors.stratus_detonator as det
    (tmp_path / "detonator.log").mkdir()                     # unwritable as a file
    _write_json(tmp_path / "request.json", {"id": 1, "phase": "warmup"})
    det.serve(tmp_path, lambda p: ("ok", "", 0), poll=0.0, max_idle_s=0.0, clock=lambda: "T")
    assert json.loads((tmp_path / "response.json").read_text(encoding="utf-8"))["rc"] == 0
    assert 'request=1 phase="warmup" rc=0' in capsys.readouterr().out


def test_a_broken_stdout_never_loses_the_answer(tmp_path, monkeypatch):
    import builtins
    import annatar.executors.stratus_detonator as det

    def broken(*args, **kwargs):
        raise BrokenPipeError("stdout closed")
    monkeypatch.setattr(builtins, "print", broken)
    _write_json(tmp_path / "request.json", {"id": 1, "phase": "warmup"})
    det.serve(tmp_path, lambda p: ("ok", "", 0), poll=0.0, max_idle_s=0.0, clock=lambda: "T")
    assert json.loads((tmp_path / "response.json").read_text(encoding="utf-8"))["rc"] == 0
    assert 'request=1 phase="warmup" rc=0' in (tmp_path / "detonator.log").read_text(encoding="utf-8")

def _engine_through_the_box(tmp_path, monkeypatch, run_one):
    """A run of the cycle from end to end: the engine (Engine._run_stratus_cycle, a real
    StratusExecutor) delegates each phase through the box to a detonator loop in a thread."""
    monkeypatch.chdir(tmp_path)
    box = tmp_path / "box"
    lines: list = []
    t = threading.Thread(target=serve, kwargs=dict(ipc_dir=box, run_one=run_one, poll=0.01,
                                                   max_idle_s=10, journal=lines.append))
    t.start()
    delegate = ipc_detonate(box, timeout=10, poll=0.01)
    ex = _executor(tmp_path, session=_session(tmp_path), get=lambda path: {"value": []},
                   detonate=delegate)
    try:
        try:
            Engine()._run_stratus_cycle(_scenario(), ex, "20261216T000000Z", ex.resolved)
        except RuntimeError:
            pass
    finally:
        delegate.stop()
        t.join(timeout=10)
        ex.close()
    assert not t.is_alive()
    return lines


def test_a_normal_run_goes_through_the_box_from_end_to_end(tmp_path, monkeypatch, federated):
    ran: list = []

    def run_one(phase):
        ran.append(phase)
        return (f"ran {phase}", "", 0)

    lines = _engine_through_the_box(tmp_path, monkeypatch, run_one)
    assert ran == ["warmup", "detonate", "revert", "cleanup"]
    assert [ln.rsplit(" ", 1)[-1] for ln in lines] == ["rc=0"] * 4 + ["stop"]
    assert not any("refused" in ln for ln in lines)          # the engine's sequence is the detonator's
    assert _report(tmp_path)["result"] == "PASS"


def test_a_failed_detonate_jumps_to_cleanup_through_the_box(tmp_path, monkeypatch, federated):
    ran: list = []

    def run_one(phase):
        ran.append(phase)
        return ("", "boom", 1 if phase == "detonate" else 0)

    lines = _engine_through_the_box(tmp_path, monkeypatch, run_one)
    assert ran == ["warmup", "detonate", "cleanup"]           # no revert after a failed detonate
    assert not any("refused" in ln for ln in lines)
    assert _report(tmp_path)["result"] == "FAIL"
