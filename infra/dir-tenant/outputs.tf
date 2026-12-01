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
