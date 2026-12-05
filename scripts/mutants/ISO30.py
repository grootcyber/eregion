"""ISO30 (#1741, R-C06): the older names of a VM's OTHER NIC — before SEC-H, before L24 —, on an NSG the release or
`reset --from-azure` reads for one NIC and that no longer governs the other one, said at the gesture (the result's
`older_left`, once in the log), the verdict unchanged — never taken off; a name under the NIC's 128-bit mark still
taken (INV1/INV2), never said; an NSG still governing the other NIC left to that NIC's own pass. M465–M469,
measured by tests/unit/test_older_names_mates.py."""
REL = "glorfindel/providers/azure/release.py"
SWP = "glorfindel/providers/azure/sweep.py"
_T = "tests/unit/test_older_names_mates.py"

MUTANTS = [
    ("M465", "the release no longer says another NIC's older name on an NSG that no longer governs it: the rule "
             "stays there unsaid, `released` (R-C06, ISO30)", REL,
     "                    mates_left(self._mates_iso_rules(vm_name, t, t0, targets, rules, covered), t, found, stuck)\n",
     "                    pass\n"),
    ("M466", "`reset --from-azure` no longer says another NIC's older name on an NSG that no longer governs it: "
             "the rule stays there unsaid, `swept` (R-C06, ISO30)", SWP,
     "            mates_left(self._mates_iso_rules(vm_name, t, t, targets, rules, covered), t, found)\n",
     "            pass\n"),
    ("M467", "another NIC's older name taken off by the reset on its name alone instead of said: a rule not proven "
             "the VM's removed (« Rien n'est retiré », R-C06, ISO30)", SWP,
     "            mates_left(self._mates_iso_rules(vm_name, t, t, targets, rules, covered), t, found)\n",
     "            to_delete += [(t[\"nsg_rg\"], t[\"nsg_name\"], _rule_name(r)) for r, _ in "
     "self._mates_iso_rules(vm_name, t, t, targets, rules, covered)]\n"),
    ("M468", "another NIC's name under its 128-bit mark said « left in place » as well as taken off: the release "
             "says a rule it just removed (INV1, R-C06, ISO30)", REL,
     "                out += [(r, m) for r in rules if _rule_name(r).lower() in older]\n",
     "                out += [(r, m) for r in rules if _rule_name(r).lower() in older | hashed]\n"),
    ("M469", "another NIC's older name said from an NSG that still governs that NIC: said twice, once by its own "
             "pass (`failed`) and once from the other NIC's reading (R-C06, ISO30)", REL,
     "            if here in {(v[\"nsg_rg\"].lower(), v[\"nsg_name\"].lower()) for v in self._nic_nsg_views(m)}:\n",
     "            if older_covered is None and here in {(v[\"nsg_rg\"].lower(), v[\"nsg_name\"].lower()) "
     "for v in self._nic_nsg_views(m)}:\n"),
]
TESTS = {m[0]: _T for m in MUTANTS}
