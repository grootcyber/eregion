# EPH1 (#1880) : la liste éphémère (ephemeral_vms) — les VM jetables d'un banc daté ajoutées, le temps
# de leur vie, à la coupure des sessions ET à la neutralisation avant un restore ; la liste remplie
# ne vaut que sur le poste de l'opérateur, le temps du banc (ephemeral.auto.tfvars, ignoré par git),
# la CI et les autres plans la gardent vide. Planifiée contre un faux azurerm, aucun appel à
# Azure. La CI le lance à chaque PR (ci.yml, job terraform-test) ; à la main :
#   terraform -chdir=infra/glorfindel-host init -backend=false -lockfile=readonly
#   terraform -chdir=infra/glorfindel-host test
# Les cas : vide (le défaut), rien ne change ; remplie, les deux listes la portent, pour H0 comme pour
# chaque principal ; une VM déjà listée (la casse ignorée), un chemin à la place d'un nom, refusés.
# tests/unit/test_glorfindel_host.py et tests/unit/test_bench_ephemeral.py tiennent le même contrat
# en lisant les fichiers.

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
  # RST1 : le compte de transit de restore.auto.tfvars (restore_staging.tftest.hcl).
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

# IR1b : le module lit azuread (identity_executor.tf, désactivé) : un faux, jamais Graph.
mock_provider "azuread" {}

# Chaque VM lue sur Azure, dans les deux listes : son id, celui que le faux rend pour son nom.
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
  target = data.azurerm_virtual_machine.session_drain["vm-celebrimbor-ephemeral-a"]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-ephemeral-a"
  }
}

override_data {
  target = data.azurerm_virtual_machine.session_drain["vm-celebrimbor-ephemeral-b"]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-ephemeral-b"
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
  target = data.azurerm_virtual_machine.restore["vm-celebrimbor-ephemeral-a"]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-ephemeral-a"
  }
}

override_data {
  target = data.azurerm_virtual_machine.restore["vm-celebrimbor-ephemeral-b"]
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-ephemeral-b"
  }
}

variables {
  # Une clé jetable (celle du test d'ID1 : sa clé privée n'a jamais été gardée).
  admin_ssh_public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHJsmbq1cw7yKD96VpcLp0pc+ghC6Shc4ZG5t9jktOyi id1-test"
  operator_cidr        = "203.0.113.7/32"
  # Deux principaux d'exemple (aucun réel) : la console et le bot.
  restore_principals = {
    console = "aaaaaaaa-0000-0000-0000-000000000001"
    bot     = "aaaaaaaa-0000-0000-0000-000000000002"
  }
  session_drain_principals = {
    console = "aaaaaaaa-0000-0000-0000-000000000001"
  }
  # Hermétique face à l'ephemeral.auto.tfvars du poste, rempli le temps d'un banc daté (EPH1) ; les
  # runs qui la remplissent le font eux-mêmes. Et face à la paire du poste ou à l'exécuteur allumés
  # (leurs *.auto.tfvars) : chacun ajouterait un principal qui restaure aux clés comptées ici.
  ephemeral_vms               = []
  workstation_restore_enabled = false
  restore_executor_enabled    = false
}

# Vide (le défaut de variables.tf, que tests/unit/test_glorfindel_host.py tient ; ici posé par le bloc
# variables, pour qu'un ephemeral.auto.tfvars rempli sur le poste ne change pas le test) : les listes
# du dépôt, telles quelles.
run "empty_changes_nothing" {
  command = plan

  assert {
    condition     = length(var.ephemeral_vms) == 0
    error_message = "ephemeral_vms n'est pas vide : le bloc variables du test ne la vide plus"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.session_drain)) == toset(["vm-celebrimbor-gondolin", "vm-celebrimbor-bree"])
    error_message = "sans liste éphémère, la coupure des sessions n'est plus celle du dépôt"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.restore_neutralize)) == toset(["bot/vm-celebrimbor-bree", "bot/vm-celebrimbor-gondolin", "console/vm-celebrimbor-bree", "console/vm-celebrimbor-gondolin"])
    error_message = "sans liste éphémère, la neutralisation n'est plus celle du dépôt"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.session_drain_principals)) == toset(["console/vm-celebrimbor-gondolin", "console/vm-celebrimbor-bree"])
    error_message = "sans liste éphémère, la coupure de la console n'est plus celle du dépôt"
  }
}

# Remplie : chaque VM jetable entre dans les DEUX listes — coupure (H0 et la console) et
# neutralisation (chaque principal qui restaure), VM par VM, jamais au groupe.
run "filled_both_lists_carry_it" {
  command = plan

  variables {
    ephemeral_vms = ["vm-celebrimbor-ephemeral-a", "vm-celebrimbor-ephemeral-b"]
  }

  assert {
    condition     = toset(keys(azurerm_role_assignment.session_drain)) == toset(["vm-celebrimbor-gondolin", "vm-celebrimbor-bree", "vm-celebrimbor-ephemeral-a", "vm-celebrimbor-ephemeral-b"])
    error_message = "la coupure des sessions de H0 ne porte pas les VM jetables en plus de celles du dépôt"
  }
  assert {
    condition     = toset(keys(azurerm_role_assignment.session_drain_principals)) == toset(["console/vm-celebrimbor-gondolin", "console/vm-celebrimbor-bree", "console/vm-celebrimbor-ephemeral-a", "console/vm-celebrimbor-ephemeral-b"])
    error_message = "la coupure de la console ne porte pas les VM jetables"
  }
  assert {
    condition = toset(keys(azurerm_role_assignment.restore_neutralize)) == toset([
      "bot/vm-celebrimbor-bree", "bot/vm-celebrimbor-gondolin", "bot/vm-celebrimbor-ephemeral-a", "bot/vm-celebrimbor-ephemeral-b",
      "console/vm-celebrimbor-bree", "console/vm-celebrimbor-gondolin", "console/vm-celebrimbor-ephemeral-a", "console/vm-celebrimbor-ephemeral-b",
    ])
    error_message = "la neutralisation avant un restore ne porte pas les VM jetables, pour chaque principal"
  }
  assert {
    condition     = azurerm_role_assignment.session_drain["vm-celebrimbor-ephemeral-a"].scope == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-ephemeral-a"
    error_message = "la coupure d'une VM jetable n'est pas à la portée de sa VM"
  }
  assert {
    condition     = azurerm_role_assignment.restore_neutralize["console/vm-celebrimbor-ephemeral-b"].scope == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-ephemeral-b"
    error_message = "la neutralisation d'une VM jetable n'est pas à la portée de sa VM"
  }
  assert {
    condition     = alltrue([for a in concat(values(azurerm_role_assignment.session_drain), values(azurerm_role_assignment.restore_neutralize)) : a.scope != data.azurerm_resource_group.bench.id])
    error_message = "une attribution d'une VM jetable est posée sur tout le groupe du banc"
  }
  assert {
    condition     = data.azurerm_virtual_machine.restore["vm-celebrimbor-ephemeral-a"].resource_group_name == "rg-celebrimbor" && data.azurerm_virtual_machine.session_drain["vm-celebrimbor-ephemeral-b"].resource_group_name == "rg-celebrimbor"
    error_message = "une VM jetable n'est pas cherchée dans le groupe du banc"
  }
  # Les listes du dépôt, elles, ne changent pas : la liste éphémère s'ajoute.
  assert {
    condition     = toset(var.session_drain_vms) == toset(["vm-celebrimbor-gondolin", "vm-celebrimbor-bree"]) && toset(var.restore_vms) == toset(["vm-celebrimbor-gondolin", "vm-celebrimbor-bree"])
    error_message = "la liste éphémère a changé les listes du dépôt"
  }
}

# Une VM du dépôt nommée aussi dans la liste éphémère (une autre casse) : refusée, au lieu de deux
# attributions sur la même VM, ou d'une destruction au démontage de ce que le dépôt garde.
run "a_vm_already_listed_whatever_its_case_is_refused" {
  command = plan

  variables {
    ephemeral_vms = ["VM-Celebrimbor-Gondolin"]
  }

  expect_failures = [data.azurerm_virtual_machine.session_drain, data.azurerm_virtual_machine.restore]
}

run "a_name_twice_is_refused" {
  command = plan

  variables {
    ephemeral_vms = ["vm-celebrimbor-ephemeral-a", "VM-CELEBRIMBOR-EPHEMERAL-A"]
  }

  expect_failures = [var.ephemeral_vms]
}

run "a_path_for_a_name_is_refused" {
  command = plan

  variables {
    ephemeral_vms = ["/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-other/providers/Microsoft.Compute/virtualMachines/vm-x"]
  }

  expect_failures = [var.ephemeral_vms]
}
