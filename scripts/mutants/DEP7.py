"""DEP7 (#2171): Gemini among the providers, and the harness bounded over several models — each model under its own
ceiling, the pass under its total, a model whose key is missing skipped and said. Each mutant takes a piece back:
Gemini's key unknown (M10000), the simple mode of `make llm-compare` without the pass's total (M10001), each model's
ceiling ignored (M10002), a model without its key refusing the whole pass (M10003). M10000–M10003; M10004 handed
back. Measured by tests/unit/test_models.py and tests/unit/test_harness_candidates.py."""
MODELS = "eregion_core/models.py"
METER = "scripts/harness_meter.py"
SMOKE = "scripts/llm_smoke.py"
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
]
TESTS = {
    "M10000": "tests/unit/test_models.py::test_the_variables_a_model_needs_follow_its_provider",
    "M10001": f"{_C}test_make_llm_compare_bounds_the_simple_mode",
    "M10002": f"{_C}test_each_model_stops_at_its_own_ceiling_and_the_next_one_plays "
              f"{_C}test_the_harness_stops_each_model_at_its_ceiling_and_the_pass_at_its_total",
    "M10003": f"{_C}test_a_candidate_without_its_key_is_skipped_said_never_the_whole_pass",
}
