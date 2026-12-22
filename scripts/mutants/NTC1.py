"""NTC1 (#2179): a decision answered without its tool is asked again, twice at most, each time through the
guard (glorfindel/decision_call.py). M10016–M10018: never asked again; asked again outside the guard; asked
again without the bound. Measured by tests/unit/test_decision_asked_again.py."""
CALL = "glorfindel/decision_call.py"
_T = "tests/unit/test_decision_asked_again.py"

MUTANTS = [
    ("M10016", "an answer without the tool never asked again: every one is a card (NTC1)", CALL,
     "    for n in range(1, MAX_ASKS + 1):\n",
     "    for n in range(1, 2):\n"),
    ("M10017", "the ask again made outside the guard: neither bounded nor counted by the breaker (NTC1)", CALL,
     "            answer = llm_call.completion_with_tool(litellm, tool_name, **kwargs)\n",
     "            answer = (llm_call.completion_with_tool(litellm, tool_name, **kwargs) if n == 1\n"
     "                      else litellm.completion(**kwargs))\n"),
    ("M10018", "the asks again past their bound: a model that never calls the tool is paid twelve times (NTC1)", CALL,
     "    for n in range(1, MAX_ASKS + 1):\n",
     "    for n in range(1, MAX_ASKS * 4 + 1):\n"),
]
TESTS = {
    "M10016": f"{_T}::test_an_answer_without_the_tool_then_with_it_is_a_decision_two_calls_counted "
              f"{_T}::test_the_harness_counts_a_recovered_decision_as_read_and_says_it",
    "M10017": f"{_T}::test_an_answer_without_the_tool_then_with_it_is_a_decision_two_calls_counted "
              f"{_T}::test_a_guard_that_refuses_the_ask_again_escalates_and_nothing_more_is_called",
    "M10018": f"{_T}::test_three_answers_without_the_tool_escalate_and_no_fourth_call_is_made",
}
