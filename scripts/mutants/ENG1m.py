"""ENG1m (#1335): the providers of identity, the door and the dossier in English — `glorfindel/providers/azure/
{entra*,graph,door*,dossier_reads,recovery}.py`, `glorfindel/dossier*.py`, `glorfindel/door_facts.py`; S12 from
424 to 1 (a value of the dossier's schema). Each mutant takes a piece back: a reason the enquiry's reads of the
vault give the model translated after all — what the model reads changed without a run end to end (M8601–M8609);
a dossier filed before ENG1m no longer read « to measure » (M8610); those reads counted again as a debt to
translate (M8611); the dossier's reads of Azure turned off said in words neither the notice nor the console
read as « off » (M8612). M8601–M8612.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
READS = "glorfindel/providers/azure/dossier_reads.py"
NOTICE = "glorfindel/dossier_notice.py"
PASS = "glorfindel/dossier_pass.py"
GUARD = "scripts/french_output.py"

_ENQ = "tests/unit/test_enquiry_reads.py::test_eng1m_the_vault_s_reads_give_the_model_the_reasons_it_read_before"
_NOTICE = "tests/unit/test_dossier_notice.py::"
_FO = "tests/unit/test_french_output.py::test_the_providers_of_identity_the_door_and_the_dossier_are_in_english"

MUTANTS = [
    ("M8601", "the enquiry's dry run said to the model in new words: what it reads changed (ENG1m)", READS,
     '            return {i: catalog.Reading(i, catalog.REFUSEE, why="dry run : rien n\'est lu") for i in ids}, 0\n',
     '            return {i: catalog.Reading(i, catalog.REFUSEE, why="dry run: nothing is read") for i in ids}, 0\n'),
    ("M8602", "no vault known, said to the model in new words (ENG1m)", READS,
     '            refused["vault"] = "aucun coffre connu (action_backends, GLORFINDEL_BACKUP_VAULT)"\n',
     '            refused["vault"] = "no vault known (action_backends, GLORFINDEL_BACKUP_VAULT)"\n'),
    ("M8603", "a vault refused, said to the model in new words (ENG1m)", READS,
     '            refused["vault"] = f"le coffre refusé : {exc}"\n',
     '            refused["vault"] = f"the vault refused: {exc}"\n'),
    ("M8604", "a VM refused, said to the model in new words (ENG1m)", READS,
     '            refused["vm"] = f"la VM refusée : {exc}"\n',
     '            refused["vm"] = f"the VM refused: {exc}"\n'),
    ("M8605", "a next page off ARM, said to the model in new words (ENG1m)", READS,
     '                raise RuntimeError("page suivante hors d\'Azure Resource Manager, refusée")\n',
     '                raise RuntimeError("a next page outside Azure Resource Manager, refused")\n'),
    ("M8606", "a malformed page, said to the model in new words (ENG1m)", READS,
     '                raise RuntimeError("réponse d\'ARM mal formée : pas la liste `value` d\'une page")\n',
     '                raise RuntimeError("a malformed answer of ARM: not a page\'s `value` list")\n'),
    ("M8607", "the activity log cut past its pages, said to the model in new words (ENG1m)", READS,
     '        raise CutRead(f"plus de {ACTIVITY_PAGES} pages, la suite n\'est pas lue")\n',
     '        raise CutRead(f"more than {ACTIVITY_PAGES} pages, the rest is not read")\n'),
    ("M8608", "the window's events cut past their bound, said to the model in new words (ENG1m)", READS,
     '            raise CutRead(f"plus de {ROWS_MAX} événements dans la fenêtre, la suite n\'est pas gardée")\n',
     '            raise CutRead(f"more than {ROWS_MAX} events in the window, the rest is not kept")\n'),
    ("M8609", "the vault's jobs cut past their bound, said to the model in new words (ENG1m)", READS,
     '                raise CutRead(f"plus de {JOBS_MAX} jobs dans le coffre, la suite n\'est pas lue")\n',
     '                raise CutRead(f"more than {JOBS_MAX} jobs in the vault, the rest is not read")\n'),
    ("M8610", "a dossier filed before ENG1m no longer read « to measure »: its fact said measured (ENG1m)", NOTICE,
     "\n                          | {TO_MEASURE_FILED}))\n",
     "))\n"),
    ("M8611", "the reads the enquiry shares counted again as a debt: the next lot translates what the model "
     "reads (ENG1m)", GUARD,
     '    "glorfindel/providers/azure/dossier_reads.py": ("_platform_reads", "_dossier_values", "_dossier_paged",\n'
     '                                                    "_activity_of", "_dossier_backup_jobs"),\n',
     ""),
    ("M8612", "the dossier's reads of Azure turned off said in words read as its ceiling reached (ENG1m)", PASS,
     '        return f"the dossier\'s reads of Azure off ({budget.env}=0)"\n',
     '        return f"the dossier\'s reads of Azure disabled ({budget.env})"\n'),
]

TESTS = {
    **{m: _ENQ for m in ("M8601", "M8602", "M8603", "M8604", "M8605", "M8606", "M8607", "M8608", "M8609")},
    "M8610": f"{_NOTICE}test_a_fact_to_measure_is_said_so_whether_its_dossier_was_filed_in_french_or_in_english",
    "M8611": _FO,
    "M8612": f"{_NOTICE}test_the_budget_s_reason_said_off_or_held_is_read_so",
}
