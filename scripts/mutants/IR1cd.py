"""IR1cd (#1505; docs/design/reponse-identite.md §3.2, §3.3, §9.5, §9.14): the identity executor's queue and the
watch's proposal. The switch (Q9.5): M9154 has the verification take a request with the switch off, M9155 the
console deposit one. The watch's proposal: M9156 proposes a human's step, M9165 proposes on a card of a tenant
no executor acts in. The bot (decision Q5 of 05/11): M9157 lets it ask every verb, M9158 drops the check of
what a service may ask. The request: M9159 takes one that lives past its fifteen minutes, M9160 takes one
replayed. Its card: M9161 takes a proposal another key signed, M9162 one the request does not name, M9163 a
verb the card does not propose, M9164 another target. From the reviews (tour 1): M9182 lets the way back bind
before its verb ran, M9183 takes a request filed under another name than its id, M9184 to M9186 let `waiting`
name a link or a directory, a request past its life, or start again from the top whatever its reader got, M9187
lets a proposal of another plane the watch signed bind. Measured by tests/unit/test_identity_queue.py and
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
    # Review 1 (Opus 5.5, Codex).
    ("M9182", "the way back binds to a proposal whose verb never ran: a principal disabled by hand enabled in one "
              "click (IR1cd, review 1)",
     _Q,
     "    if request.verb != proposal[\"verb\"] and f\"{request.proposal}|{proposal['verb']}\" not in consumed:\n",
     "    if False:\n"),
    ("M9183", "an identity request filed under another name than its signed id is taken (IR1cd, review 1)",
     _Q,
     '    if doc["id"] != name:\n',
     "    if False:\n"),
    ("M9184", "waiting names a link or a directory under a request's name (IR1cd, review 1)",
     _Q,
     "                if _stat.S_ISREG(st.st_mode) and now - st.st_mtime <= MAX_LIFETIME_S + SKEW_S:\n",
     "                if now - st.st_mtime <= MAX_LIFETIME_S + SKEW_S:\n"),
    ("M9185", "waiting names requests past their longest life: they fill its batches (IR1cd, review 1)",
     _Q,
     "                if _stat.S_ISREG(st.st_mode) and now - st.st_mtime <= MAX_LIFETIME_S + SKEW_S:\n",
     "                if _stat.S_ISREG(st.st_mode):\n"),
    ("M9186", "waiting forgets where its reader stopped: a batch that stays hides the next requests (IR1cd, "
              "review 1)",
     _Q,
     "                if not aq._ID.fullmatch(stem) or stem <= after:\n",
     "                if not aq._ID.fullmatch(stem):\n"),
    ("M9187", "an identity proposal of another plane, signed by the watch, binds a request (IR1cd, review 1)",
     _Q,
     'proposal.get("v") != VERSION or proposal.get("plane") != PLANE:\n',
     'proposal.get("v") != VERSION:\n'),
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
    "M9182": f"{_T}::test_the_way_back_waits_for_the_verb_it_undoes",
    "M9183": f"{_T}::test_a_request_filed_under_another_name_than_its_id_is_refused_its_nonce_left_free",
    "M9184": f"{_T}::test_waiting_names_regular_files_alone_never_a_link_nor_a_directory",
    "M9185": f"{_T}::test_waiting_passes_over_a_request_past_its_longest_life",
    "M9186": f"{_T}::test_requests_that_stay_never_hide_the_next_ones",
    "M9187": f"{_T}::test_an_identity_proposal_of_another_plane_is_refused_though_the_watch_signed_it",
}
