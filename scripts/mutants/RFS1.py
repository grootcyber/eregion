"""RFS1 (#2183): a decision the provider refused, or cut, decides nothing; after a refusal the fallback model is
asked once, through the guard at its own price (glorfindel/decision_call.py, decision_refusal.py). M10027–M10034.
Measured by tests/unit/test_decision_refused.py, on the answers LiteLLM builds."""
CALL = "glorfindel/decision_call.py"
_T = "tests/unit/test_decision_refused.py"

MUTANTS = [
    ("M10027", "the tool call of a refused answer read as a decision: what the provider stopped acts (RFS1)", CALL,
     "        if not stopped_answer(last):\n            return last.choices\n",
     "        if not cut(last):\n            return last.choices\n"),
    ("M10028", "a refusal asked again to the model that refused, no fallback: paid again, refused again (RFS1)", CALL,
     "        if refused(answer):\n            return _fall_back(litellm, tool_name, kwargs, model, answers)\n"
     "        if has_tool_call(answer) or cut(answer):\n",
     "        if has_tool_call(answer) and not refused(answer) or cut(answer):\n"),
    ("M10029", "the refusal of the fallback taken for its decision: the card says a model decided (RFS1)", CALL,
     "    became = REFUSED if refused(answer) else CUT if cut(answer) else DECIDED if has_tool_call(answer) else NO_TOOL\n",
     "    became = DECIDED if has_tool_call(answer) else NO_TOOL\n"),
    ("M10030", "the tool call of an answer cut at its length read as a decision (RFS1)", CALL,
     "        if not stopped_answer(last):\n            return last.choices\n",
     "        if not refused(last):\n            return last.choices\n"),
    ("M10031", "the fallback called outside the guard: neither bounded nor counted by the breaker (RFS1)", CALL,
     "        answer = _call(litellm, tool_name, {**kwargs, \"model\": other}, made + 1, fallback=True)\n",
     "        answer = litellm.completion(**{**kwargs, \"model\": other})\n"),
    ("M10032", "a refusal of any category asked to another model, those the provider names no fallback for too (RFS1)",
     CALL,
     "    if category and category not in FALLBACK_CATEGORIES:\n",
     "    if category and category in FALLBACKS:\n"),
    ("M10033", "a threshold lowered on one model's verdicts applied to the other's decision (RFS1)",
     "glorfindel/learned_threshold.py",
     "        value, source, said = applied(action, t[action], cards, base, grave or other, now)\n",
     "        value, source, said = applied(action, t[action], cards, base, grave, now)\n"),
    ("M10034", "the harness's bound of calls without the fallback's: a run refused as on 22/12 is paid, then cut (RFS1)",
     "scripts/harness_meter.py",
     "    asked = 2 if models.refusal_fallback(model) else 1\n",
     "    asked = 1\n"),
]
TESTS = {
    "M10027": f"{_T}::test_two_refusals_go_to_a_human_and_no_third_model_is_asked "
              f"{_T}::test_a_confirming_draw_refused_by_both_holds_the_isolation",
    "M10028": f"{_T}::test_a_refused_answer_is_never_read_and_the_fallback_is_asked_once",
    "M10029": f"{_T}::test_two_refusals_go_to_a_human_and_no_third_model_is_asked",
    "M10030": f"{_T}::test_an_answer_cut_at_its_length_is_never_a_decision_nor_asked_again",
    "M10031": f"{_T}::test_the_guard_can_refuse_the_fallback_which_is_then_never_called "
              f"{_T}::test_the_breaker_in_dollars_counts_the_fallback_at_its_own_price",
    "M10032": f"{_T}::test_a_refusal_of_another_category_goes_to_a_human",
    "M10033": f"{_T}::test_a_lowering_accepted_never_applies_to_the_fallback_model "
              f"{_T}::test_decide_holds_the_fallback_at_the_base_where_the_default_model_passes",
    "M10034": f"{_T}::test_a_run_refused_as_on_the_22nd_of_december_goes_to_its_end",
}
