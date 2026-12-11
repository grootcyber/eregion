"""Lot V31 (#889) — l'exécuteur du plan de contrôle durci : le sous-processus n'hérite que d'une liste
fermée de noms (plus son identité), le détonateur ne reçoit qu'un fichier filtré d'orodruin.env
(jamais la clé du modèle), seule une entrée prête (implemented, proven) tourne, le chemin du groupe
se bâtit d'un abonnement GUID et d'un nom de groupe valide, la cible est dans l'abonnement où le
sous-processus agit, ni le synthétiseur ni le drill ne prennent une technique Stratus.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M2292–M2299.
"""
STRATUS_HOST = "annatar/executors/stratus_host.py"
STRATUS_ENGINE = "annatar/engines/stratus.py"
ENGINE_RUN = "annatar/runner/engine.py"
SYNTHESIZER = "annatar/campaign/synthesizer.py"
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
     SYNTHESIZER,
     '    if engine != "local-script":',
     '    if engine not in ("local-script", "stratus"):'),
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
}
