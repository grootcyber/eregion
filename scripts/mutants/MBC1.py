"""MBC1 (#1394; Jonathan's first real breaker, on Imladris 30/11: the share of a VM spent): the breaker's card says what
the refused decision asked, beside what is counted and held; its steps name the variable of the bucket that tripped
(`_ENV`) and the cards the model did not see by the console's names; in English. GUARDRAILS names the VMs and the
campaigns spent apart, bounded. What trips is unchanged. Each mutant takes a piece back: the share asked unsaid
(M8884), every card the real's variable (M8885), the cards by their types (M8886), the breaker itself changed (M8887),
the VMs unnamed in GUARDRAILS (M8888), a name unbounded (M8889). M8884–M8889, measured by
tests/unit/test_model_budget.py and tests/unit/test_console_guardrails.py."""
MB = "glorfindel/model_budget.py"
STATE = "eregion_console/config_state.py"
GR = "eregion_console/static/guardrails.js"
_B = "tests/unit/test_model_budget.py::"
_G = "tests/unit/test_console_guardrails.py::"

MUTANTS = [
    ("M8884", "the breaker's card without what the refused decision asked: read as tripped at 69 % (MBC1)", MB,
     "f\"in flight + ${calls * self.unknown_usd:.2f} asked by this one ({calls} call\"\n"
     "                             f\"{'' if calls == 1 else 's'} at ${self.unknown_usd:.2f}) is past its bound, \"",
     "f\"in flight is past its bound, \""),
    ("M8885", "a VM's share said set by the real's variable: the operator raises the wrong bound (MBC1)", MB,
     "        return \"each VM's share\", _ENV[\"vm\"]", "        return \"each VM's share\", _ENV[\"real\"]"),
    ("M8886", "the cards the model did not see named by their types, never as the console shows them (MBC1)", MB,
     "_UNSEEN = (\"Read today's cards the model did not see, in To judge: “Detection not decided by the model — triage by \"\n"
     "           \"hand”, and those said “detection not contained (snapshot only)”.\")",
     "_UNSEEN = \"Read today's undecided_detection and uncontained_detection cards: the model did not see them.\""),
    ("M8887", "the breaker itself changed: a decision's share counted twice, its last call refused (MBC1)", MB,
     "            if not _fits(spent + pending, calls * self.unknown_usd, limit):",
     "            if not _fits(spent + pending, 2 * calls * self.unknown_usd, limit):"),
    ("M8888", "GUARDRAILS names no VM spent apart: « 1 VM spent its own share » — which? (MBC1)", GR,
     "const named = (Array.isArray(x.apart_names) ? x.apart_names : [])", "const named = ([])"),
    ("M8889", "a VM's name in GUARDRAILS unbounded (MBC1)", STATE,
     "names = sorted({k[len(apart):][:_APART_NAME] for k in tripped", "names = sorted({k[len(apart):] for k in tripped"),
]
TESTS = {
    "M8884": f"{_B}test_the_card_says_what_the_refused_decision_asked",
    "M8885": f"{_B}test_each_bucket_s_steps_name_the_variable_that_sets_it",
    "M8886": f"{_B}test_the_cards_the_model_did_not_see_are_named_as_the_console_shows_them",
    "M8887": f"{_B}test_the_breaker_itself_is_unchanged",
    "M8888": f"{_G}test_the_vms_and_the_campaigns_spent_apart_named",
    "M8889": f"{_G}test_the_console_reads_each_trip_of_an_envelope",
}
