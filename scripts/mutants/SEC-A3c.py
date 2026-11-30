"""SEC-A3c (#1399, Partie de #632): the wait for a proof (docs/design/corroboration.md, §3.6, §7). Each mutant takes
a piece back: the wait without its bound — a proof arriving after `wait_s` still makes Glorfindel act alone
(M4535); the second signal keyed as the first, deduplicated by its decision (SEC-A2) — the proof arrived in time
never acts (M4536). M4535 and M4536 (reserved by the design), measured by tests/unit/test_corroboration_wait.py."""
WAIT = "glorfindel/corroboration_wait.py"
QUEUE = "glorfindel/decision_queue.py"
_T = "tests/unit/test_corroboration_wait.py::"

MUTANTS = [
    ("M4535", "the wait for a proof without its bound: a proof after wait_s acts alone (SEC-A3c)", WAIT,
     "    until = now + timedelta(seconds=wait_s(v.get(\"source\"), cfg))\n",
     "    until = now + timedelta(days=36500)\n"),
    ("M4536", "the second signal keyed as the first: deduplicated by its decision (SEC-A3c)", QUEUE,
     "        return self._key_of(data) + (second,) if second else self._key_of(data)\n",
     "        return self._key_of(data)\n"),
]
TESTS = {
    "M4535": f"{_T}test_a_proof_after_its_wait_is_a_card_that_says_no_proof_before_and_no_action",
    "M4536": f"{_T}test_the_second_signal_is_never_deduplicated_by_the_first_decision_and_waits_in_the_low_class",
}
