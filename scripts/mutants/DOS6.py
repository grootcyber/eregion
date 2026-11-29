"""DOS6 (#1320): the dossier of an isolation in the console — the line at a glance, the detail, the state of each fact
(`docs/design/dossier-isolation.md` §11, the line of DOS6). Each mutant takes a piece back: a text of Azure written
raw on the page (M6995), an unreadable fact shown as empty (M6996), the card that breaks on an absent dossier
(M6997). M6995–M6997, measured by tests/unit/test_dossier_console.py (and, for M6995, the page's escape guard).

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
]

TESTS = {
    "M6995": f"{_T}::test_the_page_writes_everything_from_azure_through_its_escape "
             "tests/unit/test_console_escaping.py",
    "M6996": f"{_T}::test_each_state_said_as_it_is_never_an_unreadable_as_empty",
    "M6997": f"{_T}::test_a_card_without_a_dossier_never_breaks",
}
