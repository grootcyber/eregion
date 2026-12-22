"""DEP7 (#2171): Gemini among the providers, and the harness bounded over several models — each model under its own
ceiling, the pass under its total, a model whose key is missing skipped and said. Each mutant takes a piece back:
Gemini's key unknown (M10000), the simple mode of `make llm-compare` without the pass's total (M10001), each model's
ceiling ignored (M10002), a model without its key refusing the whole pass (M10003). Review r1: the start line of the
watch reading LiteLLM's map before its refresh has run (M10004), LiteLLM 1.114.2's own refusal of a forced choice
not read by its words (M10012), a call of unknown cost charged to the pass's total less than to its model (M10015).
After the third H3: a refusal's category left out of the attestation (M10035).
Measured by tests/unit/test_models.py, tests/unit/test_decision_refused.py, tests/unit/test_harness_candidates.py,
tests/unit/test_model_price.py and tests/unit/test_llm_call.py."""
MODELS = "eregion_core/models.py"
METER = "scripts/harness_meter.py"
SMOKE = "scripts/llm_smoke.py"
PRICE = "glorfindel/model_price.py"
CALL = "eregion_core/llm_call.py"
_C = "tests/unit/test_harness_candidates.py::"

MUTANTS = [
    ("M10000", "Gemini out of PROVIDER_ENV: its key never asked nor carried to the containers (DEP7)", MODELS,
     '    "gemini": ("GEMINI_API_KEY",),      # DEP7 (#2171): Google AI Studio, LiteLLM\'s gemini/<model>\n', ""),
    ("M10001", "the simple mode of make llm-compare without MAX_USD: the pass's total never passed on (DEP7)",
     "Makefile",
     "--max-usd-per-model $(or $(MAX_USD_MODEL),3)$(if $(MAX_USD), --max-usd $(MAX_USD))",
     "--max-usd-per-model $(or $(MAX_USD_MODEL),3)"),
    ("M10002", "each model's ceiling ignored: one model spends the pass's whole total (DEP7)", METER,
     "        own = min(self.per_model, self.max_usd) if self.per_model is not None else self.max_usd\n",
     "        own = self.max_usd\n"),
    ("M10003", "a model without its key refuses the whole pass: nothing played (DEP7)", SMOKE,
     "        elif attesting:\n", "        elif True:\n"),
    ("M10004", "the watch's start reads LiteLLM's map before its refresh has run: the shipped price said (DEP7)", PRICE,
     "        settled = _refreshed(REFRESH_WAIT_S if wait_s is None else wait_s)\n", "        settled = True\n"),
    ("M10012", "LiteLLM 1.114.2's refusal of a forced choice read by its class's name alone (DEP7)", CALL,
     '    return "tool_choice" in msg and any(w in msg for w in ("not supported", "unsupported", "does not support"))\n',
     '    return "tool_choice" in msg and any(w in msg for w in ("not supported", "unsupported"))\n'),
    ("M10015", "a call of unknown cost charged to the pass's total its smaller share (DEP7)", METER,
     "        self.total.per_unknown = max(self.total.per_unknown, own / calls)\n", ""),
    ("M10035", "a refusal's category left out of the attestation: the lost draws without a reason (DEP7)", SMOKE,
     '"models", "decided_by", "refusals") if k', '"models", "decided_by") if k'),
]
TESTS = {
    "M10000": "tests/unit/test_models.py::test_the_variables_a_model_needs_follow_its_provider",
    "M10001": f"{_C}test_make_llm_compare_bounds_the_simple_mode",
    "M10002": f"{_C}test_each_model_stops_at_its_own_ceiling_and_the_next_one_plays "
              f"{_C}test_the_harness_stops_each_model_at_its_ceiling_and_the_pass_at_its_total",
    "M10003": f"{_C}test_a_candidate_without_its_key_is_skipped_said_never_the_whole_pass",
    "M10004": "tests/unit/test_model_price.py::test_the_map_s_source_is_read_once_litellm_s_refresh_has_run",
    "M10012": "tests/unit/test_llm_call.py::test_litellm_1_114_2_s_own_refusal_is_read_by_its_words",
    "M10015": f"{_C}test_an_unknown_cost_weighs_on_the_total_what_it_weighs_on_its_model",
    "M10035": "tests/unit/test_decision_refused.py::"
              "test_the_harness_says_the_category_that_kept_the_fallback_from_being_asked",
}
