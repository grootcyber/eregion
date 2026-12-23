"""RSN1 (#2185): the decision's request asks a short justification, never the model's reasoning; the justification is
kept under the internal key `reasoning`, and the cycles written before still read. M10036–M10041, M10045.
Measured by tests/unit/test_decision_justification.py; what the model makes of it, by Jonathan's runs alone."""
AGENT = "glorfindel/agent.py"
_T = "tests/unit/test_decision_justification.py"

MUTANTS = [
    ("M10036", "the tool asks a step-by-step reasoning again, under its new name: what the provider refuses (RSN1)",
     AGENT,
     "\"description\": \"Short justification (2-4 sentences): the facts observed in the signal and why this action fits.\",\n",
     "\"description\": \"Step-by-step reasoning: what happened, what it means, what to do and why.\",\n"),
    ("M10037", "the justification asked but not read: a card, a memory and a console without a word of why (RSN1)",
     AGENT,
     "    d[\"reasoning\"] = _as_text(raw.get(\"justification\")) or _as_text(raw.get(\"reasoning\"))",
     "    d[\"reasoning\"] = _as_text(raw.get(\"reasoning\"))"),
    ("M10038", "a model that still answers `reasoning` is read as having said nothing (RSN1)", AGENT,
     "    d[\"reasoning\"] = _as_text(raw.get(\"justification\")) or _as_text(raw.get(\"reasoning\"))",
     "    d[\"reasoning\"] = _as_text(raw.get(\"justification\"))"),
    ("M10039", "the examples shown as a chain of questions and answers to imitate (RSN1)",
     "glorfindel/few_shot_examples.yaml",
     "      - \"Isolation is not sufficient: the VM is isolated but local encryption continues.",
     "      - \"Q: Is isolation sufficient? No — the VM is isolated but local encryption continues."),
    ("M10040", "a past cycle read by the model under its former label, a reasoning (RSN1)", AGENT,
     ".replace(\" | reasoning: \", \" | justification: \", 1)", ""),
    ("M10041", "the console cuts a short justification at its first sentence (RSN1)",
     "eregion_console/reasoning_text.py",
     "    if not stepped and len(clean) <= JUSTIFICATION_MAX:\n",
     "    if not stepped and len(clean) <= max_chars:\n"),
    ("M10045", "the reads made after the detection announced as food for the model's reasoning again (RSN1)", AGENT,
     "            \"pour compléter le signal. Utilise-les pour affiner ta décision.\\n\"\n",
     "            \"pour enrichir ton raisonnement. Utilise-les pour affiner ta décision.\\n\"\n"),
]
TESTS = {
    "M10036": f"{_T}::test_no_field_of_the_tool_asks_for_a_reasoning",
    "M10037": f"{_T}::test_the_justification_is_read_and_kept_under_the_internal_key "
              f"{_T}::test_the_justification_reaches_the_state_the_memory_and_the_console",
    "M10038": f"{_T}::test_a_model_that_still_answers_reasoning_is_read",
    "M10039": f"{_T}::test_the_rendered_prompt_neither_asks_for_a_reasoning_nor_shows_one",
    "M10040": f"{_T}::test_the_model_reads_a_past_cycle_as_a_justification",
    "M10041": f"{_T}::test_the_console_gives_a_short_justification_whole",
    "M10045": f"{_T}::test_the_message_never_speaks_of_a_reasoning",
}
