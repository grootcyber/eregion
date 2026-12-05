"""NSGB1 (#1484): an apply of the bench never removes the rules Glorfindel wrote in the subnet's NSG
(infra/terraform/network.tf). M9728-M9731, measured by tests/unit/test_bench_nsg.py (the Terraform plan
itself, over an NSG Glorfindel wrote in: infra/terraform/tests/network_nsg.tftest.hcl).

M9749-M9751 (review r1): what a tftest may apply — a fixture of `terraform {}` and azurerm resources
only, in .tf and .tf.json (tests/unit/test_workflows.py, its guard and the tests that measure it).

M9772-M9775 (review r2): a key repeated in a fixture's .tf.json, and a tftest that applies against a
provider not mocked (no mock_provider "azurerm", a provider block, providers = in the run).
"""
NETWORK_TF = "infra/terraform/network.tf"
_TESTS = "tests/unit/test_bench_nsg.py"
WORKFLOWS_TEST = "tests/unit/test_workflows.py"
_GUARD = (f"{WORKFLOWS_TEST}::test_an_applied_fixture_outside_the_list_is_refused "
          f"{WORKFLOWS_TEST}::test_the_bench_wrapped_in_an_applied_fixture_fails_the_guard")
_PROVIDER_GUARD = f"{WORKFLOWS_TEST}::test_a_tftest_that_applies_against_a_real_provider_fails_the_guard"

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
    ("M9749", "a fixture's .tf.json never read: an applied fixture wraps the bench module in JSON, its "
     "local-exec run (NSGB1, review r1)", WORKFLOWS_TEST,
     '    files = sorted(fixture.glob("*.tf")) + sorted(fixture.glob("*.tf.json"))\n',
     '    files = sorted(fixture.glob("*.tf"))\n'),
    ("M9750", "every top-level block admitted but `provider`: `module \"bench\"`, `data`, another "
     "provider's resource applied by a tftest (NSGB1, review r1)", WORKFLOWS_TEST,
     '                    if header != ["terraform"] and not (\n',
     '                    if header[:1] == ["provider"] and not (\n'),
    ("M9751", "a provisioner on an azurerm resource of an applied fixture admitted: a tftest runs a local "
     "command (NSGB1, review r1)", WORKFLOWS_TEST,
     '_FIXTURE_FORBIDDEN_NESTED = {"provisioner", "connection"}\n',
     '_FIXTURE_FORBIDDEN_NESTED = {"connection"}\n'),
    ("M9772", "a fixture's .tf.json read by a json that keeps the last of two equal keys: a second "
     "\"resource\" hides a null_resource or a provisioner that Terraform applies (NSGB1, review r2)",
     WORKFLOWS_TEST,
     "        doc = json.loads(text, object_pairs_hook=_no_repeated_key)\n",
     "        doc = json.loads(text)\n"),
    ("M9773", "a tftest that applies without mocking azurerm, or with an aliased mock: the fixture applied "
     "against the real provider of the hand that runs it (NSGB1, review r2)", WORKFLOWS_TEST,
     "    if not _TFTEST_MOCKS_AZURERM.search(text) or _TFTEST_ALIAS.search(text):\n",
     "    if False:\n"),
    ("M9774", "a provider block in a tftest that applies: a run handed the real azurerm (NSGB1, review r2)",
     WORKFLOWS_TEST,
     "    if _TFTEST_PROVIDER_BLOCK.search(text):\n",
     "    if False:\n"),
    ("M9775", "providers = in the run that applies: the fixture applied against a provider the tftest "
     "names (NSGB1, review r2)", WORKFLOWS_TEST,
     "    if _TFTEST_PROVIDERS_KEY.search(block):\n",
     "    if False:\n"),
]
TESTS = ({f"M{n}": _TESTS for n in range(9728, 9732)} | {f"M{n}": _GUARD for n in range(9749, 9752)}
         | {"M9772": _GUARD} | {f"M{n}": _PROVIDER_GUARD for n in range(9773, 9776)})
