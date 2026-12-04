"""IR1cc (#1602, suite de #547) — `identity` et le lecteur de la watch dans le tenant de test
(infra/dir-tenant/identity.tf, watch_reader.tf), lus comme texte, et la garde de make pour leurs
parties publiques, jouée contre un faux terraform.

Le tftest (infra/dir-tenant/tests/dir_tenant.tftest.hcl) éprouve les mêmes invariants par un vrai plan
contre de faux fournisseurs ; ici, ce que la CI Python tient sans terraform, et ce que la machine à
mutants (scripts/mutants/IR1cc.py) peut tuer :

- chaque drapeau éteint par défaut, chaque ressource derrière le sien (rien de créé drapeau éteint) ;
- `identity` : `Application.ReadWrite.OwnedBy` de Graph, `Directory Readers` au tenant, `Log Analytics
  Reader` sur le seul groupe du workspace d'audit — exactement ces droits ;
- le lecteur : `Application.Read.All` seul, aucun rôle d'annuaire, aucun rôle Azure ;
- la cible : le principal d'`identity` seul propriétaire (application et principal), aucun droit, ses
  étiquettes `eregion-target`/`eregion-zone` ; le groupe du workspace porte la moitié d'ARM ;
- les sorties : never_target nomme l'injecteur, `identity`, le lecteur (application, client id,
  principal) et le compte de la fenêtre B ;
- l'injecteur (injector.tf) ignore les deux drapeaux ;
- make refuse, avant tout terraform, une partie publique présente avec une clé ou sans certificat, et
  passe sa fin lue du certificat.
"""

import re
import shutil
from pathlib import Path

import pytest

from tests.unit.test_dir_tenant_guardrails import (
    _FIXTURE_CERT,
    _FIXTURE_END,
    _WINDOW_B,
    LOG_ANALYTICS_READER,
    _block,
    _env,
    _make,
    _resources,
)

ROOT = Path(__file__).resolve().parents[2]
_MODULE = ROOT / "infra" / "dir-tenant"
_IDENTITY = (_MODULE / "identity.tf").read_text(encoding="utf-8")
_READER = (_MODULE / "watch_reader.tf").read_text(encoding="utf-8")
_VARIABLES = (_MODULE / "variables.tf").read_text(encoding="utf-8")
_WORKSPACE = (_MODULE / "workspace.tf").read_text(encoding="utf-8")
_INJECTOR = (_MODULE / "injector.tf").read_text(encoding="utf-8")
_OUTPUTS = (_MODULE / "outputs.tf").read_text(encoding="utf-8")
_EXAMPLE = (_MODULE / "dir_tenant.auto.tfvars.example").read_text(encoding="utf-8")
_MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")

# Le modèle du rôle d'annuaire Directory Readers (le même dans chaque tenant, public).
DIRECTORY_READERS = "88d8e3e3-8f55-4a1e-953a-9b9898b8876b"
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def _res(source: str, kind: str, name: str) -> str:
    return _block(source, f'resource "{kind}" "{name}"')


def _graph_roles(source: str) -> set[str]:
    return set(re.findall(r'app_role_ids\["([^"]+)"\]', source))


# ── Les drapeaux ────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("flag", ["identity_enabled", "watch_reader_enabled"])
def test_each_flag_is_off_by_default(flag):
    block = _block(_VARIABLES, f'variable "{flag}"')
    assert "type        = bool" in block or re.search(r"type\s*=\s*bool", block)
    assert re.search(r"default\s*=\s*false\b", block), flag


@pytest.mark.parametrize("source,flag", [(_IDENTITY, "identity_enabled"), (_READER, "watch_reader_enabled")])
def test_every_resource_sits_behind_its_flag(source, flag):
    resources = _resources(source)
    assert resources
    for kind, name in resources:
        assert f"count = var.{flag} ? 1 : 0" in re.sub(r"\s+", " ", _res(source, kind, name)), (kind, name)
        assert "depends_on" in _res(source, kind, name) and "terraform_data.dir_tenant_guard" in _res(source, kind, name)


def test_each_file_holds_exactly_its_resources():
    assert set(_resources(_IDENTITY)) == {
        ("azuread_application", "identity"), ("azuread_service_principal", "identity"),
        ("azuread_application_certificate", "identity"), ("azuread_app_role_assignment", "identity_graph"),
        ("azuread_directory_role", "directory_readers"),
        ("azuread_directory_role_assignment", "identity_directory_readers"),
        ("azurerm_role_assignment", "identity_log_reader"),
        ("azuread_application", "identity_target"), ("azuread_service_principal", "identity_target")}
    assert set(_resources(_READER)) == {
        ("azuread_application", "watch_reader"), ("azuread_service_principal", "watch_reader"),
        ("azuread_application_certificate", "watch_reader"), ("azuread_app_role_assignment", "watch_reader_graph")}


# ── Les droits, exactement ──────────────────────────────────────────────────────────────────────


def test_identity_holds_exactly_its_rights():
    # Graph : une permission demandée, la même consentie, rien d'autre.
    assert _graph_roles(_res(_IDENTITY, "azuread_application", "identity")) == {"Application.ReadWrite.OwnedBy"}
    grant = _res(_IDENTITY, "azuread_app_role_assignment", "identity_graph")
    assert _graph_roles(grant) == {"Application.ReadWrite.OwnedBy"}
    assert "principal_object_id = azuread_service_principal.identity[0].object_id" in re.sub(r"\s+", " ", grant)
    # Directory Readers, au tenant entier, à identity.
    assert re.search(r'"Directory Readers"\s*=\s*"' + DIRECTORY_READERS + '"', _IDENTITY)
    assert re.search(r'template_id\s*=\s*local\.directory_roles\["Directory Readers"\]', _IDENTITY)
    assignment = re.sub(r"\s+", " ", _res(_IDENTITY, "azuread_directory_role_assignment", "identity_directory_readers"))
    assert 'directory_scope_id = "/"' in assignment
    assert "role_id = azuread_directory_role.directory_readers[0].template_id" in assignment
    assert "principal_object_id = azuread_service_principal.identity[0].object_id" in assignment
    # Log Analytics Reader, sur le seul groupe du workspace d'audit.
    lar = re.sub(r"\s+", " ", _res(_IDENTITY, "azurerm_role_assignment", "identity_log_reader"))
    assert "scope = azurerm_resource_group.audit.id" in lar
    assert 'role_definition_name = "Log Analytics Reader"' in lar
    assert "principal_id = azuread_service_principal.identity[0].object_id" in lar
    assert _IDENTITY.count('resource "azurerm_role_assignment"') == 1
    assert _IDENTITY.count('resource "azuread_directory_role_assignment"') == 1
    # Le rôle intégré nommé, aucun autre (ni par son id) ; aucune portée d'abonnement.
    assert re.findall(r'role_definition_name\s*=\s*"([^"]+)"', _IDENTITY) == ["Log Analytics Reader"]
    assert "role_definition_id" not in _IDENTITY and LOG_ANALYTICS_READER not in _IDENTITY
    assert "data.azurerm_subscription.current.id" not in _IDENTITY


def test_the_reader_only_reads():
    assert _graph_roles(_READER) == {"Application.Read.All"}
    for forbidden in ("azuread_directory_role", "azurerm_role_assignment", "owners", "ReadWrite", "password"):
        assert forbidden not in _READER, forbidden
    grant = re.sub(r"\s+", " ", _res(_READER, "azuread_app_role_assignment", "watch_reader_graph"))
    assert "principal_object_id = azuread_service_principal.watch_reader[0].object_id" in grant


def test_no_secret_no_private_key_anywhere():
    for source in (_IDENTITY, _READER):
        for forbidden in ("azuread_application_password", "azuread_service_principal_password",
                          "tls_private_key", "client_secret"):
            assert forbidden not in source, forbidden


@pytest.mark.parametrize("source,name,local", [(_IDENTITY, "identity", "identity_certificate"),
                                                (_READER, "watch_reader", "watch_reader_certificate")])
def test_each_certificate_keeps_the_injectors_two_refusals(source, name, local):
    # Les deux mêmes préconditions que l'injecteur : un seul bloc CERTIFICATE, une fin à 91 jours au plus.
    injector = _block(_INJECTOR, 'resource "azuread_application_certificate" "injector"')
    cert = _res(source, "azuread_application_certificate", name)
    pem = re.search(r'condition\s*=\s*(nonsensitive\(can\(regex\(.+?\)\)\))', injector).group(1)
    assert pem.replace("local.client_certificate", f"local.{local}") in cert
    assert 'timeadd(plantimestamp(), "2184h")) <= 0' in cert
    assert f"var.{name}_certificate_end_date" in cert
    assert re.search(rf"{local}\s*=\s*sensitive\(try\(file\(pathexpand\(var\.{name}_certificate_path\)\), \"\"\)\)", source)


# ── La cible et l'inscription ───────────────────────────────────────────────────────────────────


def test_the_target_is_owned_by_identity_alone_and_holds_nothing():
    owners = "owners = [azuread_service_principal.identity[0].object_id]"
    app = _res(_IDENTITY, "azuread_application", "identity_target")
    sp = _res(_IDENTITY, "azuread_service_principal", "identity_target")
    assert owners in re.sub(r"\s+", " ", app) and owners in re.sub(r"\s+", " ", sp)
    for block in (app, sp):
        assert "required_resource_access" not in block and "app_role " not in block and "api {" not in block
    # Ni identity ni le lecteur n'ont de propriétaire nommé (sans propriétaire = l'administrateur seul).
    for kind, name in (("azuread_application", "identity"), ("azuread_service_principal", "identity")):
        assert "owners" not in _res(_IDENTITY, kind, name)


def test_the_enrollment_halves_say_the_same_bench_and_zone():
    app = _res(_IDENTITY, "azuread_application", "identity_target")
    assert 'tags             = ["eregion-target=${local.identity_bench}", "eregion-zone=${local.identity_zone}"]' in app
    assert re.search(r'identity_bench\s*=\s*"dir-tenant"', _IDENTITY)
    assert re.search(r'identity_zone\s*=\s*"bench"', _IDENTITY)
    group_tags = _IDENTITY[_IDENTITY.index("identity_group_tags = "):]
    group_tags = group_tags[:group_tags.index("} : {}") + 6]
    assert group_tags.startswith("identity_group_tags = var.identity_enabled ?")
    assert '"eregion-target"     = local.identity_bench' in group_tags
    assert '"eregion-zone"       = local.identity_zone' in group_tags
    assert '"eregion-identities" = one(azuread_application.identity_target[*].object_id)' in group_tags
    # La moitié d'ARM sur le groupe seul : le workspace n'est pas une cible.
    assert "tags       = merge(local.tags, local.identity_group_tags)" in _block(
        _WORKSPACE, 'resource "azurerm_resource_group" "audit"')
    assert "identity_group_tags" not in _block(_WORKSPACE, 'resource "azurerm_log_analytics_workspace" "audit"')


# ── Les sorties ─────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("output,flag,value", [
    ("dir_tenant_identity_client_id", "identity_enabled", "azuread_application.identity[0].client_id"),
    ("dir_tenant_identity_object_id", "identity_enabled", "azuread_service_principal.identity[0].object_id"),
    ("dir_tenant_identity_target_object_id", "identity_enabled", "azuread_application.identity_target[0].object_id"),
    ("dir_tenant_watch_reader_client_id", "watch_reader_enabled", "azuread_application.watch_reader[0].client_id"),
    ("dir_tenant_watch_reader_object_id", "watch_reader_enabled",
     "azuread_service_principal.watch_reader[0].object_id"),
])
def test_each_identity_output_is_empty_with_its_flag_off(output, flag, value):
    assert f'value       = var.{flag} ? {value} : ""' in _block(_OUTPUTS, f'output "{output}"')


def test_never_target_names_every_principal_of_the_tenant():
    block = re.sub(r"\s+", " ", _block(_OUTPUTS, 'output "dir_tenant_never_target"'))
    for app in ("injector", "identity[i]", "watch_reader[i]"):
        for ref in (f"azuread_application.{app}.object_id", f"azuread_application.{app}.client_id",
                    f"azuread_service_principal.{app}.object_id"):
            assert ref in block, ref
    assert "data.azuread_client_config.current.object_id" in block
    assert 'join(",",' in block
    assert "data.azuread_client_config.current.object_id" in _block(_OUTPUTS, 'output "dir_tenant_window_b_object_id"')


# ── L'injecteur, intouché ───────────────────────────────────────────────────────────────────────


def test_the_injector_ignores_both_flags():
    for word in ("identity_enabled", "watch_reader_enabled", "identity_target", "watch_reader", "count"):
        assert word not in _INJECTOR, word


# ── L'exemple de tfvars ─────────────────────────────────────────────────────────────────────────


def test_the_example_shows_both_flags_commented_with_no_value():
    assert re.search(r"^#\s*identity_enabled\s*=\s*true", _EXAMPLE, re.MULTILINE)
    assert re.search(r"^#\s*watch_reader_enabled\s*=\s*true", _EXAMPLE, re.MULTILINE)
    # Ni GUID ni chemin de certificat : make les passe en -var depuis l'environnement de la fenêtre B.
    assert not _GUID.search(_EXAMPLE)
    assert "certificate_path" not in _EXAMPLE and ".crt" not in _EXAMPLE


# ── make, contre un faux terraform ──────────────────────────────────────────────────────────────

_make_needed = pytest.mark.skipif(shutil.which("make") is None or shutil.which("openssl") is None,
                                  reason="make or openssl not installed")


@_make_needed
def test_present_public_parts_pass_with_their_end(tmp_path):
    env = _env(tmp_path, DIR_IDENTITY_CERT=str(_FIXTURE_CERT), DIR_READER_CERT=str(_FIXTURE_CERT))
    code, out, calls = _make(tmp_path, "dir-tenant-plan", env)
    assert code == 0, out
    plan = calls[-1]
    assert plan[1] == "plan"
    assert f"-var=identity_certificate_path={_FIXTURE_CERT}" in plan
    assert f"-var=identity_certificate_end_date={_FIXTURE_END}" in plan
    assert f"-var=watch_reader_certificate_path={_FIXTURE_CERT}" in plan
    assert f"-var=watch_reader_certificate_end_date={_FIXTURE_END}" in plan
    assert f"-var=dir_tenant_id={_WINDOW_B['DIR_TENANT']}" in plan


@_make_needed
@pytest.mark.parametrize("name", ["DIR_IDENTITY_CERT", "DIR_READER_CERT"])
@pytest.mark.parametrize("target", ["dir-tenant-plan", "dir-tenant-apply"])
def test_a_public_part_with_a_key_or_no_certificate_refuses(tmp_path, name, target):
    keyed = tmp_path / "with-key.pem"
    keyed.write_text(_FIXTURE_CERT.read_text() + "-----BEGIN " + "PRIVATE KEY-----\nbm90LWEta2V5\n-----END "
                     + "PRIVATE KEY-----\n")
    bare = tmp_path / "bare.crt"
    bare.write_text("not a certificate\n")
    for cert in (keyed, bare):
        code, out, calls = _make(tmp_path, target, _env(tmp_path, **{name: str(cert)}))
        assert code != 0 and calls == [], (name, cert.name)
        assert name in out and "bm90LWEta2V5" not in out


@_make_needed
@pytest.mark.parametrize("name", ["DIR_IDENTITY_CERT", "DIR_READER_CERT"])
def test_an_unreadable_end_refuses_before_the_plan(tmp_path, name):
    # Un bloc CERTIFICATE qui n'en est pas un : la garde passe, la fin ne se lit pas, aucun plan.
    fake = tmp_path / "fake.crt"
    fake.write_text("-----BEGIN CERTIFICATE-----\nbm90LWEtY2VydA==\n-----END CERTIFICATE-----\n")
    code, out, calls = _make(tmp_path, "dir-tenant-plan", _env(tmp_path, **{name: str(fake)}))
    assert code != 0 and [c[1] for c in calls] == ["init"]
    assert name in out


def test_the_defaults_are_the_files_make_imladris_identity_certs_writes():
    assert "DIR_IDENTITY_CERT_FILE = $${DIR_IDENTITY_CERT:-$$HOME/eregion-secrets/identity.crt}" in _MAKEFILE
    assert "DIR_READER_CERT_FILE = $${DIR_READER_CERT:-$$HOME/eregion-secrets/dir-reader.crt}" in _MAKEFILE
    assert re.search(r'variable "identity_certificate_path".*?default\s*=\s*"~/eregion-secrets/identity\.crt"',
                     _VARIABLES, re.DOTALL)
    assert re.search(r'variable "watch_reader_certificate_path".*?default\s*=\s*"~/eregion-secrets/dir-reader\.crt"',
                     _VARIABLES, re.DOTALL)
