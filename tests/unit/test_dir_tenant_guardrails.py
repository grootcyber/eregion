"""TEN2b (#857) — le tenant de test DÉDIÉ des techniques d'annuaire, un module Terraform à part
(infra/dir-tenant), lu comme texte, et ses cibles Make, jouées contre un faux terraform.

Pourquoi un module à part (décision de Jonathan, 01/12) : le tenant dédié vit sous un compte Microsoft
séparé, aucune identité n'a accès aux deux tenants ; TEN2 avait posé ses ressources dans Orodruin
(fournisseurs alias dir_tenant), un apply aurait dû s'authentifier aux deux. Invariant par invariant
(docs/design/tenant-test-annuaire.md ; infra/dir-tenant/tests/dir_tenant.tftest.hcl les éprouve par un
vrai plan contre de faux fournisseurs) :

- les validations des variables refusent, avant toute configuration de fournisseur, un identifiant
  vide ou pas un GUID (aucun défaut, TEN2c) ;
- la garde refuse, au plan : un tenant pas un GUID (redit), le tenant dédié égal au réel, une session
  authentifiée ailleurs que dans le tenant dédié (la fenêtre A), un abonnement d'un autre tenant ;
  chaque ressource en dépend ;
- G-T2 : un groupe qui ne porte que le workspace, francecentral ; G-T4 : AuditLogs, SignInLogs éteint ;
- G-T3 : l'application native, la partie PUBLIQUE de son certificat (jamais de clé privée), une
  attribution de rôle de Graph par permission listée (le consentement) ;
- G-T5 : la délégation Lighthouse (définition sur l'abonnement, affectation sur le groupe du workspace,
  Log Analytics Reader seul, le tenant réel gestionnaire) ;
- G-T6 : des identités synthétiques natives, aucune B2B, posées seulement avec un mot de passe hors dépôt ;
- les sorties du contrat de TEN3 ; l'état et les vrais tfvars ignorés par git ; Orodruin n'en garde rien ;
- les cibles make refusent, avant tout terraform, un identifiant de la fenêtre A, une session az par
  défaut, un identifiant absent, un certificat qui porte une clé.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_MODULE = ROOT / "infra" / "dir-tenant"
_OROD = ROOT / "infra" / "orodruin"
_MAIN = (_MODULE / "main.tf").read_text(encoding="utf-8")
_VARIABLES = (_MODULE / "variables.tf").read_text(encoding="utf-8")
_WORKSPACE = (_MODULE / "workspace.tf").read_text(encoding="utf-8")
_INJECTOR = (_MODULE / "injector.tf").read_text(encoding="utf-8")
_LIGHTHOUSE = (_MODULE / "lighthouse.tf").read_text(encoding="utf-8")
_SEED = (_MODULE / "seed.tf").read_text(encoding="utf-8")
_OUTPUTS = (_MODULE / "outputs.tf").read_text(encoding="utf-8")
_EXAMPLE = (_MODULE / "dir_tenant.auto.tfvars.example").read_text(encoding="utf-8")
_ALL_TF = "\n".join(p.read_text(encoding="utf-8") for p in sorted(_MODULE.glob("*.tf")))
_MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
_FIXTURE_CERT = _MODULE / "tests" / "fixtures" / "dir_client.crt"

# Log Analytics Reader (rôle intégré) — et rien d'autre (§ 5).
LOG_ANALYTICS_READER = "73c42c96-874c-492b-b04d-ab87d138a893"
# Le minimum supposé du warmup ; l'élargir est la mesure du banc.
DEFAULT_PERMISSIONS = '["Application.ReadWrite.OwnedBy", "RoleManagement.ReadWrite.Directory"]'


def _block(source: str, header: str) -> str:
    """Le corps d'un bloc HCL `resource/provider/variable "<header>"` — accolades équilibrées."""
    start = source.index(header)
    depth = 0
    opened = False
    for i in range(start, len(source)):
        c = source[i]
        if c == "{":
            depth += 1
            opened = True
        elif c == "}":
            depth -= 1
            if opened and depth == 0:
                return source[start : i + 1]
    raise AssertionError(f"bloc non terminé : {header}")


def _var_default(name: str) -> str:
    block = _block(_VARIABLES, f'variable "{name}"')
    m = re.search(r"default\s*=\s*(.+)", block)
    assert m, f"{name} n'a pas de default"
    return m.group(1).strip()


def _resources(source: str) -> list[tuple[str, str]]:
    return re.findall(r'^resource\s+"([^"]+)"\s+"([^"]+)"', source, re.MULTILINE)


# ── Un module racine à part, les fournisseurs et le verrou d'Orodruin ───────────────────────────


def test_the_module_requires_the_same_providers_as_orodruin():
    oro = (_OROD / "main.tf").read_text(encoding="utf-8")
    for prov, version in (("hashicorp/azurerm", "~> 4.0"), ("hashicorp/azuread", "~> 3.0")):
        pattern = rf'source\s*=\s*"{re.escape(prov)}"\s*\n\s*version\s*=\s*"{re.escape(version)}"'
        assert re.search(pattern, _MAIN), prov
        assert re.search(pattern, oro), prov
    # Pas de nouveau fournisseur : ni tls (jamais de clé tirée ici), ni azapi, ni random.
    assert set(re.findall(r'source\s*=\s*"([\w-]+/[\w-]+)"', _ALL_TF)) == {"hashicorp/azurerm", "hashicorp/azuread"}


def test_the_lock_repeats_orodruins_entries_exactly():
    def entries(path: Path) -> dict[str, str]:
        text = path.read_text(encoding="utf-8")
        return dict(re.findall(r'(provider "registry\.terraform\.io/[^"]+") \{(.*?)\n\}', text, re.S))
    mine, oro = entries(_MODULE / ".terraform.lock.hcl"), entries(_OROD / ".terraform.lock.hcl")
    assert set(mine) == {'provider "registry.terraform.io/hashicorp/azurerm"',
                         'provider "registry.terraform.io/hashicorp/azuread"'}
    for name, body in mine.items():
        assert body == oro[name], name


def test_the_providers_target_the_dedicated_tenant_only():
    for prov in ("azurerm", "azuread"):
        block = _block(_MAIN, f'provider "{prov}"')
        assert "alias" not in block
        # TEN2c : le tenant dédié tel quel, sans repli sur null (un tenant vide aurait configuré le
        # fournisseur sur le tenant de la session az, avant la garde).
        assert re.search(r"\n  tenant_id\s*=\s*var\.dir_tenant_id\n", block), prov
        assert "null" not in block and "?" not in block, prov
        assert "real_tenant_id" not in block       # le tenant réel n'est jamais appelé
    assert "subscription_id = var.dir_subscription_id" in _block(_MAIN, 'provider "azurerm"')


_GUID_RE = '"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"'


@pytest.mark.parametrize("name", ["dir_tenant_id", "real_tenant_id", "dir_subscription_id", "watch_principal_id"])
def test_the_identifiers_are_required_guids(name):
    # TEN2c : aucun défaut (ni "" ni null), et une validation qui exige un GUID — elle s'évalue avant la
    # configuration des fournisseurs ; le vide n'est plus une valeur admise.
    block = _block(_VARIABLES, f'variable "{name}"')
    assert re.search(r"^\s*default\s*=", block, re.MULTILINE) is None, name
    assert re.search(r"nullable\s*=\s*false", block), name
    assert f"    condition     = can(regex({_GUID_RE}, var.{name}))\n" in block, name
    assert '== ""' not in block, name


def test_the_providers_register_three_resource_providers_and_nothing_else():
    block = _block(_MAIN, 'provider "azurerm"')
    assert 'resource_provider_registrations = "none"' in block
    assert ('resource_providers_to_register  = ["Microsoft.OperationalInsights", "Microsoft.Insights", '
            '"Microsoft.ManagedServices"]') in block


# ── La garde : une precondition (pas un check), dont dépend chaque ressource ──────────────────────


def _guard() -> str:
    return _block(_MAIN, 'resource "terraform_data" "dir_tenant_guard"')


def test_the_guard_requires_two_guid_tenants():
    guard = _guard()
    assert "check " not in _MAIN                  # un check n'avertit que
    assert "can(regex(local.guid, var.dir_tenant_id)) && can(regex(local.guid, var.real_tenant_id))" in guard


def test_the_guard_refuses_the_real_tenant():
    assert "condition     = lower(var.dir_tenant_id) != lower(var.real_tenant_id)" in _guard()


def test_the_guard_refuses_a_session_of_another_tenant():
    guard = _guard()
    for source in ("azuread_client_config", "azurerm_client_config"):
        assert f"condition     = lower(data.{source}.current.tenant_id) == lower(var.dir_tenant_id)" in guard, source


def test_the_guard_refuses_a_subscription_of_another_tenant():
    assert "condition     = lower(data.azurerm_subscription.current.tenant_id) == lower(var.dir_tenant_id)" in _guard()


def test_every_resource_depends_on_the_guard():
    found = 0
    for path in sorted(_MODULE.glob("*.tf")):
        text = path.read_text(encoding="utf-8")
        for rtype, rname in _resources(text):
            if rtype == "terraform_data":
                continue
            found += 1
            block = _block(text, f'resource "{rtype}" "{rname}"')
            assert re.search(r"depends_on\s*=\s*\[terraform_data\.dir_tenant_guard\]", block), f"{rtype}.{rname}"
    assert found >= 10


# ── G-T2, G-T4 : le groupe du workspace, le workspace, le diagnostic d'Entra ID ──────────────────


def test_the_workspace_lives_alone_in_its_group_in_francecentral():
    assert _var_default("location") == '"francecentral"'
    ws = _block(_WORKSPACE, 'resource "azurerm_log_analytics_workspace" "audit"')
    assert "resource_group_name = azurerm_resource_group.audit.name" in ws
    assert "location            = var.location" in ws
    # Le seul occupant du groupe délégué : aucune autre ressource du module n'y vit.
    assert _ALL_TF.count("azurerm_resource_group.audit.name") == 1


def test_the_entra_diagnostic_routes_audit_logs_to_the_workspace():
    block = _block(_WORKSPACE, 'resource "azurerm_monitor_aad_diagnostic_setting" "audit"')
    assert "log_analytics_workspace_id = azurerm_log_analytics_workspace.audit.id" in block
    assert re.search(r'\n  enabled_log \{\n    category = "AuditLogs"\n  \}', block)


def test_sign_in_logs_are_off_by_default():
    # Entra ID Free ne les exporte pas : le diagnostic serait refusé.
    assert _var_default("sign_in_logs_enabled") == "false"
    block = _block(_WORKSPACE, 'resource "azurerm_monitor_aad_diagnostic_setting" "audit"')
    assert 'for_each = var.sign_in_logs_enabled ? ["SignInLogs"] : []' in block


# ── G-T3 : l'application native, son certificat public, le consentement ─────────────────────────


def test_the_injector_is_a_single_tenant_application_without_secret():
    app = _block(_INJECTOR, 'resource "azuread_application" "injector"')
    assert 'sign_in_audience = "AzureADMyOrg"' in app
    assert "owners" not in app
    kinds = {rtype for rtype, _ in _resources(_ALL_TF)}
    for forbidden in ("azuread_application_password", "azuread_service_principal_password",
                      "tls_private_key", "azuread_application_federated_identity_credential"):
        assert forbidden not in kinds, forbidden
    # IR1cc : un rôle d'annuaire et son attribution, une attribution de rôle Azure — d'identity seul
    # (test_identity_holds_exactly_its_rights).
    assert kinds == {"terraform_data", "azurerm_resource_group", "azurerm_log_analytics_workspace",
                     "azurerm_monitor_aad_diagnostic_setting", "azuread_application", "azuread_service_principal",
                     "azuread_application_certificate", "azuread_app_role_assignment", "azurerm_lighthouse_definition",
                     "azurerm_lighthouse_assignment", "azuread_user", "azuread_group", "azuread_directory_role",
                     "azuread_directory_role_assignment", "azurerm_role_assignment"}


def test_the_certificate_is_its_public_part_only():
    assert "client_certificate = sensitive(try(file(pathexpand(var.client_certificate_path)), \"\"))" in _INJECTOR
    cert = _block(_INJECTOR, 'resource "azuread_application_certificate" "injector"')
    assert "value          = local.client_certificate" in cert
    assert 'type           = "AsymmetricX509Cert"' in cert
    # Un seul bloc CERTIFICATE, rien d'autre : une clé collée à côté arrête le plan.
    assert '"^\\\\s*-----BEGIN CERTIFICATE-----\\\\s+[A-Za-z0-9+/=\\\\s]+-----END CERTIFICATE-----\\\\s*$"' in cert
    # Une identité à durée courte : 91 jours au plus après le plan.
    assert 'timeadd(plantimestamp(), "2184h")) <= 0' in cert


def test_one_graph_assignment_per_listed_permission():
    assert _var_default("graph_app_permissions") == DEFAULT_PERMISSIONS
    block = _block(_INJECTOR, 'resource "azuread_app_role_assignment" "graph_write"')
    assert "for_each            = toset(var.graph_app_permissions)" in block
    assert "app_role_id         = data.azuread_service_principal.msgraph.app_role_ids[each.value]" in block
    assert "principal_object_id = azuread_service_principal.injector.object_id" in block
    assert "resource_object_id  = data.azuread_service_principal.msgraph.object_id" in block
    # Graph par son identifiant publié, jamais écrit en dur.
    assert 'result["MicrosoftGraph"]' in _INJECTOR


# ── G-T5 : la délégation Lighthouse ─────────────────────────────────────────────────────────────


def test_the_lighthouse_definition_grants_only_log_analytics_reader_on_the_subscription():
    block = _block(_LIGHTHOUSE, 'resource "azurerm_lighthouse_definition" "watch_reader"')
    assert f'role_definition_id     = "{LOG_ANALYTICS_READER}"' in block
    assert block.count("role_definition_id") == 1 and block.count("authorization {") == 1
    assert "eligible_authorization" not in block and "delegated_role_definition_ids" not in block
    # La définition sur l'ABONNEMENT du tenant dédié, jamais la ressource workspace (refusée à l'apply).
    assert 'scope      = "/subscriptions/${var.dir_subscription_id}"' in block
    # Le tenant gestionnaire : le réel, celui de la watch ; le principal : la watch.
    assert "managing_tenant_id = var.real_tenant_id" in block
    assert "principal_id           = var.watch_principal_id" in block


def test_the_lighthouse_assignment_scopes_to_the_workspace_group():
    block = _block(_LIGHTHOUSE, 'resource "azurerm_lighthouse_assignment" "watch_reader"')
    assert "scope                    = azurerm_resource_group.audit.id" in block
    assert block.count("precondition") == 2
    assert ('startswith(lower(azurerm_log_analytics_workspace.audit.id), '
            '"${lower(azurerm_resource_group.audit.id)}/providers/")') in block
    assert ('startswith(lower(azurerm_resource_group.audit.id), '
            '"/subscriptions/${lower(var.dir_subscription_id)}/resourcegroups/")') in block


def test_the_watch_principal_is_a_required_guid():
    block = _block(_VARIABLES, 'variable "watch_principal_id"')
    assert "default" not in block
    assert "can(regex(" in block and "var.watch_principal_id" in block


# ── G-T6 : les identités de test — synthétiques, natives, aucune B2B ────────────────────────────


def test_the_test_users_are_only_posed_with_an_out_of_repo_password():
    block = _block(_SEED, 'resource "azuread_user" "seed"')
    assert 'nonsensitive(var.seed_password != "")' in block
    assert "password            = var.seed_password" in block
    pw = _block(_VARIABLES, 'variable "seed_password"')
    assert re.search(r"sensitive\s*=\s*true", pw)
    assert _var_default("seed_password") == '""'


def test_the_test_users_are_synthetic_native_and_disabled():
    assert _var_default("seed_users") == '["eregion-test-alice", "eregion-test-bob"]'
    assert '"^eregion-test-[a-z0-9-]+$"' in _block(_VARIABLES, 'variable "seed_users"')
    assert _var_default("seed_accounts_enabled") == "false"
    # Le domaine initial du tenant dédié, lu d'Entra ID ; aucune invitation, aucun invité.
    assert "only_initial = true" in _SEED
    assert "azuread_invitation" not in _ALL_TF
    assert '"Guest"' not in _ALL_TF


# ── Les sorties : le contrat de TEN3, sous ces noms exacts ──────────────────────────────────────


def test_the_outputs_carry_the_ten3_contract():
    expected = {
        "dir_tenant_workspace_id": "azurerm_log_analytics_workspace.audit.id",
        "dir_tenant_workspace_rg_id": "azurerm_resource_group.audit.id",
        "dir_tenant_workspace_guid": "azurerm_log_analytics_workspace.audit.workspace_id",
        "dir_tenant_injector_client_id": "azuread_application.injector.client_id",
        "dir_tenant_injector_object_id": "azuread_service_principal.injector.object_id",
    }
    for name, value in expected.items():
        assert f"value       = {value}" in _block(_OUTPUTS, f'output "{name}"'), name


# ── Le dépôt : aucun identifiant, l'état ignoré, Orodruin n'en garde rien ──────────────────────


def test_the_example_holds_no_identifier_nor_password():
    guid = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
    assert not guid.search(_EXAMPLE)
    for name in ("dir_tenant_id", "real_tenant_id", "dir_subscription_id", "watch_principal_id",
                 "seed_password", "client_certificate_path"):
        assert re.search(rf"^\s*{name}\s*=", _EXAMPLE, re.MULTILINE) is None, name


def test_the_state_and_the_real_tfvars_are_ignored_and_the_lock_is_not():
    def ignored(rel: str) -> bool:
        return subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT).returncode == 0
    for rel in ("infra/dir-tenant/terraform.tfstate", "infra/dir-tenant/terraform.tfstate.backup",
                "infra/dir-tenant/dir_tenant.auto.tfvars", "infra/dir-tenant/terraform.tfvars",
                "infra/dir-tenant/.terraform/providers", "infra/dir-tenant/plan.tfplan",
                # TEN2c : le verrou d'un plan, une clé ou le PKCS#12 du run posés ici par erreur.
                "infra/dir-tenant/.terraform.tfstate.lock.info", "infra/dir-tenant/dir-client-cert.pfx",
                "infra/dir-tenant/dir-client.p12", "infra/dir-tenant/dir-client.key"):
        assert ignored(rel), rel
    for rel in ("infra/dir-tenant/.terraform.lock.hcl", "infra/dir-tenant/dir_tenant.auto.tfvars.example",
                "infra/dir-tenant/tests/fixtures/dir_client.crt"):
        assert not ignored(rel), rel


def test_orodruin_holds_nothing_of_the_dedicated_tenant():
    for path in [*_OROD.glob("*.tf"), *_OROD.glob("tests/*.tftest.hcl"), *_OROD.glob("*.example")]:
        assert "dir_tenant" not in path.read_text(encoding="utf-8"), path.name
    # watch_principal_id existait avant TEN2 : il reste à Orodruin (le canal de la watch).
    assert 'variable "watch_principal_id"' in (_OROD / "variables.tf").read_text(encoding="utf-8")


# ── Le run d'annuaire : un PKCS#12, ce que lit le fournisseur azuread des techniques ────────────


def test_the_directory_run_mounts_a_pkcs12_bundle():
    # hashicorp/azuread 2.53.1 (celui des techniques d'annuaire de la bibliothèque) ne lit, par
    # ARM_CLIENT_CERTIFICATE_PATH, qu'un PKCS#12 ; le même chemin va au SDK Go (PEM ou PKCS#12).
    assert "ORO_STRATUS_DIR_CERT = $$HOME/.eregion-dir/dir-client-cert.pfx" in _MAKEFILE
    assert "ORO_STRATUS_DIR_CERT_MOUNT = /run/stratus/dir-cert.pfx" in _MAKEFILE
    assert "dir-client-cert.pem" not in _MAKEFILE


# ── Les cibles make, contre un faux terraform ───────────────────────────────────────────────────

_make_needed = pytest.mark.skipif(shutil.which("make") is None or shutil.which("openssl") is None,
                                  reason="make or openssl not installed")
_WINDOW_B = {
    "DIR_TENANT": "00000000-0000-0000-0000-0000000000d7",
    "DIR_SUB": "11111111-1111-1111-1111-111111111111",
    "REAL_TENANT": "00000000-0000-0000-0000-0000000000f0",
    "WATCH_OID": "00000000-0000-0000-0000-0000000000b0",
}
# La fin du certificat de test (openssl x509 -enddate), en RFC 3339.
_FIXTURE_END = "2027-03-01T13:42:01Z"


def _env(tmp_path: Path, **extra: str) -> dict[str, str]:
    """L'environnement d'une fenêtre B : aucune variable ARM_*/AZURE_* héritée du poste, sa propre
    session az, les quatre identifiants d'exemple, le certificat de test ; un faux terraform."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    tf = bin_dir / "terraform"
    tf.write_text('#!/bin/sh\necho "$*" >> "$FAKE_TF_LOG"\n')
    tf.chmod(0o755)
    (tmp_path / "tf.log").write_text("")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("ARM_", "AZURE_", "TF_VAR_", "DIR_")) and k not in ("REAL_TENANT", "WATCH_OID", "YES")}
    env.update(_WINDOW_B)
    # IR1cc : les parties publiques d'identity et du lecteur, absentes par défaut — jamais celles du poste.
    env.update({"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "FAKE_TF_LOG": str(tmp_path / "tf.log"),
                "AZURE_CONFIG_DIR": str(tmp_path / "azure-dedicated"), "DIR_CERT": str(_FIXTURE_CERT),
                "DIR_IDENTITY_CERT": str(tmp_path / "absent-identity.crt"),
                "DIR_READER_CERT": str(tmp_path / "absent-dir-reader.crt")})
    env.update(extra)
    return {k: v for k, v in env.items() if v is not None}


def _make(tmp_path: Path, target: str, env: dict[str, str], *args: str):
    res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), target, *args],
                         env=env, capture_output=True, text=True, timeout=60)
    calls = [c.split() for c in (tmp_path / "tf.log").read_text().splitlines()]
    return res.returncode, res.stdout + res.stderr, calls


@_make_needed
def test_plan_passes_window_bs_values_and_the_certificates_end(tmp_path):
    code, out, calls = _make(tmp_path, "dir-tenant-plan", _env(tmp_path))
    assert code == 0, out
    chdir = "-chdir=infra/dir-tenant"
    assert calls == [[chdir, "init", "-input=false"], [
        chdir, "plan", "-input=false",
        f"-var=dir_tenant_id={_WINDOW_B['DIR_TENANT']}", f"-var=real_tenant_id={_WINDOW_B['REAL_TENANT']}",
        f"-var=dir_subscription_id={_WINDOW_B['DIR_SUB']}", f"-var=watch_principal_id={_WINDOW_B['WATCH_OID']}",
        f"-var=client_certificate_path={_FIXTURE_CERT}", f"-var=client_certificate_end_date={_FIXTURE_END}",
        # IR1cc : absentes, leurs chemins passent et leurs fins sont vides (les drapeaux éteints).
        f"-var=identity_certificate_path={tmp_path / 'absent-identity.crt'}", "-var=identity_certificate_end_date=",
        f"-var=watch_reader_certificate_path={tmp_path / 'absent-dir-reader.crt'}",
        "-var=watch_reader_certificate_end_date="]]


@_make_needed
@pytest.mark.parametrize("args,approve", [((), []), (("YES=1",), ["-auto-approve"])])
def test_apply_confirms_unless_yes(tmp_path, args, approve):
    code, out, calls = _make(tmp_path, "dir-tenant-apply", _env(tmp_path), *args)
    assert code == 0, out
    assert calls[-1][:3] == ["-chdir=infra/dir-tenant", "apply", "-input=false"]
    assert ("-auto-approve" in calls[-1]) is bool(approve)


@_make_needed
@pytest.mark.parametrize("leak", ["ARM_CLIENT_ID", "ARM_CLIENT_SECRET", "ARM_TENANT_ID", "ARM_SUBSCRIPTION_ID",
                                  "AZURE_CLIENT_SECRET", "AZURE_CLIENT_ID", "AZURE_SUBSCRIPTION_ID"])
@pytest.mark.parametrize("target", ["dir-tenant-plan", "dir-tenant-apply", "dir-tenant-init"])
def test_a_window_a_identity_refuses_before_any_terraform(tmp_path, leak, target):
    value = "real-tenant-value-never-shown"
    code, out, calls = _make(tmp_path, target, _env(tmp_path, **{leak: value}))
    assert code != 0 and calls == []
    assert leak in out and value not in out


@_make_needed
def test_the_az_cli_settings_are_no_leak(tmp_path):
    code, out, calls = _make(tmp_path, "dir-tenant-plan", _env(tmp_path, AZURE_CORE_OUTPUT="json"))
    assert code == 0, out
    assert [c[1] for c in calls] == ["init", "plan"]


@_make_needed
@pytest.mark.parametrize("config_dir", [None, "", "HOME_AZURE"])
def test_the_default_az_session_refuses(tmp_path, config_dir):
    if config_dir == "HOME_AZURE":
        config_dir = os.path.join(os.environ.get("HOME", "/root"), ".azure")
    env = _env(tmp_path)
    env.pop("AZURE_CONFIG_DIR")
    if config_dir is not None:
        env["AZURE_CONFIG_DIR"] = config_dir
    code, out, calls = _make(tmp_path, "dir-tenant-plan", env)
    assert code != 0 and calls == []
    assert "AZURE_CONFIG_DIR" in out


@_make_needed
@pytest.mark.parametrize("name", sorted(_WINDOW_B))
@pytest.mark.parametrize("value", [None, "", "example.onmicrosoft.com"])
def test_a_missing_or_non_guid_identifier_refuses(tmp_path, name, value):
    env = _env(tmp_path)
    env.pop(name)
    if value is not None:
        env[name] = value
    code, out, calls = _make(tmp_path, "dir-tenant-plan", env)
    assert code != 0 and calls == []
    assert name in out


@_make_needed
def test_a_certificate_with_a_private_key_or_missing_refuses(tmp_path):
    keyed = tmp_path / "with-key.pem"
    keyed.write_text(_FIXTURE_CERT.read_text() + "-----BEGIN " + "PRIVATE KEY-----\nbm90LWEta2V5\n-----END "
                     + "PRIVATE KEY-----\n")
    for cert in (keyed, tmp_path / "absent.crt"):
        code, out, calls = _make(tmp_path, "dir-tenant-plan", _env(tmp_path, DIR_CERT=str(cert)))
        assert code != 0 and calls == [], cert.name
        assert "DIR_CERT" in out and "bm90LWEta2V5" not in out


def test_the_make_targets_name_no_value():
    # make -n ne montre que des noms : aucun GUID, aucun chemin réel dans les recettes.
    start = _MAKEFILE.index("DIR_TF := terraform -chdir=infra/dir-tenant")
    end = _MAKEFILE.index("dir-tenant-apply: dir-tenant-init")
    recipe = _MAKEFILE[start:end + 200]
    assert not re.search(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}", recipe)
    assert '-var="dir_tenant_id=$$DIR_TENANT"' in recipe
