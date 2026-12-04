# G-T2 et G-T4 (TEN2b, #857) — le workspace d'audit du tenant dédié, et le paramètre de diagnostic
# d'Entra ID qui y route les journaux d'audit.
#
# Un paramètre de diagnostic d'Entra ID ne route les journaux que vers un workspace d'un abonnement du
# MÊME tenant (conception, § 5) : le workspace du banc vit dans le tenant réel, il ne peut pas les
# recevoir. D'où cet abonnement du tenant dédié, vide hormis ce groupe, qui ne porte que ce workspace :
# il est la portée de l'affectation Lighthouse (lighthouse.tf), la plus étroite qu'Azure accepte.

# Ses étiquettes : celles du module, et, identity_enabled seul, la moitié d'ARM de l'inscription de
# l'application cible (identity.tf, local.identity_group_tags) — des étiquettes, pas une ressource : le
# groupe ne porte toujours que le workspace. Le workspace garde les seules étiquettes du module.
resource "azurerm_resource_group" "audit" {
  name       = var.resource_group_name
  location   = coalesce(var.resource_group_location, var.location)
  tags       = merge(local.tags, local.identity_group_tags)
  depends_on = [terraform_data.dir_tenant_guard]
}

resource "azurerm_log_analytics_workspace" "audit" {
  name                = var.workspace_name
  location            = var.location
  resource_group_name = azurerm_resource_group.audit.name
  sku                 = "PerGB2018"
  retention_in_days   = var.workspace_retention_days
  daily_quota_gb      = var.workspace_daily_quota_gb
  tags                = local.tags
  depends_on          = [terraform_data.dir_tenant_guard]
}

# Une ressource de NIVEAU TENANT (microsoft.aadiam) : les journaux d'audit d'Entra ID du tenant dédié
# vers son workspace. AuditLogs, toujours (la règle d'annuaire les lit : ajout d'une application, d'un
# principal, d'un identifiant, d'un membre à un rôle) ; SignInLogs seulement si demandé — Entra ID Free
# ne les exporte pas. La pose exige un administrateur du tenant dédié (Administrateur général ou de la
# sécurité), ce qu'est le compte de la fenêtre B.
resource "azurerm_monitor_aad_diagnostic_setting" "audit" {
  name                       = "diag-eregion-dir-tenant-audit"
  log_analytics_workspace_id = azurerm_log_analytics_workspace.audit.id
  depends_on                 = [terraform_data.dir_tenant_guard]

  enabled_log {
    category = "AuditLogs"
  }

  dynamic "enabled_log" {
    for_each = var.sign_in_logs_enabled ? ["SignInLogs"] : []
    content {
      category = enabled_log.value
    }
  }
}
