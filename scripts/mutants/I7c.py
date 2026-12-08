"""I7c (#1293): the teardown's operator takes off by hand, after a release, the VM's own rule of isolation
someone turned into an allow that the release rightly keeps, said, because it opens another VM's NIC now.
The 0.6.14 release gate (seed 611984655 at 2 000, PR #1292) and the night of 28/11 on `main` a6dcb314 found
the same sequence: web of rg-app2's turned rule on nsg-tier aims at 10.0.0.5, the address of web of rg-app1's
NIC — in the quarantine at the teardown's first step, out of nsg-tier, so the operator's step before the
releases saw nothing to do; web of rg-app1's release brought it back under the turned rule, and web of
rg-app2's release kept the rule, « gardée », for ever. The oracle, not the product (turned._opens_another,
« ce qui est gardé est dit », 91dae76f). M8316 drops the step (as on `main`); M8317 widens it to any turned
rule of the VM, one that opens no other VM's NIC included (the exemption too wide); M8318 is the product
that takes the turned rule off at the lift, cutting the other VM off; M8319 drops the check that the kept
rule is said. M8316 and M8318 measured by the frozen sequence (tests/unit/test_invariant_regressions.py);
M8317 and M8319 by the same sequence with the product made to lie in the test alone (its guard keeping a
rule that opens nothing of another VM's, or its answer without « gardée »)."""
_TI = "tests/unit/test_invariants.py"
_REG = "tests/unit/test_invariant_regressions.py::"
_SEQ = _REG + "test_the_sequence_of_seed_611984655_a_turned_isolation_rule_another_vm_s_since_an_earlier_release"
_WIDE = _REG + "test_the_sequence_of_seed_611984655_a_turned_rule_kept_that_opens_no_other_vm_fails_on_i7"
_UNSAID = _REG + "test_the_sequence_of_seed_611984655_a_release_that_keeps_its_turned_rule_unsaid_fails_on_i3"
_STEP = "            out = self._turned_aimed_taken_off(vm, out)     # its turned rule, now another VM's (I7c)\n"
_AIMED = "            aimed = sorted((k, n) for k, n in self._turned_aimed_elsewhere()\n"
_SAID = "                assert any(re.search(word(n) + \".*\" + _KEPT, s) for s in texts), (\n"
_GUARD = "            return _opens_another(nsg, rule, {own, *mates}, holders, nic_nsg, nic_subnets)\n"

MUTANTS = [
    ("M8316", "the teardown's operator never takes off, after a release, the VM's turned rule an earlier release "
              "brought another VM's NIC back under: kept, said, for ever — I7 (I7c, #1293)",
     _TI, _STEP, "            pass\n"),
    ("M8317", "the exemption too wide: any turned rule of the VM still as someone left it taken off by hand, one "
              "that opens no other VM's NIC included — a release that keeps it without a reason goes unseen (I7c)",
     _TI, _AIMED, "            aimed = sorted((k, n) for (k, n), (b, a) in self.tampered.items()\n"
                  "                           if b is not None and self.fake.nsgs.get(k, {}).get(\"rules\", {}).get(n) == a\n"),
    ("M8318", "the lift takes off our rule someone turned into an allow, though it opens another VM's NIC now: "
              "that VM loses the flows it lets through — I4 (I7c)",
     "glorfindel/providers/azure/turned.py", _GUARD, "            return \"\"\n"),
    ("M8319", "the kept turned rule never checked said: a release that keeps it without « gardée » is let "
              "through by the teardown's operator — I3 silent (I7c)",
     _TI, _SAID, _SAID.replace("assert any(", "assert True or any(")),
]
# I11 (the night of 27/11, seed 264378056): an unblock that leaves an older version's rule, said (SEC-H),
# keeps the entry of a perimeter block with no placement left, held; the oracle read « held » on the
# entries with placements alone.
# I11b (#1818): the night's fault, a 429 after the earlier version's third write, no longer leaves its rule
# unrecorded since PRB2 (#1805: a deny that raised is read, landed, counted) — the unblock took it off, and
# M8320 survived the 0.8.1 gate. The sequence now stops the earlier version after that write (`after-crash`,
# what PRB2 cannot count, as a real earlier version never read back), checks its end state, and catches it.
_HELD = ("        held = any(e.get(\"partial\") or e.get(\"unblock_failed\") or e.get(\"unblocking_at\") "
         "for e in every)\n")
MUTANTS += [
    ("M8320", "the state's « held » read on the entries with placements alone: an unblock that leaves an older "
              "version's rule, said, its perimeter entry kept partial, is « not Azure's » — I11 (I7c)",
     _TI, _HELD, _HELD.replace("for e in every)", "for e in entries)")),
]
_I11 = _REG + "test_the_sequence_of_seed_264378056_an_unblock_that_leaves_an_older_rule_said_is_a_state_held"
TESTS = {
    "M8320": _I11,
    "M8316": _SEQ,
    "M8317": _WIDE,
    "M8318": _SEQ,
    "M8319": _UNSAID,
}
