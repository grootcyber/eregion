"""EPH1 (#1880): two disposable bench VMs, set up and torn down by a targeted apply
(infra/terraform/topo_ephemeral.tf, the Makefile's TOPO_TARGETS_ephemeral), and Imladris's ephemeral
list that adds them to its session-drain and restore lists (infra/glorfindel-host/main.tf). M5676-M5679,
and M6021-M6024 for the guards the cross-review asked for (a TOPO with an empty element, the scoped down
without -target, the state that cannot be read, init before the check under make -j); all measured by tests/unit/test_bench_ephemeral.py and tests/unit/test_glorfindel_host.py (the same contract
the CI's terraform-test job plans against a fake azurerm: infra/terraform/tests/ephemeral*.tftest.hcl,
infra/glorfindel-host/tests/ephemeral.tftest.hcl).
"""
TOPO_TF = "infra/terraform/topo_ephemeral.tf"
MK = "Makefile"
HOST_TF = "infra/glorfindel-host/main.tf"
_T = "tests/unit/test_bench_ephemeral.py"
_HOST = "tests/unit/test_glorfindel_host.py::test_the_ephemeral_vms_join_both_lists_and_no_committed_list_names_them"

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
    ("M6021", "a TOPO with an empty element (`,`, `a,,b`) passes the check: its list is empty, and the scoped "
     "branch of the down runs terraform with no -target (the cross-review of EPH1, B1)", MK,
     "TOPO_EMPTY_ELEMENT = $(if $(TOPO),$(or $(findstring $(comma)$(comma),$(comma)$(TOPO)$(comma)),"
     "$(findstring $(space),$(TOPO))))\n",
     "TOPO_EMPTY_ELEMENT =\n"),
    ("M6022", "the scoped down no longer refuses an empty -target list: with the check skipped, `TOPO=,` "
     "destroys the whole bench, past CONFIRM (EPH1, B1)", MK,
     "\t   [ -n \"$$targets\" ] || { echo \"!! celebrimbor-down TOPO='$(TOPO)': no -target to pass, the destroy "
     "would not be scoped. Nothing is run.\" >&2; exit 1; }; \\\n",
     ""),
    ("M6023", "the alive guard opens again on a state it cannot read: any failure of `state list` passes "
     "as \"no disposable VM\", and the untargeted apply runs (EPH1, B2)", MK,
     "\t  printf '%s\\n' \"$$out\" | grep -q 'No state file was found' || { \\\n",
     "\t  printf '%s\\n' \"$$out\" | grep -q '' || { \\\n"),
    ("M6024", "init no longer waits for the TOPO check: under make -j, or called alone, terraform init runs "
     "before a mixed TOPO is refused (EPH1, P1)", MK,
     "celebrimbor-init: celebrimbor-topo-check\n", "celebrimbor-init:\n"),
]
TESTS = {
    "M5676": f"{_T}::test_the_topology_is_off_in_the_config_and_its_vms_never_enrolled",
    "M5677": f"{_T}::test_the_topology_references_no_managed_resource_out_of_itself",
    "M5678": f"{_T}::test_the_makefile_targets_are_the_resources_of_the_file_one_by_one",
    "M5679": _HOST,
    "M6021": f"{_T}::test_a_topo_with_an_empty_element_is_refused_before_terraform",
    "M6022": f"{_T}::test_the_scoped_down_refuses_an_empty_target_list_even_past_the_check",
    "M6023": f"{_T}::test_the_alive_guard_closes_on_a_state_it_cannot_read",
    "M6024": f"{_T}::test_init_waits_for_the_topo_check_even_in_parallel",
}
