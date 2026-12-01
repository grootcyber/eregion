"""Lot TEN2b (docs/design/tenant-test-annuaire.md, #857) — le tenant de test DÉDIÉ des techniques
d'annuaire, un module Terraform à part (infra/dir-tenant) appliqué depuis la fenêtre B : la garde
(tenants GUID, dédié ≠ réel, session et abonnement du tenant dédié), le workspace d'audit et le
diagnostic d'Entra ID, l'application native de l'injecteur et le consentement (une attribution par
permission), la délégation Lighthouse, les identités de test ; les cibles make qui refusent un
identifiant de la fenêtre A ; le certificat du run d'annuaire en PKCS#12.

Les mutants de TEN2 sur infra/orodruin/dir_tenant_guardrails.tf (M8785–M8789, M8798, M8799, M8898,
M8899) sont partis avec ce fichier : leurs équivalents sont ici, sur le nouveau module (M8904, M8949–
M8955) ; M8898 (le count de la définition sans workspace) n'a plus d'objet, la définition n'a plus de
count.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plages M8904–M8906, M8949–M8960.
"""
MAIN = "infra/dir-tenant/main.tf"
VARIABLES = "infra/dir-tenant/variables.tf"
WORKSPACE = "infra/dir-tenant/workspace.tf"
INJECTOR = "infra/dir-tenant/injector.tf"
LIGHTHOUSE = "infra/dir-tenant/lighthouse.tf"
SEED = "infra/dir-tenant/seed.tf"
MAKEFILE = "Makefile"

# ── Les tests qui attrapent (TOGETHER : test_dir_tenant_guardrails.py) ──
_T = "tests/unit/test_dir_tenant_guardrails.py"
_REAL = f"{_T}::test_the_guard_refuses_the_real_tenant"
_SESSION = f"{_T}::test_the_guard_refuses_a_session_of_another_tenant"
_SUB = f"{_T}::test_the_guard_refuses_a_subscription_of_another_tenant"
_LH_DEF = f"{_T}::test_the_lighthouse_definition_grants_only_log_analytics_reader_on_the_subscription"
_LH_ASSIGN = f"{_T}::test_the_lighthouse_assignment_scopes_to_the_workspace_group"
_DIAG = f"{_T}::test_the_entra_diagnostic_routes_audit_logs_to_the_workspace"
_SIGNIN = f"{_T}::test_sign_in_logs_are_off_by_default"
_SEED_PW = f"{_T}::test_the_test_users_are_only_posed_with_an_out_of_repo_password"
_CONSENT = f"{_T}::test_one_graph_assignment_per_listed_permission"
_LEAK = f"{_T}::test_a_window_a_identity_refuses_before_any_terraform"
_AZ_DIR = f"{_T}::test_the_default_az_session_refuses"
_PFX = f"{_T}::test_the_directory_run_mounts_a_pkcs12_bundle"

MUTANTS = [
    # ── La garde (infra/dir-tenant/main.tf) ──
    ("M8904", "the guard no longer refuses the real tenant — an apply could pose the injector and its "
     "directory-write consent on the REAL tenant, where they would reach the whole directory (TEN2b; "
     "was M8785 on Orodruin)", MAIN,
     "      condition     = lower(var.dir_tenant_id) != lower(var.real_tenant_id)",
     "      condition     = lower(var.dir_tenant_id) == lower(var.real_tenant_id)"),
    ("M8905", "the guard no longer checks the authenticated tenant — a plan run from window A (the real "
     "tenant's az session) is not refused at plan (TEN2b)", MAIN,
     "      condition     = lower(data.azuread_client_config.current.tenant_id) == lower(var.dir_tenant_id)",
     '      condition     = lower(data.azuread_client_config.current.tenant_id) != ""'),
    ("M8906", "the guard no longer checks the subscription's tenant — a subscription of the real tenant "
     "could hold the audit workspace and the delegation (TEN2b)", MAIN,
     "      condition     = lower(data.azurerm_subscription.current.tenant_id) == lower(var.dir_tenant_id)",
     '      condition     = lower(data.azurerm_subscription.current.tenant_id) != ""'),
    # ── La délégation Lighthouse (infra/dir-tenant/lighthouse.tf) ──
    ("M8949", "the Lighthouse delegation grants more than Log Analytics Reader — the watch would hold "
     "Contributor on the dedicated subscription instead of a read of the audit workspace (TEN2b; was "
     "M8786)", LIGHTHOUSE, 'role_definition_id     = "73c42c96-874c-492b-b04d-ab87d138a893"',
     'role_definition_id     = "b24988ac-6180-42a0-ab88-20f7382dd24c"'),
    ("M8950", "the Lighthouse DEFINITION is scoped to the workspace resource — which fails at apply (the "
     "definition belongs on the subscription) (TEN2b; was M8787)", LIGHTHOUSE,
     '  scope      = "/subscriptions/${var.dir_subscription_id}"',
     "  scope      = azurerm_log_analytics_workspace.audit.id"),
    ("M8951", "the Lighthouse ASSIGNMENT is scoped to the whole subscription, not the workspace's group "
     "— the watch reads far more of the dedicated tenant (TEN2b; was M8798)", LIGHTHOUSE,
     "  scope                    = azurerm_resource_group.audit.id",
     '  scope                    = "/subscriptions/${var.dir_subscription_id}"'),
    ("M8952", "the workspace-in-group precondition is gone — the delegated group need not hold the audit "
     "workspace, so the watch could read outside the scope given (TEN2b; was M8799)", LIGHTHOUSE,
     'startswith(lower(azurerm_log_analytics_workspace.audit.id), "${lower(azurerm_resource_group.audit.id)}/providers/")',
     'azurerm_log_analytics_workspace.audit.id != ""'),
    ("M8953", "the group-in-subscription precondition is gone — the delegated group need not live in the "
     "subscription the definition scopes (TEN2b; was M8899)", LIGHTHOUSE,
     'startswith(lower(azurerm_resource_group.audit.id), "/subscriptions/${lower(var.dir_subscription_id)}/resourcegroups/")',
     'azurerm_resource_group.audit.id != ""'),
    # ── Le diagnostic d'Entra ID, les identités de test, le consentement ──
    ("M8954", "the Entra diagnostic no longer routes AuditLogs — the audit workspace stays empty and the "
     "watch is blind to the directory technique (TEN2b; was M8788)", WORKSPACE,
     '  enabled_log {\n    category = "AuditLogs"\n  }\n', ""),
    ("M8955", "the test users are posed without an out-of-repo password gate — they would be posed with "
     "no password at all, or the gate inverted (TEN2b; was M8789)", SEED,
     'nonsensitive(var.seed_password != "")', 'nonsensitive(var.seed_password == "")'),
    ("M8956", "only the FIRST listed Graph permission is consented — the injector lacks the directory "
     "role write its warmup needs, and the list no longer says what is granted (TEN2b)", INJECTOR,
     "  for_each            = toset(var.graph_app_permissions)",
     "  for_each            = toset(slice(var.graph_app_permissions, 0, 1))"),
    ("M8957", "SignInLogs is routed by default — on Entra ID Free the diagnostic is refused, the apply "
     "fails (TEN2b)", VARIABLES,
     "AuditLogs suffit à la règle d'annuaire.\"\n  type        = bool\n  default     = false",
     "AuditLogs suffit à la règle d'annuaire.\"\n  type        = bool\n  default     = true"),
    # ── Les cibles make (Makefile) ──
    ("M8958", "the make guard no longer refuses a leaked identity variable — window A's ARM_*/AZURE_* "
     "credentials reach the dedicated tenant's module (TEN2b)", MAKEFILE,
     '[ -z "$$leak" ] || { echo "✗ Identity variables are set',
     'true || { echo "✗ Identity variables are set'),
    ("M8959", "the make guard no longer requires window B's own az session — a plan runs under the "
     "default ~/.azure (window A) (TEN2b)", MAKEFILE,
     '@[ -n "$$AZURE_CONFIG_DIR" ] && [ "$$AZURE_CONFIG_DIR" != "$$HOME/.azure" ] || { echo',
     '@true || { echo'),
    ("M8960", "the directory run mounts a PEM certificate — hashicorp/azuread (the directory "
     "techniques' Terraform) reads PKCS#12 only, the warmup cannot authenticate (TEN2b)", MAKEFILE,
     "ORO_STRATUS_DIR_CERT = $$HOME/runs/orodruin/dir-client-cert.pfx",
     "ORO_STRATUS_DIR_CERT = $$HOME/runs/orodruin/dir-client-cert.pem"),
]

TESTS = {
    "M8904": _REAL,
    "M8905": _SESSION,
    "M8906": _SUB,
    "M8949": _LH_DEF,
    "M8950": _LH_DEF,
    "M8951": _LH_ASSIGN,
    "M8952": _LH_ASSIGN,
    "M8953": _LH_ASSIGN,
    "M8954": _DIAG,
    "M8955": _SEED_PW,
    "M8956": _CONSENT,
    "M8957": _SIGNIN,
    "M8958": _LEAK,
    "M8959": _AZ_DIR,
    "M8960": _PFX,
}
