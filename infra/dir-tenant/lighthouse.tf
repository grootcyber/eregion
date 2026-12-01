# G-T5 (TEN2b, #857) — la délégation Azure Lighthouse : la watch lit le workspace d'audit du tenant
# dédié depuis le tenant réel (expression workspace()), sans identité invitée ni secret dans le tenant
# dédié — une délégation de gestion, pas un principal de l'annuaire (conception, § 5 et § 7).
#
# La PORTÉE (relecture 5.5 de TEN2, reprise telle quelle). Scoper la délégation à la ressource workspace
# seule échoue à l'apply : Azure n'accepte qu'un abonnement ou un groupe de ressources. La DÉFINITION se
# pose sur l'abonnement du tenant dédié, l'AFFECTATION sur le groupe qui ne porte que le workspace
# (workspace.tf) — la portée la plus étroite acceptée. Deux préconditions : le workspace appartient à ce
# groupe ; ce groupe appartient à l'abonnement dédié. Le rôle : Log Analytics Reader, et rien d'autre.
# Le tenant gestionnaire est le tenant RÉEL (real_tenant_id), celui de l'identité de la watch ; la garde
# a prouvé qu'il diffère du tenant dédié.
#
# À mesurer à l'apply : Azure demande que la délégation soit posée par un compte NON INVITÉ du tenant
# dédié, propriétaire de l'abonnement. Si le compte personnel de la fenêtre B est vu comme invité, l'apply
# le dit sur cette ressource : poser alors un utilisateur natif du tenant dédié, propriétaire de
# l'abonnement, et appliquer sous lui (docs/operations.md).

resource "azurerm_lighthouse_definition" "watch_reader" {
  name               = "Eregion - the watch reads the dedicated tenant's audit workspace"
  description        = "Azure Lighthouse: Log Analytics Reader on the resource group that holds only the dedicated tenant's audit workspace, to the watch identity in the real tenant — a cross-tenant read, no guest, no secret (#857)."
  managing_tenant_id = var.real_tenant_id
  # La définition à l'échelle de l'abonnement du tenant dédié (jamais la ressource workspace, refusée à
  # l'apply) ; l'affectation ci-dessous la restreint au groupe du workspace.
  scope      = "/subscriptions/${var.dir_subscription_id}"
  depends_on = [terraform_data.dir_tenant_guard]

  authorization {
    principal_id           = var.watch_principal_id
    role_definition_id     = "73c42c96-874c-492b-b04d-ab87d138a893"
    principal_display_name = "Eregion watch (Imladris) - Log Analytics Reader"
  }
}

resource "azurerm_lighthouse_assignment" "watch_reader" {
  scope                    = azurerm_resource_group.audit.id
  lighthouse_definition_id = azurerm_lighthouse_definition.watch_reader.id
  depends_on               = [terraform_data.dir_tenant_guard]

  lifecycle {
    precondition {
      # L'id d'un workspace est « <id du groupe>/providers/Microsoft.OperationalInsights/workspaces/<ws> » :
      # hors du groupe, la watch lirait hors de la portée donnée, ou le groupe porterait plus que lui.
      condition     = startswith(lower(azurerm_log_analytics_workspace.audit.id), "${lower(azurerm_resource_group.audit.id)}/providers/")
      error_message = "The audit workspace must belong to the delegated resource group (the Lighthouse assignment's scope holds it alone) (#857)."
    }
    precondition {
      # Le groupe de la portée vit dans l'abonnement que la définition scope.
      condition     = startswith(lower(azurerm_resource_group.audit.id), "/subscriptions/${lower(var.dir_subscription_id)}/resourcegroups/")
      error_message = "The delegated resource group must belong to dir_subscription_id, the subscription the Lighthouse definition scopes (#857)."
    }
  }
}
