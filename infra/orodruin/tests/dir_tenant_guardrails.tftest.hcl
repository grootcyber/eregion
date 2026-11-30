# TEN2 (#857) — les garde-fous du tenant de test DÉDIÉ (dir_tenant_guardrails.tf), éprouvés par un
# VRAI plan : inertes par défaut (zéro ressource, sorties nulles), la precondition qui refuse de
# viser le tenant RÉEL d'Orodruin fait échouer le plan, la precondition d'appartenance du workspace
# au groupe de ressources de la portée Lighthouse aussi, et, sur un tenant dédié distinct, chaque
# garde-fou se pose. Contre de faux fournisseurs, aucun appel à Azure ; tous les identifiants sont
# des exemples.
# À la main :
#   terraform -chdir=infra/orodruin init -backend=false -lockfile=readonly
#   terraform -chdir=infra/orodruin test -filter=tests/dir_tenant_guardrails.tftest.hcl
# tests/unit/test_dir_tenant_guardrails.py tient le même contrat en lisant les fichiers.

mock_provider "azurerm" {
  mock_data "azurerm_resource_group" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor"
    }
  }
  mock_data "azurerm_log_analytics_workspace" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.OperationalInsights/workspaces/law-celebrimbor"
    }
  }
  mock_data "azurerm_subscription" {
    defaults = {
      id              = "/subscriptions/00000000-0000-0000-0000-000000000000"
      subscription_id = "00000000-0000-0000-0000-000000000000"
      tenant_id       = "00000000-0000-0000-0000-0000000000f0"
    }
  }
  mock_data "azurerm_client_config" {
    defaults = {
      object_id = "00000000-0000-0000-0000-0000000000ee"
    }
  }
}

# Le fournisseur aliasé des garde-fous de Stratus (R2BG) : sans ce faux, Terraform configurerait le
# vrai. Aucune donnée à simuler (désactivé par défaut).
mock_provider "azurerm" {
  alias = "stratus"
}

# Les fournisseurs aliasés du tenant de test dédié — sans ces faux, Terraform configurerait les vrais.
mock_provider "azurerm" {
  alias = "dir_tenant"
}

mock_provider "azuread" {
  alias = "dir_tenant"
}

mock_provider "azuread" {
  mock_data "azuread_application" {
    defaults = {
      id = "/applications/44444444-4444-4444-4444-444444444444"
    }
  }
}

override_resource {
  target          = azurerm_storage_container.exercises
  override_during = plan
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-orodruin/providers/Microsoft.Storage/storageAccounts/storodruinexample/blobServices/default/containers/exercises"
  }
}

override_resource {
  target          = azurerm_storage_container.watch
  override_during = plan
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-orodruin/providers/Microsoft.Storage/storageAccounts/storodruinexample/blobServices/default/containers/watch"
  }
}

override_resource {
  target          = azurerm_linux_virtual_machine.host
  override_during = plan
  values = {
    id       = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-orodruin/providers/Microsoft.Compute/virtualMachines/vm-orodruin"
    identity = { principal_id = "00000000-0000-0000-0000-0000000000a0", tenant_id = "00000000-0000-0000-0000-0000000000f0" }
  }
}

variables {
  admin_ssh_public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHJsmbq1cw7yKD96VpcLp0pc+ghC6Shc4ZG5t9jktOyi id1-test"
  operator_cidr        = "203.0.113.7/32"
  watch_principal_id   = "00000000-0000-0000-0000-0000000000b0"
  watch_subnet_id      = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-glorfindel/providers/Microsoft.Network/virtualNetworks/vnet-glorfindel/subnets/snet-glorfindel"
  graph_read_enabled   = false
}

# Par défaut : aucun garde-fou du tenant dédié posé, les sorties nulles. Un apply normal n'y touche pas.
run "dir_tenant_off_by_default_poses_nothing" {
  command = plan

  assert {
    condition     = length(azurerm_monitor_aad_diagnostic_setting.dir_tenant_audit) == 0 && length(azurerm_lighthouse_definition.watch_reader) == 0 && length(azurerm_lighthouse_assignment.watch_reader) == 0
    error_message = "éteint, un garde-fou du tenant dédié est posé"
  }
  assert {
    condition     = length(azuread_group.dir_tenant_seed) == 0 && length(azuread_user.dir_tenant_seed) == 0
    error_message = "éteint, une identité de test du tenant dédié est posée"
  }
  assert {
    condition     = output.dir_tenant_diagnostic_setting_id == null && output.dir_tenant_lighthouse_definition_id == null && output.dir_tenant_seed_group_id == null
    error_message = "éteint, une sortie des garde-fous du tenant dédié n'est pas nulle"
  }
}

# La precondition refuse de viser le tenant RÉEL d'Orodruin (ici le tenant du faux, f0) : le plan
# échoue — un `check` n'aurait fait qu'avertir. (tenant simulé = réel)
run "dir_tenant_refuses_the_real_tenant" {
  command = plan

  variables {
    dir_tenant_guardrails_enabled = true
    dir_tenant_id                 = "00000000-0000-0000-0000-0000000000f0"
  }

  expect_failures = [
    terraform_data.dir_tenant_guard,
  ]
}

# La precondition d'appartenance : un workspace hors du groupe de ressources de la portée Lighthouse
# fait échouer l'affectation (sinon la watch lirait hors de la portée, ou le groupe porterait plus
# que le workspace).
run "dir_tenant_refuses_a_workspace_outside_the_delegation_rg" {
  command = plan

  variables {
    dir_tenant_guardrails_enabled = true
    dir_tenant_id                 = "00000000-0000-0000-0000-0000000000d7"
    dir_tenant_subscription_id    = "11111111-1111-1111-1111-111111111111"
    dir_tenant_workspace_rg_id    = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-dir-audit"
    dir_tenant_workspace_id       = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-OTHER/providers/Microsoft.OperationalInsights/workspaces/law-dir"
  }

  expect_failures = [
    azurerm_lighthouse_assignment.watch_reader,
  ]
}

# La precondition d'abonnement : un groupe de ressources de portée hors de l'abonnement du tenant
# dédié (celui que scope la définition) fait échouer l'affectation.
run "dir_tenant_refuses_a_workspace_rg_outside_the_subscription" {
  command = plan

  variables {
    dir_tenant_guardrails_enabled = true
    dir_tenant_id                 = "00000000-0000-0000-0000-0000000000d7"
    dir_tenant_subscription_id    = "11111111-1111-1111-1111-111111111111"
    dir_tenant_workspace_rg_id    = "/subscriptions/22222222-2222-2222-2222-222222222222/resourceGroups/rg-dir-audit"
    dir_tenant_workspace_id       = "/subscriptions/22222222-2222-2222-2222-222222222222/resourceGroups/rg-dir-audit/providers/Microsoft.OperationalInsights/workspaces/law-dir"
  }

  expect_failures = [
    azurerm_lighthouse_assignment.watch_reader,
  ]
}

# Activé sur un tenant dédié DISTINCT : les garde-fous se posent — la définition Lighthouse à
# l'échelle de l'abonnement, l'affectation sur le groupe de ressources du workspace, le diagnostic
# Entra, le groupe des identités de test. L'inverse exact du défaut.
run "a_dedicated_tenant_poses_each_guardrail" {
  command = plan

  variables {
    dir_tenant_guardrails_enabled = true
    dir_tenant_id                 = "00000000-0000-0000-0000-0000000000d7"
    dir_tenant_subscription_id    = "11111111-1111-1111-1111-111111111111"
    dir_tenant_workspace_rg_id    = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-dir-audit"
    dir_tenant_workspace_id       = "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-dir-audit/providers/Microsoft.OperationalInsights/workspaces/law-dir"
  }

  assert {
    condition     = length(azurerm_monitor_aad_diagnostic_setting.dir_tenant_audit) == 1
    error_message = "activé, le diagnostic Entra du tenant dédié n'est pas posé"
  }
  # La définition Lighthouse à l'échelle de l'ABONNEMENT (jamais la ressource workspace), rôle Log
  # Analytics Reader et rien d'autre.
  assert {
    condition     = length(azurerm_lighthouse_definition.watch_reader) == 1 && azurerm_lighthouse_definition.watch_reader[0].scope == "/subscriptions/11111111-1111-1111-1111-111111111111"
    error_message = "la définition Lighthouse n'est pas posée à l'échelle de l'abonnement du tenant dédié"
  }
  # L'affectation sur le GROUPE DE RESSOURCES dédié du workspace (la portée la plus étroite acceptée).
  assert {
    condition     = length(azurerm_lighthouse_assignment.watch_reader) == 1 && azurerm_lighthouse_assignment.watch_reader[0].scope == "/subscriptions/11111111-1111-1111-1111-111111111111/resourceGroups/rg-dir-audit"
    error_message = "l'affectation Lighthouse n'est pas scopée au groupe de ressources du workspace"
  }
  assert {
    condition     = length(azuread_group.dir_tenant_seed) == 1
    error_message = "activé, le groupe des identités de test n'est pas posé"
  }
  # Les utilisateurs restent non posés sans domaine ni mot de passe (hors dépôt).
  assert {
    condition     = length(azuread_user.dir_tenant_seed) == 0
    error_message = "des utilisateurs de test sont posés sans domaine ni mot de passe"
  }
}
