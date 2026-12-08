# SEC-A3f (#1405) : la watch d'Imladris lit les blobs des flux — « Storage Blob Data Reader » de l'identité
# managée de la VM, sur le seul compte des flux du banc, désactivé par défaut. Planifié contre un faux
# azurerm, aucun appel à Azure ; tous les identifiants sont des exemples. La CI le lance avec le reste du
# dossier (ci.yml, job terraform-test) ; à la main :
#   terraform -chdir=infra/glorfindel-host init -backend=false -lockfile=readonly
#   terraform -chdir=infra/glorfindel-host test -filter=tests/flow_blobs_reader.tftest.hcl
# tests/unit/test_glorfindel_host.py tient le même contrat en lisant les fichiers.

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
      id        = "/subscriptions/00000000-0000-0000-0000-000000000000"
      tenant_id = "00000000-0000-0000-0000-0000000000f0"
    }
  }
  # Le compte de transit du restore (restore.auto.tfvars) : le défaut de toute lecture par type et nom.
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

# Le compte des flux, tel qu'Azure le rendrait dans le groupe du banc.
override_data {
  target = data.azurerm_resources.flow_blobs[0]
  values = {
    resources = [{
      id                  = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Storage/storageAccounts/stcelebrimborflows"
      name                = "stcelebrimborflows"
      type                = "Microsoft.Storage/storageAccounts"
      resource_group_name = "rg-celebrimbor"
      location            = "westeurope"
      tags                = {}
    }]
  }
}

# La VM d'Imladris, son identité managée telle qu'Azure la rendrait.
override_resource {
  target          = azurerm_linux_virtual_machine.host
  override_during = plan
  values = {
    identity = {
      principal_id = "00000000-0000-0000-0000-0000000000b1"
      tenant_id    = "00000000-0000-0000-0000-0000000000f0"
    }
  }
}

variables {
  # Une clé jetable (celle du test d'ID1 : sa clé privée n'a jamais été gardée).
  admin_ssh_public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHJsmbq1cw7yKD96VpcLp0pc+ghC6Shc4ZG5t9jktOyi id1-test"
  operator_cidr        = "203.0.113.7/32"
  # Hermétique face aux *.auto.tfvars de l'opérateur.
  flow_blobs_read_enabled      = false
  flow_blobs_storage           = ""
  watch_audit_log_read_enabled = false
  identity_executor_enabled    = false
  # Hermétique face à l'ephemeral.auto.tfvars du poste, rempli le temps d'un banc daté (EPH1).
  ephemeral_vms = []
}

run "by_default_nothing_is_read_nor_given" {
  command = plan

  assert {
    condition     = length(azurerm_role_assignment.flow_blobs_reader) == 0 && length(data.azurerm_resources.flow_blobs) == 0
    error_message = "par défaut, la watch reçoit une lecture des flux, ou le compte est lu"
  }
}

run "enabled_a_blob_reader_on_the_flows_account_alone_to_the_vms_identity" {
  command = plan

  variables {
    flow_blobs_read_enabled = true
    flow_blobs_storage      = "stcelebrimborflows"
  }

  assert {
    condition     = length(azurerm_role_assignment.flow_blobs_reader) == 1
    error_message = "activé, la watch ne reçoit pas exactement une attribution"
  }
  assert {
    condition     = azurerm_role_assignment.flow_blobs_reader[0].role_definition_name == "Storage Blob Data Reader"
    error_message = "le rôle n'est pas « Storage Blob Data Reader » (une écriture, des clés, une lecture plus large)"
  }
  assert {
    condition     = azurerm_role_assignment.flow_blobs_reader[0].scope == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Storage/storageAccounts/stcelebrimborflows"
    error_message = "le rôle n'est pas attribué à la portée du seul compte des flux"
  }
  assert {
    condition     = azurerm_role_assignment.flow_blobs_reader[0].scope != data.azurerm_resource_group.bench.id
    error_message = "le rôle est attribué sur tout le groupe du banc"
  }
  assert {
    condition     = azurerm_role_assignment.flow_blobs_reader[0].principal_id == "00000000-0000-0000-0000-0000000000b1" && azurerm_role_assignment.flow_blobs_reader[0].principal_type == "ServicePrincipal"
    error_message = "le rôle va à une autre identité que celle de la VM d'Imladris (la watch)"
  }
  assert {
    condition     = data.azurerm_resources.flow_blobs[0].name == "stcelebrimborflows" && data.azurerm_resources.flow_blobs[0].resource_group_name == "rg-celebrimbor" && data.azurerm_resources.flow_blobs[0].type == "Microsoft.Storage/storageAccounts"
    error_message = "le compte des flux n'est pas cherché par son type et son nom dans le groupe du banc"
  }
  # Les autres droits ne bougent pas : un drapeau, une décision.
  assert {
    condition     = length(azuread_app_role_assignment.watch_audit_log) == 0 && length(azurerm_role_assignment.restore_staging) == 0
    error_message = "activer la lecture des flux change un autre droit"
  }
}

run "enabled_without_its_account_fails_the_plan" {
  command = plan

  variables {
    flow_blobs_read_enabled = true
  }

  expect_failures = [data.azurerm_resources.flow_blobs]
}

run "a_flows_account_azure_does_not_find_fails_the_plan" {
  command = plan

  variables {
    flow_blobs_read_enabled = true
    flow_blobs_storage      = "stcelebrimborflows"
  }

  override_data {
    target = data.azurerm_resources.flow_blobs[0]
    values = {
      resources = []
    }
  }

  expect_failures = [data.azurerm_resources.flow_blobs]
}

run "a_path_for_the_flows_account_is_refused" {
  command = plan

  variables {
    flow_blobs_storage = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Storage/storageAccounts/stcelebrimborflows"
  }

  expect_failures = [var.flow_blobs_storage]
}
