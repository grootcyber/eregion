"""FLK7 (#1345): the measured watchdog of CI13 steadied under load, its proof as it was. The probe runs
at the priority of the test that starts it, and a run whose watchdog spoke before the machine's first
sequence — its minutes since the run began past before Hypothesis's engine started one — is asked again
later, a few times at most (tests/unit/test_invariant_watchdog.py, `_cut_while_a_sequence_runs`).
M8667: what asks it again must never swallow a watchdog that counts no sequence."""
WATCHDOG = "tests/unit/invariant_watchdog.py"
_T = "tests/unit/test_invariant_watchdog.py::"

MUTANTS = [
    ("M8667", "the machines' sequences never counted: the watchdog's words always said before any sequence, "
              "and a measured run asked again until its last (FLK7)",
     WATCHDOG,
     "        RuleBasedStateMachine.__init__ = counted\n",
     "        pass\n"),
]

TESTS = {
    "M8667": f"{_T}test_measured_a_step_cut_by_its_bound_has_said_its_seed_and_the_sequence_that_runs",
}
