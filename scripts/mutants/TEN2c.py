"""Lot TEN2c (docs/operations.md, « Le run d'annuaire » ; #857) — la suite de TEN2b : le PKCS#12 du
run d'annuaire copié vers Orodruin par le SSH épinglé (make orodruin-dir-cert, vérifié avant l'envoi),
les identifiants du module infra/dir-tenant requis et validés en GUID avant toute configuration de
fournisseur (plus de repli sur null), et les garde-fous de TEN2b qui n'avaient pas de mutant (le refus
(1) de la garde, le depends_on vers elle, la précondition « un seul bloc CERTIFICATE », la boucle GUID
et le contrôle de clé privée de dir-tenant-guard).

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M8977–M8988.
"""
MAIN = "infra/dir-tenant/main.tf"
VARIABLES = "infra/dir-tenant/variables.tf"
INJECTOR = "infra/dir-tenant/injector.tf"
MAKEFILE = "Makefile"

# ── Les tests qui attrapent (TOGETHER : test_dir_tenant_guardrails.py, test_orodruin_dir_cert.py) ──
_T = "tests/unit/test_dir_tenant_guardrails.py"
_C = "tests/unit/test_orodruin_dir_cert.py"
_GUIDS = f"{_T}::test_the_guard_requires_two_guid_tenants"
_DEPENDS = f"{_T}::test_every_resource_depends_on_the_guard"
_CERT = f"{_T}::test_the_certificate_is_its_public_part_only"
_MAKE_GUID = f"{_T}::test_a_missing_or_non_guid_identifier_refuses"
_MAKE_KEY = f"{_T}::test_a_certificate_with_a_private_key_or_missing_refuses"
_REQUIRED = f"{_T}::test_the_identifiers_are_required_guids"
_PROVIDERS = f"{_T}::test_the_providers_target_the_dedicated_tenant_only"
_BAD_BUNDLE = f"{_C}::test_a_bad_bundle_refuses_before_any_send"
_SIZE = f"{_C}::test_a_remote_size_that_differs_fails"
_PINNED = f"{_C}::test_the_copy_goes_through_the_pinned_ssh_and_stdin"

_GUID = '"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"'

MUTANTS = [
    # ── La garde du module (infra/dir-tenant/main.tf, injector.tf) ──
    ("M8977", "the guard's refusal (1) no longer requires the REAL tenant to be a GUID — a domain name or "
     "an empty value cannot be compared, the inequality with the dedicated tenant is no longer proven "
     "(TEN2c)", MAIN,
     "condition     = can(regex(local.guid, var.dir_tenant_id)) && can(regex(local.guid, var.real_tenant_id))",
     "condition     = can(regex(local.guid, var.dir_tenant_id))"),
    ("M8978", "the Graph consent no longer depends on the guard — the directory-write app role assignments "
     "could be planned before (or without) the tenant checks (TEN2c)", INJECTOR,
     "  resource_object_id  = data.azuread_service_principal.msgraph.object_id\n"
     "  depends_on          = [terraform_data.dir_tenant_guard]\n",
     "  resource_object_id  = data.azuread_service_principal.msgraph.object_id\n"),
    ("M8979", "the certificate precondition accepts anything holding a CERTIFICATE block — a private key "
     "pasted beside it reaches Terraform's state (TEN2c)", INJECTOR,
     r'"^\\s*-----BEGIN CERTIFICATE-----\\s+[A-Za-z0-9+/=\\s]+-----END CERTIFICATE-----\\s*$"',
     '"-----BEGIN CERTIFICATE-----"'),
    # ── Les variables : requises, un GUID (infra/dir-tenant/variables.tf, main.tf) ──
    ("M8982", "the dedicated tenant's validation admits an empty value again — with an empty tenant the "
     "providers configure on the az session's tenant, and azurerm registers its resource providers "
     "there before the guard (TEN2c)", VARIABLES,
     f"    condition     = can(regex({_GUID}, var.dir_tenant_id))",
     f'    condition     = var.dir_tenant_id == "" || can(regex({_GUID}, var.dir_tenant_id))'),
    ("M8983", "the dedicated tenant gets back an empty default — a plan without DIR_TENANT no longer stops "
     "at the variable (TEN2c)", VARIABLES,
     "(la garde le refuse).\"\n  type        = string\n  nullable    = false",
     "(la garde le refuse).\"\n  type        = string\n  default     = \"\"\n  nullable    = false"),
    ("M8984", "azurerm falls back to a null tenant when the dedicated one is empty — it configures on the "
     "az session's tenant (TEN2c)", MAIN,
     "  tenant_id       = var.dir_tenant_id\n",
     '  tenant_id       = var.dir_tenant_id != "" ? var.dir_tenant_id : null\n'),
    ("M8985", "the real tenant's validation admits an empty value — the inequality with the dedicated "
     "tenant cannot be proven (TEN2c)", VARIABLES,
     f"    condition     = can(regex({_GUID}, var.real_tenant_id))",
     f'    condition     = var.real_tenant_id == "" || can(regex({_GUID}, var.real_tenant_id))'),
    # ── dir-tenant-guard (Makefile) ──
    ("M8980", "dir-tenant-guard no longer requires each identifier to be a GUID — a domain name reaches "
     "terraform as a tenant (TEN2c)", MAKEFILE,
     "printenv \"$$v\" | grep -Eqx '$(ORO_GUID)' || { echo",
     'printenv "$$v" >/dev/null || { echo'),
    ("M8981", "dir-tenant-guard no longer refuses a certificate carrying a private key — the key would be "
     "read by terraform (TEN2c)", MAKEFILE,
     "grep -q -- '-----BEGIN CERTIFICATE-----' \"$$cert\" 2>/dev/null && ! grep -qi 'PRIVATE KEY' \"$$cert\"",
     "grep -q -- '-----BEGIN CERTIFICATE-----' \"$$cert\" 2>/dev/null"),
    # ── orodruin-dir-cert (Makefile) ──
    ("M8986", "orodruin-dir-cert no longer checks the bundle's MAC — a PKCS#12 with a SHA-256 MAC (OpenSSL "
     "3's default) is sent, and the Go SDK cannot read it at the run (TEN2c)", MAKEFILE,
     "printf '%s\\n' \"$$info\" | grep -q '^MAC: sha1,' \\",
     "true \\"),
    ("M8987", "orodruin-dir-cert no longer compares the remote size — a truncated copy passes as in place "
     "(TEN2c)", MAKEFILE,
     '[ "$$got" = "$$size" ] || { echo',
     'true || { echo'),
    ("M8988", "orodruin-dir-cert copies without the pinned host key — the bundle (with its private key) "
     "could go to any host answering at the address (TEN2c)", MAKEFILE,
     "got=$$($(ORO_SSH) '",
     "got=$$(ssh -o StrictHostKeyChecking=accept-new $(ORO_USER)@$(ORO_IP) '"),
]

TESTS = {
    "M8977": _GUIDS,
    "M8978": _DEPENDS,
    "M8979": _CERT,
    "M8980": _MAKE_GUID,
    "M8981": _MAKE_KEY,
    "M8982": _REQUIRED,
    "M8983": _REQUIRED,
    "M8984": _PROVIDERS,
    "M8985": _REQUIRED,
    "M8986": _BAD_BUNDLE,
    "M8987": _SIZE,
    "M8988": _PINNED,
}
