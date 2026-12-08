output "public_ip" {
  description = "IP publique de la VM (SSH depuis operator_cidr seulement)."
  value       = azurerm_public_ip.host.ip_address
}

output "ssh" {
  value = "ssh ${var.admin_username}@${azurerm_public_ip.host.ip_address}"
}

output "war_room_tunnel" {
  description = "Ouvre la War Room sur http://localhost:7007 de ton poste."
  value       = "ssh -N -L 7007:127.0.0.1:7007 ${var.admin_username}@${azurerm_public_ip.host.ip_address}"
}

output "session_drain_vms" {
  description = "SEC11 : les VM où H0 peut couper les sessions (« Eregion Glorfindel Session Drain »), celles de session_drain_vms et d'ephemeral_vms (EPH1)."
  value       = sort(keys(azurerm_role_assignment.session_drain))
}

output "session_drain_principals" {
  description = "SEC17 : où la coupure des sessions est donnée aux principaux du poste (la console), principal/VM — chaque VM de session_drain_vms et d'ephemeral_vms."
  value       = sort(keys(azurerm_role_assignment.session_drain_principals))
}

output "restore_neutralize" {
  description = "SEC17 : où la neutralisation avant un restore est attribuée (« Eregion Glorfindel Restore Neutralize »), principal/VM — chaque VM de restore_vms et d'ephemeral_vms, pour chaque principal de restore_principals."
  value       = sort(keys(azurerm_role_assignment.restore_neutralize))
}

output "restore_staging" {
  description = "RST1 : à qui les clés du compte de transit sont attribuées (« Eregion Glorfindel Restore Staging »), sur le seul compte restore_staging_storage — les noms de restore_principals."
  value       = sort(keys(azurerm_role_assignment.restore_staging))
}

output "principal_id" {
  description = "Identité managée de la VM (Reader sur le banc, Log Analytics Reader sur son workspace ; la coupure des sessions sur chaque VM de session_drain_vms)."
  value       = azurerm_linux_virtual_machine.host.identity[0].principal_id
}

output "subnet_id" {
  description = "Sous-réseau de H0 — watch_subnet_id d'infra/orodruin, admis par le pare-feu du canal (SEC5)."
  value       = azurerm_subnet.host.id
}

output "workspace_id" {
  description = "AZURE_WORKSPACE_ID à mettre dans host.env."
  value       = data.azurerm_log_analytics_workspace.bench.workspace_id
}

output "identity_executor_client_id" {
  description = "IR1b : EREGION_IDENTITY_EXECUTOR_CLIENT_ID — l'application de l'exécuteur d'identité (vide : désactivé). Jamais une cible (eregion_core/never_target.py)."
  value       = var.identity_executor_enabled ? azuread_application.identity_executor[0].client_id : ""
}

output "restore_executor_client_id" {
  description = "FS1g : EREGION_RESTORE_AZURE_CLIENT_ID — l'application de l'exécuteur de restore (vide : désactivé)."
  value       = var.restore_executor_enabled ? azuread_application.restore_executor[0].client_id : ""
}

output "restore_executor_object_id" {
  description = "FS1g : l'object id du principal de l'exécuteur de restore (vide : désactivé) — à ajouter à GLORFINDEL_RESTORE_PRINCIPALS de la watch (REC1)."
  value       = var.restore_executor_enabled ? azuread_service_principal.restore_executor[0].object_id : ""
}

output "workstation_restore_client_id" {
  description = "TOT1e : le client id de la paire du poste (vide : désactivée) — à écrire dans le .envrc du poste, jamais dans host.env (docs/operations.md, « La paire du poste »)."
  value       = var.workstation_restore_enabled ? azuread_application.workstation_restore[0].client_id : ""
}

output "workstation_restore_object_id" {
  description = "TOT1e : l'object id du principal de la paire du poste (vide : désactivée) — à ajouter à GLORFINDEL_RESTORE_PRINCIPALS de la watch (REC1), qui y lit la neutralisation d'un restore du poste."
  value       = var.workstation_restore_enabled ? azuread_service_principal.workstation_restore[0].object_id : ""
}

output "identity_executor_object_id" {
  description = "IR1b : l'object id du principal de l'exécuteur d'identité (vide : désactivé) — celui à qui IDI1 donne la propriété des applications inscrites, et IDI1b ses rôles d'annuaire bornés."
  value       = var.identity_executor_enabled ? azuread_service_principal.identity_executor[0].object_id : ""
}

output "watch_audit_log_read" {
  description = "LOGF2 : les permissions de Microsoft Graph que cet état attribue à l'identité de la watch (AuditLog.Read.All, ou rien)."
  value       = sort(keys(azuread_app_role_assignment.watch_audit_log))
}
