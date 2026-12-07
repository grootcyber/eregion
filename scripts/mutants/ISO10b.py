"""ISO10b (R-A10, #1829; the maintainer's decision of 07/12, Q14 B): the signal's address, a declared forensic
source, withdrawn from the forensic access of its isolation only — a deny before the quarantine's allow, aimed at
the VM's own addresses —, its sessions no longer spared by the drain, kept by a re-isolation, given back by the
release. M2545–M2549, measured by tests/unit/test_forensic_withheld.py and test_forensic_signal_source.py; M3834
and M3835 (the first review's findings 3 and 2: a partial isolation names the withdrawal asked, the verification
of a block reads the quarantine's withheld deny)."""
FW = "glorfindel/providers/azure/forensic_withhold.py"
_WITHHELD = "tests/unit/test_forensic_withheld.py"

MUTANTS = [
    ("M2545", "the drain spares the withheld address again: the sessions of the incident's own forensic host "
              "survive the isolation (ISO10b)", FW,
     "( {local} ){out} ) )\"",
     "( {local} ) ) )\""),
    ("M2546", "the withheld deny written after the forensic allow: Azure meets the allow first, the address "
              "still let in while the isolation says it withdrawn (ISO10b)", FW,
     "range(QUARANTINE_FORENSIC_PRIORITY - 1, QUARANTINE_FORENSIC_PRIORITY - 21, -1)",
     "range(QUARANTINE_FORENSIC_PRIORITY + 1, QUARANTINE_FORENSIC_PRIORITY + 21)"),
    ("M2547", "the release never takes the withheld deny off: the address stays out of the quarantine's "
              "forensic access, its rule left behind (ISO10b)", "glorfindel/providers/azure/release.py",
     "failed += [] if failed else self.put_back_withheld(state)",
     "failed += []"),
    ("M2548", "a re-isolation forgets the withdrawal (the reassertion's put-back, an isolation asked again): its "
              "state no longer names it, the drain spares the address again (ISO10b)",
     "glorfindel/providers/azure/isolation.py",
     "self._withhold_forensic(placements, carried(prior, withheld))",
     "self._withhold_forensic(placements, carried(None, withheld))"),
    ("M2549", "the cycle isolates without withdrawing the signal's forensic source: the address still let in, "
              "its sessions spared (ISO10b)", "glorfindel/agent.py",
     "forensic_source.withheld_of(state[\"signal\"]))",
     "forensic_source.withheld_of({}))"),
    ("M3834", "a partial isolation forgets the address it was asked to withdraw: the next whole isolation (the "
              "partial card's gesture) never writes its deny, the incident's forensic host still let in, unsaid "
              "(ISO10b, r1)", FW,
     "(addresses := carried(state, asked))",
     "(addresses := carried(state, ()))"),
    ("M3835", "the verification of a block reads the quarantine « open » for the forensic source the VM's isolation "
              "withholds: the block's rules, off the NIC, read lost while its deny cuts the address (ISO10b, r1)",
     "glorfindel/providers/azure/quarantine.py",
     "return \"blocks\" if self._withheld_cuts(q, ip, cache, t, resource_id) else \"open\"",
     "return \"open\""),
    ("M3836", "the verification of a block reads « blocks » on a withheld deny narrowed by hand to one source port: "
              "the forensic allow lets the address in from every other source port, the NIC counted proven "
              "(ISO10b, r2)", FW,
     "str(f[\"source_port_range\"] or \"\") == \"*\" and not f[\"source_port_ranges\"]",
     "True"),
]
TESTS = {"M2545": f"{_WITHHELD} -k drain", "M2546": f"{_WITHHELD} -k this_vm_only",
         "M2547": f"{_WITHHELD} -k release", "M2548": f"{_WITHHELD} -k reisolation",
         "M2549": "tests/unit/test_forensic_signal_source.py -k drain_spares_it_no_longer",
         "M3834": f"{_WITHHELD} -k partial_isolation", "M3835": f"{_WITHHELD} -k address_withheld",
         "M3836": f"{_WITHHELD} -k weakened_by_hand"}
