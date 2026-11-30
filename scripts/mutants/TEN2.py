"""Lot TEN2 (docs/design/tenant-test-annuaire.md, #857) — le tenant de test DÉDIÉ pour les
techniques d'annuaire. Code uniquement : la garde de run d'annuaire (exige
EREGION_STRATUS_DIR_TENANT renseigné ET ≠ EREGION_TENANT_ID, sinon refus avant tout appel au
cloud), le plumbing cross-tenant (le sous-processus reçoit le credential de l'application native du
tenant dédié, ≠ l'identité managée d'Orodruin), le contrat read-only côté tenant RÉEL toujours
prouvé (inchangé), et le Terraform (diagnostic Entra + délégation Lighthouse).

Les contrôles figés (§ 138 de la conception) : refus si tenant dédié = réel / vide ; refus d'une
écriture d'annuaire visant le tenant réel ; la garde qui EXIGE le tenant dédié ; le credential du
sous-processus ≠ la MI ; le contrat read-only réel toujours prouvé.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M8771–M8800.
"""
STRATUS_ENGINE = "annatar/engines/stratus.py"
STRATUS_HOST = "annatar/executors/stratus_host.py"
ORODRUIN = "eregion_core/orodruin.py"
DIR_TF = "infra/orodruin/dir_tenant_guardrails.tf"

# ── Les tests qui attrapent (annatar : test_annatar_stratus.py, test_stratus_contract.py ;
#    TOGETHER : test_dir_tenant_guardrails.py) ──
_TAS = "tests/unit/test_annatar_stratus.py"
_TC = "tests/unit/test_stratus_contract.py"
_TF = "tests/unit/test_dir_tenant_guardrails.py"

_DIR_IS = f"{_TAS}::test_is_directory_technique_distinguishes_entra_from_control_plane"
_DIR_REQ = f"{_TAS}::test_assert_directory_tenant_requires_the_dedicated_tenant"
_DIR_PROVE = f"{_TAS}::test_assert_directory_tenant_requires_the_real_tenant_to_prove_non_equality"
_DIR_REAL = f"{_TAS}::test_assert_directory_tenant_refuses_the_real_tenant"
_DIR_INERT = f"{_TAS}::test_assert_directory_tenant_is_inert_for_a_control_plane_technique"
_DIR_ENV_TARGET = f"{_TAS}::test_stratus_dir_env_targets_the_dedicated_tenant_and_native_app"
_DIR_ENV_REAL = f"{_TAS}::test_stratus_dir_env_refuses_the_real_tenant_before_building_a_credential"
_DIR_INCOMPLETE = f"{_TAS}::test_stratus_dir_env_refuses_an_incomplete_native_credential"
_DIR_MI = f"{_TAS}::test_stratus_dir_env_refuses_a_credential_that_is_orodruins_managed_identity"
_DIR_EXEC_ENV = f"{_TAS}::test_the_executor_env_uses_the_dedicated_tenant_for_a_directory_technique"
_DIR_BRIDGE = f"{_TAS}::test_the_directory_run_refuses_on_the_bridge_without_the_dedicated_tenant"

_REAL_RO = f"{_TC}::test_graph_read_only_grants_no_write_on_the_real_tenant"
_REAL_WRITE = f"{_TC}::test_the_managed_identity_holding_a_directory_write_role_is_refused"
_REAL_ROLE = f"{_TC}::test_a_directory_role_in_the_token_is_refused_on_the_real_tenant"

_TF_PRECOND = f"{_TF}::test_a_precondition_refuses_pointing_at_the_real_tenant"
_TF_LIGHTHOUSE = (f"{_TF}::test_the_lighthouse_definition_grants_only_log_analytics_reader_on_the_"
                  "single_workspace")
_TF_DIAG = f"{_TF}::test_the_entra_diagnostic_routes_audit_categories_to_the_dedicated_workspace"
_TF_SEED = f"{_TF}::test_the_seed_users_are_only_posed_with_a_domain_and_an_out_of_repo_password"

MUTANTS = [
    # ── La garde de run d'annuaire (annatar/engines/stratus.py) ──
    ("M8771", "the directory platform is no longer recognised — a control-plane technique is taken "
     "for a directory one (and the reverse), so the directory guard fires on the wrong runs (TEN2)",
     STRATUS_ENGINE, 'return (technique_id or "").strip().lower().startswith("entra-id.")',
     'return (technique_id or "").strip().lower().startswith("azure.")'),
    ("M8772", "the directory-run guard no longer requires the dedicated tenant — a directory "
     "technique runs with EREGION_STRATUS_DIR_TENANT unset, so it could write the real directory "
     "(TEN2)", STRATUS_ENGINE, "    if not dir_tenant:", "    if dir_tenant:"),
    ("M8773", "the real tenant is no longer required to prove non-equality — a directory run with "
     "EREGION_TENANT_ID unset arms although the dedicated tenant cannot be proven different (TEN2)",
     STRATUS_ENGINE, "    if not real_tenant:", "    if real_tenant:"),
    ("M8774", "the dedicated-tenant non-equality check is inverted — a directory technique runs "
     "with the dedicated tenant EQUAL to the real one, writing the real directory (TEN2)",
     STRATUS_ENGINE, "    if dir_tenant.lower() == real_tenant.lower():",
     "    if dir_tenant.lower() != real_tenant.lower():"),
    ("M8775", "the directory guard's inert check is inverted — a control-plane technique is guarded "
     "(and refused) while a directory one slips past unguarded (TEN2)",
     STRATUS_ENGINE,
     "    if not is_directory_technique(technique_id):\n        return\n    dir_tenant",
     "    if is_directory_technique(technique_id):\n        return\n    dir_tenant"),
    ("M8776", "the cross-tenant env is empty for a directory technique — the subprocess keeps the "
     "inherited (real-tenant) credentials instead of the dedicated tenant's native app (TEN2)",
     STRATUS_ENGINE,
     "    if not is_directory_technique(technique_id):\n        return {}",
     "    if is_directory_technique(technique_id):\n        return {}"),
    ("M8777", "the env builder no longer runs the directory guard — it builds a credential for the "
     "real tenant instead of refusing before any cloud call (TEN2)",
     STRATUS_ENGINE,
     "    assert_directory_tenant(environ, technique_id)   # refuse before any cloud call",
     "    technique_id   # refuse before any cloud call"),
    ("M8778", "an incomplete native-app credential no longer refuses — a directory run falls back "
     "to the managed identity or the real tenant instead of failing closed (TEN2)",
     STRATUS_ENGINE, "    if not client_id or not (secret or cert):",
     "    if not client_id and not (secret or cert):"),
    ("M8779", "the credential-vs-managed-identity check is inverted — a directory run acts as "
     "Orodruin's managed identity (the credential equal to the MI's) instead of its native app "
     "(TEN2)", STRATUS_ENGINE, "    if mi_client and client_id.lower() == mi_client.lower():",
     "    if mi_client and client_id.lower() != mi_client.lower():"),
    # ── L'exécuteur (annatar/executors/stratus_host.py) ──
    ("M8780", "the executor no longer uses the dedicated tenant for a directory technique — it "
     "authenticates by the managed identity / the bench instead of the native app (TEN2)",
     STRATUS_HOST, "        if is_directory_technique(self.resolved.technique_id):",
     "        if False:"),
    ("M8781", "the bridge-side directory guard is gone — a misconfigured directory run journals a "
     "phase (counts against the cap) before the env builder refuses, instead of refusing first "
     "(TEN2)", STRATUS_HOST,
     "        assert_directory_tenant(os.environ, self.resolved.technique_id)",
     "        self.resolved.technique_id"),
    # ── Le contrat read-only côté tenant RÉEL, toujours prouvé (eregion_core/orodruin.py) ──
    ("M8782", "a Graph WRITE slips into the managed identity's read-only set — Orodruin could write "
     "the real directory, which is exactly why a directory technique needs the dedicated tenant "
     "(TEN2)", ORODRUIN,
     'GRAPH_READ_ONLY = frozenset({"Application.Read.All", "RoleManagement.Read.Directory"})',
     'GRAPH_READ_ONLY = frozenset({"Application.ReadWrite.All", "RoleManagement.Read.Directory"})'),
    ("M8783", "a directory-write app role is no longer refused on the real tenant — the managed "
     "identity could hold a directory write there (TEN2)", ORODRUIN,
     "    unlisted = sorted({str(r) for r in claims.get(\"roles\") or []} - GRAPH_READ_ONLY)",
     "    unlisted = sorted({str(r) for r in claims.get(\"roles\") or []} - "
     "{str(r) for r in claims.get(\"roles\") or []})"),
    ("M8784", "a directory ROLE in the token is no longer refused on the real tenant — the managed "
     "identity could hold a directory role there (TEN2)", ORODRUIN,
     "    roles = sorted({str(w).lower() for w in claims.get(\"wids\") or []} - APP_DEFAULT_WIDS)",
     "    roles = sorted({str(w).lower() for w in claims.get(\"wids\") or []} - "
     "{str(w).lower() for w in claims.get(\"wids\") or []})"),
    # ── Le Terraform du tenant dédié (infra/orodruin/dir_tenant_guardrails.tf) ──
    ("M8785", "the precondition no longer refuses the real tenant — an apply could pose the "
     "guardrails on Orodruin's real tenant, where a directory write would reach the whole real "
     "directory (TEN2)", DIR_TF,
     "        lower(var.dir_tenant_id) != lower(data.azurerm_subscription.current.tenant_id)",
     "        lower(var.dir_tenant_id) == lower(data.azurerm_subscription.current.tenant_id)"),
    ("M8786", "the Lighthouse delegation grants more than Log Analytics Reader — the watch would "
     "hold Contributor on the dedicated tenant instead of a read of the single workspace (TEN2)",
     DIR_TF, 'role_definition_id     = "73c42c96-874c-492b-b04d-ab87d138a893"',
     'role_definition_id     = "b24988ac-6180-42a0-ab88-20f7382dd24c"'),
    ("M8787", "the Lighthouse delegation is scoped beyond the single workspace — the watch would "
     "read more of the dedicated tenant than the audit workspace (TEN2)", DIR_TF,
     "  scope              = var.dir_tenant_workspace_id",
     '  scope              = "/subscriptions/${var.dir_tenant_subscription_id}"'),
    ("M8788", "the Entra diagnostic routes no category — the audit workspace stays empty and the "
     "watch is blind to the directory technique (TEN2)", DIR_TF,
     "    for_each = toset(var.dir_tenant_audit_categories)", "    for_each = toset([])"),
    ("M8789", "the test users are posed without an out-of-repo password gate — a secret default "
     "could seed identities, or they are posed with no password at all (TEN2)", DIR_TF,
     'nonsensitive(var.dir_tenant_seed_password != "")',
     'nonsensitive(var.dir_tenant_seed_password == "")'),
]

TESTS = {
    "M8771": _DIR_IS,
    "M8772": _DIR_REQ,
    "M8773": _DIR_PROVE,
    "M8774": _DIR_REAL,
    "M8775": _DIR_INERT,
    "M8776": _DIR_ENV_TARGET,
    "M8777": _DIR_ENV_REAL,
    "M8778": _DIR_INCOMPLETE,
    "M8779": _DIR_MI,
    "M8780": _DIR_EXEC_ENV,
    "M8781": _DIR_BRIDGE,
    "M8782": _REAL_RO,
    "M8783": _REAL_WRITE,
    "M8784": _REAL_ROLE,
    "M8785": _TF_PRECOND,
    "M8786": _TF_LIGHTHOUSE,
    "M8787": _TF_LIGHTHOUSE,
    "M8788": _TF_DIAG,
    "M8789": _TF_SEED,
}
