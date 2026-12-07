"""INV6b (#1828; docs/design/levee-probation.md §7.3; Jonathan's decision of 07/12, Q12, A « say true »): the
probation's ports rule said `displaced` — a card of the VM changed its address, the rule stayed where it was
(LEV4 r2), never moved. Its line never says « closed » once displaced (glorfindel/probation.py); a suspended
probation is read too, never written (glorfindel/reassert_probation.py); the card names the old address and the
VM that holds it now (glorfindel/probation_displaced.py). M2540–M2543.
Measured on the fake Azure (tests/unit/test_probation_displaced.py) and on INV6's sequence
(tests/unit/test_invariant_regressions.py).
"""
PROB = "glorfindel/probation.py"
REAS = "glorfindel/reassert_probation.py"
DISP = "glorfindel/probation_displaced.py"
_D = "tests/unit/test_probation_displaced.py"
_P = "tests/unit/test_probation_ports.py"
_R = "tests/unit/test_invariant_regressions.py"
_INV6B = "test_inv6b_the_card_of_a_probation_whose_nic_moved_names_the_old_address_and_the_vm_that_takes_it"

MUTANTS = [
    ("M2540", "the probation's line reads the rule placed alone: said displaced, it still says « admin ports closed "
              "from the Internet » on the console's lift card, `glorfindel list`, the bot and `glorfindel probation "
              "status` (INV6b, fact 1)", PROB,
     '        if rule.get("displaced_at"):\n',
     '        if rule.get("displaced_at_never"):\n'),
    ("M2541", "the reassertion reads the active probations alone: a suspended one's rule displaced is never said "
              "before its next lift (INV6b, fact 2)", REAS,
     '_STATUSES = ("active", "suspended")\n',
     '_STATUSES = ("active",)\n'),
    ("M2542", "the VM that took the rule's old address is never named: the card and the line say nobody holds it "
              "(INV6b, fact 3)", DISP,
     '"vm": _last(_holder(owners[ip]))} for ip in old\n',
     '"vm": _last(_holder(owners[ip]))} for ip in []\n'),
    ("M2543", "a suspended probation's rule gone is put back by the reassertion, the VM in quarantine: a write on "
              "the cloud the lift owes, and the one put-back spent (INV6b, fact 2: read only)", REAS,
     '    if held:\n        return                     # the quarantine covers the VM',
     '    if held and False:\n        return                     # the quarantine covers the VM'),
]

TESTS = {
    "M2540": f"{_D}::test_a_card_moved_is_never_said_closed_on_any_surface "
             f"{_D}::test_a_rule_displaced_for_another_reason_is_not_said_closed_either {_R}::{_INV6B}",
    "M2541": f"{_D}::test_a_suspended_probation_whose_card_moved_is_said_never_written",
    "M2542": f"{_D}::test_the_vm_that_takes_the_old_address_is_named_on_a_card_once {_R}::{_INV6B}",
    "M2543": f"{_D}::test_a_suspended_probation_whose_rule_is_gone_is_never_put_back_nor_said "
             f"{_P}::test_a_dry_run_reads_nothing_and_a_suspended_probations_rule_gone_is_never_put_back",
}
