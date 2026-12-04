"""Lot IR1cc (docs/design/reponse-identite.md, § 9.3-9.4 ; #1602, suite de #547) — `identity`, sa cible
et le lecteur de la watch dans le tenant de test (infra/dir-tenant/identity.tf, watch_reader.tf),
chacun derrière son drapeau éteint ; la liste never_target du tenant ; la garde de make pour leurs
parties publiques.

Les invariants sont aussi éprouvés par le tftest (infra/dir-tenant/tests/dir_tenant.tftest.hcl, un vrai
plan contre de faux fournisseurs), que la machine à mutants ne lance pas : chaque mutant ici est tué par
un test Python qui lit le HCL ou joue make contre un faux terraform.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plages M9702–M9707, M9741–M9742 (la
correction de la relecture r1 : les sorties par make dir-tenant-output, jamais terraform à la main).
"""
VARIABLES = "infra/dir-tenant/variables.tf"
IDENTITY = "infra/dir-tenant/identity.tf"
READER = "infra/dir-tenant/watch_reader.tf"
OUTPUTS = "infra/dir-tenant/outputs.tf"
MAKEFILE = "Makefile"
HOST_ENV = "infra/glorfindel-host/host_env.py"

# ── Les tests qui attrapent (TOGETHER : test_dir_tenant_identity.py) ──
_T = "tests/unit/test_dir_tenant_identity.py"
_FLAG = f"{_T}::test_each_flag_is_off_by_default"
_RIGHTS = f"{_T}::test_identity_holds_exactly_its_rights"
_READS = f"{_T}::test_the_reader_only_reads"
_OWNED = f"{_T}::test_the_target_is_owned_by_identity_alone_and_holds_nothing"
_NEVER = f"{_T}::test_never_target_names_every_principal_of_the_tenant"
_KEY = f"{_T}::test_a_public_part_with_a_key_or_no_certificate_refuses"
_NAME = f"{_T}::test_dir_tenant_output_refuses_anything_but_an_output_name"
_RAW = f"{_T}::test_no_doc_nor_printed_text_has_the_operator_type_terraform_on_the_module"

MUTANTS = [
    ("M9702", "identity_enabled is on by default — an apply without a word creates the identity "
     "executor, its rights and its target in the test tenant (IR1cc)", VARIABLES,
     "false (défaut) : rien de créé, rien d'étiqueté.\"\n  type        = bool\n  default     = false\n",
     "false (défaut) : rien de créé, rien d'étiqueté.\"\n  type        = bool\n  default     = true\n"),
    ("M9703", "identity's Log Analytics Reader is granted on the whole subscription instead of the audit "
     "workspace's group alone (IR1cc)", IDENTITY,
     "  scope                = azurerm_resource_group.audit.id\n",
     "  scope                = data.azurerm_subscription.current.id\n"),
    ("M9704", "the watch's reader is consented a Graph write — Application.ReadWrite.All instead of "
     "Application.Read.All (IR1cc)", READER,
     "  app_role_id         = data.azuread_service_principal.msgraph.app_role_ids[\"Application.Read.All\"]\n",
     "  app_role_id         = data.azuread_service_principal.msgraph.app_role_ids[\"Application.ReadWrite.All\"]\n"),
    ("M9705", "the target's service principal has no named owner — identity's verb (disable, re-enable the "
     "principal) no longer holds on it (IR1cc)", IDENTITY,
     "  client_id  = azuread_application.identity_target[0].client_id\n"
     "  owners     = [azuread_service_principal.identity[0].object_id]\n",
     "  client_id  = azuread_application.identity_target[0].client_id\n"),
    ("M9706", "never_target forgets the watch's reader — a card of the test tenant could target the "
     "watch's own reader (IR1cc)", OUTPUTS,
     "      azuread_application.watch_reader[i].object_id, azuread_application.watch_reader[i].client_id,\n"
     "      azuread_service_principal.watch_reader[i].object_id,\n",
     "      azuread_application.watch_reader[i].client_id,\n"),
    ("M9707", "dir-tenant-guard no longer refuses a private key in identity's or the reader's public part "
     "— terraform reads the key (IR1cc)", MAKEFILE,
     "grep -qs -- '-----BEGIN CERTIFICATE-----' \"$$cert\" && ! grep -qi 'PRIVATE KEY' \"$$cert\"",
     "grep -qs -- '-----BEGIN CERTIFICATE-----' \"$$cert\""),
    ("M9741", "make dir-tenant-output no longer anchors NAME — a name that only holds an output's letters "
     "(a `;`, a `$(…)`, a `-json`) reaches terraform (IR1cc, r1)", MAKEFILE,
     "@printf '%s' \"$$DIR_TENANT_OUTPUT\" | tr '\\n' ' ' | grep -Eqx '[a-z0-9_]+'",
     "@printf '%s' \"$$DIR_TENANT_OUTPUT\" | tr '\\n' ' ' | grep -Eq '[a-z0-9_]+'"),
    ("M9742", "host_env.py names a raw terraform as the source of the test tenant's never_target "
     "variables — the operator types terraform on the module's state (IR1cc, r1)", HOST_ENV,
     "_DIR_OUT = \"make -s dir-tenant-output NAME=\"",
     "_DIR_OUT = \"terraform -chdir=infra/dir-tenant output -raw \""),
]

TESTS = {
    "M9702": _FLAG,
    "M9703": _RIGHTS,
    "M9704": _READS,
    "M9705": _OWNED,
    "M9706": _NEVER,
    "M9707": _KEY,
    "M9741": _NAME,
    "M9742": _RAW,
}
