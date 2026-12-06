resource "azurerm_virtual_network" "celebrimbor" {
  name                = "vnet-${local.project}${local.ns}"
  address_space       = [local.cfg.vnet_address_space]
  location            = azurerm_resource_group.celebrimbor.location
  resource_group_name = azurerm_resource_group.celebrimbor.name
  tags                = local.common_tags
}

resource "azurerm_subnet" "celebrimbor" {
  name                 = "subnet-${local.project}"
  resource_group_name  = azurerm_resource_group.celebrimbor.name
  virtual_network_name = azurerm_virtual_network.celebrimbor.name
  address_prefixes     = [local.cfg.subnet_address_prefix]
}

# NSG niveau SUBNET pour le baseline (un seul NSG partagé). Les topos NIC-level
# (multinic, mix_nsg) montent leurs propres NSG associés aux NICs.
resource "azurerm_network_security_group" "celebrimbor" {
  name                = "nsg-${local.project}${local.ns}"
  location            = azurerm_resource_group.celebrimbor.location
  resource_group_name = azurerm_resource_group.celebrimbor.name
  tags                = local.common_tags

  # Priorité 1000, PAS 100 : Glorfindel pose ses deny d'isolation / de blocage dans la
  # plage 100–999. Une allow à 100 passait avant eux (premier match gagnant) : SSH restait
  # ouvert sur une VM « isolée » et un brute force SSH traversait le blocage de son IP,
  # alors que la vérification (présence des règles) disait verified=True. Constat banc
  # 2026-10-05 ; `glorfindel audit` le signale désormais (check « NSG precedence »).
  #
  # NSGB1 (#1484) : les règles du banc sont déclarées en ligne et posées à la création du NSG ;
  # ensuite, Terraform ne compare plus ni ne réécrit la liste des règles (`ignore_changes`, plus bas).
  # Glorfindel pose ses blocages et ses isolements sur ce NSG (glorfindel-*, plage 100–999) :
  # sans cela, un `make celebrimbor-up` les retirait tous, en silence pour Terraform (51 le
  # 02/12). Ce que cela coûte : changer une règle ci-dessous ne change plus le NSG d'un banc
  # existant — elle ne vaut qu'à sa création (docs/azure.md, « NSG du banc »). La preuve :
  # tests/network_nsg.tftest.hcl ; tests/unit/test_bench_nsg.py.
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

  # La liste des règles seule : le nom, le lieu et les tags du NSG restent à Terraform. Des règles
  # séparées (azurerm_network_security_rule) laisseraient aussi celles de Glorfindel, mais les deux
  # du banc existent déjà sur Azure : il faudrait les importer, une fois, par un bloc gardé qu'un
  # banc neuf ne doit pas lire. Ici, rien à migrer.
  lifecycle {
    ignore_changes = [security_rule]
  }
}

resource "azurerm_subnet_network_security_group_association" "celebrimbor" {
  subnet_id                 = azurerm_subnet.celebrimbor.id
  network_security_group_id = azurerm_network_security_group.celebrimbor.id
}

resource "azurerm_public_ip" "celebrimbor_vm" {
  for_each            = local.vms
  name                = each.value.pip_name
  location            = azurerm_resource_group.celebrimbor.location
  resource_group_name = azurerm_resource_group.celebrimbor.name
  allocation_method   = "Static"
  sku                 = "Standard"
  tags                = local.common_tags
}

resource "azurerm_network_interface" "celebrimbor_vm" {
  for_each            = local.vms
  name                = each.value.nic_name
  location            = azurerm_resource_group.celebrimbor.location
  resource_group_name = azurerm_resource_group.celebrimbor.name
  tags                = local.common_tags

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.celebrimbor.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.celebrimbor_vm[each.key].id
  }
}
