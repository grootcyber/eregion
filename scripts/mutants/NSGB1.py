"""NSGB1 (#1484): an apply of the bench never removes the rules Glorfindel wrote in the subnet's NSG
(infra/terraform/network.tf). M9728-M9731, measured by tests/unit/test_bench_nsg.py (the Terraform plan
itself, over an NSG Glorfindel wrote in: infra/terraform/tests/network_nsg.tftest.hcl).
"""
NETWORK_TF = "infra/terraform/network.tf"
_TESTS = "tests/unit/test_bench_nsg.py"

MUTANTS = [
    ("M9728", "the NSG ignores its tags instead of its rules: inline again, a make celebrimbor-up removes every "
     "block and isolation Glorfindel wrote (NSGB1)", NETWORK_TF,
     "    ignore_changes = [security_rule]\n", "    ignore_changes = [tags]\n"),
    ("M9729", "the NSG ignores everything: its tags and its place no longer follow the code, the bench's "
     "inscription drifts in silence (NSGB1)", NETWORK_TF,
     "    ignore_changes = [security_rule]\n", "    ignore_changes = all\n"),
    ("M9730", "the bench's SSH allow back at 100, in Glorfindel's range: it passes before an isolation or a "
     "block, verified=True all the same (the finding of 05/10, NSGB1)", NETWORK_TF,
     '    name                       = "allow-ssh"\n    priority                   = 1000\n',
     '    name                       = "allow-ssh"\n    priority                   = 100\n'),
    ("M9731", "a separate rule on the bench's NSG, whose rules are inline: the two overwrite each other at "
     "each apply (NSGB1)", NETWORK_TF,
     'resource "azurerm_subnet_network_security_group_association" "celebrimbor" {\n',
     'resource "azurerm_network_security_rule" "probe" {\n'
     '  name                        = "probe"\n'
     '  priority                    = 1100\n'
     '  direction                   = "Inbound"\n'
     '  access                      = "Allow"\n'
     '  protocol                    = "Tcp"\n'
     '  source_port_range           = "*"\n'
     '  destination_port_range      = "443"\n'
     '  source_address_prefix       = "*"\n'
     '  destination_address_prefix  = "*"\n'
     '  resource_group_name         = azurerm_resource_group.celebrimbor.name\n'
     '  network_security_group_name = azurerm_network_security_group.celebrimbor.name\n'
     '}\n\n'
     'resource "azurerm_subnet_network_security_group_association" "celebrimbor" {\n'),
]
TESTS = {f"M{n}": _TESTS for n in range(9728, 9732)}
