# NSGB1 (#1484) : l'état d'un banc dont Glorfindel a écrit dans le NSG du sous-réseau — ce que
# Terraform relit sur Azure avant un plan. Le premier run de tests/network_nsg.tftest.hcl l'applique
# contre un faux azurerm, puis le module du banc planifie sur cet état (le même state_key). Le NSG porte l'adresse, le nom, le lieu et le groupe du module (network.tf, instance
# « default »), les deux règles du banc, et trois règles de Glorfindel : un blocage d'adresse, une
# isolation en entrée, une en sortie. Les adresses sont de la documentation (RFC 5737), aucune réelle.

terraform {
  required_providers {
    azurerm = {
      source = "hashicorp/azurerm"
    }
  }
}

resource "azurerm_network_security_group" "celebrimbor" {
  name                = "nsg-celebrimbor"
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
    name                       = "glorfindel-block-203-0-113-7"
    priority                   = 200
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "203.0.113.7"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "glorfindel-isolation-deny-all-gondolin"
    priority                   = 101
    direction                  = "Inbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "*"
    destination_address_prefix = "10.10.1.4"
  }

  security_rule {
    name                       = "glorfindel-isolation-deny-all-gondolin-out"
    priority                   = 101
    direction                  = "Outbound"
    access                     = "Deny"
    protocol                   = "*"
    source_port_range          = "*"
    destination_port_range     = "*"
    source_address_prefix      = "10.10.1.4"
    destination_address_prefix = "*"
  }
}
