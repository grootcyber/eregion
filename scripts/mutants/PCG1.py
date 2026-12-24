"""PCG1 (#2201): on a grave technique the model is shown no past decision — neither a past case, nor the last enquiry on
the object —, and none on the release after a restore; what is not shown is not read. The harness's genres `precedents`
and `enquete` show what the production shows, their former arm a trial said as such.
M10113–M10132, measured by tests/unit/test_grave_no_precedent.py, tests/unit/test_harness_precedents.py and
tests/unit/test_harness_enquete.py."""
AGENT = "glorfindel/agent.py"
PROD = "glorfindel/enquiry/production.py"
HARNESS = "scripts/harness_precedents.py"
ENQUETE = "scripts/harness_enquete.py"
SMOKE = "scripts/llm_smoke.py"
_T = "tests/unit/test_grave_no_precedent.py"
_H = "tests/unit/test_harness_precedents.py"
_E = "tests/unit/test_harness_enquete.py"
_PAST = ("    past = ([] if grave_technique(signal) or signal.get(\"event\") == \"recovery_complete\"     # PCG1\n"
         "            else memory.retrieve_similar(signal, n=3))                                      # SEC4a: real ones\n")
_LAST = "        reference=memoire.lire(vm, regle, now=now()) if vm and regle and not grave_technique(signal) else None,\n"

MUTANTS = [
    ("M10113", "a grave technique shown its past cases, as before (PCG1)", AGENT, _PAST,
     "    past = [] if signal.get(\"event\") == \"recovery_complete\" else memory.retrieve_similar(signal, n=3)\n"),
    ("M10114", "the exact technique only: a grave sub-technique shown its past cases (PCG1)", AGENT, _PAST,
     "    past = ([] if grave_technique(signal) and \".\" not in str(signal.get(\"ttp\"))\n"
     "            or signal.get(\"event\") == \"recovery_complete\" else memory.retrieve_similar(signal, n=3))\n"),
    ("M10115", "the memory asked for a grave technique, its answer thrown away: its failure reaches the decision (PCG1)",
     AGENT, _PAST,
     "    asked = memory.retrieve_similar(signal, n=3)\n"
     "    past = [] if grave_technique(signal) or signal.get(\"event\") == \"recovery_complete\" else asked\n"),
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
    ("M10122", "--off-production accepted without the precedents nor the enquiry, and silently without effect (PCG1)",
     SMOKE,
     "    if args.off_production and not (args.precedents or args.enquete):\n",
     "    if False:\n"),
    ("M10123", "the release after a restore shown three past cases, as before (PCG1)", AGENT, _PAST,
     "    past = [] if grave_technique(signal) else memory.retrieve_similar(signal, n=3)\n"),
    ("M10124", "the release judged by its signal's technique, which no real one names: shown its past cases (PCG1)",
     AGENT, _PAST,
     "    past = ([] if grave_technique(signal) or (signal.get(\"event\") == \"recovery_complete\" and signal.get(\"ttp\"))\n"
     "            else memory.retrieve_similar(signal, n=3))\n"),
    ("M10125", "the last enquiry shown on a grave technique, as before (PCG1)", PROD, _LAST,
     "        reference=memoire.lire(vm, regle, now=now()) if vm and regle else None,\n"),
    ("M10126", "the exact technique only: the last enquiry shown on a grave sub-technique (PCG1)", PROD, _LAST,
     "        reference=(memoire.lire(vm, regle, now=now()) if vm and regle and not (\n"
     "            grave_technique(signal) and \".\" not in technique) else None),\n"),
    ("M10127", "the last enquiry read on a grave technique, then thrown away (PCG1)", PROD, _LAST,
     "        reference=(memoire.lire(vm, regle, now=now()) if vm and regle else None)\n"
     "        if not grave_technique(signal) or memoire.lire(vm, regle, now=now()) is None else None,\n"),
    ("M10128", "the guard turned over: the last enquiry shown on the grave techniques alone (PCG1)", PROD, _LAST,
     "        reference=memoire.lire(vm, regle, now=now()) if vm and regle and grave_technique(signal) else None,\n"),
    ("M10129", "« as usual, so benign » received on a grave sub-technique (PCG1)", "glorfindel/enquiry/reference.py",
     "    if grave_technique({\"ttp\": technique}):\n",
     "    if grave_technique({\"ttp\": technique}) and \".\" not in technique:\n"),
    ("M10130", "the harness shows the loop a last enquiry the watch no longer reads (PCG1)", ENQUETE,
     "    ref = ref_.lire_dict(case[\"reference\"]) if montree(case, off_production) else None\n",
     "    ref = ref_.lire_dict(case[\"reference\"]) if montree(case, True) else None\n"),
    ("M10131", "off production, the arm said to be the production's shown the last enquiry too (PCG1)", HARNESS,
     "                     off_production=off_production and m != NONE, **kw)\n",
     "                     off_production=off_production, **kw)\n"),
    ("M10132", "--enquete --off-production accepted, and silently without effect (PCG1)", SMOKE,
     "appris=args.learned, off_production=args.off_production,\n",
     "appris=args.learned,\n"),
]

_WHICH = f"{_T}::test_a_grave_technique_is_shown_no_past_case_and_the_memory_is_not_asked"
_RELEASE = f"{_T}::test_the_release_after_a_restore"
_LAST_ENQUIRY = f"{_T}::test_the_last_enquiry_is_shown_neither_to_the_enquirer_nor_to_the_decision"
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
    "M10122": f"{_H}::test_off_production_goes_with_the_precedents_or_the_enquiry_only",
    "M10123": _RELEASE,
    "M10124": _RELEASE,
    "M10125": _LAST_ENQUIRY,
    "M10126": _LAST_ENQUIRY,
    "M10127": _LAST_ENQUIRY,
    "M10128": _LAST_ENQUIRY,
    "M10129": f"{_T}::test_as_usual_is_never_received_on_a_grave_technique_nor_its_sub_techniques",
    "M10130": f"{_E}::test_the_last_enquiry_is_played_as_the_watch_shows_it",
    "M10131": f"{_H}::test_the_last_enquiry_follows_the_arm_of_its_memory",
    "M10132": f"{_E}::test_the_command_plays_the_last_enquiry_off_production_only_when_asked",
}
