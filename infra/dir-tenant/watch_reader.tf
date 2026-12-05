# IR1cc (#1602, suite de #547) — le lecteur de la watch dans le tenant de test : derrière
# `watch_reader_enabled`, ÉTEINT par défaut (rien de créé). La watch lit le tenant de test par un
# lecteur à elle (Q9.7, 02/12) : pour écrire le plan d'une carte de ce tenant et vérifier l'acte
# (`accountEnabled` relu ; glorfindel/providers/azure/dir_reader.py). Conception :
# docs/design/reponse-identite.md, § 9.3 (le pont 2) et § 9.4 ; la matrice : docs/design/identites.md
# (`dir-tenant-watch-reader`).
#
# Allumé, ce fichier pose, dans le tenant de test seul, et rien d'autre :
#   - l'application mono-tenant (AzureADMyOrg) du lecteur, sans secret, sans propriétaire nommé, et son
#     principal ;
#   - la partie PUBLIQUE de son certificat, lue du fichier que watch_reader_certificate_path nomme (la
#     clé est tirée sur Imladris par `make imladris-identity-certs` et n'en sort pas) : un seul bloc
#     CERTIFICATE, une fin 91 jours au plus après le plan ;
#   - `Application.Read.All` de Microsoft Graph, consentie par une attribution de rôle d'application :
#     lire les applications et les principaux. Aucun rôle d'annuaire, aucun rôle Azure, aucune écriture.

locals {
  watch_reader_certificate = sensitive(try(file(pathexpand(var.watch_reader_certificate_path)), ""))
}

resource "azuread_application" "watch_reader" {
  count            = var.watch_reader_enabled ? 1 : 0
  display_name     = var.watch_reader_display_name
  description      = "Eregion (IR1cc): the watch's reader in the test tenant. Reads applications and service principals, nothing else. Never the real tenant."
  sign_in_audience = "AzureADMyOrg"
  depends_on       = [terraform_data.dir_tenant_guard]

  required_resource_access {
    resource_app_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]

    resource_access {
      id   = data.azuread_service_principal.msgraph.app_role_ids["Application.Read.All"]
      type = "Role"
    }
  }
}

resource "azuread_service_principal" "watch_reader" {
  count      = var.watch_reader_enabled ? 1 : 0
  client_id  = azuread_application.watch_reader[0].client_id
  depends_on = [terraform_data.dir_tenant_guard]
}

resource "azuread_application_certificate" "watch_reader" {
  count          = var.watch_reader_enabled ? 1 : 0
  application_id = azuread_application.watch_reader[0].id
  type           = "AsymmetricX509Cert"
  encoding       = "pem"
  value          = local.watch_reader_certificate
  end_date       = var.watch_reader_certificate_end_date
  depends_on     = [terraform_data.dir_tenant_guard]

  lifecycle {
    # nonsensitive : le seul résultat du test (vrai ou faux), jamais le contenu du fichier.
    precondition {
      condition     = nonsensitive(can(regex("^\\s*-----BEGIN CERTIFICATE-----\\s+[A-Za-z0-9+/=\\s]+-----END CERTIFICATE-----\\s*$", local.watch_reader_certificate)))
      error_message = "watch_reader_certificate_path: one CERTIFICATE block (PEM), nothing else — missing, or a private key beside it. The key stays on Imladris (make imladris-identity-certs): give its public part (dir-reader.crt)."
    }
    precondition {
      condition     = can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", var.watch_reader_certificate_end_date)) && try(timecmp(var.watch_reader_certificate_end_date, timeadd(plantimestamp(), "2184h")) <= 0, false)
      error_message = "watch_reader_certificate_end_date: the certificate's end in RFC 3339 (UTC), at most 91 days after the plan — missing, unreadable or too far. make dir-tenant-plan reads it from the certificate."
    }
  }
}

# Le consentement : une attribution, une permission, en lecture.
resource "azuread_app_role_assignment" "watch_reader_graph" {
  count               = var.watch_reader_enabled ? 1 : 0
  app_role_id         = data.azuread_service_principal.msgraph.app_role_ids["Application.Read.All"]
  resource_object_id  = data.azuread_service_principal.msgraph.object_id
  principal_object_id = azuread_service_principal.watch_reader[0].object_id
  depends_on          = [terraform_data.dir_tenant_guard]
}
