"""DEL1 (#1388): E8 read the orphan sweep's narrowing (U1G) of a deleted VM's rule as a write « for » that VM — the
VM given one of its addresses since, held for nothing, freed by the watch's pass as the sweep's own property demands
(A3: `orphan_sweep`, the teardown). The oracle reads that write in the test's world now (`_freed_by_the_sweep`): a
deny before and after, nothing changed but its addresses on its side, fewer of them, each one taken away held by a
live NIC. Each mutant checks that the exemption opens no hole, or that the other way out is closed: M8864 rewrites
the rule whole (nothing freed: a write of the deleted VM's rule); M8865 writes the addresses kept on the rule's other
side (the attacker no longer blocked, the rule changed but for its addresses); M8866 never narrows (the VM given the
address stays cut off: what « nothing written » would cost, A3); M8867 lets the reassertion go on past a VM read
gone, its block's rules on Azure. Measured by the sequence of tests/unit/test_invariant_regressions.py (DEL1)."""
_NARROW = "glorfindel/providers/azure/narrow.py"
_REG = "tests/unit/test_invariant_regressions.py::test_a_deleted_vms_rule_narrowed_by_the_sweep_is_no_write_for_it"

MUTANTS = [
    ("M8864", "the orphan sweep's narrowing rewrites a deleted VM's rule whole: nothing freed, the rule written "
              "(DEL1, E8)",
     _NARROW, '    setattr(rule, f"{side}_address_prefixes", list(keep))\n',
     '    setattr(rule, f"{side}_address_prefixes", list(listed or keep))\n'),
    ("M8865", "the orphan sweep's narrowing writes the addresses kept on the rule's other side: the attacker no "
              "longer denied, a deleted VM's rule changed but for its addresses (DEL1, E8)",
     _NARROW, ('    setattr(rule, f"{side}_address_prefix", None)\n'
               '    setattr(rule, f"{side}_address_prefixes", list(keep))\n'),
     ('    other = "source" if side == "destination" else "destination"\n'
      '    setattr(rule, f"{other}_address_prefix", None)\n'
      '    setattr(rule, f"{other}_address_prefixes", list(keep))\n')),
    ("M8866", "the orphan sweep never narrows: a VM given a deleted VM's address, held for nothing, stays cut off "
              "behind the rule another VM Glorfindel holds keeps (DEL1, A3, U1G)",
     _NARROW, "    return keep if keep and len(keep) < len(values) else None\n", "    return None\n"),
    ("M8867", "the reassertion goes on past a VM read gone: its block judged on a check that read nothing "
              "(DEL1, E8)",
     "glorfindel/reassert.py",
     ('    if verification.get("vm_gone"):\n'
      '        return say_vm_gone(vm, rid, report, ip=ip)      # its own card, nothing written (Q6, RSM3)\n'),
     ('    if False:\n'
      '        return say_vm_gone(vm, rid, report, ip=ip)      # its own card, nothing written (Q6, RSM3)\n')),
]
TESTS = {mid: _REG for mid in ("M8864", "M8865", "M8866", "M8867")}
