# EPH1 (#1880) : les deux VM jetables du banc (topo_ephemeral.tf). Contre de faux azurerm, azapi,
# null et azuread : aucun appel à Azure ; les identifiants sont des exemples, les adresses de la
# documentation (RFC 5737). À la main :
#   terraform -chdir=infra/terraform init -backend=false -lockfile=readonly
#   terraform -chdir=infra/terraform test -filter=tests/ephemeral.tftest.hcl
# La CI le lance à chaque PR (ci.yml, job terraform-test, CI4).
#
# Ce qu'il tient :
#   - éteinte par défaut (config.yaml, enabled: false) : rien, pas même une lecture du banc ;
#   - les data sources lisent les noms mêmes que le banc gère (le groupe, la DCR, le coffre, la
#     politique) : un renommage du banc ne les laisse pas pointer dans le vide ;
#   - un ré-apply ciblé garde les règles que Glorfindel a écrites dans leur NSG (ignore_changes),
#     comme tests/network_nsg.tftest.hcl pour celui du banc.
# Que le plan ciblé ne touche rien du banc : tests/ephemeral_target.tftest.hcl.

mock_provider "azurerm" {}
mock_provider "azapi" {}
mock_provider "null" {}
mock_provider "azuread" {}

variables {
  # La clé jetable du test d'ID1 (sa clé privée n'a jamais été gardée).
  admin_ssh_public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHJsmbq1cw7yKD96VpcLp0pc+ghC6Shc4ZG5t9jktOyi id1-test"
  # Hermétique face au terraform.tfvars de l'opérateur (qui peut les activer).
  activity_log_enabled        = false
  entra_logs_enabled          = false
  auditd_enabled              = false
  audit_channel_enabled       = false
  auditd_write_watch_enabled  = false
  entra_test_identity_enabled = false
  entra_bench_unit_enabled    = false
  bench_reader_enabled        = false
}

override_data {
  target = data.azurerm_resource_group.ephemeral_bench
  values = {
    id       = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor"
    name     = "rg-celebrimbor"
    location = "westeurope"
  }
}
override_data {
  target = data.azurerm_monitor_data_collection_rule.ephemeral_bench
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Insights/dataCollectionRules/dcr-celebrimbor"
  }
}
override_data {
  target = data.azurerm_recovery_services_vault.ephemeral_bench
  values = {
    id                  = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.RecoveryServices/vaults/rsv-celebrimbor-erebor"
    name                = "rsv-celebrimbor-erebor"
    resource_group_name = "rg-celebrimbor"
  }
}
override_data {
  target = data.azurerm_backup_policy_vm.ephemeral_bench
  values = {
    id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.RecoveryServices/vaults/rsv-celebrimbor-erebor/backupPolicies/policy-celebrimbor-daily"
  }
}

# Un `make celebrimbor-up` sans TOPO (le filtre vide : config.yaml décide) ne la monte pas.
run "off_by_default" {
  command   = plan
  state_key = "off"

  variables {
    topo_filter = []
  }

  assert {
    condition     = length(azurerm_linux_virtual_machine.ephemeral) == 0 && length(azurerm_network_security_group.ephemeral) == 0
    error_message = "La topologie jetable doit rester éteinte par défaut : un apply complet ne la monte jamais."
  }

  assert {
    condition     = length(data.azurerm_resource_group.ephemeral_bench) == 0 && length(data.azurerm_monitor_data_collection_rule.ephemeral_bench) == 0 && length(data.azurerm_recovery_services_vault.ephemeral_bench) == 0 && length(data.azurerm_backup_policy_vm.ephemeral_bench) == 0
    error_message = "Éteinte, la topologie ne lit rien du banc."
  }

  assert {
    condition     = length(azurerm_linux_virtual_machine.multinic) == 0 && length(azurerm_linux_virtual_machine.sharednsg) == 0
    error_message = "Le filtre vide laisse multinic et sharednsg à config.yaml (éteintes)."
  }
}

# Les data sources lisent ce que le banc gère, par les mêmes noms (le plan complet, le filtre
# allumé : tout le module est évalué, sans apply).
run "the_data_sources_read_the_names_the_bench_manages" {
  command   = plan
  state_key = "names"

  variables {
    topo_filter = ["ephemeral"]
  }

  assert {
    condition     = data.azurerm_monitor_data_collection_rule.ephemeral_bench[0].name == azurerm_monitor_data_collection_rule.celebrimbor.name
    error_message = "La DCR lue par les VM jetables n'est pas celle du banc."
  }

  assert {
    condition     = data.azurerm_monitor_data_collection_rule.ephemeral_bench[0].resource_group_name == azurerm_resource_group.celebrimbor.name
    error_message = "La DCR est lue ailleurs que dans le groupe du banc."
  }

  assert {
    condition     = data.azurerm_recovery_services_vault.ephemeral_bench[0].name == azurerm_recovery_services_vault.celebrimbor.name
    error_message = "Le coffre lu par les VM jetables n'est pas celui du banc."
  }

  assert {
    condition     = data.azurerm_backup_policy_vm.ephemeral_bench[0].name == azurerm_backup_policy_vm.daily.name
    error_message = "La politique de sauvegarde lue par les VM jetables n'est pas la daily du banc."
  }

  assert {
    condition     = data.azurerm_resource_group.ephemeral_bench[0].name == azurerm_resource_group.celebrimbor.name
    error_message = "Le groupe lu par les VM jetables n'est pas celui du banc."
  }

  # Le filtre n'allume qu'elle : multinic et sharednsg restent hors du plan.
  assert {
    condition     = length(azurerm_linux_virtual_machine.ephemeral) == 2 && length(azurerm_linux_virtual_machine.multinic) == 0 && length(azurerm_linux_virtual_machine.sharednsg) == 0
    error_message = "TOPO=ephemeral ne doit monter que les deux VM jetables."
  }
}

# L'état relu sur Azure : le NSG des VM jetables, avec les règles que Glorfindel y a posées.
run "a_nsg_glorfindel_wrote" {
  command   = apply
  state_key = "ephemeral_in_place"

  module {
    source = "./tests/fixtures/ephemeral_nsg_with_glorfindel"
  }

  override_resource {
    target = azurerm_network_security_group.ephemeral
    values = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Network/networkSecurityGroups/nsg-celebrimbor-ephemeral"
    }
  }

  assert {
    condition     = length(azurerm_network_security_group.ephemeral[0].security_rule) == 5
    error_message = "L'état de départ doit porter les deux règles du banc et trois de Glorfindel."
  }
}

# Le ré-apply ciblé (`make celebrimbor-up TOPO=ephemeral` une seconde fois) : le plan est ce que
# l'apply écrit. Les cinq règles restent ; ni le nom, ni le lieu, ni le groupe (ForceNew chez azurerm)
# ne changent. Un faux fournisseur ne calcule pas de remplacement : comme network_nsg.tftest.hcl.
run "the_targeted_reapply_keeps_every_rule_of_glorfindel" {
  command   = plan
  state_key = "ephemeral_in_place"

  variables {
    topo_filter = ["ephemeral"]
  }

  plan_options {
    target = [
      azurerm_virtual_network.ephemeral,
      azurerm_subnet.ephemeral,
      azurerm_network_security_group.ephemeral,
      azurerm_subnet_network_security_group_association.ephemeral,
      azurerm_public_ip.ephemeral,
      azurerm_network_interface.ephemeral,
      azurerm_linux_virtual_machine.ephemeral,
      azurerm_virtual_machine_extension.ephemeral_ama,
      azurerm_monitor_data_collection_rule_association.ephemeral,
      azurerm_role_assignment.ephemeral_ama_dcr,
      azurerm_backup_protected_vm.ephemeral,
    ]
  }

  assert {
    condition     = azurerm_network_security_group.ephemeral[0].name == "nsg-celebrimbor-ephemeral"
    error_message = "Le plan renomme le NSG des VM jetables : chez azurerm, il serait remplacé, les règles de Glorfindel avec lui."
  }

  assert {
    condition     = azurerm_network_security_group.ephemeral[0].location == "westeurope"
    error_message = "Le plan déplace le NSG des VM jetables : chez azurerm, il serait remplacé, les règles de Glorfindel avec lui."
  }

  assert {
    condition     = azurerm_network_security_group.ephemeral[0].resource_group_name == "rg-celebrimbor"
    error_message = "Le plan change le groupe du NSG des VM jetables : chez azurerm, il serait remplacé, les règles de Glorfindel avec lui."
  }

  assert {
    condition = toset([for r in azurerm_network_security_group.ephemeral[0].security_rule : r.name]) == toset([
      "allow-ssh",
      "deny-inbound-default",
      "glorfindel-block-198-51-100-9",
      "glorfindel-isolation-deny-all-ephemeral-a",
      "glorfindel-isolation-deny-all-ephemeral-a-out",
    ])
    error_message = "Le ré-apply ciblé réécrit les règles du NSG des VM jetables : il retirerait celles de Glorfindel."
  }
}
