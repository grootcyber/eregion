"""ISO30 (#1741, R-C06): the older names of a VM's OTHER NIC — before SEC-H, before L24 —, on an NSG the release or
`reset --from-azure` reads for one NIC and that no longer governs the other one, said at the gesture (the result's
`older_left`, once in the log), the verdict unchanged — never taken off; a name under the NIC's 128-bit mark still
taken (INV1/INV2), never said; a rule a view of the gesture took off or judged never said (review r1); a release
with nothing else to lift says it through its verification. M465–M469 and M480, measured by
tests/unit/test_older_names_mates.py. Review r1: the first M468 (a name under the mark said too) is equivalent — a
name under the mark is judged wherever it is read (the release's `own`, None in `found`; the reset's `seen`; the
verification's `still`, then not verified, nothing said); its number went to that None-marking. The first M469 (said
from an NSG still governing the other NIC) is not (review r2): back as M480, its number kept by the verification."""
REL = "glorfindel/providers/azure/release.py"
SWP = "glorfindel/providers/azure/sweep.py"
VER = "glorfindel/providers/azure/verify.py"
OLD = "glorfindel/providers/azure/older_names.py"
_T = "tests/unit/test_older_names_mates.py"

MUTANTS = [
    ("M465", "the release no longer says another NIC's older name on an NSG that no longer governs it: the rule "
             "stays there unsaid, `released` (R-C06, ISO30)", OLD,
     "    mates_left(pairs, t, found, stuck)\n",
     "    pass\n"),
    ("M466", "`reset --from-azure` no longer says another NIC's older name on an NSG that no longer governs it: "
             "the rule stays there unsaid, `swept` (R-C06, ISO30)", SWP,
     "            mates_left(self._mates_iso_rules(vm_name, t, t, targets, rules, covered), t, found)\n",
     "            pass\n"),
    ("M467", "another NIC's older name taken off by the reset on its name alone instead of said: a rule not proven "
             "the VM's removed (« Rien n'est retiré », R-C06, ISO30)", SWP,
     "            mates_left(self._mates_iso_rules(vm_name, t, t, targets, rules, covered), t, found)\n",
     "            to_delete += [(t[\"nsg_rg\"], t[\"nsg_name\"], _rule_name(r)) for r, _ in "
     "self._mates_iso_rules(vm_name, t, t, targets, rules, covered)]\n"),
    ("M468", "the release no longer marks the rules its views take off or judge: a pair one NIC's own pass took off "
             "said « left in place » from another NIC's reading, with the command that would delete it (review r1, "
             "R-C06, ISO30)", OLD,
     "    found.update(dict.fromkeys((t[\"nsg_rg\"].lower(), t[\"nsg_name\"].lower(), _rule_name(r).lower()) "
     "for r in judged))\n",
     "    pass\n"),
    ("M469", "the verification of the release no longer says another NIC's older name: a release that finds "
             "nothing else to lift stops at « No active isolation », the rule unsaid (review r1, R-C06, ISO30)", VER,
     "            mates_left(self._mates_iso_rules(vm_name, t, t0, targets, rules, covered), t, found)\n",
     "            pass\n"),
    ("M480", "another NIC's older name said from an NSG that still governs that NIC: a name before L24 aimed "
             "elsewhere said « on an NSG that no longer governs it » — false — by the release, its verification "
             "and the reset (review r2, R-C06, ISO30)", REL,
     "            if here in {(v[\"nsg_rg\"].lower(), v[\"nsg_name\"].lower()) for v in self._nic_nsg_views(m)}:\n",
     "            if older_covered is None and here in {(v[\"nsg_rg\"].lower(), v[\"nsg_name\"].lower()) "
     "for v in self._nic_nsg_views(m)}:\n"),
]
TESTS = {m[0]: _T for m in MUTANTS}
