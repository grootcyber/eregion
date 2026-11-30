"""DOS6 (#1320): the dossier of an isolation in the console — the line at a glance, the detail, the state of each fact
(`docs/design/dossier-isolation.md` §11, the line of DOS6). Each mutant takes a piece back: a text of Azure written
raw on the page (M6995), an unreadable fact shown as empty (M6996), the card that breaks on an absent dossier
(M6997). M6995–M6997, measured by tests/unit/test_dossier_console.py (and, for M6995, the page's escape guard). Of
its relecture (30/11): the folded dossier of a card's details closed at each redraw (M8480), the fallback of an
isolation taking the dossier of another isolation (M8481), a budget turned off said « ceiling reached » (M8482), a
file of any size read whole (M8483).

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
DC_JS = "eregion_console/static/dossier_card.js"
VIEW = "eregion_console/dossier_view.py"
_T = "tests/unit/test_dossier_console.py"

MUTANTS = [
    ("M6995", "a fact's sentence, written by Azure or the guest, drawn raw on the card (DOS6)", DC_JS,
     "${measure} ${_attr(f.said || '')}</div>`",
     "${measure} ${f.said || ''}</div>`"),
    ("M6996", "an unreadable fact shown as empty on its card (DOS6)", VIEW,
     'WORDS = {LU: "read", VIDE: "empty", SANS_OBJET: "not applicable", ILLISIBLE: "unreadable", EN_ATTENTE: "waiting",',
     'WORDS = {LU: "read", VIDE: "empty", SANS_OBJET: "not applicable", ILLISIBLE: "empty", EN_ATTENTE: "waiting",'),
    ("M6997", "the card that breaks on an absent dossier: the badge of a state not there throws (DOS6)", DC_JS,
     "  const d = x && x.dossier;\n",
     "  const d = x.dossier;\n"),
    # Of the relecture (30/11):
    ("M8480", "the folded dossier of a card's details closing at each redraw of its window (DOS6)", DC_JS,
     "<details class=\"esc-context dossier\"${_dossierOpen.has(id) ? ' open' : ''} ",
     "<details class=\"esc-context dossier\" "),
    ("M8481", "an isolation approved late shown the dossier of an isolation lifted before it (DOS6)", VIEW,
     "        exact = [(p, d) for p, d in mine if d.get(\"perimetre\") == \"proposition\" and d.get(\"action\") == \"isolate_vm\"\n"
     "                 and str(d.get(\"isolated_at\") or \"\") in (\"\", iso_at)\n",
     "        exact = [(p, d) for p, d in mine if d.get(\"action\") == \"isolate_vm\"\n"),
    ("M8482", "a budget turned off said « ceiling reached » (DOS6)", VIEW,
     "    return OFF if _off(why) else CEILING\n",
     "    return CEILING\n"),
    ("M8483", "a dossier of any size read whole at each request (DOS6)", VIEW,
     "    if st.st_size > FILE_MAX:\n",
     "    if False:\n"),
]

TESTS = {
    "M6995": f"{_T}::test_the_page_writes_everything_from_azure_through_its_escape "
             "tests/unit/test_console_escaping.py",
    "M6996": f"{_T}::test_each_state_said_as_it_is_never_an_unreadable_as_empty",
    "M6997": f"{_T}::test_a_card_without_a_dossier_never_breaks",
    "M8480": f"{_T}::test_the_folded_dossier_of_a_cards_details_stays_open_across_the_redraws",
    "M8481": f"{_T}::test_an_isolation_approved_late_never_takes_the_dossier_of_an_isolation_lifted_before_it",
    "M8482": f"{_T}::test_a_budget_turned_off_says_off_never_ceiling_reached",
    "M8483": f"{_T}::test_a_file_over_a_megabyte_is_refused_at_its_stat_said_unreadable",
}
