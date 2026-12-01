# G-T6 (TEN2b, #857) — des identités de test SYNTHÉTIQUES, natives du tenant dédié : du contexte pour
# les journaux d'audit (conception, § 6). Noms génériques seulement (dépôt public, `eregion-test-*`).
# Aucune invitation B2B ni identité invitée vers le tenant réel (§ 7) : des membres du seul tenant dédié,
# sous son domaine initial (<tenant>.onmicrosoft.com, lu d'Entra ID), jamais un domaine du tenant réel.
# Aucun rôle, aucune licence ; comptes désactivés par défaut (seed_accounts_enabled).

data "azuread_domains" "initial" {
  only_initial = true
}

locals {
  seed_domain = var.seed_user_domain != "" ? var.seed_user_domain : data.azuread_domains.initial.domains[0].domain_name
}

# Les utilisateurs : posés seulement avec un mot de passe fourni hors dépôt (TF_VAR_seed_password).
# nonsensitive() sur le TEST du mot de passe : for_each refuse une valeur sensible ; seul « renseigné
# ou non » se lit, jamais la valeur.
resource "azuread_user" "seed" {
  for_each            = nonsensitive(var.seed_password != "") ? toset(var.seed_users) : toset([])
  user_principal_name = "${each.value}@${local.seed_domain}"
  display_name        = each.value
  mail_nickname       = each.value
  password            = var.seed_password
  account_enabled     = var.seed_accounts_enabled
  depends_on          = [terraform_data.dir_tenant_guard]
}

resource "azuread_group" "seed" {
  display_name     = "eregion-dir-tenant-test-users"
  description      = "Synthetic test identities of the dedicated test tenant: context for its audit logs. No real identity, no B2B guest from the real tenant (#857)."
  security_enabled = true
  members          = [for u in azuread_user.seed : u.object_id]
  depends_on       = [terraform_data.dir_tenant_guard]
}
