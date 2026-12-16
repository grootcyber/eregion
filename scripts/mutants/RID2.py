"""Lot #844 — la carte d'identité de la 0.6.0, côté annuaire : l'adaptateur de la bibliothèque
publique épinglée élargi aux techniques d'annuaire (entra-id.<tactique>.<nom>, annatar/engines/
stratus.py), une technique d'annuaire jouable par `annatar run`, et la validation d'authoring des
scénarios d'annuaire (annatar/runner/parser.py, schemas/experiment.schema.json) — une cible
d'annuaire agit dans le tenant, sans groupe de ressources. M5600–M5602.

CTR4 (#1604) : la règle du groupe de ressources n'est plus dite que par le schéma d'expérience,
appliqué au run par le parseur — M5601 et M5602 y portent leur texte. STS1 (#1993) : une cible
azure_control_plane n'en nomme pas non plus (l'abonnement dédié de Stratus est sa cible).

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes.
"""
STRATUS = "annatar/engines/stratus.py"
EXPERIMENT_SCHEMA = "schemas/experiment.schema.json"

_RESOLVE = ("tests/unit/test_annatar_stratus.py::"
            "test_resolve_accepts_an_entra_id_technique")
_TARGET = ("tests/unit/test_annatar_stratus.py::"
           "test_parser_accepts_an_entra_id_target_without_a_resource_group")

MUTANTS = [
    ("M5600", "the adapter no longer accepts a directory technique id (entra-id dropped from the "
     "id grammar, #844)", STRATUS,
     r'    r"^(?:azure|entra-id)\.[a-z0-9]+(?:-[a-z0-9]+)*\.[a-z0-9]+(?:-[a-z0-9]+)*$")',
     r'    r"^(?:azure)\.[a-z0-9]+(?:-[a-z0-9]+)*\.[a-z0-9]+(?:-[a-z0-9]+)*$")'),
    ("M5601", "the directory-target relaxation inverted: a directory scenario wrongly needs a "
     "resource group, every other one no longer does (#844)", EXPERIMENT_SCHEMA,
     '"if": { "not": { "properties": { "type": { "enum": ["entra_id", "azure_control_plane"] } } } }',
     '"if": { "properties": { "type": { "enum": ["entra_id", "azure_control_plane"] } } }'),
    ("M5602", "the resource-group requirement never fires: a scenario of another target type "
     "without a group is wrongly accepted (#844)", EXPERIMENT_SCHEMA,
     '"required": ["resource_group"]',
     '"required": []'),
]

TESTS = {
    "M5600": _RESOLVE,
    "M5601": _TARGET,
    "M5602": _TARGET,
}
