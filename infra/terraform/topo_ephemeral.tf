# ── Topologie 9 — deux VM jetables pour un banc daté (EPH1, #1880) ─────────────────
# Deux VM neuves, le temps d'un banc (~48 h), détruites après lui : ephemeral-a (isolation,
# blocage : ISO4, ISO4b, BLK1) et ephemeral-b (restore, probation : LEV4, LEV7). Ni bree (la
# pré-observation) ni gondolin ne portent ces exercices.
#
# Dans rg-celebrimbor, le groupe du banc : les droits d'Imladris (Reader, Response, Restore) et
# ses lectures de session_drain_vms / restore_vms y vivent. Mais posées par un apply CIBLÉ, sur
# elles seules : `make celebrimbor-plan TOPO=ephemeral` puis `make celebrimbor-up TOPO=ephemeral`
# (le Makefile pose les -target de TOPO_TARGETS_ephemeral). Un apply complet toucherait le disque
# LUN 10 de gondolin (null_resource.clean_lun10, vm.tf) et, si multinic ou sharednsg sont montées,
# retirerait les règles de Glorfindel de leurs NSG (ceux-là n'ignorent pas security_rule ; le NSG
# du banc et celui d'ici, si : NSGB1) : jamais pour monter deux VM.
#
# La règle qui tient l'apply ciblé : RIEN ici ne référence une ressource gérée du banc de base.
# Un -target tire les dépendances de ce qu'il vise ; tout ce que la topologie lit du banc (le
# groupe, la DCR, le coffre, la politique de sauvegarde) passe par des data sources, par leur
# nom — lues, jamais écrites. Les preuves : tests/ephemeral_target.tftest.hcl (le plan ciblé,
# chaque ressource du banc empoisonnée : il réussit, donc aucune n'y est ; les liens par data
# source), tests/ephemeral.tftest.hcl (éteinte par défaut, les noms lus = ceux que le banc gère,
# le ré-apply garde les règles de Glorfindel) et tests/unit/test_bench_ephemeral.py (aucune
# référence à une ressource gérée hors de ce fichier, les -target du Makefile = les ressources
# d'ici, la liste empoisonnée complète).
#
# Non inscrites (eregion_core/inscription.py, O0) : unenrolled_tags, comme bree — sans
# eregion-target ni annatar-test, aucun injecteur ne les vise. Glorfindel, lui, agit dessus.
# always-on=true : pas d'auto-shutdown pendant leur vie (la sauvegarde de 02:00 UTC doit les
# trouver allumées), et `make celebrimbor-stop` les épargne sans VM= ni ALL=1.
#
# Démontage : `make celebrimbor-down TOPO=ephemeral` (les mêmes -target, en destroy), APRÈS avoir
# vidé la liste éphémère d'Imladris (infra/glorfindel-host/ephemeral.auto.tfvars) et refait son
# apply. Gestes, dans l'ordre : docs/operations.md, « Les VM jetables du banc (EPH1) ».

locals {
  ephemeral_on  = try(local.topo_enabled.ephemeral, false) ? 1 : 0
  ephemeral_vms = local.ephemeral_on == 1 ? toset(["a", "b"]) : toset([])
  ephemeral_tags = merge(local.unenrolled_tags, {
    ttl  = "destroy-after-test"
    topo = "ephemeral"
  })
}

# ── Le banc de base, lu par son nom (data sources : un -target ne les écrit jamais) ──
data "azurerm_resource_group" "ephemeral_bench" {
  count = local.ephemeral_on
  name  = local.base_rg
}

data "azurerm_monitor_data_collection_rule" "ephemeral_bench" {
  count               = local.ephemeral_on
  name                = "dcr-${local.project}${local.ns}"
  resource_group_name = local.base_rg
}

data "azurerm_recovery_services_vault" "ephemeral_bench" {
  count               = local.ephemeral_on
  name                = "rsv-${local.project}-${local.cfg.rsv_name}${local.ns}"
  resource_group_name = local.base_rg
}

data "azurerm_backup_policy_vm" "ephemeral_bench" {
  count               = local.ephemeral_on
  name                = "policy-${local.project}-daily"
  recovery_vault_name = data.azurerm_recovery_services_vault.ephemeral_bench[0].name
  resource_group_name = local.base_rg
}

# ── Leur réseau : un VNet, un sous-réseau, LEUR NSG de sous-réseau ───────────────────
resource "azurerm_virtual_network" "ephemeral" {
  count               = local.ephemeral_on
  name                = "vnet-${local.project}-ephemeral${local.ns}"
  address_space       = ["10.22.0.0/16"]
  location            = data.azurerm_resource_group.ephemeral_bench[0].location
  resource_group_name = data.azurerm_resource_group.ephemeral_bench[0].name
  tags                = local.ephemeral_tags
}

resource "azurerm_subnet" "ephemeral" {
  count                = local.ephemeral_on
  name                 = "subnet-${local.project}-ephemeral"
  resource_group_name  = data.azurerm_resource_group.ephemeral_bench[0].name
  virtual_network_name = azurerm_virtual_network.ephemeral[0].name
  address_prefixes     = ["10.22.1.0/24"]
}

# Les deux règles du NSG du banc (network.tf), posées à la création. Ensuite Terraform ne
# compare plus la liste (`ignore_changes`, comme NSGB1) : Glorfindel écrit ses blocages et ses
# isolements ici (glorfindel-*, plage 100–999 ; ISO4 y ouvre aussi, ~45 min, une autorisation
# AzureCloud), et un ré-apply ciblé ne les retire pas. Choisi plutôt que des règles
# séparées (azurerm_network_security_rule) : la même forme que le NSG du banc, que le cœur et
# `glorfindel audit` connaissent déjà ; un NSG neuf, rien à importer. Ce que cela coûte : changer
# une règle ci-dessous ne vaut qu'à la création — pour deux VM de 48 h, rien.
resource "azurerm_network_security_group" "ephemeral" {
  count               = local.ephemeral_on
  name                = "nsg-${local.project}-ephemeral${local.ns}"
  location            = data.azurerm_resource_group.ephemeral_bench[0].location
  resource_group_name = data.azurerm_resource_group.ephemeral_bench[0].name
  tags                = local.ephemeral_tags

  security_rule {
    name                       = "allow-ssh"
    priority                   = 1000
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "deny-inbound-default"
    priority                   = 4096
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }

  lifecycle {
    ignore_changes = [security_rule]
  }
}

resource "azurerm_subnet_network_security_group_association" "ephemeral" {
  count                     = local.ephemeral_on
  subnet_id                 = azurerm_subnet.ephemeral[0].id
  network_security_group_id = azurerm_network_security_group.ephemeral[0].id
}

# ── Les deux VM : l'image, la taille, l'admin et la clé du banc (vm.tf) ──────────────
resource "azurerm_public_ip" "ephemeral" {
  for_each            = local.ephemeral_vms
  name                = "pip-${local.project}-ephemeral-${each.key}${local.ns}"
  location            = data.azurerm_resource_group.ephemeral_bench[0].location
  resource_group_name = data.azurerm_resource_group.ephemeral_bench[0].name
  allocation_method   = "Static"
  sku                 = "Standard"
  tags                = local.ephemeral_tags
}

resource "azurerm_network_interface" "ephemeral" {
  for_each            = local.ephemeral_vms
  name                = "nic-${local.project}-ephemeral-${each.key}${local.ns}"
  location            = data.azurerm_resource_group.ephemeral_bench[0].location
  resource_group_name = data.azurerm_resource_group.ephemeral_bench[0].name
  tags                = local.ephemeral_tags

  ip_configuration {
    name                          = "primary"
    subnet_id                     = azurerm_subnet.ephemeral[0].id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.ephemeral[each.key].id
  }
}

resource "azurerm_linux_virtual_machine" "ephemeral" {
  for_each            = local.ephemeral_vms
  name                = "vm-${local.project}-ephemeral-${each.key}${local.ns}"
  resource_group_name = data.azurerm_resource_group.ephemeral_bench[0].name
  location            = data.azurerm_resource_group.ephemeral_bench[0].location
  size                = local.cfg.vm_size
  admin_username      = local.cfg.admin_username
  tags                = merge(local.ephemeral_tags, { "always-on" = "true" })

  network_interface_ids = [azurerm_network_interface.ephemeral[each.key].id]

  identity {
    type = "SystemAssigned"
  }

  admin_ssh_key {
    username   = local.cfg.admin_username
    public_key = var.admin_ssh_public_key
  }

  os_disk {
    caching              = local.cfg.os_disk.caching
    storage_account_type = local.cfg.os_disk.storage_account_type
  }

  source_image_reference {
    publisher = local.cfg.vm_image.publisher
    offer     = local.cfg.vm_image.offer
    sku       = local.cfg.vm_image.sku
    version   = local.cfg.vm_image.version
  }
}

# ── Découverte par la watch : AMA + la DCR du banc (lue par son nom) → Heartbeat ─────
resource "azurerm_virtual_machine_extension" "ephemeral_ama" {
  for_each                   = local.ephemeral_vms
  name                       = "AzureMonitorLinuxAgent"
  virtual_machine_id         = azurerm_linux_virtual_machine.ephemeral[each.key].id
  publisher                  = "Microsoft.Azure.Monitor"
  type                       = "AzureMonitorLinuxAgent"
  type_handler_version       = "1.0"
  auto_upgrade_minor_version = true
}

resource "azurerm_monitor_data_collection_rule_association" "ephemeral" {
  for_each                = local.ephemeral_vms
  name                    = "dcra-${local.project}-ephemeral-${each.key}${local.ns}"
  target_resource_id      = azurerm_linux_virtual_machine.ephemeral[each.key].id
  data_collection_rule_id = data.azurerm_monitor_data_collection_rule.ephemeral_bench[0].id
}

resource "azurerm_role_assignment" "ephemeral_ama_dcr" {
  for_each             = local.ephemeral_vms
  scope                = data.azurerm_monitor_data_collection_rule.ephemeral_bench[0].id
  role_definition_name = "Monitoring Metrics Publisher"
  principal_id         = azurerm_linux_virtual_machine.ephemeral[each.key].identity[0].principal_id
}

# ── Sauvegarde : le coffre du banc, sa politique daily (02:00 UTC), lus par leur nom ──
# Le premier point de restauration vient de la sauvegarde de la nuit, si l'apply passe avant
# 02:00 UTC ; après, `make celebrimbor-ephemeral-backup` en demande un tout de suite.
# Au démontage, la protection est arrêtée et ses données supprimées ; le coffre les garde en
# suppression douce (docs/operations.md, « Les VM jetables du banc (EPH1) »).
resource "azurerm_backup_protected_vm" "ephemeral" {
  for_each            = local.ephemeral_vms
  resource_group_name = data.azurerm_recovery_services_vault.ephemeral_bench[0].resource_group_name
  recovery_vault_name = data.azurerm_recovery_services_vault.ephemeral_bench[0].name
  source_vm_id        = azurerm_linux_virtual_machine.ephemeral[each.key].id
  backup_policy_id    = data.azurerm_backup_policy_vm.ephemeral_bench[0].id
}
