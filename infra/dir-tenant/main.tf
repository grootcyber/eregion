# Le tenant de test DÉDIÉ des techniques d'annuaire (TEN2b, Partie de #857) — un module racine À PART,
# son état à lui, appliqué par l'opérateur depuis la fenêtre B : la session az du tenant dédié
# (AZURE_CONFIG_DIR à part), aucune variable ARM_* ni AZURE_* d'identité. Conception :
# docs/design/tenant-test-annuaire.md ; les gestes : docs/operations.md, « Le tenant de test dédié ».
#
# Pourquoi un module à part (décision de Jonathan, 01/12). Le tenant dédié vit sous un compte
# Microsoft SÉPARÉ (une inscription Azure gratuite : le tenant de base n'a pas de licence Entra
# payante, Microsoft y refuse un tenant gouverné) ; AUCUNE identité n'a accès aux deux tenants. TEN2
# avait posé ces ressources dans Orodruin (fournisseurs alias dir_tenant) : un apply aurait dû
# s'authentifier aux deux tenants à la fois et réappliquer Orodruin. Ici, le tenant réel n'est jamais
# appelé : son id n'entre que pour être COMPARÉ (la garde) et NOMMÉ (le tenant gestionnaire de la
# délégation Lighthouse, d'où la watch lit).
#
# Ce que ce module pose, dans le tenant dédié seul :
#   G-T2  un groupe qui ne porte que le workspace d'audit, et ce workspace (francecentral : westeurope
#         refuse les nouveaux abonnements, RequestDisallowedByAzure) — workspace.tf ;
#   G-T3  l'application native de l'injecteur, son principal, la partie PUBLIQUE de son certificat, et
#         une attribution de rôle d'application de Microsoft Graph par permission listée — c'est le
#         consentement d'administrateur, sans le bouton du portail — injector.tf ;
#   G-T4  le paramètre de diagnostic d'Entra ID : AuditLogs → le workspace — workspace.tf ;
#   G-T5  la délégation Azure Lighthouse : Log Analytics Reader à l'identité de la watch, depuis le
#         tenant réel, sur le seul groupe du workspace — lighthouse.tf ;
#   G-T6  des identités de test synthétiques, natives du tenant dédié, sans invitation B2B — seed.tf ;
#   IR1cc l'exécuteur d'identité et sa cible — identity.tf ; le lecteur de la watch — watch_reader.tf ;
#         chacun derrière son drapeau, éteint par défaut (rien de créé).
# Jamais ici : une clé privée (le certificat est lu en PEM public ; aucune tls_private_key), un secret
# client, un credential d'Orodruin dans ce tenant (le bornage structurel, § 4a), une identité invitée.

terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
  }
  required_version = ">= 1.5"
}

# Le tenant et l'abonnement DÉDIÉS, écrits dans la configuration des deux fournisseurs, sans repli : un
# jeton ne se demande qu'au tenant dédié, quelle que soit la session az. Leurs variables n'ont pas de
# défaut et leur validation exige un GUID (variables.tf) : elle s'évalue AVANT la configuration des
# fournisseurs, qui les lisent — un tenant vide ne laisse donc jamais un fournisseur se configurer sur le
# tenant de la session az (azurerm enregistre ses fournisseurs de ressources à sa configuration : une
# écriture, avant que la garde ne lise quoi que ce soit). Depuis la fenêtre A, le compte du tenant réel
# n'a pas accès au tenant dédié : le jeton de ce tenant ne s'obtient pas, et la configuration échoue
# (attendu, pas mesuré). Si une session y avait accès, la garde refuse au plan (3, 4).
provider "azurerm" {
  features {}
  subscription_id = var.dir_subscription_id
  tenant_id       = var.dir_tenant_id

  # Les fournisseurs de ressources : enregistrés à la main le 01/12 (G-T2). Ici, ces trois seulement,
  # enregistrés au démarrage s'ils manquent, sans effet s'ils le sont ; aucun autre de l'ensemble « core »
  # que le fournisseur enregistre par défaut. Rien dans l'état.
  resource_provider_registrations = "none"
  resource_providers_to_register  = ["Microsoft.OperationalInsights", "Microsoft.Insights", "Microsoft.ManagedServices"]
}

provider "azuread" {
  tenant_id = var.dir_tenant_id
}

# Qui est authentifié, et où vit l'abonnement — lus au plan, relus par la garde.
data "azurerm_client_config" "current" {}

data "azuread_client_config" "current" {}

data "azurerm_subscription" "current" {}

locals {
  guid = "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
  tags = {
    project    = "eregion"
    managed-by = "terraform"
    eregion    = "dir-tenant-audit"
    # Volontairement PAS de `eregion-target` ni d'`eregion-zone` ici : le workspace n'est pas une cible.
    # Seul le groupe les porte, et seulement avec identity_enabled (IR1cc, identity.tf).
  }
}

# La garde, fail-closed. En Terraform, un `check` raté n'est qu'un avertissement ; le refus est une
# `precondition`, sur une ressource dont dépend chaque ressource du module (depends_on) : un plan qui
# la manque échoue avant de rien poser. La ressource n'écrit rien (terraform_data) ; ses préconditions
# lisent trois sources de données, des lectures faites au plan, après la configuration des fournisseurs.
# Quatre refus :
#   (1) les deux tenants renseignés, chacun un GUID (un nom de domaine ne se compare pas) — la
#       validation des variables le refuse déjà, plus tôt ; redit ici, si une validation venait à se
#       relâcher ;
#   (2) le tenant dédié DIFFÉRENT du tenant réel — une écriture d'annuaire n'atteint jamais le réel ;
#   (3) la session authentifiée est celle du tenant dédié. Côté azuread, le tenant du client lu au plan.
#       Côté azurerm, presque une tautologie : `tenant_id` est écrit dans le fournisseur, et
#       `azurerm_client_config` rend ce tenant-là ; gardé comme filet, il ne prouve presque rien ;
#   (4) l'abonnement appartient au tenant dédié (son tenant d'attache, lu d'Azure) : jamais un
#       abonnement du tenant réel. C'est le vrai contrôle côté ARM : il lit l'abonnement, pas la
#       configuration.
resource "terraform_data" "dir_tenant_guard" {
  input = var.dir_tenant_id

  lifecycle {
    precondition {
      condition     = can(regex(local.guid, var.dir_tenant_id)) && can(regex(local.guid, var.real_tenant_id))
      error_message = "dir_tenant_id and real_tenant_id: both required, each a tenant GUID (DIR_TENANT and REAL_TENANT in window B's environment; make dir-tenant-plan passes them). Nothing is planned (#857)."
    }
    precondition {
      condition     = lower(var.dir_tenant_id) != lower(var.real_tenant_id)
      error_message = "dir_tenant_id equals real_tenant_id: the dedicated test tenant must be another tenant — a directory write there would reach the whole real directory. Nothing is planned (#857)."
    }
    precondition {
      condition     = lower(data.azuread_client_config.current.tenant_id) == lower(var.dir_tenant_id)
      error_message = "The authenticated tenant (azuread) is not dir_tenant_id: this plan runs from window B only (source the dedicated tenant's .envrc: its own AZURE_CONFIG_DIR, no ARM_* nor AZURE_* identity). Nothing is planned (#857)."
    }
    precondition {
      condition     = lower(data.azurerm_client_config.current.tenant_id) == lower(var.dir_tenant_id)
      error_message = "The authenticated tenant (azurerm) is not dir_tenant_id: this plan runs from window B only. Nothing is planned (#857)."
    }
    precondition {
      condition     = lower(data.azurerm_subscription.current.tenant_id) == lower(var.dir_tenant_id)
      error_message = "dir_subscription_id belongs to another tenant than dir_tenant_id: only the dedicated tenant's own subscription holds the audit workspace. Nothing is planned (#857)."
    }
  }
}
