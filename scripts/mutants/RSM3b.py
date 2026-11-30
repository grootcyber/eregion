"""RSM3b (#1329): the subnet a perimeter block protects, noted when it is laid (`perimeter_subnet`), and its pair
judged against it; the VM deleted judged by the invariant machine (docs/design/reaffirmation.md §2.3, E7, E8).
Each mutant puts back a way it could go wrong: M8569 judges a merged entry's pair by RSM3's criterion alone (one
NSG on two subnets of the VM, taken off one: the check `True`, the pass silent, the first subnet's VMs reached —
the review of RSM3, 25/11); M8570 the same for a perimeter block alone; M8571 and M8572 never note the subnet,
on a new entry and on one merged over the VM's block; M8573 leaves the card of a VM deleted pending once it is
lifted; M8574 says « replaced » of an NSG taken off; M8575 reads the subnet of a NIC on it unread as carrying no
NSG (gone on a guess, A0); M8576 reads the subnet's own read that fails as carrying the pair's NSG (the VM
« moved » on a guess); M8577 and M8578 never say the VM moved, a merged entry and a block alone; M8579 has the
card say the three causes it may be of a pair whose cause is known; M8580 notes no subnet when another NIC's
subnet is unread at the write. Measured by tests/unit/test_perimeter_home.py, tests/unit/test_reassert_gone.py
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
     _ST, "            prev.update(nsg=nsg, nsg_scope=nsg_scope, rule=rule, scoped=False, perimeter_subnet=subnet)\n",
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
     _PER, '            except Exception:\n                return "unread"\n',
     "            except Exception:\n                return None\n"),
    ("M8577", "a merged entry's VM that left the subnet its pair protects never said moved (RSM3b)",
     _PER, '                **({"perimeter_cause": cause or "moved"} if subnet else {})}\n',
     '                **({"perimeter_cause": cause} if subnet else {})}\n'),
    ("M8578", "a perimeter block alone whose VM left its subnet never said moved (RSM3b)",
     _PER, '        cause = cause or ("moved" if subnet else None)\n', ""),
    ("M8579", "the card says the three causes it may be of a pair whose cause is known (RSM3b)",
     _G, '    reason = _off_reason(vm, ip, str(off), target, bool(b.get("placements")), v.get("perimeter_cause"),\n',
     '    reason = _off_reason(vm, ip, str(off), target, bool(b.get("placements")), None,\n'),
    ("M8580", "no subnet noted when another NIC's subnet is unread at the write: the NICs read before the raise "
              "dropped (RSM3b)",
     _PER,
     ("        if seen is not None:\n"
      "            seen.extend(targets)              # before a raise too: the block notes its subnet from them "
      "(RSM3b)\n"
      "        if unread := [t[\"nic_short\"] for t in targets if t.get(\"subnet_unreadable\")]:\n"
      "            raise RuntimeError(f\"subnet of {', '.join(unread)} unreadable\")\n"),
     ("        if unread := [t[\"nic_short\"] for t in targets if t.get(\"subnet_unreadable\")]:\n"
      "            raise RuntimeError(f\"subnet of {', '.join(unread)} unreadable\")\n"
      "        if seen is not None:\n"
      "            seen.extend(targets)\n")),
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
    "M8580": f"{_HOME}test_a_perimeter_laid_while_another_nics_subnet_is_unread_still_notes_its_own",
}
