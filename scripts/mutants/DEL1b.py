"""DEL1b (#1393): E8's exemption of the orphan sweep's narrowing of a deleted VM's rule (DEL1, `_freed_by_the_sweep`)
tightened, from its review's three findings. Every address taken away is one of a live NIC that NSG governs, of a VM
Glorfindel holds for nothing (outside `_held()` as the pass began); and the rule written once in the pass (its
writes and deletes in the test's journal since the pass began), E8 judging no longer the pass's net effect alone.
Each mutant checks one clause. M8879 narrows the wrong way (the held VM's address taken away, the free one kept:
the address clause, `_held()`); M8880 has the reassertion write a deleted VM's block rules again, as they are
(the clause « nothing written » had no mutant of its own); M8881 writes the rule widened to every address before
narrowing it (a faulty write hidden by the net effect: written once); M8882 has the reassertion write a deleted
VM's isolation rules again (« nothing written », the isolation's side); M8883 reads a NIC as cut by a rule on an
NSG that does not govern it (the narrowing frees a VM the rule never cut: the clause « that NSG governs »).
Measured by the sequences of tests/unit/test_invariant_regressions.py (DEL1, DEL1b)."""
_NARROW = "glorfindel/providers/azure/narrow.py"
_REASSERT = "glorfindel/reassert.py"
_REG = "tests/unit/test_invariant_regressions.py"

_REWRITE = ('                try:\n'
            '                    r = connector._network.security_rules.get(p["nsg_rg"], p["nsg_name"], n)\n'
            '                    connector._network.security_rules.begin_create_or_update(\n'
            '                        p["nsg_rg"], p["nsg_name"], n, r)\n'
            '                except Exception:\n'
            '                    pass\n')

MUTANTS = [
    ("M8879", "the orphan sweep narrows a deleted VM's rule the wrong way: the address of the VM Glorfindel holds "
              "taken away, the one of the VM held for nothing kept (DEL1b, E8)",
     _NARROW, '    setattr(rule, f"{side}_address_prefixes", list(keep))\n',
     '    setattr(rule, f"{side}_address_prefixes", [v for v in listed if v not in keep])\n'),
    ("M8880", "the reassertion writes a deleted VM's block rules again, as they are, before saying it gone "
              "(DEL1b, E8: nothing written)",
     _REASSERT, ('    if verification.get("vm_gone"):\n'
                 '        return say_vm_gone(vm, rid, report, ip=ip)      # its own card, nothing written (Q6, RSM3)\n'),
     ('    if verification.get("vm_gone"):\n'
      '        for p in b.get("placements") or []:\n'
      '            for n in (p["rule"], p["rule"] + "-out"):\n'
      + _REWRITE +
      '        return say_vm_gone(vm, rid, report, ip=ip)      # its own card, nothing written (Q6, RSM3)\n')),
    ("M8881", "the orphan sweep writes a deleted VM's rule widened to every address, then narrowed: two writes "
              "in the pass, the net effect a narrowing (DEL1b, E8: written once)",
     _NARROW, ('    setattr(rule, f"{side}_address_prefix", None)\n'
               '    setattr(rule, f"{side}_address_prefixes", list(keep))\n'),
     ('    setattr(rule, f"{side}_address_prefix", "*")\n'
      '    setattr(rule, f"{side}_address_prefixes", [])\n'
      '    _finished(network.security_rules.begin_create_or_update(nsg_rg, nsg_name, name, rule), f"règle {name}")\n'
      '    setattr(rule, f"{side}_address_prefix", None)\n'
      '    setattr(rule, f"{side}_address_prefixes", list(keep))\n')),
    ("M8882", "the reassertion writes a deleted VM's isolation rules again, as they are, before saying it gone "
              "(DEL1b, E8: nothing written)",
     _REASSERT, ('    if verification.get("vm_gone"):\n'
                 '        return say_vm_gone(vm, rid, report)      # its own card, nothing written (Q6, RSM3)\n'),
     ('    if verification.get("vm_gone"):\n'
      '        for p in state.get("placements") or []:\n'
      '            for n in [x for x in (p.get("rule_in"), p.get("rule_out")) if x]:\n'
      + _REWRITE +
      '        return say_vm_gone(vm, rid, report)      # its own card, nothing written (Q6, RSM3)\n')),
    ("M8883", "the orphan sweep reads a NIC as cut by a rule on an NSG that does not govern it: a deleted VM's rule "
              "narrowed to free a VM it never cut (DEL1b, E8)",
     "glorfindel/providers/azure/sweep.py",
     ('                cut = [h for h in now_on if nic_nsg.get(h["nic_id"].rstrip("/").lower()) == nsg_key\n'
      '                       or nic_subnets.get(h["nic_id"].rstrip("/").lower(), set()) & subnets]\n'),
     '                cut = list(now_on)\n'),
]
TESTS = {
    "M8879": f"{_REG} -k narrowed_the_wrong_way",
    "M8880": f"{_REG} -k deleted_vms_rule_narrowed_by_the_sweep_is_no_write_for_it",
    "M8881": f"{_REG} -k written_twice_in_one_pass",
    "M8882": f"{_REG} -k deleted_vms_isolation_rules_are_never_written",
    "M8883": f"{_REG} -k behind_an_nsg_that_does_not_govern",
}
