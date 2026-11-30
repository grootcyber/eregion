"""RSM3b (#1329): the subnet a perimeter block protects, noted when it is laid (`perimeter_subnet`), and its pair
judged against it; the VM deleted judged by the invariant machine (docs/design/reaffirmation.md §2.3, E7, E8).
Each mutant puts back a way it could go wrong: M8569 judges a merged entry's pair by RSM3's criterion alone (one
NSG on two subnets of the VM, taken off one: the check `True`, the pass silent, the first subnet's VMs reached —
the review of RSM3, 25/11); M8570 the same for a perimeter block alone; M8571 and M8572 never note the subnet,
on a new entry and on one merged over the VM's block; M8573 leaves the card of a VM deleted pending once it is
lifted; M8574 says « replaced » of an NSG taken off; M8575 reads the subnet of a NIC on it unread as carrying no
NSG (gone on a guess, A0); M8576 reads the subnet's own read that fails as carrying the pair's NSG (the VM
« moved » on a guess); M8577 and M8578 never say the VM moved, a merged entry and a block alone; M8579 has the
card say the three causes it may be of a pair whose cause is known; M8580 notes no subnet from the primary NIC's
own read (a NIC unread at the write, the entry without it). The review of RSM3b (30/11): M8597 reads the subnet
noted, deleted since, as unread (the check never concludes again, the pair never put back); M8598 moves the subnet
noted to the primary's of the moment at a put-back (a world said or silent by a put-back between); M8599 erases
the subnet noted on a write that couldn't read it; M8600 reads that deleted subnet as the NSG taken off; M8593 says that deleted subnet « moved » (its card: the
pair still covers the other VMs there). Measured by tests/unit/test_perimeter_home.py, tests/unit/test_reassert_gone.py
and the sequences of tests/unit/test_invariant_regressions.py (RSM3b)."""
_PER = "glorfindel/providers/azure/perimeter.py"
_ST = "glorfindel/response/state.py"
_G = "glorfindel/reassert_gone.py"
_HOME = "tests/unit/test_perimeter_home.py::"
_GONE = "tests/unit/test_reassert_gone.py::"
_REG = "tests/unit/test_invariant_regressions.py::"

MUTANTS = [
    ("M8569", "a merged entry's pair judged by RSM3's criterion alone: its NSG taken off the subnet it protects, "
              "still on the VM's other subnet, read held — the check `True`, nothing said (RSM3b)",
     _PER,
     "        cause = self._home_cause(perimeter[0], perimeter[1], subnet, list(targets.values())) if subnet else "
     "None\n",
     "        cause = None\n"),
    ("M8570", "a perimeter block alone judged by RSM3's criterion alone: its NSG off the subnet it protects, a NIC "
              "of the VM still behind it elsewhere, never said off (RSM3b)",
     _PER, "        cause = self._home_cause(nsg_rg, nsg_name, subnet, seen) if subnet else None\n",
     "        cause = None\n"),
    ("M8571", "a new perimeter entry notes no subnet: judged as an earlier version's (RSM3b)",
     _ST, '            **({"perimeter_subnet": subnet} if subnet and not scoped else {}),\n', ""),
    ("M8572", "a perimeter merged over the VM's block notes no subnet (RSM3b)",
     _ST, "            prev.update(nsg=nsg, nsg_scope=nsg_scope, rule=rule, scoped=False, perimeter_subnet=kept or "
          "subnet)\n",
     "            prev.update(nsg=nsg, nsg_scope=nsg_scope, rule=rule, scoped=False)\n"),
    ("M8573", "the card of a VM deleted left pending once its isolation is lifted (RSM3b, E8)",
     _G, '            _resolve(e["id"], note=LIFTED)\n', "            pass\n"),
    ("M8574", "an NSG taken off the subnet said « replaced » (RSM3b)",
     _PER, '        if now is None:\n            return "removed"\n', '        if now is None:\n            return "replaced"\n'),
    ("M8575", "the subnet of a NIC on it unread (a 429) read as carrying no NSG: the pair said off on a guess "
              "(RSM3b, A0)",
     _PER, '        if any(t.get("subnet_unreadable") for t in on):\n            return "unread"\n', ""),
    ("M8576", "the subnet's own read that fails read as carrying the pair's NSG: the VM said moved on a guess "
              "(RSM3b, A0)",
     _PER, '                return "deleted" if _is_not_found(exc) else "unread"\n', "                return None\n"),
    ("M8577", "a merged entry's VM that left the subnet its pair protects never said moved (RSM3b)",
     _PER, '                **({"perimeter_cause": cause or "moved"} if subnet else {})}\n',
     '                **({"perimeter_cause": cause} if subnet else {})}\n'),
    ("M8578", "a perimeter block alone whose VM left its subnet never said moved (RSM3b)",
     _PER, '        cause = cause or ("moved" if subnet else None)\n', ""),
    ("M8579", "the card says the three causes it may be of a pair whose cause is known (RSM3b)",
     _G, '    reason = _off_reason(vm, ip, str(off), target, bool(b.get("placements")), v.get("perimeter_cause"),\n',
     '    reason = _off_reason(vm, ip, str(off), target, bool(b.get("placements")), None,\n'),
    ("M8580", "the primary NIC's subnet never noted from its own read: the entry judged as an earlier version's "
              "(RSM3b)",
     "glorfindel/providers/azure/network.py", '        if into is not None:\n            into["subnet"] = subnet_id\n',
     ""),
    ("M8597", "the subnet noted, deleted since (a 404), read unread: the check never concludes again, the pair never "
              "put back (RSM3b's review)",
     _PER, '                return "deleted" if _is_not_found(exc) else "unread"\n', '                return "unread"\n'),
    ("M8598", "a put-back moves the subnet noted to the primary NIC's of the moment: a removal from the first said or "
              "silent by a put-back between (RSM3b's review)",
     _ST, '            kept = prev.get("perimeter_subnet") if (prev.get("nsg") or "").lower() == nsg.lower() else None\n',
     "            kept = None\n"),
    ("M8599", "a write that couldn't read the subnet erases the one noted (RSM3b's review)",
     _ST, "perimeter_subnet=kept or subnet)\n", "perimeter_subnet=subnet)\n"),
    ("M8600", "the subnet noted, deleted since, read as the NSG taken off it: the pair said off, never put back at "
              "home (RSM3b's review)",
     _PER, '                return "deleted" if _is_not_found(exc) else "unread"\n',
     '                return "removed" if _is_not_found(exc) else "unread"\n'),
    ("M8593", "the subnet noted, deleted since, said « moved »: the card says the pair still covers the other VMs of a "
              "subnet that is no more (RSM3b's review, tour 3)",
     _PER, ('            cause = subnet = None             # « moved » said the pair still covered a subnet that is no '
            'more\n',
            '        if cause == "deleted":                # the subnet noted gone (a 404): as an entry that notes none '
            '(RSM3)\n            cause = subnet = None\n'),
     ('            cause = None\n',
      '        if cause == "deleted":\n            cause = None\n')),
]
_PROBE = f"{_HOME}test_a_shared_nsg_taken_off_the_perimeters_subnet_alone_is_said"
_SHARED = f"{_REG}test_a_shared_nsg_taken_off_the_perimeters_subnet_alone_is_said_by_the_pass"
_ALONE = f"{_GONE}test_a_perimeter_alone_on_an_nsg_taken_off_is_said_gone_never_bypassed_nor_another_subnet"
_MOVED = f"{_HOME}test_the_vm_that_left_its_subnet_is_a_case_of_its_own"
TESTS = {
    "M8569": f"{_PROBE} {_SHARED}",
    "M8570": f"{_PROBE} {_ALONE}",
    "M8571": f"{_HOME}test_the_entry_notes_the_subnet_it_protects_and_an_earlier_one_keeps_rsm3s_criterion {_ALONE}",
    "M8572": f"{_HOME}test_a_perimeter_over_a_vm_block_notes_its_subnet_too",
    "M8573": (f"{_REG}test_a_deleted_vm_is_said_once_nothing_written_and_its_card_closes_at_the_lift "
              f"{_GONE}test_an_isolated_vm_deleted_has_its_own_card_closed_at_the_release"),
    "M8574": f"{_PROBE} {_ALONE}",
    "M8575": f"{_GONE}test_an_unreadable_attachment_is_never_read_gone_nor_held",
    "M8576": f"{_HOME}test_the_subnet_it_protects_unread_is_never_read_off_nor_held",
    "M8577": _MOVED,
    "M8578": _MOVED,
    "M8579": f"{_PROBE} {_ALONE}",
    "M8580": (f"{_HOME}test_a_perimeter_laid_while_another_nic_is_unread_still_notes_the_primarys_subnet "
              f"{_HOME}test_a_perimeter_laid_while_another_nics_subnet_is_unread_still_notes_its_own"),
    "M8597": f"{_HOME}test_a_subnet_noted_then_deleted_falls_back_on_the_nics",
    "M8598": f"{_HOME}test_a_put_back_keeps_the_subnet_the_entry_notes",
    "M8599": f"{_HOME}test_a_write_that_cannot_read_the_subnet_never_erases_the_one_noted",
    "M8600": f"{_HOME}test_a_subnet_noted_then_deleted_falls_back_on_the_nics",
    "M8593": f"{_HOME}test_a_subnet_noted_then_deleted_never_says_the_vm_moved",
}
