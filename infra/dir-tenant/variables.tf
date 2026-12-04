# Les variables du tenant de test dédié (TEN2b, #857). Les identifiants (les tenants, l'abonnement,
# l'identité de la watch, le chemin du certificat et sa fin) viennent de l'environnement de la fenêtre B,
# passés par `make dir-tenant-plan` / `dir-tenant-apply` en `-var` (qui prime sur tout *.tfvars) : jamais
# une valeur réelle dans le dépôt. Le reste a un défaut, que dir_tenant.auto.tfvars peut changer (ignoré
# par git ; dir_tenant.auto.tfvars.example).

# ── Les identifiants : la garde de main.tf les relit ────────────────────────────────────────────

variable "dir_tenant_id" {
  description = "Le tenant de test DÉDIÉ (un GUID) : DIR_TENANT de la fenêtre B. Requis, sans défaut : vide ou pas un GUID, la validation refuse avant toute configuration de fournisseur. Jamais le tenant réel (la garde le refuse)."
  type        = string
  nullable    = false

  # TEN2c : aucun défaut, et un GUID exigé. La validation d'une variable s'évalue avant la configuration
  # des fournisseurs qui la lisent ; un tenant vide n'atteint donc jamais un `tenant_id` (le fournisseur se
  # serait configuré sur le tenant de la session az, et azurerm enregistre ses fournisseurs de ressources
  # à sa configuration : une écriture, avant la garde).
  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.dir_tenant_id))
    error_message = "dir_tenant_id: required, an Entra ID tenant id (a GUID) — DIR_TENANT in window B's environment. Nothing is configured nor planned (#857)."
  }
}

variable "real_tenant_id" {
  description = "Le tenant RÉEL (un GUID), relevé en fenêtre A : REAL_TENANT. Requis, sans défaut. Jamais appelé : comparé (la garde refuse s'il vaut dir_tenant_id) et nommé comme tenant gestionnaire de la délégation Lighthouse (celui d'où la watch lit)."
  type        = string
  nullable    = false

  # TEN2c : requis, un GUID — sans lui, la non-égalité avec le tenant dédié ne se prouve pas.
  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.real_tenant_id))
    error_message = "real_tenant_id: required, an Entra ID tenant id (a GUID) — REAL_TENANT, read in window A. Nothing is configured nor planned (#857)."
  }
}

variable "dir_subscription_id" {
  description = "L'abonnement LIÉ AU TENANT DÉDIÉ (un GUID) : DIR_SUB. Il ne porte que le groupe du workspace d'audit. Ce n'est PAS l'abonnement de test de R2b, qui vit dans le tenant réel. La garde vérifie qu'il appartient au tenant dédié."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.dir_subscription_id))
    error_message = "dir_subscription_id: an Azure subscription id (a GUID)."
  }
}

variable "watch_principal_id" {
  description = "L'object id de l'identité de la watch (l'identité managée d'Imladris), DANS le tenant réel, relevé en fenêtre A : WATCH_OID (terraform -chdir=infra/glorfindel-host output -raw principal_id). La délégation Lighthouse lui donne Log Analytics Reader sur le seul groupe du workspace."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.watch_principal_id))
    error_message = "watch_principal_id: the watch identity's object id (a GUID), never its client id."
  }
}

# ── G-T2 : le groupe et le workspace d'audit ────────────────────────────────────────────────────

variable "location" {
  description = "La région du workspace d'audit. francecentral (défaut) : westeurope refuse les nouveaux abonnements (RequestDisallowedByAzure, 01/12)."
  type        = string
  default     = "francecentral"
  nullable    = false
}

variable "resource_group_location" {
  description = "La région (métadonnée) du groupe du workspace. null (défaut) : celle du workspace (location). Le groupe fait à la main le 01/12 (westeurope) a été recréé par le module le même jour : plus rien à importer, garder null. Changer la région d'un groupe existant le recrée, et le workspace avec lui."
  type        = string
  default     = null
}

variable "resource_group_name" {
  description = "Le groupe qui ne porte QUE le workspace d'audit : la portée de l'affectation Lighthouse. Garder ce groupe vide hormis le workspace."
  type        = string
  default     = "rg-audit-annuaire"
  nullable    = false

  validation {
    # Never ending in a period (Azure's rule): never `.` nor `..` either. A letter, a digit or `_` first,
    # as eregion_core/identity_tenant.py reads EREGION_IDENTITY_RG (IR1cb).
    condition     = can(regex("^[A-Za-z0-9_]([A-Za-z0-9._()-]{0,88}[A-Za-z0-9_()-])?$", var.resource_group_name))
    error_message = "resource_group_name: a resource group name, never a path, never ending in a period."
  }
}

variable "workspace_name" {
  description = "Le workspace Log Analytics qui reçoit les AuditLogs du tenant dédié."
  type        = string
  default     = "law-audit-annuaire"
  nullable    = false
}

variable "workspace_retention_days" {
  description = "La rétention du workspace d'audit, en jours (30 : le minimum gratuit)."
  type        = number
  default     = 30
  nullable    = false
}

variable "workspace_daily_quota_gb" {
  description = "Le plafond d'ingestion du workspace, en Go par jour (1 par défaut : les AuditLogs d'un annuaire jetable pèsent quelques Mo) ; -1 : sans plafond. Un plafond atteint coupe l'ingestion jusqu'au lendemain."
  type        = number
  default     = 1
  nullable    = false
}

# ── G-T4 : le paramètre de diagnostic d'Entra ID ────────────────────────────────────────────────

variable "sign_in_logs_enabled" {
  description = "Router aussi SignInLogs. false (défaut) : Entra ID Free ne les exporte pas (le diagnostic serait refusé) ; AuditLogs suffit à la règle d'annuaire."
  type        = bool
  default     = false
  nullable    = false
}

# ── G-T3 : l'application native de l'injecteur ──────────────────────────────────────────────────

variable "app_display_name" {
  description = "Le nom de l'application native de l'injecteur dans le tenant dédié."
  type        = string
  default     = "eregion-dir-injector"
  nullable    = false
}

variable "graph_app_permissions" {
  description = "Les permissions d'application de Microsoft Graph de l'injecteur, chacune consentie par une attribution (azuread_app_role_assignment). Le défaut est le minimum supposé du warmup ; l'élargir (la variante .All de la première) est la mesure du banc, dans dir_tenant.auto.tfvars."
  type        = list(string)
  default     = ["Application.ReadWrite.OwnedBy", "RoleManagement.ReadWrite.Directory"]
  nullable    = false

  validation {
    condition     = length(var.graph_app_permissions) > 0 && length(var.graph_app_permissions) == length(distinct(var.graph_app_permissions)) && alltrue([for p in var.graph_app_permissions : can(regex("^[A-Z][A-Za-z]+(\\.[A-Z][A-Za-z]+)+$", p))])
    error_message = "graph_app_permissions: one or more Microsoft Graph application permission names (Resource.Verb[.Scope]), each named once."
  }
}

variable "client_certificate_path" {
  description = "Le chemin de la partie PUBLIQUE du certificat de l'injecteur (PEM, un seul bloc CERTIFICATE), hors du dépôt : DIR_CERT, par défaut ~/eregion-secrets/dir-client.crt. Jamais la clé privée : le plan la refuse. (Le run, lui, lit le PKCS#12 dir-client-cert.pfx sur Orodruin.)"
  type        = string
  default     = "~/eregion-secrets/dir-client.crt"
  nullable    = false
}

variable "client_certificate_end_date" {
  description = "La fin du certificat (RFC 3339, UTC), que make dir-tenant-plan lit du certificat lui-même (openssl x509 -enddate) : posée telle quelle sur l'identifiant de l'application, 91 jours au plus après le plan."
  type        = string
  nullable    = false
}

# ── G-T6 : les identités de test synthétiques ──────────────────────────────────────────────────

variable "seed_users" {
  description = "Les parties locales (avant le @) des utilisateurs de test SYNTHÉTIQUES, natifs du tenant dédié. Noms génériques seulement (dépôt public). Posés seulement avec seed_password."
  type        = list(string)
  default     = ["eregion-test-alice", "eregion-test-bob"]
  nullable    = false

  validation {
    condition     = alltrue([for u in var.seed_users : can(regex("^eregion-test-[a-z0-9-]+$", u))])
    error_message = "seed_users: generic synthetic names only, each « eregion-test-<name> » — never a real person."
  }
}

variable "seed_user_domain" {
  description = "Le domaine des UPN des utilisateurs de test. Vide (défaut) : le domaine initial du tenant dédié (<tenant>.onmicrosoft.com), lu d'Entra ID — jamais un domaine du tenant réel."
  type        = string
  default     = ""
  nullable    = false
}

variable "seed_password" {
  description = "Le mot de passe initial des utilisateurs de test, fourni HORS DÉPÔT à l'apply (TF_VAR_seed_password, depuis un fichier hors dépôt) ; jamais une valeur dans le dépôt. Vide (défaut) : aucun utilisateur posé, le groupe seul."
  type        = string
  default     = ""
  sensitive   = true
  nullable    = false
}

variable "seed_accounts_enabled" {
  description = "Les comptes de test peuvent-ils se connecter. false (défaut) : ils existent (du contexte dans les AuditLogs), personne ne s'y connecte."
  type        = bool
  default     = false
  nullable    = false
}

# ── IR1cc : l'exécuteur d'identité et le lecteur de la watch, chacun derrière son drapeau ────────
# Les deux drapeaux s'allument dans dir_tenant.auto.tfvars (le geste 3 de docs/design/reponse-identite.md,
# § 9.6) ; les deux parties publiques sont lues là où `make imladris-identity-certs` les a écrites
# (~/eregion-secrets/identity.crt, ~/eregion-secrets/dir-reader.crt), passées par make dir-tenant-plan.

variable "identity_enabled" {
  description = "Poser `identity`, l'exécuteur d'identité du tenant de test, et l'application cible (identity.tf). false (défaut) : rien de créé, rien d'étiqueté."
  type        = bool
  default     = false
  nullable    = false
}

variable "identity_display_name" {
  description = "Le nom de l'application d'`identity` dans le tenant de test."
  type        = string
  default     = "eregion-identity"
  nullable    = false
}

variable "identity_target_display_name" {
  description = "Le nom de l'application cible, dont `identity` est le seul propriétaire."
  type        = string
  default     = "eregion-dir-target"
  nullable    = false
}

variable "identity_certificate_path" {
  description = "Le chemin de la partie PUBLIQUE du certificat d'`identity` (PEM, un seul bloc CERTIFICATE), hors du dépôt : DIR_IDENTITY_CERT, par défaut ~/eregion-secrets/identity.crt (écrit par make imladris-identity-certs). Jamais la clé privée : elle reste sur Imladris."
  type        = string
  default     = "~/eregion-secrets/identity.crt"
  nullable    = false
}

variable "identity_certificate_end_date" {
  description = "La fin du certificat d'`identity` (RFC 3339, UTC), que make dir-tenant-plan lit du certificat : 91 jours au plus après le plan. Vide : le certificat absent (refusé si identity_enabled)."
  type        = string
  default     = ""
  nullable    = false
}

variable "watch_reader_enabled" {
  description = "Poser le lecteur de la watch dans le tenant de test (watch_reader.tf). false (défaut) : rien de créé."
  type        = bool
  default     = false
  nullable    = false
}

variable "watch_reader_display_name" {
  description = "Le nom de l'application du lecteur de la watch dans le tenant de test."
  type        = string
  default     = "eregion-dir-reader"
  nullable    = false
}

variable "watch_reader_certificate_path" {
  description = "Le chemin de la partie PUBLIQUE du certificat du lecteur (PEM, un seul bloc CERTIFICATE), hors du dépôt : DIR_READER_CERT, par défaut ~/eregion-secrets/dir-reader.crt (écrit par make imladris-identity-certs). Jamais la clé privée : elle reste sur Imladris."
  type        = string
  default     = "~/eregion-secrets/dir-reader.crt"
  nullable    = false
}

variable "watch_reader_certificate_end_date" {
  description = "La fin du certificat du lecteur (RFC 3339, UTC), que make dir-tenant-plan lit du certificat : 91 jours au plus après le plan. Vide : le certificat absent (refusé si watch_reader_enabled)."
  type        = string
  default     = ""
  nullable    = false
}
