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

TEN2b (#857) a sorti le Terraform du tenant dédié d'Orodruin vers un module à part (infra/dir-tenant) :
les mutants de infra/orodruin/dir_tenant_guardrails.tf (M8785–M8789, M8798, M8799, M8898, M8899) sont
partis avec ce fichier, leurs numéros jamais repris ; leurs équivalents sur le nouveau module sont dans
scripts/mutants/TEN2b.py.
"""
STRATUS_ENGINE = "annatar/engines/stratus.py"
STRATUS_ENGINE_RUN = "annatar/runner/engine.py"
STRATUS_HOST = "annatar/executors/stratus_host.py"
ORODRUIN = "eregion_core/orodruin.py"
MAKEFILE = "Makefile"
CLIENT_RULES = "infra/glorfindel-host/client_rules.bench.yaml"

# ── Les tests qui attrapent (annatar : test_annatar_stratus.py, test_stratus_contract.py) ──
_TAS = "tests/unit/test_annatar_stratus.py"
_TC = "tests/unit/test_stratus_contract.py"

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
# TEN2 révision (relecture 5.5) : la garde durcie (GUID, toutes les sources), l'env nettoyé, la
# branche annuaire du moteur, la sonde Graph None, l'identité du plan de contrôle.
_DIR_GUID = f"{_TAS}::test_assert_directory_tenant_requires_a_guid_dedicated_tenant"
_DIR_GUID_REAL = f"{_TAS}::test_assert_directory_tenant_requires_guid_real_tenants"
_DIR_ANY_SRC = f"{_TAS}::test_assert_directory_tenant_refuses_a_real_tenant_from_any_source"
_DIR_ENV_R2B = f"{_TAS}::test_the_executor_env_strips_the_r2b_federation_for_a_directory_technique"
_DIR_ENGINE = f"{_TAS}::test_run_stratus_directory_runs_the_cycle_without_a_resource_group"
_DIR_PROBE = f"{_TAS}::test_a_directory_technique_carries_no_graph_probe"
_DIR_CP_IDENT = f"{_TAS}::test_stratus_dir_env_refuses_a_credential_that_is_the_control_plane_identity"

_REAL_RO = f"{_TC}::test_graph_read_only_grants_no_write_on_the_real_tenant"
_REAL_WRITE = f"{_TC}::test_the_managed_identity_holding_a_directory_write_role_is_refused"
_REAL_ROLE = f"{_TC}::test_a_directory_role_in_the_token_is_refused_on_the_real_tenant"

# TEN2 round-2 (2ᵉ relecture 5.5) : armement d'annuaire, filet sandbox, dry-run CLI, Makefile, règle
# additive, précondition d'abonnement.
_HCR = "tests/unit/test_host_client_rules.py"
_DIR_PREARM = f"{_TAS}::test_a_misconfigured_directory_run_is_refused_before_arming"
_DIR_DRYCLI = f"{_TAS}::test_dry_run_display_surfaces_the_directory_guard_refusal"
_DIR_MAKE = f"{_TAS}::test_the_orodruin_stratus_dir_make_target_mounts_the_cert_and_not_the_mi_assertion"
_DIR_SANDBOX = f"{_TAS}::test_the_directory_executor_journals_with_the_sandbox_guarantee"
_DIR_BOTH_CRED = f"{_TAS}::test_stratus_dir_env_refuses_both_a_secret_and_a_certificate"
_DIR_ARM = f"{_TC}::test_directory_arming_requires_the_sandbox_but_not_the_closed_role"
_HCR_ADDITIVE = f"{_HCR}::test_the_directory_rule_is_additive_and_bound_to_the_dedicated_backend"
# 3ᵉ relecture 5.5 : fail-open d'arm, double armement du moteur, filet plan de contrôle.
_DIR_NO_VERDICT = f"{_TC}::test_a_directory_arming_never_trusts_a_supplied_verdict"
_DIR_ENGINE_ARM = f"{_TAS}::test_the_engine_arms_for_directory_for_an_entra_scenario"
_DIR_CP_NET = f"{_TAS}::test_the_control_plane_net_refuses_a_directory_armed_session"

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
     "no tenant source arms although the dedicated tenant cannot be proven different (TEN2)",
     STRATUS_ENGINE, "    if not reals:", "    if reals:"),
    ("M8774", "the dedicated-tenant non-equality check is inverted — a directory technique runs "
     "with the dedicated tenant EQUAL to the real one, writing the real directory (TEN2)",
     STRATUS_ENGINE, "        if dir_tenant.lower() == value.lower():",
     "        if dir_tenant.lower() != value.lower():"),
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
    ("M8779", "the credential-vs-inherited-identity check is inverted — a directory run acts as an "
     "inherited identity (the credential equal to it) instead of its native app (TEN2)",
     STRATUS_ENGINE, "        if other and client_id.lower() == other.lower():",
     "        if other and client_id.lower() != other.lower():"),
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
    # ── La révision (relecture 5.5) : garde durcie, env nettoyé, moteur, sonde, portée Lighthouse ──
    ("M8790", "the dedicated tenant is no longer required to be a GUID — a verified-domain name (or "
     "a path) slips past, and could be proven 'different' from the real tenant though it resolves "
     "to it (TEN2)", STRATUS_ENGINE, "    if not _GUID.fullmatch(dir_tenant):",
     "    if _GUID.fullmatch(dir_tenant):"),
    ("M8791", "an inherited real-tenant value no longer has to be a GUID — a non-GUID real tenant is "
     "compared loosely to the dedicated one instead of failing closed (TEN2)", STRATUS_ENGINE,
     "        if not _GUID.fullmatch(value):", "        if _GUID.fullmatch(value):"),
    ("M8792", "only EREGION_TENANT_ID is compared, not every tenant source — a stray ARM_TENANT_ID / "
     "AZURE_TENANT_ID equal to the dedicated tenant slips past (TEN2)", STRATUS_ENGINE,
     "    for name in (*_TENANT_SRC, REAL_TENANT_ENV):", "    for name in (REAL_TENANT_ENV,):"),
    ("M8793", "the inherited env is NOT cleaned for a directory run — the bench subscription and the "
     "real tenant reach the cross-tenant subprocess instead of the dedicated tenant alone (TEN2)",
     STRATUS_HOST,   # V31: réancré sur la liste fermée (la base nettoyée de TEN2, généralisée)
     "            return {**inherited_env(os.environ), **overrides, **credential}",
     "            return {**os.environ, **overrides, **credential}"),
    ("M8794", "R2b's federated assertion is inherited again for a directory run — "
     "AZURE_FEDERATED_TOKEN_FILE leaks into the cross-tenant subprocess (TEN2; V31: the drop list "
     "became the closed inherited list)",
     STRATUS_HOST, '                 "TMPDIR")',
     '                 "TMPDIR", "AZURE_FEDERATED_TOKEN_FILE")'),
    ("M8795", "the engine no longer routes a directory technique to its own path — it falls into the "
     "control-plane resource_group lock and refuses a run that has no resource group (TEN2)",
     STRATUS_ENGINE_RUN, "        if is_directory_technique(resolved.technique_id):",
     "        if False:"),
    ("M8796", "a directory technique carries a Graph probe again — Orodruin would read the dedicated "
     "tenant's directory (a cross-tenant bridge § 7 forbids) instead of 'non vérifié' (TEN2)",
     STRATUS_ENGINE,
     "        graph_probe=None if is_directory_technique(tid) else _graph_probe(entry),",
     "        graph_probe=_graph_probe(entry),"),
    ("M8797", "the control-plane identity (EREGION_STRATUS_CLIENT_ID) is no longer compared — a "
     "directory credential equal to R2b's control-plane identity slips past (TEN2)", STRATUS_ENGINE,
     '_MI_CLIENT_SRC = ("ARM_CLIENT_ID", "AZURE_CLIENT_ID", STRATUS_CLIENT_ID_ENV)',
     '_MI_CLIENT_SRC = ("ARM_CLIENT_ID", "AZURE_CLIENT_ID")'),
    # ── La 2ᵉ relecture 5.5 : armement d'annuaire, filet sandbox, dry-run CLI, Makefile, additive ──
    ("M8800", "a misconfigured directory run is no longer refused before arming — it arms (and the "
     "executor's bridge guard must catch it late) instead of refusing up front (TEN2)",
     STRATUS_ENGINE_RUN, "            if directory_run:", "            if False:"),
    ("M8892", "a directory arming drops the SANDBOX instead of read_stratus — the IMDS-block proof "
     "is no longer required, so a directory run could reach Orodruin's identity (TEN2)", ORODRUIN,
     '            readers = {k: v for k, v in READERS.items() if k != "stratus"}',
     '            readers = {k: v for k, v in READERS.items() if k != "sandbox"}'),
    ("M8893", "the directory phase net no longer requires the sandbox guarantee — a phase journals "
     "without the IMDS block proven at arming (TEN2)", STRATUS_HOST,
     '            if "sandbox" not in getattr(self._session, "guarantees", frozenset()):',
     '            if "sandbox" in getattr(self._session, "guarantees", frozenset()):'),
    ("M8894", "the directory guard is no longer checked in the CLI dry-run display — a misconfigured "
     "dedicated tenant is not surfaced on a dry run (TEN2)", STRATUS_ENGINE_RUN,
     '            if is_directory_technique(info["technique_id"]):', "            if False:"),
    ("M8895", "the Makefile directory run no longer checks the certificate exists — it would run the "
     "detonator with a missing/empty certificate mounted (TEN2)", MAKEFILE,
     'test -s "$(ORO_STRATUS_DIR_CERT)" || { echo',
     'test -z "$(ORO_STRATUS_DIR_CERT)" || { echo'),
    ("M8896", "the directory detonator mounts the MANAGED-IDENTITY assertion instead of the native "
     "app's certificate — the cross-tenant run would carry the MI assertion (TEN2)", MAKEFILE,
     "-v $(ORO_STRATUS_DIR_CERT):$(ORO_STRATUS_DIR_CERT_MOUNT):ro $(ORO_IMAGE)",
     "-v $(ORO_STRATUS_ASSERTION):$(ORO_STRATUS_MOUNT):ro $(ORO_IMAGE)"),
    ("M8897", "a secret AND a certificate together is no longer refused — an ambiguous native-app "
     "credential slips past instead of failing closed (TEN2)", STRATUS_ENGINE,
     "    if secret and cert:", "    if secret and not cert:"),
    ("M8900", "the bench directory rule reads the WRONG backend — azure_monitor (the real tenant) "
     "instead of the dedicated tenant's workspace (TEN2)", CLIENT_RULES,
     # IR1d: a second rule on dir_tenant in the file — the anchor names the first one's query
     "monitoring_backend: dir_tenant\n    query: |\n      AuditLogs\n      | where TimeGenerated > ago(1h)\n"
     "      | where OperationName has_any",
     "monitoring_backend: azure_monitor\n    query: |\n      AuditLogs\n      | where TimeGenerated > ago(1h)\n"
     "      | where OperationName has_any"),
    # ── La 3ᵉ relecture 5.5 : fail-open d'arm, double armement du moteur, filet plan de contrôle ──
    ("M8901", "a directory arming trusts a SUPPLIED armed verdict (fail-open ORG1-style) — a session "
     "sorts on the sandbox guarantee without read_sandbox ever read (TEN2)", ORODRUIN,
     "    if for_directory:\n        verdict = check(for_directory=True)",
     "    if for_directory and verdict is None:\n        verdict = check(for_directory=True)"),
    ("M8902", "the engine never re-arms for_directory — a directory run keeps the for_stratus "
     "arming instead of the sandbox-only one (TEN2)", STRATUS_ENGINE_RUN,
     "        if directory_run:\n            # TEN2 (#857): a directory run arms",
     "        if False:\n            # TEN2 (#857): a directory run arms"),
    ("M8903", "the executor takes EVERY technique for a directory one — a control-plane phase runs "
     "on a sandbox-only (for_directory) session, missing the closed role (TEN2)", STRATUS_HOST,
     "        directory = is_directory_technique(self.resolved.technique_id)",
     "        directory = True"),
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
    "M8790": _DIR_GUID,
    "M8791": _DIR_GUID_REAL,
    "M8792": _DIR_ANY_SRC,
    "M8793": _DIR_EXEC_ENV,
    "M8794": _DIR_ENV_R2B,
    "M8795": _DIR_ENGINE,
    "M8796": _DIR_PROBE,
    "M8797": _DIR_CP_IDENT,
    "M8800": _DIR_PREARM,
    "M8892": _DIR_ARM,
    "M8893": _DIR_SANDBOX,
    "M8894": _DIR_DRYCLI,
    "M8895": _DIR_MAKE,
    "M8896": _DIR_MAKE,
    "M8897": _DIR_BOTH_CRED,
    "M8900": _HCR_ADDITIVE,
    "M8901": _DIR_NO_VERDICT,
    "M8902": _DIR_ENGINE_ARM,
    "M8903": _DIR_CP_NET,
}
