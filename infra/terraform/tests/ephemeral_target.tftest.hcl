# EPH1 (#1880) : le plan ciblé des deux VM jetables ne crée, ne change ni ne détruit rien du banc de
# base. Contre de faux azurerm, azapi, null et azuread : aucun appel à Azure ; les identifiants sont
# des exemples. À la main :
#   terraform -chdir=infra/terraform init -backend=false -lockfile=readonly
#   terraform -chdir=infra/terraform test -filter=tests/ephemeral_target.tftest.hcl
# La CI le lance à chaque PR (ci.yml, job terraform-test, CI4).
#
# Le détecteur : chaque ressource du banc de base est EMPOISONNÉE. Son identifiant, au plan, reçoit
# une valeur que le fournisseur refuse (un objet là où il attend une chaîne) : si un -target la
# tirait dans le graphe — une référence directe, ou par un local, ou par un depends_on —, le plan
# échouerait (« Failed to compute attribute »). Le run ci-dessous planifie avec les -target du
# Makefile (TOPO_TARGETS_ephemeral) et le filtre que `make celebrimbor-plan TOPO=ephemeral` passe :
# il réussit, donc aucune ressource du banc n'est dans le plan.
#   - Les types que la topologie n'emploie pas : empoisonnés en entier (mock_resource).
#   - Ceux qu'elle partage avec le banc (VM, NSG, rôle…) : chaque adresse du banc, une à une
#     (override_resource) ; tests/unit/test_bench_ephemeral.py vérifie que la liste couvre toutes
#     les ressources hors de topo_ephemeral.tf.
# Ce que le poison ne voit pas : une ressource du banc à zéro instance sous ce filtre (multinic,
# sharednsg, les options éteintes ici) n'a rien à calculer. Ces cas-là, le test Python les tient en
# lisant le fichier : aucune référence de topo_ephemeral.tf ne sort de lui-même, sauf vers des data
# sources et des locals sans ressource.

mock_provider "azurerm" {
  override_during = plan

  mock_resource "azurerm_backup_policy_vm" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_chaos_studio_capability" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_chaos_studio_experiment" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_chaos_studio_target" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_dev_test_global_vm_shutdown_schedule" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_log_analytics_workspace" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_log_analytics_workspace_table_custom_log" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_managed_disk" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_monitor_aad_diagnostic_setting" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_monitor_data_collection_rule" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_monitor_diagnostic_setting" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_monitor_scheduled_query_rules_alert_v2" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_monitor_workspace" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_network_interface_security_group_association" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_network_watcher_flow_log" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_recovery_services_vault" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_resource_group" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_role_definition" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_storage_account" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_storage_container" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_user_assigned_identity" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azurerm_virtual_machine_data_disk_attachment" {
    defaults = { id = { poison = true } }
  }
}

mock_provider "azapi" {
  override_during = plan

  mock_resource "azapi_resource" {
    defaults = { id = { poison = true } }
  }
}

mock_provider "null" {
  override_during = plan

  mock_resource "null_resource" {
    defaults = { id = { poison = true } }
  }
}

mock_provider "azuread" {
  override_during = plan

  mock_resource "azuread_administrative_unit_member" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azuread_application" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azuread_application_certificate" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azuread_directory_role_assignment" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azuread_service_principal" {
    defaults = { id = { poison = true } }
  }
  mock_resource "azuread_user" {
    defaults = { id = { poison = true } }
  }
}

# Les adresses du banc dont le type est aussi celui d'une ressource de la topologie.
override_resource {
  target          = azurerm_backup_protected_vm.baseline
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_linux_virtual_machine.baseline
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_linux_virtual_machine.multinic
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_linux_virtual_machine.sharednsg
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_monitor_data_collection_rule_association.audit_channel
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_monitor_data_collection_rule_association.multinic
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_monitor_data_collection_rule_association.process_io
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_monitor_data_collection_rule_association.sharednsg
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_monitor_data_collection_rule_association.vm
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_network_interface.celebrimbor_vm
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_network_interface.multinic_nic0
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_network_interface.multinic_nic1
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_network_interface.sharednsg
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_network_security_group.celebrimbor
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_network_security_group.multinic_nic0
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_network_security_group.multinic_nic1
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_network_security_group.sharednsg
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_public_ip.celebrimbor_vm
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_public_ip.multinic
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_public_ip.sharednsg
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.ama_dcr
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.bench_reader
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.chaos_cpu_read
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.chaos_disk_read
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.chaos_restart
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.chaos_vm_shutdown
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.flows_operator_reader
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.multinic_ama_dcr
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.sharednsg_ama_dcr
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_role_assignment.vm_storage_exfil
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_subnet.celebrimbor
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_subnet.multinic
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_subnet.sharednsg
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_subnet_network_security_group_association.celebrimbor
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_virtual_machine_extension.ama
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_virtual_machine_extension.auditd
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_virtual_machine_extension.chaos_agent
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_virtual_machine_extension.multinic_ama
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_virtual_machine_extension.sharednsg_ama
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_virtual_network.celebrimbor
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_virtual_network.multinic
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = azurerm_virtual_network.sharednsg
  override_during = plan
  values          = { id = { poison = true } }
}
override_resource {
  target          = terraform_data.bench_test_user_attributes
  override_during = plan
  values          = { id = { poison = true } }
}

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
  # Ce que passe `make celebrimbor-plan TOPO=ephemeral` (et celebrimbor-up).
  topo_filter = ["ephemeral"]
}

# Le banc de base, tel que les data sources le relisent (des identifiants d'exemple).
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

# Les -target de `make celebrimbor-plan TOPO=ephemeral` (Makefile, TOPO_TARGETS_ephemeral ; le test
# Python les compare). Le plan réussit : aucune ressource empoisonnée n'y est.
run "the_targeted_plan_touches_nothing_of_the_bench" {
  command = plan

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
    condition = toset([for vm in azurerm_linux_virtual_machine.ephemeral : vm.name]) == toset([
      "vm-celebrimbor-ephemeral-a",
      "vm-celebrimbor-ephemeral-b",
    ])
    error_message = "Les deux VM jetables s'appellent vm-celebrimbor-ephemeral-a et -b (les noms qu'Imladris lit)."
  }

  assert {
    condition = alltrue([for vm in azurerm_linux_virtual_machine.ephemeral :
      vm.resource_group_name == "rg-celebrimbor" && vm.location == "westeurope"
    ])
    error_message = "Les VM jetables vivent dans le groupe du banc, lu par son nom : là où Imladris a ses droits."
  }

  # Non inscrites (O0) : aucun injecteur ne les vise. Glorfindel, lui, agit dessus.
  assert {
    condition = alltrue([for vm in azurerm_linux_virtual_machine.ephemeral :
      !contains(keys(vm.tags), "eregion-target") && !contains(keys(vm.tags), "eregion-zone") && !contains(keys(vm.tags), "annatar-test")
    ])
    error_message = "Une VM jetable porte un tag d'inscription : un injecteur pourrait la viser."
  }

  assert {
    condition = alltrue([for vm in azurerm_linux_virtual_machine.ephemeral :
      vm.tags["always-on"] == "true" && vm.tags["ttl"] == "destroy-after-test" && vm.tags["topo"] == "ephemeral"
    ])
    error_message = "Une VM jetable doit dire qu'elle reste allumée (la sauvegarde de 02:00 UTC) et qu'elle se détruit après le banc."
  }

  # La découverte par la watch : l'agent, et la DCR du banc (lue par son nom, jamais écrite).
  assert {
    condition     = length(azurerm_virtual_machine_extension.ephemeral_ama) == 2
    error_message = "Chaque VM jetable porte l'agent Azure Monitor (son Heartbeat : la watch la découvre)."
  }

  assert {
    condition = alltrue([for a in azurerm_monitor_data_collection_rule_association.ephemeral :
      a.data_collection_rule_id == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Insights/dataCollectionRules/dcr-celebrimbor"
    ]) && length(azurerm_monitor_data_collection_rule_association.ephemeral) == 2
    error_message = "Chaque VM jetable doit être associée à la DCR du banc, lue par la data source."
  }

  assert {
    condition = alltrue([for r in azurerm_role_assignment.ephemeral_ama_dcr :
      r.scope == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.Insights/dataCollectionRules/dcr-celebrimbor"
      && r.role_definition_name == "Monitoring Metrics Publisher"
    ]) && length(azurerm_role_assignment.ephemeral_ama_dcr) == 2
    error_message = "Le rôle de l'agent porte sur la DCR du banc, lue par la data source."
  }

  # La sauvegarde : le coffre et la politique du banc, lus par leur nom.
  assert {
    condition = alltrue([for b in azurerm_backup_protected_vm.ephemeral :
      b.recovery_vault_name == "rsv-celebrimbor-erebor" && b.resource_group_name == "rg-celebrimbor"
      && b.backup_policy_id == "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/Microsoft.RecoveryServices/vaults/rsv-celebrimbor-erebor/backupPolicies/policy-celebrimbor-daily"
    ]) && length(azurerm_backup_protected_vm.ephemeral) == 2
    error_message = "Chaque VM jetable doit être protégée par le coffre et la politique daily du banc, lus par les data sources."
  }

  # Leur NSG naît avec les deux règles du banc, hors de la plage de Glorfindel (100–999).
  assert {
    condition = toset([for r in azurerm_network_security_group.ephemeral[0].security_rule : r.name]) == toset([
      "allow-ssh",
      "deny-inbound-default",
    ])
    error_message = "Le NSG des VM jetables doit naître avec les deux règles du banc, et elles seules."
  }
}
