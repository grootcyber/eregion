# Les sorties du tenant de test dédié (TEN2b, #857) — lues en fenêtre B après l'apply, recopiées hors du
# dépôt (~/eregion-secrets/dir-tenant.env, orodruin.env, la glorfindel-config.yaml d'Imladris) ; jamais
# dans le dépôt.

# Le contrat du lot bleu TEN3 (sous ces noms exacts) : le workspace d'audit dédié et le groupe qui en est
# la portée Lighthouse.
output "dir_tenant_workspace_id" {
  description = "L'id ARM du workspace d'audit du tenant dédié (DIR_WS) : la destination du diagnostic d'Entra ID."
  value       = azurerm_log_analytics_workspace.audit.id
}

output "dir_tenant_workspace_rg_id" {
  description = "L'id du groupe qui ne porte que le workspace d'audit : la portée de l'affectation Lighthouse donnée à la watch."
  value       = azurerm_resource_group.audit.id
}

output "dir_tenant_workspace_guid" {
  description = "Le GUID du workspace (son customerId, DIR_WS_GUID) : ce que lisent `az monitor log-analytics query -w` et le backend dir_tenant de la watch (TEN3, monitoring_backends)."
  value       = azurerm_log_analytics_workspace.audit.workspace_id
}

output "dir_tenant_injector_client_id" {
  description = "L'app id de l'application native de l'injecteur (DIR_APPID) : EREGION_STRATUS_DIR_CLIENT_ID dans orodruin.env."
  value       = azuread_application.injector.client_id
}

output "dir_tenant_injector_object_id" {
  description = "L'object id du principal de service de l'injecteur (DIR_OID)."
  value       = azuread_service_principal.injector.object_id
}

output "dir_tenant_lighthouse_definition_id" {
  description = "L'id de la définition Lighthouse (Log Analytics Reader à la watch)."
  value       = azurerm_lighthouse_definition.watch_reader.id
}

output "dir_tenant_seed_group_id" {
  description = "L'object id du groupe des identités de test synthétiques."
  value       = azuread_group.seed.object_id
}

# ── IR1cc : l'exécuteur d'identité, le lecteur de la watch, et la liste never_target du tenant ──────
# Drapeau éteint, chaque sortie de l'identité qu'il pose vaut "" (`output -raw` la lit sans erreur) :
# host_env.py lit un vide comme « non appliqué ».

output "dir_tenant_identity_client_id" {
  description = "L'app id de l'application d'`identity` : EREGION_IDENTITY_EXECUTOR_CLIENT_ID dans host.env (IR1ci). Vide : identity_enabled éteint."
  value       = var.identity_enabled ? azuread_application.identity[0].client_id : ""
}

output "dir_tenant_identity_object_id" {
  description = "L'object id du principal d'`identity` (le propriétaire de la cible). Vide : identity_enabled éteint."
  value       = var.identity_enabled ? azuread_service_principal.identity[0].object_id : ""
}

output "dir_tenant_identity_target_object_id" {
  description = "L'object id de l'application cible : ce que nomme `eregion-identities` sur le groupe du workspace. Vide : identity_enabled éteint."
  value       = var.identity_enabled ? azuread_application.identity_target[0].object_id : ""
}

output "dir_tenant_identity_target_principal_object_id" {
  description = "L'object id du principal de la cible : la vérification de ses propriétaires après l'apply (az ad sp owner list, docs/operations.md). Vide : identity_enabled éteint."
  value       = var.identity_enabled ? azuread_service_principal.identity_target[0].object_id : ""
}

output "dir_tenant_watch_reader_client_id" {
  description = "L'app id de l'application du lecteur de la watch : EREGION_DIR_READER_CLIENT_ID dans host.env (IR1ci). Vide : watch_reader_enabled éteint."
  value       = var.watch_reader_enabled ? azuread_application.watch_reader[0].client_id : ""
}

output "dir_tenant_watch_reader_object_id" {
  description = "L'object id du principal du lecteur de la watch. Vide : watch_reader_enabled éteint."
  value       = var.watch_reader_enabled ? azuread_service_principal.watch_reader[0].object_id : ""
}

output "dir_tenant_window_b_object_id" {
  description = "L'object id du compte de la fenêtre B, celui qui applique ce module (lu au plan)."
  value       = data.azuread_client_config.current.object_id
}

# EREGION_DIR_TENANT_NEVER_TARGET (eregion_core/never_target.py, of_tenant ; docs/operations.md) : jamais
# une cible dans le tenant de test. Pour `identity`, le lecteur et l'injecteur, l'object id de
# l'application, son client id ET l'object id de son principal (les trois : le plan d'une carte les
# compare chacun) ; pour le compte de la fenêtre B, son object id. Séparés par des virgules ; drapeaux
# éteints, l'injecteur et la fenêtre B seuls.
output "dir_tenant_never_target" {
  description = "La liste never_target du tenant de test (EREGION_DIR_TENANT_NEVER_TARGET dans host.env) : identity, le lecteur de la watch, l'injecteur (application, client id, principal) et le compte de la fenêtre B, séparés par des virgules."
  value = join(",", concat(
    [azuread_application.injector.object_id, azuread_application.injector.client_id, azuread_service_principal.injector.object_id],
    flatten([for i in range(length(azuread_application.identity)) : [
      azuread_application.identity[i].object_id, azuread_application.identity[i].client_id,
      azuread_service_principal.identity[i].object_id,
    ]]),
    flatten([for i in range(length(azuread_application.watch_reader)) : [
      azuread_application.watch_reader[i].object_id, azuread_application.watch_reader[i].client_id,
      azuread_service_principal.watch_reader[i].object_id,
    ]]),
    [data.azuread_client_config.current.object_id],
  ))
}
