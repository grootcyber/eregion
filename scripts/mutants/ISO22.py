"""ISO22 (#1725, R-C15, R-C07): the release says what it keeps — the deny on every address kept for a turned
rule says it cuts the address on which ports and which VM holds it now (or that it could not be read); the
release of a deleted VM with no state names the rules left for its NICs, proven by their mark (since ISO22b,
takes them off: scripts/mutants/ISO22b.py). M412–M416, measured by tests/unit/test_lift_says_kept.py."""
TRN = "glorfindel/providers/azure/turned.py"
CUT = "glorfindel/providers/azure/kept_cut.py"
REL = "glorfindel/providers/azure/release.py"
LFT = "glorfindel/providers/azure/gone_left.py"
_L = "tests/unit/test_lift_says_kept.py"

MUTANTS = [
    ("M412", "the deny on every address kept for a turned rule no longer says what it cuts: the VM holding "
             "that address cut off on every port, unsaid (R-C15, ISO22)", TRN,
     "            return _turned_text(t) + cut_said(rule, t[2], holders.get(t[2], \"\"), vms) if t else \"\"\n",
     "            return _turned_text(t) if t else \"\"\n"),
    ("M413", "a kept deny narrowed to some ports said to cut every port (R-C15, ISO22)", CUT,
     "    if not ports or any(p.strip().lower() in _ANY for p in ports):\n",
     "    if True:\n"),
    ("M414", "the VM holding the address given though the NIC listing named none: a VM guessed from the "
             "NIC's id (R-C15, ISO22)", CUT,
     "    holder = _holder(nic_id, vms.get((nic_id or \"\").rstrip(\"/\").lower(), \"\"))\n",
     "    holder = _holder(nic_id, vms.get((nic_id or \"\").rstrip(\"/\").lower()) or (nic_id or \"\").replace("
     "\"networkinterfaces\", \"virtualmachines\"))\n"),
    ("M415", "the release of a deleted VM with no state no longer looks for the rules left for its NICs: "
             "`released`, the rules kept, silent (R-C07, ISO22; anchored again by ISO22b)", REL,
     "                    told.update(gone_left(self, resource_id, vm_name, list(known_nics),    # or said, a state unread\n"
     "                                          take=not self._gone_vm_unknown(resource_id or vm_name, vm_name)))\n",
     "                    told.update({})\n"),
    ("M416", "a rule said the deleted VM's on its name alone, its mark unproven: a homonym's (another group, "
             "`web-2`) said left for it (R-C07, ISO22)", LFT,
     "        if short and _nic_mark(cid) == mark:\n",
     "        if short:\n"),
]
TESTS = {m[0]: _L for m in MUTANTS}
