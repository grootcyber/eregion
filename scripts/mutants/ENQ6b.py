"""ENQ6b (#1349): the learning loop of the enquiry, the model's part — what the model is shown of what the base
learned, behind GLORFINDEL_ENQUIRY_LEARNED (glorfindel/enquiry/appris_modele.py, interrupteur.py, production.py,
message.py). The switch on by default; a value of it read as one of the two; the store read whatever the switch
says; the line that sums up the model's, the guest's or the dossier's lessons; a lesson that relaxes without an
accord summed up; the line without its bound; the client's layer of another VM, of another rule, past its
deadline; decide not given the cycle's snapshot; a line of the snapshot that is not the code's shown as it is; the
enquiry's turns not given it. M8673–M8684, measured by tests/unit/test_enquiry_learned_model.py."""
AM = "glorfindel/enquiry/appris_modele.py"
SW = "glorfindel/enquiry/interrupteur.py"
PROD = "glorfindel/enquiry/production.py"
MSG = "glorfindel/enquiry/message.py"
_T = "tests/unit/test_enquiry_learned_model.py"

MUTANTS = [
    ("M8673", "the switch on by default: unset or empty shows the learned states (ENQ6b)", SW,
     "        return value == ON\n",
     "        return value != OFF\n"),
    ("M8674", "a value of the switch read as one of the two, never refused (ENQ6b)", SW,
     "    if value in (\"\", OFF, ON):\n",
     "    if True:\n"),
    ("M8675", "the store read whatever the switch says: off shows what the base learned (ENQ6b)", PROD,
     "    if not on:\n"
     "        return None\n"
     "    from glorfindel.enquiry import appris_modele\n",
     "    from glorfindel.enquiry import appris_modele\n"),
    ("M8676", "the line sums up the model's, the guest's and the dossier's lessons (ENQ6b, Q1 of 30/11)", AM,
     "_GENRES = ((knowledge.BANC, \"bench run\"), (knowledge.VERDICT, \"human verdict\"))\n",
     "_GENRES = ((knowledge.BANC, \"bench run\"), (knowledge.VERDICT, \"human verdict\"), (knowledge.LECTURE, \"reading\"),\n"
     "           (knowledge.MODELE, \"model citation\"), (knowledge.DOSSIER, \"dossier fact\"))\n"),
    ("M8677", "a lesson that relaxes without a human's accord summed up for the model (ENQ6b, §3.4)", AM,
     "            and le.verdict in (knowledge.CONFIRME, knowledge.CONTREDIT) and knowledge.appliquee(le, hyp.effet)]\n",
     "            and le.verdict in (knowledge.CONFIRME, knowledge.CONTREDIT)]\n"),
    ("M8678", "the line without its bound (ENQ6b, Q1 of 30/11: about 120 characters)", AM,
     "    return text if len(text) <= RESUME_MAX else text[:RESUME_MAX - 1] + \"…\"\n",
     "    return text\n"),
    ("M8679", "the client's layer of another VM shown (ENQ6b, Q2 of 30/11)", AM,
     "        if (str(x.get(\"vm\") or \"\").lower() == vm.lower() and x.get(\"regle\") == regle\n",
     "        if (x.get(\"regle\") == regle\n"),
    ("M8680", "the client's layer of another rule shown (ENQ6b, Q2 of 30/11)", AM,
     "        if (str(x.get(\"vm\") or \"\").lower() == vm.lower() and x.get(\"regle\") == regle\n",
     "        if (str(x.get(\"vm\") or \"\").lower() == vm.lower()\n"),
    ("M8681", "the client's layer read from every accepted card, its deadline unread (ENQ6b, Q2 of 30/11)", AM,
     "    for x in relache.actives(cartes, now):\n",
     "    for x in (dict(c[\"lecon\"], echeance=c[\"lecon\"][\"acceptee\"][\"echeance\"]) for c in cartes or ()\n"
     "              if isinstance(c, dict) and isinstance(c.get(\"lecon\"), dict)\n"
     "              and isinstance(c[\"lecon\"].get(\"acceptee\"), dict)):\n"),
    ("M8682", "decide not given the cycle's snapshot: the enquiry and decide read two states (ENQ6b, Q3 of 30/11)", PROD,
     "        enquete[\"appris\"] = appris\n",
     "        pass\n"),
    ("M8683", "a line of the snapshot that is not the code's shown as it is (ENQ6b, §3.5)", AM,
     "    ok = isinstance(got, str) and 0 < len(got) <= RESUME_MAX and _SUR.match(got)\n",
     "    ok = isinstance(got, str) and bool(got)\n"),
    ("M8684", "the enquiry's turns not given the cycle's snapshot (ENQ6b, Q3 of 30/11)", MSG,
     "        out += _fiche(fiche, verdicts, appris)\n",
     "        out += _fiche(fiche, verdicts)\n"),
]

TESTS = {
    "M8673": f"{_T}::test_the_switch_is_off_by_default_and_on_only_when_said",
    "M8674": f"{_T}::test_any_other_value_is_refused_at_the_start",
    "M8675": f"{_T}::test_off_the_model_sees_the_seed_to_the_byte_and_the_store_is_never_read",
    "M8676": f"{_T}::test_the_line_says_neither_a_weight_nor_the_model_the_guest_the_dossier_nor_what_waits",
    "M8677": f"{_T}::test_the_line_says_neither_a_weight_nor_the_model_the_guest_the_dossier_nor_what_waits",
    "M8678": f"{_T}::test_one_line_per_hypothesis_one_entry_per_kind_bounded",
    "M8679": f"{_T}::test_a_lesson_of_another_object_or_not_in_force_is_never_shown",
    "M8680": f"{_T}::test_a_lesson_of_another_object_or_not_in_force_is_never_shown",
    "M8681": f"{_T}::test_a_lesson_of_another_object_or_not_in_force_is_never_shown",
    "M8682": f"{_T}::test_on_both_messages_carry_the_same_learned_state_and_line",
    "M8683": f"{_T}::test_a_forged_store_or_snapshot_writes_no_sentence_of_its_own",
    "M8684": f"{_T}::test_on_both_messages_carry_the_same_learned_state_and_line",
}
