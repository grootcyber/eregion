# Le tenant de test DÉDIÉ pour les techniques d'annuaire (TEN2, #857).
# docs/design/tenant-test-annuaire.md, § 5 et § 8. Gestes de l'opérateur, jamais une session ;
# plan montré avant. Tout est ÉTEINT par défaut (dir_tenant_guardrails_enabled = false) : un apply
# normal d'Orodruin n'y touche pas. Les ressources vivent dans le TENANT DÉDIÉ (alias azuread /
# azurerm sur ce tenant), jamais le tenant réel d'Orodruin.
#
# Pourquoi un tenant à part : une technique d'annuaire a besoin, au warmup, d'écritures Graph
# privilégiées, à l'échelle du tenant. Le contrat d'Orodruin les refuse à raison sur le tenant réel
# (GRAPH_READ_ONLY, assess_graph, inchangés). Le tenant dédié borne ce rayon de souffle à un
# annuaire jetable. La frontière est STRUCTURELLE (frontière de tenant) : Orodruin ne lit RIEN ici
# (décision A). Ce fichier pose, sur le tenant dédié :
#
#   (a) le paramètre de diagnostic Entra (AuditLogs, SignInLogs) → le workspace du tenant dédié,
#       pour que la technique apparaisse dans les journaux ;
#   (b) la délégation Azure Lighthouse (Log Analytics Reader, sur le SEUL workspace) à l'identité
#       de la watch, DANS le tenant d'Orodruin — une lecture cross-tenant sans identité invitée ni
#       secret (§ 5, reco) ;
#   (c) des identités de test SYNTHÉTIQUES (noms génériques, repo public — jamais de vrais), pour
#       donner du contexte aux journaux d'audit ; aucune invitation B2B vers le tenant réel (§ 7).

# Le fournisseur azurerm du tenant dédié. Vide (défaut) → null : il retombe sur l'abonnement /
# tenant d'Orodruin, mais aucune ressource ne l'emploie (count 0), il reste inerte. Activé, il vise
# le tenant dédié et son abonnement (celui qui porte le workspace des AuditLogs).
provider "azurerm" {
  alias           = "dir_tenant"
  subscription_id = var.dir_tenant_subscription_id != "" ? var.dir_tenant_subscription_id : null
  tenant_id       = var.dir_tenant_id != "" ? var.dir_tenant_id : null
  features {}
}

# Le fournisseur azuread du tenant dédié, sous le az login de l'opérateur (jamais un principal ni
# l'identité managée d'Orodruin — une identité managée vit dans un seul tenant, § 2).
provider "azuread" {
  alias     = "dir_tenant"
  tenant_id = var.dir_tenant_id != "" ? var.dir_tenant_id : null
}

# Première ligne de défense (§ 4, miroir de stratus_guard) : activé, le tenant dédié doit être
# renseigné et DIFFÉRENT du tenant réel d'Orodruin. En Terraform, un `check` raté n'est qu'un
# AVERTISSEMENT ; le refus est une `precondition`, sur une ressource dont dépendent les garde-fous :
# un plan qui vise le tenant réel échoue avant de rien poser — jamais d'écriture d'annuaire sur le
# tenant réel. Inerte (aucun appel au cloud), sans count : elle porte seule la garde.
resource "terraform_data" "dir_tenant_guard" {
  input = var.dir_tenant_id

  lifecycle {
    precondition {
      condition = !var.dir_tenant_guardrails_enabled || (
        var.dir_tenant_id != "" &&
        lower(var.dir_tenant_id) != lower(data.azurerm_subscription.current.tenant_id)
      )
      error_message = "dir_tenant_guardrails_enabled : renseigne dir_tenant_id (le tenant de test DÉDIÉ), et jamais le tenant réel d'Orodruin — une écriture d'annuaire y atteindrait tout l'annuaire réel (#857)."
    }
  }
}

# ── (a) Le paramètre de diagnostic Entra du tenant dédié → son workspace ─────────────────────
# Ressource de NIVEAU TENANT (azurerm_monitor_aad_diagnostic_setting) : elle route les journaux
# d'audit d'Entra ID du tenant dédié vers son propre workspace Log Analytics (le workspace du banc
# vit dans le tenant réel, inutilisable pour les logs du tenant dédié, § 5). AuditLogs d'abord,
# SignInLogs si une règle les lit (var.dir_tenant_audit_categories).
resource "azurerm_monitor_aad_diagnostic_setting" "dir_tenant_audit" {
  count                      = var.dir_tenant_guardrails_enabled && var.dir_tenant_workspace_id != "" ? 1 : 0
  provider                   = azurerm.dir_tenant
  depends_on                 = [terraform_data.dir_tenant_guard]
  name                       = "diag-eregion-dir-tenant-audit"
  log_analytics_workspace_id = var.dir_tenant_workspace_id

  dynamic "enabled_log" {
    for_each = toset(var.dir_tenant_audit_categories)
    content {
      category = enabled_log.value
    }
  }
}

# ── (b) La délégation Azure Lighthouse — la watch lit le workspace d'audit, cross-tenant ─────
# Reco § 5 : une délégation de gestion déléguée donne à l'identité de la watch, DANS le tenant
# d'Orodruin, le rôle Log Analytics Reader. La watch lit alors ce workspace depuis son propre
# tenant (expression workspace()), sans identité invitée ni secret dans le tenant dédié — Lighthouse
# est une délégation, pas un principal de l'annuaire (§ 7).
#
# La PORTÉE (relecture 5.5) : scoper la délégation à la ressource workspace SEULE échoue à l'apply.
# La définition se pose donc sur l'ABONNEMENT du tenant dédié (/subscriptions/<dédié>), et
# l'affectation sur un GROUPE DE RESSOURCES dédié qui ne porte que le workspace
# (var.dir_tenant_workspace_rg_id) — la portée la plus étroite qu'Azure accepte. Une precondition
# vérifie que le workspace appartient à ce groupe. Le tenant gestionnaire (managing) est celui
# d'Orodruin, lu du data, jamais écrit en dur.
resource "azurerm_lighthouse_definition" "watch_reader" {
  count              = var.dir_tenant_guardrails_enabled && var.dir_tenant_subscription_id != "" && var.dir_tenant_workspace_rg_id != "" && var.dir_tenant_workspace_id != "" && var.watch_principal_id != "" ? 1 : 0
  provider           = azurerm.dir_tenant
  depends_on         = [terraform_data.dir_tenant_guard]
  name               = "Eregion — la watch lit le workspace d'audit du tenant dédié"
  description        = "Délégation Azure Lighthouse : Log Analytics Reader sur le groupe de ressources dédié (qui ne porte que le workspace d'audit) du tenant dédié, à l'identité de la watch dans le tenant d'Orodruin — lecture cross-tenant, sans identité invitée ni secret (#857, § 5)."
  managing_tenant_id = data.azurerm_subscription.current.tenant_id
  # La définition se pose à l'échelle de l'abonnement du tenant dédié (jamais la ressource workspace,
  # refusée à l'apply) ; l'affectation ci-dessous la restreint au groupe de ressources du workspace.
  scope = "/subscriptions/${var.dir_tenant_subscription_id}"

  authorization {
    # watch_principal_id = l'identité de la watch hébergée (la MÊME variable qu'Imladris lit dans
    # l'état de infra/glorfindel-host), DANS le tenant d'Orodruin.
    principal_id = var.watch_principal_id
    # Log Analytics Reader (rôle intégré) — et rien d'autre : la portée exacte se mesure au banc.
    role_definition_id     = "73c42c96-874c-492b-b04d-ab87d138a893"
    principal_display_name = "Eregion watch (Imladris) — Log Analytics Reader"
  }
}

resource "azurerm_lighthouse_assignment" "watch_reader" {
  count      = var.dir_tenant_guardrails_enabled && var.dir_tenant_subscription_id != "" && var.dir_tenant_workspace_rg_id != "" && var.dir_tenant_workspace_id != "" && var.watch_principal_id != "" ? 1 : 0
  provider   = azurerm.dir_tenant
  depends_on = [terraform_data.dir_tenant_guard]
  # La portée de la délégation : le groupe de ressources dédié qui ne porte que le workspace d'audit
  # — la portée la plus étroite qu'Azure accepte pour Lighthouse (jamais la ressource workspace).
  scope                    = var.dir_tenant_workspace_rg_id
  lighthouse_definition_id = azurerm_lighthouse_definition.watch_reader[0].id

  lifecycle {
    precondition {
      # Le workspace d'audit (destination du diagnostic) doit appartenir au groupe de ressources
      # dédié scopé par la délégation : sinon la watch lirait un workspace hors de la portée donnée,
      # ou le groupe porterait plus que le workspace. L'id d'un workspace est
      # « <rg_id>/providers/Microsoft.OperationalInsights/workspaces/<ws> ».
      condition     = var.dir_tenant_workspace_id == "" || startswith(lower(var.dir_tenant_workspace_id), "${lower(var.dir_tenant_workspace_rg_id)}/providers/")
      error_message = "dir_tenant_workspace_rg_id : le workspace d'audit (dir_tenant_workspace_id) doit appartenir à ce groupe de ressources dédié (la portée de la délégation Lighthouse ne porte que lui) (#857, § 5)."
    }
    precondition {
      # Le groupe de ressources de la portée doit vivre dans l'ABONNEMENT du tenant dédié (celui que
      # la définition scope) : sinon l'affectation porterait sur un groupe hors de la définition.
      condition     = startswith(lower(var.dir_tenant_workspace_rg_id), "/subscriptions/${lower(var.dir_tenant_subscription_id)}/resourcegroups/")
      error_message = "dir_tenant_workspace_rg_id : le groupe de ressources de la portée Lighthouse doit appartenir à l'abonnement dir_tenant_subscription_id (celui que scope la définition) (#857, § 5)."
    }
  }
}

# ── (c) Les identités de test synthétiques (§ 6) ─────────────────────────────────────────────
# Un groupe de sécurité qui tient les utilisateurs de test — du contexte pour les journaux
# d'audit. Noms GÉNÉRIQUES synthétiques, jamais de vrais (repo public). Aucune invitation B2B /
# invité vers le tenant réel (§ 7) : ce sont des membres natifs du tenant dédié.
resource "azuread_group" "dir_tenant_seed" {
  count            = var.dir_tenant_guardrails_enabled ? 1 : 0
  provider         = azuread.dir_tenant
  depends_on       = [terraform_data.dir_tenant_guard]
  display_name     = "eregion-dir-tenant-test-users"
  security_enabled = true
  description      = "Identités de test synthétiques du tenant dédié — contexte pour les journaux d'audit. Aucune identité réelle, aucune B2B vers le tenant réel (#857, § 6, § 7)."
}

# Les utilisateurs de test. Non posés tant que le domaine et un mot de passe (hors dépôt, sensible)
# ne sont pas donnés — jamais d'identifiant réel ni de secret dans le dépôt. La liste par défaut est
# vide : le plan est propre sans eux ; le groupe seul donne déjà un contexte. Les noms sont des
# parties locales génériques (dir_tenant_seed_users) ; le domaine est celui du tenant dédié.
resource "azuread_user" "dir_tenant_seed" {
  # nonsensitive() sur le TEST du mot de passe : for_each refuse une valeur sensible ; on ne révèle
  # que « un mot de passe est renseigné ou non », jamais sa valeur (qui reste hors dépôt).
  for_each = (
    var.dir_tenant_guardrails_enabled &&
    var.dir_tenant_user_domain != "" &&
    nonsensitive(var.dir_tenant_seed_password != "")
  ) ? toset(var.dir_tenant_seed_users) : toset([])
  provider            = azuread.dir_tenant
  depends_on          = [terraform_data.dir_tenant_guard]
  user_principal_name = "${each.value}@${var.dir_tenant_user_domain}"
  display_name        = each.value
  mail_nickname       = each.value
  password            = var.dir_tenant_seed_password
}
