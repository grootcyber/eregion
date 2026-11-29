"""ENQ6a (#1312): the learning loop of the enquiry, its human part (glorfindel/enquiry/apprentissage.py,
glorfindel/enquiry/relache.py, glorfindel/hypothesis_verdict.py, glorfindel/bot_hypotheses.py). The seven of the line
« ENQ6 » of §13 (`docs/design/enquete-raisonnee.md`): a forged verdict that relaxes; an exercise that learns « it is an
exercise »; a fact of the guest that changes a state; an event rewritten; the bot's signature without the verdicts; a
lesson of the bench without the confirmed verdict; a lesson of the client's layer without a deadline, or broader than
its object (two). And two of the lot: the learned states shown to the model before ENQ6b; the floor of a grave
technique that reads the client's layer. M8410–M8419, measured by tests/unit/test_enquiry_learning.py."""
LEARN = "glorfindel/enquiry/apprentissage.py"
RELAX = "glorfindel/enquiry/relache.py"
STORE = "glorfindel/enquiry/evolutions.py"
DEC = "glorfindel/enquiry/decision.py"
BOT = "glorfindel/bot.py"
_T = "tests/unit/test_enquiry_learning.py"

MUTANTS = [
    ("M8410", "a forged verdict that relaxes: a verdict on a hypothesis carries its own card as the accord (ENQ6a, "
     "§3.4, §3.5)", LEARN,
     "            out.append(knowledge.Lecon(hid, knowledge.VERDICT, _HUMAIN[word[\"verdict\"]], _ref(CARTE, cid)))\n",
     "            out.append(knowledge.Lecon(hid, knowledge.VERDICT, _HUMAIN[word[\"verdict\"]], _ref(CARTE, cid),\n"
     "                                       accord=_ref(CARTE, cid)))\n"),
    ("M8411", "an exercise that learns « it is an exercise »: its card judged a false alarm by hand read as the truth "
     "(ENQ6a, §3.3 rule 4)", LEARN,
     "    elif card.get(\"source\") == \"exercise\":\n",
     "    elif False:\n"),
    ("M8412", "a fact of the guest that changes a state: the code's verdict on Perf weighed as a human's (ENQ6a, "
     "§3.3, §3.5)", LEARN,
     "            out.append(knowledge.Lecon(hid, knowledge.LECTURE, _TENU[verdict], ref,\n",
     "            out.append(knowledge.Lecon(hid, knowledge.VERDICT, _TENU[verdict], ref,\n"),
    ("M8413", "an event rewritten: the store's trigger against an UPDATE gone (ENQ6a, §3.2)", STORE,
     "    \"CREATE TRIGGER IF NOT EXISTS evenements_jamais_reecrits BEFORE UPDATE ON evenements \"\n"
     "    \"BEGIN SELECT RAISE(ABORT, 'un événement ne se réécrit jamais'); END\",\n",
     ""),
    ("M8414", "the bot's signature without the verdicts per hypothesis: a verdict given in the console never redraws "
     "the message (ENQ6a, §8.2)", BOT,
     "    sig = f\"{sig}|{hyp}\" if (hyp := bot_hypotheses.signature(esc)) else sig      # ENQ6a: as VP1b, only when given\n",
     ""),
    ("M8415", "a lesson of the bench without the confirmed verdict: an exercise's card judged by hand taken for the "
     "bench (ENQ6a, §8.4)", LEARN,
     "            and card.get(\"verdict_from\") == \"proposed\" and card.get(\"verdict\") == \"right\")\n",
     "            and card.get(\"verdict\") == \"right\")\n"),
    ("M8416", "a lesson of the client's layer without a deadline: past it, or without one, still in force (ENQ6a, "
     "§3.4)", RELAX,
     "    if at is None or until is None or not (at <= now < until) or until - at > timedelta(days=JOURS_MAX):\n",
     "    if at is None:\n"),
    ("M8417", "a lesson of the client's layer broader than its object: a group, a pattern, another motif (ENQ6a, "
     "§3.4)", RELAX,
     "    return (bool(_VM.match(vm)) and bool(_REGLE.match(regle)) and lecon.get(\"motif\") == hid\n",
     "    return (bool(vm) and bool(regle) and bool(hid)\n"),
    ("M8418", "the learned states shown to the model before ENQ6b's harness session and run (ENQ6a, §13)", DEC,
     "    for v in knowledge.vue_modele(fiche, ()):                 # never a hypothesis proposed nor withdrawn\n",
     "    for v in knowledge.vue_modele(fiche, __import__(\"glorfindel.enquiry.apprentissage\", "
     "fromlist=[\"x\"]).lecons_lues()[0]):\n"),
    ("M8419", "a grave technique relaxed: the floor V-11 extended reads the client's layer, an accepted lesson lifts "
     "its proposal (ENQ6a, §7.3)", DEC,
     "    said = _phrase(d[\"action\"], signal, enquete)\n",
     "    from glorfindel import escalations as _e\n"
     "    from glorfindel.enquiry import relache as _r\n"
     "    if _r.actives(_e.all_escalations()):\n"
     "        return floor, ceiling\n"
     "    said = _phrase(d[\"action\"], signal, enquete)\n"),
]

TESTS = {
    "M8410": f"{_T}::test_a_forged_verdict_never_relaxes",
    "M8411": f"{_T}::test_an_exercise_never_teaches_that_it_is_an_exercise",
    "M8412": f"{_T}::test_a_guest_fact_counts_and_never_changes_a_state",
    "M8413": f"{_T}::test_an_event_is_never_rewritten_a_later_word_is_a_new_one",
    "M8414": f"{_T}::test_the_bots_signature_carries_the_verdicts_per_hypothesis",
    "M8415": f"{_T}::test_a_bench_lesson_needs_the_verdict_confirmed",
    "M8416": f"{_T}::test_a_lesson_of_the_layer_is_in_force_until_its_deadline_only",
    "M8417": f"{_T}::test_a_lesson_of_the_layer_is_never_broader_than_its_object",
    "M8418": f"{_T}::test_the_model_sees_the_seed_to_the_byte_with_a_base_that_learned",
    "M8419": f"{_T}::test_a_grave_technique_is_never_relaxed_the_floor_reads_no_lesson",
}
