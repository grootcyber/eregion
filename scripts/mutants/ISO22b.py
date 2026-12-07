"""ISO22b (#1832, R-C07): the release of a deleted VM whose state is lost takes off the rules its mark proves for
its NICs — the NIC read first, then the guard of turned rules, then the delete —, stays `released`, and says
under `left` only what could not go; a state of its that cannot be read takes nothing off. M2560–M2564, M3829,
measured by tests/unit/test_gone_rules_taken_off.py (M2564 also by the frozen sequence of I7S)."""
LFT = "glorfindel/providers/azure/gone_left.py"
REL = "glorfindel/providers/azure/release.py"
_T = "tests/unit/test_gone_rules_taken_off.py"

MUTANTS = [
    ("M2560", "a deleted VM's rule said taken off, never deleted: the pair stays on the shared NSG, aimed at the "
              "address Azure hands to the next VM (R-C07, ISO22b)", LFT,
     "        err = conn._delete_rule(*where.split(\"/\", 2))\n",
     "        err = None\n"),
    ("M2561", "the guard of turned rules skipped: a rule of ours turned into an allow for the VM now at the "
              "address taken off, that VM cut from what it let in (I4B, ISO22b)", LFT,
     "        if held := guard(nsg, r):            # ISO26's guard",
     "        if held := \"\":                     # ISO26's guard"),
    ("M2562", "the NIC no longer read first: one Azure kept, given since to another VM of the same name, loses "
              "the isolation its names share (I7S, ISO22b)", LFT,
     "        if nic_why[cid]:\n",
     "        if False:\n"),
    ("M2563", "Azure's refusal of a delete unsaid: the rule said taken off, still there (ISO22b)", LFT,
     "        if err:                              # Azure refused",
     "        if False:                            # Azure refused"),
    ("M2564", "a state of the VM's that cannot be read, its rules taken off all the same: on a guess, before "
              "its repair (I7S, ISO22b)", REL,
     "take=not self._gone_vm_unknown(resource_id or vm_name, vm_name)))\n",
     "take=True))\n"),
    ("M3829", "the gesture said twice: a NIC on a VM of the same name, whose reason already gives the command, "
              "followed by it again (ISO22b, review r1)", LFT,
     "    if \"(az network nsg rule delete)\" in why:\n",
     "    if False:\n"),
]
TESTS = {m[0]: _T for m in MUTANTS}
TESTS["M2564"] = f"{_T} tests/unit/test_invariant_regressions.py -k deleted_vms_rules_go"
