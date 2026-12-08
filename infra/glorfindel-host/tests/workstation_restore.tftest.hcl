# TOT1e (#1820) : la paire du poste — son application, son principal, « Eregion Glorfindel Restore » et
# Reader sur le seul groupe du banc (et celui du coffre s'il est distinct), son object id parmi les
# principaux qui restaurent (Restore Neutralize par VM de restore_vms, Restore Staging sur le seul
# compte de transit), la partie publique de son certificat, exigée — désactivée par défaut. Planifiée
# contre de faux azurerm et azuread, aucun appel à Azure ni à Graph ; tous les identifiants sont des
# exemples. À la main :
#   terraform -chdir=infra/glorfindel-host init -backend=false -lockfile=readonly
#   terraform -chdir=infra/glorfindel-host test
# tests/unit/test_restore_pair.py tient le même contrat en lisant les fichiers.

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
  mock_data "azurerm_resources" {
    defaults = {
      resources = [{
        id                  = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Storage/storageAccounts/stcelebrimborstaging"
        name                = "stcelebrimborstaging"
        type                = "Microsoft.Storage/storageAccounts"
        resource_group_name = "rg-celebrimbor"
        location            = "westeurope"
        tags                = {}
      }]
    }
  }
}

mock_provider "azuread" {}

# Les principaux, connus dès le plan (des exemples).
override_resource {
  target          = azuread_service_principal.workstation_restore
  override_during = plan
  values = {
    object_id = "cccccccc-0000-0000-0000-0000000000a1"
  }
}

override_resource {
  target          = azuread_service_principal.restore_executor
  override_during = plan
  values = {
    object_id = "bbbbbbbb-0000-0000-0000-0000000000e1"
  }
}

override_data {
  target = data.azurerm_virtual_machine.session_drain["vm-celebrimbor-gondolin"]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-gondolin"
  }
}

override_data {
  target = data.azurerm_virtual_machine.session_drain["vm-celebrimbor-bree"]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-bree"
  }
}

override_data {
  target = data.azurerm_virtual_machine.restore["vm-celebrimbor-gondolin"]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-gondolin"
  }
}

override_data {
  target = data.azurerm_virtual_machine.restore["vm-celebrimbor-bree"]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-bree"
  }
}

override_data {
  target = data.azurerm_resource_group.restore_vault[0]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-vault"
  }
}

variables {
  admin_ssh_public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHJsmbq1cw7yKD96VpcLp0pc+ghC6Shc4ZG5t9jktOyi id1-test"
  operator_cidr        = "203.0.113.7/32"
  restore_principals = {
    console = "aaaaaaaa-0000-0000-0000-000000000001"
  }
  # Hermétique face à l'ephemeral.auto.tfvars du poste, rempli le temps d'un banc daté (EPH1).
  ephemeral_vms = []
}

run "off_by_default_nothing_is_created" {
  command = plan

  assert {
    condition     = length(azuread_application.workstation_restore) == 0 && length(azuread_service_principal.workstation_restore) == 0 && length(azuread_application_certificate.workstation_restore) == 0
    error_message = "éteinte, l'application de la paire du poste est quand même créée"
  }
  assert {
    condition     = length(azurerm_role_assignment.workstation_restore_restore) == 0 && length(azurerm_role_assignment.workstation_restore_reader) == 0
    error_message = "éteinte, le rôle Restore ou Reader est quand même attribué à la paire du poste"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.restore_neutralize)) == toset(["console/vm-celebrimbor-gondolin", "console/vm-celebrimbor-bree"]) && toset(keys(azurerm_role_assignment.restore_staging)) == toset(["console"])
    error_message = "éteinte, la paire du poste figure parmi les principaux qui restaurent"
  }
  assert {
    condition     = output.workstation_restore_client_id == "" && output.workstation_restore_object_id == ""
    error_message = "éteinte, les sorties nomment une paire du poste"
  }
}

run "on_the_three_restore_roles_and_reader_at_the_narrowest_scope" {
  command = plan

  variables {
    workstation_restore_enabled     = true
    workstation_restore_certificate = "-----BEGIN CERTIFICATE-----\nMIIBexample\n-----END CERTIFICATE-----\n"
  }

  assert {
    condition     = length(azuread_application.workstation_restore) == 1 && azuread_application.workstation_restore[0].sign_in_audience == "AzureADMyOrg"
    error_message = "allumée, l'application n'est pas une application mono-tenant"
  }
  assert {
    condition     = length(azuread_application_certificate.workstation_restore) == 1 && azuread_application_certificate.workstation_restore[0].type == "AsymmetricX509Cert"
    error_message = "la partie publique du certificat n'est pas posée"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.workstation_restore_restore)) == toset(["bench"]) && azurerm_role_assignment.workstation_restore_restore["bench"].scope == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor" && azurerm_role_assignment.workstation_restore_restore["bench"].role_definition_name == "Eregion Glorfindel Restore" && azurerm_role_assignment.workstation_restore_restore["bench"].principal_id == "cccccccc-0000-0000-0000-0000000000a1"
    error_message = "le rôle Restore ne va pas à la paire du poste sur le seul groupe du banc"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.workstation_restore_reader)) == toset(["bench"]) && azurerm_role_assignment.workstation_restore_reader["bench"].role_definition_name == "Reader" && azurerm_role_assignment.workstation_restore_reader["bench"].principal_id == "cccccccc-0000-0000-0000-0000000000a1"
    error_message = "Reader ne va pas à la paire du poste sur le seul groupe du banc"
  }
  assert {
    condition     = toset([for k, a in azurerm_role_assignment.restore_neutralize : k if a.principal_id == "cccccccc-0000-0000-0000-0000000000a1"]) == toset(["workstation/vm-celebrimbor-gondolin", "workstation/vm-celebrimbor-bree"])
    error_message = "la neutralisation ne va pas à la paire du poste sur chaque VM de restore_vms"
  }
  assert {
    condition     = alltrue([for k, a in azurerm_role_assignment.restore_neutralize : endswith(a.scope, "/virtualMachines/${split("/", k)[1]}") && a.role_definition_name == "Eregion Glorfindel Restore Neutralize"])
    error_message = "la neutralisation n'est pas à la portée de chaque VM"
  }
  assert {
    condition     = azurerm_role_assignment.restore_staging["workstation"].principal_id == "cccccccc-0000-0000-0000-0000000000a1" && endswith(azurerm_role_assignment.restore_staging["workstation"].scope, "/storageAccounts/stcelebrimborstaging") && azurerm_role_assignment.restore_staging["workstation"].role_definition_name == "Eregion Glorfindel Restore Staging"
    error_message = "Restore Staging ne va pas à la paire du poste sur le seul compte de transit"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.restore_neutralize)) == toset(["console/vm-celebrimbor-gondolin", "console/vm-celebrimbor-bree", "workstation/vm-celebrimbor-gondolin", "workstation/vm-celebrimbor-bree"]) && toset(keys(azurerm_role_assignment.restore_staging)) == toset(["console", "workstation"])
    error_message = "la paire du poste a remplacé les principaux nommés, ou en a ajouté d'autres"
  }
  assert {
    condition     = length(azuread_application.restore_executor) == 0 && length(azurerm_role_assignment.restore_executor_restore) == 0
    error_message = "la paire du poste allume l'exécuteur de restore"
  }
  assert {
    condition     = output.workstation_restore_object_id == "cccccccc-0000-0000-0000-0000000000a1"
    error_message = "la sortie ne nomme pas le principal de la paire du poste"
  }
}

run "on_without_a_certificate_the_plan_stops" {
  command = plan

  variables {
    workstation_restore_enabled = true
  }

  expect_failures = [azuread_application.workstation_restore]
}

run "beside_the_executor_with_a_distinct_vault_group" {
  command = plan

  variables {
    workstation_restore_enabled     = true
    workstation_restore_certificate = "-----BEGIN CERTIFICATE-----\nMIIBexample\n-----END CERTIFICATE-----\n"
    restore_executor_enabled        = true
    restore_vault_resource_group    = "rg-vault"
  }

  assert {
    condition     = toset(keys(azurerm_role_assignment.workstation_restore_restore)) == toset(["bench", "vault"]) && azurerm_role_assignment.workstation_restore_restore["vault"].scope == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-vault"
    error_message = "le rôle Restore ne va pas à la paire du poste sur le groupe du banc et celui du coffre"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.workstation_restore_reader)) == toset(["bench", "vault"])
    error_message = "Reader ne va pas à la paire du poste sur les mêmes groupes que Restore"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.restore_staging)) == toset(["console", "executor", "workstation"]) && azurerm_role_assignment.restore_staging["executor"].principal_id == "bbbbbbbb-0000-0000-0000-0000000000e1"
    error_message = "la paire du poste et l'exécuteur ne sont pas, chacun le sien, parmi les principaux qui restaurent"
  }
}

run "the_vault_group_read_for_the_workstation_alone" {
  command = plan

  variables {
    workstation_restore_enabled     = true
    workstation_restore_certificate = "-----BEGIN CERTIFICATE-----\nMIIBexample\n-----END CERTIFICATE-----\n"
    restore_vault_resource_group    = "rg-vault"
  }

  assert {
    condition     = toset(keys(azurerm_role_assignment.workstation_restore_restore)) == toset(["bench", "vault"]) && length(azurerm_role_assignment.restore_executor_restore) == 0
    error_message = "l'exécuteur éteint, le groupe du coffre n'est pas lu pour la paire du poste"
  }
}

run "the_name_workstation_is_reserved" {
  command = plan

  variables {
    restore_principals = {
      workstation = "aaaaaaaa-0000-0000-0000-000000000009"
    }
  }

  expect_failures = [var.restore_principals]
}

run "a_private_key_is_refused" {
  command = plan

  variables {
    workstation_restore_enabled     = true
    workstation_restore_certificate = "-----BEGIN CERTIFICATE-----\nx\n-----END CERTIFICATE-----\n-----BEGIN PRIVATE KEY-----\ny\n-----END PRIVATE KEY-----\n"
  }

  expect_failures = [var.workstation_restore_certificate]
}
