"""IR1cd (#1505; docs/design/reponse-identite.md §3.2, §3.3, §9.5, §9.14): the identity executor's queue and the
watch's proposal. The switch (Q9.5): M9154 has the verification take a request with the switch off, M9155 the
console deposit one. The watch's proposal: M9156 proposes a human's step, M9165 proposes on a card of a tenant
no executor acts in. The bot (decision Q5 of 05/11): M9157 lets it ask every verb, M9158 drops the check of
what a service may ask. The request: M9159 takes one that lives past its fifteen minutes, M9160 takes one
replayed. Its card: M9161 takes a proposal another key signed, M9162 one the request does not name, M9163 a
verb the card does not propose, M9164 another target. Measured by tests/unit/test_identity_queue.py and
tests/unit/test_identity_queue_watch.py."""
_T = "tests/unit/test_identity_queue.py"
_W = "tests/unit/test_identity_queue_watch.py"
_Q = "eregion_core/identity_queue.py"

MUTANTS = [
    ("M9154", "the switch off, the identity queue still takes a request (IR1cd, Q9.5)",
     _Q,
     '    if not enabled(environ):\n        raise Refused("queue_off")\n',
     '    if False:\n        raise Refused("queue_off")\n'),
    ("M9155", "the switch off, the console still deposits an identity request (IR1cd, Q9.5)",
     _Q,
     '    if not enabled(environ):\n        return {"error": REFUSALS["queue_off"]}\n',
     '    if False:\n        return {"error": REFUSALS["queue_off"]}\n'),
    ("M9156", "the watch proposes a human's step to the executor: the credential's removal (IR1cd)",
     _Q,
     '    if item.get("by") != "executor" or item.get("verb") not in VERBS',
     '    if item.get("verb") not in VERBS'),
    ("M9157", "the bot may ask every identity verb (IR1cd, decision Q5 of 05/11)",
     _Q,
     'SERVICE_VERBS = {"console": frozenset(VERBS), "bot": frozenset()}\n',
     'SERVICE_VERBS = {"console": frozenset(VERBS), "bot": frozenset(VERBS)}\n'),
    ("M9158", "the verification forgets what a service may ask: the bot's request is taken (IR1cd)",
     _Q,
     '    if verb not in SERVICE_VERBS.get(service, frozenset()):\n',
     '    if False:\n'),
    ("M9159", "an identity request that lives past its fifteen minutes is taken (IR1cd)",
     _Q,
     '    if expires - issued > timedelta(seconds=MAX_LIFETIME_S):\n',
     '    if False:\n'),
    ("M9160", "an identity request replayed is taken again (IR1cd)",
     _Q,
     '    if not fresh:\n        raise Refused("replayed")\n',
     '    if False:\n        raise Refused("replayed")\n'),
    ("M9161", "a proposal another key signed binds an identity request to its card (IR1cd)",
     _Q,
     '    why = aq.watch_refusal(proposal, "proposal", watch_public)\n',
     '    why = ""\n'),
    ("M9162", "an identity request binds to any proposal of its card, not the one it names (IR1cd)",
     _Q,
     'if isinstance(p, dict) and aq.digest(p) == request.proposal), None)',
     'if isinstance(p, dict)), None)'),
    ("M9163", "an identity request asks a verb its card does not propose (IR1cd)",
     _Q,
     '    if request.verb not in (proposal["verb"], UNDO.get(proposal["verb"])):\n',
     '    if False:\n'),
    ("M9164", "an identity request aims at another target than its proposal (IR1cd)",
     _Q,
     '    if request.target != target.get("id") or request.tenant != proposal["tenant"]:\n',
     '    if request.tenant != proposal["tenant"]:\n'),
    ("M9165", "the watch proposes on a card of the real tenant, where no executor acts (IR1cd, §9.11)",
     _Q,
     '    if plan.get("tenant") not in EXECUTOR_TENANTS:\n        return None\n',
     '    if False:\n        return None\n'),
]
TESTS = {
    "M9154": f"{_T}::test_the_switch_off_takes_no_request_however_well_signed",
    "M9155": f"{_T}::test_the_switch_off_deposits_nothing",
    "M9156": f"{_T}::test_a_human_step_of_the_plan_is_never_proposed "
             f"{_W}::test_the_credentials_removal_a_humans_step_is_never_proposed",
    "M9157": f"{_T}::test_the_bot_may_ask_no_identity_verb {_T}::test_the_bot_deposits_no_identity_request",
    "M9158": f"{_T}::test_the_bot_may_ask_no_identity_verb",
    "M9159": f"{_T}::test_the_time_of_a_request",
    "M9160": f"{_T}::test_a_request_is_taken_once "
             f"{_T}::test_its_nonce_is_claimed_in_the_executors_register_under_its_own_name",
    "M9161": f"{_T}::test_a_proposal_not_the_watchs_is_refused",
    "M9162": f"{_T}::test_a_request_naming_another_proposal_than_the_cards_is_refused",
    "M9163": f"{_T}::test_a_verb_the_card_does_not_propose_is_refused",
    "M9164": f"{_T}::test_another_target_or_tenant_than_the_proposals_is_refused",
    "M9165": f"{_T}::test_no_proposal_for_what_the_executor_may_not_do "
             f"{_W}::test_no_proposal_on_a_card_of_the_watchs_own_tenant",
}
