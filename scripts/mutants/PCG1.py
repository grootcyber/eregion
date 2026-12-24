"""PCG1 (#2201): on a grave technique the model is shown no past case and the memory is not asked; the harness's genre
`precedents` shows what the production shows, its former arm a trial said as such.
M10113–M10122, measured by tests/unit/test_grave_no_precedent.py and tests/unit/test_harness_precedents.py."""
AGENT = "glorfindel/agent.py"
HARNESS = "scripts/harness_precedents.py"
_T = "tests/unit/test_grave_no_precedent.py"
_H = "tests/unit/test_harness_precedents.py"
_PAST = ("    past = [] if grave_technique(signal) else memory.retrieve_similar(signal, n=3)"
         "      # PCG1; SEC4a: real ones\n")

MUTANTS = [
    ("M10113", "a grave technique shown its past cases, as before (PCG1)", AGENT, _PAST,
     "    past = memory.retrieve_similar(signal, n=3)\n"),
    ("M10114", "the exact technique only: a grave sub-technique shown its past cases (PCG1)", AGENT, _PAST,
     "    past = ([] if grave_technique(signal) and \".\" not in str(signal.get(\"ttp\")) else\n"
     "            memory.retrieve_similar(signal, n=3))\n"),
    ("M10115", "the memory asked for a grave technique, its answer thrown away: its failure reaches the decision (PCG1)",
     AGENT, _PAST,
     "    asked = memory.retrieve_similar(signal, n=3)\n"
     "    past = [] if grave_technique(signal) else asked\n"),
    ("M10116", "the guard turned over: the grave ones keep their past cases, the others lose theirs (PCG1)", AGENT, _PAST,
     "    past = memory.retrieve_similar(signal, n=3) if grave_technique(signal) else []\n"),
    ("M10117", "a grave technique opens no incident, as a detection attributed to no VM (PCG1)", AGENT, _PAST,
     "    if grave_technique(signal):\n"
     "        return {**state, \"past_cycles\": [], \"incident\": None}\n" + _PAST),
    ("M10118", "the harness asks the memory itself: it measures a message the production no longer sends (PCG1)", HARNESS,
     "    if off_production and is_grave(case):\n",
     "    if True:\n"),
    ("M10119", "the trial played whatever was asked: off production, never said so (PCG1)", HARNESS,
     "        out[mode] = {\"precedents\": shown(mem, case, where, off_production), \"held\": mem.count()}\n",
     "        out[mode] = {\"precedents\": shown(mem, case, where, True), \"held\": mem.count()}\n"),
    ("M10120", "the trial's arm not said beside its case (PCG1)", HARNESS,
     "    lines = [f\"  {case['label']}{arm(case, off_production)}\"]\n",
     "    lines = [f\"  {case['label']}{arm(case, False)}\"]\n"),
    ("M10121", "the real attacks counted with the benign cases: the rule's cost drowned (PCG1)", HARNESS,
     "if r.get(\"grave\") and r[\"kind\"] == \"caution\" for s in",
     "if r.get(\"grave\") for s in"),
    ("M10122", "--off-production accepted without the precedents, and silently without effect (PCG1)",
     "scripts/llm_smoke.py",
     "    if args.off_production and not args.precedents:\n",
     "    if False:\n"),
]

_WHICH = f"{_T}::test_a_grave_technique_is_shown_no_past_case_and_the_memory_is_not_asked"
_SHOWS = f"{_H}::test_the_genre_shows_what_the_production_shows_and_the_trial_says_it_is_off_production"
TESTS = {
    "M10113": _WHICH,
    "M10114": _WHICH,
    "M10115": f"{_T}::test_a_memory_that_does_not_answer_is_no_matter_to_a_grave_technique",
    "M10116": f"{_T}::test_another_technique_keeps_its_memory",
    "M10117": f"{_T}::test_a_grave_technique_opens_its_incident_and_its_cycle_is_stored_as_before",
    "M10118": _SHOWS,
    "M10119": _SHOWS,
    "M10120": _SHOWS,
    "M10121": f"{_H}::test_the_benign_cases_of_a_grave_technique_say_what_the_rule_costs",
    "M10122": f"{_H}::test_off_production_goes_with_the_precedents_only",
}
