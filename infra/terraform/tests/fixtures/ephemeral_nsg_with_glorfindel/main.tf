# EPH1 (#1880) : l'état des VM jetables dont Glorfindel a écrit dans leur NSG de sous-réseau — ce
# que Terraform relit sur Azure avant un ré-apply ciblé. Le premier run de tests/ephemeral.tftest.hcl
# l'applique contre un faux azurerm, puis le module du banc planifie sur cet état (le même state_key),
# avec les -target de TOPO_TARGETS_ephemeral. Le NSG porte l'adresse (count, instance 0), le nom, le
# lieu et le groupe de topo_ephemeral.tf (instance « default »), les deux règles du banc, et trois de
# Glorfindel : un blocage d'adresse, une isolation en entrée, une en sortie. Les adresses sont de la
# documentation (RFC 5737) ou du plan privé de la topologie, aucune réelle.

terraform {
  required_providers {
    azurerm = {
      source = "hashicorp/azurerm"
    }
  }
}

resource "azurerm_network_security_group" "ephemeral" {
  count               = 1
  name                = "nsg-celebrimbor-ephemeral"
  location            = "westeurope"
  resource_group_name = "rg-celebrimbor"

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

  security_rule {
    name                       = "glorfindel-block-198-51-100-9"
    priority                   = 200
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "198.51.100.9"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "glorfindel-isolation-deny-all-ephemeral-a"
    priority                   = 101
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "*"
    destination_address_prefix = "10.22.1.4"
  }

  security_rule {
    name                       = "glorfindel-isolation-deny-all-ephemeral-a-out"
    priority                   = 101
    direction                  = "Outbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "10.22.1.4"
    destination_address_prefix = "*"
  }
}
