"""EPH1 (#1880): two disposable bench VMs, set up and torn down by a targeted apply
(infra/terraform/topo_ephemeral.tf, the Makefile's TOPO_TARGETS_ephemeral), and Imladris's ephemeral
list that adds them to its session-drain and restore lists (infra/glorfindel-host/main.tf). M5676-M5679,
measured by tests/unit/test_bench_ephemeral.py and tests/unit/test_glorfindel_host.py (the same contract
the CI's terraform-test job plans against a fake azurerm: infra/terraform/tests/ephemeral*.tftest.hcl,
infra/glorfindel-host/tests/ephemeral.tftest.hcl).
"""
TOPO_TF = "infra/terraform/topo_ephemeral.tf"
MK = "Makefile"
HOST_TF = "infra/glorfindel-host/main.tf"
_T = "tests/unit/test_bench_ephemeral.py"
_HOST = "tests/unit/test_glorfindel_host.py::test_the_ephemeral_vms_join_both_lists_and_no_name_is_committed"

MUTANTS = [
    ("M5676", "the disposable VMs' NSG ignores its tags instead of its rules: a targeted re-apply removes "
     "every block and isolation Glorfindel wrote there during the bench (EPH1)", TOPO_TF,
     "    ignore_changes = [security_rule]\n", "    ignore_changes = [tags]\n"),
    ("M5677", "the DCR association points at the bench's managed DCR instead of reading it by name: a "
     "-target pulls the bench's DCR into the plan, and an apply of two VMs touches the bench (EPH1)",
     TOPO_TF,
     "  data_collection_rule_id = data.azurerm_monitor_data_collection_rule.ephemeral_bench[0].id\n",
     "  data_collection_rule_id = azurerm_monitor_data_collection_rule.celebrimbor.id\n"),
    ("M5678", "one -target missing from the Makefile: the VMs come up without their backup protection, "
     "so the nightly backup takes no recovery point and the restore exercise has none (EPH1)", MK,
     " -target=azurerm_role_assignment.ephemeral_ama_dcr -target=azurerm_backup_protected_vm.ephemeral\n",
     " -target=azurerm_role_assignment.ephemeral_ama_dcr\n"),
    ("M5679", "the ephemeral list joins the session drain but not the neutralisation before a restore: a "
     "restore on a disposable VM runs without its neutralisation (EPH1)", HOST_TF,
     "  restore_vms_all       = concat(var.restore_vms, var.ephemeral_vms)\n",
     "  restore_vms_all       = var.restore_vms\n"),
]
TESTS = {
    "M5676": f"{_T}::test_the_topology_is_off_in_the_config_and_its_vms_never_enrolled",
    "M5677": f"{_T}::test_the_topology_references_no_managed_resource_out_of_itself",
    "M5678": f"{_T}::test_the_makefile_targets_are_the_resources_of_the_file_one_by_one",
    "M5679": _HOST,
}
