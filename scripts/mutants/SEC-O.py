"""SEC-O (#1998; audit of 04/12, V-05; the maintainer's decisions of 11/12): a share per VM for the graves of VMs not
critical (glorfindel/model_budget.py, `real/grave/vm/<vm>`, `VM_USD` a day, apart from the ordinaries' `real/vm/<vm>`).
Each mutant takes a piece back: the share gone, a noisy VM empties the graves' envelope of the others (M7159); the
critical VM held by a share it must not have (M7160); the bound shifted by a call (M7161); one share for all the VMs,
a neighbour starved (M7162); the refusal admitted all the same, the model called (M7163); the share not named in the
code's path's reason (M7164); the release after a restore held by the VM's graves' share, against the maintainer's
decision of 16/12, « Exempter la levée » (M7165). M7159–M7165, measured by tests/unit/test_model_budget_grave_share.py."""
MB = "glorfindel/model_budget.py"
_G = "tests/unit/test_model_budget_grave_share.py::"

MUTANTS = [
    ("M7159", "no share per VM for the graves of VMs not critical: a noisy VM empties the graves' envelope (SEC-O)", MB,
     '            return ("real", "real/noncritical", f"real/grave/vm/{vm}")\n',
     '            return ("real", "real/noncritical")\n'),
    ("M7160", "a grave on a critical VM held by a share per VM: it waits for money (SEC-O)", MB,
     '            return ("real", "real/critical")\n',
     '            return ("real", "real/critical", f"real/grave/vm/{vm}")\n'),
    ("M7161", "the graves' share per VM shifted by a call: one more past 3 $ (SEC-O)", MB,
     '        if key.startswith("real/grave/vm/"):   # SEC-O: a VM not critical, its graves\' share — the same amount\n'
     '            return self.vm_usd\n',
     '        if key.startswith("real/grave/vm/"):   # SEC-O: a VM not critical, its graves\' share — the same amount\n'
     '            return self.vm_usd + self.unknown_usd\n'),
    ("M7162", "one graves' share for all the VMs: a neighbour starved by a noisy VM (SEC-O)", MB,
     '            return ("real", "real/noncritical", f"real/grave/vm/{vm}")\n',
     '            return ("real", "real/noncritical", "real/grave/vm/all")\n'),
    ("M7163", "a grave refused by its VM's share admitted all the same: the model called (SEC-O)", MB,
     "                if hit is None and full is None:\n",
     '                if hit is None and full is None or (hit and hit[0].startswith("real/grave/vm/")):\n'),
    ("M7164", "the code's path's reason does not name the VM's graves' share (SEC-O)", MB,
     "        return f\"la part des graves de la VM {key[len('real/grave/vm/'):]}\"\n",
     "        return key\n"),
    ("M7165", "the release after a restore held by its VM's graves' share: the isolation kept for a human (SEC-O)", MB,
     "        if grave and lift:              # SEC-O, 16/12: the release after a restore, never held by its VM's share\n",
     "        if grave and lift and False:    # SEC-O, 16/12: the release after a restore, never held by its VM's share\n"),
]
TESTS = {
    "M7159": f"{_G}test_a_vm_not_critical_that_spent_its_graves_share_goes_the_code_s_path",
    "M7160": f"{_G}test_a_grave_on_a_critical_vm_has_no_share",
    "M7161": f"{_G}test_a_vm_not_critical_that_spent_its_graves_share_goes_the_code_s_path",
    "M7162": f"{_G}test_a_neighbour_keeps_its_share_and_the_vm_s_ordinaries_go_on",
    "M7163": f"{_G}test_a_vm_not_critical_that_spent_its_graves_share_goes_the_code_s_path",
    "M7164": f"{_G}test_a_vm_not_critical_that_spent_its_graves_share_goes_the_code_s_path",
    "M7165": f"{_G}test_the_release_after_a_restore_is_never_held_by_the_vm_s_graves_share",
}
