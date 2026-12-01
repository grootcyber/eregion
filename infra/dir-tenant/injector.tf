# G-T3 (TEN2b, #857) — l'application native de l'injecteur d'annuaire, DANS le tenant dédié : celle
# sous laquelle Stratus joue une technique d'annuaire (son warmup écrit l'annuaire). Une identité managée
# vit dans un seul tenant (celui d'Orodruin) et ne peut tenir de rôle d'annuaire ailleurs (conception,
# § 2) : d'où cette application, native au tenant dédié, dont les écritures de Graph ne portent que sur
# cet annuaire jetable — un credential du tenant dédié ne peut pas émettre de jeton pour le tenant réel.
#
# Ce que ce fichier pose, et rien d'autre :
#   - une application mono-tenant (AzureADMyOrg), sans secret, sans propriétaire nommé, et son
#     principal ;
#   - la partie PUBLIQUE de son certificat, lue du fichier que client_certificate_path nomme (un seul
#     bloc CERTIFICATE : une clé privée collée là arrête le plan avant d'entrer dans l'état, et le
#     diagnostic ne la montre pas, la valeur est sensible). La clé et le PKCS#12 du run restent hors du
#     dépôt et hors de l'état (~/eregion-secrets/), jamais une tls_private_key ;
#   - une attribution de rôle d'application de Microsoft Graph par permission de graph_app_permissions.
#     L'attribution EST le consentement d'administrateur : le 01/12, `az ad app permission admin-consent`
#     n'a rien fait sous un administrateur au compte personnel, seul le bouton du portail a marché ;
#     l'attribution le remplace, déclarée et relue au plan. required_resource_access ne fait que dire au
#     portail ce qui est demandé.
# Graph est trouvé par son identifiant publié (azuread_application_published_app_ids), jamais écrit ici.

locals {
  # Sensible : une clé privée collée là par erreur n'apparaît pas dans le diagnostic de la précondition.
  # Un fichier absent donne "" et la précondition le dit.
  client_certificate = sensitive(try(file(pathexpand(var.client_certificate_path)), ""))
}

data "azuread_application_published_app_ids" "well_known" {}

data "azuread_service_principal" "msgraph" {
  client_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]
}

resource "azuread_application" "injector" {
  display_name     = var.app_display_name
  description      = "Eregion (TEN2b, #857): the directory injector's native application, in the dedicated test tenant only. Stratus plays a directory technique under it; never the real tenant."
  sign_in_audience = "AzureADMyOrg"
  depends_on       = [terraform_data.dir_tenant_guard]

  required_resource_access {
    resource_app_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]

    dynamic "resource_access" {
      for_each = toset(var.graph_app_permissions)
      content {
        id   = data.azuread_service_principal.msgraph.app_role_ids[resource_access.value]
        type = "Role"
      }
    }
  }
}

resource "azuread_service_principal" "injector" {
  client_id  = azuread_application.injector.client_id
  depends_on = [terraform_data.dir_tenant_guard]
}

resource "azuread_application_certificate" "injector" {
  application_id = azuread_application.injector.id
  type           = "AsymmetricX509Cert"
  encoding       = "pem"
  value          = local.client_certificate
  end_date       = var.client_certificate_end_date
  depends_on     = [terraform_data.dir_tenant_guard]

  lifecycle {
    # nonsensitive : le seul résultat du test (vrai ou faux), jamais le contenu du fichier.
    precondition {
      condition     = nonsensitive(can(regex("^\\s*-----BEGIN CERTIFICATE-----\\s+[A-Za-z0-9+/=\\s]+-----END CERTIFICATE-----\\s*$", local.client_certificate)))
      error_message = "client_certificate_path: one CERTIFICATE block (PEM), nothing else — missing, or a private key beside it. Never the private key in Terraform: give the public part (dir-client.crt)."
    }
    # Une identité à durée courte : la fin du certificat, 91 jours au plus après le plan (90, et un jour
    # de marge). Pas de borne basse : une fin passée passe le plan (des tests qui ne vieillissent pas).
    precondition {
      condition     = can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", var.client_certificate_end_date)) && try(timecmp(var.client_certificate_end_date, timeadd(plantimestamp(), "2184h")) <= 0, false)
      error_message = "client_certificate_end_date: the certificate's end in RFC 3339 (UTC), at most 91 days after the plan — missing, unreadable or too far. make dir-tenant-plan reads it from the certificate."
    }
  }
}

# Le consentement : une attribution par permission listée, rien de plus.
resource "azuread_app_role_assignment" "graph_write" {
  for_each            = toset(var.graph_app_permissions)
  app_role_id         = data.azuread_service_principal.msgraph.app_role_ids[each.value]
  principal_object_id = azuread_service_principal.injector.object_id
  resource_object_id  = data.azuread_service_principal.msgraph.object_id
  depends_on          = [terraform_data.dir_tenant_guard]
}
