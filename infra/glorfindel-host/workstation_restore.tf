# La paire du poste (TOT1e, #1820 ; décision de Jonathan du 07/12 : « une paire à lui ») — le principal
# sous lequel `make bench-restore` restaure depuis le poste de l'opérateur, distinct de celui de la
# console : les rôles de restore de la console se retirent (TOT1, docs/operations.md, « Allumer le
# restore depuis un bouton ») sans que le restore du poste tombe avec eux.
#
# Ce que ce fichier pose, et rien d'autre :
#   - une application mono-tenant (AzureADMyOrg), sans secret, sans propriétaire nommé, et son
#     principal ;
#   - « Eregion Glorfindel Restore » et Reader sur le seul groupe du banc, et sur le groupe du coffre
#     s'il est distinct (restore_vault_resource_group) — jamais l'abonnement ; Reader parce qu'un restore
#     lit la VM, ses disques et les jobs du coffre avant de toucher à rien (le rôle Restore ne lit pas) ;
#   - son object id ajouté aux principaux qui restaurent (restore_executor.tf,
#     local.restore_principals_all) : « Restore Neutralize » par VM de restore_vms, « Restore Staging »
#     sur le seul compte de transit. Les trois rôles de restore, aucun autre rôle d'Eregion ;
#   - la partie publique de son certificat (workstation_restore_certificate), exigée : la clé est tirée
#     sur le poste de l'opérateur (`make bench-restore-key`) et n'en sort jamais — ni ici, ni dans
#     l'état, ni sur Imladris, ni dans une image. Jamais un secret client : il vivrait dans l'état.
#
# Ce principal n'est pas celui d'Imladris : rien sur l'hôte ne le lit, ni host.env ni le compose. Il vit
# dans cet état parce que les données du banc, du coffre et du compte de transit y sont déjà, et le
# fournisseur azuread aussi (aucun fournisseur nouveau, le verrou inchangé). Un `make imladris-down`
# le détruit avec le reste : rebâti, il a un nouveau client id, à reporter sur le poste.
#
# Désactivé par défaut : `workstation_restore_enabled = true` dans workstation_restore.auto.tfvars
# (ignoré par git ; workstation_restore.auto.tfvars.example), puis `make imladris-plan`, relu, puis
# `make imladris-up` sans YES — par Jonathan, sous un az login qui peut créer une application et
# attribuer un rôle (docs/operations.md, « La paire du poste »). Désactivé, rien ne s'exécute dans le
# tenant (`count`, `for_each`).

locals {
  workstation_restore_groups = var.workstation_restore_enabled ? merge(
    { bench = data.azurerm_resource_group.bench.id },
    local.restore_vault_distinct ? { vault = data.azurerm_resource_group.restore_vault[0].id } : {}
  ) : {}
  # Son object id, nommé « workstation » parmi les principaux qui restaurent (restore_executor.tf).
  workstation_restore_principal = var.workstation_restore_enabled ? { workstation = azuread_service_principal.workstation_restore[0].object_id } : {}
}

resource "azuread_application" "workstation_restore" {
  count            = var.workstation_restore_enabled ? 1 : 0
  display_name     = "eregion-workstation-restore"
  sign_in_audience = "AzureADMyOrg"

  lifecycle {
    # Sans certificat, le principal existerait sans que personne puisse s'en servir : la clé d'abord.
    precondition {
      condition     = var.workstation_restore_certificate != ""
      error_message = "workstation_restore_certificate vide : tire la clé sur le poste (make bench-restore-key), colle la partie publique (cert.pem), puis relance le plan."
    }
  }
}

resource "azuread_service_principal" "workstation_restore" {
  count     = var.workstation_restore_enabled ? 1 : 0
  client_id = azuread_application.workstation_restore[0].client_id
}

resource "azuread_application_certificate" "workstation_restore" {
  count          = var.workstation_restore_enabled && var.workstation_restore_certificate != "" ? 1 : 0
  application_id = azuread_application.workstation_restore[0].id
  type           = "AsymmetricX509Cert"
  value          = var.workstation_restore_certificate
}

resource "azurerm_role_assignment" "workstation_restore_reader" {
  for_each             = local.workstation_restore_groups
  scope                = each.value
  role_definition_name = "Reader"
  principal_id         = azuread_service_principal.workstation_restore[0].object_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_role_assignment" "workstation_restore_restore" {
  for_each             = local.workstation_restore_groups
  scope                = each.value
  role_definition_name = "Eregion Glorfindel Restore"
  principal_id         = azuread_service_principal.workstation_restore[0].object_id
  principal_type       = "ServicePrincipal"
}
