# TEN2b (#857) — le module du tenant de test dédié, éprouvé par un VRAI plan contre de faux fournisseurs :
# aucun appel à Azure ni à Graph, tous les identifiants sont des exemples. La garde refuse un tenant
# vide, égal au réel, une session authentifiée ailleurs, un abonnement d'un autre tenant ; la délégation
# Lighthouse a sa portée (définition sur l'abonnement, affectation sur le groupe du workspace) ; une
# attribution de rôle de Graph par permission listée ; aucune invitation B2B ; les sorties sous leurs noms.
# IR1cc (#1602) : identity_enabled et watch_reader_enabled éteints, rien de créé ; allumés, exactement
# leurs portées ; l'injecteur inchangé dans les deux cas ; leurs certificats refusés comme le sien.
# À la main :
#   terraform -chdir=infra/dir-tenant init -backend=false -lockfile=readonly
#   terraform -chdir=infra/dir-tenant test
# tests/unit/test_dir_tenant_guardrails.py tient le même contrat en lisant les fichiers.

mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = {
      tenant_id       = "00000000-0000-0000-0000-0000000000d7"
      subscription_id = "11111111-1111-1111-1111-111111111111"
      object_id       = "00000000-0000-0000-0000-0000000000ee"
    }
  }
  mock_data "azurerm_subscription" {
    defaults = {
      id              = "/subscriptions/11111111-1111-1111-1111-111111111111"
      subscription_id = "11111111-1111-1111-1111-111111111111"
      tenant_id       = "00000000-0000-0000-0000-0000000000d7"
    }
  }
}

mock_provider "azuread" {
  mock_data "azuread_client_config" {
    defaults = {
      tenant_id = "00000000-0000-0000-0000-0000000000d7"
      object_id = "00000000-0000-0000-0000-0000000000ee"
    }
  }
  mock_data "azuread_application_published_app_ids" {
    defaults = {
      result = { MicrosoftGraph = "00000003-0000-0000-c000-000000000000" }
    }
  }
  mock_data "azuread_service_principal" {
    defaults = {
      object_id = "00000000-0000-0000-0000-0000000000a1"
      app_role_ids = {
        "Application.ReadWrite.OwnedBy"      = "00000000-0000-0000-0000-000000000a01"
        "RoleManagement.ReadWrite.Directory" = "00000000-0000-0000-0000-000000000a02"
        "Application.ReadWrite.All"          = "00000000-0000-0000-0000-000000000a03"
        "Application.Read.All"               = "00000000-0000-0000-0000-000000000a04"
      }
    }
  }
  mock_data "azuread_domains" {
    defaults = {
      domains = [{ domain_name = "eregion-dir-example.onmicrosoft.com", initial = true }]
    }
  }
}

# Les ids du groupe et du workspace, connus au plan : la portée de l'affectation et les préconditions
# d'appartenance se lisent.
override_resource {
  target          = azurerm_resource_group.audit
  override_during = plan
  values = {
    id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-audit-annuaire"
  }
}

override_resource {
  target          = azurerm_log_analytics_workspace.audit
  override_during = plan
  values = {
    id           = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-audit-annuaire/providers/Microsoft.OperationalInsights/workspaces/law-audit-annuaire"
    workspace_id = "00000000-0000-0000-0000-0000000000c1"
  }
}

variables {
  dir_tenant_id               = "00000000-0000-0000-0000-0000000000d7"
  real_tenant_id              = "00000000-0000-0000-0000-0000000000f0"
  dir_subscription_id         = "11111111-1111-1111-1111-111111111111"
  watch_principal_id          = "00000000-0000-0000-0000-0000000000b0"
  client_certificate_path     = "tests/fixtures/dir_client.crt"
  client_certificate_end_date = "2026-11-30T00:00:00Z"
}

# Sur un tenant dédié distinct, la session dans ce tenant : tout se pose.
run "a_dedicated_tenant_poses_each_piece" {
  command = plan

  # G-T2 : le groupe et le workspace, francecentral par défaut, le workspace dans ce groupe.
  assert {
    condition     = azurerm_resource_group.audit.location == "francecentral" && azurerm_log_analytics_workspace.audit.location == "francecentral"
    error_message = "the audit workspace and its group are not in francecentral by default"
  }
  assert {
    condition     = azurerm_log_analytics_workspace.audit.resource_group_name == azurerm_resource_group.audit.name
    error_message = "the audit workspace is not in the delegated group"
  }
  # G-T4 : AuditLogs, et seulement lui par défaut.
  assert {
    condition     = toset([for l in azurerm_monitor_aad_diagnostic_setting.audit.enabled_log : l.category]) == toset(["AuditLogs"])
    error_message = "the Entra diagnostic does not route AuditLogs alone by default"
  }
  # G-T5 : la définition sur l'ABONNEMENT, le tenant réel gestionnaire, Log Analytics Reader à la watch.
  assert {
    condition     = azurerm_lighthouse_definition.watch_reader.scope == "/subscriptions/11111111-1111-1111-1111-111111111111" && azurerm_lighthouse_definition.watch_reader.managing_tenant_id == "00000000-0000-0000-0000-0000000000f0"
    error_message = "the Lighthouse definition is not on the dedicated subscription, managed from the real tenant"
  }
  assert {
    condition     = [for a in azurerm_lighthouse_definition.watch_reader.authorization : [a.role_definition_id, a.principal_id]] == [["73c42c96-874c-492b-b04d-ab87d138a893", "00000000-0000-0000-0000-0000000000b0"]]
    error_message = "the Lighthouse definition grants more than Log Analytics Reader to the watch"
  }
  # L'affectation sur le GROUPE du workspace, la portée la plus étroite qu'Azure accepte.
  assert {
    condition     = azurerm_lighthouse_assignment.watch_reader.scope == "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-audit-annuaire"
    error_message = "the Lighthouse assignment is not scoped to the workspace's group"
  }
  # G-T3 : une attribution par permission listée (le défaut : deux), sur Graph, au principal de l'injecteur.
  assert {
    condition     = toset(keys(azuread_app_role_assignment.graph_write)) == toset(["Application.ReadWrite.OwnedBy", "RoleManagement.ReadWrite.Directory"])
    error_message = "not one Graph app role assignment per listed permission"
  }
  assert {
    condition     = alltrue([for a in azuread_app_role_assignment.graph_write : a.resource_object_id == "00000000-0000-0000-0000-0000000000a1"])
    error_message = "a Graph app role assignment is not on Microsoft Graph's service principal"
  }
  assert {
    condition     = azuread_application.injector.sign_in_audience == "AzureADMyOrg" && azuread_application_certificate.injector.type == "AsymmetricX509Cert"
    error_message = "the injector is not a single-tenant application with a certificate"
  }
  # G-T6 : sans mot de passe, le groupe seul.
  assert {
    condition     = length(azuread_user.seed) == 0 && azuread_group.seed.security_enabled
    error_message = "test users are posed without an out-of-repo password"
  }
  # Les sorties du contrat de TEN3, sous ces noms exacts.
  assert {
    condition     = output.dir_tenant_workspace_id == "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-audit-annuaire/providers/Microsoft.OperationalInsights/workspaces/law-audit-annuaire" && output.dir_tenant_workspace_rg_id == "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-audit-annuaire"
    error_message = "the outputs dir_tenant_workspace_id / dir_tenant_workspace_rg_id do not carry the workspace and its group"
  }
  assert {
    condition     = output.dir_tenant_workspace_guid == "00000000-0000-0000-0000-0000000000c1"
    error_message = "the workspace GUID output is not the workspace's customerId"
  }
}

# Un tenant dédié vide refuse : par la validation de la variable (TEN2c), avant toute configuration de
# fournisseur — jamais un `tenant_id` vide, qui laisserait le fournisseur se configurer sur le tenant de
# la session az.
run "refuses_an_empty_dedicated_tenant" {
  command = plan

  variables {
    dir_tenant_id = ""
  }

  expect_failures = [
    var.dir_tenant_id,
  ]
}

# Un nom de domaine n'est pas un tenant : la validation refuse aussi.
run "refuses_a_dedicated_tenant_that_is_not_a_guid" {
  command = plan

  variables {
    dir_tenant_id = "eregion-dir-example.onmicrosoft.com"
  }

  expect_failures = [
    var.dir_tenant_id,
  ]
}

# Un tenant réel vide refuse aussi : sans lui, la non-égalité ne se prouve pas.
run "refuses_an_empty_real_tenant" {
  command = plan

  variables {
    real_tenant_id = ""
  }

  expect_failures = [
    var.real_tenant_id,
  ]
}

# Le tenant dédié égal au réel : refusé.
run "refuses_the_real_tenant" {
  command = plan

  variables {
    real_tenant_id = "00000000-0000-0000-0000-0000000000d7"
  }

  expect_failures = [
    terraform_data.dir_tenant_guard,
  ]
}

# Un plan lancé depuis la fenêtre A : la session azuread est celle du tenant réel — refusé au plan.
run "refuses_a_session_of_another_tenant_azuread" {
  command = plan

  override_data {
    target = data.azuread_client_config.current
    values = {
      tenant_id = "00000000-0000-0000-0000-0000000000f0"
    }
  }

  expect_failures = [
    terraform_data.dir_tenant_guard,
  ]
}

run "refuses_a_session_of_another_tenant_azurerm" {
  command = plan

  override_data {
    target = data.azurerm_client_config.current
    values = {
      tenant_id = "00000000-0000-0000-0000-0000000000f0"
    }
  }

  expect_failures = [
    terraform_data.dir_tenant_guard,
  ]
}

# Un abonnement d'un autre tenant (le réel) : refusé, jamais le workspace hors du tenant dédié.
run "refuses_a_subscription_of_another_tenant" {
  command = plan

  override_data {
    target = data.azurerm_subscription.current
    values = {
      tenant_id = "00000000-0000-0000-0000-0000000000f0"
    }
  }

  expect_failures = [
    terraform_data.dir_tenant_guard,
  ]
}

# L'appartenance : un workspace hors du groupe délégué fait échouer l'affectation.
run "refuses_a_workspace_outside_the_delegated_group" {
  command = plan

  override_resource {
    target          = azurerm_log_analytics_workspace.audit
    override_during = plan
    values = {
      id = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-OTHER/providers/Microsoft.OperationalInsights/workspaces/law-audit-annuaire"
    }
  }

  expect_failures = [
    azurerm_lighthouse_assignment.watch_reader,
  ]
}

# Le groupe délégué hors de l'abonnement que la définition scope : refusé.
run "refuses_a_delegated_group_outside_the_subscription" {
  command = plan

  override_resource {
    target          = azurerm_resource_group.audit
    override_during = plan
    values = {
      id = "/subscriptions/22222222-2222-2222-2222-222222222222/resourceGroups/rg-audit-annuaire"
    }
  }
  override_resource {
    target          = azurerm_log_analytics_workspace.audit
    override_during = plan
    values = {
      id = "/subscriptions/22222222-2222-2222-2222-222222222222/resourceGroups/rg-audit-annuaire/providers/Microsoft.OperationalInsights/workspaces/law-audit-annuaire"
    }
  }

  expect_failures = [
    azurerm_lighthouse_assignment.watch_reader,
  ]
}

# Élargir les permissions (la mesure du banc) : une attribution de plus, une par permission.
run "one_assignment_per_listed_permission" {
  command = plan

  variables {
    graph_app_permissions = ["Application.ReadWrite.All", "Application.ReadWrite.OwnedBy", "RoleManagement.ReadWrite.Directory"]
  }

  assert {
    condition     = length(azuread_app_role_assignment.graph_write) == 3 && azuread_app_role_assignment.graph_write["Application.ReadWrite.All"].app_role_id == "00000000-0000-0000-0000-000000000a03"
    error_message = "not one Graph app role assignment per listed permission"
  }
}

# Avec un mot de passe hors dépôt : des membres natifs du tenant dédié, sous son domaine initial — aucune
# identité invitée (B2B), comptes désactivés par défaut, dans le groupe des identités de test.
run "the_test_users_are_native_members_of_the_dedicated_tenant" {
  command = plan

  variables {
    seed_password = "example-only-not-a-secret"
  }

  assert {
    condition     = length(azuread_user.seed) == 2 && alltrue([for u in azuread_user.seed : endswith(u.user_principal_name, "@eregion-dir-example.onmicrosoft.com") && !strcontains(u.user_principal_name, "#EXT#") && !u.account_enabled])
    error_message = "a test user is not a disabled native member of the dedicated tenant"
  }
}

# SignInLogs demandé : routé en plus d'AuditLogs.
run "sign_in_logs_on_request_only" {
  command = plan

  variables {
    sign_in_logs_enabled = true
  }

  assert {
    condition     = toset([for l in azurerm_monitor_aad_diagnostic_setting.audit.enabled_log : l.category]) == toset(["AuditLogs", "SignInLogs"])
    error_message = "SignInLogs is not routed when asked"
  }
}

# Le certificat : un seul bloc CERTIFICATE ; deux blocs (ou une clé à côté) refusent le plan.
run "refuses_more_than_one_certificate_block" {
  command = plan

  variables {
    client_certificate_path = "tests/fixtures/dir_client_two_blocks.pem"
  }

  expect_failures = [
    azuread_application_certificate.injector,
  ]
}

# Une identité à durée courte : une fin trop lointaine refuse le plan.
run "refuses_a_certificate_end_too_far" {
  command = plan

  variables {
    client_certificate_end_date = "2099-01-01T00:00:00Z"
  }

  expect_failures = [
    azuread_application_certificate.injector,
  ]
}

# ── IR1cc (#1602) : l'exécuteur d'identité et le lecteur de la watch, chacun derrière son drapeau ──

# Les deux drapeaux éteints (le défaut) : rien de créé, le groupe sans étiquette d'inscription, les
# sorties de l'identité vides, la liste never_target réduite à l'injecteur et à la fenêtre B ; et
# l'injecteur tel quel.
run "the_flags_off_create_nothing" {
  command = plan

  override_resource {
    target          = azuread_application.injector
    override_during = plan
    values = {
      id        = "/applications/00000000-0000-0000-0000-0000000000c3"
      object_id = "00000000-0000-0000-0000-0000000000c3"
      client_id = "00000000-0000-0000-0000-0000000000c4"
    }
  }
  override_resource {
    target          = azuread_service_principal.injector
    override_during = plan
    values = {
      object_id = "00000000-0000-0000-0000-0000000000c5"
    }
  }

  assert {
    condition = (length(azuread_application.identity) + length(azuread_service_principal.identity)
      + length(azuread_application_certificate.identity) + length(azuread_app_role_assignment.identity_graph)
      + length(azuread_directory_role.directory_readers) + length(azuread_directory_role_assignment.identity_directory_readers)
      + length(azurerm_role_assignment.identity_log_reader) + length(azuread_application.identity_target)
    + length(azuread_service_principal.identity_target)) == 0
    error_message = "identity_enabled off still plans a piece of the identity executor or of its target"
  }
  assert {
    condition = (length(azuread_application.watch_reader) + length(azuread_service_principal.watch_reader)
    + length(azuread_application_certificate.watch_reader) + length(azuread_app_role_assignment.watch_reader_graph)) == 0
    error_message = "watch_reader_enabled off still plans a piece of the watch's reader"
  }
  assert {
    condition     = azurerm_resource_group.audit.tags == tomap({ project = "eregion", "managed-by" = "terraform", eregion = "dir-tenant-audit" })
    error_message = "the audit group carries an enrollment tag while identity_enabled is off"
  }
  assert {
    condition     = output.dir_tenant_identity_client_id == "" && output.dir_tenant_identity_object_id == "" && output.dir_tenant_identity_target_object_id == "" && output.dir_tenant_identity_target_principal_object_id == "" && output.dir_tenant_watch_reader_client_id == "" && output.dir_tenant_watch_reader_object_id == ""
    error_message = "an output of an identity that is not posed is not empty"
  }
  assert {
    condition     = output.dir_tenant_never_target == "00000000-0000-0000-0000-0000000000c3,00000000-0000-0000-0000-0000000000c4,00000000-0000-0000-0000-0000000000c5,00000000-0000-0000-0000-0000000000ee" && output.dir_tenant_window_b_object_id == "00000000-0000-0000-0000-0000000000ee"
    error_message = "flags off, never_target is not the injector (application, client id, principal) and window B's account"
  }
  # L'injecteur, inchangé : son nom, son audience, sa permission demandée, son certificat, ses deux
  # attributions.
  assert {
    condition     = azuread_application.injector.display_name == "eregion-dir-injector" && azuread_application.injector.sign_in_audience == "AzureADMyOrg" && toset([for r in one(azuread_application.injector.required_resource_access).resource_access : r.id]) == toset(["00000000-0000-0000-0000-000000000a01", "00000000-0000-0000-0000-000000000a02"])
    error_message = "the injector's application changed with the flags off"
  }
  assert {
    condition     = toset(keys(azuread_app_role_assignment.graph_write)) == toset(["Application.ReadWrite.OwnedBy", "RoleManagement.ReadWrite.Directory"]) && alltrue([for a in azuread_app_role_assignment.graph_write : a.principal_object_id == "00000000-0000-0000-0000-0000000000c5"]) && azuread_application_certificate.injector.end_date == "2026-11-30T00:00:00Z"
    error_message = "the injector's consent or certificate changed with the flags off"
  }
}

# Les deux drapeaux allumés : exactement ces portées, et l'injecteur inchangé.
run "the_flags_on_grant_exactly_these_rights" {
  command = plan

  variables {
    identity_enabled                  = true
    identity_certificate_path         = "tests/fixtures/dir_client.crt"
    identity_certificate_end_date     = "2026-11-30T00:00:00Z"
    watch_reader_enabled              = true
    watch_reader_certificate_path     = "tests/fixtures/dir_client.crt"
    watch_reader_certificate_end_date = "2026-11-30T00:00:00Z"
  }

  override_resource {
    target          = azuread_application.injector
    override_during = plan
    values = {
      id        = "/applications/00000000-0000-0000-0000-0000000000c3"
      object_id = "00000000-0000-0000-0000-0000000000c3"
      client_id = "00000000-0000-0000-0000-0000000000c4"
    }
  }
  override_resource {
    target          = azuread_service_principal.injector
    override_during = plan
    values = {
      object_id = "00000000-0000-0000-0000-0000000000c5"
    }
  }
  override_resource {
    target          = azuread_application.identity
    override_during = plan
    values = {
      id        = "/applications/00000000-0000-0000-0000-0000000000e3"
      object_id = "00000000-0000-0000-0000-0000000000e3"
      client_id = "00000000-0000-0000-0000-0000000000e4"
    }
  }
  override_resource {
    target          = azuread_service_principal.identity
    override_during = plan
    values = {
      object_id = "00000000-0000-0000-0000-0000000000e5"
    }
  }
  override_resource {
    target          = azuread_application.identity_target
    override_during = plan
    values = {
      object_id = "00000000-0000-0000-0000-0000000000e6"
      client_id = "00000000-0000-0000-0000-0000000000ea"
    }
  }
  override_resource {
    target          = azuread_service_principal.identity_target
    override_during = plan
    values = {
      object_id = "00000000-0000-0000-0000-0000000000eb"
    }
  }
  override_resource {
    target          = azuread_application.watch_reader
    override_during = plan
    values = {
      id        = "/applications/00000000-0000-0000-0000-0000000000e7"
      object_id = "00000000-0000-0000-0000-0000000000e7"
      client_id = "00000000-0000-0000-0000-0000000000e8"
    }
  }
  override_resource {
    target          = azuread_service_principal.watch_reader
    override_during = plan
    values = {
      object_id = "00000000-0000-0000-0000-0000000000e9"
    }
  }

  # identity : une application mono-tenant, un certificat, une seule permission demandée et consentie.
  assert {
    condition     = length(azuread_application.identity) == 1 && azuread_application.identity[0].display_name == "eregion-identity" && azuread_application.identity[0].sign_in_audience == "AzureADMyOrg" && try(length(azuread_application.identity[0].owners), 0) == 0 && [for r in one(azuread_application.identity[0].required_resource_access).resource_access : [r.id, r.type]] == [["00000000-0000-0000-0000-000000000a01", "Role"]]
    error_message = "identity is not a single-tenant application asking Application.ReadWrite.OwnedBy alone"
  }
  assert {
    condition     = azuread_application_certificate.identity[0].type == "AsymmetricX509Cert" && azuread_application_certificate.identity[0].end_date == "2026-11-30T00:00:00Z"
    error_message = "identity's certificate is not its public part with its end"
  }
  assert {
    condition     = length(azuread_app_role_assignment.identity_graph) == 1 && azuread_app_role_assignment.identity_graph[0].app_role_id == "00000000-0000-0000-0000-000000000a01" && azuread_app_role_assignment.identity_graph[0].resource_object_id == "00000000-0000-0000-0000-0000000000a1" && azuread_app_role_assignment.identity_graph[0].principal_object_id == "00000000-0000-0000-0000-0000000000e5"
    error_message = "identity's consent is not Application.ReadWrite.OwnedBy on Graph, to its principal"
  }
  # Directory Readers, au tenant entier, à identity seul.
  assert {
    condition     = azuread_directory_role.directory_readers[0].template_id == "88d8e3e3-8f55-4a1e-953a-9b9898b8876b" && length(azuread_directory_role_assignment.identity_directory_readers) == 1 && azuread_directory_role_assignment.identity_directory_readers[0].role_id == "88d8e3e3-8f55-4a1e-953a-9b9898b8876b" && azuread_directory_role_assignment.identity_directory_readers[0].directory_scope_id == "/" && azuread_directory_role_assignment.identity_directory_readers[0].principal_object_id == "00000000-0000-0000-0000-0000000000e5"
    error_message = "identity's directory role is not Directory Readers over the tenant"
  }
  # Log Analytics Reader, sur le groupe du workspace seul.
  assert {
    condition     = length(azurerm_role_assignment.identity_log_reader) == 1 && azurerm_role_assignment.identity_log_reader[0].scope == "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-audit-annuaire" && azurerm_role_assignment.identity_log_reader[0].role_definition_name == "Log Analytics Reader" && azurerm_role_assignment.identity_log_reader[0].principal_id == "00000000-0000-0000-0000-0000000000e5"
    error_message = "identity's Azure role is not Log Analytics Reader on the audit workspace's group"
  }
  # La cible : identity seul propriétaire de l'application et du principal ; ses étiquettes ; celles du
  # groupe, qui la nomme.
  assert {
    condition     = azuread_application.identity_target[0].display_name == "eregion-dir-target" && azuread_application.identity_target[0].sign_in_audience == "AzureADMyOrg" && azuread_application.identity_target[0].owners == toset(["00000000-0000-0000-0000-0000000000e5"]) && azuread_service_principal.identity_target[0].owners == toset(["00000000-0000-0000-0000-0000000000e5"])
    error_message = "the target is not owned by identity alone (application and principal)"
  }
  assert {
    condition     = azuread_application.identity_target[0].tags == toset(["eregion-target=dir-tenant", "eregion-zone=bench"]) && length(azuread_application.identity_target[0].required_resource_access) == 0
    error_message = "the target does not carry the test tenant's bench and zone, or asks a right"
  }
  assert {
    condition     = azurerm_resource_group.audit.tags == tomap({ project = "eregion", "managed-by" = "terraform", eregion = "dir-tenant-audit", "eregion-target" = "dir-tenant", "eregion-zone" = "bench", "eregion-identities" = "00000000-0000-0000-0000-0000000000e6" }) && azurerm_log_analytics_workspace.audit.tags == tomap({ project = "eregion", "managed-by" = "terraform", eregion = "dir-tenant-audit" })
    error_message = "the audit group does not carry the ARM half of the target's enrollment (or the workspace carries it)"
  }
  # Le lecteur : une application mono-tenant, un certificat, Application.Read.All seul.
  assert {
    condition     = azuread_application.watch_reader[0].display_name == "eregion-dir-reader" && azuread_application.watch_reader[0].sign_in_audience == "AzureADMyOrg" && [for r in one(azuread_application.watch_reader[0].required_resource_access).resource_access : [r.id, r.type]] == [["00000000-0000-0000-0000-000000000a04", "Role"]] && azuread_application_certificate.watch_reader[0].end_date == "2026-11-30T00:00:00Z"
    error_message = "the watch's reader is not a single-tenant application asking Application.Read.All alone"
  }
  assert {
    condition     = length(azuread_app_role_assignment.watch_reader_graph) == 1 && azuread_app_role_assignment.watch_reader_graph[0].app_role_id == "00000000-0000-0000-0000-000000000a04" && azuread_app_role_assignment.watch_reader_graph[0].resource_object_id == "00000000-0000-0000-0000-0000000000a1" && azuread_app_role_assignment.watch_reader_graph[0].principal_object_id == "00000000-0000-0000-0000-0000000000e9"
    error_message = "the reader's consent is not Application.Read.All on Graph, to its principal"
  }
  # Les sorties.
  assert {
    condition     = output.dir_tenant_identity_client_id == "00000000-0000-0000-0000-0000000000e4" && output.dir_tenant_identity_object_id == "00000000-0000-0000-0000-0000000000e5" && output.dir_tenant_identity_target_object_id == "00000000-0000-0000-0000-0000000000e6" && output.dir_tenant_identity_target_principal_object_id == "00000000-0000-0000-0000-0000000000eb" && output.dir_tenant_watch_reader_client_id == "00000000-0000-0000-0000-0000000000e8" && output.dir_tenant_watch_reader_object_id == "00000000-0000-0000-0000-0000000000e9"
    error_message = "the outputs of identity and of the reader do not carry their ids"
  }
  assert {
    condition     = output.dir_tenant_never_target == "00000000-0000-0000-0000-0000000000c3,00000000-0000-0000-0000-0000000000c4,00000000-0000-0000-0000-0000000000c5,00000000-0000-0000-0000-0000000000e3,00000000-0000-0000-0000-0000000000e4,00000000-0000-0000-0000-0000000000e5,00000000-0000-0000-0000-0000000000e7,00000000-0000-0000-0000-0000000000e8,00000000-0000-0000-0000-0000000000e9,00000000-0000-0000-0000-0000000000ee"
    error_message = "never_target does not list the injector, identity, the reader (application, client id, principal) and window B's account"
  }
  # L'injecteur, inchangé : les mêmes valeurs que drapeaux éteints.
  assert {
    condition     = azuread_application.injector.display_name == "eregion-dir-injector" && azuread_application.injector.sign_in_audience == "AzureADMyOrg" && toset([for r in one(azuread_application.injector.required_resource_access).resource_access : r.id]) == toset(["00000000-0000-0000-0000-000000000a01", "00000000-0000-0000-0000-000000000a02"])
    error_message = "the injector's application changed with the flags on"
  }
  assert {
    condition     = toset(keys(azuread_app_role_assignment.graph_write)) == toset(["Application.ReadWrite.OwnedBy", "RoleManagement.ReadWrite.Directory"]) && alltrue([for a in azuread_app_role_assignment.graph_write : a.principal_object_id == "00000000-0000-0000-0000-0000000000c5"]) && azuread_application_certificate.injector.end_date == "2026-11-30T00:00:00Z"
    error_message = "the injector's consent or certificate changed with the flags on"
  }
}

# Le certificat d'identity, comme celui de l'injecteur : absent, deux blocs, ou une fin trop lointaine
# refusent le plan. Absent : un chemin explicite qui n'existe pas (tests/fixtures/absent.crt, que
# test_dir_tenant_identity.py tient absent), jamais le défaut, qu'un poste peut porter.
run "refuses_identity_without_its_certificate" {
  command = plan

  variables {
    identity_enabled          = true
    identity_certificate_path = "tests/fixtures/absent.crt"
  }

  expect_failures = [
    azuread_application_certificate.identity,
  ]
}

run "refuses_identity_with_two_certificate_blocks" {
  command = plan

  variables {
    identity_enabled              = true
    identity_certificate_path     = "tests/fixtures/dir_client_two_blocks.pem"
    identity_certificate_end_date = "2026-11-30T00:00:00Z"
  }

  expect_failures = [
    azuread_application_certificate.identity,
  ]
}

run "refuses_an_identity_certificate_end_too_far" {
  command = plan

  variables {
    identity_enabled              = true
    identity_certificate_path     = "tests/fixtures/dir_client.crt"
    identity_certificate_end_date = "2099-01-01T00:00:00Z"
  }

  expect_failures = [
    azuread_application_certificate.identity,
  ]
}

# Le certificat du lecteur, de même.
run "refuses_the_reader_without_its_certificate" {
  command = plan

  variables {
    watch_reader_enabled          = true
    watch_reader_certificate_path = "tests/fixtures/absent.crt"
  }

  expect_failures = [
    azuread_application_certificate.watch_reader,
  ]
}

run "refuses_the_reader_with_two_certificate_blocks" {
  command = plan

  variables {
    watch_reader_enabled              = true
    watch_reader_certificate_path     = "tests/fixtures/dir_client_two_blocks.pem"
    watch_reader_certificate_end_date = "2026-11-30T00:00:00Z"
  }

  expect_failures = [
    azuread_application_certificate.watch_reader,
  ]
}

run "refuses_a_reader_certificate_end_too_far" {
  command = plan

  variables {
    watch_reader_enabled              = true
    watch_reader_certificate_path     = "tests/fixtures/dir_client.crt"
    watch_reader_certificate_end_date = "2099-01-01T00:00:00Z"
  }

  expect_failures = [
    azuread_application_certificate.watch_reader,
  ]
}
