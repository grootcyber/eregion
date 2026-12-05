"""Lot IDS1 (#1661; docs/operations.md, « L'exécuteur d'identité sur Imladris »; docs/design/reponse-identite.md,
§9.7) — the start of identity on Imladris judged by what the executor says, not by a fixed delay: a ✓ said of a
container still running that never said it started (an executor that exits after its two probes of the token
point, later than the old six seconds, or one that hangs); a wait without its bound; a container's exit never
seen; a bound that no longer covers the two probes (2 × token_point.TIMEOUT_S); then (review r1) a bound
that no longer covers the contract's reads in Graph (identity_contract.READ_BUDGET_S), and the two looks read the
other way (its state, then its logs: a line read from a container that exited in between, told running).

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids → the
test that catches it); paths as strings. Ranges M9973–M9976, M9987–M9988.
"""
IDENTITY_HOST = "infra/glorfindel-host/identity_host.sh"

# ── The tests that catch them (TOGETHER: test_identity_host.py) ──
_T = "tests/unit/test_identity_host.py"

MUTANTS = [
    ("M9973", "make imladris-identity-start says ✓ of a container that runs without having said it started — an "
     "executor that exits after its probes, or hangs before its contract, told running (IDS1)", IDENTITY_HOST,
     '    [[ $\'\\n\'"$logs" != *$\'\\n\'"$STARTED"* ]] || break\n',
     "    break\n"),
    ("M9974", "make imladris-identity-start waits for identity's start line without a bound — a silent executor "
     "holds the gesture, and the redeployment, forever (IDS1)", IDENTITY_HOST,
     '    if [ "$looks" -ge "$START_WAIT" ]; then\n',
     "    if false; then\n"),
    ("M9975", "make imladris-identity-start never sees identity's container exit — a refusal of its entry guard "
     "waits out the bound and is told silence, or a start line said before it exited is told running (IDS1)",
     IDENTITY_HOST,
     "    status=$(docker inspect -f '{{.State.Status}}' \"$cid\" 2>/dev/null) || status=\"\"\n",
     "    status=running\n"),
    ("M9976", "the wait for identity's start line back to the old six seconds — shorter than its two probes of the "
     "token point and its contract: an executor slow to start refused, or (with a fixed delay) told running "
     "(IDS1)", IDENTITY_HOST,
     "START_WAIT=86\n",
     "START_WAIT=6\n"),
    ("M9987", "the wait for identity's start line back to twenty seconds — its two probes of the token point, not "
     "the contract's reads in Graph (READ_BUDGET_S = 60 s): an executor slow to read its contract refused, and "
     "removed, though it would have armed (IDS1 r1)", IDENTITY_HOST,
     "START_WAIT=86\n",
     "START_WAIT=20\n"),
    ("M9988", "identity's state read before its logs — a look that reads running, then the start line its "
     "container wrote just before it exited, says ✓ of a container gone (IDS1 r1)", IDENTITY_HOST,
     '    logs=$(docker logs "$cid" 2>/dev/null) || logs=""\n'
     "    status=$(docker inspect -f '{{.State.Status}}' \"$cid\" 2>/dev/null) || status=\"\"\n",
     "    status=$(docker inspect -f '{{.State.Status}}' \"$cid\" 2>/dev/null) || status=\"\"\n"
     '    logs=$(docker logs "$cid" 2>/dev/null) || logs=""\n'),
]

TESTS = {
    "M9973": f"{_T}::test_a_container_that_never_says_it_started_is_refused_within_the_bound",
    "M9974": f"{_T}::test_a_container_that_never_says_it_started_is_refused_within_the_bound",
    "M9975": f"{_T}::test_an_executor_that_exits_after_its_probes_gets_no_tick",
    "M9976": f"{_T}::test_the_wait_covers_the_two_probes_of_the_token_point",
    "M9987": f"{_T}::test_the_wait_covers_the_two_probes_of_the_token_point",
    "M9988": f"{_T}::test_the_logs_are_read_before_the_state",
}
