"""ENG1c (#1337): the reassertion's, the release's and the cleanup's cards in English — `glorfindel/reassert*.py`,
`orphans.py`, `dormant_isolations.py`, `exposed_blocks.py`, `drain_watch.py`, `recovery_watch.py`, `drill_watch.py`,
`response/*`; what goes into a cycle's `outcome` left French (the model reads it back). Each mutant takes a piece
back: a text read back in one language only — the turned rule a kept deny waits behind, in French or in English
(M8625, M8626); a check that could not conclude, filed in French (M8627), or compared word for word (M8628); an
interrupted release, filed in French or written in English (M8629, M8630) —; a French string back in a card
(M8631, M8632); the drill's date in `%d/%m` again (M8633); what the model reads back translated (M8634); the
deferral's note out of step with the card it completes (M8635); the machine's oracle reading the French words
alone (M8636). M8625–M8636; M8637–M8654 unused.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
ORP = "glorfindel/orphans.py"
RCA = "glorfindel/reassert_cards.py"
GONE = "glorfindel/reassert_gone.py"
CONT = "analysis/containment.py"
DRAIN = "glorfindel/drain_watch.py"
DRILL = "glorfindel/drill_watch.py"
REASSERT = "glorfindel/reassert.py"
POLICY = "glorfindel/response/policy.py"
INV = "tests/unit/test_invariants.py"

_FO = "tests/unit/test_french_output.py::"
_UNV = "tests/unit/test_reassert_gone.py::test_an_unverified_card_filed_in_either_language_is_not_refreshed_for_its_translation"
_OUR = "tests/unit/test_orphan_sweep.py::test_a_card_naming_the_turned_rule_is_read_in_either_language"

MUTANTS = [
    ("M8625", "the turned rule named in French no longer read: a card filed before, the provider's words today (ENG1c)",
     ORP, 'OUR_RULE = ("notre règle ", "our rule ")\n', 'OUR_RULE = ("our rule ",)\n'),
    ("M8626", "the turned rule read in French alone: the provider's words in English never name it (ENG1c)",
     ORP, 'OUR_RULE = ("notre règle ", "our rule ")\n', 'OUR_RULE = ("notre règle ",)\n'),
    ("M8627", "a check that could not conclude, filed in French, read as another error: its card refreshed (ENG1c)",
     RCA, 'INCONCLUSIVE = ("check inconclusive", "vérification non concluante")\n',
     'INCONCLUSIVE = ("check inconclusive",)\n'),
    ("M8628", "the card's last error compared word for word: refreshed for its translation alone (ENG1c)",
     RCA, "    return said == now or {said, now} <= set(INCONCLUSIVE)\n", "    return said == now\n"),
    ("M8629", "an interrupted release filed in French read as a containment that did not hold (ENG1c)", CONT,
     'RELEASE_SAID = ("The release of the isolation", "The unblock of", "La levée de l\'isolation", "Le déblocage de")\n',
     'RELEASE_SAID = ("The release of the isolation", "The unblock of")\n'),
    ("M8630", "an interrupted release written in English read as a containment that did not hold (ENG1c)", CONT,
     'RELEASE_SAID = ("The release of the isolation", "The unblock of", "La levée de l\'isolation", "Le déblocage de")\n',
     'RELEASE_SAID = ("La levée de l\'isolation", "Le déblocage de")\n'),
    ("M8631", "the TTL card's last step back in French, in a surface brought down (ENG1c)", REASSERT,
     '                                     "Or keep the isolation and acknowledge this card."])\n',
     '                                     "Ou garder l\'isolation et acquitter cette carte."])\n'),
    ("M8632", "the closure of a session cut titled in French again (ENG1c)", DRAIN,
     '        title, level = "Session cut done", "ok"\n', '        title, level = "Coupure des sessions aboutie", "ok"\n'),
    ("M8633", "the drill's occurrence dated by day and month again, not in ISO (ENG1c)", DRILL,
     '    when = o.strftime("%a %Y-%m-%d %H:%M UTC") if o else "—"\n',
     '    when = o.strftime("%a %d/%m %H:%M UTC") if o else "—"\n'),
    ("M8634", "a drain's case translated where the model reads it back: the memory's line changes (ENG1c)", POLICY,
     '    "open": "sessions restées ouvertes",\n', '    "open": "sessions left open",\n'),
    ("M8635", "the deferral's note looks for the French end of a card now English: put after it, the lift cut off "
              "from what it lifts (ENG1c)", GONE,
     '        return reason.replace("its rules rewritten once",\n',
     '        return reason.replace("ses règles réécrites une fois",\n'),
    ("M8636", "the machine reads a hold gone by its French word alone: the operator's acknowledgement of an English "
              "card never journaled, a false L1 (ENG1c)", INV,
     '_GONE_WORDS = ("disparu", "gone from")', '_GONE_WORDS = ("disparu",)'),
]

TESTS = {
    "M8625": _OUR,
    "M8626": _OUR,
    "M8627": _UNV,
    "M8628": _UNV,
    "M8629": "tests/unit/test_containment.py::test_release_said_reads_the_cards_filed_before_in_french",
    "M8630": "tests/unit/test_containment.py::test_release_said_is_the_reassertions_own_words",
    "M8631": f"{_FO}test_no_product_file_reads_more_french_than_its_ceiling",
    "M8632": "tests/unit/test_drain_closure.py",
    "M8633": "tests/unit/test_drill_watch.py::test_the_bots_text_is_in_english_its_dates_in_iso",
    "M8634": f"{_FO}test_what_the_model_reads_back_of_response_is_unchanged",
    "M8635": "tests/unit/test_reassert_gone.py::test_the_deferred_pair_is_put_back_once_when_the_read_comes_back",
    "M8636": ("tests/unit/test_invariant_regressions.py::"
              "test_an_isolation_back_keeps_the_acknowledgement_of_the_vms_block"),
}
