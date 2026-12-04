# IR1cc (#1602, suite de #547) — `identity`, l'exécuteur d'identité du tenant de test, et l'application
# cible sur laquelle agit son verbe ; derrière `identity_enabled`, ÉTEINT par défaut (rien de créé).
# Conception : docs/design/reponse-identite.md, § 9.3 (les deux ponts, l'inscription en deux moitiés)
# et § 9.4 (ce fichier) ; la matrice : docs/design/identites.md (`dir-tenant-identity`,
# `dir-tenant-target`).
#
# Allumé, ce fichier pose, dans le tenant de test seul, et rien d'autre :
#   - l'application mono-tenant (AzureADMyOrg) `identity`, sans secret, sans propriétaire nommé, et son
#     principal ;
#   - la partie PUBLIQUE de son certificat, lue du fichier qu'identity_certificate_path nomme (la clé
#     est tirée sur Imladris par `make imladris-identity-certs` et n'en sort pas) : un seul bloc
#     CERTIFICATE, une fin 91 jours au plus après le plan — les deux mêmes préconditions que
#     l'injecteur ;
#   - `Application.ReadWrite.OwnedBy` de Microsoft Graph, consentie par une attribution de rôle
#     d'application (l'attribution EST le consentement d'administrateur ; aucun bouton du portail,
#     décision 4 du 01/12) ;
#   - le rôle d'annuaire `Directory Readers`, au tenant (lire l'annuaire) ;
#   - `Log Analytics Reader` sur le groupe du workspace d'audit, et seulement lui (IR1cb vérifie au
#     démarrage qu'il n'y tient rien d'autre : la moitié d'ARM de l'inscription tient parce
#     qu'`identity` ne peut pas écrire les étiquettes du groupe) ;
#   - l'application cible et son principal, dont le principal d'`identity` est le SEUL propriétaire
#     (H-c : de l'application ET du principal ; son verbe désactive puis réactive ce principal), sans
#     identifiant, sans rôle, sans API exposée ; ses étiquettes, la moitié d'Entra de l'inscription :
#     `eregion-target=dir-tenant` (le banc du tenant de test, eregion_core/identity_tenant.py) et
#     `eregion-zone=bench` ;
#   - la moitié d'ARM, sur le groupe du workspace (workspace.tf, local.identity_group_tags) : les mêmes
#     banc et zone, et l'id d'objet de l'application cible dans `eregion-identities`.
# L'injecteur (injector.tf) n'est pas touché : le tftest le relit, drapeau éteint comme allumé.

locals {
  # Sensible : une clé privée collée là par erreur n'apparaît pas dans le diagnostic. Un fichier absent
  # donne "" : sans effet drapeau éteint, refusé par la précondition drapeau allumé.
  identity_certificate = sensitive(try(file(pathexpand(var.identity_certificate_path)), ""))

  # Le rôle d'annuaire, par son identifiant de modèle (le même dans chaque tenant), nommé à côté.
  directory_roles = {
    "Directory Readers" = "88d8e3e3-8f55-4a1e-953a-9b9898b8876b"
  }

  # Le banc du tenant de test et sa zone : la moitié d'Entra (les étiquettes de la cible) et la moitié
  # d'ARM (celles du groupe) disent les mêmes.
  identity_bench = "dir-tenant"
  identity_zone  = "bench"

  # La moitié d'ARM, posée sur le groupe du workspace d'audit (workspace.tf) ; rien drapeau éteint.
  identity_group_tags = var.identity_enabled ? {
    "eregion-target"     = local.identity_bench
    "eregion-zone"       = local.identity_zone
    "eregion-identities" = one(azuread_application.identity_target[*].object_id)
  } : {}
}

resource "azuread_application" "identity" {
  count            = var.identity_enabled ? 1 : 0
  display_name     = var.identity_display_name
  description      = "Eregion (IR1cc): the identity executor of the test tenant. Writes the applications it owns (the target), reads the directory and the audit workspace's group. Never the real tenant."
  sign_in_audience = "AzureADMyOrg"
  depends_on       = [terraform_data.dir_tenant_guard]

  required_resource_access {
    resource_app_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]

    resource_access {
      id   = data.azuread_service_principal.msgraph.app_role_ids["Application.ReadWrite.OwnedBy"]
      type = "Role"
    }
  }
}

resource "azuread_service_principal" "identity" {
  count      = var.identity_enabled ? 1 : 0
  client_id  = azuread_application.identity[0].client_id
  depends_on = [terraform_data.dir_tenant_guard]
}

resource "azuread_application_certificate" "identity" {
  count          = var.identity_enabled ? 1 : 0
  application_id = azuread_application.identity[0].id
  type           = "AsymmetricX509Cert"
  encoding       = "pem"
  value          = local.identity_certificate
  end_date       = var.identity_certificate_end_date
  depends_on     = [terraform_data.dir_tenant_guard]

  lifecycle {
    # nonsensitive : le seul résultat du test (vrai ou faux), jamais le contenu du fichier.
    precondition {
      condition     = nonsensitive(can(regex("^\\s*-----BEGIN CERTIFICATE-----\\s+[A-Za-z0-9+/=\\s]+-----END CERTIFICATE-----\\s*$", local.identity_certificate)))
      error_message = "identity_certificate_path: one CERTIFICATE block (PEM), nothing else — missing, or a private key beside it. The key stays on Imladris (make imladris-identity-certs): give its public part (identity.crt)."
    }
    precondition {
      condition     = can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", var.identity_certificate_end_date)) && try(timecmp(var.identity_certificate_end_date, timeadd(plantimestamp(), "2184h")) <= 0, false)
      error_message = "identity_certificate_end_date: the certificate's end in RFC 3339 (UTC), at most 91 days after the plan — missing, unreadable or too far. make dir-tenant-plan reads it from the certificate."
    }
  }
}

# Le consentement : une attribution, une permission.
resource "azuread_app_role_assignment" "identity_graph" {
  count               = var.identity_enabled ? 1 : 0
  app_role_id         = data.azuread_service_principal.msgraph.app_role_ids["Application.ReadWrite.OwnedBy"]
  resource_object_id  = data.azuread_service_principal.msgraph.object_id
  principal_object_id = azuread_service_principal.identity[0].object_id
  depends_on          = [terraform_data.dir_tenant_guard]
}

# Le rôle d'annuaire, activé dans le tenant s'il ne l'est pas (sans effet s'il l'est), puis attribué au
# tenant entier.
resource "azuread_directory_role" "directory_readers" {
  count       = var.identity_enabled ? 1 : 0
  template_id = local.directory_roles["Directory Readers"]
  depends_on  = [terraform_data.dir_tenant_guard]
}

resource "azuread_directory_role_assignment" "identity_directory_readers" {
  count               = var.identity_enabled ? 1 : 0
  role_id             = azuread_directory_role.directory_readers[0].template_id
  directory_scope_id  = "/"
  principal_object_id = azuread_service_principal.identity[0].object_id
  depends_on          = [terraform_data.dir_tenant_guard]
}

# Log Analytics Reader sur le seul groupe du workspace d'audit : lire ses journaux, jamais écrire ses
# étiquettes.
resource "azurerm_role_assignment" "identity_log_reader" {
  count                = var.identity_enabled ? 1 : 0
  scope                = azurerm_resource_group.audit.id
  role_definition_name = "Log Analytics Reader"
  principal_id         = azuread_service_principal.identity[0].object_id
  principal_type       = "ServicePrincipal"
  depends_on           = [terraform_data.dir_tenant_guard]
}

# L'application cible : celle sur laquelle agit le verbe d'`identity`, et que Jonathan touche au banc
# (un secret ajouté depuis la fenêtre B, Q9.4). Aucun identifiant, aucun droit, aucune API exposée.
resource "azuread_application" "identity_target" {
  count            = var.identity_enabled ? 1 : 0
  display_name     = var.identity_target_display_name
  description      = "Eregion (IR1cc): the target of the identity executor's verb in the test tenant. No credential, no right. Owned by the identity executor alone."
  sign_in_audience = "AzureADMyOrg"
  owners           = [azuread_service_principal.identity[0].object_id]
  tags             = ["eregion-target=${local.identity_bench}", "eregion-zone=${local.identity_zone}"]
  depends_on       = [terraform_data.dir_tenant_guard]
}

resource "azuread_service_principal" "identity_target" {
  count      = var.identity_enabled ? 1 : 0
  client_id  = azuread_application.identity_target[0].client_id
  owners     = [azuread_service_principal.identity[0].object_id]
  depends_on = [terraform_data.dir_tenant_guard]
}
