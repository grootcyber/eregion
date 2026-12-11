"""Lot V31 (#889) — l'exécuteur du plan de contrôle durci : le sous-processus n'hérite que d'une liste
fermée de noms (plus son identité), le détonateur ne reçoit qu'un fichier filtré d'orodruin.env
(jamais la clé du modèle), seule une entrée prête (implemented, proven) tourne, le chemin du groupe
se bâtit d'un abonnement GUID et d'un nom de groupe valide, la cible est dans l'abonnement où le
sous-processus agit, ni le synthétiseur ni le drill ne prennent une technique Stratus.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M2292–M2299, plus M6217–M6219
(la relecture : le planificateur lit le prédicat de la synthèse, le fichier filtré est supprimé après
la lecture de docker, le chemin d'annuaire du fichier filtré).
"""
STRATUS_HOST = "annatar/executors/stratus_host.py"
STRATUS_ENGINE = "annatar/engines/stratus.py"
ENGINE_RUN = "annatar/runner/engine.py"
CATALOG = "annatar/campaign/catalog.py"
PLANNER = "annatar/campaign/planner.py"
INSCRIPTION = "eregion_core/inscription.py"
DRILL = "eregion_core/drill.py"
MAKEFILE = "Makefile"

_TH = "tests/unit/test_stratus_hardening.py"
_TMK = "tests/unit/test_makefile_orodruin_run.py"

MUTANTS = [
    ("M2292", "the control-plane subprocess inherits the whole process environment again — the "
     "model key, the channels and the watch key reach the third-party binary (V31, V-14)",
     STRATUS_HOST,
     "        return {**inherited_env(os.environ), **overrides, **identity}",
     "        return {**os.environ, **overrides, **identity}"),
    ("M2293", "the control-plane detonator gets all of orodruin.env again instead of the filtered "
     "file — the model key enters the sandbox container (V31)",
     MAKEFILE,
     "--network $(ORO_SANDBOX_NET) --env-file $(ORO_DETONATOR_ENV)",
     "--network $(ORO_SANDBOX_NET) --env-file orodruin.env"),
    ("M2294", "a catalog entry with any status counts as ready — a 'planned' Stratus technique "
     "resolves and runs (V31, V-17)",
     STRATUS_ENGINE,
     "    if is_ready(status):",
     "    if status:"),
    ("M2295", "the resource group name is no longer validated — '/', '?', '..' or a 91-character "
     "name reach the ARM path the enrollment guard reads (V31)",
     INSCRIPTION,
     '    if not _SAFE_RG.fullmatch(rg) or rg.endswith("."):',
     "    if not rg:"),
    ("M2296", "a target outside the subscription the subprocess acts on is accepted — the "
     "enrollment guard vouches for a group the binary never touches (V31)",
     ENGINE_RUN,
     '    if dedicated.lower() != (target_subscription or "").strip().lower():',
     "    if False:"),
    ("M2297", "the campaign synthesizer takes the stratus engine for a script one — a Stratus "
     "entry, now implemented, is no longer refused by its engine (V31)",
     CATALOG,
     'SYNTHESIZABLE_ENGINES = ("local-script", "atomic")',
     'SYNTHESIZABLE_ENGINES = ("local-script", "atomic", "stratus")'),   # re-anchored (V31, review)
    ("M2298", "the scheduled drill takes a Stratus technique as a wire — it would run without the "
     "sandbox detonator, refused only at the wire (V31, STG1 review)",
     DRILL,
     '    if experiment.engine == "stratus":',
     '    if experiment.engine == "stratus-detonated":'),
    ("M2299", "the detonator's file filter keeps every line of orodruin.env — the model key and the "
     "channels reach the sandbox container through the derived file (V31)",
     MAKEFILE,
     '{ grep -E "^($(ORO_DETONATOR_NAMES))=" orodruin.env',
     '{ grep -E "=" orodruin.env'),
    ("M6217", "the campaign planner takes every ready entry again, not the synthesis's predicate — "
     "the Stratus entries head the kill-chain order and push T1041 and T1486 out of a plan of ten "
     "(V31, review)",
     PLANNER,
     "    impl = synthesizable_techniques(catalog)\n",
     "    from annatar.campaign.catalog import ready_techniques\n"
     "    impl = ready_techniques(catalog)\n"),
    ("M6218", "the detonator's filtered file is never removed — on the directory path it keeps the "
     "dedicated tenant's client secret on the host after the run (V31, review)",
     MAKEFILE,
     "drc=$$?; rm -f $(ORO_DETONATOR_ENV); test $$drc",
     "drc=$$?; test $$drc"),
    ("M6219", "the directory detonator gets all of orodruin.env again instead of its filtered file "
     "— the model key enters the sandbox container on the directory path (V31, review)",
     MAKEFILE,
     "$(ORO_EXEC_HOME) --env-file $(ORO_DETONATOR_ENV) --network $(ORO_SANDBOX_NET)",
     "$(ORO_EXEC_HOME) --env-file orodruin.env --network $(ORO_SANDBOX_NET)"),
]

TESTS = {
    "M2292": f"{_TH}::test_the_control_plane_subprocess_never_inherits_the_model_key",
    "M2293": f"{_TMK}::test_detonators_never_get_the_whole_orodruin_env",
    "M2294": f"{_TH}::test_a_planned_entry_is_off_the_allow_list_and_refused",
    "M2295": f"{_TH}::test_group_path_refuses_an_invalid_name",
    "M2296": f"{_TH}::test_the_engine_refuses_a_target_outside_the_dedicated_subscription",
    "M2297": f"{_TH}::test_the_synthesizer_refuses_a_stratus_entry_even_implemented",
    "M2298": f"{_TH}::test_the_drill_refuses_a_stratus_technique",
    "M2299": f"{_TMK}::test_detonator_envfile_never_carries_the_model_key",
    "M6217": f"{_TH}::test_a_plan_of_ten_keeps_its_place_for_the_scripts_and_atomics",
    "M6218": f"{_TMK}::test_the_filtered_file_is_removed_once_docker_has_read_it",
    "M6219": f"{_TMK}::test_detonators_never_get_the_whole_orodruin_env",
}
